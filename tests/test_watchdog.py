"""Synthetic pipe events drive the real reader, decoder and supervisor."""

import io
import json
import signal
import subprocess
import sys
import tempfile
import unittest
from contextlib import ExitStack, redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock, patch

import collect_inform as cli
from tests.test_reconnect import DAY, FIRST, MAC, NEXT, TEST_KEY, line
from uci_monitor import capture, storage
from uci_monitor.compression import compress_archive
from uci_monitor.locking import LockBusy, archive_lock, collector_lock


GOOD = FIRST.encode()
BAD = b"rejected\n"


class TestWatchdog(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())) / "archive"
        self.out = self.enterContext(redirect_stdout(io.StringIO()))
        self.err = self.enterContext(redirect_stderr(io.StringIO()))
        self.key = self.enterContext(patch.object(cli, "load_key", return_value=TEST_KEY))
        self.now = 0
        self.children = []
        self.events = []
        self.waits = []
        self.state = cli.CollectorState()
        self.enterContext(patch.object(cli, "CollectorState", return_value=self.state))
        clock = self.enterContext(patch.object(capture, "time"))
        clock.monotonic_ns.side_effect = lambda: round(self.now * 1e9)
        clock.monotonic.side_effect = lambda: self.now
        clock.sleep.side_effect = self.advance
        self.enterContext(patch.object(cli, "time", clock))
        self.retry = self.enterContext(patch.object(cli, "wait_for_retry", wraps=cli.wait_for_retry))
        self.enterContext(patch.object(capture.select, "select", self.select))
        self.reader = self.enterContext(patch.object(capture, "os")).read
        self.launch = self.enterContext(patch.object(capture.subprocess, "Popen", self.start))

    def advance(self, seconds):
        self.now += seconds

    def start(self, *args, **kwargs):
        if self.children and len(self.children) % 2 == 0:
            self.assert_clean()
        child = Mock()
        child.poll.return_value = None
        child.stdout.fileno.return_value = 42
        self.children.append(child)
        return child

    def assert_clean(self):
        for child in self.children:
            child.terminate.assert_called_once()
            child.wait.assert_called_once_with(timeout=5)
            child.stdout.close.assert_called_once()

    def select(self, readers, write, error, timeout):
        self.assertGreater(timeout, 0)
        self.assertLessEqual(timeout, 0.25)
        self.waits.append(timeout)
        if not self.events:
            self.fail("Unexpected poll")
        delay, data = self.events[0]
        if delay > timeout + 1e-10:
            self.events[0] = (delay - timeout, data)
            self.advance(timeout)
            return [], [], []
        self.events.pop(0)
        self.advance(delay)
        if callable(data):
            data = data()
        self.reader.return_value = data
        return (readers if data is not None else []), [], []

    def invoke(self, events, *options):
        self.events = list(events)
        argv = ["collector", "--gateway", "fake", "--mac", MAC,
                "--archive-dir", str(self.root), *options]
        with patch.object(sys, "argv", argv):
            result = cli.main()
        self.assertNotIn("Unexpected collector failure", self.err.getvalue())
        return result

    def records(self, suffix="jsonl"):
        path = self.root / f"inform-{DAY}.{suffix}"
        return [json.loads(row)["capture"] for row in path.read_bytes().splitlines()]

    def test_invalid_settings_before_resources(self):
        for option in ("--capture-idle-timeout", "--accepted-record-timeout", "--gap-threshold"):
            for value in ("-1", "-1e-999", "nan", "inf", "-inf", "bad"):
                with self.subTest(option=option, value=value), self.assertRaises(SystemExit) as error:
                    self.invoke([], option + "=" + value)
                self.assertEqual(error.exception.code, 2)
        self.key.assert_not_called()
        self.assertFalse(self.children or self.root.exists())

    def test_normal_and_changed_reporting_intervals(self):
        events = [(22, GOOD), (80, GOOD), (110, GOOD), (115, GOOD)]
        self.assertEqual(self.invoke(events, "--count", "4"), 0)
        self.assertEqual(self.state.decoded, 4)
        self.retry.assert_not_called()

    def test_silent_before_first_line_at_default_timeout(self):
        self.assertEqual(self.invoke([(120, None)], "--no-reconnect"), 1)
        self.assertEqual(self.now, 120)
        self.assertEqual(self.state.idle_failures, 1)
        self.assertEqual(self.state.failed, 0)
        self.assert_clean()

    def test_input_at_both_deadlines_loses_to_capture_timeout(self):
        self.assertEqual(self.invoke([(0.125, GOOD)], "--capture-idle-timeout", ".125",
                                     "--accepted-record-timeout", ".125", "--no-reconnect"), 1)
        self.assertEqual(self.waits, [0.125])
        self.reader.assert_not_called()
        self.assertEqual((self.state.idle_failures, self.state.accepted_timeouts), (1, 0))
        self.assertEqual(self.out.getvalue().count("Capture inactivity after"), 1)

    def test_continuous_partial_bytes(self):
        self.assertEqual(self.invoke([(0.25, b"\xe2")] * 5, "--capture-idle-timeout", "1",
                                     "--no-reconnect"), 1)
        self.assertEqual(self.reader.call_count, 3)
        self.assertEqual(self.state.idle_failures, 1)

    def test_incomplete_utf8_does_not_reset(self):
        self.assertEqual(self.invoke([(0.25, b"\xe2\x82\n")] * 4, "--capture-idle-timeout", "1",
                                     "--no-reconnect"), 1)
        self.assertEqual((self.state.failed, self.state.idle_failures), (0, 1))

    def test_buffered_rejections_cannot_starve_checks(self):
        # Charge framing time even when all lines came from a single read.
        def tick():
            self.advance(0.125)
            return round(self.now * 1e9)

        capture.time.monotonic_ns.side_effect = tick
        self.assertEqual(self.invoke([(0, BAD * 30)], "--accepted-record-timeout", "1",
                                     "--no-reconnect"), 1)
        self.assertEqual(self.reader.call_count, 1)
        self.assertEqual(self.state.accepted_timeouts, 1)
        self.assertTrue(0 < self.state.failed < 30)

    def test_blank_lines_do_not_reset(self):
        self.assertEqual(self.invoke([(0.25, b"  \t\n\n")] * 4, "--capture-idle-timeout", "1",
                                     "--no-reconnect"), 1)
        self.assertEqual((self.state.failed, self.state.idle_failures), (0, 1))

    def test_rejected_lines_reset_only_idle(self):
        self.assertEqual(self.invoke([(0.25, BAD)] * 4, "--capture-idle-timeout", ".4",
                                     "--accepted-record-timeout", "1", "--no-reconnect"), 1)
        self.assertEqual((self.state.failed, self.state.accepted_timeouts), (3, 1))
        self.assertEqual(self.state.idle_failures, 0)

    def test_intermittent_acceptance_no_archive(self):
        self.assertEqual(self.invoke([(0.25, BAD), (0.25, GOOD)] * 4,
                                     "--accepted-record-timeout", ".6", "--no-archive",
                                     "--count", "4"), 1)
        self.assertEqual((self.state.decoded, self.state.failed), (4, 4))
        self.retry.assert_not_called()

    def test_idle_disabled_and_accepted_timeout_recovers(self):
        self.assertEqual(self.invoke([(300, None), (299, GOOD)], "--capture-idle-timeout", "0",
                                     "--count", "1"), 0)
        self.assertEqual(self.state.accepted_timeouts, 1)
        self.assertEqual(self.state.retries, 1)
        self.assertIn("Capture idle watchdog disabled", self.out.getvalue())

    def test_accepted_disabled(self):
        self.assertEqual(self.invoke([(90, BAD)] * 4 + [(120, None)],
                                     "--accepted-record-timeout", "0", "--no-reconnect"), 1)
        self.assertEqual((self.state.failed, self.state.idle_failures), (4, 1))

    def test_both_disabled(self):
        self.assertEqual(self.invoke([(500, GOOD)], "--capture-idle-timeout", "0",
                                     "--accepted-record-timeout", "0", "--count", "1"), 0)
        self.retry.assert_not_called()

    def test_wall_clock_does_not_drive_timeout(self):
        with patch.object(cli, "datetime") as wall:
            wall.now.return_value.isoformat.side_effect = iter(["2099", "1970"] * 20)
            self.assertEqual(self.invoke([(1, None)], "--capture-idle-timeout", "1",
                                         "--no-reconnect"), 1)
        self.assertEqual(self.state.idle_failures, 1)

    def test_slow_decoder_append_recovery_sync_and_diagnostics(self):
        def slow(fn):
            def call(*args, **kwargs):
                self.advance(600)
                return fn(*args, **kwargs)
            return call

        with ExitStack() as stack:
            for obj, name in [(cli, "decode_capture_line"), (cli, "print_record"),
                              (storage.TelemetryArchive, "append"),
                              (storage.TelemetryArchive, "recover_partial_record"),
                              (storage.os, "fsync")]:
                stack.enter_context(patch.object(obj, name, slow(getattr(obj, name))))
            self.assertEqual(self.invoke([(1, GOOD * 2), (1, GOOD)], "--count", "3"), 0)
        self.assertGreater(self.now, 6000)
        self.retry.assert_not_called()

    def test_lock_wait_excluded(self):
        self.root.mkdir(mode=0o700)
        with ExitStack() as holder, patch.object(storage, "time") as timer:
            holder.enter_context(archive_lock(self.root, DAY))

            def release(seconds):
                self.advance(500)
                holder.close()

            timer.sleep.side_effect = release
            self.assertEqual(self.invoke([(1, GOOD)] * 2, "--count", "2"), 0)
            timer.sleep.assert_called_once()
        self.retry.assert_not_called()

    def test_slow_rejected_processing_preserves_prior_elapsed_time(self):
        def reject(*args):
            self.advance(500)
            raise ValueError("private")

        with patch.object(cli, "decode_capture_line", reject):
            self.assertEqual(self.invoke([(2, BAD), (1, None)], "--accepted-record-timeout", "3",
                                         "--no-reconnect"), 1)
        self.assertEqual(self.now, 503)
        self.assertEqual(self.state.accepted_timeouts, 1)
        self.assertNotIn("private", self.err.getvalue())

    def test_timeout_after_record_recovers_and_retains_ownership(self):
        def check(delay, state):
            self.assert_clean()
            with self.assertRaises(LockBusy), collector_lock(self.root):
                pass
            with archive_lock(self.root, DAY, blocking=False):
                pass
            self.advance(500)

        self.retry.side_effect = check
        self.assertEqual(self.invoke([(119, GOOD), (120, None), (119, GOOD)], "--count", "2"), 0)
        first, second = self.records()
        self.assertEqual(first["collector_id"], second["collector_id"])
        self.assertNotEqual(first["session_id"], second["session_id"])
        self.assertEqual([first["session_sequence"], second["session_sequence"]], [1, 1])
        self.assertEqual(self.state.idle_failures, 1)
        self.assert_clean()

    def test_mixed_failures_budget_and_healthy_reset(self):
        events = [(0, b""), (2, None), (1, GOOD), (2, None), (2, None)]
        self.assertEqual(self.invoke(events, "--retry-reset-after", "3",
                                     "--capture-idle-timeout", "2", "--max-retries", "3"), 1)
        self.assertEqual([c.args[0] for c in self.retry.call_args_list], [5, 10, 5])
        self.assertEqual((self.state.transport_failures, self.state.idle_failures), (1, 3))
        self.assertIn("Watchdog failures: 3", self.out.getvalue())
        self.assertEqual(self.state.failed, 0)
        self.assert_clean()

    def test_fatal_cleanup_overrides_timeout(self):
        def expire():
            self.children[-1].terminate.side_effect = OSError("cleanup failed")

        self.assertEqual(self.invoke([(120, expire)]), 1)
        self.assertIn("cleanup failed", self.err.getvalue())
        self.assertEqual(self.state.idle_failures, 0)
        self.retry.assert_not_called()
        self.assert_clean()

    def test_shutdown_during_timeout_cleanup(self):
        def expire():
            self.children[-1].terminate.side_effect = lambda: signal.raise_signal(signal.SIGTERM)

        self.assertEqual(self.invoke([(120, expire)]), 0)
        self.assertEqual(self.state.idle_failures, 0)
        self.retry.assert_not_called()
        self.assert_clean()

    def test_shutdown_before_expiration(self):
        self.assertEqual(self.invoke([(119.99, lambda: signal.raise_signal(signal.SIGINT))]), 0)
        self.assertEqual(self.state.idle_failures, 0)
        self.retry.assert_not_called()
        self.assert_clean()

    def test_shutdown_at_expiration(self):
        self.assertEqual(self.invoke([(120, lambda: signal.raise_signal(signal.SIGTERM))]), 0)
        self.assertEqual(self.state.idle_failures, 0)
        self.retry.assert_not_called()
        self.assert_clean()

    def test_shutdown_in_sync_finishes_record_and_releases_locks(self):
        def stop(fd):
            self.advance(500)
            signal.raise_signal(signal.SIGTERM)

        with patch.object(storage.os, "fsync", side_effect=stop):
            self.assertEqual(self.invoke([(1, GOOD * 2)]), 0)
        self.assertEqual(len(self.records()), 1)
        self.assert_clean()
        with collector_lock(self.root), archive_lock(self.root, DAY, blocking=False):
            pass
        self.retry.assert_not_called()

    def test_fatal_cleanup_during_shutdown(self):
        def stop():
            self.children[-1].terminate.side_effect = OSError("failed")
            signal.raise_signal(signal.SIGTERM)

        self.assertEqual(self.invoke([(120, stop)]), 1)
        self.assert_clean()
        self.retry.assert_not_called()

    def test_failed_append_preserves_baseline_and_is_fatal(self):
        append = storage.TelemetryArchive.append

        def fail_second(archive, record):
            if archive.records_written:
                self.advance(500)
                raise storage.StorageError("failed")
            return append(archive, record)

        with patch.object(storage.TelemetryArchive, "append", fail_second):
            self.assertEqual(self.invoke([(1, GOOD + NEXT.encode())]), 1)
        self.assertEqual(self.state.previous_capture[0], Decimal("1797379200.000000001"))
        self.assertEqual(self.state.intra_gaps, 0)
        self.assertIn("Storage failed", self.err.getvalue())
        self.retry.assert_not_called()

    def test_actual_limit_unterminated_without_watchdogs_then_resync(self):
        chunk = b"x" * 65536
        events = [(0, chunk)] * (capture.MAX_CAPTURE_LINE_BYTES // len(chunk) + 2)
        # A valid-looking suffix of the oversized line must never be decoded.
        events += [(0, b"private" + GOOD + GOOD)]
        with patch.object(cli, "decode_capture_line", wraps=cli.decode_capture_line) as decode:
            self.assertEqual(self.invoke(events, "--capture-idle-timeout", "0",
                                         "--accepted-record-timeout", "0", "--count", "1"), 0)
            decode.assert_called_once_with(FIRST, TEST_KEY)
        self.assertEqual(self.state.framing.oversized, 1)
        self.assertEqual(self.state.failed, 0)
        self.assertNotIn("private", self.out.getvalue() + self.err.getvalue())
        self.assert_clean()

    def test_exact_line_limit_and_multiple_frames_per_read(self):
        limit = len(GOOD) - 1
        oversized = b"x" * (limit + 1) + b"\n"
        events = [(0, GOOD[:12]), (0, GOOD[12:-1]), (0, b"\n" + oversized * 2 + GOOD)]
        with patch.object(capture, "MAX_CAPTURE_LINE_BYTES", limit):
            self.assertEqual(self.invoke(events, "--count", "2"), 0)
        self.assertEqual(self.state.framing.oversized, 2)
        self.assertEqual(len(self.records()), 2)
        self.assertIn("Oversized capture frames: 2", self.out.getvalue())

    def test_discard_through_eof_with_bounded_buffer(self):
        sizes = []

        class Buffer(bytearray):
            def extend(self, value):
                super().extend(value)
                sizes.append(len(self))

        events = [(0, b"x" * 8)] * 100 + [(0, b"")]
        with patch.object(capture, "MAX_CAPTURE_LINE_BYTES", 16), \
                patch.object(capture, "bytearray", Buffer, create=True):
            self.assertEqual(self.invoke(events, "--capture-idle-timeout", "0",
                                         "--accepted-record-timeout", "0", "--no-reconnect"), 1)
        self.assertEqual(max(sizes), 16)
        self.assertEqual(self.state.framing.oversized, 1)
        self.assertEqual((self.state.failed, self.state.decoded), (0, 0))
        self.assert_clean()

    def test_shutdown_during_oversized_frame(self):
        events = [(0, b"x" * 20), (0, lambda: signal.raise_signal(signal.SIGTERM))]
        with patch.object(capture, "MAX_CAPTURE_LINE_BYTES", 16):
            self.assertEqual(self.invoke(events), 0)
        self.assertEqual(self.state.framing.oversized, 1)
        self.assert_clean()
        self.retry.assert_not_called()

    def test_oversized_frames_cannot_feed_capture_watchdog(self):
        with patch.object(capture, "MAX_CAPTURE_LINE_BYTES", 4):
            self.assertEqual(self.invoke([(0.25, b"xxxxx\n")] * 4,
                                         "--capture-idle-timeout", "1", "--no-reconnect"), 1)
        self.assertEqual((self.state.idle_failures, self.state.framing.oversized), (1, 3))
        self.assertEqual(self.state.failed, 0)

    def test_discarded_frames_cannot_feed_acceptance_watchdog(self):
        with patch.object(capture, "MAX_CAPTURE_LINE_BYTES", 4):
            self.assertEqual(self.invoke([(0.25, b"xxxxx\n\xff\n")] * 4,
                                         "--accepted-record-timeout", "1", "--no-reconnect"), 1)
        self.assertEqual(self.state.accepted_timeouts, 1)
        self.assertEqual(self.state.framing.oversized, 3)
        self.assertEqual(self.state.framing.invalid_utf8, 3)
        self.assertEqual(self.state.failed, 0)
        self.assertIn("Invalid UTF-8 frames: 3", self.out.getvalue())

    def test_framing_totals_persist_across_sessions(self):
        self.assertEqual(self.invoke([(0, b"\xff\n"), (0, b""), (0, b"\xf0\n" + GOOD)],
                                     "--count", "1"), 0)
        self.assertEqual(self.state.framing.invalid_utf8, 2)
        self.assertEqual(self.state.failed, 0)

    def invalid_timestamps(self, *options):
        invalid = ["private-value", "", "1_2", "NaN", "sNaN", "inf", "-Infinity",
                   "-62135596800.000000001", "253402300800", "1e9999"]
        data = "".join(line(t) for t in invalid).encode()
        events = [(0, line("100").encode()), (0.75, data), (0.25, None)]
        self.assertEqual(self.invoke(events, "--accepted-record-timeout", "1",
                                     "--no-reconnect", *options), 1)
        self.assertEqual(self.state.accepted_timeouts, 1)
        self.assertEqual(self.state.failed, len(invalid))
        self.assertEqual(self.state.decoded, 1)
        self.assertEqual(self.state.previous_capture[0], Decimal(100))
        self.assertEqual((self.state.intra_gaps, self.state.regressions), (0, 0))
        self.assertNotIn("private-value", self.out.getvalue() + self.err.getvalue())
        self.assertNotIn("Storage failed", self.err.getvalue())

    def test_invalid_timestamps_with_archive(self):
        self.invalid_timestamps()
        self.assertIn("Records archived:     1", self.out.getvalue())
        self.assertEqual(len(list(self.root.glob("*.jsonl"))), 1)

    def test_invalid_timestamps_without_archive(self):
        self.invalid_timestamps("--no-archive")
        self.assertFalse(self.root.exists())

    def valid_epoch_boundaries(self, *options):
        times = ["-62135596800", "-0.000000001", "1797379200.000000001",
                 "253402300799.999999999"]
        with patch.object(cli, "print_record", wraps=cli.print_record) as report:
            self.timestamps(times, *options)
        self.assertEqual([c.args[0]["capture"]["timestamp"] for c in report.call_args_list], times)
        self.assertIn("9999-12-31T23:59:59.999", self.out.getvalue())
        self.assertEqual(self.state.failed, 0)

    def test_fractional_epoch_boundaries_with_archive(self):
        self.valid_epoch_boundaries()
        self.assertEqual(self.records()[0]["timestamp"], "1797379200.000000001")
        self.assertTrue((self.root / "inform-9999-12-31.jsonl").exists())

    def test_fractional_epoch_boundaries_without_archive(self):
        self.valid_epoch_boundaries("--no-archive")
        self.assertFalse(self.root.exists())

    def test_large_gap_with_28_fractional_places(self):
        self.timestamps(["-62135596800", "253402300799.0000000000000000000000000001"],
                        "--gap-threshold", "315537897599")
        self.assertEqual(self.state.longest_gap, Decimal("315537897599.0000000000000000000000000001"))

    def timestamps(self, times, *options):
        data = "".join(line(t) for t in times).encode()
        self.assertEqual(self.invoke([(1, data)], "--count", str(len(times)), *options), 0)

    def test_nanosecond_gap_boundary_and_original_strings(self):
        times = ["1797379200.000000001", "1797379260.000000000",
                 "1797379320.000000000", "1797379380.000000001"]
        self.timestamps(times)
        self.assertEqual([row["timestamp"] for row in self.records()], times)
        self.assertEqual(self.state.intra_gaps, 1)
        self.assertEqual(self.state.longest_gap, Decimal("60.000000001"))
        self.assertIn("Intra-session capture gap 60.000000001s", self.out.getvalue())

    def test_exact_fractional_threshold(self):
        self.timestamps(["1797379200.0", "1797379200.10000000000000001",
                         "1797379200.20000000000000003"],
                        "--gap-threshold", "0.10000000000000001")
        self.assertEqual(self.state.intra_gaps, 1)

    def test_inter_session_gap_and_normal_transition(self):
        events = [(1, GOOD), (1, b""), (1, line("1797379210").encode()),
                  (1, b""), (1, line("1797379300").encode())]
        self.assertEqual(self.invoke(events, "--count", "3"), 0)
        self.assertEqual((self.state.inter_gaps, self.state.intra_gaps), (1, 0))
        self.assertEqual(self.state.longest_gap, 90)
        self.assertIn("Inter-session capture gap 90s", self.out.getvalue())

    def test_regression_updates_baseline_and_equal_timestamp(self):
        self.timestamps(["200", "100", "100.00", "161", "300"])
        self.assertEqual(self.state.regressions, 1)
        self.assertEqual(self.state.equal_timestamps, 1)
        self.assertEqual(self.state.intra_gaps, 2)
        self.assertEqual(self.state.longest_gap, 139)
        self.assertIn("Capture timestamp regression -100s", self.out.getvalue())

    def test_disabled_gap_still_reports_order(self):
        self.timestamps(["200", "100", "100", "1000"], "--gap-threshold", "0")
        self.assertEqual((self.state.regressions, self.state.equal_timestamps), (1, 1))
        self.assertEqual((self.state.intra_gaps, self.state.longest_gap), (0, 0))

    def test_rejection_preserves_gap_baseline(self):
        rejected = b"1\t130\t0\tbad\n"
        data = line("100").encode() + rejected + line("170").encode()
        self.assertEqual(self.invoke([(1, data)], "--count", "2"), 1)
        self.assertEqual(self.state.failed, 1)
        self.assertEqual(self.state.longest_gap, 70)

    def test_no_historical_comparison_and_supplemental_rollover(self):
        with storage.TelemetryArchive(self.root) as writer:
            writer.append(cli.decode_capture_line(FIRST, TEST_KEY))
        compress_archive(self.root, DAY, now=datetime(2026, 12, 18, tzinfo=timezone.utc))
        self.timestamps(["1797379300", "1797465600"])
        late, = self.records("late.jsonl")
        next_day = json.loads((self.root / "inform-2026-12-17.jsonl").read_bytes())
        self.assertEqual(late["session_id"], next_day["capture"]["session_id"])
        self.assertEqual((self.state.intra_gaps, self.state.inter_gaps), (1, 0))
        self.assertEqual(self.state.longest_gap, 86300)


class TestLocalWatchdog(unittest.TestCase):
    def test_bounded_stalled_children(self):
        children = []
        launch = subprocess.Popen
        idle = [sys.executable, "-c", "import time; time.sleep(6)"]
        partial = [sys.executable, "-c", "import os,time; os.write(1,b'partial'); time.sleep(6)"]

        def start(*args, **kwargs):
            child = launch(*args, **kwargs)
            children.append(child)
            return child

        def deadline(signum, frame):
            self.fail("Local test pipeline did not stop")

        previous = signal.signal(signal.SIGALRM, deadline)
        signal.alarm(4)
        try:
            with patch.object(capture, "build_ssh_command", return_value=idle), \
                    patch.object(capture, "build_tshark_command", return_value=partial), \
                    patch.object(capture.subprocess, "Popen", side_effect=start):
                with self.assertRaises(capture.CaptureInactivityError):
                    with capture.live_capture("fake", "fake", MAC,
                                              watchdog=capture.CaptureWatchdog(.1, 0)) as lines:
                        list(lines)
            self.assertEqual(len(children), 2)
            for child in children:
                self.assertEqual(child.returncode, -signal.SIGTERM)
                self.assertTrue(child.stdout.closed)
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, previous)
            for child in children:
                if child.poll() is None:
                    child.kill()
                    child.wait(timeout=2)
