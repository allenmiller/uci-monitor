"""Synthetic standalone tests. No application startup or operational resources."""

import io
import tempfile
import unittest
from dataclasses import FrozenInstanceError
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from uci_monitor.config import (
    ConfigurationError, load_config, resolve_collector_settings as collector,
    resolve_compressor_settings as compressor,
)


class ConfigurationTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.path = self.root / "settings.toml"

    def load(self, text):
        self.path.write_text(text, encoding="utf-8")
        return load_config(self.path)

    def reject(self, *documents):
        for text in documents:
            with self.subTest(text=text), self.assertRaises(ConfigurationError):
                self.load(text)

    def test_example(self):
        example = Path(__file__).absolute().parents[1] / "uci-monitor.example.toml"
        config = load_config(example)
        self.assertEqual(len(config), 16)
        c = collector(config)
        self.assertEqual(c.gateway, "gateway.example.invalid")
        self.assertEqual(c.interface, "eth0")
        self.assertEqual(c.mac, "02:00:00:00:00:01")
        self.assertEqual(c.key_file, example.parent / "secrets/inform.key")
        self.assertEqual(c.archive_dir, example.parent / "data/telemetry")
        self.assertEqual(c.archive_dir, compressor(config).archive_dir)
        self.assertEqual(c, collector(cli={
            "gateway": c.gateway, "interface": c.interface, "mac": c.mac,
            "key_file": c.key_file, "archive_dir": c.archive_dir,
        }))
        self.assertEqual(compressor(config), compressor(cli={"archive_dir": c.archive_dir}))

    def test_empty_and_omitted(self):
        c = collector(self.load(""))
        self.assertEqual(c, collector())
        self.assertFalse(c.no_archive or c.no_fsync or c.no_reconnect)
        self.assertEqual((c.count, c.max_retries), (0, 0))
        self.assertEqual(c.archive_dir, Path("data/telemetry"))
        self.assertEqual(c.key_file, Path("secrets/uci_authkey"))
        self.assertEqual((c.retry_initial_delay, c.retry_max_delay, c.retry_reset_after),
                         (5, 60, 300))
        self.assertEqual((c.capture_idle_timeout, c.accepted_record_timeout), (120, 300))
        self.assertIsInstance(c.gap_threshold, Decimal)
        self.assertEqual(c.gap_threshold, 60)

    def test_immutable(self):
        config = self.load('archive.directory = "private"')
        with self.assertRaises(TypeError):
            config["level"] = 0
        with self.assertRaises(FrozenInstanceError):
            collector(config).no_fsync = True
        with self.assertRaises(FrozenInstanceError):
            compressor(config).remove_original = True

    def test_missing_unreadable_and_invalid_utf8(self):
        with self.assertRaises(ConfigurationError):
            load_config(self.path)
        with patch.object(Path, "open", side_effect=PermissionError("private")):
            with self.assertRaises(ConfigurationError) as error:
                load_config(self.path)
            self.assertNotIn("private", str(error.exception))
        self.path.write_bytes(b"\xff")
        with self.assertRaises(ConfigurationError):
            load_config(self.path)

    def test_malformed_and_duplicate(self):
        self.reject("[capture", "capture.port=1\ncapture.port=2", "[archive]\n[archive]")

    def test_structure(self):
        self.reject("port=1", "[capture.extra]", "capture=1", "[[capture]]",
                    "capture.mac=[]", "compression.level.x=2", "capture.port=2020-01-01",
                    "[unknown]", "[retention]", "compression.unknown=true")

    def test_forbidden_controls(self):
        self.reject('authentication.key="example"', 'capture.password="test"',
                    "capture.count=1", "archive.no_archive=true", "archive.no_fsync=true",
                    "reconnect.no_reconnect=true", "compression.date=2026-01-01",
                    "compression.dry_run=true", "compression.remove_original=true",
                    "compression.verbose=true", "compression.keep_original=false")

    def test_redacted_diagnostics(self):
        for doc in ('authentication.PRIVATE="PRIVATE"', '[PRIVATE]',
                    'capture.mac="PRIVATE"', 'capture.port="PRIVATE"',
                    'capture.gateway="PRIVATE', 'archive.directory=["PRIVATE"]'):
            with self.assertRaises(ConfigurationError) as caught:
                self.load(doc)
            self.assertNotIn("PRIVATE", str(caught.exception))
            self.assertNotIn(str(self.root), str(caught.exception))
        settings = collector(self.load('capture.gateway="PRIVATE"'))
        self.assertNotIn("PRIVATE", repr(settings))

    def test_capture_strings(self):
        self.reject('capture.mac="11:22"', 'capture.mac="zz:aa:bb:cc:dd:ee"',
                    'capture.gateway="host name"', 'capture.interface=""',
                    'capture.user="user@host"', 'capture.interface="bad\\nname"',
                    'capture.user=" "', 'capture.gateway=1')
        for mac in ("02:AA:BB:CC:DD:EE", "02:aa:bb:cc:dd:ee"):
            self.assertEqual(collector(self.load(f'capture.mac="{mac}"')).mac, mac)

    def test_integers(self):
        for key in ("capture.port", "reconnect.max_retries", "compression.level"):
            self.reject(*(f"{key}={v}" for v in ("true", "false", "1.0", '"1"', "-1")))
        self.reject("capture.port=0", "capture.port=65536", "compression.level=10")
        for port in (1, 65535):
            self.assertEqual(collector(self.load(f"capture.port={port}")).port, port)
        for level in (0, 9):
            config = self.load(f"compression.level={level}")
            self.assertEqual(compressor(config, {"archive_dir": "here"}).level, level)

    def test_invalid_timing(self):
        for key in ("reconnect.initial_delay_seconds", "reconnect.max_delay_seconds",
                    "reconnect.reset_after_seconds", "watchdog.capture_idle_seconds",
                    "watchdog.accepted_record_seconds", "observation.gap_threshold_seconds",
                    "compression.grace_hours"):
            self.reject(*(f"{key}={v}" for v in
                          ("true", '"5"', "-1e-999", "nan", "inf", "-inf", "[]")))
            if key.startswith("reconnect"):
                self.reject(f"{key}=0", f"{key}=1e-999")
            if not key.startswith("observation"):
                self.reject(f"{key}=1e999")

    def test_unsupported_numeric_literals(self):
        self.reject("observation.gap_threshold_seconds=1e99999999999999999999999",
                    "watchdog.capture_idle_seconds=" + "9" * 5000)

    def test_watchdog_underflow_and_independence(self):
        for literal, expected in (("1e-999", 1e-9), ("1e-10", 1e-9), ("1e-9", 1e-9),
                                  ("0.125", 0.125), ("0", 0)):
            for key, dest in (("capture_idle_seconds", "capture_idle_timeout"),
                              ("accepted_record_seconds", "accepted_record_timeout")):
                c = collector(self.load(f"watchdog.{key}={literal}"))
                self.assertEqual(getattr(c, dest), expected)
        c = collector(self.load("[watchdog]\ncapture_idle_seconds=20\naccepted_record_seconds=1"))
        self.assertGreater(c.capture_idle_timeout, c.accepted_record_timeout)

    def test_gap_exact_decimal(self):
        for literal in ("60.000000000000000001", "1e-9", "1e-999", "0", "1e999",
                        "0.123456789012345678901234567890123456"):
            c = collector(self.load(f"observation.gap_threshold_seconds={literal}"))
            self.assertIsInstance(c.gap_threshold, Decimal)
            self.assertEqual(c.gap_threshold, Decimal(literal))
        with self.assertRaises(ConfigurationError):
            collector(cli={"gap_threshold": 0.1})

    def test_grace_duration_range(self):
        self.reject("compression.grace_hours=1e308", "compression.grace_hours=24000000000",
                    "compression.grace_hours=1e-999")
        for hours in (0, 1.5, 23999999999):
            config = self.load(f"compression.grace_hours={hours}")
            self.assertEqual(compressor(config, {"archive_dir": "x"}).grace_hours, hours)

    def test_explicit_defaults_and_zero_override(self):
        config = self.load("""
capture.port=9090
reconnect.max_retries=2
watchdog.capture_idle_seconds=12
observation.gap_threshold_seconds=12.5
compression.level=9
archive.directory="test"
""")
        self.assertEqual(collector(config).max_retries, 2)
        c = collector(config, {"port": 8080, "max_retries": 0, "capture_idle_timeout": 0,
                               "gap_threshold": Decimal(60)})
        self.assertEqual((c.port, c.max_retries, c.capture_idle_timeout, c.gap_threshold),
                         (8080, 0, 0, 60))
        self.assertEqual(compressor(config, {"level": 6}).level, 6)
        self.assertEqual(compressor(config).level, 9)

    def test_cross_setting_after_merge(self):
        config = self.load("""
[reconnect]
initial_delay_seconds=30.5
max_delay_seconds=10
reset_after_seconds=3.25
""")
        with self.assertRaises(ConfigurationError):
            collector(config)
        c = collector(config, {"retry_max_delay": 30.5})
        self.assertEqual((c.retry_initial_delay, c.retry_reset_after), (30.5, 3.25))
        with self.assertRaises(ConfigurationError):
            collector(self.load("reconnect.max_delay_seconds=15"), {"retry_initial_delay": 16})
        compressor(config, {"archive_dir": "test"})

    def test_invalid_scalar_cannot_be_overridden(self):
        with self.assertRaises(ConfigurationError):
            collector(self.load("capture.port=0"), {"port": 8080})
        with self.assertRaises(ConfigurationError):
            compressor(self.load("capture.port=0"), {"archive_dir": "x"})

    def test_compressor_requires_explicit_directory(self):
        for config in (None, self.load(""), self.load("compression.level=5")):
            with self.assertRaises(ConfigurationError):
                compressor(config)
        c = compressor(cli={"archive_dir": Path("private")})
        self.assertFalse(c.remove_original or c.dry_run or c.verbose)
        self.assertEqual((c.date, c.level, c.grace_hours), (None, 6, 24))

    def test_cli_controls(self):
        c = collector(cli={"count": 1, "no_archive": True, "no_fsync": True,
                           "no_reconnect": True})
        self.assertEqual(c.count, 1)
        self.assertTrue(c.no_archive and c.no_fsync and c.no_reconnect)
        d = date(2026, 1, 1)
        z = compressor(cli={"archive_dir": "x", "date": d, "dry_run": True,
                            "remove_original": True, "verbose": True})
        self.assertEqual(z.date, d)
        self.assertTrue(z.dry_run and z.remove_original and z.verbose)

    def test_invalid_override_mapping_cannot_bypass_schema(self):
        for config in ({"port": -1}, {"mac": "bad"}, {"archive_dir": Path("relative")},
                       {"level": 10}, {"no_archive": True}, {"remove_original": True}):
            with self.assertRaises(ConfigurationError):
                collector(config)
            with self.assertRaises(ConfigurationError):
                compressor(config, {"archive_dir": "x"})

    def test_invalid_cli_overrides(self):
        for overrides in ({"count": -1}, {"port": True}, {"retry_max_delay": float("inf")},
                          {"no_archive": 1}, {"capture_idle_timeout": Decimal("-1e-999")},
                          {"unknown": 1}, {"level": 2}):
            with self.assertRaises(ConfigurationError):
                collector(cli=overrides)
        for overrides in ({"archive_dir": ""}, {"date": "2026-01-01"}, {"level": True},
                          {"remove_original": 1}, {"grace_hours": float("nan")}):
            with self.assertRaises(ConfigurationError):
                compressor(cli={"archive_dir": "x", **overrides})

    def test_path_validation(self):
        for name in ("archive.directory", "authentication.key_file"):
            self.reject(*(f"{name}={v}" for v in ('""', '"a\\u0000b"', '1', 'true')))

    def test_relative_selection_and_lexical_paths(self):
        self.path.write_text('archive.directory="link/../out"\nauthentication.key_file="~/${KEY}"')
        with patch.object(Path, "cwd", return_value=self.root):
            config = load_config(Path("settings.toml"))
        self.assertEqual(collector(config).archive_dir, self.root / "link/../out")
        self.assertEqual(collector(config).key_file, self.root / "~/${KEY}")
        self.assertEqual(compressor(config).archive_dir, self.root / "link/../out")
        self.assertEqual(compressor(config, {"archive_dir": "relative"}).archive_dir, Path("relative"))
        self.assertEqual(collector(config, {"key_file": Path("key")}).key_file, Path("key"))

    def test_absolute_paths_and_symlink_selection(self):
        target = self.root / "target"
        target.mkdir()
        actual = target / "real.toml"
        actual.write_text('archive.directory="/fictional/store"\nauthentication.key_file="link/key"')
        self.path.symlink_to(actual)
        with patch.object(Path, "resolve", side_effect=AssertionError):
            c = collector(load_config(self.path))
        self.assertEqual(c.archive_dir, Path("/fictional/store"))
        self.assertEqual(c.key_file, self.root / "link/key")

    def test_no_operational_access(self):
        self.path.write_text('archive.directory="unused"\nauthentication.key_file="missing"')
        with patch("io.open", wraps=io.open) as opened, \
             patch("builtins.open", side_effect=AssertionError), \
             patch("os.open", side_effect=AssertionError), \
             patch("os.mkdir", side_effect=AssertionError), \
             patch("fcntl.flock", side_effect=AssertionError), \
             patch("subprocess.Popen", side_effect=AssertionError), \
             patch("socket.socket", side_effect=AssertionError):
            config = load_config(self.path)
            collector(config)
            compressor(config)
            self.assertEqual(opened.call_count, 1)
            self.assertEqual(opened.call_args.args[0], self.path)
        self.assertEqual(list(self.root.iterdir()), [self.path])
