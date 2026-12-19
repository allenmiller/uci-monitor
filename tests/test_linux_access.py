"""Only injected access calls, procfs records, descriptor tables and credentials."""

from contextlib import ExitStack
import ctypes
from dataclasses import FrozenInstanceError, replace
import errno
import os
import stat
import unittest
from unittest.mock import Mock, patch

from tests.test_linux_credentials import EXPECTED, STATUS, Script as Credentials
from tests.test_linux_directory import POLICY, SharedScript
from uci_monitor.deployment import Check, Readiness, Reason, Report, Retry
from uci_monitor.directory_safety import Access, DirectoryAccess, evaluate_directory_safety
from uci_monitor.linux_access import (
    AccessAcquisition, Corroboration as Fact, DirectoryRole as Role, Probe, WriteEvidence,
    _Linux, _probe, _syscall, acquire_directory_access, classify_write,
)
from uci_monitor.linux_credentials import NamespaceIdentity, acquire_credentials
from uci_monitor.linux_directory import DirectoryWalk
from uci_monitor.linux_mounts import _Failure, acquire_storage_identity

X, R, W = os.X_OK, os.R_OK, os.W_OK
INVALID = Reason.ACCESS_RESULT_INVALID
DISPUTE = Reason.EVIDENCE_INCONSISTENT
UNSUPPORTED = Reason.NATIVE_FACILITY_UNSUPPORTED
DENIED = (-1, errno.EACCES)


class ABITests(unittest.TestCase):
    def setUp(self):
        self.api = Mock(wraps=ctypes)
        for name in ("c_long", "c_int", "c_char_p", "c_void_p"):
            setattr(self.api, name, getattr(ctypes, name))
        self.api.sizeof = Mock(side_effect=lambda t: 4 if t is ctypes.c_int else 8)
        self.api.CDLL = Mock()
        self.call = self.api.CDLL.return_value.syscall
        self.call.return_value = 0
        self.api.set_errno = Mock()
        self.api.get_errno = Mock(return_value=errno.EACCES)

    def bind(self, platform="linux", machine="aarch64", order="little"):
        return _syscall(platform, machine, order, self.api)

    def test_arguments(self):
        invoke = self.bind()
        self.api.CDLL.assert_called_once_with(None, use_errno=True)
        self.assertIs(self.call.restype, ctypes.c_long)
        self.assertEqual(self.call.argtypes, (ctypes.c_long,))
        for mode in (X, R, W):
            self.assertIs(_probe(invoke, 0, mode), Probe.ALLOWED)
            args = self.call.call_args.args
            self.assertEqual(tuple(map(type, args)), (ctypes.c_long, ctypes.c_int,
                                                       ctypes.c_char_p, ctypes.c_int, ctypes.c_int))
            self.assertEqual([x.value for x in args], [439, 0, b"", mode, 0x1200])
        self.assertEqual(self.api.set_errno.call_count, 3)
        self.api.set_errno.assert_called_with(0)
        self.assertEqual(self.api.get_errno.call_count, 3)

    def test_errno_order(self):
        invoke = self.bind()
        log = []
        self.api.set_errno.side_effect = lambda n: log.append(n)
        self.call.side_effect = lambda *args: log.append("call") or -1
        self.api.get_errno.side_effect = lambda: log.append("errno") or errno.EACCES
        self.assertIs(_probe(invoke, 1, X), Probe.DENIED)
        self.assertEqual(log, [0, "call", "errno"])

    def test_fd_bounds(self):
        invoke = self.bind()
        for fd in (True, -1, 2**31, None):
            with self.assertRaises(ValueError):
                invoke(fd, R)
        self.call.assert_not_called()
        invoke(2**31 - 1, R)

    def test_separate_modes_only(self):
        invoke = self.bind()
        for mode in (False, True, 0, 3, 7, -1):
            with self.assertRaises(ValueError):
                invoke(0, mode)
        self.call.assert_not_called()

    def test_platform(self):
        for args in (("darwin", "arm64"), ("linux", "x86_64"), ("linux", "armv7l"),
                     ("linux", "aarch64", "big")):
            with self.assertRaises(_Failure):
                self.bind(*args)
        self.api.CDLL.assert_not_called()

    def test_widths(self):
        for sizes in ((4,), (8, 4), (8, 8, 8)):
            self.api.sizeof.side_effect = sizes
            with self.assertRaises(_Failure):
                self.bind()
        self.api.CDLL.assert_not_called()

    def test_missing_symbol(self):
        self.api.CDLL.return_value = object()
        with self.assertRaises(_Failure) as failure:
            self.bind()
        self.assertIs(failure.exception.issue.reason, UNSUPPORTED)

    def test_missing_library(self):
        self.api.CDLL.side_effect = OSError("private")
        with self.assertRaises(_Failure) as failure:
            self.bind()
        self.assertNotIn("private", str(failure.exception))

    def test_no_load_on_unsupported_platform(self):
        with patch("uci_monitor.linux_access._DirectoryOps.supported", return_value=False), \
                patch("ctypes.CDLL") as load:
            with self.assertRaises(_Failure):
                _Linux.bind()
            load.assert_not_called()

    def test_path_flag_check(self):
        with patch.object(os, "O_PATH", 1 << 25, create=True), \
                patch("fcntl.fcntl", side_effect=[1 << 25, 0]):
            self.assertTrue(_Linux.path_only(0))
            self.assertFalse(_Linux.path_only(1))

    def test_invalid_dispositions(self):
        for readiness in Readiness:
            for retry in Retry:
                if (readiness, retry) == (Readiness.UNKNOWN, Retry.OPERATOR):
                    self.assertIs(Check(INVALID, readiness, retry).reason, INVALID)
                else:
                    with self.assertRaises(ValueError):
                        Check(INVALID, readiness, retry)


