"""Synthetic command-line and subprocess tests for archive compression."""

import errno
import gzip
import io
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, datetime, timezone
from pathlib import Path
from unittest.mock import patch

import compress_archives as cli
from uci_monitor import compression as comp
from uci_monitor.locking import archive_lock


FIRST = date(2020, 1, 1)
SECOND = date(2020, 1, 2)
THIRD = date(2020, 1, 3)
DATA = b'{"document":{"note":"private-synthetic-value"}}\n' * 25
SCRIPT = Path(cli.__file__).resolve()


def snapshot(directory):
    result = {}
    for path in [directory, *directory.iterdir()]:
        info = path.lstat()
        result[path.name] = (info.st_mode, info.st_ino, info.st_nlink,
                             info.st_mtime_ns, info.st_ctime_ns,
                             path.read_bytes() if path.is_file() else None)
    return result


class TestCompressorCLI(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.args = ["--archive-dir", str(self.root)]

    def path(self, day=FIRST, suffix="jsonl"):
        return self.root / f"inform-{day}.{suffix}"

    def invoke(self, *options):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main([*self.args, *options])
        self.assertNotIn("private-synthetic-value", out.getvalue() + err.getvalue())
        return code, out.getvalue(), err.getvalue()

    def process(self, *options):
        return subprocess.run([sys.executable, "-B", str(SCRIPT), *options],
                              cwd=self.root, text=True, capture_output=True, timeout=15)

    def test_defaults(self):
        args = cli.parse_args(self.args)
        self.assertFalse(args.remove_original or args.verbose or args.dry_run)
        self.assertEqual((args.date, args.level, args.grace_hours), (None, 6, 24))

    def test_help_and_required_directory(self):
        help_result = self.process("--help")
        self.assertEqual(help_result.returncode, 0)
        self.assertIn("--remove-original", help_result.stdout)
        self.assertEqual(self.process("--dry-run").returncode, 2)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_invalid_arguments_before_access(self):
        invalid = [
            ("--date", "2020-1-2"), ("--date", "20200102"), ("--date", "2021-02-29"),
            ("--date", "2020-W02-1"), ("--level", "-1"), ("--level", "10"),
            ("--level", "1.5"), ("--grace-hours", "-0.1"), ("--grace-hours", "nan"),
            ("--grace-hours", "inf"), ("--grace-hours", "-inf"), ("--remove",),
            ("--archive-dir", ""),
        ]
        with patch.object(cli, "validate_private_directory") as validate:
            for args in invalid:
                with self.subTest(args=args), self.assertRaises(SystemExit) as exit_status:
                    self.invoke(*args)
                self.assertEqual(exit_status.exception.code, 2)
            validate.assert_not_called()

    def test_discovery_names_and_order(self):
        self.path(THIRD, "late.jsonl").touch()
        self.path(SECOND, "jsonl.gz").touch()
        self.path().touch()
        self.path(FIRST, "jsonl.gz").touch()
        for name in ("inform-2020-02-30.jsonl", "inform-2020-1-04.jsonl",
                     "inform-20200104.jsonl", "inform-2020-01-04.jsonl.gz.tmp",
                     "inform-2020-01-04.jsonl.recovery-abc.bin",
                     "inform-2020-01-04.late.jsonl.gz", "inform-2020-01-04.jsonl\n",
                     ".inform-2020-01-04.lock", ".inform-abcdefgh.gz.tmp", "notes"):
            (self.root / name).touch()
        self.assertEqual(cli.discover_dates(self.root), [FIRST, SECOND, THIRD])

    def test_discovery_never_follows_symlinks(self):
        target = self.root / "other"
        target.write_bytes(DATA)
        self.path().symlink_to(target)
        self.assertEqual(cli.discover_dates(self.root), [FIRST])
        code, out, err = self.invoke("--remove-original")
        self.assertEqual(code, 1)
        self.assertIn("conflicts=1", out)
        self.assertIn("conflict", err)
        self.assertEqual(target.read_bytes(), DATA)
        self.assertTrue(self.path().is_symlink())

    def test_directory_safety(self):
        missing = self.root / "absent"
        unsafe = self.root / "public"
        unsafe.mkdir()
        unsafe.chmod(0o755)
        link = self.root / "alias"
        link.symlink_to(self.root, target_is_directory=True)
        before = snapshot(self.root)
        for directory in (unsafe, link, missing):
            self.args = ["--archive-dir", str(directory)]
            for options in ([], ["--dry-run"]):
                code, out, err = self.invoke(*options)
                self.assertEqual(code, 1)
                self.assertIn("failures=1", out)
                self.assertIn("directory failure", err)
        self.assertEqual(snapshot(self.root), before)
        self.assertEqual(list(unsafe.iterdir()), [])

    def test_unsafe_types(self):
        os.mkfifo(self.path())
        self.path(SECOND, "jsonl.gz").mkdir()
        self.path(THIRD, "jsonl.gz").write_bytes(gzip.compress(DATA))
        self.path(THIRD, "late.jsonl").symlink_to(self.path())
        for options in (["--dry-run"], []):
            code, out, _ = self.invoke(*options)
            self.assertEqual(code, 1)
            self.assertIn("conflicts=3", out)

    def test_subprocess_retains_then_removes(self):
        self.path().write_bytes(DATA)
        result = self.process(*self.args, "--verbose")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("published, original retained", result.stdout)
        self.assertNotIn("private-synthetic-value", result.stdout + result.stderr)
        self.assertEqual(self.path().read_bytes(), DATA)
        final = self.path(FIRST, "jsonl.gz")
        self.assertEqual(gzip.decompress(final.read_bytes()), DATA)
        size = final.stat().st_size
        self.assertIn(f"new_gzip={size}", result.stdout)
        self.assertIn(f"net_change=+{size}", result.stdout)
        result = self.process(*self.args, "--remove-original")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.path().exists())
        self.assertIn("recovered, original removed", result.stdout)
        self.assertIn(f"new_gzip=0 existing_gzip={size}", result.stdout)
        self.assertIn(f"net_change=-{len(DATA)}", result.stdout)

    def test_single_date_and_options(self):
        for day in (FIRST, SECOND):
            self.path(day).write_bytes(DATA)
        with patch.object(cli, "compress_archive", wraps=comp.compress_archive) as call:
            code, out, _ = self.invoke("--date", str(SECOND), "--level", "0",
                                       "--grace-hours", "1.5", "--remove-original")
            call.assert_called_once_with(self.root, SECOND, level=0, grace_hours=1.5,
                                         keep_original=False)
        self.assertEqual(code, 0)
        self.assertIn("examined=1", out)
        self.assertTrue(self.path().exists())
        self.assertFalse(self.path(SECOND).exists())
        self.assertFalse(self.path(FIRST, "jsonl.gz").exists())

    def test_explicit_missing_and_empty_directory(self):
        self.assertEqual(self.invoke()[0], 0)
        for options in (["--dry-run"], []):
            result = self.process(*self.args, "--date", str(FIRST), *options)
            self.assertEqual(result.returncode, 1)
            self.assertIn("missing=1", result.stdout)

    def test_disappeared_after_discovery(self):
        with patch.object(cli, "discover_dates", return_value=[FIRST]):
            code, out, _ = self.invoke()
        self.assertEqual(code, 0)
        self.assertIn("missing=1", out)

    def test_revalidate_after_discovery(self):
        self.path().write_bytes(DATA)

        def discover(directory):
            self.path(FIRST, "jsonl.gz").write_bytes(gzip.compress(b"other"))
            return [FIRST]

        with patch.object(cli, "discover_dates", discover):
            code, out, _ = self.invoke("--remove-original")
        self.assertEqual(code, 1)
        self.assertIn("conflicts=1", out)
        self.assertEqual(self.path().read_bytes(), DATA)

    def test_busy_and_ineligible_subprocess(self):
        self.path().write_bytes(DATA)
        self.path(datetime.now(timezone.utc).date()).write_bytes(DATA)
        with archive_lock(self.root, FIRST):
            result = self.process(*self.args)
        self.assertEqual(result.returncode, 0)
        self.assertIn("busy=1 ineligible=1", result.stdout)
        self.assertEqual(self.path().read_bytes(), DATA)

    def test_orphan_conflict_and_continuation(self):
        late = self.path(FIRST, "late.jsonl")
        late.write_bytes(DATA)
        self.path(SECOND).write_bytes(DATA)
        code, out, err = self.invoke()
        self.assertEqual(code, 1)
        self.assertIn("without final gzip", err)
        self.assertIn("examined=2 published=1", out)
        self.assertIn("conflicts=1", out)
        self.assertEqual(late.read_bytes(), DATA)

    def test_filesystem_failure_continues(self):
        self.path().write_bytes(DATA)
        self.path(SECOND).write_bytes(DATA)
        link = os.link

        def fail_first(src, dst, **kwargs):
            if dst == self.path(FIRST, "jsonl.gz"):
                raise OSError("synthetic link failure")
            link(src, dst, **kwargs)

        with patch("os.link", fail_first):
            code, out, err = self.invoke()
        self.assertEqual(code, 1)
        self.assertIn("filesystem failure", err)
        self.assertIn("published=1", out)
        self.assertIn("failures=1", out)
        self.assertTrue(self.path(SECOND, "jsonl.gz").exists())

    def test_uncertain_removal_stops_and_excludes_bytes(self):
        self.path().write_bytes(DATA)
        self.path(SECOND).write_bytes(DATA)
        with patch.object(comp, "sync_directory", side_effect=[None, None, OSError("sync")]):
            code, out, err = self.invoke("--remove-original")
        self.assertEqual(code, 1)
        self.assertIn("removal may already have occurred", err)
        self.assertIn("uncertain", err)
        self.assertNotIn("Cause:", err)
        self.assertIn("examined=1", out)
        self.assertIn("removed=0 net_change=+0", out)
        self.assertFalse(self.path().exists())
        self.assertEqual(self.path(SECOND).read_bytes(), DATA)
        self.assertFalse(self.path(SECOND, "jsonl.gz").exists())

    def test_interrupt_stops_batch(self):
        for day in (SECOND, FIRST):
            self.path(day).write_bytes(DATA)
        with patch.object(cli, "compress_archive", side_effect=KeyboardInterrupt) as call:
            code, out, err = self.invoke()
        self.assertEqual(code, 130)
        self.assertIn("Interrupted", err)
        self.assertIn("examined=1", out)
        self.assertEqual(call.call_count, 1)

    def test_dry_run_subprocess_no_changes(self):
        self.path().write_bytes(DATA)
        self.path(SECOND).write_bytes(DATA)
        final = self.path(SECOND, "jsonl.gz")
        final.write_bytes(b"unverified")
        os.link(final, self.root / ".inform-1234abcd.gz.tmp")
        lock = self.root / f".inform-{FIRST}.lock"
        lock.write_bytes(b"untouched")
        lock.chmod(0o644)
        before = snapshot(self.root)
        result = self.process(*self.args, "--dry-run", "--remove-original", "--verbose")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("advisory and unverified", result.stdout)
        self.assertIn("would_publish=1 would_recover=1", result.stdout)
        self.assertIn("published=0 recovered=0", result.stdout)
        self.assertNotIn("net_change", result.stdout)
        self.assertEqual(snapshot(self.root), before)

    def test_dry_run_ignores_contention_and_never_opens_payloads(self):
        self.path().write_bytes(DATA)
        with archive_lock(self.root, FIRST), patch.object(comp, "archive_lock") as lock, \
                patch.object(comp, "open_source") as opened:
            code, out, _ = self.invoke("--dry-run")
            lock.assert_not_called()
            opened.assert_not_called()
        self.assertEqual(code, 0)
        self.assertIn("would publish", out)
        self.assertNotIn("unlocked", out)

    def test_mixed_accounting_and_supplement_preservation(self):
        existing = gzip.compress(DATA)
        for day in (FIRST, SECOND):
            self.path(day).write_bytes(DATA)
        for day in (SECOND, THIRD):
            self.path(day, "jsonl.gz").write_bytes(existing)
        late = self.path(SECOND, "late.jsonl")
        late.write_bytes(b"late\n")
        recovery = self.root / "inform-2020-01-02.jsonl.recovery-123.bin"
        recovery.write_bytes(b"keep")
        code, out, _ = self.invoke("--remove-original")
        self.assertEqual(code, 0)
        self.assertIn("examined=3 published=1 recovered=1 already_compressed=1", out)
        size = self.path(FIRST, "jsonl.gz").stat().st_size
        self.assertIn(f"original={2 * len(DATA)} new_gzip={size} existing_gzip={2 * len(existing)}", out)
        self.assertIn(f"net_change={size - 2 * len(DATA):+d}", out)
        self.assertEqual(late.read_bytes(), b"late\n")
        self.assertEqual(recovery.read_bytes(), b"keep")

    def test_measurements_survive_later_path_changes(self):
        self.path().write_bytes(DATA)
        result = comp.compress_archive(self.root, FIRST)
        size = self.path(FIRST, "jsonl.gz").stat().st_size
        self.path().write_bytes(b"different")
        self.assertEqual(result.original_bytes, len(DATA))
        self.assertEqual(result.gzip_bytes, size)
        self.assertEqual(result, comp.CompressionResult("published", True))

    def test_dry_run_does_not_certify_existing_pair(self):
        self.path().write_bytes(DATA)
        final = self.path(FIRST, "jsonl.gz")
        final.write_bytes(gzip.compress(b"other data"))
        code, out, _ = self.invoke("--dry-run")
        self.assertEqual(code, 0)
        self.assertIn("would recover", out)
        self.assertIn("unverified", out)
        code, out, err = self.invoke("--remove-original")
        self.assertEqual(code, 1)
        self.assertIn("conflict", err)
        self.assertIn("new_gzip=0 existing_gzip=0", out)
        self.assertEqual(self.path().read_bytes(), DATA)
        self.assertEqual(gzip.decompress(final.read_bytes()), b"other data")

    def test_verbose_removal_cause_is_safe_and_specific(self):
        self.path().write_bytes(DATA)
        failure = OSError(errno.EIO, "private-synthetic-value", "private-synthetic-value")
        with patch.object(comp, "sync_directory", side_effect=[None, None, failure]):
            code, _, err = self.invoke("--remove-original", "--verbose")
        self.assertEqual(code, 1)
        self.assertIn("Cause: archive directory synchronization", err)
        self.assertIn(os.strerror(errno.EIO), err)

        self.path().write_bytes(DATA)
        unlink = Path.unlink

        def uncertain(path):
            unlink(path)
            # A follow-up stat would mask the actual unlink error.
            inspect_path.side_effect = OSError(errno.EACCES, "stat failed")
            raise OSError(errno.EIO, "private-synthetic-value")

        with patch.object(comp, "stat_if_present", wraps=comp.stat_if_present) as inspect_path:
            with patch.object(Path, "unlink", uncertain):
                code, _, err = self.invoke("--remove-original", "--verbose")
        self.assertIn(os.strerror(errno.EIO), err)
        self.assertEqual(code, 1)
        self.assertIn("Cause: original unlink", err)
