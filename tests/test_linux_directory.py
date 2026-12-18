"""Structural acquisition against synthetic descriptor tables, including fd zero."""

from contextlib import ExitStack
from dataclasses import FrozenInstanceError, replace
import errno
import os
from pathlib import Path
import stat
import unittest
from unittest.mock import patch
from uuid import UUID as UUIDValue

from uci_monitor.deployment import Check, DeploymentPolicy, Readiness, Reason, Report, Retry
from uci_monitor.directory_safety import (
    Access, ComponentStatus, DirectoryAccess, ServiceIdentity, evaluate_directory_safety,
)
from uci_monitor.linux_directory import DirectoryAcquisition, DirectoryWalk, _Linux
from uci_monitor.linux_mounts import _Descriptor, acquire_storage_identity
from uci_monitor.storage_identity import Acquisition, StorageIdentityEvidence, UUIDEvidence


PATH = Path("/example/data")
UUID = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
POLICY = DeploymentPolicy(PATH, PATH, "ext4", UUID, 4096, 10)
ROOT = "10 1 8:1 / / rw - ext4 fake rw\n"
DATA = "20 10 8:2 / /example/data rw - ext4 fake rw\n"
SERVICE = ServiceIdentity(1001, 1002, ())
DIR = stat.S_IFDIR


class Script:
    def __init__(self):
        self.paths = []
        self.readable = []
        self.closed = []
        self.errors = {}
        self.close_errors = set()
        self.metadata = {
            0: (DIR | 0o755, 0, 0, (8, 1), 2),
            1: (DIR | 0o750, 0, 10, (8, 1), 3),
            2: (DIR | 0o700, 1001, 1002, (8, 2), 2),
        }
        self.info = {}
        self.platform = self.facility = True

    def supported(self):
        return self.platform

    def descriptor_supported(self):
        return self.facility

    def fail(self, key):
        if key in self.errors:
            raise self.errors[key]

    def open_path(self, name, parent):
        fd = len(self.paths)
        self.paths.append((name, parent))
        self.fail(fd)
        return fd

    def open_readable(self, fd):
        self.readable.append(fd)
        self.fail("readable")
        return 90

    def inspect(self, fd):
        self.fail(("inspect", fd))
        return self.metadata[fd if fd != 90 or fd in self.metadata else len(self.paths) - 1]

    def open_source(self, path):
        fd = int(path.removeprefix("/proc/thread-self/fdinfo/"))
        self.fail(("info", fd))
        mount = 20 if fd in (2, 90) else 10
        self.buffer = self.info.get(fd, f"mnt_id: {mount}\n".encode())
        return 100 + fd

    def read(self, fd, size):
        part, self.buffer = self.buffer[:size], self.buffer[size:]
        return part

    def close(self, fd):
        self.closed.append(fd)
        if fd in self.close_errors:
            raise OSError(errno.EIO, "SENSITIVE")