class Script(SharedScript):
    def __init__(self):
        super().__init__()
        self.metadata[2] = (stat.S_IFDIR | 0o700, EXPECTED.uid, EXPECTED.gid, (8, 2), 2)
        self.samples = [Credentials(), Credentials()]
        self.calls = []
        self.answers = {(0, W): DENIED, (1, W): DENIED}
        self.mutate = None
        self.wrong_flags = set()

    def credentials(self, expected):
        return acquire_credentials(expected, operations=self.samples.pop(0))

    def bind(self):
        return self.probe

    def path_only(self, fd):
        return fd not in self.wrong_flags

    def probe(self, fd, mode):
        self.calls.append((fd, mode))
        if self.mutate:
            self.mutate(fd, mode)
        return self.answers.get((fd, mode), (0, 0))


def sample(ops):
    with DirectoryWalk(POLICY, operations=ops) as walk:
        result = acquire_directory_access(walk, EXPECTED, operations=ops)
    return result, walk.result


class WalkTests(unittest.TestCase):
    def setUp(self):
        self.ops = Script()

    def failure(self, reason):
        result, _ = sample(self.ops)
        self.assertFalse(result.consistent)
        self.assertIsNone(result.credentials)
        self.assertFalse(result.observations)
        self.assertIn(reason, [c.reason for c in result.findings])
        return result

    def test_borrowing_and_isolation(self):
        with ExitStack() as guards:
            for name in ("os.open", "os.read", "os.write", "os.fstat", "os.stat", "os.access",
                         "os.getuid", "os.getgroups", "os.close", "os.uname", "os.mkdir",
                         "threading.get_native_id", "socket.socket", "subprocess.Popen",
                         "ctypes.CDLL", "fcntl.fcntl", "fcntl.ioctl", "builtins.open"):
                guards.enter_context(patch(name, side_effect=AssertionError(name)))
            with DirectoryWalk(POLICY, operations=self.ops) as walk:
                identity = acquire_storage_identity(POLICY, walk.readable_archive_fd,
                                                    operations=self.ops)
                result = acquire_directory_access(walk, EXPECTED, operations=self.ops)
                self.assertEqual(self.ops.calls, [(0, X), (0, W), (1, X), (1, W),
                                                 (2, X), (2, R), (2, W)])
                self.assertTrue(all(fd >= 100 for fd in self.ops.closed))
                self.assertEqual(walk.borrow_component(0), 0)
                self.assertEqual(walk.readable_archive_fd, 90)
            self.assertEqual(self.ops.closed[-4:], [90, 2, 1, 0])
        self.assertTrue(result.consistent)
        self.assertFalse(result.findings)
        self.assertFalse(hasattr(result, "context_verified"))
        self.assertEqual(result.observations[-1].provisional, DirectoryAccess(
            Access.ALLOWED, Access.ALLOWED, Access.ALLOWED))
        self.assertIs(result.observations[0].provisional.read, Access.UNKNOWN)
        self.assertIs(evaluate_directory_safety(POLICY, EXPECTED, identity.evidence,
                                                walk.result.evidence).readiness, Readiness.UNKNOWN)

    def test_closed_walk(self):
        with DirectoryWalk(POLICY, operations=self.ops) as walk:
            pass
        with self.assertRaises(RuntimeError):
            acquire_directory_access(walk, EXPECTED, operations=self.ops)

    def test_denied_search(self):
        self.ops.answers[1, X] = DENIED
        result, _ = sample(self.ops)
        self.assertEqual(len(result.observations), 2)
        self.assertIs(result.observations[1].provisional.search, Access.DENIED)
        self.assertNotIn((2, X), self.ops.calls)

    def test_writable_ancestor(self):
        self.ops.answers[0, W] = (0, 0)
        self.assertEqual(len(sample(self.ops)[0].observations), 1)

    def test_unknown_ancestor(self):
        self.ops.answers[1, W] = (-1, errno.EPERM)
        self.assertEqual(len(sample(self.ops)[0].observations), 2)

    def test_symlink_leaf(self):
        self.ops.metadata[2] = (stat.S_IFLNK, 0, 0, (8, 2), 2)
        self.assertEqual(len(sample(self.ops)[0].observations), 2)
        self.assertNotIn((2, X), self.ops.calls)

    def test_non_directory_parent(self):
        for mode in (stat.S_IFLNK, stat.S_IFREG, stat.S_IFIFO, stat.S_IFCHR, stat.S_IFBLK, stat.S_IFSOCK):
            ops = Script()
            ops.metadata[1] = (mode, 0, 0, (8, 1), 3)
            self.assertEqual(len(sample(ops)[0].observations), 1)
            self.assertEqual(ops.calls, [(0, X), (0, W)])

    def test_unsafe_ancestor(self):
        self.ops.metadata[1] = (stat.S_IFDIR | 0o777, 0, 0, (8, 1), 3)
        self.assertEqual(len(sample(self.ops)[0].observations), 1)

    def test_partial_chain(self):
        for code in (errno.EACCES, errno.ENOENT, errno.EIO):
            ops = Script()
            ops.errors[2] = OSError(code, "private")
            self.assertEqual(len(sample(ops)[0].observations), 2)
            self.assertNotIn((2, X), ops.calls)

    def test_disputed_structure(self):
        self.ops.info[90] = b"mnt_id: 99\n"
        self.failure(Reason.EVIDENCE_UNAVAILABLE)
        self.assertFalse(self.ops.calls)

    def test_inaccessible_root(self):
        self.ops.errors[0] = PermissionError(errno.EACCES, "private")
        self.failure(Reason.EVIDENCE_UNAVAILABLE)
        self.assertFalse(self.ops.calls)

    def test_no_ordinary_fds(self):
        self.ops.wrong_flags.add(0)
        self.failure(DISPUTE)
        self.assertFalse(self.ops.calls)

    def test_pre_probe_change(self):
        with DirectoryWalk(POLICY, operations=self.ops) as walk:
            self.ops.info[0] = b"mnt_id: 90\n"
            r = acquire_directory_access(walk, EXPECTED, operations=self.ops)
            self.assertFalse(r.consistent)
            self.assertFalse(self.ops.calls)

    def test_post_probe_mount_change(self):
        self.ops.mutate = lambda *_: self.ops.info.update({0: b"mnt_id: 99\n"})
        self.failure(DISPUTE)
        self.assertEqual(self.ops.calls, [(0, X), (0, W)])

    def test_post_probe_invalid_mount_id(self):
        self.ops.mutate = lambda *_: self.ops.info.update({0: b"invalid\n"})
        self.failure(DISPUTE)

    def test_metadata_changes(self):
        for i, value in enumerate((stat.S_IFREG, 11, 12, (8, 3), 999)):
            ops = Script()
            def change(fd, mode):
                values = list(ops.metadata[fd])
                values[i] = value
                ops.metadata[fd] = tuple(values)
            ops.mutate = change
            self.assertFalse(sample(ops)[0].consistent)

    def test_cleanup_failure(self):
        self.ops.mutate = lambda *_: self.ops.close_errors.add(100)
        self.failure(Reason.ACQUISITION_CLEANUP_FAILED)

    def test_malformed_result(self):
        for response in (True, (), (0, None), (1, 0), (-2, 1), (True, 0), (-1, False), (-1, 0),
                         (-1, -1), (-1, 4096), (-1, None), (None, None), (-1, 1, 1)):
            ops = Script()
            ops.answers[0, X] = response
            result, _ = sample(ops)
            self.assertIs(result.findings[0].reason, INVALID)
            self.assertIs(result.findings[0].retry, Retry.OPERATOR)

    def test_independent_failure_preserved(self):
        self.ops.answers[0, X] = (-1, errno.ENOSYS)
        self.ops.samples[1].threads = [72] * 3
        result = self.failure(DISPUTE)
        self.assertIs(Report(result.findings).retry, Retry.OPERATOR)
        self.assertEqual([c.reason for c in result.findings], [UNSUPPORTED, DISPUTE])

    def test_privacy(self):
        self.ops.errors["info", 0] = OSError(errno.EPERM, "SENSITIVE")
        r = self.failure(Reason.EVIDENCE_UNAVAILABLE)
        self.assertNotIn("SENSITIVE", repr(r.findings))
        self.assertNotIn("example", repr(r))

    def test_programming_exception(self):
        self.ops.mutate = Mock(side_effect=RuntimeError("bug"))
        with self.assertRaisesRegex(RuntimeError, "bug"):
            sample(self.ops)
        self.assertEqual(self.ops.closed[-4:], [90, 2, 1, 0])


