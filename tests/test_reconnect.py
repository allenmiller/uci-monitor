"""Synthetic pipelines, virtual delays and private archive fixtures only."""

import io
import json
import multiprocessing
import os
import signal
import subprocess
import sys
import tempfile
import unittest
from contextlib import ExitStack, contextmanager, redirect_stderr, redirect_stdout
from datetime import date, datetime, timezone
from pathlib import Path
from unittest.mock import Mock, call, patch

import collect_inform as cli
from tests.test_decoder import TEST_KEY, make_frame
from tests.test_writer_locking import DAY, MAC, probe_locks
from uci_monitor import capture
from uci_monitor.capture import TransportError
from uci_monitor.compression import compress_archive
from uci_monitor.locking import LockBusy, archive_lock, collector_lock
from uci_monitor.storage import StorageError, TelemetryArchive


FRAME = make_frame().hex()


def line(timestamp):
    return f"1\t{timestamp}\t0\t{FRAME}\n"


FIRST = line("1797379200.000000001")  # December 16 UTC
NEXT = line("1797465600.000000001")


def hold_date(directory, ready, release):
    with archive_lock(directory, DAY):
        ready.set()
        release.wait(8)


class TestReconnect(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "archive"
        self.stdout = io.StringIO()
        self.stderr = io.StringIO()
        self.enterContext(redirect_stdout(self.stdout))
        self.enterContext(redirect_stderr(self.stderr))
        self.key = self.enterContext(patch.object(cli, "load_key", return_value=TEST_KEY))
        self.clock = 0.0
        self.events = []
        # Replace only the collector's clock, leaving subprocess timeouts alone.
        self.time = self.enterContext(patch.object(cli, "time"))
        self.time.monotonic.side_effect = lambda: self.clock
        self.time.sleep.side_effect = self.advance
        self.pipeline = self.enterContext(patch.object(cli, "live_capture"))
        self.pipeline.side_effect = self.start
        self.sessions = []
        self.wait = self.enterContext(patch.object(cli, "wait_for_retry", wraps=cli.wait_for_retry))

    def advance(self, seconds):
        self.clock += seconds

    @contextmanager
    def start(self, **kwargs):
        self.events.append("start")
        sequence = self.sessions.pop(0)
        try:
            if isinstance(sequence, BaseException):
                raise sequence
            yield self.lines(sequence)
        finally:
            self.events.append("clean")

    def lines(self, sequence):
        for event in sequence:
            if isinstance(event, BaseException):
                raise event
            if callable(event):
                event()
            elif isinstance(event, (int, float)):
                self.advance(event)
            else:
                yield event
        raise TransportError("synthetic EOF")

    def invoke(self, *options):
        args = ["collect_inform.py", "--gateway", "synthetic", "--mac", MAC,
                "--archive-dir", str(self.root), *options]
        with patch.object(sys, "argv", args):
            return cli.main()

    def delays(self):
        return [c.args[0] for c in self.wait.call_args_list]

    def records(self, day=DAY, suffix="jsonl"):
        path = self.root / f"inform-{day}.{suffix}"
        return [json.loads(row) for row in path.read_bytes().splitlines()]

    def test_normal_completion(self):
        self.sessions = [[FIRST, FIRST]]
        self.assertEqual(self.invoke("--count", "1"), 0)
        self.assertEqual(self.events, ["start", "clean"])
        self.assertEqual(len(self.records()), 1)
        self.wait.assert_not_called()

    def test_retryable_startup_then_recovery(self):
        self.sessions = [TransportError("synthetic startup loss"), [FIRST]]
        self.assertEqual(self.invoke("--count", "1"), 0)
        self.assertEqual(self.delays(), [5])
        self.assertEqual(self.events, ["start", "clean"] * 2)
        out = self.stdout.getvalue()
        for message in ("Capture sessions attempted: 2", "Retryable transport failures: 1",
                        "Reconnection attempts: 1", "Time in backoff: 5.000s",
                        "First accepted record after reconnection", "Failed:               0"):
            self.assertIn(message, out)
        self.assertRegex(out, r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+00:00  Scheduled retry 1")
        self.assertNotIn(FRAME, out + self.stderr.getvalue())

    def test_default_unlimited_backoff(self):
        self.sessions = [[] for _ in range(8)] + [[FIRST]]
        self.assertEqual(self.invoke("--count", "1", "--no-archive"), 0)
        self.assertEqual(self.delays(), [5, 10, 20, 40, 60, 60, 60, 60])
        self.assertEqual(self.clock, 315)
        self.assertFalse(self.root.exists())

    def test_fractional_custom_cap(self):
        self.sessions = [[], [], [], [], [FIRST]]
        self.assertEqual(self.invoke("--retry-initial-delay", "0.125",
                                     "--retry-max-delay", "0.4", "--count", "1"), 0)
        self.assertEqual(self.delays(), [0.125, 0.25, 0.4, 0.4])

    def test_health_requires_both_duration_and_records(self):
        self.sessions = [[], [FIRST, 299], [301], [FIRST, 300], [], [FIRST]]
        self.assertEqual(self.invoke("--count", "3"), 0)
        self.assertEqual(self.delays(), [5, 10, 20, 5, 10])
        self.assertEqual(self.stdout.getvalue().count("Healthy session reset"), 1)

    def test_health_does_not_replenish_budget(self):
        self.sessions = [[], [FIRST, 2], [], [FIRST]]
        self.assertEqual(self.invoke("--max-retries", "2", "--retry-reset-after", "2"), 1)
        self.assertEqual(self.delays(), [5, 5])
        self.assertEqual(self.pipeline.call_count, 3)
        self.assertIn("Retry budget exhausted", self.stdout.getvalue())
        self.assertIn("Retryable transport failures: 3", self.stdout.getvalue())

    def test_no_reconnect(self):
        self.sessions = [[FIRST], [FIRST]]
        self.assertEqual(self.invoke("--no-reconnect"), 1)
        self.wait.assert_not_called()
        self.assertEqual(self.pipeline.call_count, 1)

    def test_invalid_arguments_have_no_external_effect(self):
        invalid = [(flag, value)
                   for flag in ("--retry-initial-delay", "--retry-max-delay", "--retry-reset-after")
                   for value in ("0", "-1", "nan", "inf", "-inf", "invalid")]
        invalid += [("--max-retries", value) for value in ("-1", "1.5", "nan", "inf")]
        invalid += [("--retry-initial-delay", "6", "--retry-max-delay", "5")]
        for options in invalid:
            with self.subTest(options=options), self.assertRaises(SystemExit) as result:
                self.invoke(*options)
            self.assertEqual(result.exception.code, 2)
        self.key.assert_not_called()
        self.pipeline.assert_not_called()
        self.assertFalse(self.root.exists())

    def test_bad_key_fatal(self):
        self.key.side_effect = ValueError("invalid key length")
        self.assertEqual(self.invoke(), 1)
        self.pipeline.assert_not_called()
        self.wait.assert_not_called()

    def test_startup_error_fatal(self):
        self.sessions = [FileNotFoundError("tshark")]
        self.assertEqual(self.invoke(), 1)
        self.assertEqual(self.pipeline.call_count, 1)
        self.wait.assert_not_called()

    def test_programming_error_not_retried(self):
        self.sessions = [[FIRST]]
        with patch.object(cli, "decode_capture_line", side_effect=RuntimeError("private value")):
            self.assertEqual(self.invoke(), 1)
        self.assertNotIn("private value", self.stderr.getvalue())
        self.assertIn("RuntimeError", self.stderr.getvalue())
        self.assertEqual(self.events, ["start", "clean"])
        self.wait.assert_not_called()

    def test_rejected_record_does_not_restart_or_consume_sequence(self):
        self.sessions = [["malformed", FIRST], [FIRST]]
        self.assertEqual(self.invoke("--count", "2"), 1)
        self.assertEqual(self.delays(), [5])
        self.assertIn("Failed:               1", self.stdout.getvalue())
        self.assertEqual([r["capture"]["session_sequence"] for r in self.records()], [1, 1])

    def test_identity_intervals_and_global_count(self):
        self.sessions = [[FIRST, line("1797379222")], [FIRST, FIRST]]
        with patch.object(cli, "print_record") as report:
            self.assertEqual(self.invoke("--count", "3"), 0)
        self.assertEqual([c.args[2] for c in report.call_args_list], [None, 22, None])
        captures = [row["capture"] for row in self.records()]
        self.assertEqual(len({r["collector_id"] for r in captures}), 1)
        self.assertEqual(len({r["session_id"] for r in captures}), 2)
        self.assertEqual([r["session_sequence"] for r in captures], [1, 2, 1])
        self.assertIn("Records archived:     3", self.stdout.getvalue())

    def test_lock_contention_fatal(self):
        with TelemetryArchive(self.root):
            self.assertEqual(self.invoke(), 1)
        self.pipeline.assert_not_called()
        self.wait.assert_not_called()

    def test_append_error_fatal(self):
        self.sessions = [[FIRST]]
        with patch.object(TelemetryArchive, "append", side_effect=StorageError("disk full")):
            self.assertEqual(self.invoke(), 1)
        self.wait.assert_not_called()
        self.assertEqual(self.events, ["start", "clean"])

    def test_active_close_failure_fatal(self):
        self.sessions = [[FIRST]]
        original = TelemetryArchive.close_active_archive

        def close(archive):
            active = archive.current_path
            original(archive)
            if active:
                raise StorageError("synthetic close failure")

        with patch.object(TelemetryArchive, "close_active_archive", close):
            self.assertEqual(self.invoke(), 1)
        self.assertIn("Storage failed", self.stderr.getvalue())
        self.wait.assert_not_called()
        with collector_lock(self.root), archive_lock(self.root, DAY, blocking=False):
            pass

    def test_cleanup_error_overrides_transport_loss(self):
        @contextmanager
        def failing(**kwargs):
            try:
                yield self.lines([])
            finally:
                raise OSError("cleanup failed")

        self.pipeline.side_effect = failing
        self.assertEqual(self.invoke(), 1)
        self.assertIn("cleanup failed", self.stderr.getvalue())
        self.wait.assert_not_called()

    def test_close_active_idempotent_and_reopen(self):
        with TelemetryArchive(self.root) as archive:
            archive.close_active_archive()
            item = cli.decode_capture_line(FIRST, TEST_KEY)
            path = archive.append(item)
            size = archive.bytes_written
            archive.close_active_archive()
            archive.close_active_archive()
            self.assertIsNone(archive.current_path)
            self.assertEqual(archive.records_written, 1)
            self.assertEqual(archive.bytes_written, size)
            with archive_lock(self.root, DAY, blocking=False):
                self.assertEqual(len(self.records()), 1)
            self.assertEqual(archive.append(item), path)
            self.assertEqual(archive.bytes_written, 2 * size)

    def test_rollover_across_sessions(self):
        self.sessions = [[FIRST], [NEXT]]
        self.assertEqual(self.invoke("--count", "2"), 0)
        self.assertEqual(len(self.records()), 1)
        self.assertEqual(len(self.records(date(2026, 12, 17))), 1)
        self.assertIn("Records archived:     2", self.stdout.getvalue())

    def test_cross_process_locks_during_backoff_and_late_routing(self):
        self.sessions = [[FIRST], [FIRST]]

        def inspect(delay, state):
            self.assertEqual(self.events, ["start", "clean"])
            ctx = multiprocessing.get_context("spawn")
            reader, writer = ctx.Pipe(duplex=False)
            with reader, writer:
                child = ctx.Process(target=probe_locks, args=(self.root, writer))
                child.start()
                try:
                    writer.close()
                    child.join(10)
                    self.assertEqual(child.exitcode, 0)
                    self.assertEqual([reader.recv() for _ in range(3)], ["busy", "free", "free"])
                finally:
                    if child.is_alive():
                        child.kill()
                        child.join()
                    child.close()
            result = compress_archive(
                self.root, DAY, now=datetime(2026, 12, 18, tzinfo=timezone.utc),
                keep_original=False,
            )
            self.assertEqual(result.action, "published")

        self.wait.side_effect = inspect
        self.assertEqual(self.invoke("--count", "2"), 0)
        self.assertEqual(len(self.records(suffix="late.jsonl")), 1)
        self.assertIn("Records archived:     2", self.stdout.getvalue())
        with collector_lock(self.root), archive_lock(self.root, DAY, blocking=False):
            pass

    def send_signal(self, signum):
        # Only signal this test process, and only inside the installed handler scope.
        self.assertIsInstance(signal.getsignal(signum).__self__, cli.CollectorState)
        signal.raise_signal(signum)

    def test_signals_during_capture_and_handler_restoration(self):
        for signum in (signal.SIGINT, signal.SIGTERM):
            with self.subTest(signum=signum):
                previous = {s: signal.getsignal(s) for s in (signal.SIGINT, signal.SIGTERM)}
                self.sessions = [[FIRST, lambda: self.send_signal(signum), NEXT]]
                self.assertEqual(self.invoke(), 0)
                for s, handler in previous.items():
                    self.assertEqual(signal.getsignal(s), handler)
                self.assertIn(f"Intentional shutdown ({signum.name})", self.stdout.getvalue())
                with collector_lock(self.root), archive_lock(self.root, DAY, blocking=False):
                    pass
        self.assertFalse((self.root / "inform-2026-12-17.jsonl").exists())
        self.assertEqual(self.events, ["start", "clean"] * 2)
        self.wait.assert_not_called()

    def test_signals_interrupt_backoff_before_replacement(self):
        for signum in (signal.SIGINT, signal.SIGTERM):
            with self.subTest(signum=signum):
                def interrupt(seconds):
                    self.advance(0.125)
                    self.send_signal(signum)

                self.time.sleep.side_effect = interrupt
                self.sessions = [[]]
                self.assertEqual(self.invoke(), 0)
                state = self.wait.call_args.args[1]
                self.assertEqual(state.sessions, 1)
                self.assertEqual(state.retries, 0)
                self.assertEqual(state.backoff_seconds, 0.125)
                self.assertEqual(state.transport_failures, 1)
                self.assertIn("Scheduled retry 1", self.stdout.getvalue())
                self.assertIn("Time in backoff: 0.125s", self.stdout.getvalue())
                with collector_lock(self.root):
                    pass

    def test_shutdown_before_first_record(self):
        self.sessions = [[lambda: self.send_signal(signal.SIGTERM), FIRST]]
        self.assertEqual(self.invoke(), 0)
        self.assertEqual(list(self.root.glob("*.jsonl")), [])
        self.assertEqual(self.pipeline.call_count, 1)
        self.wait.assert_not_called()

    def test_keyboard_interrupt_during_backoff(self):
        def interrupt(seconds):
            self.advance(0.1)
            raise KeyboardInterrupt

        self.time.sleep.side_effect = interrupt
        self.sessions = [[]]
        self.assertEqual(self.invoke(), 0)
        self.assertEqual(self.pipeline.call_count, 1)
        self.assertIn("Time in backoff: 0.100s", self.stdout.getvalue())

    def test_shutdown_preserves_record_failure_status(self):
        self.sessions = [["malformed", lambda: self.send_signal(signal.SIGINT), FIRST]]
        self.assertEqual(self.invoke(), 1)
        self.assertIn("Failed:               1", self.stdout.getvalue())
        self.wait.assert_not_called()

    def test_signal_during_sync_finishes_append(self):
        sync = os.fsync
        calls = []

        def interrupt(fd):
            calls.append(fd)
            if len(calls) == 2:
                self.send_signal(signal.SIGTERM)
            sync(fd)

        self.sessions = [[FIRST, NEXT]]
        with patch("os.fsync", interrupt):
            self.assertEqual(self.invoke(), 0)
        self.assertEqual(len(calls), 2)
        self.assertEqual(len(self.records()), 1)
        self.assertIn("Records archived:     1", self.stdout.getvalue())
        with collector_lock(self.root), archive_lock(self.root, DAY, blocking=False):
            pass

    def test_shutdown_during_cleanup_prevents_retry(self):
        @contextmanager
        def shutdown(**kwargs):
            try:
                yield self.lines([FIRST])
            finally:
                self.send_signal(signal.SIGTERM)

        self.sessions = []
        self.pipeline.side_effect = shutdown
        self.assertEqual(self.invoke(), 0)
        self.assertEqual(self.pipeline.call_count, 1)
        self.wait.assert_not_called()

    def test_failure_during_shutdown_is_fatal(self):
        def fail_sync(fd):
            self.send_signal(signal.SIGTERM)
            raise OSError("synthetic failure")

        self.sessions = [[FIRST]]
        with patch("os.fsync", fail_sync):
            self.assertEqual(self.invoke(), 1)
        self.assertIn("Storage failed", self.stderr.getvalue())
        self.wait.assert_not_called()

    def test_startup_signal_reaps_ssh_before_tshark(self):
        ssh = Mock()
        ssh.poll.return_value = None

        def start(*args, **kwargs):
            self.send_signal(signal.SIGTERM)
            return ssh

        self.pipeline.side_effect = capture.live_capture
        with patch.object(capture.subprocess, "Popen", side_effect=start) as popen:
            self.assertEqual(self.invoke(), 0)
        self.assertEqual(popen.call_count, 1)
        ssh.terminate.assert_called_once()
        ssh.wait.assert_called_once()
        ssh.stdout.close.assert_called_once()
        self.wait.assert_not_called()

    def test_eof_with_ssh_255_retries_after_reaping(self):
        ssh = Mock()
        ssh.poll.return_value = 255
        tshark = Mock()
        tshark.poll.return_value = None
        read, write = os.pipe()
        os.close(write)
        tshark.stdout = os.fdopen(read, "rb")
        self.addCleanup(tshark.stdout.close)

        def open_session(**kwargs):
            if self.pipeline.call_count == 1:
                return capture.live_capture(**kwargs)
            tshark.wait.assert_called_once()
            self.assertTrue(tshark.stdout.closed)
            ssh.stdout.close.assert_called_once()
            return self.start(**kwargs)

        self.pipeline.side_effect = open_session
        self.sessions = [[FIRST]]
        with patch.object(capture.subprocess, "Popen", side_effect=[ssh, tshark]):
            self.assertEqual(self.invoke("--count", "1"), 0)
        self.assertIn("ssh=255", self.stdout.getvalue())
        self.assertEqual(self.delays(), [5])

    def test_idle_partial_line_can_stop_without_waiting_for_newline(self):
        read, write = os.pipe()
        with os.fdopen(read, "rb") as stream, os.fdopen(write, "wb", buffering=0) as writer:
            writer.write(b"first\nsecond\npartial")
            stopping = False

            def ready(readers, *args):
                nonlocal stopping
                if ready_mock.call_count == 2:
                    stopping = True
                    return [], [], []
                return readers, [], []

            with patch.object(capture.select, "select", side_effect=ready) as ready_mock:
                result = list(capture._interruptible_lines(stream, lambda: stopping))
        self.assertEqual(result, ["first\n", "second\n"])

    def test_child_cleanup_failure_still_reaps_other_child(self):
        ssh, tshark = Mock(), Mock()
        ssh.poll.return_value = None
        tshark.poll.return_value = None
        tshark.terminate.side_effect = OSError("cleanup failed")
        with patch.object(capture.subprocess, "Popen", side_effect=[ssh, tshark]):
            with self.assertRaisesRegex(OSError, "cleanup failed"):
                with capture.live_capture("synthetic", "fake", MAC):
                    raise TransportError("disconnected")
        ssh.wait.assert_called_once()
        tshark.kill.assert_called_once()
        tshark.wait.assert_called_once()
        tshark.stdout.close.assert_called_once()

    def test_large_delays_saturate_without_overflow(self):
        self.sessions = [[], [], [], [FIRST]]
        self.wait.side_effect = lambda delay, state: None
        self.assertEqual(self.invoke("--count", "1", "--retry-initial-delay", "1e308",
                                     "--retry-max-delay", "1.5e308"), 0)
        self.assertEqual(self.delays(), [1e308, 1.5e308, 1.5e308])

    def test_fatal_local_startup_after_backoff(self):
        self.sessions = [[FIRST], PermissionError("synthetic launch error")]
        self.assertEqual(self.invoke(), 1)
        self.assertEqual(self.delays(), [5])
        self.assertEqual(self.pipeline.call_count, 2)
        self.assertIn("Reconnection attempts: 1", self.stdout.getvalue())
        self.assertIn("Retryable transport failures: 1", self.stdout.getvalue())
        with collector_lock(self.root), archive_lock(self.root, DAY, blocking=False):
            pass

    def test_split_pipe_reads_preserve_all_lines(self):
        stream = Mock()
        stream.fileno.return_value = 17
        chunks = [b"part", b"ial\nnext\nmo", b"re\n", b""]
        with patch.object(capture.select, "select", return_value=([17], [], [])), \
                patch.object(capture.os, "read", side_effect=chunks):
            lines = list(capture._interruptible_lines(stream, lambda: False))
        self.assertEqual(lines, ["partial\n", "next\n", "more\n"])

    def test_backoff_accounts_for_oversleep(self):
        def delayed(seconds):
            self.advance(seconds + 0.125)

        self.time.sleep.side_effect = delayed
        self.sessions = [[], [FIRST]]
        self.assertEqual(self.invoke("--count", "1", "--retry-initial-delay", "0.25"), 0)
        self.assertIn("Time in backoff: 0.375s", self.stdout.getvalue())

    def test_shutdown_waiting_for_another_process_date_lock(self):
        self.root.mkdir(mode=0o700)
        ctx = multiprocessing.get_context("spawn")
        ready, release = ctx.Event(), ctx.Event()
        child = ctx.Process(target=hold_date, args=(self.root, ready, release))
        child.start()
        try:
            self.assertTrue(ready.wait(5))
            for signum in (signal.SIGINT, signal.SIGTERM):
                def interrupt(seconds):
                    self.send_signal(signum)
                    with self.assertRaises(LockBusy), collector_lock(self.root):
                        pass

                self.sessions = [[FIRST]]
                with patch("uci_monitor.storage.time") as timer:
                    timer.sleep.side_effect = interrupt
                    self.assertEqual(self.invoke(), 0)
                    timer.sleep.assert_called_once()
                self.assertTrue(child.is_alive())
                with collector_lock(self.root):
                    pass
                self.assertFalse(list(self.root.glob("*.jsonl")))
                self.assertIn("pending record not archived", self.stdout.getvalue())
                self.wait.assert_not_called()
        finally:
            release.set()
            child.join(2)
            if child.is_alive():
                child.kill()
                child.join(2)

    def test_busy_date_retry_writes_once_after_release(self):
        self.root.mkdir(mode=0o700)
        with ExitStack() as holder, patch("uci_monitor.storage.time") as timer:
            holder.enter_context(archive_lock(self.root, DAY))
            timer.sleep.side_effect = lambda seconds: holder.close()
            self.sessions = [[FIRST]]
            self.assertEqual(self.invoke("--count", "1"), 0)
            timer.sleep.assert_called_once()
        self.assertEqual(len(self.records()), 1)

    def test_bounded_kill_escalation(self):
        child = Mock()
        child.poll.return_value = None
        child.wait.side_effect = [subprocess.TimeoutExpired("child", 2), -9]
        capture.stop_process(child, timeout=2)
        child.kill.assert_called_once()
        self.assertEqual(child.wait.call_args_list, [call(timeout=2)] * 2)

    def test_kill_failure_still_waits_and_is_fatal(self):
        child = Mock()
        child.poll.return_value = None
        child.wait.side_effect = [subprocess.TimeoutExpired("child", 1), 0]
        child.kill.side_effect = PermissionError("kill denied")
        with self.assertRaises(PermissionError):
            capture.stop_process(child, timeout=1)
        self.assertEqual(child.wait.call_args_list, [call(timeout=1)] * 2)

    def test_terminate_error_and_final_timeout_report_unreaped_child(self):
        child = Mock(pid=123)
        child.poll.return_value = None
        child.terminate.side_effect = OSError()
        child.kill.side_effect = PermissionError()
        child.wait.side_effect = subprocess.TimeoutExpired("child", 1)
        with self.assertRaisesRegex(capture.CaptureError, "123.*reaped.*kill failed"):
            capture.stop_process(child, timeout=1)
        child.wait.assert_called_once_with(timeout=1)

    def test_final_timeout_overrides_eof_and_cleans_both_children(self):
        ssh, tshark = Mock(), Mock(pid=456)
        ssh.poll.return_value = tshark.poll.return_value = None
        tshark.wait.side_effect = subprocess.TimeoutExpired("child", 5)
        self.pipeline.side_effect = capture.live_capture
        with patch.object(capture.subprocess, "Popen", side_effect=[ssh, tshark]), \
                patch.object(capture, "_interruptible_lines", return_value=iter(())):
            self.assertEqual(self.invoke(), 1)
        self.assertIn("456 could not be confirmed reaped", self.stderr.getvalue())
        self.assertEqual(tshark.wait.call_args_list, [call(timeout=5)] * 2)
        ssh.wait.assert_called_once_with(timeout=5)
        for child in (ssh, tshark):
            child.stdout.close.assert_called_once()
        self.wait.assert_not_called()

    def test_incomplete_frame_and_partial_utf8_at_eof(self):
        for tail in (b"unfinished", b"partial-\xe2\x82"):
            ssh, tshark = Mock(), Mock()
            ssh.poll.return_value = 255
            tshark.poll.return_value = 2
            self.pipeline.side_effect = capture.live_capture
            chunks = [FIRST.encode(), tail, b""]
            with patch.object(capture.subprocess, "Popen", side_effect=[ssh, tshark]), \
                    patch.object(capture.select, "select", return_value=([1], [], [])), \
                    patch.object(capture.os, "read", side_effect=chunks), \
                    patch.object(cli, "decode_capture_line", wraps=cli.decode_capture_line) as decode:
                self.assertEqual(self.invoke("--no-reconnect", "--no-archive"), 1)
                decode.assert_called_once_with(FIRST, TEST_KEY)
            self.assertIn("ssh=255, tshark=2", self.stdout.getvalue())
            self.assertIn("Failed:               0", self.stdout.getvalue())
            self.assertNotIn(tail[:5].decode(), self.stdout.getvalue() + self.stderr.getvalue())

    def test_local_children_shutdown_with_buffered_partial_utf8(self):
        # Each synthetic child also exits independently if pipe handling regresses.
        idle = [sys.executable, "-c", "import time; time.sleep(5)"]
        producer = [sys.executable, "-c",
                    "import os,time; os.write(1,b'ready\\npartial\\xe2'); time.sleep(5)"]
        children = []
        launch = subprocess.Popen

        def start(*args, **kwargs):
            child = launch(*args, **kwargs)
            children.append(child)
            return child

        def deadline(signum, frame):
            self.fail("Synthetic pipeline did not shut down within four seconds")

        state = cli.CollectorState()
        previous = signal.signal(signal.SIGALRM, deadline)
        signal.alarm(4)
        try:
            with patch.object(capture, "build_ssh_command", return_value=idle), \
                    patch.object(capture, "build_tshark_command", return_value=producer), \
                    patch.object(capture.subprocess, "Popen", side_effect=start):
                with capture.live_capture("fake", "fake", MAC, stop_requested=state.stopping) as lines:
                    self.assertEqual(next(lines), "ready\n")
                    state.request_shutdown(signal.SIGTERM, None)
                    self.assertEqual(list(lines), [])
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

    def test_sub_resolution_delay_yields_to_scheduler(self):
        self.clock = 1e6
        self.sessions = [[], [FIRST]]
        self.assertEqual(self.invoke("--count", "1", "--retry-initial-delay", "1e-30"), 0)
        self.assertAlmostEqual(self.time.sleep.call_args.args[0], 0.001)
        self.assertIn("Interface:", self.stdout.getvalue())
        self.assertIn("Port:", self.stdout.getvalue())
        self.assertNotIn(MAC, self.stdout.getvalue())
