"""Scripted Linux observations only. No host mounts or descriptors are inspected."""

from contextlib import ExitStack
from dataclasses import FrozenInstanceError, replace
import errno
import fcntl
from pathlib import Path
import stat
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from uci_monitor.deployment import Check, DeploymentPolicy, Readiness, Reason, Report, Retry
from uci_monitor.directory_safety import (
    Access, ComponentStatus, DirectoryAccess, DirectoryComponent, DirectoryMetadata,
    DirectorySafetyEvidence, ServiceIdentity,
)
from uci_monitor.linux_mounts import IdentityAcquisition, _Descriptor, _Linux, acquire_storage_identity
from uci_monitor.storage_capacity import CapacityEvidence, CapacityMeasurement
from uci_monitor.storage_identity import (
    Acquisition, StorageIdentityEvidence, UUIDEvidence, evaluate_storage_identity,
)
from uci_monitor.storage_readiness import StorageEvidence, evaluate_storage_readiness


PATH = Path("/example/data")
UUID = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
POLICY = DeploymentPolicy(PATH, PATH, "ext4", UUID, 4096, 10)
ROOT_POLICY = replace(POLICY, mountpoint=Path("/"))
ROOT = b"10 1 8:1 / / rw - ext4 PRIVATE rw\n"
DATA = b"20 10 8:2 / /example/data rw - ext4 disk rw\n"
TABLE = ROOT + DATA
OTHER = b"30 10 8:3 / /example/database rw - ext4 other rw\n"
STACK = b"40 20 8:4 / /example/data rw - ext4 stacked rw\n"
INFO = b"pos:\t0\nflags:\t0100000\nmnt_id:\t20\nino:\t123\n"
FD = _Descriptor((8, 2), 123, stat.S_IFDIR, 0)
ROOT_FD = replace(FD, device=(8, 1))
MOUNT = "/proc/thread-self/mountinfo"
FDINFO = "/proc/thread-self/fdinfo/"
LIMIT = 4 * 1024 * 1024


def take(sequence):
    item = sequence.pop(0) if len(sequence) > 1 else sequence[0]
    if isinstance(item, BaseException):
        raise item
    return item


class Script:
    def __init__(self, tables=(TABLE,), infos=(INFO,), descriptors=(FD,)):
        self.tables = list(tables)
        self.infos = list(infos)
        self.descriptors = list(descriptors)
        self.namespaces = [(4, 5)]
        self.paths = []
        self.opened = []
        self.closed = []
        self.closing_errors = set()
        self.borrowed = []
        self.read_sizes = []
        self.interruptions = 0
        self.chunk_size = 65536
        self.platform_ok = True
        self.facility_ok = True

    def supported(self):
        return self.platform_ok

    def descriptor_supported(self):
        return self.facility_ok

    def uuid_supported(self):
        return True

    def get_uuid(self, fd, buffer):
        # Exercise the original mount-only expectations with a transient failure.
        raise OSError(errno.EAGAIN, "PRIVATE")

    def namespace(self):
        return take(self.namespaces)

    def descriptor(self, fd):
        self.borrowed.append(fd)
        return take(self.descriptors)

    def open_source(self, path):
        self.paths.append(path)
        self.data = take(self.tables if path == MOUNT else self.infos)
        fd = 100 + len(self.opened)
        self.opened.append(fd)
        return fd

    def read(self, fd, size):
        assert fd == self.opened[-1] and fd not in self.closed
        self.read_sizes.append(size)
        if self.interruptions:
            self.interruptions -= 1
            raise InterruptedError("PRIVATE")
        n = min(size, self.chunk_size)
        chunk, self.data = self.data[:n], self.data[n:]
        return chunk

    def close(self, fd):
        self.closed.append(fd)
        if fd in self.closing_errors:
            raise OSError(errno.EIO, "PRIVATE")


