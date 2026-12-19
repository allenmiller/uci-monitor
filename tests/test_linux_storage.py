"""Coordinated synthetic Linux observations. No native calls or service authority."""

from contextlib import ExitStack
from dataclasses import FrozenInstanceError, replace
import errno
import os
from pathlib import Path
import stat
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from uuid import UUID

from tests.test_linux_access import Script as AccessScript
from tests.test_linux_credentials import EXPECTED, STATUS, Script as Credentials
from tests.test_linux_directory import ROOT, DATA, POLICY, UUID as VALUE
from uci_monitor import linux_storage as storage
from uci_monitor.deployment import Check, Readiness, Reason, Report, Retry, Role
from uci_monitor.linux_credentials import NamespaceIdentity
from uci_monitor.linux_directory import WalkWindow
from uci_monitor.linux_storage import ObservationState as State, acquire_storage_observation


class Script(AccessScript):
    """Two distinct live chains (0..3 and 10..13), one transient procfs fd."""

    def __init__(self):
        super().__init__()
        self.samples = [Credentials() for _ in range(4)]
        self.tables = [ROOT + DATA] * 4
        self.namespaces = [(4, 1)] * 6
        self.uuids = [VALUE, VALUE]
        self.handles = set()
        self.events = []
        self.metadata[3] = self.metadata[2]
        self.metadata.update({10 + i: v for i, v in self.metadata.items()})
        self.mounts = {i: 20 if i % 10 >= 2 else 10 for i in self.metadata}
        self.flags = 0
        self.generation = -1
        self.on_second = None

    def own(self, fd):
        if fd in self.handles:
            raise AssertionError("Reused live descriptor")
        self.handles.add(fd)
        return fd

    def open_path(self, name, parent):
        if parent is None:
            self.generation += 1
            if self.generation and self.on_second:
                self.on_second()
            self.events.append(("root", frozenset(self.handles)))
            fd = self.generation * 10
        else:
            fd = parent + 1
        self.paths.append((name, parent))
        self.fail(fd)
        return self.own(fd)

    def open_readable(self, fd):
        self.fail(fd + 1)
        return self.own(fd + 1)

    def open_source(self, path):
        if path.endswith("/mountinfo"):
            self.buffer = self.tables.pop(0).encode()
        else:
            fd = int(path.rsplit("/", 1)[1])
            if fd not in self.handles:
                raise AssertionError("Unknown handle")
            self.buffer = f"mnt_id: {self.mounts[fd]}\n".encode()
        return self.own(100)

    def close(self, fd):
        self.handles.remove(fd)
        super().close(fd)

    def namespace(self):
        return self.namespaces.pop(0)

    def credentials(self, expected):
        self.events.append(("credentials", len(self.handles)))
        return super().credentials(expected)

    def get_uuid(self, fd, buffer):
        self.events.append(("uuid", fd))
        value = self.uuids.pop(0)
        if isinstance(value, Exception):
            raise value
        buffer[:] = bytes([16]) + UUID(value).bytes
        return 0

    def readonly_mask(self):
        return 1

    def sample(self, fd):
        self.events.append(("capacity", fd))
        self.fail("sample")
        return SimpleNamespace(f_flag=self.flags, f_frsize=4096, f_blocks=100,
                               f_bfree=90, f_bavail=80, f_files=50, f_ffree=40, f_favail=30)


