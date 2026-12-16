"""Synthetic recovery and filesystem failure tests."""

import json
import os
import stat
import tempfile
import unittest
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from unittest.mock import patch

from tests.test_storage import make_record
from uci_monitor import storage
from uci_monitor.filesystem import open_archive_file
from uci_monitor.locking import LockBusy, archive_lock, collector_lock
from uci_monitor.storage import StorageError, TelemetryArchive


DAY = date(2026, 12, 16)
NEXT = date(2026, 12, 17)
TAIL = b'{"private":"synthetic-marker\xff'
RECORD = json.dumps(make_record()).encode()


class TestDurability(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / f"inform-{DAY}.jsonl"

    def append(self, sync=True):
        with TelemetryArchive(self.root, sync=sync) as archive:
            archive.append(make_record())

    def saved(self):
        return list(self.root.glob("*.recovery-*.bin"))

    def assert_free(self, day=DAY):
        with collector_lock(self.root), archive_lock(self.root, day, blocking=False):
            pass

    def test_valid_unterminated_record_preserves_formatting(self):
        record = make_record()
        record["document"]["note"] = "é" * 40000
        raw = json.dumps(record, ensure_ascii=False).encode()
        self.path.write_bytes(RECORD + b"\n" + raw)
        with self.assertLogs(level="WARNING") as logs:
            self.append()
        self.assertIn("Restored missing newline", logs.output[0])
        self.assertTrue(self.path.read_bytes().startswith(RECORD + b"\n" + raw + b"\n"))
        self.assertEqual(self.saved(), [])

    def test_no_complete_record_and_invalid_utf8(self):
        self.path.write_bytes(TAIL)
        with self.assertLogs(level="WARNING") as logs:
            self.append()
        self.assertNotIn("synthetic-marker", str(logs.output))
        saved, = self.saved()
        self.assertEqual(saved.read_bytes(), TAIL)
        self.assertEqual(json.loads(self.path.read_bytes()), make_record())

    def test_invalid_envelopes_are_preserved(self):
        bad = [b"{}", b"[]", b"null", b'{"capture":{},"header":{},"document":{}}',
               RECORD.replace(b'"frame": 1', b'"frame": 1, "frame": 2'),
               RECORD.replace(b'"frame": 1', b'"frame": true'),
               RECORD.replace(b'"uptime": 1000', b'"uptime": NaN'),
               json.dumps(dict(make_record(), document=[])).encode()]
        for raw in bad:
            with self.subTest(raw=raw), self.assertLogs(level="WARNING"):
                before = set(self.saved())
                self.path.write_bytes(raw)
                self.append()
                saved, = set(self.saved()) - before
                self.assertEqual(saved.read_bytes(), raw)
                self.assertEqual(json.loads(self.path.read_bytes()), make_record())

    def test_recovery_collision(self):
        existing = self.root / f"{self.path.name}.recovery-first.bin"
        existing.write_bytes(b"untouched")
        self.path.write_bytes(TAIL)
        with patch("tempfile._get_candidate_names", return_value=iter(["first", "second"])):
            with self.assertLogs(level="WARNING"):
                self.append()
        self.assertEqual(existing.read_bytes(), b"untouched")
        other, = set(self.saved()) - {existing}
        self.assertEqual(other.read_bytes(), TAIL)

    def test_creation_failure(self):
        original = RECORD + b"\n" + TAIL
        self.path.write_bytes(original)
        with patch("tempfile.NamedTemporaryFile", side_effect=OSError("full")):
            with self.assertRaises(StorageError):
                self.append()
        self.assertEqual(self.path.read_bytes(), original)
        self.assert_free()

    def test_recovery_sync_order_and_failures(self):
        original = RECORD + b"\n" + TAIL
        for failure in (2, 3, 4, None):
            with self.subTest(failure=failure):
                self.path.write_bytes(original)
                calls = []

                def sync(fd):
                    info = os.fstat(fd)
                    if stat.S_ISDIR(info.st_mode):
                        calls.append("directory")
                    elif os.path.samestat(info, self.path.stat()):
                        calls.append("archive")
                    else:
                        calls.append("recovery")
                    if len(calls) <= 3:
                        self.assertEqual(self.path.read_bytes(), original)
                    if len(calls) == failure:
                        raise OSError("synthetic sync failure")

                before = set(self.saved())
                with patch("os.fsync", sync):
                    if failure:
                        with self.assertRaisesRegex(StorageError, "sync failure"):
                            self.append()
                    else:
                        self.append()
                expected = ["directory", "recovery", "directory", "archive", "archive"]
                self.assertEqual(calls, expected[:failure])
                saved, = set(self.saved()) - before
                self.assertEqual(saved.read_bytes(), TAIL)
                if failure in (2, 3):
                    self.assertEqual(self.path.read_bytes(), original)
                elif failure == 4:
                    self.assertEqual(self.path.read_bytes(), RECORD + b"\n")
                self.assert_free()

    def test_sync_disabled(self):
        self.path.write_bytes(TAIL)
        with patch("os.fsync") as fsync, self.assertLogs(level="WARNING"):
            self.append(sync=False)
        fsync.assert_not_called()
        self.assertEqual(self.saved()[0].read_bytes(), TAIL)
        self.assertEqual(json.loads(self.path.read_bytes()), make_record())

    def test_new_archive_directory_sync_failure_and_retry(self):
        with patch("os.fsync", side_effect=OSError("directory sync")):
            with self.assertRaisesRegex(StorageError, "directory sync"):
                self.append()
        self.assertEqual(self.path.read_bytes(), b"")
        self.assert_free()
        with patch.object(storage, "sync_directory", wraps=storage.sync_directory) as sync:
            self.append()
        sync.assert_called_once_with(self.root)

    def test_partial_recovery_write(self):
        self.path.write_bytes(TAIL)

        original = storage._write_checked

        def fail(file, data):
            write = file.write
            with patch.object(file, "write", side_effect=lambda block: write(block[:2])):
                original(file, data)

        with patch.object(storage, "_write_checked", fail), self.assertRaises(StorageError):
            self.append()
        self.assertEqual(self.path.read_bytes(), TAIL)
        self.assertEqual(self.saved()[0].read_bytes(), TAIL[:2])

    def test_newline_sync_failure_keeps_record(self):
        self.path.write_bytes(RECORD)
        with patch("os.fsync", side_effect=[None, OSError("newline sync")]):
            with self.assertRaisesRegex(StorageError, "newline sync"):
                self.append()
        self.assertEqual(self.path.read_bytes(), RECORD + b"\n")
        self.assert_free()
        self.append()
        self.assertEqual(len(self.path.read_bytes().splitlines()), 2)

    def test_recovery_close_failure_preserves_original(self):
        self.path.write_bytes(TAIL)
        create = tempfile.NamedTemporaryFile

        @contextmanager
        def failing_file(**kwargs):
            with create(**kwargs) as saved:
                yield saved
            raise OSError("recovery close")

        with patch("tempfile.NamedTemporaryFile", failing_file):
            with self.assertRaisesRegex(StorageError, "recovery close"):
                self.append()
        self.assertEqual(self.path.read_bytes(), TAIL)
        self.assert_free()

    def test_short_append_reopens_before_retry(self):
        with TelemetryArchive(self.root) as archive:
            archive.append(make_record())
            write = archive._file.write
            with patch.object(archive._file, "write", side_effect=lambda b: write(b[:4])):
                with self.assertRaises(StorageError):
                    archive.append(make_record())
            self.assertIsNone(archive.current_path)
            self.assertEqual(archive.records_written, 1)
            with self.assertLogs(level="WARNING"):
                archive.append(make_record())
        self.assertEqual(len(self.path.read_bytes().splitlines()), 2)
        self.assertEqual(self.saved()[0].read_bytes(), b'{"ca')

    def test_close_error_releases_locks(self):
        archive = TelemetryArchive(self.root)
        archive.append(make_record())
        file = archive._file
        close = file.close

        def fail():
            close()
            raise OSError("close failure")

        with patch.object(file, "close", fail), self.assertRaises(StorageError):
            archive.close()
        self.assert_free()

    def test_failed_rotation(self):
        (self.root / f"inform-{NEXT}.jsonl").mkdir()
        with TelemetryArchive(self.root) as archive:
            archive.append(make_record())
            with self.assertRaises(StorageError):
                archive.append(make_record("2026-12-17T00:00:00+00:00"))
            self.assertIsNone(archive.current_path)
            for day in (DAY, NEXT):
                with archive_lock(self.root, day, blocking=False):
                    pass
            with self.assertRaises(LockBusy), collector_lock(self.root):
                self.fail("lost ownership")
        self.assert_free()

    def test_daily_lock_error(self):
        with patch.object(storage, "archive_lock", side_effect=OSError("lock failure")):
            with self.assertRaisesRegex(StorageError, "lock failure"):
                self.append()
        self.assertFalse(self.path.exists())
        self.assert_free()

    def test_out_of_order_rotation(self):
        with TelemetryArchive(self.root) as archive:
            archive.append(make_record())
            other = archive.append(make_record("2026-12-17T01:00:00+00:00"))
            archive.append(make_record())
            with archive_lock(self.root, NEXT, blocking=False):
                pass
        self.assertEqual(len(self.path.read_bytes().splitlines()), 2)
        self.assertEqual(len(other.read_bytes().splitlines()), 1)

    def test_unsafe_archive_types(self):
        target = self.root / "target"
        target.write_bytes(b"unchanged")
        target.chmod(0o644)
        for create in (os.mkfifo, os.mkdir, lambda p: p.symlink_to(target),
                       lambda p: os.link(target, p)):
            with self.subTest(create=create):
                create(self.path)
                with self.assertRaises(StorageError):
                    self.append()
                self.assert_free()
                if self.path.is_dir():
                    self.path.rmdir()
                else:
                    self.path.unlink()
        self.assertEqual(target.read_bytes(), b"unchanged")
        self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o644)

    def test_device_rejected_before_open(self):
        fake = os.stat_result((stat.S_IFCHR, 0, 0, 1, 0, 0, 0, 0, 0, 0))
        with patch.object(Path, "lstat", return_value=fake), patch("os.open") as opened:
            with self.assertRaises(OSError):
                open_archive_file(self.path)
            opened.assert_not_called()

    def test_directory_mode_rejected_without_chmod(self):
        self.root.chmod(0o755)
        with self.assertRaises(StorageError):
            self.append()
        self.assertEqual(stat.S_IMODE(self.root.stat().st_mode), 0o755)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_directory_owner_rejected(self):
        with patch("os.geteuid", return_value=os.geteuid() + 1):
            with self.assertRaises(StorageError):
                self.append()
        self.assertEqual(list(self.root.iterdir()), [])

    def test_busy_lock_mode_unchanged(self):
        with collector_lock(self.root) as lock:
            lock.chmod(0o640)
            with self.assertRaises(LockBusy):
                self.append()
            self.assertEqual(stat.S_IMODE(lock.stat().st_mode), 0o640)
