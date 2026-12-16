"""Atomic publication and interrupted transaction tests on synthetic archives."""

import gzip
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from tests.test_compression import DATA, DAY
from uci_monitor import compression as comp
from uci_monitor.locking import LockBusy, archive_lock


BOUNDARY = datetime(2020, 1, 4, tzinfo=timezone.utc)


class TestPublication(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / f"inform-{DAY}.jsonl"
        self.source.write_bytes(DATA)
        self.original = self.source.stat()
        self.final = self.source.with_suffix(".jsonl.gz")
        self.scratch = self.root / ".inform-abcd1234.gz.tmp"

    def run_archive(self, keep=False, now=BOUNDARY, **kwargs):
        return comp.compress_archive(self.root, DAY, keep_original=keep, now=now, **kwargs)

    def assert_original(self):
        self.assertTrue(os.path.samestat(self.source.stat(), self.original))
        self.assertEqual(self.source.read_bytes(), DATA)

    def assert_gzip(self, original=None):
        if original is not None:
            self.assertTrue(os.path.samestat(self.final.stat(), original))
        self.assertEqual(gzip.decompress(self.final.read_bytes()), DATA)

    def existing(self, linked=False):
        self.final.write_bytes(gzip.compress(DATA))
        if linked:
            os.link(self.final, self.scratch)
        return self.final.stat()

    def test_publish_and_repeat(self):
        self.assertEqual(self.run_archive(), comp.CompressionResult("published", False))
        self.assertFalse(self.source.exists())
        self.assertEqual(self.final.stat().st_nlink, 1)
        self.assertEqual(self.final.stat().st_mode & 0o777, 0o600)
        self.assert_gzip()
        before = self.final.stat()
        self.assertEqual(self.run_archive().action, "already_compressed")
        self.assert_gzip(before)
        self.assertEqual(self.final.stat().st_ctime_ns, before.st_ctime_ns)

    def test_keep_default_and_repeated_recovery(self):
        result = comp.compress_archive(self.root, DAY, now=BOUNDARY)
        self.assertEqual(result, comp.CompressionResult("published", True))
        self.assert_original()
        info = self.final.stat()
        for _ in range(2):
            self.assertEqual(self.run_archive(keep=True), comp.CompressionResult("recovered", True))
            self.assert_original()
            self.assert_gzip(info)
        self.assertEqual(self.run_archive().action, "recovered")
        self.assertFalse(self.source.exists())
        self.assert_gzip(info)

    def test_existing_verified_without_recompression(self):
        info = self.existing()
        with patch.object(comp, "temporary_gzip", side_effect=AssertionError):
            self.assertEqual(self.run_archive().action, "recovered")
        self.assert_gzip(info)
        self.assertFalse(self.source.exists())

    def test_conflicts_preserve_both(self):
        for contents in (b"bad", gzip.compress(DATA)[:-2], gzip.compress(DATA.swapcase())):
            self.final.write_bytes(contents)
            info = self.final.stat()
            with self.assertRaises(comp.VerificationError):
                self.run_archive()
            self.assert_original()
            self.assertTrue(os.path.samestat(self.final.stat(), info))
            self.assertEqual(self.final.read_bytes(), contents)

    def test_missing_and_gzip_only(self):
        self.source.unlink()
        self.assertEqual(self.run_archive().action, "missing")
        info = self.existing(linked=True)
        self.assertEqual(self.run_archive().action, "already_compressed")
        self.assert_gzip(info)
        self.assertTrue(self.scratch.samefile(self.final))
        self.assertFalse(self.source.exists())

    def test_busy_date_prevents_recovery(self):
        info = self.existing()
        with archive_lock(self.root, DAY), self.assertRaises(LockBusy):
            self.run_archive()
        self.assert_original()
        self.assert_gzip(info)

    def test_default_grace_boundary_and_recovery(self):
        early = BOUNDARY - timedelta(microseconds=1)
        with self.assertRaises(comp.IneligibleDate):
            self.run_archive(now=early)
        self.assertFalse(self.final.exists())
        info = self.existing()
        with self.assertRaises(comp.IneligibleDate):
            self.run_archive(now=early)
        self.assert_original()
        self.assert_gzip(info)
        self.assertEqual(self.run_archive(now=BOUNDARY).action, "recovered")

    def test_custom_grace_and_timezone(self):
        start = BOUNDARY - timedelta(days=1)
        for hours in (0, 0.5, 48):
            boundary = start + timedelta(hours=hours)
            with self.assertRaises(comp.IneligibleDate):
                self.run_archive(now=boundary - timedelta(microseconds=1), grace_hours=hours)
            local = boundary.astimezone(timezone(timedelta(hours=-8)))
            self.run_archive(keep=True, now=local, grace_hours=hours)
            self.assert_original()

    def test_current_and_future_never_eligible(self):
        for days in (2, 3):
            with self.assertRaises(comp.IneligibleDate):
                self.run_archive(now=BOUNDARY - timedelta(days=days), grace_hours=0)
        self.assert_original()
        self.assertFalse(self.final.exists())

    def test_invalid_options(self):
        for hours in (-1, float("nan"), float("inf"), float("-inf")):
            with self.assertRaises(ValueError):
                self.run_archive(grace_hours=hours)
        with self.assertRaises(ValueError):
            self.run_archive(now=BOUNDARY.replace(tzinfo=None))
        with self.assertRaises(TypeError):
            self.run_archive(keep=None)
        self.assert_original()
        self.assertFalse(self.final.exists())

    def test_publication_race_does_not_clobber(self):
        link = os.link

        def collide(src, dst, **kwargs):
            self.final.write_bytes(b"existing")
            link(src, dst, **kwargs)

        with patch("os.link", collide), self.assertRaises(FileExistsError):
            self.run_archive()
        self.assert_original()
        self.assertEqual(self.final.read_bytes(), b"existing")

    def test_atomic_link_failure(self):
        with patch("os.link", side_effect=OSError("link")), self.assertRaises(OSError):
            self.run_archive()
        self.assert_original()
        self.assertFalse(self.final.exists())
        self.assertEqual(list(self.root.glob("*.gz.tmp")), [])

    def test_temporary_revalidation(self):
        publish = comp._publish
        for replace in (False, True):
            def tamper(prepared, final):
                tmp = prepared.temporary_path
                if replace:
                    tmp.unlink()
                tmp.write_bytes(b"changed")
                return publish(prepared, final)

            with patch.object(comp, "_publish", tamper), self.assertRaises(comp.VerificationError):
                self.run_archive()
            self.assert_original()
            self.assertFalse(self.final.exists())
        other, = self.root.glob("*.gz.tmp")
        self.assertEqual(other.read_bytes(), b"changed")

    def test_source_change_before_unlink(self):
        def change(directory):
            if self.final.stat().st_nlink == 1:
                self.source.write_bytes(DATA + DATA)
        with patch.object(comp, "sync_directory", change), self.assertRaises(comp.SourceChanged):
            self.run_archive()
        self.assertEqual(self.source.read_bytes(), DATA + DATA)
        self.assert_gzip()

    def test_gzip_change_before_unlink(self):
        def change(directory):
            if self.final.stat().st_nlink == 1:
                self.final.write_bytes(b"changed")
        with patch.object(comp, "sync_directory", change), self.assertRaises(comp.VerificationError):
            self.run_archive()
        self.assert_original()
        self.assertEqual(self.final.read_bytes(), b"changed")

    def test_transaction_order_and_continuous_lock(self):
        events = []
        unlink, link, sync = Path.unlink, os.link, comp.sync_directory

        def locked():
            with self.assertRaises(LockBusy), archive_lock(self.root, DAY, blocking=False):
                self.fail("Unlocked transaction")

        def publish(src, dst, **kwargs):
            locked()
            self.assert_original()
            events.append("link")
            link(src, dst, **kwargs)

        def remove(path):
            locked()
            self.assert_original()
            self.assert_gzip()
            events.append("source" if path == self.source else "temporary")
            unlink(path)

        def directory(path):
            locked()
            self.assert_gzip()
            events.append((self.final.stat().st_nlink, self.source.exists()))
            sync(path)

        with patch.object(comp, "sync_directory", directory), patch("os.link", publish), \
                patch.object(Path, "unlink", remove):
            self.run_archive()
        self.assertEqual(events, ["link", (2, True), "temporary", (1, True),
                                  "source", (1, False)])
        with archive_lock(self.root, DAY, blocking=False):
            pass

    def fail_sync(self, step):
        states = []

        def fail(directory):
            self.assert_gzip()
            states.append((self.final.stat().st_nlink, self.source.exists()))
            if len(states) == step:
                raise OSError("sync failure")

        expected = comp.RemovalError if step == 3 else OSError
        with patch.object(comp, "sync_directory", fail), self.assertRaises(expected):
            self.run_archive()
        self.assertEqual(states, [(2, True), (1, True), (1, False)][:step])
        info = self.final.stat()
        self.assertEqual(info.st_nlink, 2 if step == 1 else 1)
        if step < 3:
            self.assert_original()
            self.assertEqual(self.run_archive().action, "recovered")
        else:
            self.assertFalse(self.source.exists())
            self.assertEqual(self.run_archive().action, "already_compressed")
        self.assert_gzip(info)
        self.assertEqual(self.final.stat().st_nlink, 1)

    def test_sync_after_link_fails(self):
        self.fail_sync(1)

    def test_sync_after_temporary_unlink_fails(self):
        self.fail_sync(2)

    def test_sync_after_source_unlink_fails(self):
        self.fail_sync(3)

    def test_temporary_unlink_failure(self):
        with patch.object(Path, "unlink", side_effect=OSError("unlink")), self.assertRaises(OSError):
            self.run_archive()
        self.assert_original()
        tmp, = self.root.glob("*.gz.tmp")
        self.assertTrue(tmp.samefile(self.final))
        info = self.final.stat()
        self.assertEqual(self.run_archive().action, "recovered")
        self.assertFalse(tmp.exists())
        self.assert_gzip(info)

    def test_source_unlink_failure(self):
        unlink = Path.unlink

        def fail(path):
            if path == self.source:
                raise OSError("unlink")
            unlink(path)

        with patch.object(Path, "unlink", fail), self.assertRaises(OSError):
            self.run_archive()
        self.assert_original()
        self.assert_gzip()
        self.assertEqual(self.final.stat().st_nlink, 1)

    def test_known_hard_link_recovery(self):
        info = self.existing(linked=True)
        self.run_archive(keep=True)
        self.assert_original()
        self.assert_gzip(info)
        self.assertFalse(self.scratch.exists())
        self.assertEqual(self.final.stat().st_nlink, 1)

    def test_unrecognized_hard_links(self):
        info = self.existing()
        unrelated = self.root / "unrelated"
        os.link(self.final, unrelated)
        for count in (2, 3):
            if count == 3:
                os.link(self.final, self.scratch)
            with self.assertRaises(comp.InvalidArchive):
                self.run_archive()
            self.assert_original()
            self.assert_gzip(info)
            self.assertTrue(unrelated.samefile(self.final))
            self.assertEqual(self.final.stat().st_nlink, count)

    def test_unsafe_final_types(self):
        for create in (os.mkfifo, os.mkdir, lambda p: p.symlink_to(self.source)):
            create(self.final)
            with self.assertRaises(comp.InvalidArchive):
                self.run_archive()
            self.assert_original()
            if self.final.is_dir():
                self.final.rmdir()
            else:
                self.final.unlink()

    def test_unrelated_files_and_recovery_bins(self):
        recovery = self.root / f"{self.source.name}.recovery-abc.bin"
        for path in (recovery, self.scratch):
            path.write_bytes(b"unrelated")
        self.run_archive(keep=True)
        self.run_archive()
        for path in (recovery, self.scratch):
            self.assertEqual(path.read_bytes(), b"unrelated")

    def test_existing_sync_failure(self):
        info = self.existing(linked=True)
        with patch("os.fsync", side_effect=OSError("fsync")), self.assertRaises(OSError):
            self.run_archive()
        self.assert_original()
        self.assert_gzip(info)
        self.assertTrue(self.scratch.samefile(self.final))

    def test_recovery_sync_order(self):
        info = self.existing(linked=True)
        sync = os.fsync
        events = []

        def record(fd):
            with self.assertRaises(LockBusy), archive_lock(self.root, DAY, blocking=False):
                self.fail("Recovery released its lock")
            self.assert_gzip(info)
            current = os.fstat(fd)
            kind = "directory" if os.path.samestat(current, self.root.stat()) else "gzip"
            if kind == "gzip":
                self.assertTrue(os.path.samestat(info, current))
            events.append((kind, self.scratch.exists(), self.source.exists()))
            sync(fd)

        with patch("os.fsync", record):
            self.run_archive()
        self.assertEqual(events, [
            ("gzip", True, True), ("directory", True, True),
            ("directory", False, True), ("directory", False, False),
        ])

    def test_recovery_source_changes(self):
        info = self.existing(linked=True)
        with patch.object(comp, "sync_directory", lambda _: self.source.write_bytes(DATA * 2)):
            with self.assertRaises(comp.SourceChanged):
                self.run_archive()
        self.assertEqual(self.source.read_bytes(), DATA * 2)
        self.assert_gzip(info)
        self.assertTrue(self.scratch.samefile(self.final))

    def test_recovery_final_changes(self):
        self.existing()
        with patch.object(comp, "sync_directory", lambda _: self.final.write_bytes(b"other")):
            with self.assertRaises(comp.VerificationError):
                self.run_archive()
        self.assert_original()
        self.assertEqual(self.final.read_bytes(), b"other")

    def test_corrupt_hard_link_pair_preserved(self):
        self.existing(linked=True)
        self.scratch.write_bytes(b"corrupt")
        with self.assertRaises(comp.VerificationError):
            self.run_archive()
        self.assert_original()
        self.assertTrue(self.scratch.samefile(self.final))
        self.assertEqual(self.final.read_bytes(), b"corrupt")

    def test_uncertain_unlink_result(self):
        self.existing()
        unlink = Path.unlink

        def fail_after(path):
            unlink(path)
            raise OSError("lost result")

        with patch.object(Path, "unlink", fail_after), self.assertRaises(comp.RemovalError):
            self.run_archive()
        self.assertFalse(self.source.exists())
        self.assert_gzip()
