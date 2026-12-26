"""Synthetic fixtures for the frozen-window report and its publication contract."""

from contextlib import redirect_stderr, redirect_stdout
from decimal import Decimal
import hashlib
import io
import json
from pathlib import Path
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from analysis import health_report as report
from analysis.archive_reader import capture_timestamp
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
import pandas as pd


EPOCH = 1765843200  # 2025-12-16T00:00:00Z
EVENT = "12-16 00:00:02 [warning] No Ranging Response received - T3 time-out"
CARRY_IN = "12-15 23:59:59 [warning] No Ranging Response received - T3 time-out"
UNRESOLVED = "13-40 00:00:08 [warning] No Ranging Response received - T3 time-out"


def channel(slot, freq, received, corrected, errors):
    return {
        "ch_id": slot, "freq": freq, "state": "Locked", "pwr": 1, "snr": 39,
        "total_received": received, "correctable": corrected, "uncorrectable": errors,
    }


def observation(offset, channels=(), **fields):
    stamp = EPOCH + offset
    return {
        "capture": {"timestamp": str(stamp)},
        "document": {"time": stamp, "uptime": 1000 + offset, "ds_table": list(channels),
                     "unused_private_field": "raw-value-do-not-export", **fields},
    }


def lines(*records):
    return "".join(json.dumps(row) + "\n" for row in records).encode()