class WalkTests(unittest.TestCase):
    def setUp(self):
        self.ops = Script()
        self.walk = DirectoryWalk(POLICY, operations=self.ops)

    def finish(self):
        with self.walk:
            pass
        return self.walk.result

    def discarded(self, reason):
        result = self.finish()
        self.assertFalse(result.consistent)
        self.assertFalse(result.evidence.components)
        self.assertIn(reason, [c.reason for c in result.findings])
        return result

    def test_relative_chain(self):
        with self.walk as walk:
            self.assertEqual(self.ops.paths, [("/", None), ("example", 0), ("data", 1)])
            self.assertEqual(self.ops.readable, [2])
            self.assertEqual(walk.readable_archive_fd, 90)
            self.assertEqual([walk.borrow_component(i) for i in range(3)], [0, 1, 2])
            self.assertEqual(self.ops.closed, [100, 101, 102, 190])

    def test_metadata_and_order(self):
        result = self.finish()
        self.assertTrue(result.consistent)
        self.assertFalse(result.findings)
        self.assertEqual(result.evidence.acquisition, Acquisition.COMPLETE)
        parts = result.evidence.components
        self.assertEqual([p.path for p in parts], [Path("/"), PATH.parent, PATH])
        self.assertEqual([p.metadata.mount_id for p in parts], [10, 10, 20])
        for i, part in enumerate(parts):
            m = part.metadata
            self.assertEqual((m.mode, m.uid, m.gid, m.device, m.inode), self.ops.metadata[i])

    def root_backed(self):
        self.ops.info.update({2: b"mnt_id: 10\n", 90: b"mnt_id: 10\n"})
        self.ops.metadata[2] = (DIR | 0o700, 1001, 1002, (8, 1), 4)

    def test_root_backed(self):
        self.root_backed()
        self.walk = DirectoryWalk(replace(POLICY, mountpoint=Path("/")), operations=self.ops)
        result = self.finish()
        self.assertTrue(result.consistent)
        self.assertEqual(result.evidence.components[-1].metadata.mount_id, 10)

    def test_no_service_attestation(self):
        evidence = self.finish().evidence
        self.assertIsNone(evidence.observed_identity)
        self.assertFalse(evidence.context_verified)
        self.assertTrue(all(c.access is None for c in evidence.components))
        mount = StorageIdentityEvidence(Acquisition.COMPLETE, PATH, ROOT + DATA, 20,
                                        UUIDEvidence((8, 2), UUID))
        report = evaluate_directory_safety(POLICY, SERVICE, mount, evidence)
        self.assertIs(report.readiness, Readiness.UNKNOWN)

    def test_immutable(self):
        result = self.finish()
        with self.assertRaises(FrozenInstanceError):
            result.consistent = False

    def test_finalization_boundary(self):
        with self.assertRaises(RuntimeError):
            self.walk.borrow_component(0)
        with self.walk:
            with self.assertRaises(RuntimeError):
                _ = self.walk.result
        with self.assertRaises(RuntimeError):
            self.walk.borrow_component(0)
        with self.assertRaises(RuntimeError):
            _ = self.walk.readable_archive_fd
        with self.assertRaises(RuntimeError):
            _ = self.walk.observation

    def test_invalid_indices(self):
        with self.walk:
            for index in (-1, 3, False, "0"):
                with self.assertRaises(IndexError):
                    self.walk.borrow_component(index)

    def test_single_use(self):
        self.finish()
        with self.assertRaises(RuntimeError):
            self.finish()

    def test_reverse_close(self):
        self.finish()
        self.assertEqual(self.ops.closed, [100, 101, 102, 190, 90, 2, 1, 0])

    def test_partial_cleanup(self):
        self.ops.errors[2] = PermissionError(errno.EACCES, "private")
        with self.walk:
            with self.assertRaises(IndexError):
                self.walk.borrow_component(2)
        self.assertEqual(self.ops.closed, [100, 101, 1, 0])

    def test_body_exception(self):
        with self.assertRaisesRegex(ValueError, "caller"):
            with self.walk:
                raise ValueError("caller")
        self.assertEqual(self.ops.closed[-4:], [90, 2, 1, 0])
        self.assertFalse(self.walk.result.consistent)

    def test_body_exception_with_cleanup_failure(self):
        self.ops.close_errors.update([1, 90])
        with self.assertRaises(KeyboardInterrupt):
            with self.walk:
                raise KeyboardInterrupt
        self.assertEqual(len(self.walk.result.findings), 3)
        self.assertFalse(self.walk.result.evidence.components)

    def test_programming_error_on_entry(self):
        self.ops.errors["inspect", 2] = RuntimeError("bug")
        with self.assertRaisesRegex(RuntimeError, "bug"):
            self.finish()
        self.assertEqual(self.ops.closed[-3:], [2, 1, 0])

    def test_provisional_success_invalidated(self):
        self.ops.close_errors.add(0)
        with self.walk:
            self.assertEqual(len(self.walk.observation.components), 3)
        result = self.walk.result
        self.assertFalse(result.consistent)
        self.assertFalse(result.evidence.components)
        self.assertIs(result.findings[0].retry, Retry.OPERATOR)

    def test_multiple_close_errors_never_retried(self):
        self.ops.close_errors.update([90, 2, 0])
        result = self.discarded(Reason.ACQUISITION_CLEANUP_FAILED)
        self.assertEqual(len(result.findings), 3)
        self.assertEqual(self.ops.closed[-4:], [90, 2, 1, 0])

    def test_fdinfo_close_failure(self):
        self.ops.close_errors.add(101)
        self.discarded(Reason.ACQUISITION_CLEANUP_FAILED)
        self.assertEqual(self.ops.closed, [100, 101, 1, 0])

    def test_partial_close_failure(self):
        self.ops.errors[1] = OSError(errno.ENOENT, "private")
        self.ops.close_errors.add(0)
        self.discarded(Reason.ACQUISITION_CLEANUP_FAILED)

    def obstruction(self, index, mode):
        self.ops.metadata[index] = (mode, *self.ops.metadata[index][1:])
        result = self.finish()
        self.assertEqual(len(self.ops.paths), index + 1)
        self.assertFalse(self.ops.readable)
        self.assertEqual(result.evidence.components[-1].metadata.mode, mode)

    def test_symlink_ancestor(self):
        self.obstruction(1, stat.S_IFLNK | 0o777)

    def test_symlink_leaf_no_target_lookup(self):
        self.obstruction(2, stat.S_IFLNK | 0o777)

    def test_regular_file(self):
        self.obstruction(2, stat.S_IFREG)

    def test_fifo(self):
        self.obstruction(1, stat.S_IFIFO)

    def test_socket(self):
        self.obstruction(2, stat.S_IFSOCK)

    def test_block_device(self):
        self.obstruction(1, stat.S_IFBLK)

    def test_character_device(self):
        self.obstruction(2, stat.S_IFCHR)

    def test_sticky_writable_parent(self):
        self.obstruction(1, DIR | 0o1777)

    def test_group_writable_root(self):
        self.obstruction(0, DIR | 0o775)

    def test_non_root_parent(self):
        self.ops.metadata[1] = (DIR | 0o700, 1001, 10, (8, 1), 3)
        self.assertEqual(len(self.finish().evidence.components), 2)

    def failed_open(self, index, error, expected):
        self.ops.errors[index] = OSError(error, "SENSITIVE")
        result = self.finish()
        self.assertEqual(len(self.ops.paths), index + 1)
        self.assertIs(result.evidence.components[-1].status, expected)
        self.assertIsNone(result.evidence.components[-1].metadata)
        self.assertFalse(self.ops.readable)
        self.assertIs(result.evidence.acquisition, Acquisition.INCOMPLETE)

    def test_missing_parent(self):
        self.failed_open(1, errno.ENOENT, ComponentStatus.MISSING)

    def test_missing_leaf(self):
        self.failed_open(2, errno.ENOENT, ComponentStatus.MISSING)

    def test_root_not_relative(self):
        self.failed_open(0, errno.ENOENT, ComponentStatus.UNAVAILABLE)

    def test_permission(self):
        self.failed_open(2, errno.EACCES, ComponentStatus.INACCESSIBLE)

    def test_policy_denial(self):
        self.failed_open(1, errno.EPERM, ComponentStatus.INACCESSIBLE)

    def test_loop_not_absence(self):
        self.failed_open(1, errno.ELOOP, ComponentStatus.UNAVAILABLE)

    def test_not_directory_not_absence(self):
        self.failed_open(2, errno.ENOTDIR, ComponentStatus.UNAVAILABLE)

    def test_other_io_failure(self):
        self.failed_open(1, errno.EIO, ComponentStatus.UNAVAILABLE)

    def test_stale_open(self):
        self.ops.errors[2] = OSError(errno.ESTALE, "private")
        self.discarded(Reason.EVIDENCE_INCONSISTENT)

    def test_missing_fdinfo_not_missing_component(self):
        self.ops.errors["info", 2] = OSError(errno.ENOENT, "private")
        self.discarded(Reason.EVIDENCE_UNAVAILABLE)

    def test_unreadable_fallback(self):
        self.root_backed()
        self.ops.metadata[2] = (DIR | 0o700, 0, 0, (8, 1), 4)
        self.ops.errors["readable"] = PermissionError(errno.EACCES, "private")
        with self.walk:
            self.assertIsNone(self.walk.readable_archive_fd)
            self.assertEqual(self.walk.borrow_component(2), 2)
        result = self.walk.result
        self.assertTrue(result.consistent)
        self.assertEqual(result.evidence.components[-1].metadata.uid, 0)
        mount = StorageIdentityEvidence(Acquisition.COMPLETE, PATH, ROOT)
        report = evaluate_directory_safety(POLICY, SERVICE, mount, result.evidence)
        self.assertIn(Reason.MOUNT_ABSENT, [c.reason for c in report.checks])
        self.assertIs(report.retry, Retry.AUTOMATIC)

    def test_readable_absence_does_not_erase_leaf(self):
        self.ops.errors["readable"] = OSError(errno.ENOENT, "private")
        result = self.finish()
        self.assertIs(result.evidence.components[-1].status, ComponentStatus.PRESENT)
        self.assertIs(result.findings[0].retry, Retry.AUTOMATIC)

    def test_stale_readable(self):
        self.ops.errors["readable"] = OSError(errno.EBADF, "private")
        self.discarded(Reason.EVIDENCE_INCONSISTENT)

    def test_repeated_object(self):
        self.ops.metadata[1] = self.ops.metadata[0]
        self.discarded(Reason.EVIDENCE_INCONSISTENT)

    def test_readable_metadata_conflicts(self):
        for i, value in enumerate((DIR | 0o755, 0, 0, (8, 1), 42)):
            with self.subTest(field=i):
                self.setUp()
                values = list(self.ops.metadata[2])
                values[i] = value
                self.ops.metadata[90] = tuple(values)
                self.discarded(Reason.EVIDENCE_INCONSISTENT)
                self.assertEqual(self.ops.closed[-4:], [90, 2, 1, 0])

    def test_mount_conflict_prevents_borrowing(self):
        self.ops.info[90] = b"mnt_id: 21\n"
        with self.walk:
            self.assertIsNone(self.walk.readable_archive_fd)
            with self.assertRaises(IndexError):
                self.walk.borrow_component(0)
        self.assertFalse(self.walk.result.consistent)

    def test_invalid_inode(self):
        self.ops.metadata[1] = (*self.ops.metadata[1][:-1], 0)
        self.discarded(Reason.DIRECTORY_EVIDENCE_INVALID)

    def test_invalid_fdinfo(self):
        self.ops.info[2] = b"mnt_id: x\n"
        self.discarded(Reason.FDINFO_INVALID)

    def test_bounded_fdinfo(self):
        self.ops.info[1] = b"x" * 65537
        self.discarded(Reason.ACQUISITION_LIMIT_EXCEEDED)

    def test_unsupported_platform(self):
        self.ops.platform = False
        self.discarded(Reason.NATIVE_PLATFORM_UNSUPPORTED)
        self.assertFalse(self.ops.paths)

    def test_unsupported_facility(self):
        self.ops.facility = False
        self.discarded(Reason.NATIVE_FACILITY_UNSUPPORTED)
        self.assertFalse(self.ops.paths)

    def path_case(self, names):
        path = Path("/", *names)
        self.walk = DirectoryWalk(replace(POLICY, archive_directory=path, mountpoint=path),
                                  operations=self.ops)

    def test_depth_boundary(self):
        self.path_case(["a"] * 31)
        for i in range(1, 32):
            self.ops.metadata[i] = (DIR | 0o755, 0, 0, (8, 1), i + 2)
        self.ops.info[90] = b"mnt_id: 10\n"
        self.assertTrue(self.finish().consistent)
        self.assertEqual(len(self.ops.paths), 32)

    def test_depth_limit(self):
        self.path_case(["a"] * 32)
        self.discarded(Reason.ACQUISITION_LIMIT_EXCEEDED)
        self.assertFalse(self.ops.paths)

    def test_encoded_name_limit(self):
        self.path_case(["é" * 128])
        self.discarded(Reason.ACQUISITION_LIMIT_EXCEEDED)
        self.assertFalse(self.ops.paths)

    def test_path_limit(self):
        self.path_case(["a" * 255] * 17)
        self.discarded(Reason.ACQUISITION_LIMIT_EXCEEDED)
        self.assertFalse(self.ops.paths)

    def test_private_diagnostics(self):
        self.ops.errors["readable"] = OSError(errno.EIO, "SENSITIVE")
        result = self.finish()
        for value in (result, result.findings, self.walk):
            self.assertNotIn("SENSITIVE", repr(value))
            self.assertNotIn("example", repr(value))

    def test_no_external_operations(self):
        with ExitStack() as stack:
            for name in ("os.open", "os.close", "os.read", "os.fstat", "os.stat",
                         "os.access", "os.mkdir", "os.write", "socket.socket",
                         "subprocess.Popen", "fcntl.ioctl"):
                stack.enter_context(patch(name, side_effect=AssertionError(name)))
            self.assertTrue(self.finish().consistent)

    def test_native_open_flags_simulated(self):
        with patch.object(os, "O_PATH", 1 << 27, create=True), patch("os.open") as opened:
            _Linux.open_path("/", None)
            inspect = os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC
            opened.assert_called_once_with("/", inspect | os.O_DIRECTORY, dir_fd=None)
            _Linux.open_path("example", 0)
            opened.assert_called_with("example", inspect, dir_fd=0)
            _Linux.open_readable(2)
            opened.assert_called_with(".", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
                                      | os.O_CLOEXEC, dir_fd=2)