class LinuxMountTests(unittest.TestCase):
    def observe(self, ops=None, fd=7, policy=POLICY):
        ops = ops or Script()
        try:
            result = acquire_storage_identity(policy, fd, operations=ops)
        finally:
            self.assertEqual(ops.closed, ops.opened)
            self.assertNotIn(fd, ops.closed)
        self.assertIsNone(result.evidence.uuid)
        self.assertNotEqual(evaluate_storage_identity(policy, result.evidence).readiness,
                            Readiness.READY)
        return result

    def failure(self, ops, reason, retry=Retry.AUTOMATIC, fd=7):
        result = self.observe(ops, fd)
        self.assertFalse(result.consistent)
        self.assertIn(Check(reason, Readiness.UNKNOWN, retry), result.findings)
        self.assertNotEqual(result.evidence.acquisition, Acquisition.COMPLETE)
        self.assertEqual(result.evidence.mountinfo, "")
        self.assertIsNone(result.evidence.effective_mount_id)
        self.assertEqual(evaluate_storage_identity(POLICY, result.evidence).readiness,
                         Readiness.UNKNOWN)
        return result

    def assert_reason(self, result, reason, policy=POLICY):
        self.assertTrue(result.consistent)
        self.assertEqual(result.findings, ())
        self.assertEqual(result.evidence.acquisition, Acquisition.COMPLETE)
        self.assertEqual([c.reason for c in evaluate_storage_identity(policy, result.evidence).checks],
                         [reason])

    def test_descriptor_and_thread_specific_sources(self):
        ops = Script()
        result = self.observe(ops, fd=0)
        self.assertEqual(ops.paths, [MOUNT, FDINFO + "0", MOUNT, FDINFO + "0"])
        self.assertEqual(ops.borrowed, [0, 0])
        self.assertEqual(result.evidence.effective_mount_id, 20)
        self.assert_reason(result, Reason.UUID_UNAVAILABLE)

    def test_root_backed(self):
        ops = Script((ROOT,), (b"mnt_id: 10\n",), (ROOT_FD,))
        self.assert_reason(self.observe(ops, policy=ROOT_POLICY), Reason.UUID_UNAVAILABLE, ROOT_POLICY)

    def test_topology_only_absence(self):
        ops = Script((ROOT,))
        result = self.observe(ops, None)
        self.assert_reason(result, Reason.MOUNT_ABSENT)
        self.assertEqual(ops.paths, [MOUNT, MOUNT])
        self.assertFalse(ops.borrowed)

    def test_fallback_descriptor(self):
        ops = Script((ROOT,), (b"mnt_id: 10\n",), (ROOT_FD,))
        self.assert_reason(self.observe(ops), Reason.MOUNT_ABSENT)

    def test_no_descriptor_on_mounted_archive(self):
        self.assert_reason(self.observe(fd=None), Reason.EVIDENCE_UNAVAILABLE)

    def test_no_descriptor_on_root(self):
        result = self.observe(Script((ROOT,)), None, ROOT_POLICY)
        self.assert_reason(result, Reason.EVIDENCE_UNAVAILABLE, ROOT_POLICY)

    def test_missing_descriptor_cannot_establish_absence_after_change(self):
        self.failure(Script((ROOT, TABLE)), Reason.EVIDENCE_INCONSISTENT, fd=None)

    def test_invalid_descriptor_argument(self):
        for fd in (True, -1, 0.5, "PRIVATE", 2**31):
            with self.assertRaisesRegex(ValueError, "^Invalid borrowed descriptor$"):
                self.observe(fd=fd)

    def test_platform_unsupported_without_native_operations(self):
        ops = Script()
        ops.platform_ok = False
        result = self.failure(ops, Reason.NATIVE_PLATFORM_UNSUPPORTED, Retry.OPERATOR)
        self.assertEqual(result.evidence.acquisition, Acquisition.UNAVAILABLE)
        self.assertFalse(ops.paths)

    def test_missing_facility(self):
        ops = Script()
        ops.facility_ok = False
        self.failure(ops, Reason.NATIVE_FACILITY_UNSUPPORTED, Retry.OPERATOR)

    def test_stable_unsuitable_descriptor(self):
        for item in (replace(FD, kind=stat.S_IFREG), replace(FD, access_mode=1),
                     replace(FD, access_mode=2), replace(FD, access_mode=0x200000)):
            self.failure(Script(descriptors=(item,)), Reason.EVIDENCE_UNAVAILABLE, Retry.OPERATOR)

    def test_unsuitable_descriptor_changes(self):
        self.failure(Script(descriptors=(replace(FD, kind=stat.S_IFREG), FD)),
                     Reason.EVIDENCE_INCONSISTENT)

    def test_fragmented_reads(self):
        ops = Script()
        ops.chunk_size = 1
        self.assert_reason(self.observe(ops), Reason.UUID_UNAVAILABLE)
        self.assertLessEqual(max(ops.read_sizes), 65536)

    def test_three_interruptions(self):
        ops = Script()
        ops.interruptions = 3
        self.assert_reason(self.observe(ops), Reason.UUID_UNAVAILABLE)

    def test_interruption_exhaustion(self):
        ops = Script()
        ops.interruptions = 4
        self.failure(ops, Reason.EVIDENCE_UNAVAILABLE)
        self.assertEqual(len(ops.read_sizes), 4)

    def test_attempt_limit_even_without_byte_limit(self):
        ops = Script((b"x" * 4096 + b"\n",))
        ops.chunk_size = 1
        self.failure(ops, Reason.ACQUISITION_LIMIT_EXCEEDED, Retry.OPERATOR)
        self.assertEqual(len(ops.read_sizes), 4096)

    def test_exact_mountinfo_limit_requires_eof(self):
        table = TABLE[:-1] + b"," + b"x" * (LIMIT - len(TABLE) - 1) + b"\n"
        ops = Script((table,))
        self.assert_reason(self.observe(ops), Reason.UUID_UNAVAILABLE)
        self.assertEqual(ops.read_sizes.count(1), 2)
        self.assertEqual(max(ops.read_sizes), 65536)

    def test_oversized_mountinfo(self):
        ops = Script((ROOT + b"x" * (LIMIT - len(ROOT)) + b"\n",))
        self.failure(ops, Reason.ACQUISITION_LIMIT_EXCEEDED, Retry.OPERATOR, None)

    def test_fdinfo_limit(self):
        info = INFO + b"x" * (65536 - len(INFO) - 1) + b"\n"
        self.assert_reason(self.observe(Script(infos=(info,))), Reason.UUID_UNAVAILABLE)
        self.failure(Script(infos=(info + b"\n",)), Reason.ACQUISITION_LIMIT_EXCEEDED,
                     Retry.OPERATOR)

    def test_missing_mount_framing(self):
        for text in (ROOT[:-1], b""):
            self.failure(Script((text,)), Reason.EVIDENCE_UNAVAILABLE, fd=None)

    def test_truncated_second_table(self):
        self.failure(Script((ROOT, ROOT[:-1])), Reason.EVIDENCE_UNAVAILABLE, fd=None)

    def test_complete_malformed_table_preserved(self):
        for text in (ROOT + b"malformed\n", ROOT + b"\0\n", ROOT + ROOT):
            self.assert_reason(self.observe(Script((text,)), None), Reason.MOUNTINFO_INVALID)

    def test_malformed_then_valid(self):
        self.failure(Script((b"bad\n", ROOT)), Reason.EVIDENCE_INCONSISTENT, fd=None)

    def test_utf8_and_escaped_paths(self):
        policy = replace(POLICY, mountpoint=Path("/example/é data"),
                         archive_directory=Path("/example/é data"))
        text = TABLE.replace(b"/example/data", "/example/é\\040data".encode())
        self.assert_reason(self.observe(Script((text,)), policy=policy),
                           Reason.UUID_UNAVAILABLE, policy)

    def test_unsupported_encoding(self):
        for ops in (Script((ROOT + b"\xff\n",)), Script(infos=(INFO + b"\xff\n",))):
            self.failure(ops, Reason.EVIDENCE_UNAVAILABLE, Retry.OPERATOR)

    def test_missing_or_malformed_fdinfo(self):
        for value in (b"ino: 20", b"mnt_id: 0", b"mnt_id: 2a", b"mnt_id: -1",
                      b"mnt_id: 20 garbage", b"mnt_id: 0x14", b"mnt_id: 2147483648",
                      b"mnt_id: 00000000020", b"other_mnt_id: 20", b"mnt_id: 20\0"):
            with self.subTest(value=value):
                self.failure(Script(infos=(value + b"\n",)), Reason.FDINFO_INVALID, Retry.OPERATOR)

    def test_duplicate_fdinfo(self):
        for duplicate in (b"mnt_id: 20\n", b"mnt_id: 30\n", b" mnt_id: 20\n"):
            self.failure(Script(infos=(INFO + duplicate,)), Reason.FDINFO_INVALID, Retry.OPERATOR)

    def test_incomplete_fdinfo(self):
        self.failure(Script(infos=(INFO[:-1],)), Reason.EVIDENCE_UNAVAILABLE)

    def test_mismatched_device(self):
        self.failure(Script(descriptors=(ROOT_FD,)), Reason.EVIDENCE_INCONSISTENT)

    def test_unrelated_descriptor_mount(self):
        ops = Script((TABLE + OTHER,), (b"mnt_id: 30\n",), (replace(FD, device=(8, 3)),))
        self.failure(ops, Reason.EVIDENCE_INCONSISTENT)

    def test_descriptor_points_at_covered_root(self):
        self.failure(Script(infos=(b"mnt_id: 10\n",), descriptors=(ROOT_FD,)),
                     Reason.EVIDENCE_INCONSISTENT)

    def test_descriptor_mount_missing(self):
        self.failure(Script((ROOT,)), Reason.EVIDENCE_INCONSISTENT)

    def test_fdinfo_changed(self):
        self.failure(Script(infos=(INFO, b"mnt_id: 10\n")), Reason.EVIDENCE_INCONSISTENT)

    def test_descriptor_replaced(self):
        for item in (replace(FD, inode=124), ROOT_FD, replace(FD, kind=stat.S_IFLNK),
                     replace(FD, access_mode=2)):
            self.failure(Script(descriptors=(FD, item)), Reason.EVIDENCE_INCONSISTENT)

    def test_namespace_changed(self):
        ops = Script()
        ops.namespaces.append((4, 6))
        self.failure(ops, Reason.EVIDENCE_INCONSISTENT)

    def test_stacked_mount_introduced_or_removed(self):
        for tables in ((TABLE, TABLE + STACK), (TABLE + STACK, TABLE)):
            self.failure(Script(tables), Reason.EVIDENCE_INCONSISTENT)

    def test_stable_stack_stays_ambiguous(self):
        self.assert_reason(self.observe(Script((TABLE + STACK,))), Reason.MOUNT_AMBIGUOUS)

    def test_changed_mount_parent(self):
        self.failure(Script((TABLE, TABLE.replace(b"20 10", b"20 11"))),
                     Reason.EVIDENCE_INCONSISTENT)

    def test_changed_ancestor(self):
        self.failure(Script((TABLE, TABLE.replace(b"8:1", b"8:9"))), Reason.EVIDENCE_INCONSISTENT)

    def test_descriptor_mount_disappears(self):
        self.failure(Script((TABLE, ROOT)), Reason.EVIDENCE_INCONSISTENT)

    def test_intervening_mount_appears(self):
        parent = b"50 10 8:5 / /example rw - ext4 extra rw\n"
        self.failure(Script((TABLE, TABLE + parent)), Reason.EVIDENCE_INCONSISTENT)

    def test_archive_coverage_changes(self):
        self.failure(Script((TABLE, TABLE.replace(b"/example/data ", b"/example/database "))),
                     Reason.EVIDENCE_INCONSISTENT)

    def test_unrelated_changes_and_reordering(self):
        self.assert_reason(self.observe(Script((TABLE, DATA + OTHER + ROOT))),
                           Reason.UUID_UNAVAILABLE)

    def test_ambiguous_errno_does_not_establish_permanence(self):
        for code in (errno.EACCES, errno.EPERM, errno.EINVAL, errno.ENOENT, errno.EIO):
            self.failure(Script(infos=(OSError(code, "PRIVATE"),)), Reason.EVIDENCE_UNAVAILABLE)

    def test_bad_fd_lifetime(self):
        self.failure(Script(descriptors=(FD, OSError(errno.EBADF, "PRIVATE"))),
                     Reason.EVIDENCE_INCONSISTENT)

    def test_close_failure_voids_evidence(self):
        ops = Script()
        ops.closing_errors = {100, 102}
        result = self.failure(ops, Reason.ACQUISITION_CLEANUP_FAILED, Retry.OPERATOR)
        self.assertEqual(len(result.findings), 2)

    def test_close_and_read_failures_preserved(self):
        ops = Script()
        ops.closing_errors = {100}
        ops.interruptions = 4
        result = self.failure(ops, Reason.ACQUISITION_CLEANUP_FAILED, Retry.OPERATOR)
        self.assertEqual(len(result.findings), 2)

    def test_unexpected_errors_propagate_after_cleanup(self):
        ops = Script()
        with patch.object(ops, "read", side_effect=RuntimeError("fixture defect")):
            with self.assertRaises(RuntimeError):
                self.observe(ops)
        self.assertEqual(ops.closed, [100])

    def test_immutable_and_sanitized(self):
        result = self.failure(Script((OSError(errno.EIO, "PRIVATE"),)), Reason.EVIDENCE_UNAVAILABLE)
        with self.assertRaises(FrozenInstanceError):
            result.consistent = True
        for secret in ("PRIVATE", str(PATH), UUID, "/proc/"):
            self.assertNotIn(secret, repr(result) + repr(result.findings))

    def test_cannot_wrap_stale_or_unassociated_uuid_evidence(self):
        valid = StorageIdentityEvidence(Acquisition.COMPLETE, PATH, TABLE.decode(), 20)
        with self.assertRaises(ValueError):
            IdentityAcquisition(valid, False)
        with self.assertRaises(ValueError):
            IdentityAcquisition(replace(valid, uuid=UUIDEvidence((8, 1), UUID)), True)
        with self.assertRaises(ValueError):
            IdentityAcquisition(valid, True, (Check(Reason.CONFIG_VALID, Readiness.READY, Retry.NONE),))

    def test_integrated_dispute(self):
        result = self.failure(Script((TABLE, ROOT)), Reason.EVIDENCE_INCONSISTENT)
        directory = DirectorySafetyEvidence(Acquisition.UNAVAILABLE, PATH, None, False, ())
        capacity = CapacityEvidence(Acquisition.UNAVAILABLE, PATH, False)
        bundle = StorageEvidence(result.evidence, directory, capacity, result.consistent)
        report = evaluate_storage_readiness(POLICY, ServiceIdentity(1, 2, ()), bundle)
        self.assertEqual(report.checks, result.findings)

    def test_injection_boundary(self):
        with ExitStack() as stack:
            for target in ("os.open", "os.stat", "os.fstat", "os.read", "os.close", "fcntl.fcntl",
                           "fcntl.ioctl", "builtins.open", "subprocess.Popen", "socket.socket"):
                stack.enter_context(patch(target, side_effect=AssertionError(target)))
            self.assert_reason(self.observe(), Reason.UUID_UNAVAILABLE)

    def test_default_adapter_rejects_unsupported_platform_before_io(self):
        with patch("sys.platform", "darwin"), patch("os.stat", side_effect=AssertionError), \
                patch("os.open", side_effect=AssertionError):
            result = acquire_storage_identity(POLICY, 7)
        self.assertEqual(result.findings, (
            Check(Reason.NATIVE_PLATFORM_UNSUPPORTED, Readiness.UNKNOWN, Retry.OPERATOR),))

    def test_linux_adapter_only_uses_read_only_thread_sources(self):
        import os
        from unittest.mock import call

        ns = SimpleNamespace(st_dev=4, st_ino=5)
        info = SimpleNamespace(st_dev=999, st_ino=123, st_mode=stat.S_IFDIR | 0o700)
        with ExitStack() as stack:
            def mock(name, **kwargs):
                return stack.enter_context(patch(name, **kwargs))

            mock("sys.platform", new="linux")
            mock("os.O_PATH", new=0x200000, create=True)
            namespaces = mock("os.stat", return_value=ns)
            opened = mock("os.open", side_effect=[30, 31, 32, 33])
            mock("os.read", side_effect=[TABLE, b"", INFO, b"", TABLE, b"", INFO, b""])
            closed = mock("os.close")
            descriptors = mock("os.fstat", return_value=info)
            mock("os.major", return_value=8)
            mock("os.minor", return_value=2)
            flags = mock("fcntl.fcntl", return_value=os.O_RDONLY)
            mock("os.uname", return_value=SimpleNamespace(machine="aarch64"))
            mock("fcntl.ioctl", side_effect=OSError(errno.EAGAIN, "PRIVATE"))
            result = acquire_storage_identity(POLICY, 0)
        self.assert_reason(result, Reason.UUID_UNAVAILABLE)
        self.assertEqual(namespaces.call_args_list, [call("/proc/thread-self/ns/mnt")] * 2)
        self.assertEqual(opened.call_args_list, [call(p, os.O_RDONLY | os.O_CLOEXEC)
                                                for p in (MOUNT, FDINFO + "0")] * 2)
        self.assertEqual(descriptors.call_args_list, [call(0)] * 2)
        self.assertEqual(flags.call_args_list, [call(0, fcntl.F_GETFL)] * 2)
        self.assertEqual(closed.call_args_list, [call(i) for i in range(30, 34)])

    def test_initial_open_unavailable(self):
        ops = Script((PermissionError("PRIVATE"),))
        result = self.failure(ops, Reason.EVIDENCE_UNAVAILABLE)
        self.assertEqual(result.evidence.acquisition, Acquisition.UNAVAILABLE)

    def test_partial_table_read_error(self):
        ops = Script()
        with patch.object(ops, "read", side_effect=[ROOT, OSError(errno.EIO, "PRIVATE")]):
            result = self.failure(ops, Reason.EVIDENCE_UNAVAILABLE, fd=None)
        self.assertEqual(result.evidence.acquisition, Acquisition.INCOMPLETE)

    def test_namespace_lost_after_complete_table(self):
        ops = Script((ROOT,))
        ops.namespaces.append(PermissionError("PRIVATE"))
        self.failure(ops, Reason.EVIDENCE_UNAVAILABLE, fd=None)

    def test_stable_missing_mount_with_failed_cleanup(self):
        ops = Script((ROOT,))
        ops.closing_errors.add(101)
        self.failure(ops, Reason.ACQUISITION_CLEANUP_FAILED, Retry.OPERATOR, None)

    def test_stable_wrong_type_survives_unavailable_uuid(self):
        result = self.observe(Script((TABLE.replace(b"ext4 disk", b"xfs disk"),)))
        report = evaluate_storage_identity(POLICY, result.evidence)
        self.assertEqual(report.checks, (
            Check(Reason.FILESYSTEM_TYPE_MISMATCH, Readiness.BLOCKED, Retry.OPERATOR),
            Check(Reason.UUID_UNAVAILABLE, Readiness.UNKNOWN, Retry.AUTOMATIC),
        ))

    def test_consistent_requires_complete_without_findings(self):
        issue = Check(Reason.FDINFO_INVALID, Readiness.UNKNOWN, Retry.OPERATOR)
        for status in Acquisition:
            evidence = StorageIdentityEvidence(status, PATH)
            with self.assertRaises(ValueError):
                IdentityAcquisition(evidence, True, (issue,))
            if status is not Acquisition.COMPLETE:
                with self.assertRaises(ValueError):
                    IdentityAcquisition(evidence, True)

    def test_disputed_requires_sanitized_failure(self):
        evidence = StorageIdentityEvidence(Acquisition.INCOMPLETE, PATH)
        for findings in ((), ("PRIVATE",), (Check(Reason.CONFIG_VALID, Readiness.READY, Retry.NONE),),
                         (Check(Reason.UUID_INVALID, Readiness.UNKNOWN, Retry.OPERATOR),)):
            with self.assertRaises(ValueError):
                IdentityAcquisition(evidence, False, findings)

    def test_disputed_with_failure_still_rejects_authoritative_fields(self):
        issue = Check(Reason.EVIDENCE_INCONSISTENT, Readiness.UNKNOWN, Retry.AUTOMATIC)
        empty = StorageIdentityEvidence(Acquisition.INCOMPLETE, PATH)
        for evidence in (replace(empty, acquisition=Acquisition.COMPLETE),
                         replace(empty, mountinfo=ROOT.decode()),
                         replace(empty, effective_mount_id=20),
                         replace(empty, uuid=UUIDEvidence((8, 2), UUID))):
            with self.assertRaises(ValueError):
                IdentityAcquisition(evidence, False, (issue,))

    def test_complete_malformed_constructor_leaves_syntax_to_evaluator(self):
        evidence = StorageIdentityEvidence(Acquisition.COMPLETE, PATH, "bad\n")
        self.assert_reason(IdentityAcquisition(evidence, True), Reason.MOUNTINFO_INVALID)

    def test_final_missing_malformed_or_duplicate_id_is_disputed(self):
        for final in (b"ino: 123\n", b"mnt_id: 20 garbage\n", INFO + b"mnt_id: 20\n"):
            with self.subTest(final=final):
                result = self.failure(Script(infos=(INFO, final)), Reason.EVIDENCE_INCONSISTENT)
                self.assertEqual(len(result.findings), 1)

    def test_final_fdinfo_retains_read_failures(self):
        for final, reason in ((b"x" * 65537, Reason.ACQUISITION_LIMIT_EXCEEDED),
                              (b"mnt_id: \xff\n", Reason.EVIDENCE_UNAVAILABLE)):
            result = self.failure(Script(infos=(INFO, final)), reason, Retry.OPERATOR)
            self.assertEqual(len(result.findings), 1)

    def test_final_malformed_id_and_cleanup_failure(self):
        ops = Script(infos=(INFO, b"mnt_id: ?\n"))
        ops.closing_errors.add(103)
        result = self.failure(ops, Reason.EVIDENCE_INCONSISTENT)
        self.assertCountEqual(result.findings, (
            Check(Reason.EVIDENCE_INCONSISTENT, Readiness.UNKNOWN, Retry.AUTOMATIC),
            Check(Reason.ACQUISITION_CLEANUP_FAILED, Readiness.UNKNOWN, Retry.OPERATOR),
        ))

    def test_namespace_root_parent_becomes_visible(self):
        parent = b"1 9 8:3 / /outside rw - ext4 parent rw\n"
        self.failure(Script((TABLE, TABLE + parent)), Reason.EVIDENCE_INCONSISTENT)

    def test_noncovering_parent_record_changes(self):
        # Both snapshots are individually suspect. The changing parent record
        # must also invalidate the acquisition before standalone evaluation.
        parent = b"1 9 8:3 / /outside rw - ext4 parent rw\n"
        changed = parent.replace(b"8:3", b"8:4")
        self.failure(Script((TABLE + parent, TABLE + changed)), Reason.EVIDENCE_INCONSISTENT)

    def test_mount_and_superblock_option_changes_only(self):
        changed = TABLE.replace(b" rw -", b" ro,noatime -").replace(b" rw\n", b" rw,sync\n")
        self.assert_reason(self.observe(Script((TABLE, changed))), Reason.UUID_UNAVAILABLE)

    def test_initial_bad_descriptor_is_disputed(self):
        ops = Script(descriptors=(OSError(errno.EBADF, "PRIVATE"),))
        self.failure(ops, Reason.EVIDENCE_INCONSISTENT)
        self.assertEqual(ops.borrowed, [7])