def errno_case(code, expected):
    def test(self):
        ops = Script()
        ops.answers[2, W] = (-1, code)
        result, _ = sample(ops)
        if isinstance(expected, Reason):
            self.assertFalse(result.observations)
            self.assertIs(result.findings[0].reason, expected)
        else:
            self.assertIs(result.observations[-1].provisional.write, expected)
    return test


for name, expected in dict(EACCES=Access.DENIED, EROFS=Access.DENIED, EPERM=Access.UNKNOWN,
                           ENOSYS=UNSUPPORTED, EINVAL=UNSUPPORTED, EBADF=DISPUTE, ESTALE=DISPUTE,
                           ENOENT=Access.UNKNOWN, EINTR=Access.UNKNOWN, ENOMEM=Access.UNKNOWN,
                           EIO=Access.UNKNOWN).items():
    setattr(WalkTests, "test_" + name, errno_case(getattr(errno, name), expected))


class CredentialTests(unittest.TestCase):
    def setUp(self):
        self.ops = Script()
        self.final = self.ops.samples[1]

    def disputed(self):
        result, _ = sample(self.ops)
        self.assertFalse(result.consistent)
        self.assertFalse(result.observations)
        self.assertIsNone(result.credentials)
        self.assertEqual([c.reason for c in result.findings], [DISPUTE])

    def test_thread(self):
        self.final.threads = [72] * 3
        self.disputed()

    def test_mount_namespace(self):
        self.final.namespaces["mnt"] = [NamespaceIdentity(1, 3)] * 3
        self.disputed()

    def test_user_namespace(self):
        self.final.namespaces["user"] = [NamespaceIdentity(1, 3)] * 3
        self.disputed()

    def test_uid_map(self):
        self.final.docs[1] = self.final.docs[4] = b"0 1 20\n"
        self.disputed()

    def test_gid_map(self):
        self.final.docs[2] = self.final.docs[5] = b"0 1 20\n"
        self.disputed()

    def test_profile_fields(self):
        for field in (b"Uid", b"Gid", b"Groups", b"CapEff", b"CapPrm", b"CapAmb", b"CapInh",
                      b"CapBnd", b"NoNewPrivs"):
            line = next(x for x in STATUS.splitlines() if x.startswith(field + b":"))
            for i in range(4 if field in (b"Uid", b"Gid") else 1):
                with self.subTest(field=field, index=i):
                    ops = Script()
                    docs = ops.samples[1].docs
                    values = line.split()
                    values[i + 1] = (b"0" if field == b"NoNewPrivs" else b"19")
                    docs[0] = docs[3] = STATUS.replace(line, b" ".join(values))
                    result, _ = sample(ops)
                    self.assertEqual([c.reason for c in result.findings], [DISPUTE])
                    self.assertFalse(result.observations)

    def test_wrong_expected_binding(self):
        other = replace(EXPECTED, uid=55)
        self.ops.credentials = lambda expected: acquire_credentials(other, operations=Credentials())
        self.disputed()
        self.assertFalse(self.ops.calls)

    def test_transient_initial_identity_mismatch(self):
        first = self.ops.samples[0]
        first.docs[0] = first.docs[3] = STATUS.replace(b"1100", b"99")
        self.disputed()
        self.assertFalse(self.ops.calls)

    def test_initial_profile_violation(self):
        for record in self.ops.samples:
            record.docs[0] = record.docs[3] = STATUS.replace(b"CapEff: 0", b"CapEff: 1")
        result, _ = sample(self.ops)
        self.assertFalse(self.ops.calls)
        self.assertFalse(result.observations)
        self.assertIs(result.findings[0].reason, Reason.SERVICE_PRIVILEGE_MISMATCH)

    def invalid_expected(self, expected):
        with DirectoryWalk(POLICY, operations=self.ops) as walk:
            result = acquire_directory_access(walk, expected, operations=self.ops)
        self.assertEqual(len(self.ops.samples), 2)
        self.assertFalse(self.ops.calls)
        self.assertFalse(result.consistent)
        self.assertIsNone(result.credentials)
        self.assertIs(result.findings[0].reason, Reason.SERVICE_IDENTITY_INVALID)
        self.assertIs(Report(result.findings).retry, Retry.OPERATOR)
        return result, walk.result

    def test_invalid_expected_without_native_credentials(self):
        result, _ = self.invalid_expected(replace(EXPECTED, uid=0))
        self.assertEqual(len(result.findings), 1)

    def test_invalid_expected_with_unavailable_root(self):
        self.ops.errors[0] = PermissionError(errno.EACCES, "private")
        result, _ = self.invalid_expected(replace(EXPECTED, gid=0))
        self.assertIs(result.findings[1].reason, Reason.EVIDENCE_UNAVAILABLE)

    def test_invalid_expected_with_disputed_walk(self):
        self.ops.info[90] = b"mnt_id: 99\n"
        result, final = self.invalid_expected(replace(EXPECTED, supplementary_gids=(0,)))
        self.assertIs(result.findings[1].retry, Retry.AUTOMATIC)
        self.assertIs(final.findings[0].reason, DISPUTE)
        report = Report(result.findings + final.findings)
        self.assertIs(report.retry, Retry.OPERATOR)
        self.assertIs(report.readiness, Readiness.BLOCKED)

    def test_invalid_expected_and_structural_cleanup_failure(self):
        self.ops.close_errors.add(100)
        result, final = self.invalid_expected(replace(EXPECTED, uid=0))
        self.assertIn(Reason.ACQUISITION_CLEANUP_FAILED, [c.reason for c in final.findings])
        self.assertIs(Report(result.findings + final.findings).retry, Retry.OPERATOR)

    def test_initial_unavailable(self):
        self.ops.samples[0].docs[0] = PermissionError()
        result, _ = sample(self.ops)
        self.assertFalse(result.consistent)
        self.assertFalse(self.ops.calls)

    def test_final_local_dispute(self):
        self.final.threads[1] += 1
        self.disputed()

    def test_final_cleanup_failures(self):
        self.final.close_errors = {1, 3}
        result, _ = sample(self.ops)
        self.assertFalse(result.observations)
        self.assertEqual([c.reason for c in result.findings], [Reason.ACQUISITION_CLEANUP_FAILED] * 2)