class FinalResultTests(unittest.TestCase):
    def setUp(self):
        walk = DirectoryWalk(POLICY, operations=Script())
        with walk:
            pass
        self.good = walk.result
        self.empty = replace(self.good.evidence, acquisition=Acquisition.INCOMPLETE, components=())
        self.dispute = Check(Reason.EVIDENCE_INCONSISTENT, Readiness.UNKNOWN, Retry.AUTOMATIC)
        self.cleanup = Check(Reason.ACQUISITION_CLEANUP_FAILED, Readiness.UNKNOWN, Retry.OPERATOR)

    def test_field_types(self):
        for changes in (dict(evidence=None), dict(consistent=1), dict(findings=[]),
                        dict(findings=("private",))):
            with self.assertRaisesRegex(ValueError, "^Invalid directory acquisition$"):
                replace(self.good, **changes)

    def test_cannot_assert_success_or_evaluator_findings(self):
        for check in (Check(Reason.DIRECTORY_SAFETY_VALID, Readiness.READY, Retry.NONE),
                      Check(Reason.PATH_SYMLINK, Readiness.BLOCKED, Retry.OPERATOR),
                      Check(Reason.UUID_INVALID, Readiness.UNKNOWN, Retry.OPERATOR)):
            with self.assertRaises(ValueError):
                DirectoryAcquisition(self.empty, False, (check,))

    def test_consistent_rejects_dispute_and_cleanup(self):
        for finding in (self.cleanup, self.dispute):
            with self.assertRaises(ValueError):
                replace(self.good, findings=(finding,))

    def test_consistent_requires_observations(self):
        with self.assertRaises(ValueError):
            replace(self.good, evidence=self.empty)

    def test_consistent_rejects_unavailable_chain(self):
        with self.assertRaises(ValueError):
            replace(self.good, evidence=replace(self.good.evidence, acquisition=Acquisition.UNAVAILABLE))

    def test_disputed_rejects_partial_chain(self):
        partial = replace(self.good.evidence, acquisition=Acquisition.INCOMPLETE)
        with self.assertRaises(ValueError):
            DirectoryAcquisition(partial, False, (self.dispute,))

    def test_disputed_rejects_complete_status(self):
        with self.assertRaises(ValueError):
            DirectoryAcquisition(replace(self.empty, acquisition=Acquisition.COMPLETE),
                                 False, (self.dispute,))

    def test_disputed_requires_findings(self):
        with self.assertRaises(ValueError):
            DirectoryAcquisition(self.empty, False, ())

    def test_independent_findings_preserved(self):
        findings = (self.dispute, self.cleanup, self.cleanup)
        result = DirectoryAcquisition(self.empty, False, findings)
        self.assertEqual(result.findings, findings)
        self.assertIs(Report(result.findings).retry, Retry.OPERATOR)

    def test_identity_and_context_prohibited(self):
        for changes in (dict(observed_identity=SERVICE), dict(context_verified=True)):
            with self.assertRaises(ValueError):
                replace(self.good, evidence=replace(self.good.evidence, **changes))

    def test_access_prohibited(self):
        e = self.good.evidence
        root = replace(e.components[0], access=DirectoryAccess(search=Access.ALLOWED))
        with self.assertRaises(ValueError):
            replace(self.good, evidence=replace(e, components=(root, *e.components[1:])))