class TestHealthReport(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.archive = root / "synthetic.jsonl"
        self.output = root / "report"
        self.args = [str(self.archive), "--output-dir", str(self.output), "--timezone", "UTC"]
        self.stdout = io.StringIO()
        self.stderr = io.StringIO()
        self.enterContext(redirect_stdout(self.stdout))
        self.enterContext(redirect_stderr(self.stderr))

    def read_json(self, name):
        return json.loads((self.output / name).read_text())

    def test_rf_valid_power_and_snr_counts_count_measurements_independently(self):
        power_only = channel(1, 387, 100, 0, 0)
        del power_only["snr"]
        snr_only = channel(1, 387, 100, 0, 0)
        snr_only.update(pwr="NaN", snr=29)
        no_power = channel(1, 387, 110, 0, 0)
        no_power.update(pwr=None, snr=39)
        self.archive.write_bytes(lines(
            observation(0, [power_only, snr_only]), observation(10, [no_power])
        ))
        self.assertEqual(report.main(self.args), 0)
        downstream, = self.read_json("health-summary.json")["rf"]["channels"]
        self.assertEqual(downstream["observations"], 2)
        self.assertEqual(downstream["channel_rows"], 3)
        self.assertEqual(downstream["valid_power_count"], 1)
        self.assertEqual(downstream["valid_snr_count"], 2)
        self.assertEqual(downstream["power_median"], 1)
        self.assertEqual(downstream["snr_median"], 34)
        self.assertIsNone(downstream["power_std"])
        markdown = (self.output / "health-summary.md").read_text()
        self.assertIn("Median power (dBmV)", markdown)
        self.assertIn("Median SNR (dB)", markdown)

    def test_composed_summary_uses_measured_denominators_and_preserves_input(self):
        original = lines(
            observation(0, [channel(1, 387, 100, 10, 0), channel(2, 393, 150, 5, 0)],
                        ev_log_docsis=CARRY_IN),
            observation(10, [channel(1, 387, 150, 14, 1), channel(2, 393, 200, 6, 2)],
                        ev_log_docsis=f"{CARRY_IN}\n{EVENT}\n{EVENT}"),
            observation(20, [channel(1, 387, 150, 14, 3), channel(2, 393, 200, 6, 2)],
                        ev_log_docsis=f"{EVENT}\n{UNRESOLVED}"),
            observation(30, [channel(1, 387, 10, 1, 0), channel(2, 393, 200, 6, 2)]),
            observation(100, ev_log_docsis=""),
        ) + b'{"unterminated":'
        self.archive.write_bytes(original)
        figures = {}
        save = Figure.savefig

        def capture_figure(figure, stream, **kwargs):
            figures[Path(stream.name).name] = figure
            return save(figure, stream, **kwargs)

        with patch.object(Figure, "savefig", autospec=True, side_effect=capture_figure):
            self.assertEqual(report.main(self.args + ["--reference-frequencies", "387,393"]), 0)
        self.assertEqual(self.archive.read_bytes(), original)
        self.assertEqual(stat.S_IMODE(self.output.stat().st_mode), 0o700)
        data = self.read_json("health-summary.json")
        status = self.read_json("report-status.json")
        self.assertEqual(status["disposition"], "complete")
        self.assertEqual(status["provenance"], data["provenance"])
        self.assertEqual(data["provenance"]["input_bytes"], len(original))
        self.assertEqual(data["provenance"]["input_sha256"], hashlib.sha256(original).hexdigest())
        self.assertEqual(data["observations"]["count"], 5)
        self.assertEqual(data["observations"]["ignored_tail_bytes"], len(b'{"unterminated":'))
        self.assertEqual(data["observations"]["gaps"]["over_threshold"], 1)
        self.assertEqual(data["observations"]["first_capture_utc"], "2025-12-16T00:00:00+00:00")
        self.assertEqual(data["observations"]["last_capture_utc"], "2025-12-16T00:01:40+00:00")
        self.assertEqual(data["rf"]["channels"][0]["observations"], 4)
        self.assertEqual(data["rf"]["channels"][0]["availability_pct"], 80)
        counters = data["codewords"]
        self.assertEqual(counters["reference_status_counts"],
                         {"complete": 2, "partial": 1, "unavailable": 1})
        self.assertEqual(counters["valid_reference_channel_comparisons"], 5)
        self.assertEqual(counters["possible_reference_channel_comparisons"], 8)
        self.assertEqual(counters["reference_channel_rejections"]["excessive_gap"], 2)
        self.assertEqual(counters["complete_pair_totals"], {
            "received_delta": 100, "correctable_delta": 5, "uncorrectable_delta": 5,
            "correctable_to_received": "0.05", "uncorrectable_to_received": "0.05",
        })
        self.assertEqual(counters["complete_pairs_with_errors_without_received"], 1)
        self.assertEqual(counters["largest_uncorrectable_burst"]["uncorrectable_per_second"], "0.3")
        self.assertEqual(data["events"]["observed_occurrences"], 3)
        self.assertEqual(data["events"]["event_time_before_span"], 1)
        self.assertEqual(data["events"]["event_time_in_span"], 2)
        self.assertEqual(data["events"]["initial_snapshot_occurrences"], 1)
        self.assertEqual(data["events"]["parsing_counts"]["unresolved_timestamps"], 1)
        self.assertEqual(data["log_coverage"]["log_status_counts"],
                         {"empty": 1, "invalid": 0, "missing": 1, "populated": 3})
        self.assertEqual(set(status["artifacts"]), {
            "health-summary.md", "health-summary.json", "rf-overview.png", "codewords-and-events.png",
        })
        for name, expected in status["artifacts"].items():
            payload = (self.output / name).read_bytes()
            self.assertNotIn(b"raw-value-do-not-export", payload)
            self.assertEqual(expected, {"bytes": len(payload),
                                       "sha256": hashlib.sha256(payload).hexdigest()})
            if name.endswith(".png"):
                self.assertTrue(payload.startswith(b"\x89PNG\r\n\x1a\n"))
        rf_axes = figures["rf-overview.png"].axes
        self.assertEqual(len(rf_axes), 3)
        self.assertTrue(all(not axis.lines for axis in rf_axes))
        self.assertEqual(rf_axes[-1].get_xlabel(), "Time (UTC)")
        codeword_axis, event_axis = figures["codewords-and-events.png"].axes
        layers = {artist.get_label(): artist for artist in codeword_axis.collections}
        self.assertIn("Incomplete reference", layers)
        gap = layers["Capture gap"].get_paths()[0].vertices[:, 0]
        utc_date = report.health_figures.utc_date
        self.assertAlmostEqual(min(gap), utc_date(capture_timestamp(EPOCH + 30)), places=10)
        self.assertAlmostEqual(max(gap), utc_date(capture_timestamp(EPOCH + 100)), places=10)
        markers = {artist.get_label(): artist for artist in event_axis.collections}
        event_markers = markers["Reconstructed event time"].get_offsets()
        observed_markers = markers["First observation time"].get_offsets()
        self.assertEqual(len(event_markers), 2)  # The carry-in time is outside the visible span.
        self.assertEqual(len(observed_markers), 3)
        self.assertAlmostEqual(event_markers[-1, 0], utc_date(capture_timestamp(EPOCH + 2)), places=10)
        self.assertAlmostEqual(observed_markers[-1, 0], utc_date(capture_timestamp(EPOCH + 10)), places=10)
        self.assertNotEqual(event_markers[-1, 1], observed_markers[-1, 1])
        annotation = event_axis.get_title(loc="left")
        self.assertIn("1 occurrence · Unresolved timestamps: 1 log line", annotation)
        self.assertNotIn("1 log lines", annotation)
        self.assertEqual(event_axis.get_xlabel(), "Time (UTC)")
        self.assertEqual(codeword_axis.get_yscale(), "linear")
        self.assertNotIn("log", codeword_axis.get_ylabel())

    def test_combined_legends_leave_late_symmetric_log_peak_unobstructed(self):
        start, prior, end = (capture_timestamp(EPOCH + offset) for offset in (0, 22, 88))
        intervals = [
            report.health_figures.CodewordInterval(start, prior, False, None),
            report.health_figures.CodewordInterval(prior, end, False, Decimal(3600)),
        ]
        events = pd.DataFrame({
            "event_time": [start, prior], "first_seen": [prior, end],
            "within_capture_period": [True, True], "ambiguous_local_time": [False, True],
        })
        figure = report.health_figures.codewords_and_events(
            intervals, events, {"unresolved_timestamps": 2}, start, end
        )
        canvas = FigureCanvasAgg(figure)
        canvas.draw()
        counters, timeline = figure.axes
        self.assertEqual(counters.get_yscale(), "symlog")
        self.assertIn("symmetric log scale", counters.get_ylabel())
        self.assertIn("0 occurrences · Unresolved timestamps: 2 log lines",
                      timeline.get_title(loc="left"))
        for axis in figure.axes:
            with self.subTest(panel=axis.get_ylabel()):
                legend_bounds = axis.get_legend().get_window_extent(canvas.get_renderer())
                self.assertGreater(legend_bounds.x0, axis.bbox.x1)
                self.assertLessEqual(legend_bounds.x1, figure.bbox.x1)
                self.assertGreaterEqual(legend_bounds.y0, figure.bbox.y0)
                self.assertLessEqual(legend_bounds.y1, figure.bbox.y1)
                self.assertGreater(axis.bbox.width, figure.bbox.width * 0.65)
        peak = counters.transData.transform((report.health_figures.utc_date(end), 3600))
        self.assertTrue(counters.bbox.contains(*peak))

    def test_only_rf_panels_with_valid_measurements_show_numeric_ticks(self):
        stamp = capture_timestamp(EPOCH)
        rf = pd.DataFrame({"channel_type": ["DS-SCQAM", "US-SCQAM"],
                           "timestamp": [stamp, stamp], "pwr": [1, None], "snr": [None, None]})
        figure = report.health_figures.rf_overview(rf, [], stamp, stamp)
        FigureCanvasAgg(figure).draw()
        ds_power, ds_snr, us_power = figure.axes
        self.assertGreater(len(ds_power.get_yticks()), 0)
        for axis in (ds_snr, us_power):
            self.assertEqual(len(axis.get_yticks()), 0)
            self.assertIn("No valid measurements", [label.get_text() for label in axis.texts])

    def test_all_passes_use_one_snapshot_even_when_archive_grows(self):
        original = lines(observation(0, [channel(1, 387, 0, 0, 0)]),
                         observation(10, [channel(1, 387, 0, 0, 0)]))
        appended = lines(observation(22, ev_log_docsis=EVENT))
        self.archive.write_bytes(original)
        snapshots = []
        read_rf = report.rf_statistics.read_archive
        read_codewords = report.summarize_codewords
        read_events = report.docsis_events.extract_events
        read_coverage = report.docsis_log_coverage.analyze

        def record_pass(function):
            def wrap(archive, *args):
                snapshots.append(archive)
                return function(archive, *args)
            return wrap

        def append_after_rf(archive):
            result = read_rf(archive)
            with self.archive.open("ab") as stream:
                stream.write(appended)
            return result

        with (patch.object(report.rf_statistics, "read_archive", record_pass(append_after_rf)),
              patch.object(report, "summarize_codewords", record_pass(read_codewords)),
              patch.object(report.docsis_events, "extract_events", record_pass(read_events)),
              patch.object(report.docsis_log_coverage, "analyze", record_pass(read_coverage))):
            self.assertEqual(report.main(self.args), 0)
        self.assertEqual(len(snapshots), 4)
        self.assertTrue(all(archive is snapshots[0] for archive in snapshots))
        data = self.read_json("health-summary.json")
        self.assertEqual(data["provenance"]["input_sha256"], hashlib.sha256(original).hexdigest())
        self.assertEqual(data["observations"]["count"], 2)
        self.assertEqual(data["codewords"]["reference_frequencies_mhz"], ["387"])
        totals = data["codewords"]["complete_pair_totals"]
        self.assertEqual(totals["uncorrectable_delta"], 0)
        self.assertIsNone(totals["uncorrectable_to_received"])
        self.assertEqual(data["codewords"]["largest_uncorrectable_burst"]["uncorrectable_delta"], 0)
        self.assertIn("Largest complete-pair uncorrectable burst: 0",
                      (self.output / "health-summary.md").read_text())
        self.assertEqual(data["events"]["observed_occurrences"], 0)
        self.assertEqual(data["log_coverage"]["log_status_counts"]["missing"], 2)

    def test_empty_archive_completes_through_cli_with_unavailable_measurements(self):
        self.archive.write_bytes(b"")
        result = subprocess.run([sys.executable, "-m", "analysis.health_report", *self.args],
                                capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.read_json("report-status.json")["disposition"], "complete")
        data = self.read_json("health-summary.json")
        self.assertEqual(data["observations"]["count"], 0)
        self.assertIsNone(data["observations"]["earliest_capture_utc"])
        self.assertIsNone(data["codewords"]["complete_pair_totals"])
        self.assertEqual(data["rf"]["channels"], [])
        self.assertIn("Measurement scope: unavailable", (self.output / "health-summary.md").read_text())

    def test_nonempty_archive_without_complete_reference_has_unavailable_burst(self):
        self.archive.write_bytes(lines(
            observation(0, [channel(1, 387, 100, 0, 0)]),
            observation(10, [channel(1, 387, 120, 1, 0)]),
        ))
        self.assertEqual(report.main(self.args + ["--reference-frequencies", "387,393"]), 0)
        summary = self.read_json("health-summary.json")["codewords"]
        self.assertEqual(summary["reference_status_counts"]["partial"], 1)
        self.assertIsNone(summary["largest_uncorrectable_burst"])
        self.assertIn("Unavailable (no complete reference comparisons)",
                      (self.output / "health-summary.md").read_text())

    def test_malformed_record_fails_without_summary(self):
        self.archive.write_bytes(lines(observation(0)) + b'{"sensitive-input":\n')
        self.assertEqual(report.main(self.args), 1)
        self.assertEqual(self.read_json("report-status.json")["disposition"], "failed")
        self.assertFalse((self.output / "health-summary.json").exists())
        self.assertNotIn("sensitive-input", self.stderr.getvalue())

    def test_late_analysis_failure_records_only_sanitized_stage(self):
        self.archive.write_bytes(lines(observation(0)))
        with patch.object(report.docsis_log_coverage, "analyze",
                          side_effect=ValueError("private diagnostic")):
            self.assertEqual(report.main(self.args), 1)
        status = self.read_json("report-status.json")
        self.assertEqual(status["disposition"], "failed")
        self.assertEqual(status["stage"], "rolling-log coverage")
        self.assertNotIn("private diagnostic", self.stderr.getvalue())
        self.assertEqual({path.name for path in self.output.iterdir()}, {"report-status.json"})

    def test_failed_completion_publication_leaves_artifacts_unfinalized(self):
        self.archive.write_bytes(lines(observation(0)))
        replace = Path.replace

        def fail_complete(source, destination):
            if json.loads(source.read_text())["disposition"] == "complete":
                self.assertTrue((self.output / "health-summary.json").exists())
                self.assertTrue((self.output / "health-summary.md").exists())
                self.assertEqual(self.read_json("report-status.json")["disposition"], "in_progress")
                raise OSError("injected publication failure")
            return replace(source, destination)

        with patch.object(Path, "replace", autospec=True, side_effect=fail_complete):
            self.assertEqual(report.main(self.args), 1)
        status = self.read_json("report-status.json")
        self.assertEqual(status["disposition"], "failed")
        self.assertEqual(status["stage"], "publishing completion status")
        self.assertNotIn("artifacts", status)
        self.assertFalse(list(self.output.glob(".report-status-*")))

    def test_failed_output_keeps_earlier_summary_outside_a_complete_report(self):
        self.archive.write_bytes(lines(observation(0)))
        open_path = Path.open

        def fail_json(path, mode="r", *args, **kwargs):
            if path == self.output / "health-summary.json" and mode == "xb":
                raise OSError("injected output failure")
            return open_path(path, mode, *args, **kwargs)

        with patch.object(Path, "open", autospec=True, side_effect=fail_json):
            self.assertEqual(report.main(self.args), 1)
        self.assertTrue((self.output / "health-summary.md").exists())
        self.assertFalse((self.output / "health-summary.json").exists())
        self.assertEqual(self.read_json("report-status.json")["disposition"], "failed")
        self.assertEqual(self.read_json("report-status.json")["stage"], "writing summary artifacts")

    def test_interrupt_leaves_in_progress_and_rerun_cannot_overwrite_directory(self):
        self.archive.write_bytes(lines(observation(0)))
        with patch.object(report.docsis_log_coverage, "analyze", side_effect=KeyboardInterrupt):
            self.assertEqual(report.main(self.args), 130)
        self.assertEqual(self.read_json("report-status.json"), {"disposition": "in_progress"})
        self.assertEqual(report.main(self.args), 1)
        self.assertEqual(self.read_json("report-status.json"), {"disposition": "in_progress"})

    def test_changed_prefix_after_figure_rendering_blocks_success(self):
        self.archive.write_bytes(lines(observation(0, ev_log_docsis="")))
        render = report.health_figures.codewords_and_events

        def change_prefix(*args):
            result = render(*args)
            original = self.archive.read_bytes()
            self.archive.write_bytes(original.replace(b"raw-value", b"new-value"))
            return result

        with patch.object(report.health_figures, "codewords_and_events", side_effect=change_prefix):
            self.assertEqual(report.main(self.args), 1)
        self.assertTrue((self.output / "codewords-and-events.png").is_file())
        status = self.read_json("report-status.json")
        self.assertEqual(status["stage"], "verifying the input prefix")
        self.assertEqual(status["disposition"], "failed")

    def test_figure_failure_prevents_completion(self):
        self.archive.write_bytes(lines(observation(0)))
        with patch.object(report.health_figures, "codewords_and_events", side_effect=OSError):
            self.assertEqual(report.main(self.args), 1)
        self.assertTrue((self.output / "rf-overview.png").is_file())
        self.assertFalse((self.output / "codewords-and-events.png").exists())
        status = self.read_json("report-status.json")
        self.assertEqual(status["stage"], "rendering the combined timeline")
        self.assertEqual(status["disposition"], "failed")
