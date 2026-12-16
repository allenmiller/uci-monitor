"""Offline analysis regressions. Every input and output lives in a temporary directory."""

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import timezone
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pandas as pd

from analysis import docsis_events as events
from analysis import rf_statistics as rf
from analysis import rf_transitions as transitions
from analysis.archive_reader import ArchiveSnapshot, capture_timestamp


BASE = 1735689600  # 2025-01-01 00:00 UTC
PACIFIC = ZoneInfo("America/Los_Angeles")
T3 = "01-01 00:00:00 T3 timeout"


def channel(freq, power=1, snr=40):
    return dict(freq=freq, state="Locked", ch_id=str(freq), pwr=power, snr=snr)


def record(stamp=BASE, *, downstream=None, upstream=None, log="", **extra):
    doc = dict(time=float(stamp), ev_log_docsis=log, ds_table=downstream or [],
               us_table=[channel(f, upstream) for f in transitions.US_FREQS]
               if upstream is not None else [])
    doc.update(extra)
    return {"capture": {"timestamp": str(stamp)}, "document": doc}


def local_record(utc, log):
    return record(int(pd.Timestamp(utc).timestamp()), log=log)


class Fixture(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.root / "fixture.jsonl"
        self.path.touch()
        self.output = self.root / "reports"
        self.addCleanup(rf.plt.close, "all")

    def append(self, *items):
        with self.path.open("ab") as stream:
            for item in items:
                stream.write(json.dumps(item).encode() + b"\n")

    def extract(self, zone=timezone.utc):
        self.archive = ArchiveSnapshot(self.path)
        return events.extract_events(self.archive, zone)

    def run_script(self, script):
        argv = ["test", str(self.path), "--output-dir", str(self.output)]
        if script is events:
            argv += ["--timezone", "UTC"]
        with patch.object(sys, "argv", argv), redirect_stdout(io.StringIO()) as out:
            script.main()
        return out.getvalue()

    def csv(self, name):
        return pd.read_csv(self.output / (name + ".csv"))


class ArchiveTests(Fixture):
    def test_event_rf_passes_share_boundary(self):
        self.append(record(log=T3), record(BASE + 10))
        original = events.read_archive

        def append_between_passes(archive):
            self.append(record(BASE + 10), record(BASE - 10), record(BASE + 5))
            frames, samples = original(archive)
            self.assertEqual(list(samples.snapshot), [0, 1])
            return frames, samples

        with patch.object(events, "read_archive", side_effect=append_between_passes) as read:
            self.run_script(events)
            read.assert_called_once()
        self.assertEqual(len(list(ArchiveSnapshot(self.path))), 5)

    def test_partial_tail_completed_after_snapshot(self):
        self.append(record())
        self.path.write_bytes(self.path.read_bytes() + json.dumps(record(BASE + 1)).encode())
        archive = ArchiveSnapshot(self.path)
        self.assertEqual(len(list(archive)), 1)
        with self.path.open("ab") as stream:
            stream.write(b"\n")
        self.assertEqual(len(list(archive)), 1)
        self.assertEqual(len(list(ArchiveSnapshot(self.path))), 2)

    def test_complete_malformed_row_fails_with_line_number(self):
        self.append(record())
        with self.path.open("ab") as stream:
            stream.write(b"private malformed row\n")
        with self.assertRaisesRegex(ValueError, "^Invalid archive record at line 2$"):
            list(ArchiveSnapshot(self.path))

    def test_malformed_structure(self):
        self.append({"document": {}})
        with self.assertRaisesRegex(ValueError, "line 1"):
            self.extract()

    def test_nonfinite_json_fails(self):
        self.append(record(uptime=float("nan")))
        with self.assertRaisesRegex(ValueError, "line 1"):
            list(ArchiveSnapshot(self.path))

    def test_replacement_detected(self):
        self.append(record())
        archive = ArchiveSnapshot(self.path)
        self.path.rename(self.root / "original.jsonl")
        self.append(record())
        with self.assertRaises(OSError):
            list(archive)

    def test_truncation_detected(self):
        self.append(record())
        archive = ArchiveSnapshot(self.path)
        self.path.write_bytes(b"")
        with self.assertRaises(OSError):
            list(archive)

    def test_timestamp_precision(self):
        self.assertEqual(capture_timestamp("1735689600.000000001").value, BASE * 10**9 + 1)
        self.assertEqual(capture_timestamp("-0.000000001").value, -1)
        self.assertEqual(capture_timestamp("0.0000000001").value, 0)
        self.assertEqual(capture_timestamp("-0.0000000001").value, -1)
        self.assertEqual(capture_timestamp("0.0000000019").value, 1)
        self.assertEqual(capture_timestamp("-0.0000000019").value, -2)
        self.path.write_bytes(b'{"capture":{"timestamp":1735689600.123456789},"document":{}}\n')
        stamp, _ = next(iter(ArchiveSnapshot(self.path)))
        self.assertEqual(stamp.value % 10**9, 123456789)

    def test_regression_and_acquisition_order(self):
        log = "01-01 00:01:30 T3 timeout"
        self.append(record(BASE + 15), record(BASE + 120, log=log),
                    record(BASE, log=T3), record(BASE + 22))
        df, stats = self.extract()
        a = self.archive
        self.assertEqual([t.value // 10**9 - BASE for t in (a.first, a.last, a.start, a.end)],
                         [15, 22, 0, 120])
        self.assertTrue(df.within_capture_period.all())
        self.assertEqual(stats["changed_log_snapshots"], 3)
        self.assertEqual(df.iloc[-1].first_seen, capture_timestamp(BASE + 120))

    def test_first_seen_not_sorted_by_timestamp(self):
        self.append(record(BASE + 22, log=T3), record(BASE, log=T3))
        df, _ = self.extract()
        self.assertEqual(df.first_seen.tolist(), [capture_timestamp(BASE + 22)])


class EventTests(Fixture):
    def test_fall_back_retained_and_repeated_event(self):
        line = "11-02 01:30:00 T3 timeout"
        self.append(local_record("2025-11-02T08:40Z", line),
                    local_record("2025-11-02T09:40Z", line + "\n" + line),
                    local_record("2025-11-02T09:41Z", line))
        df, stats = self.extract(PACIFIC)
        self.assertEqual(df.occurrence.tolist(), [1, 2])
        self.assertEqual(df.event_time.unique().tolist(), [pd.Timestamp("2025-11-02T08:30Z")])
        self.assertTrue(df.ambiguous_local_time.all())
        self.assertEqual(stats["ambiguous_timestamp_lines"], 4)
        self.assertEqual(stats["changed_without_overlap"], 0)

    def test_first_seen_after_fold_is_flagged(self):
        self.append(local_record("2025-11-02T09:40Z", "11-02 01:30:00 T3 timeout"))
        df, _ = self.extract(PACIFIC)
        self.assertEqual(df.event_time.iloc[0], pd.Timestamp("2025-11-02T09:30Z"))
        self.assertTrue(df.ambiguous_local_time.iloc[0])

    def test_nonexistent_spring_time_does_not_move_to_prior_year(self):
        self.append(local_record("2025-03-09T10:40Z", "03-09 02:30:00 T3 timeout"))
        df, stats = self.extract(PACIFIC)
        self.assertTrue(df.empty)
        self.assertEqual(stats["unresolved_timestamps"], 1)

    def test_year_boundary(self):
        self.append(record(BASE + 15, log="12-31 23:59:59 T3 timeout"))
        df, _ = self.extract()
        self.assertEqual(df.event_time.iloc[0], pd.Timestamp("2024-12-31T23:59:59Z"))

    def test_maximum_multiplicity_survives_reappearance(self):
        for i, count in enumerate([2, 1, 0, 2, 3]):
            self.append(record(BASE + i, log="\n".join([T3] * count)))
        df, _ = self.extract()
        self.assertEqual(df.occurrence.tolist(), [1, 2, 3])
        self.assertEqual(df.first_seen.iloc[-1], capture_timestamp(BASE + 4))

    def test_events_outside_capture_period(self):
        self.append(record(BASE + 10, log=T3), record(BASE + 7200, log=T3))
        with patch.object(pd, "crosstab", side_effect=AssertionError("empty crosstab")):
            self.run_script(events)
        hourly = pd.read_csv(self.output / "hourly_events.csv", index_col=0, parse_dates=True)
        self.assertEqual(hourly.shape, (3, 0))
        expected = pd.date_range("2025-01-01", periods=3, freq="h", tz="UTC")
        self.assertTrue(hourly.index.equals(expected))
        self.assertFalse((self.output / "01_hourly_docsis_events.png").exists())
        self.assertTrue((self.output / "02_rf_docsis_timeline.png").exists())

    def test_single_instant_plot(self):
        self.append(record(log=T3))
        self.assertIn("zero capture span", self.run_script(events))
        self.assertTrue((self.output / "02_rf_docsis_timeline.png").exists())

    def test_hourly_ticks_include_empty_hours(self):
        self.append(record(log=T3), record(BASE + 7200, log="01-01 02:00:00 T4 timeout"))
        seen = []

        def inspect(fig, output, name):
            fig.canvas.draw()
            if name.startswith("01_"):
                ax = fig.axes[0]
                labels = ax.get_xticklabels()
                seen.extend(t.get_text() for t in labels)
                self.assertTrue(all(t.get_rotation() == 45 and t.get_ha() == "right" for t in labels))
                self.assertEqual(list(ax.get_xticks()), [0, 1, 2])
                for i, bar in enumerate(ax.containers[0]):
                    self.assertAlmostEqual(bar.get_x() + bar.get_width() / 2, i)
            rf.plt.close(fig)

        with patch.object(events, "save_plot", inspect):
            self.run_script(events)
        self.assertEqual(seen, ["00:00", "01:00", "02:00"])


class RFTests(Fixture):
    def test_empty_archive(self):
        df, _ = self.extract()
        self.assertIn("within_capture_period", df)
        with redirect_stdout(io.StringIO()):
            frames, samples = rf.read_archive(self.path)
        self.assertTrue({"state", "active", "freq", "pwr", "snr"} <= set(frames))
        self.assertIn("timestamp", samples)
        for script in (rf, transitions, events):
            self.run_script(script)

    def test_empty_tables_keep_uptime(self):
        self.append(record(uptime=123))
        self.run_script(rf)
        self.assertTrue((self.output / "06_modem_uptime.png").exists())
        self.run_script(transitions)
        self.assertTrue(self.csv("snapshot_summary").ds_complete.isna().all())

    def test_upstream_only(self):
        self.append(record(upstream=34))
        self.run_script(rf)
        self.assertTrue((self.output / "04_upstream_power_time.png").exists())
        self.assertFalse((self.output / "01_downstream_power_frequency.png").exists())
        self.run_script(transitions)
        self.assertEqual(self.csv("upstream_vectors").observations.tolist(), [1])

    def test_downstream_only(self):
        self.append(record(downstream=[channel(477)]))
        self.run_script(rf)
        self.assertTrue((self.output / "03_downstream_snr_heatmap.png").exists())
        self.run_script(transitions)
        self.assertEqual(self.csv("snapshot_summary").vector.tolist(), ["Unknown"])

    def test_missing_power_and_snr(self):
        self.append(record(downstream=[channel(477, None, None)]))
        self.run_script(rf)
        self.assertTrue((self.output / "05_channel_availability.png").exists())
        self.assertFalse((self.output / "03_downstream_snr_heatmap.png").exists())

    def test_distinct_snapshot_availability_and_duplicate_report(self):
        self.append(record(downstream=[channel(477), channel(477)]), record())
        self.assertIn("Duplicate active channel observations: 1", self.run_script(rf))
        summary = self.csv("channel_summary").iloc[0]
        self.assertEqual((summary.channel_rows, summary.observations, summary.availability_pct),
                         (2, 1, 50))
        self.assertEqual(self.csv("channel_counts")["DS-SCQAM"].tolist(), [1, 0])

    def test_reference_excludes_missing_power_even_when_channel_active(self):
        for i, power in enumerate([20, None, 20]):
            self.append(record(BASE + i, downstream=[channel(477, 2), channel(483, power)]))
        report = self.run_script(transitions)
        self.assertIn("Downstream reference frequencies (MHz): 477", report.splitlines())
        self.assertEqual(self.csv("snapshot_summary").ds_reference_power.tolist(), [2, 2, 2])

    def test_reference_weights_each_frequency_once(self):
        for i, powers in enumerate([[2], [2, 2, 2], [0, 2, 9]]):
            rows = [channel(477, power) for power in powers] + [channel(483, 10)]
            self.append(record(BASE + i, downstream=rows))
        report = self.run_script(transitions)
        self.assertIn("Downstream reference frequencies (MHz): 477, 483", report.splitlines())
        self.assertEqual(self.csv("snapshot_summary").ds_reference_power.tolist(), [6, 6, 6])

    def test_reference_unavailable_when_snapshot_has_no_valid_power(self):
        self.append(record(downstream=[channel(477)]),
                    record(BASE + 1, downstream=[channel(477, None)]))
        self.assertIn("Downstream reference power unavailable", self.run_script(transitions))
        self.assertTrue(self.csv("snapshot_summary").ds_reference_power.isna().all())
        self.assertTrue(self.csv("regime_summary").ds_power_median.isna().all())

    def test_duplicate_upstream_frequency(self):
        item = record(upstream=33)
        item["document"]["us_table"].append(channel(16.4, 35))
        self.append(item)
        self.assertIn("Duplicate active channel observations: 1", self.run_script(transitions))
        self.assertEqual(self.csv("upstream_vectors")["16.4_MHz"].tolist(), [34])

    def test_missing_second_vector_measurements(self):
        self.append(record(downstream=[channel(477)], upstream=33), record(BASE + 22, upstream=34),
                    record(BASE + 44, downstream=[channel(477)], upstream=33))
        self.assertIn("no shared downstream", self.run_script(transitions))
        self.assertFalse((self.output / "dominant_vector_comparison.csv").exists())
        self.assertTrue((self.output / "availability_15min.csv").exists())

    def test_only_common_valid_frequencies_compared(self):
        self.append(record(downstream=[channel(477), channel(483), channel(489, None)], upstream=33),
                    record(BASE + 22, downstream=[channel(477, 3), channel(489)], upstream=34),
                    record(BASE + 44, downstream=[channel(477)], upstream=33))
        self.run_script(transitions)
        comparison = self.csv("dominant_vector_comparison")
        self.assertEqual(comparison.freq.tolist(), [477])
        self.assertEqual(comparison.V02_minus_V01.tolist(), [2])