class FacilityTests(unittest.TestCase):
    def observe(self, operation, code):
        ops = Script()
        ops.errors[operation] = OSError(code, "SENSITIVE")
        with DirectoryWalk(POLICY, operations=ops) as walk:
            self.assertIsNone(walk.readable_archive_fd)
        result = walk.result
        self.assertNotIn("SENSITIVE", repr(result.findings))
        return result

    def test_unsupported_path_open(self):
        result = self.observe(1, errno.ENOSYS)
        self.assertIs(result.evidence.components[-1].status, ComponentStatus.UNAVAILABLE)
        self.assertIs(result.findings[0].reason, Reason.NATIVE_FACILITY_UNSUPPORTED)
        self.assertIs(result.findings[0].retry, Retry.OPERATOR)

    def test_unsupported_readable_retains_leaf(self):
        result = self.observe("readable", errno.ENOSYS)
        self.assertTrue(result.consistent)
        self.assertIs(result.evidence.components[-1].status, ComponentStatus.PRESENT)
        self.assertIs(result.findings[0].reason, Reason.NATIVE_FACILITY_UNSUPPORTED)

    def test_unsupported_metadata(self):
        for key in (("inspect", 1), ("inspect", 90), ("info", 2)):
            result = self.observe(key, errno.ENOSYS)
            self.assertFalse(result.consistent)
            self.assertFalse(result.evidence.components)
            self.assertIs(result.findings[0].reason, Reason.NATIVE_FACILITY_UNSUPPORTED)

    def test_ambiguous_failures_not_permanent(self):
        for code in (errno.EINVAL, errno.EPERM, errno.EOPNOTSUPP):
            for key in (1, "readable", ("inspect", 2)):
                with self.subTest(code=code, key=key):
                    result = self.observe(key, code)
                    self.assertTrue(all(c.retry is Retry.AUTOMATIC for c in result.findings))
                    if key == 1:
                        self.assertIn(result.evidence.components[-1].status,
                                      (ComponentStatus.UNAVAILABLE, ComponentStatus.INACCESSIBLE))
                    else:
                        self.assertIs(result.findings[0].reason, Reason.EVIDENCE_UNAVAILABLE)

    def test_partial_observations_remain_consistent(self):
        for code in (errno.EACCES, errno.ENOENT):
            result = self.observe(1, code)
            self.assertTrue(result.consistent)
            self.assertIs(result.evidence.acquisition, Acquisition.INCOMPLETE)


