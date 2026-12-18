"""Synthetic thread-specific observations. Never inspect the executing account."""

from contextlib import ExitStack
from dataclasses import FrozenInstanceError, replace
import errno
import unittest
from unittest.mock import patch

from uci_monitor.deployment import Check, Readiness, Reason, Report, Retry
from uci_monitor.directory_safety import ServiceIdentity
from uci_monitor.linux_credentials import (
    CredentialAcquisition, CredentialIDs, IDMapping, IDRange, NamespaceIdentity,
    acquire_credentials,
)


EXPECTED = ServiceIdentity(1100, 1200, (8, 7))
STATUS = b"""Name: private-name
Uid: 1100 1100 1100 1100
Gid: 1200 1200 1200 1200
Groups: 8 7 8
CapInh: 0000000000000000
CapPrm: 0
CapEff: 0
CapBnd: 0
CapAmb: 0
NoNewPrivs: 1
"""
MAP = b"0 0 4294967295\n"
INVALID = Reason.CREDENTIAL_EVIDENCE_INVALID
DISPUTED = Reason.EVIDENCE_INCONSISTENT
LIMIT = Reason.ACQUISITION_LIMIT_EXCEEDED
UNAVAILABLE = Reason.EVIDENCE_UNAVAILABLE
PRIVILEGE = Reason.SERVICE_PRIVILEGE_MISMATCH
IDENTITY = Reason.SERVICE_IDENTITY_MISMATCH
CLEANUP = Reason.ACQUISITION_CLEANUP_FAILED


class Script:
    def __init__(self):
        self.docs = [STATUS, MAP, MAP] * 2
        self.paths = []
        self.closed = []
        self.close_errors = set()
        self.interrupts = 0
        self.threads = [71] * 3
        self.namespaces = {k: [NamespaceIdentity(4, i)] * 3
                           for i, k in enumerate(("mnt", "user"), 1)}

    def supported(self):
        return True

    def thread_id(self):
        return self.threads.pop(0)

    def namespace_identity(self, kind):
        value = self.namespaces[kind].pop(0)
        if isinstance(value, Exception):
            raise value
        return value

    def open_source(self, path):
        fd = len(self.paths)
        self.paths.append(path)
        self.buffer = self.docs[fd]
        if isinstance(self.buffer, Exception):
            raise self.buffer
        return fd

    def read(self, fd, size):
        if self.interrupts:
            self.interrupts -= 1
            raise InterruptedError
        size = min(size, 1024)
        chunk, self.buffer = self.buffer[:size], self.buffer[size:]
        return chunk

    def close(self, fd):
        self.closed.append(fd)
        if fd in self.close_errors:
            raise OSError(errno.EIO, "private-error")


def observe(ops=None, expected=EXPECTED):
    return acquire_credentials(expected, operations=ops if ops is not None else Script())


def status(data, expected=EXPECTED):
    ops = Script()
    ops.docs[0] = ops.docs[3] = data
    return observe(ops, expected)


