"""Writer and collector integration with synthetic data and local locks."""

import io
import multiprocessing
import tempfile
import unittest
from contextlib import contextmanager, nullcontext
from datetime import date
from pathlib import Path
from unittest.mock import patch

import collect_inform
from tests.test_storage import make_record
from uci_monitor.capture import CaptureError
from uci_monitor.locking import LockBusy, archive_lock, collector_lock
from uci_monitor.storage import StorageError, TelemetryArchive


DAY = date(2026, 12, 16)
NEXT = date(2026, 12, 17)
MAC = "02:00:00:00:00:01"


def probe_locks(directory, connection):
    with connection:
        for lock in (TelemetryArchive(directory),
                     archive_lock(directory, DAY, blocking=False),
                     archive_lock(directory, NEXT, blocking=False)):
            try:
                with lock:
                    connection.send("free")
            except LockBusy:
                connection.send("busy")


class TestWriterLocking(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name) / "archive"

    def assert_available(self):
        with collector_lock(self.directory), archive_lock(
            self.directory, DAY, blocking=False
        ):
            pass

    def test_independent_process_observes_writer_locks(self):
        ctx = multiprocessing.get_context("spawn")
        reader, writer = ctx.Pipe(duplex=False)
        with TelemetryArchive(self.directory) as archive, reader, writer:
            archive.append(make_record())
            child = ctx.Process(target=probe_locks, args=(self.directory, writer))
            child.start()
            try:
                writer.close()
                child.join(10)
                self.assertEqual(child.exitcode, 0)
                self.assertEqual([reader.recv() for _ in range(3)],
                                 ["busy", "busy", "free"])
            finally:
                if child.is_alive():
                    child.kill()
                    child.join()
                child.close()
        self.assert_available()

    def test_rotation_order_and_continuous_ownership(self):
        files = {}

        @contextmanager
        def observe(directory, day):
            with self.assertRaises(LockBusy), collector_lock(directory):
                self.fail("Ownership lost during rotation")
            with archive_lock(directory, day):
                yield
                self.assertTrue(files[day].closed)

        with patch("uci_monitor.storage.archive_lock", observe):
            with TelemetryArchive(self.directory) as archive:
                archive.append(make_record())
                files[DAY] = archive._file
                archive.append(make_record("2026-12-17T00:00:00+00:00"))
                files[NEXT] = archive._file
                with archive_lock(self.directory, DAY, blocking=False):
                    pass
                with self.assertRaises(LockBusy), archive_lock(
                    self.directory, NEXT, blocking=False
                ):
                    self.fail("New date unlocked")
        self.assert_available()

    def test_direct_append_close_and_reopen(self):
        archive = TelemetryArchive(self.directory)
        try:
            for _ in range(2):
                archive.append(make_record())
                with self.assertRaises(LockBusy), TelemetryArchive(self.directory):
                    self.fail("Second writer entered")
                archive.close()
                self.assert_available()
        finally:
            archive.close()

    def test_failed_open_releases_date_only(self):
        with TelemetryArchive(self.directory) as archive:
            (self.directory / f"inform-{DAY}.jsonl.gz").mkdir()
            with self.assertRaises(StorageError):
                archive.append(make_record())
            with archive_lock(self.directory, DAY, blocking=False):
                pass
            with self.assertRaises(LockBusy), collector_lock(self.directory):
                self.fail("Lost directory ownership")
        self.assert_available()

    def test_recovery_runs_under_lock_and_failure_unwinds(self):
        def fail_recovery(file, path):
            with self.assertRaises(LockBusy), archive_lock(
                self.directory, DAY, blocking=False
            ):
                self.fail("Recovery ran without a date lock")
            raise OSError("synthetic recovery failure")

        with self.assertRaisesRegex(StorageError, "synthetic recovery"):
            with TelemetryArchive(self.directory) as archive:
                with patch.object(archive, "recover_partial_record", fail_recovery):
                    archive.append(make_record())
        self.assert_available()

    def test_directory_symlink_does_not_change_target(self):
        target = self.directory.parent / "target"
        target.mkdir()
        target.chmod(0o755)
        self.directory.symlink_to(target, target_is_directory=True)
        with self.assertRaises(StorageError), TelemetryArchive(self.directory):
            self.fail("Opened directory symlink")
        self.assertEqual(target.stat().st_mode & 0o777, 0o755)
        self.assertEqual(list(target.iterdir()), [])

    def run_cli(self, capture, *options):
        args = ["collect_inform.py", "--archive-dir", str(self.directory),
                "--mac", MAC, "--gateway", "synthetic", "--count", "1", *options]
        errors = io.StringIO()
        with patch("sys.argv", args), patch("sys.stdout", io.StringIO()), \
                patch("sys.stderr", errors), patch.object(
                    collect_inform, "load_key", return_value=bytes(16)
                ), patch.object(
                    collect_inform, "decode_capture_line", return_value=make_record()
                ), patch.object(collect_inform, "live_capture", capture):
            status = collect_inform.main()
        return status, errors.getvalue()

    def test_busy_collector_never_starts_capture(self):
        with TelemetryArchive(self.directory):
            status, error = self.run_cli(lambda **kw: self.fail("Capture started"))
            self.assertEqual(status, 1)
            self.assertIn("Archive already in use", error)

    def test_invalid_lock_path_is_storage_failure_before_capture(self):
        self.directory.mkdir(mode=0o700)
        (self.directory / ".collector.lock").mkdir()
        status, error = self.run_cli(lambda **kw: self.fail("Capture started"))
        self.assertEqual(status, 1)
        self.assertIn("Storage failed", error)
        self.assertNotIn("Archive already in use", error)

    def test_capture_failure_releases_ownership(self):
        def fail(**kwargs):
            with self.assertRaises(LockBusy), collector_lock(self.directory):
                self.fail("Capture started without ownership")
            raise CaptureError("synthetic capture failure")

        status, error = self.run_cli(fail)
        self.assertEqual(status, 1)
        self.assertIn("Capture failed", error)
        self.assert_available()

    def test_storage_failure_releases_both_locks(self):
        with patch("uci_monitor.storage.os.fsync", side_effect=[None, OSError("disk full")]):
            status, error = self.run_cli(lambda **kw: nullcontext(["synthetic"]))
        self.assertEqual(status, 1)
        self.assertIn("Storage failed", error)
        self.assert_available()

    def test_count_limit_releases_both_locks(self):
        self.assertEqual(self.run_cli(lambda **kw: nullcontext(["synthetic"])), (0, ""))
        self.assert_available()

    def test_no_archive_does_not_touch_directory(self):
        result = self.run_cli(lambda **kw: nullcontext(["synthetic"]), "--no-archive")
        self.assertEqual(result, (0, ""))
        self.assertFalse(self.directory.exists())
