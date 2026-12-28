"""Isolated macOS/Linux supervision probes. No historical execution path."""

import os
import select
import signal
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

from tests_analysis.supervision_3d import GRACE, _confirm_exit, _stop, exercise


# Fresh interpreters, each with its own fallback deadline. The descendant
# outlives its TERM-sensitive parent until the supervisor sweeps the group.
SILENT = """
import os, signal
signal.alarm(6)
signal.signal(signal.SIGTERM, signal.SIG_IGN)
os.write(1, b'R')
os.close(1)
signal.pause()
"""
PARENT = """
import os, signal, subprocess, sys
signal.alarm(6)
signal.signal(signal.SIGTERM, signal.SIG_DFL)
child = subprocess.Popen([sys.executable, '-I', '-S', '-B', '-c', sys.argv[1]])
os.close(1)
signal.pause()
"""


class ClosedOutput(unittest.TestCase):
    def emergency_cleanup(self, leader):
        # Independent of _stop. Never send a signal once the PID is released.
        try:
            if leader.returncode is None:
                try:
                    os.killpg(leader.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                finally:
                    leader.wait(timeout=2)
        finally:
            leader.stdout.close()

    def ready(self, descendant=False):
        script = [PARENT, SILENT] if descendant else [SILENT]
        leader = subprocess.Popen([sys.executable, "-I", "-S", "-B", "-c", *script],
                                  start_new_session=True, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.addCleanup(self.emergency_cleanup, leader)
        for expected in (b"R", b""):
            self.assertTrue(select.select([leader.stdout], [], [], 2)[0])
            self.assertEqual(os.read(leader.stdout.fileno(), 1), expected)
        self.assertEqual(os.getpgid(leader.pid), leader.pid)
        return leader

    def assert_gone(self, leader, code):
        self.assertEqual(leader.returncode, code)
        with self.assertRaises(ProcessLookupError):
            os.killpg(leader.pid, 0)

    def test_resistant_leader_after_eof(self):
        leader = self.ready()
        started, escalated = _stop(leader)
        self.assertTrue(escalated)
        self.assertGreaterEqual(time.monotonic() - started, GRACE)
        self.assert_gone(leader, -signal.SIGKILL)

    def test_resistant_descendant_after_eof_and_parent_exit(self):
        leader = self.ready(descendant=True)
        _, escalated = _stop(leader)
        self.assertTrue(escalated)
        self.assert_gone(leader, -signal.SIGTERM)

    def test_term_failure_still_sweeps_and_propagates(self):
        leader = self.ready()
        send = os.killpg

        def fail_term(group, sig):
            self.assertEqual(group, leader.pid)
            if sig == signal.SIGTERM:
                raise PermissionError("injected TERM failure")
            return send(group, sig)

        with patch.object(os, "killpg", fail_term), self.assertRaisesRegex(PermissionError, "TERM failure"):
            _stop(leader)
        self.assert_gone(leader, -signal.SIGKILL)

    def test_grace_timeout_still_reaps_and_disallows_resignal(self):
        leader = self.ready()
        with patch("tests_analysis.supervision_3d.time", wraps=time) as clock:
            clock.sleep.side_effect = TimeoutError("injected grace timeout")
            with self.assertRaisesRegex(TimeoutError, "grace timeout"):
                _stop(leader)
        self.assert_gone(leader, -signal.SIGKILL)
        with patch.object(os, "killpg") as send, self.assertRaisesRegex(RuntimeError, "Unsafe"):
            _stop(leader)
        send.assert_not_called()


class Supervision(unittest.TestCase):
    def test_completed_job_and_per_file_boundary(self):
        result = exercise("normal")
        self.assertEqual((result.reason, result.workers), ("complete", 3))
        self.assertGreater(result.sampled_bytes, 1024)

    def test_sampled_limits_stop_the_tree_and_leave_other_session_running(self):
        # A separate synthetic session is the only unrelated process we inspect.
        with subprocess.Popen([sys.executable, "-I", "-B", "-S", "-c",
                               "import signal, sys; signal.alarm(15); sys.stdin.buffer.read(1)"], start_new_session=True,
                              stdin=subprocess.PIPE) as bystander:
            try:
                for scenario in ("wall", "rss", "storage", "silent", "stubborn"):
                    with self.subTest(scenario=scenario):
                        result = exercise(scenario)
                        reason = {"silent": "lost sampling", "stubborn": "wall"}.get(scenario, scenario)
                        self.assertEqual((result.reason, result.workers), (reason, 3))
                        self.assertGreater(result.stop_seconds, 0)
                        if scenario in ("rss", "storage"):
                            self.assertGreater(result.over_bytes, 0)
                        if scenario == "stubborn":
                            self.assertTrue(result.escalated)
                        self.assertIsNone(bystander.poll())
            finally:
                bystander.stdin.close()
                bystander.wait(timeout=3)
        self.assertEqual(bystander.returncode, 0)

    def test_descendant_failure_is_not_completion(self):
        self.assertEqual(exercise("failed").reason, "worker failure")

    def test_cleanup_uncertainty_prevents_success(self):
        with patch("tests_analysis.supervision_3d._present", return_value=True), \
                patch("tests_analysis.supervision_3d.time.monotonic", side_effect=[0, 3]), \
                self.assertRaisesRegex(RuntimeError, "cleanup uncertain"):
            _confirm_exit(999)

    def test_persistent_permission_denial_cannot_confirm_exit(self):
        with patch.object(os, "killpg", side_effect=PermissionError), \
                patch("tests_analysis.supervision_3d.time.monotonic", side_effect=[0, 3]), \
                self.assertRaisesRegex(RuntimeError, "cleanup uncertain"):
            _confirm_exit(999)

    def test_reject_unknown_job_before_launch(self):
        with self.assertRaises(ValueError):
            exercise("other")
