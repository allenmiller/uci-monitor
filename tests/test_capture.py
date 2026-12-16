
"""Unit tests for the live Inform capture module."""

import shlex
import subprocess
import unittest
from unittest.mock import Mock, patch

from uci_monitor.capture import (
    CaptureError,
    build_ssh_command,
    build_tshark_command,
    stop_process,
    live_capture,
)


class TestSSHCommand(unittest.TestCase):

    def test_default_command(self):
        command = build_ssh_command(
            gateway="test-gateway",
            interface="eth4",
            mac="02:00:00:00:00:01",
        )

        self.assertEqual(command[0], "ssh")
        self.assertIn("-T", command)
        self.assertIn("BatchMode=yes", command)
        self.assertIn("root@test-gateway", command)

        remote = shlex.split(command[-1])

        self.assertEqual(remote, [
            "tcpdump",
            "-ni", "eth4",
            "-s", "0",
            "-U",
            "-w", "-",
            "ether host 02:00:00:00:00:01 and tcp port 8080",
        ])

    def test_custom_parameters(self):
        command = build_ssh_command(
            gateway="another-gateway",
            interface="eth2",
            mac="02:00:00:00:00:02",
            port=8081,
            user="monitor",
        )

        self.assertIn("monitor@another-gateway", command)

        remote = shlex.split(command[-1])

        self.assertIn("eth2", remote)
        self.assertEqual(
            remote[-1],
            "ether host 02:00:00:00:00:02 and tcp port 8081",
        )


class TestTsharkCommand(unittest.TestCase):

    def test_default_command(self):
        command = build_tshark_command()

        self.assertEqual(command[0], "tshark")
        self.assertIn("-l", command)
        self.assertIn("-n", command)
        self.assertIn("tcp.port==8080,http", command)

        fields = [
            command[index + 1]
            for index, value in enumerate(command)
            if value == "-e"
        ]

        self.assertEqual(fields, [
            "frame.number",
            "frame.time_epoch",
            "tcp.stream",
            "http.file_data",
        ])

    def test_custom_port(self):
        command = build_tshark_command(port=8081)

        self.assertIn("tcp.port==8081,http", command)


class TestStopProcess(unittest.TestCase):

    def test_no_process(self):
        stop_process(None)

    def test_already_exited(self):
        process = Mock()
        process.poll.return_value = 0

        stop_process(process)

        process.terminate.assert_not_called()
        process.kill.assert_not_called()

    def test_graceful_termination(self):
        process = Mock()
        process.poll.return_value = None

        stop_process(process)

        process.terminate.assert_called_once()
        process.wait.assert_called_once_with(timeout=5)
        process.kill.assert_not_called()

    def test_forced_termination(self):
        process = Mock()
        process.poll.return_value = None

        process.wait.side_effect = [
            subprocess.TimeoutExpired("test", 5),
            0,
        ]

        stop_process(process)

        process.terminate.assert_called_once()
        process.kill.assert_called_once()
        self.assertEqual(process.wait.call_count, 2)


class TestLiveCapture(unittest.TestCase):

    def make_processes(self, lines):
        ssh = Mock()
        ssh.poll.return_value = None

        tshark = Mock()
        tshark.poll.return_value = None

        tshark.stdout = Mock()
        tshark.stdout.__iter__ = Mock(
            return_value=iter(lines)
        )

        return ssh, tshark

    @patch("uci_monitor.capture.subprocess.Popen")
    def test_normal_context_exit(self, popen):
        ssh, tshark = self.make_processes([
            "1\t1234567890\t0\tabcd\n",
            "2\t1234567912\t1\tef01\n",
        ])

        popen.side_effect = [ssh, tshark]

        with live_capture(
            "test-gateway",
            "eth4",
            "02:00:00:00:00:01",
        ) as lines:
            self.assertEqual(
                next(lines),
                "1\t1234567890\t0\tabcd\n",
            )

        ssh.terminate.assert_called_once()
        tshark.terminate.assert_called_once()
        tshark.stdout.close.assert_called_once()

    @patch("uci_monitor.capture.subprocess.Popen")
    def test_unexpected_end_of_stream(self, popen):
        ssh, tshark = self.make_processes([])

        popen.side_effect = [ssh, tshark]

        with self.assertRaises(CaptureError):
            with live_capture(
                "test-gateway",
                "eth4",
                "02:00:00:00:00:01",
            ) as lines:
                next(lines)

        ssh.terminate.assert_called_once()
        tshark.terminate.assert_called_once()

    @patch("uci_monitor.capture.subprocess.Popen")
    def test_keyboard_interrupt(self, popen):
        ssh, tshark = self.make_processes([])

        popen.side_effect = [ssh, tshark]

        with self.assertRaises(KeyboardInterrupt):
            with live_capture(
                "test-gateway",
                "eth4",
                "02:00:00:00:00:01",
            ):
                raise KeyboardInterrupt

        ssh.terminate.assert_called_once()
        tshark.terminate.assert_called_once()

    @patch("uci_monitor.capture.subprocess.Popen")
    def test_tshark_startup_failure(self, popen):
        ssh = Mock()
        ssh.poll.return_value = None

        popen.side_effect = [
            ssh,
            FileNotFoundError("tshark"),
        ]

        with self.assertRaises(FileNotFoundError):
            with live_capture(
                "test-gateway",
                "eth4",
                "02:00:00:00:00:01",
            ):
                pass

        ssh.terminate.assert_called_once()

    @patch("uci_monitor.capture.subprocess.Popen")
    def test_blank_lines_are_skipped(self, popen):
        ssh, tshark = self.make_processes([
            "\n",
            "   \n",
            "1\t1234567890\t0\tabcd\n",
        ])

        popen.side_effect = [ssh, tshark]

        with live_capture(
            "test-gateway",
            "eth4",
            "02:00:00:00:00:01",
        ) as lines:
            self.assertEqual(
                next(lines),
                "1\t1234567890\t0\tabcd\n",
            )


if __name__ == "__main__":
    unittest.main()
