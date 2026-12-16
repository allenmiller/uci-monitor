
"""Unit tests for persistent Inform telemetry storage."""

import json
import stat
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from uci_monitor.storage import (
    StorageError,
    TelemetryArchive,
)


def make_record(timestamp="2026-12-16T02:00:00+00:00"):
    """Construct a synthetic decoded Inform record."""

    epoch = datetime.fromisoformat(timestamp).timestamp()

    return {
        "capture": {
            "frame": 1,
            "timestamp": str(epoch),
            "tcp_stream": 0,
        },
        "header": {
            "mac": "02:00:00:00:00:01",
            "payload_length": 100,
        },
        "document": {
            "model": "UCI",
            "uptime": 1000,
            "ev_log_docsis": "Synthetic event",
        },
    }


class TestTelemetryArchive(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

        self.directory = (
            Path(self.temp.name) / "telemetry"
        )

    def read_records(self, path):
        return [
            json.loads(line)
            for line in path.read_text().splitlines()
        ]

    def test_single_record(self):
        record = make_record()

        with TelemetryArchive(self.directory) as archive:
            path = archive.append(record)

            self.assertEqual(archive.records_written, 1)
            self.assertGreater(archive.bytes_written, 0)

        self.assertEqual(
            path.name,
            "inform-2026-12-16.jsonl",
        )

        self.assertEqual(
            self.read_records(path),
            [record],
        )

    def test_multiple_records(self):
        records = [make_record() for _ in range(5)]

        with TelemetryArchive(self.directory) as archive:
            for record in records:
                path = archive.append(record)

            self.assertEqual(archive.records_written, 5)

        self.assertEqual(
            self.read_records(path),
            records,
        )

    def test_daily_rotation(self):
        first = make_record(
            "2026-12-15T23:59:59+00:00"
        )

        second = make_record(
            "2026-12-16T00:00:01+00:00"
        )

        with TelemetryArchive(self.directory) as archive:
            first_path = archive.append(first)
            second_path = archive.append(second)

        self.assertNotEqual(first_path, second_path)

        self.assertEqual(
            first_path.name,
            "inform-2026-12-15.jsonl",
        )

        self.assertEqual(
            second_path.name,
            "inform-2026-12-16.jsonl",
        )

        self.assertEqual(
            self.read_records(first_path),
            [first],
        )

        self.assertEqual(
            self.read_records(second_path),
            [second],
        )

    def test_append_after_restart(self):
        first = make_record()
        second = make_record()

        second["document"]["uptime"] = 1022

        with TelemetryArchive(self.directory) as archive:
            path = archive.append(first)

        with TelemetryArchive(self.directory) as archive:
            archive.append(second)

        self.assertEqual(
            self.read_records(path),
            [first, second],
        )

    def test_permissions(self):
        with TelemetryArchive(self.directory) as archive:
            path = archive.append(make_record())

        self.assertEqual(
            stat.S_IMODE(self.directory.stat().st_mode),
            0o700,
        )

        self.assertEqual(
            stat.S_IMODE(path.stat().st_mode),
            0o600,
        )

    def test_invalid_record(self):
        with TelemetryArchive(self.directory) as archive:
            with self.assertRaises(StorageError):
                archive.append({})

    def test_partial_record_recovery(self):
        first = make_record()
        second = make_record()

        second["document"]["uptime"] = 1022

        with TelemetryArchive(self.directory) as archive:
            path = archive.append(first)

        with path.open("ab") as file:
            file.write(b'{"capture":{"frame":')

        with TelemetryArchive(self.directory) as archive:
            archive.append(second)

        self.assertEqual(
            self.read_records(path),
            [first, second],
        )

        saved, = self.directory.glob("*.recovery-*.bin")
        self.assertEqual(saved.read_bytes(), b'{"capture":{"frame":')
        self.assertEqual(stat.S_IMODE(saved.stat().st_mode), 0o600)

    def test_compressed_archive_protection(self):
        self.directory.mkdir(mode=0o700)

        compressed = (
            self.directory / "inform-2026-12-16.jsonl.gz"
        )

        compressed.touch()

        with TelemetryArchive(self.directory) as archive:
            path = archive.append(make_record())
            self.assertEqual(path.name, "inform-2026-12-16.late.jsonl")
            self.assertEqual(compressed.read_bytes(), b"")

        self.assertFalse(
            (
                self.directory / "inform-2026-12-16.jsonl"
            ).exists()
        )

    def test_sync_disabled(self):
        record = make_record()

        with TelemetryArchive(
            self.directory,
            sync=False,
        ) as archive:
            path = archive.append(record)

        self.assertEqual(
            self.read_records(path),
            [record],
        )

    def test_unicode_round_trip(self):
        record = make_record()
        record["document"]["description"] = "Test — 25 °C"

        with TelemetryArchive(self.directory) as archive:
            path = archive.append(record)

        self.assertEqual(
            self.read_records(path),
            [record],
        )


if __name__ == "__main__":
    unittest.main()
