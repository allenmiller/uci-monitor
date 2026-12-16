"""Exercise advisory locks on temporary files with independent processes."""

import errno
import multiprocessing
import os
import stat
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch

from uci_monitor.locking import LockBusy, archive_lock, collector_lock


DAY = date(2026, 12, 15)
NEXT_DAY = date(2026, 12, 16)


def hold_lock(directory, day, connection, wait):
    """Signal readiness only after acquisition, then wait for explicit release."""
    if wait:
        try:
            with archive_lock(directory, day, blocking=False):
                raise AssertionError("Expected parent to hold the date lock")
        except LockBusy:
            connection.send("busy")
    lock = collector_lock(directory) if day is None else archive_lock(directory, day)
    with connection, lock:
        connection.send("locked")
        connection.recv()


class TestLocking(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)

    def start_holder(self, day=None, *, wait=False):
        # Spawn avoids inheriting the parent's open lock descriptors.
        context = multiprocessing.get_context("spawn")
        parent, child = context.Pipe()
        self.addCleanup(parent.close)
        process = context.Process(target=hold_lock, args=(self.directory, day, child, wait))
        with child:
            process.start()
        self.addCleanup(self.cleanup_holder, process)
        self.assertTrue(parent.poll(10), "Lock holder failed to signal readiness")
        self.assertEqual(parent.recv(), "busy" if wait else "locked")
        return process, parent

    @staticmethod
    def cleanup_holder(process):
        if process.is_alive():
            process.kill()
        process.join(10)
        process.close()

    def release_holder(self, process, connection):
        connection.send("release")
        process.join(10)
        self.assertEqual(process.exitcode, 0)

    def test_collector_contention_and_release(self):
        process, connection = self.start_holder()
        with self.assertRaises(LockBusy):
            with collector_lock(self.directory):
                self.fail("Second collector acquired the lock")
        self.release_holder(process, connection)
        with collector_lock(self.directory) as path:
            self.assertEqual(path.name, ".collector.lock")

    def test_date_contention_and_independence(self):
        process, connection = self.start_holder(DAY)
        with self.assertRaises(LockBusy):
            with archive_lock(self.directory, DAY, blocking=False):
                self.fail("Busy date was acquired")
        with archive_lock(self.directory, NEXT_DAY, blocking=False) as path:
            self.assertEqual(path.name, ".inform-2026-12-16.lock")
        self.release_holder(process, connection)
        with archive_lock(self.directory, DAY, blocking=False):
            pass

    def test_blocking_handoff(self):
        with archive_lock(self.directory, DAY):
            process, connection = self.start_holder(DAY, wait=True)
        self.assertTrue(connection.poll(10), "Waiting process did not acquire lock")
        self.assertEqual(connection.recv(), "locked")
        self.release_holder(process, connection)

    def test_process_termination_releases_lock(self):
        process, _ = self.start_holder(DAY)
        process.terminate()
        process.join(10)
        self.assertIsNotNone(process.exitcode)
        self.assertLess(process.exitcode, 0)
        with archive_lock(self.directory, DAY, blocking=False):
            pass

    def test_exception_releases_lock(self):
        with self.assertRaisesRegex(RuntimeError, "synthetic failure"):
            with collector_lock(self.directory):
                raise RuntimeError("synthetic failure")
        with collector_lock(self.directory):
            pass

    def test_stable_file_and_permissions(self):
        with archive_lock(self.directory, DAY) as path:
            original = path.stat()
            self.assertEqual(stat.S_IMODE(original.st_mode), 0o600)
        self.assertTrue(path.exists())
        path.chmod(0o644)
        with archive_lock(self.directory, DAY, blocking=False) as reopened:
            self.assertTrue(os.path.samestat(original, reopened.stat()))
            self.assertEqual(stat.S_IMODE(reopened.stat().st_mode), 0o600)
        self.assertTrue(path.exists())

    def test_symlink_rejected(self):
        target = self.directory / "target"
        target.touch()
        target.chmod(0o644)
        (self.directory / ".collector.lock").symlink_to(target)
        with self.assertRaises(OSError):
            with collector_lock(self.directory):
                self.fail("Opened symlink")
        self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o644)

    def test_unexpected_types_rejected(self):
        path = self.directory / ".collector.lock"
        target = self.directory / "target"
        target.touch()
        for create in (os.mkfifo, os.mkdir, lambda name: os.link(target, name)):
            with self.subTest(create=create):
                create(path)
                with self.assertRaises(OSError):
                    with collector_lock(self.directory):
                        self.fail("Opened unsafe lock file")
                if path.is_dir():
                    path.rmdir()
                else:
                    path.unlink()

    def test_directory_symlink_rejected(self):
        link = self.directory / "link"
        link.symlink_to(self.directory, target_is_directory=True)
        with self.assertRaises(OSError):
            with collector_lock(link):
                self.fail("Followed directory symlink")

    def test_filesystem_error_propagates_and_descriptor_closes(self):
        error = OSError(errno.EIO, "synthetic I/O failure")
        with patch("uci_monitor.locking.fcntl.flock", side_effect=error) as flock:
            with self.assertRaises(OSError) as caught:
                with collector_lock(self.directory):
                    self.fail("Unexpected acquisition")
        self.assertIs(caught.exception, error)
        with self.assertRaises(OSError) as closed:
            os.fstat(flock.call_args.args[0])
        self.assertEqual(closed.exception.errno, errno.EBADF)

    def test_datetime_rejected(self):
        with self.assertRaises(TypeError):
            archive_lock(self.directory, datetime(2026, 12, 15))
