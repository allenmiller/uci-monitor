"""Synthetic capacity observations. All descriptor operations are fabricated."""

from contextlib import ExitStack
from dataclasses import FrozenInstanceError, replace
import errno
import os
from pathlib import Path
import stat
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from tests.test_linux_directory import DATA, PATH, POLICY, ROOT, UUID, SharedScript
from uci_monitor.deployment import Check, Readiness, Reason, Report, Retry
from uci_monitor.linux_capacity import acquire_directory_capacity
from uci_monitor.linux_directory import DirectoryWalk
from uci_monitor.storage_capacity import evaluate_storage_capacity
from uci_monitor.storage_identity import Acquisition, StorageIdentityEvidence, UUIDEvidence


class Script(SharedScript):
    def __init__(self):
        super().__init__()
        self.raw = SimpleNamespace(f_frsize=4096, f_bsize=8192, f_blocks=100,
                                   f_bfree=50, f_bavail=1, f_files=100,
                                   f_ffree=20, f_favail=10, f_flag=8)
        self.readonly_mask = Mock(return_value=1)
        self.sample = Mock(return_value=self.raw)


def identity(root=False):
    return StorageIdentityEvidence(Acquisition.COMPLETE, PATH, ROOT if root else ROOT + DATA,
                                   10 if root else 20, UUIDEvidence((8, 1 if root else 2), UUID))