class ProviderTests(unittest.TestCase):
    def failure(self, result, reason):
        self.assertFalse(result.consistent)
        self.assertIsNone(result.credentials)
        self.assertEqual([c.reason for c in result.findings], [reason])
        self.assertIs(result.findings[0].readiness, Readiness.UNKNOWN)
        retry = Retry.AUTOMATIC if reason in (UNAVAILABLE, DISPUTED) else Retry.OPERATOR
        self.assertIs(result.findings[0].retry, retry)

    def mapping(self, data):
        ops = Script()
        ops.docs[1] = ops.docs[4] = data
        return observe(ops)

    def test_matching_profile(self):
        ops = Script()
        r = observe(ops)
        self.assertTrue(r.consistent)
        self.assertEqual(r.findings, ())
        self.assertFalse(hasattr(r, "context_verified"))
        self.assertEqual(r.credentials.thread_id, 71)
        self.assertEqual(r.credentials.mount_namespace, NamespaceIdentity(4, 1))
        self.assertEqual(r.credentials.user_namespace, NamespaceIdentity(4, 2))
        self.assertEqual(r.credentials.uid_map.ranges, (IDRange(0, 0, 4294967295),))
        self.assertEqual(ops.closed, list(range(6)))
        self.assertEqual(ops.paths, ["/proc/thread-self/" + name
                                     for name in ("status", "uid_map", "gid_map")] * 2)
        self.assertFalse(ops.threads)
        self.assertFalse(any(ops.namespaces.values()))

    def test_isolated(self):
        with ExitStack() as guards:
            for name in ("os.open", "os.stat", "os.read", "os.close", "os.getuid",
                         "os.getgid", "os.getgroups", "os.access", "threading.get_native_id",
                         "subprocess.Popen", "socket.socket", "builtins.open"):
                guards.enter_context(patch(name, side_effect=AssertionError(name)))
            self.assertTrue(observe().consistent)

    def test_unrelated_fields_and_order(self):
        data = b"\n".join(reversed(STATUS.splitlines())) + b"\n"
        self.assertEqual(status(data), observe())

    def test_supplementary_groups(self):
        ops = Script()
        ops.docs[3] = STATUS.replace(b"8 7 8", b"7 8")
        self.assertEqual(observe(ops).credentials.supplementary_gids, (7, 8))

    def test_empty_groups(self):
        r = status(STATUS.replace(b"8 7 8", b""), replace(EXPECTED, supplementary_gids=()))
        self.assertFalse(r.findings)

    def test_missing_required(self):
        for line in STATUS.splitlines()[1:]:
            with self.subTest(line=line):
                self.failure(status(STATUS.replace(line, b"")), INVALID)

    def test_duplicate_required(self):
        for line in STATUS.splitlines()[1:]:
            self.failure(status(STATUS + line + b"\n"), INVALID)

    def test_malformed_field_label(self):
        self.failure(status(STATUS + b"Uid : 0 0 0 0\n"), INVALID)

    def test_mapping_exact_byte_limit(self):
        self.assertEqual(self.mapping(MAP.rjust(65536)), observe())

    def test_invalid_namespace(self):
        ops = Script()
        ops.namespaces["user"][0] = ValueError("private")
        self.failure(observe(ops), INVALID)

    def test_malformed_final_namespace(self):
        ops = Script()
        ops.namespaces["user"][2] = ValueError("private")
        self.failure(observe(ops), DISPUTED)

    def test_malformed_numeric(self):
        for token in (b"-1", b"+1", b"1_1", b"4294967295", b"9999999999", b"\r", b"x"):
            self.failure(status(STATUS.replace(b"1100", token, 1)), INVALID)

    def test_id_count(self):
        for token in (b"", b"1 2"):
            self.failure(status(STATUS.replace(b"1200", token, 1)), INVALID)

    def test_group_sentinel(self):
        self.failure(status(STATUS.replace(b"8 7 8", b"4294967295")), INVALID)

    def test_group_limit(self):
        self.assertTrue(status(STATUS.replace(b"8 7 8", b"1 " * 4096)).consistent)
        self.failure(status(STATUS.replace(b"8 7 8", b"1 " * 4097)), LIMIT)

    def test_capability_width(self):
        for value in (b"", b"0x1", b"xyz", b"-1", b"0" * 17):
            self.failure(status(STATUS.replace(b"CapEff: 0", b"CapEff: " + value)), INVALID)
        r = status(STATUS.replace(b"CapEff: 0", b"CapEff: Ffffffffffffffff"))
        self.assertEqual(r.credentials.cap_effective, 2**64 - 1)

    def test_no_new_privs_values(self):
        for value in (b"2", b"01", b"true", b""):
            self.failure(status(STATUS.replace(b"NoNewPrivs: 1", b"NoNewPrivs: " + value)), INVALID)

    def test_nul(self):
        self.failure(status(STATUS + b"\0\n"), INVALID)

    def test_partial_document(self):
        self.failure(status(STATUS[:-1]), UNAVAILABLE)

    def test_status_limit(self):
        data = STATUS + b"x" * (131071 - len(STATUS)) + b"\n"
        self.assertTrue(status(data).consistent)
        self.failure(status(data + b"x"), LIMIT)

    def test_mapping_byte_limit(self):
        self.failure(self.mapping(b" " * 65537), LIMIT)

    def test_mapping_range_limit(self):
        data = b"".join(f"{i} {i} 1\n".encode() for i in range(340))
        self.assertTrue(self.mapping(data).consistent)
        self.failure(self.mapping(data + b"340 340 1\n"), LIMIT)

    def test_translation(self):
        r = self.mapping(b" 0  100000 65536\n")
        self.assertTrue(r.consistent)
        self.assertEqual(r.credentials.uid_map.ranges, (IDRange(0, 100000, 65536),))
        self.assertNotEqual(r.credentials.uid_map, r.credentials.gid_map)
        self.assertFalse(r.findings)

    def test_adjacent_and_reordered(self):
        ops = Script()
        ops.docs[2] = b"1 0 1\n0 1 1\n"
        ops.docs[5] = b"0 1 1\n1 0 1\n"
        self.assertTrue(observe(ops).consistent)

    def test_overlap_inside(self):
        self.failure(self.mapping(b"2 10 5\n1 1 2\n"), INVALID)

    def test_overlap_outside(self):
        self.failure(self.mapping(b"10 2 5\n1 1 2\n"), INVALID)

    def test_inside_overflow(self):
        self.failure(self.mapping(b"4294967294 0 2\n"), INVALID)

    def test_outside_overflow(self):
        self.failure(self.mapping(b"0 4294967294 2\n"), INVALID)

    def test_invalid_ranges(self):
        for value in (b"", b"0 0 0", b"0 0 -1", b"0 0", b"0 0 1 2", b"0 0 4294967296"):
            self.failure(self.mapping(value + b"\n"), INVALID)

    def test_missing_maps(self):
        for i in (1, 2, 4, 5):
            ops = Script()
            ops.docs[i] = FileNotFoundError(errno.ENOENT, "private")
            self.failure(observe(ops), UNAVAILABLE)

    def test_independent_expected_identity(self):
        r = observe(expected=replace(EXPECTED, uid=23))
        self.assertEqual(r.findings, (Check(IDENTITY, Readiness.BLOCKED, Retry.OPERATOR),))
        self.assertEqual(r.credentials.uid.effective, 1100)
        with self.assertRaises(TypeError):
            observe(expected=None)

    def test_invalid_expected(self):
        for change in (dict(uid=0), dict(gid=0), dict(supplementary_gids=(0,)), dict(uid=2**32)):
            r = observe(expected=replace(EXPECTED, **change))
            self.assertEqual(r.findings[0].reason, Reason.SERVICE_IDENTITY_INVALID)

    def test_unexpected_root_group(self):
        r = status(STATUS.replace(b"8 7 8", b"8 7 0"))
        self.assertEqual(r.findings[0].reason, IDENTITY)

    def test_no_new_privileges_disabled(self):
        r = status(STATUS.replace(b"NoNewPrivs: 1", b"NoNewPrivs: 0"))
        self.assertEqual(r.findings, (Check(PRIVILEGE, Readiness.BLOCKED, Retry.OPERATOR),))

    def test_multiple_stable_violations(self):
        r = status(STATUS.replace(b"8 7 8", b"8").replace(b"CapEff: 0", b"CapEff: 8"))
        self.assertTrue(r.consistent)
        self.assertEqual([c.reason for c in r.findings], [IDENTITY, PRIVILEGE])

    def test_changed_thread(self):
        ops = Script()
        ops.threads[-1] += 1
        self.failure(observe(ops), DISPUTED)

    def test_namespace_change(self):
        for kind in ("mnt", "user"):
            for i in (1, 2):
                ops = Script()
                ops.namespaces[kind][i] = NamespaceIdentity(1, 11)
                self.failure(observe(ops), DISPUTED)

    def test_unavailable_namespace(self):
        for i in (0, 1, 2):
            ops = Script()
            ops.namespaces["mnt"][i] = PermissionError(errno.EACCES, "private")
            self.failure(observe(ops), UNAVAILABLE)

    def test_changed_status(self):
        ops = Script()
        ops.docs[0] = STATUS.replace(b"CapEff: 0", b"CapEff: 1")
        self.failure(observe(ops), DISPUTED)

    def test_changed_mapping(self):
        for i in (4, 5):
            ops = Script()
            ops.docs[i] = b"0 5 10\n"
            self.failure(observe(ops), DISPUTED)

    def test_malformed_second_sample(self):
        for i in (3, 4, 5):
            ops = Script()
            ops.docs[i] = b"malformed\n"
            self.failure(observe(ops), DISPUTED)

    def test_final_limits_preserved(self):
        ops = Script()
        ops.docs[5] = b"x" * 65537
        self.failure(observe(ops), LIMIT)

    def test_invalid_encoding_preserved(self):
        ops = Script()
        ops.docs[3] = b"\xff\n"
        r = observe(ops)
        self.assertIs(r.findings[0].retry, Retry.OPERATOR)
        self.assertIsNone(r.credentials)

    def test_interrupted_read(self):
        ops = Script()
        ops.interrupts = 3
        self.assertTrue(observe(ops).consistent)
        ops = Script()
        ops.interrupts = 4
        self.failure(observe(ops), UNAVAILABLE)
        self.assertEqual(ops.closed, [0])

    def test_cleanup_failure(self):
        ops = Script()
        ops.close_errors = {0, 5}
        r = observe(ops)
        self.assertFalse(r.consistent)
        self.assertIsNone(r.credentials)
        self.assertEqual([c.reason for c in r.findings], [CLEANUP, CLEANUP])
        self.assertEqual(ops.closed, list(range(6)))

    def test_independent_retry_precedence(self):
        ops = Script()
        ops.close_errors.add(1)
        ops.threads[1] += 1
        r = observe(ops, replace(EXPECTED, gid=0))
        self.assertEqual([c.reason for c in r.findings],
                         [Reason.SERVICE_IDENTITY_INVALID, CLEANUP, DISPUTED])
        self.assertIs(Report(r.findings).retry, Retry.OPERATOR)

    def test_unsupported_platform(self):
        ops = Script()
        ops.supported = lambda: False
        self.failure(observe(ops), Reason.NATIVE_PLATFORM_UNSUPPORTED)
        self.assertFalse(ops.paths)

    def test_unavailable_facility(self):
        ops = Script()
        ops.docs[0] = OSError(errno.ENOSYS, "private")
        self.failure(observe(ops), Reason.NATIVE_FACILITY_UNSUPPORTED)

    def test_stale_descriptor(self):
        ops = Script()
        ops.docs[1] = OSError(errno.ESTALE, "private")
        self.failure(observe(ops), DISPUTED)

    def test_programming_error_propagates(self):
        ops = Script()
        ops.docs[1] = RuntimeError("bug")
        with self.assertRaises(RuntimeError):
            observe(ops)

    def test_private(self):
        for r in (observe(), status(b"private-name\n")):
            self.assertNotIn("private", repr(r))
            self.assertNotIn("1100", repr(r.credentials))
            self.assertNotIn("private", repr(r.findings))