class CoordinationTests(unittest.TestCase):
    def setUp(self):
        self.ops = Script()
        self.addCleanup(self.assertFalse, self.ops.handles)

    def observe(self, policy=POLICY, expected=EXPECTED, role=Role.COLLECTOR):
        return acquire_storage_observation(policy, role, expected, operations=self.ops)

    def dispute(self, prefix=0):
        result = self.observe()
        self.assertEqual(result.state, State.DISPUTED)
        self.assertEqual(len(result.ancestors), prefix)
        for value in (result.capacity, result.identity, result.credentials,
                      result.directory, result.access):
            self.assertIsNone(value)
        self.assertTrue(all(p.access is None for p in result.ancestors))
        return result

    def root(self):
        self.ops.tables = [ROOT] * 4
        for fd in (2, 3, 12, 13):
            self.ops.metadata[fd] = (*self.ops.metadata[fd][:3], (8, 1), 4)
            self.ops.mounts[fd] = 10

    def test_dedicated(self):
        r = self.observe()
        self.assertEqual(r.state, State.COHERENT)
        self.assertFalse(r.findings)
        self.assertTrue(r.capacity.matches_finalized_walk(r.directory))
        self.assertIs(r.access.window, r.directory.window)
        self.assertFalse(r.directory.evidence.context_verified)

    def test_root(self):
        self.root()
        r = self.observe(replace(POLICY, mountpoint=Path("/")))
        self.assertEqual(r.state, State.COHERENT)
        self.assertEqual(r.identity.evidence.effective_mount_id, 10)

    def test_compressor(self):
        self.assertEqual(self.observe(role=Role.COMPRESSOR).role, Role.COMPRESSOR)

    def test_sequence(self):
        self.observe()
        self.assertEqual(self.ops.events, [
            ("credentials", 0), ("root", frozenset()), ("uuid", 3),
            ("credentials", 4), ("credentials", 4), ("capacity", 3),
            ("root", frozenset(range(4))), ("uuid", 13), ("credentials", 8)])
        self.assertEqual(self.ops.paths, [("/", None), ("example", 0), ("data", 1),
                                         ("/", None), ("example", 10), ("data", 11)])

    def test_release_order(self):
        self.observe()
        self.assertEqual([fd for fd in self.ops.closed if fd != 100], [13, 12, 11, 10, 3, 2, 1, 0])

    def test_fallback(self):
        self.root()
        for fd in (2, 3, 12, 13):
            self.ops.metadata[fd] = (stat.S_IFDIR | 0o755, 0, 0, (8, 1), 4)
        self.ops.answers[2, os.W_OK] = (-1, errno.EACCES)
        r = self.observe()
        self.assertEqual(r.state, State.INCOMPLETE)
        self.assertIsNone(r.capacity)
        self.assertIsNone(r.identity.evidence.uuid)
        self.assertEqual(len(r.access.observations), 3)
        self.assertEqual(Report(r.findings).retry, Retry.AUTOMATIC)

    def test_missing(self):
        self.ops.errors = {fd: FileNotFoundError(errno.ENOENT, "private") for fd in (2, 12)}
        r = self.observe()
        self.assertEqual(r.state, State.INCOMPLETE)
        self.assertIsNone(r.identity.evidence.effective_mount_id)
        self.assertIsNotNone(r.directory)
        self.assertIsNone(r.capacity)

    def test_inaccessible(self):
        self.ops.errors = {fd: PermissionError(errno.EACCES, "private") for fd in (2, 12)}
        self.assertEqual(self.observe().state, State.INCOMPLETE)

    def test_no_walk(self):
        self.ops.errors = {fd: PermissionError(errno.EACCES, "private") for fd in (0, 10)}
        self.assertEqual(self.observe().state, State.INCOMPLETE)

    def test_symlink_obstruction(self):
        for fd in (1, 11):
            self.ops.metadata[fd] = (stat.S_IFLNK | 0o777, 0, 0, (8, 1), 5)
        r = self.observe()
        self.assertEqual(r.state, State.INCOMPLETE)
        self.assertEqual(len(r.directory.evidence.components), 2)
        self.assertEqual(len(self.ops.paths), 4)

    def test_unreadable_both(self):
        self.ops.errors = {fd: PermissionError(errno.EACCES, "private") for fd in (3, 13)}
        r = self.observe()
        self.assertEqual(r.state, State.INCOMPLETE)
        self.assertIsNone(r.access)
        self.assertIsNotNone(r.directory)
        self.assertIsNone(r.capacity)

    def test_unreadable_final(self):
        self.ops.errors[13] = PermissionError(errno.EACCES, "private")
        self.assertEqual(self.observe().state, State.UNAVAILABLE)

    def test_capacity_only_failure(self):
        self.ops.errors["sample"] = OSError(errno.EIO, "private")
        r = self.observe()
        self.assertEqual(r.state, State.INCOMPLETE)
        self.assertEqual(r.identity.evidence.uuid.value, VALUE)
        self.assertIsNotNone(r.access)
        self.assertIsNone(r.capacity)

    def test_malformed_capacity(self):
        self.ops.flags = False
        r = self.observe()
        self.assertEqual(r.state, State.INCOMPLETE)
        self.assertEqual(Report(r.findings).retry, Retry.OPERATOR)

    def test_allocation_activity(self):
        self.ops.on_second = lambda: setattr(self.ops, "sample", None)
        self.assertEqual(self.observe().state, State.COHERENT)

    def test_no_threshold_decision(self):
        r = self.observe(replace(POLICY, minimum_available_bytes=2**50))
        self.assertEqual(r.state, State.COHERENT)

    def test_unknown_access(self):
        self.ops.answers[2, os.R_OK] = (-1, errno.EIO)
        r = self.observe()
        self.assertEqual(r.state, State.INCOMPLETE)
        self.assertIs(r.access.observations[-1].read, storage.Probe.UNKNOWN)
        self.assertIsNotNone(r.capacity)

    def test_missing_initial_credentials(self):
        self.ops.samples[0].docs[0] = PermissionError("private")
        self.assertEqual(self.observe().state, State.UNAVAILABLE)

    def test_missing_final_credentials(self):
        self.ops.samples[-1].docs[0] = PermissionError("private")
        self.assertEqual(self.observe().state, State.UNAVAILABLE)

    def test_invalid_expected_independent(self):
        self.ops.samples[0].docs[0] = PermissionError("private")
        r = self.observe(expected=replace(EXPECTED, uid=0))
        self.assertEqual(r.findings[0].reason, Reason.SERVICE_IDENTITY_INVALID)
        self.assertEqual(Report(r.findings).retry, Retry.OPERATOR)

    def test_expected_invalid_disputed(self):
        self.ops.uuids[-1] = str(UUID(int=2))
        r = self.observe(expected=replace(EXPECTED, gid=0))
        self.assertEqual(r.state, State.DISPUTED)
        self.assertEqual(r.findings[0].reason, Reason.SERVICE_IDENTITY_INVALID)

    def test_stable_mismatch(self):
        r = self.observe(expected=replace(EXPECTED, uid=3000))
        self.assertEqual(r.state, State.INCOMPLETE)
        self.assertEqual(sum(c.reason is Reason.SERVICE_IDENTITY_MISMATCH for c in r.findings), 1)
        self.assertFalse(self.ops.calls)

    def test_transient_mismatch(self):
        self.ops.samples[-1].docs[::3] = [STATUS.replace(b"1100", b"2000")] * 2
        self.assertEqual(Report(self.dispute().findings).retry, Retry.AUTOMATIC)

    def test_access_credentials_change(self):
        for sample in self.ops.samples[1:3]:
            sample.threads = [93] * 3
        self.dispute()

    def test_thread_change(self):
        self.ops.samples[-1].threads = [98] * 3
        self.dispute()

    def test_user_namespace_change(self):
        self.ops.samples[-1].namespaces["user"] = [NamespaceIdentity(4, 8)] * 3
        self.dispute()

    def test_mount_namespace_change(self):
        self.ops.samples[-1].namespaces["mnt"] = [NamespaceIdentity(4, 9)] * 3
        self.dispute()

    def test_mount_provider_namespace(self):
        self.ops.namespaces[-2:] = [(4, 2)] * 2
        self.dispute()

    def test_capacity_namespace(self):
        self.ops.namespaces[2:4] = [(4, 2)] * 2
        self.dispute()

    def test_uid_map_change(self):
        self.ops.samples[-1].docs[1::3] = [b"0 0 2000\n"] * 2
        self.dispute()

    def test_gid_map_change(self):
        self.ops.samples[-1].docs[2::3] = [b"0 0 2000\n"] * 2
        self.dispute()

    def test_groups_change(self):
        self.ops.samples[-1].docs[::3] = [STATUS.replace(b"8 7 8", b"10")] * 2
        self.dispute()

    def test_capability_change(self):
        self.ops.samples[-1].docs[::3] = [STATUS.replace(b"CapEff: 0", b"CapEff: 1")] * 2
        self.assertEqual(Report(self.dispute().findings).retry, Retry.AUTOMATIC)

    def test_access_wrong_window(self):
        real = storage.acquire_directory_access
        def swap(*args, **kwargs):
            a = real(*args, **kwargs)
            token = WalkWindow()
            return replace(a, window=token, observations=tuple(
                replace(p, window=token) for p in a.observations))
        with patch.object(storage, "acquire_directory_access", swap):
            self.dispute()

    def test_capacity_wrong_window(self):
        real = storage.acquire_directory_capacity
        with patch.object(storage, "acquire_directory_capacity",
                          lambda *a, **kw: replace(real(*a, **kw), window=WalkWindow())):
            self.dispute()

    def test_capacity_copied_leaf(self):
        real = storage.acquire_directory_capacity
        def swap(*args, **kwargs):
            k = real(*args, **kwargs)
            return replace(k, metadata=replace(k.metadata))
        with patch.object(storage, "acquire_directory_capacity", swap):
            self.dispute(2)

    def test_path_replacement(self):
        for fd in (12, 13):
            self.ops.metadata[fd] = (*self.ops.metadata[fd][:4], 900)
        self.dispute(2)
        self.assertEqual(self.ops.metadata[3][-1], 2)

    def test_original_descriptor_changed(self):
        def change():
            self.ops.metadata[3] = (*self.ops.metadata[3][:4], 33)
        self.ops.on_second = change
        self.dispute()

    def test_ancestor_changed(self):
        self.ops.metadata[11] = (*self.ops.metadata[1][:4], 123)
        self.dispute(1)

    def test_root_changed(self):
        self.ops.metadata[10] = (*self.ops.metadata[0][:4], 333)
        self.dispute()

    def test_uid_changed(self):
        self.ops.metadata[11] = (stat.S_IFDIR | 0o750, 2, 10, (8, 1), 3)
        self.dispute(1)

    def test_gid_changed(self):
        self.ops.metadata[11] = (stat.S_IFDIR | 0o750, 0, 12, (8, 1), 3)
        self.dispute(1)

    def test_mode_changed(self):
        self.ops.metadata[11] = (stat.S_IFDIR | 0o751, 0, 10, (8, 1), 3)
        self.dispute(1)

    def test_type_changed(self):
        self.ops.metadata[11] = (stat.S_IFREG | 0o750, 0, 10, (8, 1), 3)
        self.dispute(1)

    def test_mount_id_changed(self):
        self.ops.mounts[11] = 30
        self.dispute(1)

    def test_device_changed(self):
        self.ops.metadata[11] = (stat.S_IFDIR | 0o750, 0, 10, (8, 3), 3)
        self.dispute(1)

    def test_leaf_missing_now(self):
        self.ops.errors[12] = FileNotFoundError(errno.ENOENT, "private")
        self.dispute(2)

    def test_leaf_inaccessible_now(self):
        self.ops.errors[12] = PermissionError(errno.EACCES, "private")
        self.assertEqual(self.observe().state, State.UNAVAILABLE)

    def test_uuid_changed(self):
        self.ops.uuids[1] = str(UUID(int=3))
        self.dispute(2)

    def test_second_uuid_unavailable(self):
        self.ops.uuids[1] = OSError(errno.EIO, "private")
        r = self.observe()
        self.assertEqual(r.state, State.INCOMPLETE)
        self.assertIsNone(r.identity.evidence.uuid)
        self.assertIsNone(r.capacity)

    def test_initial_uuid_unavailable(self):
        self.ops.uuids[0] = OSError(errno.EIO, "private")
        self.assertIsNone(self.observe().identity.evidence.uuid)

    def test_second_uuid_unsupported(self):
        self.ops.uuids[1] = OSError(errno.ENOTTY, "private")
        self.assertEqual(Report(self.observe().findings).retry, Retry.OPERATOR)

    def test_repeated_failures(self):
        self.ops.uuids = [OSError(errno.ENOTTY, "private")] * 2
        r = self.observe()
        self.assertEqual(sum(c.reason is Reason.NATIVE_FACILITY_UNSUPPORTED
                             for c in r.findings), 2)

    def test_mount_replaced(self):
        self.ops.tables[2:] = [ROOT + DATA.replace("ext4", "other")] * 2
        self.dispute(2)

    def test_unrelated_mount(self):
        self.ops.tables[-1] += "40 10 9:0 / /else rw - ext4 x rw\n"
        self.assertEqual(self.observe().state, State.COHERENT)

    def test_mount_order(self):
        self.ops.tables[-1] = DATA + ROOT
        self.assertEqual(self.observe().state, State.COHERENT)

    def test_mount_option_noise(self):
        self.ops.tables[-1] = ROOT + DATA.replace("rw", "rw,nosuid")
        self.assertEqual(self.observe().state, State.COHERENT)

    def test_parent_visible(self):
        self.ops.tables[2:] = [ROOT + DATA + "1 1 9:0 / /other rw - ext4 x rw\n"] * 2
        self.dispute()

    def test_invalid_table(self):
        self.ops.tables = ["bad\n"] * 4
        r = self.observe()
        self.assertEqual(r.state, State.UNAVAILABLE)
        self.assertEqual(Report(r.findings).retry, Retry.OPERATOR)

    def test_mount_read_only(self):
        self.ops.tables[-1] = ROOT + DATA.replace("rw", "ro", 1)
        self.dispute(2)

    def test_superblock_read_only(self):
        self.ops.tables[1] = ROOT + DATA.replace("fake rw", "fake ro")
        self.dispute(2)

    def test_consistent_read_only(self):
        self.ops.tables = [ROOT + DATA.replace("fake rw", "fake ro")] * 4
        self.ops.flags = 1
        r = self.observe()
        self.assertTrue(r.capacity.read_only)
        self.assertFalse(r.findings)

    def test_read_only_contradiction(self):
        self.ops.flags = 1
        self.dispute(2)

    def test_root_restriction_change(self):
        self.ops.tables[-1] = ROOT.replace("rw", "ro") + DATA
        self.dispute()

    def test_failed_primary_finalization(self):
        self.ops.close_errors.add(3)
        r = self.observe()
        self.assertEqual(r.state, State.UNAVAILABLE)
        self.assertEqual(Report(r.findings).retry, Retry.OPERATOR)

    def test_failed_secondary_finalization(self):
        self.ops.close_errors.add(13)
        self.assertEqual(self.observe().state, State.UNAVAILABLE)

    def test_multiple_cleanup_failures(self):
        self.ops.close_errors.update((0, 3, 10, 13))
        r = self.observe()
        self.assertEqual(sum(c.reason is Reason.ACQUISITION_CLEANUP_FAILED
                             for c in r.findings), 4)
        for fd in self.ops.close_errors:
            self.assertEqual(self.ops.closed.count(fd), 1)

    def test_unexpected_uuid_exception(self):
        self.ops.uuids[-1] = RuntimeError("bug")
        with self.assertRaises(RuntimeError):
            self.observe()
        self.assertEqual(self.ops.closed.count(0), 1)
        self.assertEqual(self.ops.closed.count(10), 1)

    def test_unexpected_capacity_exception(self):
        self.ops.errors["sample"] = RuntimeError("bug")
        with self.assertRaises(RuntimeError):
            self.observe()
        self.assertEqual(self.ops.closed.count(0), 1)

    def test_diagnostics(self):
        self.ops.errors["sample"] = OSError(errno.EIO, "private")
        r = self.observe()
        self.assertNotIn("private", repr(r.findings))
        self.assertNotIn(str(POLICY.archive_directory), repr(r))

    def test_frozen(self):
        r = self.observe()
        with self.assertRaises(FrozenInstanceError):
            r.state = State.UNAVAILABLE

    def test_bad_state(self):
        r = self.observe()
        with self.assertRaises(ValueError):
            replace(r, state=State.DISPUTED)

    def test_bad_findings(self):
        r = self.observe()
        with self.assertRaises(ValueError):
            replace(r, findings=[])
        with self.assertRaises(ValueError):
            replace(r, findings=(Check(Reason.CONFIG_VALID, Readiness.READY, Retry.NONE),))

    def test_disputed_payload(self):
        self.ops.uuids[1] = str(UUID(int=4))
        r = self.dispute(2)
        with self.assertRaises(ValueError):
            replace(r, ancestors=r.ancestors + (r.ancestors[-1],))
        with self.assertRaises(ValueError):
            replace(r, capacity=object())

    def test_foreign_walk_access(self):
        r = self.observe()
        other = acquire_storage_observation(POLICY, Role.COLLECTOR, EXPECTED, operations=Script())
        with self.assertRaises(ValueError):
            replace(r, access=other.access)

    def test_foreign_capacity(self):
        r = self.observe()
        with self.assertRaises(ValueError):
            replace(r, capacity=replace(r.capacity, window=WalkWindow()))

    def test_isolation(self):
        with ExitStack() as guards:
            for name in ("os.open", "os.close", "os.stat", "os.fstat", "os.read", "os.write",
                         "os.statvfs", "os.fstatvfs", "os.dup", "fcntl.fcntl", "fcntl.ioctl",
                         "subprocess.Popen", "socket.socket", "ctypes.CDLL", "threading.get_native_id"):
                guards.enter_context(patch(name, side_effect=AssertionError(name)))
            self.assertEqual(self.observe().state, State.COHERENT)

    def test_mount_wrong_window(self):
        real = storage.acquire_storage_identity
        def swap(*args, **kwargs):
            return real(*args, **dict(kwargs, _window=WalkWindow()))
        with patch.object(storage, "acquire_storage_identity", swap):
            self.dispute()

    def test_other_identity_window(self):
        r = self.observe()
        other = acquire_storage_observation(POLICY, Role.COLLECTOR, EXPECTED, operations=Script())
        with self.assertRaises(ValueError):
            replace(r, identity=other.identity)

    def test_invalid_final_mount_namespace(self):
        self.ops.namespaces[-1] = (4, True)
        self.dispute()

    def test_partial_access_obstruction(self):
        self.ops.answers[1, os.W_OK] = (0, 0)
        r = self.observe()
        self.assertIs(r.state, State.INCOMPLETE)
        self.assertEqual(len(r.access.observations), 2)
        self.assertIs(r.access.observations[-1].write, storage.Probe.ALLOWED)

    def test_disputed_access_credentials(self):
        self.ops.samples[2].threads = [89] * 3
        self.dispute()

    def test_final_topology_unavailable(self):
        self.ops.tables[-1] = ""
        r = self.observe()
        self.assertIs(r.state, State.UNAVAILABLE)
        self.assertIsNone(r.identity)

    def test_stacked_mount(self):
        self.ops.tables = [ROOT + DATA + DATA.replace("20 10", "30 10")] * 4
        self.assertIs(self.observe().state, State.UNAVAILABLE)

    def test_same_mount_id_new_device(self):
        self.ops.tables[2:] = [ROOT + DATA.replace("8:2", "8:3")] * 2
        for fd in (12, 13):
            self.ops.metadata[fd] = (*self.ops.metadata[fd][:3], (8, 3), 2)
        self.dispute(2)

    def test_read_only_source_changes(self):
        self.ops.tables = ([ROOT + DATA.replace("rw", "ro", 1)] * 2
                           + [ROOT + DATA.replace("fake rw", "fake ro")] * 2)
        self.ops.flags = 1
        self.dispute(2)

    def test_repeated_provider_errors_and_dispute(self):
        self.ops.uuids = [OSError(errno.ENOTTY, "private")] * 2
        self.ops.tables[-1] = ROOT + DATA.replace("rw", "ro", 1)
        r = self.dispute(2)
        self.assertEqual(sum(c.reason is Reason.NATIVE_FACILITY_UNSUPPORTED
                             for c in r.findings), 2)
        self.assertIs(Report(r.findings).retry, Retry.OPERATOR)

    def test_fallback_unreadable(self):
        self.root()
        self.ops.errors = {fd: PermissionError(errno.EACCES, "private") for fd in (3, 13)}
        r = self.observe()
        self.assertIs(r.state, State.INCOMPLETE)
        self.assertIsNotNone(r.access)
        self.assertIsNone(r.capacity)

    def test_recovery_independent_window(self):
        self.ops.uuids[1] = str(UUID(int=4))
        self.dispute(2)
        self.ops = Script()
        self.assertIs(self.observe().state, State.COHERENT)

    def test_unavailable_final_credentials_with_uuid_change(self):
        self.ops.samples[-1].docs[0] = PermissionError("private")
        self.ops.uuids[1] = str(UUID(int=9))
        r = self.dispute()
        self.assertIn(Reason.EVIDENCE_UNAVAILABLE, [c.reason for c in r.findings])

    def test_no_extra_provider_failure(self):
        self.ops.errors["sample"] = PermissionError(errno.EACCES, "private")
        self.assertEqual(self.observe().findings, (
            Check(Reason.EVIDENCE_UNAVAILABLE, Readiness.UNKNOWN, Retry.AUTOMATIC),))

    def test_no_credentials_substitution(self):
        r = self.observe()
        with self.assertRaises(ValueError):
            replace(r, credentials=object())

    def test_cannot_retain_payload_after_cleanup_failure(self):
        r = self.observe()
        issue = Check(Reason.ACQUISITION_CLEANUP_FAILED, Readiness.UNKNOWN, Retry.OPERATOR)
        with self.assertRaises(ValueError):
            replace(r, state=State.INCOMPLETE, findings=(issue,))

    def test_unsupported_native_platform_without_io(self):
        with patch("sys.platform", "darwin"), patch("os.open", side_effect=AssertionError), \
                patch("os.stat", side_effect=AssertionError), \
                patch("threading.get_native_id", side_effect=AssertionError):
            r = acquire_storage_observation(POLICY, Role.COLLECTOR, EXPECTED)
        self.assertIs(r.state, State.UNAVAILABLE)
        self.assertIs(Report(r.findings).retry, Retry.OPERATOR)

    def test_unavailable_ancestor_cover(self):
        real = storage._cover
        def incomplete(snapshot, path):
            return None if path == Path("/example") else real(snapshot, path)
        with patch.object(storage, "_cover", incomplete):
            r = self.observe()
        self.assertIs(r.state, State.UNAVAILABLE)
        self.assertIsNone(r.directory)
        self.assertIsNone(r.access)
        self.assertNotIn(Reason.EVIDENCE_INCONSISTENT, [c.reason for c in r.findings])

    def test_unknown_cover_does_not_hide_device_conflict(self):
        for fd in (1, 11):
            self.ops.metadata[fd] = (*self.ops.metadata[fd][:3], (8, 7), 3)
        real = storage._cover
        def incomplete(snapshot, path):
            return None if path == Path("/") else real(snapshot, path)
        with patch.object(storage, "_cover", incomplete):
            self.dispute()

    def test_missing_root_topology_without_descriptor(self):
        self.ops.tables = [DATA] * 4
        self.ops.errors = {fd: PermissionError(errno.EACCES, "private") for fd in (3, 13)}
        r = self.observe()
        self.assertIs(r.state, State.UNAVAILABLE)
        self.assertIsNone(r.directory)

    def test_stable_ancestor_mount_conflict(self):
        self.ops.mounts[1] = self.ops.mounts[11] = 30
        self.dispute(1)

    def test_dedicated_mount_covered(self):
        over = "30 20 8:3 / /example/data rw - ext4 over rw\n"
        self.ops.tables = [ROOT + DATA + over] * 4
        for fd in (2, 3, 12, 13):
            self.ops.metadata[fd] = (*self.ops.metadata[fd][:3], (8, 3), 4)
            self.ops.mounts[fd] = 30
        r = self.observe()
        self.assertIs(r.state, State.UNAVAILABLE)
        self.assertIsNone(r.access)

    def test_intervening_mount_is_not_fallback(self):
        self.ops.tables = [ROOT + "30 10 8:3 / /example rw - ext4 other rw\n"] * 4
        for fd in (1, 2, 3, 11, 12, 13):
            self.ops.metadata[fd] = (*self.ops.metadata[fd][:3], (8, 3), 3 if fd % 10 == 1 else 4)
            self.ops.mounts[fd] = 30
        r = self.observe()
        self.assertIs(r.state, State.INCOMPLETE)
        self.assertIsNone(r.access)
        self.assertIsNone(r.capacity)
        self.assertEqual(r.identity.evidence.effective_mount_id, 30)

    def test_wrong_filesystem_is_not_fallback(self):
        self.ops.tables = [ROOT + DATA.replace("ext4", "other")] * 4
        r = self.observe()
        self.assertIs(r.state, State.INCOMPLETE)
        self.assertIsNone(r.access)
        self.assertIsNone(r.capacity)

    def test_missing_uuid_is_not_fallback(self):
        self.ops.uuids = [OSError(errno.EIO, "private")] * 2
        r = self.observe()
        self.assertIs(r.state, State.INCOMPLETE)
        self.assertIsNone(r.access)

    def test_missing_fallback_leaf(self):
        self.root()
        self.ops.errors = {fd: FileNotFoundError(errno.ENOENT, "private") for fd in (2, 12)}
        r = self.observe()
        self.assertIsNone(r.access)
        self.assertIsNotNone(r.directory)

    def test_inaccessible_fallback_leaf(self):
        self.root()
        self.ops.errors = {fd: PermissionError(errno.EACCES, "private") for fd in (2, 12)}
        r = self.observe()
        self.assertIsNone(r.access)
        self.assertIs(r.state, State.INCOMPLETE)

    def test_fallback_leaf_association_disputed(self):
        self.root()
        self.ops.mounts[2] = self.ops.mounts[12] = 80
        self.ops.errors = {fd: PermissionError(errno.EACCES, "private") for fd in (3, 13)}
        self.dispute(2)

    def test_capacity_local_namespace_dispute(self):
        self.ops.namespaces[3] = (4, 9)
        self.dispute()

    def test_capacity_lost_association(self):
        self.ops.errors["sample"] = OSError(errno.ESTALE, "private")
        self.dispute()

    def test_capacity_dispute_and_uuid_change(self):
        self.ops.namespaces[2] = (4, 8)
        self.ops.uuids[-1] = str(UUID(int=9))
        self.dispute()

    def test_cleanup_with_leaf_dispute_suppresses_prefix(self):
        self.ops.close_errors.add(10)
        self.ops.uuids[-1] = str(UUID(int=9))
        self.assertIs(Report(self.dispute().findings).retry, Retry.OPERATOR)

    def test_prefix_requires_four_positive_associations(self):
        self.ops.uuids[-1] = str(UUID(int=9))
        self.ops.tables[1] = ROOT.replace("rw", "ro", 1) + DATA
        self.dispute()

    def test_policy_substitution(self):
        r = self.observe()
        for policy in (replace(POLICY, filesystem_uuid=str(UUID(int=7))),
                       replace(POLICY, mountpoint=Path("/")),
                       replace(POLICY, minimum_available_bytes=1)):
            with self.subTest(policy=policy), self.assertRaises(ValueError):
                replace(r, policy=policy)

    def test_request_substitution(self):
        r = self.observe()
        with self.assertRaises(ValueError):
            replace(r, role=Role.COMPRESSOR)
        with self.assertRaises(ValueError):
            replace(r, expected=replace(EXPECTED, uid=1005))

    def test_unrelated_unknown(self):
        self.ops.errors["sample"] = OSError(errno.EIO, "private")
        r = self.observe()
        for reason, retry in ((Reason.PREREQUISITE_UNAVAILABLE, Retry.AUTOMATIC),
                              (Reason.MOUNT_AMBIGUOUS, Retry.AUTOMATIC),
                              (Reason.EVIDENCE_UNAVAILABLE, Retry.OPERATOR)):
            with self.subTest(reason=reason), self.assertRaises(ValueError):
                replace(r, findings=(Check(reason, Readiness.UNKNOWN, retry),))

    def test_preserve_repeated_findings(self):
        self.ops.uuids = [OSError(errno.ENOTTY, "private")] * 2
        r = self.observe()
        self.assertEqual(len(r.findings), 2)
        self.assertEqual(r.findings[0], r.findings[1])
        with self.assertRaises(ValueError):
            replace(r, findings=r.findings[:1])

    def test_read_only_substitution(self):
        r = self.observe()
        with self.assertRaises(ValueError):
            replace(r, capacity=replace(r.capacity, read_only=True))

    def test_incomplete_walk_cannot_be_coherent(self):
        r = self.observe()
        e = replace(r.directory.evidence, acquisition=storage.Acquisition.INCOMPLETE)
        with self.assertRaises(ValueError):
            replace(r, directory=replace(r.directory, evidence=e))

    def test_payload_state_substitution(self):
        r = self.observe()
        with self.assertRaises(ValueError):
            replace(r, state=State.INCOMPLETE,
                    findings=(Check(Reason.EVIDENCE_UNAVAILABLE, Readiness.UNKNOWN,
                                    Retry.AUTOMATIC),))

    def test_ordinary_activity_during_window(self):
        # The synthetic filesystem changes outside the identity projection.
        observed = []
        facts = SimpleNamespace(mtime=1, ctime=2, free=90, available=80)
        inspect = self.ops.inspect
        sample = self.ops.sample
        def metadata(fd):
            observed.append((fd, facts.mtime, facts.ctime))
            return inspect(fd)
        def counters(fd):
            raw = sample(fd)
            raw.f_bfree, raw.f_bavail = facts.free, facts.available
            return raw
        def allocate():
            facts.mtime, facts.ctime = 7, 8
            facts.free, facts.available = 60, 50
        self.ops.inspect = metadata
        self.ops.sample = counters
        self.ops.on_second = allocate
        r = self.observe()
        self.assertIs(r.state, State.COHERENT)
        self.assertIn((3, 1, 2), observed)
        self.assertIn((3, 7, 8), observed)
        self.assertEqual(r.capacity.evidence.measurement.available_blocks, 80)
        self.assertEqual(facts.available, 50)
        self.assertEqual(self.ops.events.count(("capacity", 3)), 1)

    def test_unlocalized_access_association(self):
        real = storage.acquire_directory_access
        def substitute(*args, **kwargs):
            access = real(*args, **kwargs)
            root = access.observations[0]
            copy = replace(root, metadata=replace(root.metadata))
            return replace(access, observations=(copy,) + access.observations[1:])
        with patch.object(storage, "acquire_directory_access", substitute):
            self.dispute()

    def test_provider_encoding_failure_retains_operator_retry(self):
        self.ops.samples[0].docs[0] = b"\xff\n"
        r = self.observe()
        self.assertIs(r.state, State.UNAVAILABLE)
        self.assertIn(Check(Reason.EVIDENCE_UNAVAILABLE, Readiness.UNKNOWN,
                            Retry.OPERATOR), r.findings)

    def test_stable_wrong_uuid_is_observed_without_policy_decision(self):
        self.ops.uuids = [str(UUID(int=7))] * 2
        r = self.observe()
        self.assertIs(r.state, State.COHERENT)
        self.assertEqual(r.identity.evidence.uuid.value, str(UUID(int=7)))
        self.assertFalse(r.findings)