class CapacityTests(unittest.TestCase):
    def setUp(self):
        self.ops = Script()
        self.walk = DirectoryWalk(POLICY, operations=self.ops)

    def get(self):
        return acquire_directory_capacity(self.walk, operations=self.ops)

    def run_walk(self):
        with self.walk:
            return self.get()

    def failed(self, result, reason, retry=Retry.AUTOMATIC):
        self.assertIn(Check(reason, Readiness.UNKNOWN, retry), result.findings)
        self.assertIsNone(result.evidence.measurement)
        self.assertIsNone(result.read_only)
        self.assertIsNone(result.metadata)
        self.assertIsNone(result.namespace)

    def disputed(self, result):
        self.failed(result, Reason.EVIDENCE_INCONSISTENT)
        self.assertFalse(result.consistent)

    def during(self, change):
        def sample(fd):
            change()
            return self.ops.raw
        self.ops.sample.side_effect = sample
        return self.run_walk()

    def test_exact_floor(self):
        r = self.run_walk()
        self.assertEqual(evaluate_storage_capacity(POLICY, identity(), r.evidence).readiness,
                         Readiness.READY)
        self.assertEqual(r.evidence.measurement.available_bytes, 4096)
        self.assertFalse(r.read_only)
        self.assertFalse(r.findings)

    def test_root(self):
        self.ops.metadata[2] = (stat.S_IFDIR | 0o700, 1001, 1002, (8, 1), 4)
        self.ops.info = {2: b"mnt_id: 10\n", 90: b"mnt_id: 10\n"}
        policy = replace(POLICY, mountpoint=Path("/"))
        self.walk = DirectoryWalk(policy, operations=self.ops)
        r = self.run_walk()
        self.assertEqual(evaluate_storage_capacity(policy, identity(True), r.evidence).readiness,
                         Readiness.READY)

    def test_fallback(self):
        report = evaluate_storage_capacity(POLICY, identity(True), self.run_walk().evidence)
        self.assertEqual(report.readiness, Readiness.BLOCKED)

    def test_unidentified(self):
        storage = replace(identity(), uuid=None)
        report = evaluate_storage_capacity(POLICY, storage, self.run_walk().evidence)
        self.assertEqual(report.readiness, Readiness.UNKNOWN)

    def test_before_enter(self):
        self.assertRaises(RuntimeError, self.get)

    def test_after_exit(self):
        self.run_walk()
        self.assertRaises(RuntimeError, self.get)

    def test_binding(self):
        with self.walk:
            r = self.get()
            self.assertIs(r.metadata, self.walk.observation.components[-1].metadata)
            self.assertIs(r.window, self.walk.window)
            self.assertEqual(r.namespace, (4, 5))
        self.assertTrue(r.matches_finalized_walk(self.walk.result))

    def test_other_window(self):
        r = self.run_walk()
        with DirectoryWalk(POLICY, operations=Script()) as other:
            pass
        self.assertFalse(r.matches_finalized_walk(other.result))

    def test_metadata_copy(self):
        r = self.run_walk()
        copy = replace(r, metadata=replace(r.metadata))
        self.assertFalse(copy.matches_finalized_walk(self.walk.result))

    def test_failed_finalization(self):
        self.ops.close_errors.add(90)
        r = self.run_walk()
        self.assertFalse(r.matches_finalized_walk(self.walk.result))

    def test_ownership(self):
        with self.walk:
            self.get()
            self.ops.sample.assert_called_once_with(90)
            self.assertEqual(self.ops.borrowed, [90, 90])
            self.assertNotIn(90, self.ops.closed)
        self.assertEqual(self.ops.closed.count(90), 1)

    def test_zero(self):
        # Move the synthetic root to 30 to make fd zero available.
        self.ops.metadata[30] = self.ops.metadata[0]
        self.ops.metadata[0] = self.ops.metadata[2]
        self.ops.info[0] = b"mnt_id: 20\n"
        self.ops.open_path = Mock(side_effect=[30, 1, 2])
        self.ops.open_readable = Mock(return_value=0)
        self.assertTrue(self.run_walk().consistent)
        self.ops.sample.assert_called_once_with(0)
        self.assertEqual(self.ops.closed.count(0), 1)

    def test_unreadable(self):
        self.ops.errors["readable"] = PermissionError(errno.EACCES, "private")
        self.failed(self.run_walk(), Reason.EVIDENCE_UNAVAILABLE)
        self.ops.sample.assert_not_called()
        self.assertTrue(self.walk.result.consistent)

    def test_missing(self):
        self.ops.errors[2] = FileNotFoundError(errno.ENOENT, "private")
        self.failed(self.run_walk(), Reason.EVIDENCE_UNAVAILABLE)
        self.ops.sample.assert_not_called()

    def test_wrong_initial_mode(self):
        with self.walk:
            self.ops.descriptor = Mock(return_value=replace(self.ops.descriptor(90),
                                                            access_mode=os.O_WRONLY))
            self.disputed(self.get())
            self.ops.sample.assert_not_called()

    def test_final_descriptor(self):
        for changes in (dict(kind=stat.S_IFREG), dict(access_mode=0x200000),
                        dict(access_mode=os.O_RDWR), dict(inode=6), dict(device=(7, 8))):
            with self.subTest(changes=changes):
                ops = Script()
                with DirectoryWalk(POLICY, operations=ops) as walk:
                    initial = ops.descriptor(90)
                    ops.descriptor = Mock(side_effect=[initial, replace(initial, **changes)])
                    self.disputed(acquire_directory_capacity(walk, operations=ops))

    def test_final_metadata(self):
        for index, value in enumerate((stat.S_IFDIR | 0o750, 500, 600, (8, 3), 55)):
            with self.subTest(index=index):
                ops = Script()
                values = list(ops.metadata[2])
                values[index] = value
                def change(fd):
                    ops.metadata[90] = tuple(values)
                    return ops.raw
                ops.sample.side_effect = change
                with DirectoryWalk(POLICY, operations=ops) as walk:
                    self.disputed(acquire_directory_capacity(walk, operations=ops))

    def test_mount_change(self):
        self.disputed(self.during(lambda: self.ops.info.update({90: b"mnt_id: 21\n"})))

    def test_final_fdinfo_invalid(self):
        self.disputed(self.during(lambda: self.ops.info.update({90: b"invalid\n"})))

    def test_initial_fdinfo_invalid(self):
        with self.walk:
            self.ops.info[90] = b"invalid\n"
            self.failed(self.get(), Reason.FDINFO_INVALID, Retry.OPERATOR)

    def test_limit(self):
        with self.walk:
            self.ops.info[90] = b"x" * 100000
            self.failed(self.get(), Reason.ACQUISITION_LIMIT_EXCEEDED, Retry.OPERATOR)

    def test_namespace_change(self):
        self.ops.namespace = Mock(side_effect=[(4, 5), (4, 7)])
        self.disputed(self.run_walk())

    def test_namespace_invalid(self):
        self.ops.namespace = Mock(return_value=(False, 2))
        self.disputed(self.run_walk())

    def test_large(self):
        n = 2**90 + 1
        self.ops.raw.f_blocks = self.ops.raw.f_bfree = self.ops.raw.f_bavail = n
        self.assertEqual(self.run_walk().evidence.measurement.available_bytes, n * 4096)

    def test_reserved(self):
        self.ops.raw.f_bavail = self.ops.raw.f_favail = 0
        e = self.run_walk().evidence
        self.assertEqual(e.measurement.free_bytes, 50 * 4096)
        self.assertEqual(e.measurement.free_inodes, 20)
        self.assertEqual([c.reason for c in evaluate_storage_capacity(POLICY, identity(), e).checks],
                         [Reason.CAPACITY_BYTES_LOW, Reason.CAPACITY_INODES_LOW])

    def test_equal_inode_counts(self):
        self.ops.raw.f_favail = 20
        self.assertEqual(self.run_walk().evidence.measurement.available_inodes, 20)

    def test_range_deferred(self):
        self.ops.raw.f_frsize = -1
        e = self.run_walk().evidence
        self.assertEqual(e.measurement.fragment_size, -1)
        self.assertEqual(evaluate_storage_capacity(POLICY, identity(), e).checks[0].reason,
                         Reason.CAPACITY_EVIDENCE_INVALID)

    def test_missing_fragment(self):
        del self.ops.raw.f_frsize
        self.failed(self.run_walk(), Reason.CAPACITY_EVIDENCE_INVALID, Retry.OPERATOR)

    def test_bad_scalars(self):
        with self.walk:
            for name in vars(self.ops.raw).keys() - {"f_bsize"}:
                for value in (False, 2.5, None, "private"):
                    with self.subTest(name=name, value=value), patch.object(self.ops.raw, name, value):
                        self.failed(self.get(), Reason.CAPACITY_EVIDENCE_INVALID, Retry.OPERATOR)

    def test_read_only(self):
        self.ops.raw.f_flag = 0x8001
        r = self.run_walk()
        self.assertTrue(r.read_only)
        self.assertFalse(r.findings)

    def test_negative_flags(self):
        self.ops.raw.f_flag = -1
        self.failed(self.run_walk(), Reason.CAPACITY_EVIDENCE_INVALID, Retry.OPERATOR)

    def test_missing_flags(self):
        del self.ops.raw.f_flag
        self.failed(self.run_walk(), Reason.CAPACITY_EVIDENCE_INVALID, Retry.OPERATOR)

    def test_missing_mask(self):
        self.ops.readonly_mask.return_value = None
        self.failed(self.run_walk(), Reason.NATIVE_FACILITY_UNSUPPORTED, Retry.OPERATOR)

    def test_platform(self):
        with self.walk:
            self.ops.platform = False
            self.failed(self.get(), Reason.NATIVE_PLATFORM_UNSUPPORTED, Retry.OPERATOR)

    def test_facility(self):
        with self.walk:
            self.ops.facility = False
            self.failed(self.get(), Reason.NATIVE_FACILITY_UNSUPPORTED, Retry.OPERATOR)

    def test_unsupported(self):
        self.ops.sample.side_effect = OSError(errno.ENOSYS, "private")
        self.failed(self.run_walk(), Reason.NATIVE_FACILITY_UNSUPPORTED, Retry.OPERATOR)

    def test_overflow(self):
        self.ops.sample.side_effect = OSError(errno.EOVERFLOW, "private")
        self.failed(self.run_walk(), Reason.CAPACITY_EVIDENCE_INVALID, Retry.OPERATOR)

    def test_transient(self):
        with self.walk:
            for code in (errno.EIO, errno.EINTR, errno.ENOMEM, errno.EACCES, errno.EPERM,
                         errno.EINVAL, errno.EOPNOTSUPP):
                self.ops.sample.side_effect = OSError(code, "private")
                r = self.get()
                self.failed(r, Reason.EVIDENCE_UNAVAILABLE)
                self.assertTrue(r.consistent)
                self.assertNotIn("private", repr(r.findings))

    def test_disappearance(self):
        with self.walk:
            for code in (errno.ESTALE, errno.EBADF, errno.ENODEV):
                self.ops.sample.side_effect = OSError(code, "private")
                self.disputed(self.get())

    def test_cleanup(self):
        with self.walk:
            self.ops.close_errors.add(190)
            self.ops.closed.clear()
            r = self.get()
            self.failed(r, Reason.ACQUISITION_CLEANUP_FAILED, Retry.OPERATOR)
            self.assertEqual(self.ops.closed, [190])
            self.assertFalse(r.consistent)

    def test_independent_errors(self):
        self.ops.raw.f_flag = None
        r = self.during(lambda: self.ops.close_errors.add(190))
        self.disputed(r)
        self.failed(r, Reason.CAPACITY_EVIDENCE_INVALID, Retry.OPERATOR)
        self.assertEqual(Report(r.findings).retry, Retry.OPERATOR)

    def test_unexpected(self):
        self.ops.sample.side_effect = RuntimeError("bug")
        with self.assertRaises(RuntimeError):
            self.run_walk()
        self.assertEqual(self.ops.closed.count(90), 1)

    def test_frozen(self):
        r = self.run_walk()
        with self.assertRaises(FrozenInstanceError):
            r.read_only = False

    def test_invalid_success(self):
        r = self.run_walk()
        for key, value in dict(metadata=None, namespace=(1, 0), read_only=0, window=object(),
                               consistent=1, findings=[]).items():
            with self.subTest(key=key), self.assertRaises(ValueError):
                replace(r, **{key: value})

    def test_mismatched_metadata(self):
        r = self.run_walk()
        with self.assertRaises(ValueError):
            replace(r, metadata=replace(r.metadata, mount_id=3))

    def test_missing_measurement(self):
        r = self.run_walk()
        with self.assertRaises(ValueError):
            replace(r, evidence=replace(r.evidence, measurement=None))

    def test_unrelated_findings(self):
        self.ops.sample.side_effect = OSError(errno.EIO, "private")
        r = self.run_walk()
        for findings in ((), (Check(Reason.CAPACITY_VALID, Readiness.READY, Retry.NONE),),
                         (Check(Reason.UUID_INVALID, Readiness.UNKNOWN, Retry.OPERATOR),)):
            with self.assertRaises(ValueError):
                replace(r, findings=findings)

    def test_disputed_payload(self):
        self.ops.sample.side_effect = OSError(errno.ESTALE, "private")
        r = self.run_walk()
        with self.assertRaises(ValueError):
            replace(r, read_only=False)
        with self.assertRaises(ValueError):
            replace(r, findings=(Check(Reason.EVIDENCE_UNAVAILABLE, Readiness.UNKNOWN,
                                       Retry.AUTOMATIC),))

    def test_isolation(self):
        with ExitStack() as guards:
            for name in ("os.open", "os.close", "os.stat", "os.fstat", "os.read", "os.write",
                         "os.statvfs", "os.fstatvfs", "os.dup", "fcntl.fcntl", "fcntl.ioctl",
                         "subprocess.Popen", "socket.socket"):
                guards.enter_context(patch(name, side_effect=AssertionError(name)))
            self.assertTrue(self.run_walk().consistent)

    def test_finding_dispositions(self):
        self.ops.sample.side_effect = OSError(errno.EIO, "private")
        unavailable = self.run_walk()
        disputed = replace(unavailable, consistent=False, evidence=replace(
            unavailable.evidence, consistent=False, acquisition=Acquisition.INCOMPLETE),
            findings=(Check(Reason.EVIDENCE_INCONSISTENT, Readiness.UNKNOWN, Retry.AUTOMATIC),))
        for reason, expected in (
                (Reason.EVIDENCE_INCONSISTENT, Retry.AUTOMATIC),
                (Reason.EVIDENCE_UNAVAILABLE, Retry.AUTOMATIC),
                (Reason.NATIVE_PLATFORM_UNSUPPORTED, Retry.OPERATOR),
                (Reason.NATIVE_FACILITY_UNSUPPORTED, Retry.OPERATOR),
                (Reason.ACQUISITION_CLEANUP_FAILED, Retry.OPERATOR),
                (Reason.ACQUISITION_LIMIT_EXCEEDED, Retry.OPERATOR),
                (Reason.FDINFO_INVALID, Retry.OPERATOR),
                (Reason.CAPACITY_EVIDENCE_INVALID, Retry.OPERATOR)):
            base = disputed if reason in (Reason.EVIDENCE_INCONSISTENT,
                                         Reason.ACQUISITION_CLEANUP_FAILED) else unavailable
            for state in Readiness:
                for retry in Retry:
                    with self.subTest(reason=reason, state=state, retry=retry):
                        if state is Readiness.UNKNOWN and retry is expected:
                            check = Check(reason, state, retry)
                            self.assertEqual(replace(base, findings=(check,)).findings, (check,))
                        else:
                            with self.assertRaises(ValueError):
                                replace(base, findings=(Check(reason, state, retry),))

    def test_unsupported_fdinfo_encoding(self):
        with self.walk:
            self.ops.info[90] = b"\xff\n"
            self.failed(self.get(), Reason.FDINFO_INVALID, Retry.OPERATOR)

    def test_final_unsupported_fdinfo_encoding(self):
        r = self.during(lambda: self.ops.info.update({90: b"\xff\n"}))
        self.failed(r, Reason.FDINFO_INVALID, Retry.OPERATOR)

    def test_namespace_domain(self):
        limit = 1 << 64
        with self.walk:
            for pair in ((0, 1), (limit - 1, limit - 1)):
                self.ops.namespace = Mock(return_value=pair)
                r = self.get()
                self.assertEqual(r.namespace, pair)
            for pair in ((True, 2), (1, True), (0, 0), (-1, 1), (1, -1),
                         (limit, 1), (0, limit), ((8, 1), 2)):
                with self.subTest(pair=pair):
                    self.ops.namespace = Mock(return_value=pair)
                    self.disputed(self.get())
                    with self.assertRaises(ValueError):
                        replace(r, namespace=pair)

    def test_unavailable_then_namespace_change(self):
        self.ops.sample.side_effect = OSError(errno.EIO, "private")
        self.ops.namespace = Mock(side_effect=[(4, 5), (4, 6)])
        r = self.run_walk()
        self.disputed(r)
        self.failed(r, Reason.EVIDENCE_UNAVAILABLE)
        self.assertEqual(Report(r.findings).retry, Retry.AUTOMATIC)

    def test_unavailable_then_descriptor_change(self):
        def fail(fd):
            self.ops.metadata[fd] = self.ops.metadata[1]
            raise OSError(errno.EIO, "private")
        self.ops.sample.side_effect = fail
        r = self.run_walk()
        self.failed(r, Reason.EVIDENCE_UNAVAILABLE)
        self.disputed(r)

    def test_malformed_then_namespace_change(self):
        self.ops.raw.f_blocks = False
        self.ops.namespace = Mock(side_effect=[(4, 5), (4, 6)])
        r = self.run_walk()
        self.disputed(r)
        self.failed(r, Reason.CAPACITY_EVIDENCE_INVALID, Retry.OPERATOR)
        self.assertEqual(Report(r.findings).retry, Retry.OPERATOR)

    def test_final_namespace_unavailable(self):
        self.ops.namespace = Mock(side_effect=[(4, 5), OSError(errno.EIO, "private")])
        r = self.run_walk()
        self.ops.sample.assert_called_once_with(90)
        self.failed(r, Reason.EVIDENCE_UNAVAILABLE)
        self.assertTrue(r.consistent)
        self.assertEqual(r.evidence.acquisition, Acquisition.UNAVAILABLE)
        self.assertEqual(len(r.findings), 1)

    def test_repeated_independent_failures(self):
        self.ops.sample.side_effect = OSError(errno.EIO, "private")
        self.ops.namespace = Mock(side_effect=[(4, 5), OSError(errno.EACCES, "private")])
        r = self.run_walk()
        self.failed(r, Reason.EVIDENCE_UNAVAILABLE)
        self.assertTrue(r.consistent)
        self.assertEqual(r.findings, (Check(Reason.EVIDENCE_UNAVAILABLE, Readiness.UNKNOWN,
                                            Retry.AUTOMATIC),) * 2)