def mismatch(data, reason):
    def test(self):
        r = status(data)
        self.assertTrue(r.consistent)
        self.assertEqual(r.findings, (Check(reason, Readiness.BLOCKED, Retry.OPERATOR),))
    return test


for field, value in ((b"Uid", b"1100"), (b"Gid", b"1200")):
    for index, name in enumerate(("real", "effective", "saved", "filesystem")):
        ids = [value] * 4
        ids[index] = b"99"
        changed = STATUS.replace(b" ".join([value] * 4), b" ".join(ids))
        setattr(ProviderTests, "test_" + field.decode() + "_" + name, mismatch(changed, IDENTITY))

for field in (b"CapEff", b"CapPrm", b"CapInh", b"CapAmb", b"CapBnd"):
    changed = STATUS.replace(field + b": 0", field + b": 1")
    setattr(ProviderTests, "test_" + field.decode(), mismatch(changed, PRIVILEGE))


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.r = observe()

    def test_frozen(self):
        with self.assertRaises(FrozenInstanceError):
            self.r.consistent = False

    def test_value_types(self):
        for cls, args in ((CredentialIDs, (True, 1, 1, 1)), (NamespaceIdentity, (1, 0)),
                          (IDRange, (0, 0, True)), (IDMapping, ([],)), (IDMapping, ((),))):
            with self.assertRaises(ValueError):
                cls(*args)

    def test_credentials(self):
        for changes in (dict(uid=None), dict(gid_map=None), dict(thread_id=False),
                        dict(user_namespace=None), dict(no_new_privileges=1),
                        dict(cap_effective=True), dict(cap_bounding=2**64),
                        dict(supplementary_gids=[1])):
            with self.assertRaises(ValueError):
                replace(self.r.credentials, **changes)

    def test_result_types(self):
        for changes in (dict(expected=None), dict(consistent=1), dict(findings=[]),
                        dict(credentials=True), dict(findings=("private",))):
            with self.assertRaises(ValueError):
                replace(self.r, **changes)

    def assert_only_disposition(self, reason, required):
        for readiness in Readiness:
            for retry in Retry:
                with self.subTest(reason=reason, readiness=readiness, retry=retry):
                    if readiness is required and retry is Retry.OPERATOR:
                        self.assertIs(Check(reason, readiness, retry).reason, reason)
                    else:
                        with self.assertRaises(ValueError):
                            Check(reason, readiness, retry)

    def test_privilege_mismatch_disposition(self):
        self.assert_only_disposition(PRIVILEGE, Readiness.BLOCKED)

    def test_invalid_credential_disposition(self):
        self.assert_only_disposition(INVALID, Readiness.UNKNOWN)

    def test_no_positive_finding(self):
        check = Check(Reason.CONFIG_VALID, Readiness.READY, Retry.NONE)
        with self.assertRaises(ValueError):
            replace(self.r, findings=(check,))

    def test_no_stale_credentials(self):
        issue = Check(DISPUTED, Readiness.UNKNOWN, Retry.AUTOMATIC)
        for consistent in (False, True):
            with self.assertRaises(ValueError):
                replace(self.r, consistent=consistent, findings=(issue,))

    def test_failure_requires_reason(self):
        with self.assertRaises(ValueError):
            CredentialAcquisition(EXPECTED, None, False, ())

    def test_unrelated_failure(self):
        issue = Check(Reason.UUID_INVALID, Readiness.UNKNOWN, Retry.OPERATOR)
        with self.assertRaises(ValueError):
            CredentialAcquisition(EXPECTED, None, False, (issue,))

    def test_profile_must_match(self):
        bad = replace(self.r.credentials, cap_permitted=1)
        with self.assertRaises(ValueError):
            replace(self.r, credentials=bad)
        with self.assertRaises(ValueError):
            replace(self.r, findings=(Check(PRIVILEGE, Readiness.BLOCKED, Retry.OPERATOR),))