# Asymmetric bytes catch both UUID field swapping and accidental bytes_le conversion.
RAW = bytes.fromhex("0123456789abcdef1032547698badcfe")
CANONICAL = "01234567-89ab-cdef-1032-547698badcfe"
MATCH = replace(POLICY, filesystem_uuid=CANONICAL)
RESPONSE = b"\x10" + RAW


class UUIDScript(Script):
    def __init__(self, *args, response=RESPONSE, result=0, **kwargs):
        super().__init__(*args, **kwargs)
        self.response = response
        self.result = result
        self.queries = []

    def get_uuid(self, fd, buffer):
        self.queries.append((fd, bytes(buffer), tuple(self.paths), tuple(self.borrowed)))
        if isinstance(self.response, BaseException):
            raise self.response
        buffer[:] = self.response
        return self.result


class LinuxUUIDTests(unittest.TestCase):
    def observe(self, ops, fd=7, policy=MATCH):
        try:
            return acquire_storage_identity(policy, fd, operations=ops)
        finally:
            self.assertNotIn(fd, ops.closed)
            self.assertEqual(ops.closed, ops.opened)
            self.assertLessEqual(len(ops.queries), 1)

    def disputed(self, ops):
        result = self.observe(ops)
        self.assertEqual(len(ops.queries), 1)
        self.assertFalse(result.consistent)
        self.assertEqual(result.evidence, StorageIdentityEvidence(Acquisition.INCOMPLETE, PATH))
        self.assertEqual(evaluate_storage_identity(POLICY, result.evidence).readiness,
                         Readiness.UNKNOWN)
        self.assertNotIn(Reason.UUID_MISMATCH, [c.reason for c in result.findings])
        return result

    def uuid_failure(self, ops, reason):
        result = self.observe(ops)
        self.assertTrue(result.consistent)
        self.assertEqual(result.evidence, StorageIdentityEvidence(
            Acquisition.COMPLETE, PATH, TABLE.decode(), 20))
        self.assertEqual(result.findings, (Check(reason, Readiness.UNKNOWN, Retry.OPERATOR),))
        nested = evaluate_storage_identity(MATCH, result.evidence)
        self.assertEqual(nested.checks, (Check(Reason.UUID_UNAVAILABLE, Readiness.UNKNOWN,
                                              Retry.AUTOMATIC),))
        self.assertEqual(result.identity_report(MATCH).retry, Retry.OPERATOR)
        return result

    def test_ioctl_encoding_mutation_and_same_borrowed_fd(self):
        def ioctl(fd, request, buffer, mutate):
            self.assertEqual((fd, request), (0, 0x80111500))
            self.assertIs(mutate, True)
            self.assertIsInstance(buffer, bytearray)
            self.assertEqual(bytes(buffer), bytes(17))
            buffer[:] = RESPONSE
            return 0

        ops = UUIDScript()
        with patch.object(ops, "get_uuid", _Linux.get_uuid), patch.object(
                fcntl, "ioctl", side_effect=ioctl) as query:
            result = self.observe(ops, fd=0)
        query.assert_called_once()
        self.assertEqual(result.evidence.uuid, UUIDEvidence((8, 2), CANONICAL))
        self.assertEqual(result.identity_report(MATCH).readiness, Readiness.READY)

    def test_one_query_inside_revalidation_window(self):
        ops = UUIDScript()
        result = self.observe(ops, fd=0)
        self.assertEqual(ops.queries, [(0, bytes(17), (MOUNT, FDINFO + "0"), (0,))])
        self.assertEqual(ops.borrowed, [0, 0])
        self.assertEqual(ops.paths, [MOUNT, FDINFO + "0"] * 2)
        self.assertEqual(result.findings, ())
        self.assertEqual(result.evidence.uuid.value, CANONICAL)

    def test_aarch64_abi_guard(self):
        for machine, size, order, supported in (
            ("aarch64", 8, "little", True), ("x86_64", 8, "little", False),
            ("aarch64", 4, "little", False), ("aarch64", 8, "big", False),
        ):
            with patch("os.uname", return_value=SimpleNamespace(machine=machine)), \
                    patch("struct.calcsize", return_value=size), patch("sys.byteorder", order):
                self.assertIs(_Linux.uuid_supported(), supported)

    def test_unsupported_abi_keeps_mount(self):
        ops = UUIDScript()
        with patch.object(ops, "uuid_supported", return_value=False):
            self.uuid_failure(ops, Reason.NATIVE_FACILITY_UNSUPPORTED)
        self.assertFalse(ops.queries)

    def test_unsupported_platform_skips_ioctl(self):
        ops = UUIDScript()
        ops.platform_ok = False
        result = self.observe(ops)
        self.assertFalse(ops.queries)
        self.assertEqual(result.findings[0].reason, Reason.NATIVE_PLATFORM_UNSUPPORTED)

    def test_root_mount_descriptor_association(self):
        policy = replace(MATCH, mountpoint=Path("/"))
        ops = UUIDScript((ROOT,), (b"mnt_id: 10\n",), (ROOT_FD,))
        result = self.observe(ops, policy=policy)
        self.assertEqual(result.evidence.uuid, UUIDEvidence((8, 1), CANONICAL))
        self.assertEqual(evaluate_storage_identity(policy, result.evidence).readiness, Readiness.READY)

    def test_policy_mismatch_keeps_observed_value(self):
        result = self.observe(UUIDScript(), policy=POLICY)
        self.assertEqual(result.evidence.uuid.value, CANONICAL)
        self.assertEqual(result.identity_report(POLICY).checks, (
            Check(Reason.UUID_MISMATCH, Readiness.BLOCKED, Retry.OPERATOR),))

    def test_no_descriptor_or_absent_mount(self):
        for ops, fd, reason in ((UUIDScript(), None, Reason.EVIDENCE_UNAVAILABLE),
                                (UUIDScript((ROOT,)), None, Reason.MOUNT_ABSENT),
                                (UUIDScript((ROOT,), (b"mnt_id: 10\n",), (ROOT_FD,)),
                                 7, Reason.MOUNT_ABSENT)):
            result = self.observe(ops, fd)
            self.assertFalse(ops.queries)
            self.assertEqual(result.identity_report(MATCH).checks[0].reason, reason)

    def test_wrong_type_ambiguous_mount_and_device_conflict_skip_query(self):
        for ops in (UUIDScript((TABLE.replace(b"ext4 disk", b"xfs disk"),)),
                    UUIDScript((TABLE + STACK,)), UUIDScript(descriptors=(ROOT_FD,))):
            result = self.observe(ops)
            self.assertFalse(ops.queries)
            self.assertNotEqual(result.identity_report(MATCH).readiness, Readiness.READY)

    def test_invalid_length_byte(self):
        for length in (0, 1, 15, 17, 255):
            self.uuid_failure(UUIDScript(response=bytes([length]) + RAW), Reason.UUID_INVALID)

    def test_nil_response(self):
        self.uuid_failure(UUIDScript(response=b"\x10" + bytes(16)), Reason.UUID_INVALID)

    def test_malformed_buffer_sizes(self):
        for response in (b"", RESPONSE[:-1], RESPONSE + b"x"):
            self.uuid_failure(UUIDScript(response=response), Reason.UUID_INVALID)

    def test_unexpected_ioctl_return(self):
        for result in (False, 1, -1, b"", None):
            self.uuid_failure(UUIDScript(result=result), Reason.UUID_INVALID)

    def test_unavailable_ioctl(self):
        for code in (errno.ENOTTY, errno.EOPNOTSUPP, errno.ENOSYS):
            self.uuid_failure(UUIDScript(response=OSError(code, "PRIVATE")),
                              Reason.NATIVE_FACILITY_UNSUPPORTED)

    def test_permission_and_transient_failures_preserve_mount(self):
        for code in (errno.EPERM, errno.EACCES, errno.EAGAIN, errno.EIO, errno.EINTR, errno.EINVAL):
            result = self.observe(UUIDScript(response=OSError(code, "PRIVATE")))
            self.assertTrue(result.consistent)
            self.assertEqual(result.findings, ())
            self.assertEqual(result.evidence.effective_mount_id, 20)
            self.assertEqual(result.identity_report(MATCH).checks, (
                Check(Reason.UUID_UNAVAILABLE, Readiness.UNKNOWN, Retry.AUTOMATIC),))

    def test_uuid_failure_retains_independent_mount_violation(self):
        table = TABLE.replace(b"8:2 / ", b"8:2 /subdir ")
        result = self.observe(UUIDScript((table,), response=OSError(errno.ENOTTY, "PRIVATE")))
        report = result.identity_report(MATCH)
        self.assertEqual(report.readiness, Readiness.BLOCKED)
        self.assertEqual(report.retry, Retry.OPERATOR)
        self.assertCountEqual([c.reason for c in report.checks], [
            Reason.MOUNT_SUBDIRECTORY, Reason.UUID_UNAVAILABLE, Reason.NATIVE_FACILITY_UNSUPPORTED])

    def test_descriptor_lifetime_errno(self):
        for code in (errno.EBADF, errno.ESTALE, errno.ENODEV):
            result = self.disputed(UUIDScript(response=OSError(code, "PRIVATE")))
            self.assertEqual(result.findings[0].reason, Reason.EVIDENCE_INCONSISTENT)

    def test_success_then_descriptor_change(self):
        for changed in (ROOT_FD, replace(FD, inode=42), replace(FD, access_mode=2)):
            self.disputed(UUIDScript(descriptors=(FD, changed)))

    def test_success_then_namespace_change(self):
        ops = UUIDScript()
        ops.namespaces.append((4, 6))
        self.disputed(ops)

    def test_success_then_mount_replacement_or_absence(self):
        for table in (ROOT, TABLE + STACK, TABLE.replace(b"8:2", b"8:3")):
            self.disputed(UUIDScript((TABLE, table)))

    def test_success_then_fdinfo_change(self):
        self.disputed(UUIDScript(infos=(INFO, b"mnt_id: 10\n")))

    def test_success_then_cleanup_failure(self):
        ops = UUIDScript()
        ops.closing_errors.add(103)
        result = self.disputed(ops)
        self.assertEqual(result.findings[0].reason, Reason.ACQUISITION_CLEANUP_FAILED)

    def test_operator_finding_survives_revalidation_failure(self):
        result = self.disputed(UUIDScript((TABLE, ROOT), response=b"bad"))
        self.assertEqual(result.identity_report(MATCH).retry, Retry.OPERATOR)
        self.assertCountEqual([c.reason for c in result.findings],
                              [Reason.EVIDENCE_INCONSISTENT, Reason.UUID_INVALID])

    def test_unexpected_exception_propagates(self):
        ops = UUIDScript(response=RuntimeError("fixture defect"))
        with self.assertRaises(RuntimeError):
            self.observe(ops)
        self.assertEqual(ops.closed, [100, 101])

    def test_wrapper_rejects_invalid_uuid_associations(self):
        good = self.observe(UUIDScript()).evidence
        for bad in (replace(good, effective_mount_id=None), replace(good, effective_mount_id=10),
                    replace(good, mountinfo=ROOT.decode()), replace(good, mountinfo="bad\n"),
                    replace(good, mountinfo=good.mountinfo[:-1]),
                    replace(good, uuid=UUIDEvidence((8, 3), CANONICAL)),
                    replace(good, uuid=UUIDEvidence((8, 2), CANONICAL.upper())),
                    replace(good, uuid=UUIDEvidence((8, 2), "PRIVATE")),
                    replace(good, uuid=UUIDEvidence((8, 2), "00000000-0000-0000-0000-000000000000"))):
            with self.assertRaises(ValueError):
                IdentityAcquisition(bad, True)

    def test_wrapper_rejects_mixed_success_and_failure(self):
        good = self.observe(UUIDScript()).evidence
        invalid = Check(Reason.UUID_INVALID, Readiness.UNKNOWN, Retry.OPERATOR)
        with self.assertRaises(ValueError):
            IdentityAcquisition(good, True, (invalid,))
        with self.assertRaises(ValueError):
            IdentityAcquisition(replace(good, uuid=None), True, (invalid, invalid))
        with self.assertRaises(ValueError):
            IdentityAcquisition(replace(good, uuid=None, effective_mount_id=None), True, (invalid,))

    def test_coherent_uuid_failure_requires_operator_retry(self):
        evidence = replace(self.observe(UUIDScript()).evidence, uuid=None)
        for reason in (Reason.UUID_INVALID, Reason.NATIVE_FACILITY_UNSUPPORTED):
            finding = Check(reason, Readiness.UNKNOWN, Retry.OPERATOR)
            IdentityAcquisition(evidence, True, (finding,))
            # Isolate the wrapper's invariant from Check's own retry validation.
            with patch.object(Check, "__post_init__", return_value=None):
                automatic = replace(finding, retry=Retry.AUTOMATIC)
            with self.assertRaisesRegex(ValueError, "^Contradictory UUID finding$"):
                IdentityAcquisition(evidence, True, (automatic,))

    def test_unsupported_ioctl_provider_finding_composes_with_integrated_checks(self):
        service = ServiceIdentity(1234, 1235, ())
        safe = DirectoryAccess(search=Access.ALLOWED, write=Access.ADMIN_DENIED)
        full = DirectoryAccess(Access.ALLOWED, Access.ALLOWED, Access.ALLOWED)
        directory = DirectorySafetyEvidence(Acquisition.COMPLETE, PATH, service, True, (
            DirectoryComponent(Path("/"), ComponentStatus.PRESENT,
                               DirectoryMetadata(stat.S_IFDIR | 0o755, 0, 0, (8, 1), 1, 10), safe),
            DirectoryComponent(PATH.parent, ComponentStatus.PRESENT,
                               DirectoryMetadata(stat.S_IFDIR | 0o755, 0, 0, (8, 1), 2, 10), safe),
            DirectoryComponent(PATH, ComponentStatus.PRESENT, DirectoryMetadata(
                stat.S_IFDIR | 0o700, service.uid, service.gid, FD.device, FD.inode, 20), full),
        ))
        capacity = CapacityEvidence(Acquisition.COMPLETE, PATH, True, 20, FD.device,
                                    CapacityMeasurement(4096, 100, 50, 40, 100, 50, 40))
        control = StorageEvidence(self.observe(UUIDScript()).evidence, directory, capacity, True)
        self.assertEqual(evaluate_storage_readiness(MATCH, service, control).readiness,
                         Readiness.READY)

        result = self.observe(UUIDScript(response=OSError(errno.ENOTTY, "PRIVATE")))
        nested = evaluate_storage_identity(MATCH, result.evidence)
        self.assertEqual((nested.readiness, nested.retry), (Readiness.UNKNOWN, Retry.AUTOMATIC))
        standalone = result.identity_report(MATCH)
        self.assertEqual((standalone.readiness, standalone.retry), (Readiness.UNKNOWN, Retry.OPERATOR))
        provider = Check(Reason.NATIVE_FACILITY_UNSUPPORTED, Readiness.UNKNOWN, Retry.OPERATOR)
        self.assertEqual(result.findings, (provider,))
        bundle = StorageEvidence(result.evidence, directory, capacity, result.consistent)
        with patch("uci_monitor.storage_readiness.evaluate_storage_identity",
                   wraps=evaluate_storage_identity) as identity:
            integrated = evaluate_storage_readiness(MATCH, service, bundle)
            self.assertEqual(integrated.checks, nested.checks)
            self.assertEqual((integrated.readiness, integrated.retry),
                             (Readiness.UNKNOWN, Retry.AUTOMATIC))
            combined = Report(integrated.checks + result.findings)
            identity.assert_called_once_with(MATCH, result.evidence)
        self.assertCountEqual(combined.checks, (*integrated.checks, provider))
        self.assertEqual(combined, standalone)
        self.assertEqual((combined.readiness, combined.retry), (Readiness.UNKNOWN, Retry.OPERATOR))

    def test_integrated_identity_does_not_authorize_other_subsystems(self):
        result = self.observe(UUIDScript())
        directory = DirectorySafetyEvidence(Acquisition.UNAVAILABLE, PATH, None, False, ())
        capacity = CapacityEvidence(Acquisition.UNAVAILABLE, PATH, True)
        bundle = StorageEvidence(result.evidence, directory, capacity, result.consistent)
        report = evaluate_storage_readiness(MATCH, ServiceIdentity(1, 2, ()), bundle)
        self.assertIn(Check(Reason.STORAGE_IDENTITY_VALID, Readiness.READY, Retry.NONE), report.checks)
        self.assertEqual(report.readiness, Readiness.UNKNOWN)

    def test_privacy(self):
        for ops in (UUIDScript(), UUIDScript(response=PermissionError(errno.EPERM, "PRIVATE"))):
            result = self.observe(ops)
            report = result.identity_report(POLICY)
            public = repr(result) + repr(result.evidence) + repr(report)
            for secret in ("PRIVATE", CANONICAL, UUID, str(PATH), "8:2"):
                self.assertNotIn(secret, public)

    def test_synthetic_isolation(self):
        with ExitStack() as stack:
            for target in ("os.open", "os.read", "os.fstat", "os.stat", "os.close", "os.uname",
                           "fcntl.fcntl", "fcntl.ioctl", "subprocess.Popen", "socket.socket"):
                stack.enter_context(patch(target, side_effect=AssertionError(target)))
            self.assertEqual(self.observe(UUIDScript()).identity_report(MATCH).readiness,
                             Readiness.READY)

    def test_preexisting_cleanup_failure_prevents_query(self):
        ops = UUIDScript()
        ops.closing_errors.add(101)
        result = self.observe(ops)
        self.assertFalse(ops.queries)
        self.assertFalse(result.consistent)
        self.assertIsNone(result.evidence.uuid)

    def test_no_query_for_invalid_parent_chain(self):
        ops = UUIDScript((TABLE.replace(b"20 10", b"20 9"),))
        result = self.observe(ops)
        self.assertFalse(ops.queries)
        self.assertEqual(result.identity_report(MATCH).checks[0].reason,
                         Reason.EVIDENCE_INCONSISTENT)

    def test_success_then_failed_read_never_leaks_uuid(self):
        result = self.disputed(UUIDScript((TABLE, OSError(errno.EIO, "PRIVATE"))))
        self.assertEqual(result.identity_report(POLICY).readiness, Readiness.UNKNOWN)

    def test_recovery_after_unsupported_uuid(self):
        ops = UUIDScript(response=OSError(errno.ENOTTY, "PRIVATE"))
        self.uuid_failure(ops, Reason.NATIVE_FACILITY_UNSUPPORTED)
        result = self.observe(UUIDScript())
        self.assertEqual(result.identity_report(MATCH).retry, Retry.NONE)
        self.assertTrue(result.consistent)