class SharedScript(Script):
    def __init__(self):
        super().__init__()
        self.borrowed = []

    def namespace(self):
        return 4, 5

    def open_source(self, path):
        if path == "/proc/thread-self/mountinfo":
            self.buffer = (ROOT + DATA).encode()
            return 200
        return super().open_source(path)

    def descriptor(self, fd):
        self.borrowed.append(fd)
        mode, _, _, device, inode = self.inspect(fd)
        return _Descriptor(device, inode, stat.S_IFMT(mode), os.O_RDONLY)

    def uuid_supported(self):
        return True

    def get_uuid(self, fd, buffer):
        self.borrowed.append(fd)
        buffer[:] = bytes([16]) + UUIDValue(UUID).bytes
        return 0


class CompatibilityTests(unittest.TestCase):
    def test_identity_borrows_verified_readable_descriptor(self):
        ops = SharedScript()
        with ExitStack() as guards:
            for name in ("os.open", "os.close", "os.fstat", "os.stat", "os.read",
                         "os.write", "fcntl.ioctl", "fcntl.fcntl"):
                guards.enter_context(patch(name, side_effect=AssertionError(name)))
            with DirectoryWalk(POLICY, operations=ops) as walk:
                fd = walk.readable_archive_fd
                self.assertEqual(fd, 90)
                before = ops.inspect(fd)
                leaf = walk.observation.components[-1].metadata
                self.assertEqual((leaf.device, leaf.inode, leaf.mount_id), ((8, 2), 2, 20))
                identity = acquire_storage_identity(POLICY, fd, operations=ops)
                self.assertEqual(ops.borrowed, [fd, fd, fd])
                self.assertNotIn(fd, ops.closed)
                self.assertEqual(ops.inspect(fd), before)
                self.assertEqual(walk.readable_archive_fd, fd)
                self.assertEqual(identity.evidence.effective_mount_id, leaf.mount_id)
                self.assertEqual(identity.evidence.uuid, UUIDEvidence(leaf.device, UUID))
                self.assertIs(identity.identity_report(POLICY).readiness, Readiness.READY)
            self.assertEqual(ops.closed.count(fd), 1)
            self.assertEqual(ops.closed[-4:], [fd, 2, 1, 0])
        e = walk.result.evidence
        self.assertIsNone(e.observed_identity)
        self.assertFalse(e.context_verified)
        self.assertTrue(all(c.access is None for c in e.components))
        report = evaluate_directory_safety(POLICY, SERVICE, identity.evidence, e)
        self.assertIs(report.readiness, Readiness.UNKNOWN)
