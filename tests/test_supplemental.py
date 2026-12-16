"""Synthetic late records, UTC boundaries and base archive immutability."""

import json
import os
import stat
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from unittest.mock import patch

from tests.test_storage import make_record
from uci_monitor.compression import InvalidArchive, compress_archive, prepare_compression
from uci_monitor.locking import LockBusy, archive_lock, collector_lock
from uci_monitor.storage import StorageError, TelemetryArchive


DAY = date(2020, 1, 2)
NOW = datetime(2020, 1, 4, tzinfo=timezone.utc)
MIDNIGHT = 1577923200


def record(timestamp="1577923201.000000001"):
    item = make_record()
    item["capture"]["timestamp"] = timestamp
    item["document"]["note"] = "private synthetic value — °C"
    return item


def snapshot(path):
    info = path.stat()
    return (info.st_dev, info.st_ino, info.st_nlink, info.st_mode,
            info.st_mtime_ns, info.st_ctime_ns, path.read_bytes())


def records(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


class TestSupplemental(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.base = self.root / f"inform-{DAY}.jsonl"
        self.final = self.root / f"inform-{DAY}.jsonl.gz"
        self.late = self.root / f"inform-{DAY}.late.jsonl"

    def publish(self, keep=False):
        with TelemetryArchive(self.root) as writer:
            writer.append(record())
        compress_archive(self.root, DAY, now=NOW, keep_original=keep)

    def append(self, item=None):
        with TelemetryArchive(self.root) as writer:
            return writer.append(item or record())

    def test_first_late_record(self):
        self.publish()
        before = snapshot(self.final)
        with self.assertLogs(level="WARNING") as logs:
            with patch("gzip.GzipFile", side_effect=AssertionError("gzip opened")):
                self.assertEqual(self.append(), self.late)
        self.assertIn(self.late.name, str(logs.output))
        self.assertNotIn("private synthetic", str(logs.output))
        self.assertEqual(records(self.late), [record()])
        self.assertFalse(self.base.exists())
        self.assertEqual(snapshot(self.final), before)
        self.assertEqual(stat.S_IMODE(self.late.stat().st_mode), 0o600)

    def test_multiple_appends_and_counters(self):
        self.publish()
        items = [record(str(MIDNIGHT + n)) for n in (42, 11, 12)]
        with TelemetryArchive(self.root) as writer:
            for item in items:
                self.assertEqual(writer.append(item), self.late)
                self.assertEqual(writer.current_path, self.late)
            self.assertEqual(writer.records_written, len(items))
            self.assertEqual(writer.bytes_written, self.late.stat().st_size)
        self.assertIsNone(writer.current_path)
        self.assertEqual(records(self.late), items)

    def test_restart_reuses_supplement(self):
        self.publish()
        self.append()
        info = self.late.stat()
        self.late.chmod(0o644)
        other = record(MIDNIGHT + 2)
        self.append(other)
        self.assertTrue(os.path.samestat(info, self.late.stat()))
        self.assertEqual(stat.S_IMODE(self.late.stat().st_mode), 0o600)
        self.assertEqual(records(self.late), [record(), other])
        self.assertEqual(list(self.root.glob("*.late*.jsonl")), [self.late])

    def test_retained_original_and_gzip_immutable(self):
        self.publish(keep=True)
        before = snapshot(self.base), snapshot(self.final)
        self.append()
        self.append()
        self.assertEqual((snapshot(self.base), snapshot(self.final)), before)
        self.assertEqual(records(self.late), [record(), record()])

    def test_rotation_and_clock_regression(self):
        self.publish()
        future = self.root / "inform-2020-01-03.jsonl"
        past = self.root / "inform-2020-01-01.jsonl"
        sequence = [(record(MIDNIGHT + 86400), future), (record(), self.late),
                    (record(MIDNIGHT - 1), past), (record(MIDNIGHT), self.late),
                    (record(MIDNIGHT + 86401), future)]
        with TelemetryArchive(self.root) as writer:
            for item, destination in sequence:
                self.assertEqual(writer.append(item), destination)
                self.assertEqual(writer.current_path, destination)
            self.assertEqual(writer.records_written, len(sequence))
            self.assertEqual(writer.bytes_written, sum(
                p.stat().st_size for p in (past, self.late, future)
            ))
            with archive_lock(self.root, DAY, blocking=False):
                pass
        for path in (past, self.late, future):
            self.assertEqual(records(path), [item for item, dest in sequence if dest == path])

    def test_partial_tail_saved_exactly(self):
        self.publish()
        self.append()
        tail = b'{"capture":\xff'
        with self.late.open("ab") as file:
            file.write(tail)
        self.append()
        saved, = self.root.glob("*.late.jsonl.recovery-*.bin")
        self.assertEqual(saved.read_bytes(), tail)
        self.assertEqual(records(self.late), [record(), record()])

    def test_complete_iso_tail_repaired(self):
        self.publish()
        item = record("2020-01-02T00:00:01Z")
        raw = json.dumps(item).encode()
        self.late.write_bytes(raw)
        self.append()
        self.assertTrue(self.late.read_bytes().startswith(raw + b"\n"))
        self.assertEqual(records(self.late), [item, record()])
        self.assertEqual(list(self.root.glob("*.bin")), [])

    def test_short_write_recovers_on_retry(self):
        self.publish()
        with TelemetryArchive(self.root) as writer:
            writer.append(record())
            write = writer._file.write
            with patch.object(writer._file, "write", side_effect=lambda b: write(b[:5])):
                with self.assertRaises(StorageError):
                    writer.append(record())
            self.assertIsNone(writer.current_path)
            self.assertEqual(writer.records_written, 1)
            writer.append(record())
        saved, = self.root.glob("*.late.jsonl.recovery-*.bin")
        self.assertEqual(saved.read_bytes(), b'{"cap')
        self.assertEqual(records(self.late), [record(), record()])

    def test_sync_failure_releases_locks(self):
        self.publish()
        before = snapshot(self.final)
        with patch("os.fsync", side_effect=[None, OSError("synthetic sync failure")]):
            with self.assertRaisesRegex(StorageError, "sync failure"):
                self.append()
        with collector_lock(self.root), archive_lock(self.root, DAY, blocking=False):
            self.assertEqual(snapshot(self.final), before)
            self.assertEqual(records(self.late), [record()])

    def test_disabled_sync(self):
        self.publish()
        with patch("os.fsync") as sync, TelemetryArchive(self.root, sync=False) as writer:
            writer.append(record())
            sync.assert_not_called()
        self.assertEqual(records(self.late), [record()])

    def test_unsafe_supplement(self):
        self.publish(keep=True)
        for create in (os.mkdir, os.mkfifo, lambda p: p.symlink_to(self.base),
                       lambda p: os.link(self.base, p)):
            create(self.late)
            before = snapshot(self.base), snapshot(self.final)
            with self.assertRaises(StorageError):
                self.append()
            self.assertEqual((snapshot(self.base), snapshot(self.final)), before)
            if self.late.is_dir():
                self.late.rmdir()
            else:
                self.late.unlink()

    def test_unsafe_final(self):
        self.base.write_bytes(b"untouched")
        before = snapshot(self.base)
        for create in (os.mkdir, os.mkfifo, lambda p: p.symlink_to(self.base),
                       lambda p: p.symlink_to(self.root / "absent")):
            create(self.final)
            with self.assertRaises(StorageError):
                self.append()
            self.assertEqual(snapshot(self.base), before)
            self.assertFalse(self.late.exists())
            if self.final.is_dir():
                self.final.rmdir()
            else:
                self.final.unlink()

    def test_recognized_link_pair_is_left_in_place(self):
        self.publish(keep=True)
        scratch = self.root / ".inform-a1234567.gz.tmp"
        os.link(self.final, scratch)
        before = snapshot(self.final), snapshot(self.base)
        self.append()
        self.assertEqual((snapshot(self.final), snapshot(self.base)), before)
        self.assertTrue(scratch.samefile(self.final))
        late = snapshot(self.late)
        compress_archive(self.root, DAY, now=NOW, keep_original=False)
        self.assertFalse(scratch.exists())
        self.assertFalse(self.base.exists())
        self.assertEqual(snapshot(self.late), late)

    def test_unknown_links_rejected(self):
        self.publish()
        os.link(self.final, self.root / "other")
        for count in (2, 3):
            if count == 3:
                os.link(self.final, self.root / ".inform-1234abcd.gz.tmp")
            before = snapshot(self.final)
            with self.assertRaisesRegex(StorageError, "hard links"):
                self.append()
            self.assertEqual(snapshot(self.final), before)
            self.assertFalse(self.late.exists())

    def test_orphan_supplement_blocks_writer_and_compressor(self):
        self.late.write_bytes(b"preserve")
        before = snapshot(self.late)
        for retained in (False, True):
            if retained:
                self.base.write_bytes(b"base\n")
                base = snapshot(self.base)
            with self.assertRaisesRegex(StorageError, "without final gzip"):
                self.append()
            with self.assertRaises(InvalidArchive):
                compress_archive(self.root, DAY, now=NOW, keep_original=False)
            with self.assertRaises(InvalidArchive), prepare_compression(self.root, DAY, now=NOW):
                self.fail("Prepared inconsistent date")
            self.assertEqual(snapshot(self.late), before)
            self.assertFalse(self.final.exists())
            if retained:
                self.assertEqual(snapshot(self.base), base)
            else:
                self.assertFalse(self.base.exists())

    def test_open_supplement_blocks_compressor(self):
        self.publish(keep=True)
        with TelemetryArchive(self.root) as writer:
            writer.append(record())
            with self.assertRaises(LockBusy):
                compress_archive(self.root, DAY, now=NOW, keep_original=False)
            with self.assertRaises(LockBusy), prepare_compression(self.root, DAY, now=NOW):
                self.fail("Preparation bypassed the writer lock")
            with self.assertRaises(LockBusy), collector_lock(self.root):
                self.fail("Collector lock released")
        before = snapshot(self.late)
        result = compress_archive(self.root, DAY, now=NOW, keep_original=False)
        self.assertEqual(result.action, "recovered")
        self.assertEqual(snapshot(self.late), before)

    def test_exact_midnight_routes_and_preserves_input(self):
        self.publish()
        cases = [
            ("1577923199.999999999999999999999999", "inform-2020-01-01.jsonl"),
            ("1577923199.999999999", "inform-2020-01-01.jsonl"),
            ("1577923200.000000000", self.late.name),
            ("1577923200.000000001", self.late.name),
            ("1578009599.999999999", self.late.name),
            ("1578009600.000000001", "inform-2020-01-03.jsonl"),
        ]
        with TelemetryArchive(self.root) as writer:
            for timestamp, name in cases:
                path = writer.append(record(timestamp))
                self.assertEqual(path.name, name)
                self.assertEqual(records(path)[-1]["capture"]["timestamp"], timestamp)

    def test_iso_offsets_and_negative_epochs(self):
        for timestamp, expected in [
            ("2020-01-01T16:00:00-08:00", DAY),
            ("2020-01-02T00:00:00.000000001Z", DAY),
            ("2020-01-02T00:00:00", DAY),
            ("-0.000000001", date(1969, 12, 31)),
            (0.0, date(1970, 1, 1)),
        ]:
            self.assertEqual(TelemetryArchive.record_date(record(timestamp)), expected)

    def test_invalid_timestamp_is_storage_error(self):
        for value in ("nan", "Infinity", "invalid", "1e9000", True):
            with self.assertRaises(StorageError):
                self.append(record(value))
        self.assertFalse(self.base.exists())

    def test_gzip_only_retry_ignores_supplement(self):
        self.publish()
        self.append()
        before = snapshot(self.final), snapshot(self.late)
        result = compress_archive(self.root, DAY, now=NOW, keep_original=False)
        self.assertEqual(result.action, "already_compressed")
        self.assertFalse(self.base.exists())
        self.assertEqual((snapshot(self.final), snapshot(self.late)), before)