BINDING = (Fact.FINAL_ASSOCIATION, Fact.SERVICE_CONTEXT, Fact.ID_MAPPING)
ADMIN = BINDING + (Fact.POSIX_ACL,)


def evidence(r, index, role, facts=ADMIN):
    return tuple(WriteEvidence(r, r.observations[index], role, fact) for fact in facts)


def fallback():
    ops = Script()
    ops.metadata[2] = (stat.S_IFDIR | 0o700, 0, 0, (8, 1), 4)
    ops.info[2] = b"mnt_id: 10\n"
    ops.errors["readable"] = PermissionError(errno.EACCES, "private")
    for mode in (X, R, W):
        ops.answers[2, mode] = DENIED
    return ops


class ClassificationTests(unittest.TestCase):
    def setUp(self):
        self.r, self.final = sample(Script())
        self.facts = evidence(self.r, 0, Role.ANCESTOR)

    def test_no_native_promotion(self):
        self.assertIs(classify_write(self.r, 0, finalized=self.final), Access.DENIED)
        self.assertIs(self.r.observations[0].provisional.write, Access.DENIED)

    def test_independent_ancestor_corroboration(self):
        self.assertIs(classify_write(self.r, 0, self.facts, finalized=self.final),
                      Access.ADMIN_DENIED)

    def test_each_prerequisite_required(self):
        for item in self.facts:
            partial = tuple(f for f in self.facts if f is not item)
            self.assertIs(classify_write(self.r, 0, partial, finalized=self.final), Access.DENIED)

    def test_conflict(self):
        facts = evidence(self.r, 0, Role.ANCESTOR, ADMIN + (Fact.CONFLICT,))
        self.assertIs(classify_write(self.r, 0, facts, finalized=self.final), Access.UNKNOWN)

    def test_other_component_same_mount(self):
        self.assertIs(classify_write(self.r, 1, self.facts, finalized=self.final), Access.UNKNOWN)

    def test_archive_filesystem_cannot_corroborate_ancestor(self):
        archive = evidence(self.r, 2, Role.ARCHIVE)
        self.assertIs(classify_write(self.r, 0, self.facts[:-1] + archive[-1:],
                                     finalized=self.final), Access.UNKNOWN)

    def test_previous_sample_cannot_be_reused(self):
        r, final = sample(Script())
        self.assertEqual(r, self.r)
        self.assertIs(classify_write(r, 0, self.facts, finalized=final), Access.UNKNOWN)
        self.assertIs(classify_write(self.r, 0, self.facts, finalized=final), Access.UNKNOWN)

    def test_not_finalized(self):
        self.assertIs(classify_write(self.r, 0, self.facts), Access.UNKNOWN)

    def test_failed_structural_cleanup(self):
        ops = Script()
        ops.close_errors.add(90)
        r, final = sample(ops)
        self.assertTrue(r.consistent)
        self.assertFalse(final.consistent)
        facts = evidence(r, 0, Role.ANCESTOR)
        self.assertIs(classify_write(r, 0, facts, finalized=final), Access.UNKNOWN)

    def test_provisional_and_finalized(self):
        for i, raw in ((0, Access.DENIED), (2, Access.ALLOWED)):
            self.assertIs(self.r.observations[i].provisional.write, raw)
            self.assertIs(classify_write(self.r, i), Access.UNKNOWN)
            self.assertIs(classify_write(self.r, i, finalized=self.final), raw)

    def test_unrelated_equal_walk(self):
        _, other = sample(Script())
        self.assertEqual(self.final.evidence, other.evidence)
        self.assertIsNot(self.final.window, other.window)
        for i in (0, 2):
            self.assertIs(classify_write(self.r, i, finalized=other), Access.UNKNOWN)

    def test_metadata_reuse_across_walks(self):
        _, other = sample(Script())
        other = replace(other, evidence=self.final.evidence)
        for i, facts in ((0, self.facts), (2, ())):
            self.assertIs(other.evidence.components[i].metadata, self.r.observations[i].metadata)
            self.assertIs(classify_write(self.r, i, facts, finalized=other), Access.UNKNOWN)

    def test_window_contract(self):
        other, _ = sample(Script())
        self.assertIs(self.r.window, self.final.window)
        with self.assertRaises(AttributeError):
            self.r.window.value = 1
        with self.assertRaises(ValueError):
            replace(self.r, window=other.window)
        with self.assertRaises(ValueError):
            replace(self.r, observations=(*self.r.observations[:2], other.observations[2]))
        with self.assertRaises(ValueError):
            replace(self.final, window=None)

    def test_failed_cleanup_withholds_both_outcomes(self):
        ops = Script()
        ops.close_errors.add(0)
        r, final = sample(ops)
        for i in (0, 2):
            self.assertIs(classify_write(r, i, finalized=final), Access.UNKNOWN)
        facts = evidence(r, 0, Role.ANCESTOR, BINDING + (Fact.TEMPORARY_WRITE_RESTRICTION,))
        self.assertIs(classify_write(r, 0, facts, finalized=final), Access.UNKNOWN)

    def test_disputed_association_versus_incomplete_assurance(self):
        for i, role in ((0, Role.ANCESTOR), (2, Role.ARCHIVE)):
            conflict = evidence(self.r, i, role, (Fact.CONFLICT,))
            self.assertIs(classify_write(self.r, i, conflict, finalized=self.final), Access.UNKNOWN)
        partial = evidence(self.r, 0, Role.ANCESTOR, BINDING)
        self.assertIs(classify_write(self.r, 0, partial, finalized=self.final), Access.DENIED)

    def test_temporary_restriction_must_match_observed_denial(self):
        temporary = (Fact.TEMPORARY_WRITE_RESTRICTION,)
        for i, role in ((1, Role.ANCESTOR), (2, Role.ARCHIVE)):
            unrelated = evidence(self.r, i, role, temporary)
            self.assertIs(classify_write(self.r, 0, self.facts + unrelated,
                                         finalized=self.final), Access.UNKNOWN)
        contradicts_success = evidence(self.r, 2, Role.ARCHIVE, BINDING + temporary)
        self.assertIs(classify_write(self.r, 2, contradicts_success,
                                     finalized=self.final), Access.UNKNOWN)

    def test_conflicting_temporary_fallback_role(self):
        r, final = sample(fallback())
        facts = evidence(r, 2, Role.FALLBACK) + evidence(
            r, 2, Role.ARCHIVE, (Fact.TEMPORARY_WRITE_RESTRICTION,))
        self.assertIs(classify_write(r, 2, facts, finalized=final), Access.UNKNOWN)

    def test_exposed_fallback(self):
        r, final = sample(fallback())
        self.assertIs(classify_write(r, 2, finalized=final), Access.DENIED)
        facts = evidence(r, 2, Role.FALLBACK)
        self.assertIs(classify_write(r, 2, facts, finalized=final), Access.ADMIN_DENIED)

    def test_archive_denial(self):
        r, final = sample(fallback())
        facts = evidence(r, 2, Role.ARCHIVE)
        self.assertIs(classify_write(r, 2, facts, finalized=final), Access.DENIED)

    def test_contradictory_role(self):
        r, final = sample(fallback())
        facts = evidence(r, 2, Role.FALLBACK) + evidence(r, 2, Role.ARCHIVE)
        self.assertIs(classify_write(r, 2, facts, finalized=final), Access.UNKNOWN)

    def test_untrusted_owner_or_write_bits(self):
        for owner, bits in ((1001, 0o700), (0, 0o720), (0, 0o702)):
            ops = fallback()
            ops.metadata[2] = (stat.S_IFDIR | bits, owner, 0, (8, 1), 4)
            r, final = sample(ops)
            facts = evidence(r, 2, Role.FALLBACK)
            self.assertIs(classify_write(r, 2, facts, finalized=final), Access.DENIED)

    def test_allowed_never_promoted(self):
        facts = evidence(self.r, 2, Role.FALLBACK)
        self.assertIs(classify_write(self.r, 2, facts, finalized=self.final), Access.ALLOWED)

    def test_read_only_never_administrative(self):
        ops = Script()
        ops.answers[0, W] = (-1, errno.EROFS)
        r, final = sample(ops)
        facts = evidence(r, 0, Role.ANCESTOR)
        self.assertIs(classify_write(r, 0, facts, finalized=final), Access.DENIED)

    def test_temporary_requires_corroboration(self):
        for error in (errno.EACCES, errno.EROFS, errno.EPERM):
            ops = Script()
            ops.answers[0, W] = (-1, error)
            r, final = sample(ops)
            facts = evidence(r, 0, Role.ANCESTOR, BINDING + (Fact.TEMPORARY_WRITE_RESTRICTION,))
            expected = Access.UNKNOWN if error == errno.EPERM else Access.TEMPORARY_DENIED
            self.assertIs(classify_write(r, 0, facts, finalized=final), expected)

    def test_temporary_excludes_protection(self):
        facts = evidence(self.r, 0, Role.ANCESTOR, ADMIN + (Fact.TEMPORARY_WRITE_RESTRICTION,))
        self.assertIs(classify_write(self.r, 0, facts, finalized=self.final),
                      Access.TEMPORARY_DENIED)


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.r, _ = sample(Script())
        self.first = self.r.observations[0]

    def test_immutable(self):
        with self.assertRaises(FrozenInstanceError):
            self.r.consistent = False
        with self.assertRaises(FrozenInstanceError):
            self.first.write = Access.ADMIN_DENIED

    def test_types(self):
        for change in (dict(credentials=None), dict(consistent=1), dict(findings=[]),
                       dict(observations=[]), dict(observations=()), dict(findings=("x",))):
            with self.assertRaises(ValueError):
                replace(self.r, **change)

    def test_component_types(self):
        for change in (dict(metadata=None), dict(index=True), dict(index=-1), dict(index=32),
                       dict(write=Access.ADMIN_DENIED), dict(search=Probe.READ_ONLY),
                       dict(read=Probe.READ_ONLY), dict(metadata=replace(self.first.metadata,
                                                                         mount_id=None))):
            with self.assertRaises(ValueError):
                replace(self.first, **change)

    def test_order(self):
        for parts in (self.r.observations[1:], (self.first, self.first),
                      (self.first, replace(self.first, index=1))):
            with self.assertRaises(ValueError):
                replace(self.r, observations=parts)

    def test_stop_boundary(self):
        for first in (replace(self.first, search=Probe.DENIED),
                      replace(self.first, write=Probe.ALLOWED), replace(self.first, read=Probe.UNKNOWN)):
            with self.assertRaises(ValueError):
                replace(self.r, observations=(first, *self.r.observations[1:]))

    def test_disputed_requires_failure(self):
        with self.assertRaises(ValueError):
            AccessAcquisition(None, (), False, ())

    def test_disputed_strips_credentials_and_observations(self):
        issues = (Check(DISPUTE, Readiness.UNKNOWN, Retry.AUTOMATIC),)
        for credentials, parts in ((self.r.credentials, ()), (None, (self.first,))):
            with self.assertRaises(ValueError):
                AccessAcquisition(credentials, parts, False, issues)

    def test_unrelated_or_affirmative(self):
        for c in (Check(Reason.UUID_INVALID, Readiness.UNKNOWN, Retry.OPERATOR),
                  Check(Reason.DIRECTORY_SAFETY_VALID, Readiness.READY, Retry.NONE)):
            with self.assertRaises(ValueError):
                AccessAcquisition(None, (), False, (c,))
            with self.assertRaises(ValueError):
                replace(self.r, findings=(c,))

    def test_wrong_binding(self):
        for role in (Role.ARCHIVE, Role.FALLBACK):
            with self.assertRaises(ValueError):
                WriteEvidence(self.r, self.first, role, Fact.ID_MAPPING)
        with self.assertRaises(ValueError):
            WriteEvidence(self.r, replace(self.first), Role.ANCESTOR, Fact.ID_MAPPING)

    def test_no_boolean_override(self):
        with self.assertRaises(ValueError):
            classify_write(self.r, 0, (True,))
        with self.assertRaises(ValueError):
            WriteEvidence(self.r, self.first, Role.ANCESTOR, True)
