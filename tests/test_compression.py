"""Synthetic, private archive fixtures for verified compression."""

import gzip
import hashlib
import io
import json
import os
import stat
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from unittest.mock import patch

from tests.test_storage import make_record
from uci_monitor import compression as comp
from uci_monitor.locking import LockBusy, archive_lock
from uci_monitor.storage import TelemetryArchive


DAY = date(2020, 1, 2)
RECORD = make_record("2020-01-02T12:00:00+00:00")
RECORD["document"]["note"] = "Synthetic — 25 °C 温度"
DATA = (json.dumps(RECORD, ensure_ascii=False) + "\n").encode()


class TestCompression(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / f"inform-{DAY}.jsonl"
        self.path.write_bytes(DATA)
        self.path.chmod(0o400)
        self.original = self.path.stat()
        self.expected = comp.Digest(hashlib.sha256(DATA).hexdigest(), len(DATA))

    def assert_preserved(self):
        current = self.path.stat()
        self.assertTrue(os.path.samestat(self.original, current))
        self.assertEqual(current.st_mode, self.original.st_mode)
        self.assertEqual(current.st_mtime_ns, self.original.st_mtime_ns)
        self.assertEqual(current.st_ctime_ns, self.original.st_ctime_ns)
        self.assertEqual(self.path.read_bytes(), DATA)
        self.assertEqual(list(self.root.glob("*.gz.tmp")), [])
        with archive_lock(self.root, DAY, blocking=False):
            pass

    def prepare(self):
        return comp.prepare_compression(self.root, DAY)

    def test_exact_unicode_copy_and_header(self):
        with self.prepare() as copy:
            self.assertEqual(copy.source_path, self.path)
            self.assertEqual(copy.temporary_path.parent, self.root)
            self.assertEqual(stat.S_IMODE(copy.temporary_path.stat().st_mode), 0o600)
            raw = copy.temporary_path.read_bytes()
            self.assertEqual(raw[3] & 8, 0)  # No original filename
            self.assertEqual(raw[4:8], bytes(4))
            self.assertEqual(gzip.decompress(raw), DATA)
            self.assertEqual(copy.digest, self.expected)
            copy.check_source()
        self.assertFalse(copy.temporary_path.exists())
        self.assertFalse(self.path.with_suffix(".jsonl.gz").exists())
        self.assert_preserved()

    def test_digest_and_independent_verification(self):
        self.assertEqual(comp.stream_digest(io.BytesIO(DATA)), self.expected)
        stream = io.BytesIO(gzip.compress(DATA))
        self.assertEqual(comp.verify_gzip(stream, self.expected), self.expected)
        for digest in (comp.Digest(self.expected.sha256, len(DATA) + 1),
                       comp.Digest("0" * 64, len(DATA))):
            with self.assertRaises(comp.VerificationError):
                comp.verify_gzip(stream, digest)
        self.assert_preserved()

    def test_multiple_buffers(self):
        large = DATA * (comp.BUFFER_SIZE * 3 // len(DATA) + 1)
        self.path.chmod(0o600)
        self.path.write_bytes(large)
        with self.prepare() as copy:
            self.assertEqual(copy.digest.byte_count, len(large))
            self.assertEqual(copy.digest.sha256, hashlib.sha256(large).hexdigest())
            self.assertEqual(gzip.decompress(copy.temporary_path.read_bytes()), large)
        self.assertEqual(self.path.read_bytes(), large)

    def test_bounded_digest_reads(self):
        class Bounded(io.BytesIO):
            def read(self, size=-1):
                if not 0 < size <= comp.BUFFER_SIZE:
                    raise AssertionError("Unbounded read")
                return super().read(size)
        self.assertEqual(comp.stream_digest(Bounded(DATA)), self.expected)

    def test_invalid_boundaries(self):
        self.path.chmod(0o600)
        for data in (b"", DATA[:-1]):
            self.path.write_bytes(data)
            with self.assertRaises(comp.InvalidArchive), self.prepare():
                self.fail("Invalid source accepted")
            self.assertEqual(self.path.read_bytes(), data)
            self.assertEqual(list(self.root.glob("*.gz.tmp")), [])

    def test_incomplete_day(self):
        for day in (datetime.now(timezone.utc).date(), date.max):
            with self.assertRaises(comp.InvalidArchive), comp.prepare_compression(
                self.root, day
            ):
                self.fail("Active or future date accepted")
        self.assert_preserved()

    def test_invalid_gzip_streams(self):
        good = gzip.compress(DATA)
        damaged = bytearray(good)
        damaged[-8] ^= 1
        for data in (b"", b"bad", good[:-1], good[:6], damaged, good + b"bad",
                     gzip.compress(DATA.swapcase()), good + good):
            with self.assertRaises(comp.VerificationError):
                comp.verify_gzip(io.BytesIO(data), self.expected)
        self.assert_preserved()

    def test_gzip_finished_before_sync(self):
        def inspect(fd):
            with os.fdopen(os.dup(fd), "rb") as stream:
                stream.seek(0)
                self.assertEqual(gzip.decompress(stream.read()), DATA)
        with patch("os.fsync", side_effect=inspect) as sync, self.prepare():
            sync.assert_called_once()
        self.assert_preserved()

    def test_busy_date_skips_source_inspection(self):
        with archive_lock(self.root, DAY), patch.object(comp, "open_source") as opened:
            with self.assertRaises(LockBusy), self.prepare():
                self.fail("Busy lock acquired")
            opened.assert_not_called()
        self.assert_preserved()

    def test_lock_spans_verification_and_caller(self):
        verify = comp.verify_gzip

        def check(stream, expected):
            with self.assertRaises(LockBusy), archive_lock(self.root, DAY, blocking=False):
                self.fail("Lock released before verification")
            return verify(stream, expected)

        with patch.object(comp, "verify_gzip", check), self.prepare():
            with self.assertRaises(LockBusy), archive_lock(self.root, DAY, blocking=False):
                self.fail("Lock released before caller finished")
        self.assert_preserved()

    def test_active_writer_owns_historical_day(self):
        with TelemetryArchive(self.root) as writer:
            # A separate synthetic day keeps the read-only fixture intact.
            day = date(2020, 1, 3)
            active = writer.append(make_record("2020-01-03T00:00:00+00:00"))
            before = active.read_bytes()
            with self.assertRaises(LockBusy), comp.prepare_compression(self.root, day):
                self.fail("Writer lock ignored")
            self.assertEqual(active.read_bytes(), before)
        self.assert_preserved()

    def test_unsafe_sources(self):
        self.path.unlink()
        target = self.root / "target"
        target.write_bytes(DATA)
        for create in (os.mkfifo, os.mkdir, lambda p: p.symlink_to(target),
                       lambda p: os.link(target, p)):
            create(self.path)
            with self.assertRaises(comp.InvalidArchive), self.prepare():
                self.fail("Unsafe source accepted")
            self.assertEqual(target.read_bytes(), DATA)
            if self.path.is_dir():
                self.path.rmdir()
            else:
                self.path.unlink()

    def test_source_read_only(self):
        with archive_lock(self.root, DAY), comp.open_source(self.path) as (source, _):
            self.assertFalse(source.writable())
            with self.assertRaises(io.UnsupportedOperation):
                source.write(b"x")
        self.assert_preserved()

    def test_source_changed_during_copy(self):
        copy = comp.shutil.copyfileobj

        def modify(*args, **kwargs):
            copy(*args, **kwargs)
            # Simulate another process changing metadata without touching bytes.
            os.utime(self.path, ns=(self.original.st_atime_ns, 1_000_000_000))

        with patch.object(comp.shutil, "copyfileobj", modify):
            with self.assertRaises(comp.SourceChanged), self.prepare():
                self.fail("Changed source accepted")
        self.assertEqual(self.path.read_bytes(), DATA)
        self.assertEqual(list(self.root.glob("*.gz.tmp")), [])

    def test_source_replaced_during_verification(self):
        verify = comp.verify_gzip
        moved = self.root / "original"

        def replace(*args):
            verify(*args)
            self.path.rename(moved)
            self.path.write_bytes(DATA)

        with patch.object(comp, "verify_gzip", replace):
            with self.assertRaises(comp.SourceChanged), self.prepare():
                self.fail("Replacement accepted")
        self.assertTrue(os.path.samestat(self.original, moved.stat()))
        self.assertEqual(moved.read_bytes(), DATA)
        self.assertEqual(self.path.read_bytes(), DATA)
        self.assertEqual(list(self.root.glob("*.gz.tmp")), [])

    def test_collision(self):
        existing = self.root / ".inform-existing.gz.tmp"
        existing.write_bytes(b"keep")
        with patch("tempfile._get_candidate_names", return_value=iter(["existing", "new"])):
            with self.prepare() as copy:
                self.assertNotEqual(copy.temporary_path, existing)
        self.assertEqual(existing.read_bytes(), b"keep")
        existing.unlink()
        self.assert_preserved()

    def test_write_failure(self):
        with patch.object(gzip.GzipFile, "write", side_effect=OSError("disk full")):
            with self.assertRaisesRegex(OSError, "disk full"), self.prepare():
                self.fail("Write failure ignored")
        self.assert_preserved()

    def test_sync_failure(self):
        with patch("os.fsync", side_effect=OSError("sync failure")):
            with self.assertRaisesRegex(OSError, "sync failure"), self.prepare():
                self.fail("Sync failure ignored")
        self.assert_preserved()

    def test_corruption_after_sync(self):
        def truncate(fd):
            os.ftruncate(fd, 8)
        with patch("os.fsync", truncate):
            with self.assertRaises(comp.VerificationError), self.prepare():
                self.fail("Corrupt copy accepted")
        self.assert_preserved()

    def test_caller_exception_cleanup(self):
        with self.assertRaisesRegex(RuntimeError, "caller"), self.prepare():
            raise RuntimeError("caller")
        self.assert_preserved()

    def test_same_size_edit_during_copy(self):
        original_copy = comp.shutil.copyfileobj
        self.path.chmod(0o600)
        changed = DATA.replace(b"Synthetic", b"Different")
        self.assertEqual(len(changed), len(DATA))

        def modify(*args, **kwargs):
            original_copy(*args, **kwargs)
            self.path.write_bytes(changed)
            os.utime(self.path, ns=(self.original.st_atime_ns, 2_000_000_000))

        with patch.object(comp.shutil, "copyfileobj", modify):
            with self.assertRaises(comp.SourceChanged), self.prepare():
                self.fail("Same-size edit accepted")
        self.assertEqual(self.path.read_bytes(), changed)
        self.assertEqual(list(self.root.glob("*.gz.tmp")), [])

    def test_cleanup_spares_replaced_temporary_name(self):
        with self.prepare() as copy:
            path = copy.temporary_path
            path.unlink()
            path.write_bytes(b"unrelated")
        self.assertEqual(path.read_bytes(), b"unrelated")
        path.unlink()
        self.assert_preserved()

    def test_creation_failure_is_filesystem_error(self):
        with patch("tempfile.NamedTemporaryFile", side_effect=PermissionError("denied")):
            with self.assertRaises(PermissionError), self.prepare():
                self.fail("Creation failure ignored")
        self.assert_preserved()

    def test_missing_source_is_never_created(self):
        self.path.unlink()
        with self.assertRaises(FileNotFoundError), self.prepare():
            self.fail("Missing source accepted")
        self.assertFalse(self.path.exists())

    def test_existing_final_name_is_untouched(self):
        final = self.path.with_suffix(".jsonl.gz")
        final.write_bytes(b"unrelated")
        with self.prepare() as copy:
            self.assertNotEqual(copy.temporary_path, final)
        self.assertEqual(final.read_bytes(), b"unrelated")
        self.assert_preserved()

    def test_nonexistent_archive_directory(self):
        missing = self.root / "missing"
        with self.assertRaises(FileNotFoundError), comp.prepare_compression(missing, DAY):
            self.fail("Missing directory accepted")
        self.assertFalse(missing.exists())

    def test_unsafe_archive_directory(self):
        self.root.chmod(0o755)
        before = list(self.root.iterdir())
        with self.assertRaises(PermissionError), self.prepare():
            self.fail("Unsafe mode accepted")
        self.assertEqual(stat.S_IMODE(self.root.stat().st_mode), 0o755)
        self.assertEqual(list(self.root.iterdir()), before)
        self.assertEqual(self.path.read_bytes(), DATA)

    def test_directory_symlink(self):
        link = self.root / "link"
        link.symlink_to(self.root, target_is_directory=True)
        before = set(self.root.iterdir())
        with self.assertRaises(OSError), comp.prepare_compression(link, DAY):
            self.fail("Directory symlink accepted")
        self.assertTrue(link.is_symlink())
        self.assertEqual(set(self.root.iterdir()), before)
        self.assertEqual(self.path.read_bytes(), DATA)
