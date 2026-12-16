"""Collector lifecycle and recovery using synthetic frames and mocked pipelines."""

import io
import json
import tempfile
import unittest
from contextlib import nullcontext, redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import UUID, uuid4

from cryptography.exceptions import InvalidTag

import collect_inform as collector
import decode_inform
from tests.test_decoder import TEST_DOCUMENT, TEST_KEY, make_frame
from tests.test_storage import make_record
from uci_monitor.decoder import decode_capture_line
from uci_monitor.storage import StorageError, TelemetryArchive


LINE = f"42\t1797294983.950000000\t7\t{make_frame().hex()}\n"
FIELDS = {
    "collector_id": "b121374e-85d8-407c-a2dd-cb9cb1df4153",
    "session_id": "d6ecc8cb-5a73-49cc-8dc9-7fa315dcc892",
    "session_sequence": 1,
}


class TestCaptureSessions(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.args = SimpleNamespace(
            gateway="synthetic", interface="fake", mac=TEST_DOCUMENT["mac"],
            port=8080, user="test", count=0,
        )
        self.out = io.StringIO()
        self.err = io.StringIO()
        self.enterContext(redirect_stdout(self.out))
        self.enterContext(redirect_stderr(self.err))

    def pipeline(self, state, outcomes, archive=None):
        with patch.object(collector, "live_capture", return_value=nullcontext(range(len(outcomes)))), \
                patch.object(collector, "decode_capture_line", side_effect=outcomes), \
                patch.object(collector, "print_record") as report:
            collector.run_capture_session(self.args, TEST_KEY, archive, state)
        return [call.args[0] for call in report.call_args_list]

    def invoke(self):
        args = ["collect_inform.py", "--gateway", "synthetic", "--mac", self.args.mac,
                "--archive-dir", str(self.root), "--count", "2"]
        with patch("sys.argv", args), patch.object(collector, "load_key", return_value=TEST_KEY), \
                patch.object(collector, "live_capture", return_value=nullcontext([LINE] * 2)), \
                patch.object(collector, "uuid4", wraps=uuid4) as generate:
            self.assertEqual(collector.main(), 0)
            self.assertEqual(generate.call_count, 2)
        path, = self.root.glob("*.jsonl")
        return [json.loads(line) for line in path.read_bytes().splitlines()]

    def test_live_ids_startup_and_serialization(self):
        first, second = self.invoke()
        capture = first["capture"]
        for name in ("collector_id", "session_id"):
            value = capture[name]
            self.assertEqual(UUID(value).version, 4)
            self.assertEqual(str(UUID(value)), value)
            self.assertIn(value, self.out.getvalue())
            self.assertEqual(second["capture"][name], value)
        self.assertNotEqual(capture["collector_id"], capture["session_id"])
        self.assertEqual([capture["session_sequence"], second["capture"]["session_sequence"]], [1, 2])
        self.assertNotIn(TEST_DOCUMENT["ev_log_docsis"], self.out.getvalue())
        decoded = decode_capture_line(LINE, TEST_KEY)
        self.assertEqual(first["document"], decoded["document"])
        self.assertEqual(first["header"], decoded["header"])
        for key, value in decoded["capture"].items():
            self.assertEqual(capture[key], value)

    def test_restart_sets_new_ids_and_resets_sequence(self):
        self.invoke()
        first, _, third, _ = self.invoke()
        for name in ("collector_id", "session_id"):
            self.assertNotEqual(first["capture"][name], third["capture"][name])
        self.assertEqual(third["capture"]["session_sequence"], 1)

    def test_two_pipelines_share_only_collector_id(self):
        state = collector.CollectorState()
        first = self.pipeline(state, [make_record(), make_record()])
        second = self.pipeline(state, [make_record()])
        captures = [r["capture"] for r in first + second]
        self.assertEqual({c["collector_id"] for c in captures}, {state.collector_id})
        self.assertNotEqual(captures[0]["session_id"], captures[2]["session_id"])
        self.assertEqual([c["session_sequence"] for c in captures], [1, 2, 1])
        self.assertEqual(state.decoded, 3)

    def test_no_archive_rejections_do_not_consume_numbers(self):
        wrong = make_record()
        wrong["header"]["mac"] = "02:00:00:00:00:02"
        state = collector.CollectorState()
        records = self.pipeline(state, [
            InvalidTag(), make_record(), ValueError("synthetic"), wrong, make_record(),
        ])
        self.assertEqual([r["capture"]["session_sequence"] for r in records], [1, 2])
        self.assertEqual((state.decoded, state.failed), (2, 3))
        self.assertEqual(list(self.root.iterdir()), [])

    def test_failed_append_is_fatal_and_not_counted(self):
        state = collector.CollectorState()
        archive = Mock()
        archive.append.side_effect = [None, StorageError("synthetic failure")]
        with self.assertRaises(StorageError):
            self.pipeline(state, [make_record(), make_record(), make_record()], archive)
        self.assertEqual(state.decoded, 1)
        self.assertEqual([c.args[0]["capture"]["session_sequence"]
                          for c in archive.append.call_args_list], [1, 2])

    def test_summary_failure_does_not_reuse_number(self):
        state = collector.CollectorState()
        archive = Mock()
        with patch.object(collector, "live_capture", return_value=nullcontext([LINE, LINE])), \
                patch.object(collector, "print_record", side_effect=[ValueError("display"), None]):
            collector.run_capture_session(self.args, TEST_KEY, archive, state)
        self.assertEqual([c.args[0]["capture"]["session_sequence"]
                          for c in archive.append.call_args_list], [1, 2])
        self.assertEqual(state.decoded, 2)

    def test_rollover_and_failed_decode_preserve_session(self):
        state = collector.CollectorState()
        with TelemetryArchive(self.root) as writer:
            self.pipeline(state, [
                make_record("2020-01-01T23:59:59+00:00"), InvalidTag(),
                make_record("2020-01-02T00:00:00+00:00"),
            ], writer)
        first, second = [json.loads(p.read_bytes())["capture"]
                         for p in sorted(self.root.glob("*.jsonl"))]
        for name in ("collector_id", "session_id"):
            self.assertEqual(first[name], second[name])
        self.assertEqual((first["session_sequence"], second["session_sequence"]), (1, 2))

    def test_offline_decoder_and_cli_keep_original_shape(self):
        expected = decode_capture_line(LINE, TEST_KEY)
        self.assertEqual(set(expected["capture"]), {"frame", "timestamp", "tcp_stream"})
        args = ["decode_inform.py", "synthetic.pcap", "--output-dir", str(self.root)]
        with patch("sys.argv", args), patch.object(decode_inform, "load_key", return_value=TEST_KEY), \
                patch.object(decode_inform.subprocess, "run", return_value=SimpleNamespace(stdout=LINE)):
            decode_inform.main()
        self.assertEqual(json.loads((self.root / "inform-0007.json").read_bytes()), expected)


class TestSessionRecovery(unittest.TestCase):
    def recover(self, fields, valid):
        item = make_record()
        item["capture"].update(fields)
        raw = json.dumps(item).encode()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "inform-2026-12-16.jsonl"
            path.write_bytes(raw)
            with self.assertLogs(level="WARNING"), TelemetryArchive(root) as writer:
                writer.append(make_record())
            copies = list(root.glob("*.recovery-*.bin"))
            if valid:
                self.assertTrue(path.read_bytes().startswith(raw + b"\n"))
                self.assertEqual(copies, [])
            else:
                saved, = copies
                self.assertEqual(saved.read_bytes(), raw)
                self.assertEqual(json.loads(path.read_bytes()), make_record())

    def test_complete_session_tail(self):
        self.recover(FIELDS, True)

    def test_truncated_session_tail_preserved_after_legacy_record(self):
        item = make_record()
        legacy = json.dumps(item).encode() + b"\n"
        item["capture"].update(FIELDS)
        raw = json.dumps(item).encode()
        tail = raw[:raw.index(b'"session_id"') + 20]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "inform-2026-12-16.jsonl"
            path.write_bytes(legacy + tail)
            with self.assertLogs(level="WARNING"), TelemetryArchive(root) as writer:
                writer.append(item)
            saved, = root.glob("*.recovery-*.bin")
            self.assertEqual(saved.read_bytes(), tail)
            self.assertTrue(path.read_bytes().startswith(legacy))
            self.assertEqual(json.loads(path.read_bytes()[len(legacy):]), item)

    def test_legacy_tail_and_optional_fields(self):
        self.recover({}, True)
        for key, value in FIELDS.items():
            with self.subTest(field=key):
                self.recover({key: value}, True)

    def test_invalid_uuid_tails_preserved(self):
        for name in ("collector_id", "session_id"):
            value = FIELDS[name]
            for bad in (None, 1, True, "bad", value.upper(), value.replace("-", ""),
                        "{" + value + "}", value[:14] + "1" + value[15:],
                        value[:19] + "0" + value[20:]):
                with self.subTest(field=name, value=bad):
                    self.recover({**FIELDS, name: bad}, False)

    def test_invalid_sequence_tails_preserved(self):
        for bad in (True, False, 0, -1, 1.0, "1", None):
            with self.subTest(value=bad):
                self.recover({**FIELDS, "session_sequence": bad}, False)
