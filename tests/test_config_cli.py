"""CLI integration with synthetic settings and isolated local executables."""

import gzip
import io
import json
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import collect_inform as collect
import compress_archives as compress
from tests.test_decoder import TEST_DOCUMENT, TEST_KEY, make_frame
from uci_monitor import capture, compression
from uci_monitor.config import CollectorSettings, CompressorSettings

ROOT = Path(__file__).absolute().parents[1]
PROGRAMS = (collect, compress)


class SettingsCLI(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.file = self.root / "site file.toml"
        self.selection = ["--config", str(self.file)]
        self.file.write_text('archive.directory="archive"\n')

    def invalid(self, program, args):
        errors = io.StringIO()
        with redirect_stderr(errors), self.assertRaises(SystemExit) as caught:
            program.parse_args(args)
        self.assertEqual(caught.exception.code, 2)
        self.assertNotIn("PRIVATE", errors.getvalue())
        self.assertNotIn(str(self.root), errors.getvalue())

    def test_no_implicit_loading(self):
        with patch("uci_monitor.cli.load_config", side_effect=AssertionError):
            self.assertEqual(collect.parse_args([]), CollectorSettings())
            self.assertEqual(compress.parse_args(["--archive-dir", "rel"]),
                             CompressorSettings(Path("rel")))
            self.invalid(compress, [])

    def test_both_forms_and_programs(self):
        for program in PROGRAMS:
            for args in (self.selection, [f"--config={self.file}"]):
                self.assertEqual(program.parse_args(args).archive_dir, self.root / "archive")

    def test_help_without_file_access(self):
        with patch("uci_monitor.cli.load_config", side_effect=AssertionError):
            for program in PROGRAMS:
                for args in (["--config", "missing", "--help"], ["-h", "--config=missing"]):
                    output = io.StringIO()
                    with redirect_stdout(output), self.assertRaises(SystemExit) as caught:
                        program.parse_args(args)
                    self.assertEqual(caught.exception.code, 0)
                    self.assertIn("--config", output.getvalue())

    def test_repeated_missing_and_end_of_options(self):
        with patch("uci_monitor.cli.load_config", side_effect=AssertionError):
            for program in PROGRAMS:
                for args in (["--config"], ["--config="], ["--config", ""],
                             ["--config", "--archive-dir", "x"], ["--config", "--"],
                             ["--", *self.selection], [*self.selection, "--config=x"],
                             ["--archive-dir", "x", "--", "--config=PRIVATE"],
                             [*self.selection, *self.selection], ["--conf=PRIVATE"]):
                    with self.subTest(program=program.__name__, args=args):
                        self.invalid(program, args)

    def test_abbreviations(self):
        args = collect.parse_args(["--co=4", *self.selection, "--interf", "en0",
                                   "--retry-ini", ".1", "--no-arc"])
        self.assertEqual((args.count, args.interface, args.retry_initial_delay), (4, "en0", .1))
        self.assertTrue(args.no_archive)
        for option in ("--c", "--co", "--cou", "--coun", "--count"):
            with self.subTest(option=option):
                self.assertEqual(collect.parse_args([option, "2"]).count, 2)
                self.assertEqual(collect.parse_args([f"{option}=3", *self.selection]).count, 3)
        self.assertEqual(collect.parse_args(["--ca", "8"]).capture_idle_timeout, 8)
        for option in ("--con", "--conf", "--confi"):
            self.invalid(collect, [option, str(self.file)])
            self.invalid(collect, [f"{option}={self.file}"])
        self.invalid(compress, [*self.selection, "--remove"])
        self.invalid(compress, ["--archive-d", "x"])

    def test_collector_precedence_and_explicit_zero(self):
        self.file.write_text("""
capture.port=8081
reconnect.initial_delay_seconds=12
reconnect.max_retries=5
watchdog.capture_idle_seconds=8
observation.gap_threshold_seconds=0.000000000000000001
""")
        c = collect.parse_args(["--retry-initial-delay", "5", *self.selection,
                                "--port", "8080", "--max-retries", "0",
                                "--capture-idle-timeout", "0"])
        self.assertEqual((c.retry_initial_delay, c.port, c.max_retries, c.capture_idle_timeout),
                         (5, 8080, 0, 0))
        self.assertEqual(c.gap_threshold, Decimal("1e-18"))
        self.assertEqual(c.archive_dir, Path("data/telemetry"))
        self.assertEqual(c.key_file, Path("secrets/uci_authkey"))
        self.invalid(compress, self.selection)

    def test_compressor_precedence_and_retention(self):
        self.file.write_text('archive.directory="store"\ncompression.level=8\ncompression.grace_hours=2')
        z = compress.parse_args(self.selection)
        self.assertEqual((z.level, z.grace_hours), (8, 2))
        z = compress.parse_args([*self.selection, "--level", "6", "--grace-hours", "0",
                                 "--archive-dir", "relative"])
        self.assertEqual((z.level, z.grace_hours, z.archive_dir), (6, 0, Path("relative")))
        self.assertFalse(z.remove_original)
        self.file.write_text('archive.directory="store"\ncompression.remove_original=true')
        for program in PROGRAMS:
            self.invalid(program, self.selection)

    def test_merged_constraints(self):
        self.file.write_text("reconnect.initial_delay_seconds=61")
        self.invalid(collect, self.selection)
        self.assertEqual(collect.parse_args([*self.selection, "--retry-max-delay", "61"])
                         .retry_max_delay, 61)
        self.invalid(collect, [*self.selection, "--retry-max-delay", "59"])

    def test_selected_symlink_and_override_paths(self):
        self.file.write_text('authentication.key_file="link/../key"\narchive.directory="relative"')
        directory = self.root / "site"
        directory.mkdir()
        link = directory / "selected"
        link.symlink_to(self.file)
        c = collect.parse_args(["--config", str(link)])
        self.assertEqual(c.key_file, directory / "link/../key")
        self.assertEqual(c.archive_dir, directory / "relative")
        self.assertEqual(compress.parse_args(["--config", str(link)]).archive_dir, c.archive_dir)
        c = collect.parse_args(["--config", str(link), "--key-file", "local/key"])
        self.assertEqual(c.key_file, Path("local/key"))

    def test_invalid_before_operations(self):
        with patch.object(collect, "load_key", side_effect=AssertionError), \
             patch.object(collect, "TelemetryArchive", side_effect=AssertionError), \
             patch.object(compress, "validate_private_directory", side_effect=AssertionError), \
             patch("subprocess.Popen", side_effect=AssertionError), \
             patch("fcntl.flock", side_effect=AssertionError):
            for text in ('archive.directory="PRIVATE', 'capture.port="PRIVATE"',
                         'capture.gateway="-PRIVATE"', 'authentication.PRIVATE="value"', None):
                if text is None:
                    self.file.unlink()
                else:
                    self.file.write_text(text)
                for program in PROGRAMS:
                    errors = io.StringIO()
                    with patch.object(sys, "argv", ["program", *self.selection]), \
                         redirect_stderr(errors), self.assertRaises(SystemExit) as caught:
                        program.main()
                    self.assertEqual(caught.exception.code, 2)
                    self.assertNotIn("PRIVATE", errors.getvalue())
                    self.assertNotIn(str(self.root), errors.getvalue())

    def test_cli_syntax_privacy(self):
        self.invalid(collect, ["--port", "PRIVATE"])
        self.invalid(collect, ["--gap-threshold", "PRIVATE"])
        self.invalid(compress, ["--date", "PRIVATE"])
        self.invalid(compress, ["--PRIVATE"])

    def test_unsafe_command_values_from_either_source(self):
        for name, values in {
            "gateway": ["-PRIVATE", "a@b", "a b", "bad\nname", "$(PRIVATE)", "a;PRIVATE"],
            "user": ["-PRIVATE", "a@b", "a b", "user|PRIVATE", "`PRIVATE`"],
            "interface": ["-PRIVATE", "bad\tname", ""],
            "mac": ["00:00:00:00:00:00 or tcp", "PRIVATE", "00:00:00:00:00"],
        }.items():
            for value in values:
                with self.subTest(name=name, value=value):
                    self.invalid(collect, [f"--{name}={value}"])
                    self.file.write_text(f"capture.{name}={json.dumps(value)}")
                    self.invalid(collect, self.selection)

    def test_ssh_destination_and_remote_quoting(self):
        mac = "02:00:00:AA:bb:01"
        for host in ("edge-1.example.invalid", "my_alias", "2001:db8::1", "fe80::1%en0"):
            for interface in ("br-lan.40", "en0:1", "veth@peer", "test ' ; $() *"):
                self.file.write_text(f'capture.interface={json.dumps(interface)}\n'
                                     f'capture.mac="{mac}"\ncapture.gateway="{host}"')
                c = collect.parse_args(self.selection + ["--user", "test-user"])
                cmd = capture.build_ssh_command(c.gateway, c.interface, c.mac, c.port, c.user)
                self.assertEqual(cmd[-3:-1], ["--", "test-user@" + host])
                self.assertEqual(shlex.split(cmd[-1]), [
                    "tcpdump", "-ni", interface, "-s", "0", "-U", "-w", "-",
                    f"ether host {mac} and tcp port 8080",
                ])

    def test_unsupported_numeric_values(self):
        for flag in ("--retry-initial-delay", "--retry-reset-after", "--retry-max-delay",
                     "--accepted-record-timeout", "--capture-idle-timeout"):
            self.invalid(collect, [flag, "1e999"])
        self.invalid(collect, ["--retry-initial-delay", "1e-999"])
        for v in ("1e308", "1e-999", "1e-30", "-1e-999", "24000000000"):
            self.invalid(compress, [*self.selection, f"--grace-hours={v}"])

    def test_toml_duration_resolution(self):
        for value in ("1e-30", "1e308"):
            self.file.write_text(f'archive.directory="archive"\ncompression.grace_hours={value}')
            self.invalid(compress, [*self.selection, "--grace-hours", "1"])

    def test_configured_accepted_watchdog_boundary(self):
        self.file.write_text("[watchdog]\ncapture_idle_seconds=0\naccepted_record_seconds=0.125")
        c = collect.parse_args(self.selection)
        with patch.object(capture.time, "monotonic_ns", side_effect=[0, 124999999, 125000000]):
            guard = capture.CaptureWatchdog(c.capture_idle_timeout, c.accepted_record_timeout)
            self.assertGreater(guard.check(), 0)
            guard.line_received()
            with self.assertRaises(capture.AcceptedRecordTimeout):
                guard.check()

    def test_watchdog_elapsed_nanoseconds(self):
        c = collect.parse_args(["--capture-idle-timeout", "1e-999",
                                "--accepted-record-timeout", "1e308"])
        with patch.object(capture.time, "monotonic_ns", side_effect=[0, 0, 1]):
            guard = capture.CaptureWatchdog(c.capture_idle_timeout, c.accepted_record_timeout)
            self.assertEqual(guard.check(), 1e-9)
            with self.assertRaises(capture.CaptureInactivityError):
                guard.check()
        with patch.object(capture.time, "monotonic_ns", side_effect=[0, 10**9, 10**317]):
            guard = capture.CaptureWatchdog(0, c.accepted_record_timeout)
            self.assertEqual(guard.check(), .25)
            with self.assertRaises(capture.AcceptedRecordTimeout):
                guard.check()

    def test_extreme_retry_doubling_and_deadline(self):
        maximum = sys.float_info.max
        c = collect.parse_args(["--retry-initial-delay", "8e307", "--retry-max-delay",
                                str(maximum), "--max-retries", "3"])
        state = collect.CollectorState()

        def fail(*args):
            state.sessions += 1
            raise capture.TransportError("synthetic")

        with patch.object(collect, "run_capture_session", side_effect=fail), \
             patch.object(collect, "wait_for_retry") as wait, \
             patch.object(collect, "lifecycle"):
            with self.assertRaises(capture.CaptureError):
                collect.supervise_capture(c, None, None, state)
        self.assertEqual([call.args[0] for call in wait.call_args_list], [8e307, 1.6e308, maximum])
        with patch.object(collect, "time") as clock:
            clock.monotonic.side_effect = [100.0, 100.0, 100.25]
            clock.sleep.side_effect = lambda _: state.request_shutdown(2, None)
            collect.wait_for_retry(maximum, state)
            clock.sleep.assert_called_once_with(.25)
            self.assertEqual(state.backoff_seconds, .25)

    def test_grace_multiplication_and_utc_boundary(self):
        day = date(2020, 1, 1)
        end = datetime(2020, 1, 2, tzinfo=timezone.utc)
        for value in ("23999999999", "0.125"):
            z = compress.parse_args([*self.selection, "--grace-hours", value])
            self.assertEqual(z.grace_hours * 3600, timedelta(hours=z.grace_hours).total_seconds())
            with self.assertRaises(compression.IneligibleDate):
                compression._check_eligibility(day, z.grace_hours, end + timedelta(seconds=449))
            if value == "0.125":
                compression._check_eligibility(day, z.grace_hours, end + timedelta(seconds=450))

    def test_decimal_boundary_at_runtime(self):
        self.file.write_text("observation.gap_threshold_seconds=60.000000000000000001")
        state = collect.CollectorState()
        threshold = collect.parse_args(self.selection).gap_threshold
        with redirect_stdout(io.StringIO()):
            for stamp in ("0", "60.000000000000000001", "120.000000000000000003"):
                state.observe_capture(Decimal(stamp), "session", threshold)
        self.assertEqual(state.intra_gaps, 1)
        self.assertEqual(state.longest_gap, Decimal("60.000000000000000002"))

    def test_isolated_collector_and_compressor(self):
        # The only executables in PATH are these bounded, synthetic stand-ins.
        # No authentication, SSH settings or inherited binary search paths.
        work = self.root / "work"
        work.mkdir()
        binary = self.root / "bin"
        binary.mkdir()
        env = {"PATH": str(binary), "HOME": str(work), "PYTHONUTF8": "1"}
        for name, code in {
            "ssh": "print('fixture')",
            "tshark": """
import sys, time
from pathlib import Path
assert sys.stdin.readline().strip() == 'fixture'
first = not Path('started').exists()
Path('started').touch()
print(Path('first' if first else 'second').read_text(), flush=True)
if first:
    time.sleep(8)
""",
        }.items():
            exe = binary / name
            exe.write_text("#!/bin/sh\nexec " + shlex.join([sys.executable, "-I", "-c", code]) + "\n")
            exe.chmod(0o700)

        (self.root / "key").write_text(TEST_KEY.hex())
        for i, name in enumerate(("first", "second")):
            (work / name).write_text(f"1\t{1577836800 + i * 10}\t0\t{make_frame().hex()}")
        self.file.write_text(f"""
[capture]
gateway = "synthetic.invalid"
mac = "{TEST_DOCUMENT['mac']}"
interface = "synthetic.1"
[authentication]
key_file = "key"
[archive]
directory = "store"
[reconnect]
initial_delay_seconds = 0.01
max_retries = 1
[watchdog]
# Allow for interpreter startup on slower hosts. Idle must fire before
# the accepted-record timer or the first fixture's bounded stall ends.
capture_idle_seconds = 1.5
accepted_record_seconds = 6
[observation]
gap_threshold_seconds = 9.999999999
[compression]
level = 1
grace_hours = 0
""")

        def invoke(script, *args):
            result = subprocess.run(
                [sys.executable, str(ROOT / script), *args], env=env, cwd=work,
                capture_output=True, text=True, timeout=20,
            )
            if result.returncode:
                # Retry exhaustion alone hides which session failures occurred.
                # Include only known numeric counters from synthetic stdout.
                counters = {
                    "Capture sessions attempted", "Retryable transport failures",
                    "Capture inactivity failures", "Accepted-record timeouts",
                    "Reconnection attempts", "Failed", "Records archived",
                }
                details = []
                for line in result.stdout.splitlines():
                    label, _, value = line.partition(":")
                    if label in counters and value.strip().isdecimal():
                        details.append(f"{label}: {value.strip()}")
                self.fail("\n".join([result.stderr, *details]))
            return result.stdout

        relative = "../site file.toml"
        log = invoke("collect_inform.py", "--config", relative, "--c", "2", "--port", "8081")
        for message in ("Capture sessions attempted: 2", "Capture inactivity failures: 1",
                        "Inter-session capture gaps: 1", "Port:      8081", "fsync=True"):
            self.assertIn(message, log)
        self.assertNotIn(TEST_KEY.hex(), log)
        self.assertNotIn("synthetic.invalid", log)
        archive = self.root / "store/inform-2020-01-01.jsonl"
        original = archive.read_bytes()
        rows = [json.loads(line)["capture"] for line in original.splitlines()]
        self.assertEqual([r["timestamp"] for r in rows], ["1577836800", "1577836810"])
        self.assertEqual([r["session_sequence"] for r in rows], [1, 1])
        self.assertEqual(len({r["collector_id"] for r in rows}), 1)
        self.assertEqual(len({r["session_id"] for r in rows}), 2)
        gzip_path = archive.with_suffix(".jsonl.gz")
        args = [f"--config={relative}", "--date", "2020-01-01"]
        preview = invoke("compress_archives.py", *args, "--dry-run", "--remove-original")
        self.assertIn("would_publish=1", preview)
        self.assertFalse(gzip_path.exists())
        self.assertEqual(archive.read_bytes(), original)
        report = invoke("compress_archives.py", *args, "--level", "6", "--verbose")
        self.assertIn("level=6", report)
        self.assertIn("published=1", report)
        self.assertEqual(gzip.decompress(gzip_path.read_bytes()), original)
        self.assertEqual(archive.read_bytes(), original)
