"""Synthetic SC-QAM fixtures only. Never run against the collector directory."""

import csv
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from analysis import codeword_errors as cw


def channel(freq="387.0", slot="1", received=100, corrected=10, errors=1, state="Locked"):
    return dict(ch_id=slot, freq=freq, state=state, total_received=received,
                correctable=corrected, uncorrectable=errors)


def record(t, *channels, uptime=1000):
    return {"capture": {"timestamp": str(t)},
            "document": {"ds_table": list(channels), "uptime": uptime,
                         "token": "private-test-value"}}


class TestComparison(unittest.TestCase):
    def compare(self, a, b, maximum="60"):
        def parse(item):
            from analysis.archive_reader import capture_timestamp
            return cw.snapshot(capture_timestamp(item["capture"]["timestamp"]), item["document"])

        left, right = parse(a), parse(b)
        seconds = Decimal(right.stamp.value - left.stamp.value) / 10**9
        reason = cw.interval_error(left, right, seconds, Decimal(maximum))
        return cw.compare(left, right, Decimal(387), reason)[1:]

    def test_normalized_channel_identity_and_integer_counters(self):
        a = channel(slot="01", received="100")
        b = channel(387, 1, 107, 12, 4)
        self.assertEqual(self.compare(record(0, a), record(22, b)), ("", (7, 2, 3)))

    def test_unchanged(self):
        self.assertEqual(self.compare(record(0, channel()), record(1, channel())),
                         ("", (0, 0, 0)))

    def test_invalid_and_missing_counters(self):
        for field in cw.COUNTERS:
            for value in (False, True, -1, -0.1, 1.5, "1.1", "1_0", "nan", "inf", None, [], {}):
                with self.subTest(field=field, value=value):
                    row = channel()
                    row[field] = value
                    self.assertEqual(self.compare(record(0, row), record(1, channel())),
                                     ("invalid_counter", None))
            row = channel()
            del row[field]
            self.assertEqual(self.compare(record(0, channel()), record(1, row)),
                             ("invalid_counter", None))

    def test_each_decrease_rejects_all_increments(self):
        for field in cw.COUNTERS:
            b = channel(received=200, corrected=20, errors=10)
            b[field] = 0
            self.assertEqual(self.compare(record(0, channel()), record(1, b)),
                             ("decrease:" + field, None))

    def test_simultaneous_decreases(self):
        b = channel(received=0, corrected=0, errors=0)
        self.assertEqual(self.compare(record(0, channel()), record(1, b)),
                         ("decrease:total_received+correctable+uncorrectable", None))

    def test_uptime(self):
        a = record(0, channel())
        for value in [False, "NaN", None, -1, 999]:
            reason = "uptime_decrease" if value == 999 else "invalid_uptime"
            self.assertEqual(self.compare(a, record(1, channel(), uptime=value)), (reason, None))
        b = record(1, channel())
        del b["document"]["uptime"]
        self.assertEqual(self.compare(a, b), ("invalid_uptime", None))

    def test_intervals_and_precedence(self):
        a = record(10, channel())
        for t in (10, 9):
            self.assertEqual(self.compare(a, record(t, uptime=None)), ("nonpositive_interval", None))
        self.assertEqual(self.compare(a, record("70.000000001", uptime=1)), ("excessive_gap", None))
        self.assertEqual(self.compare(a, record(70, channel()))[0], "")
        self.assertEqual(self.compare(a, record("10.125", channel()), ".125")[0], "")

    def test_invalid_slot(self):
        for slot in [True, None, -1, "a", "1.2", "NaN"]:
            self.assertEqual(self.compare(record(1, channel(slot=slot)), record(2, channel())),
                             ("invalid_slot", None))

    def test_missing_unlocked_and_placeholders(self):
        a = record(1, channel())
        for rows, reason in [
            ([], "missing_channel"),
            ([channel(state="Unlocked")], "unlocked"),
            ([channel("0.0", received=0, errors=999)], "zero_or_invalid_frequency"),
            ([channel("-1")], "zero_or_invalid_frequency"),
            ([channel("inf")], "zero_or_invalid_frequency"),
        ]:
            self.assertEqual(self.compare(a, record(2, *rows)), (reason, None))

    def test_duplicate_frequency_either_endpoint(self):
        dup = [channel(), channel(freq=387, slot=2, received=None)]
        for a, b in ((dup, [channel()]), ([channel()], dup)):
            self.assertEqual(self.compare(record(0, *a), record(1, *b)),
                             ("duplicate_frequency", None))

    def test_ambiguous_slot(self):
        a = record(0, channel(), channel(393, slot=1))
        self.assertEqual(self.compare(a, record(1, channel())), ("ambiguous_slot", None))

    def test_contradictory_slot_claims(self):
        for freq, state in [(393, "Unlocked"), (387, "Unlocked"), (0, "Locked"),
                            ("invalid", "Locked"), (None, "Unlocked")]:
            for received in (100, None):
                conflict = channel(freq, "01.0", received=received, state=state)
                for rows in ([channel(), conflict], [conflict, channel()]):
                    for left, right in ((rows, [channel()]), ([channel()], rows)):
                        with self.subTest(freq=freq, state=state, received=received,
                                          left=left, right=right):
                            self.assertEqual(self.compare(record(0, *left), record(1, *right)),
                                             ("ambiguous_slot", None))

    def test_duplicate_active_frequency_precedes_slot_conflict(self):
        rows = [channel(), channel(slot=1), channel(0, slot=1)]
        for order in (rows, reversed(rows)):
            self.assertEqual(self.compare(record(0, *order), record(1, channel())),
                             ("duplicate_frequency", None))

    def test_assignment_changes(self):
        for b in (channel(slot=2), channel(freq=393)):
            self.assertEqual(self.compare(record(0, channel()), record(1, b)),
                             ("assignment_change", None))


class TestReports(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.root / "input.jsonl"
        self.output = self.root / "reports"
        self.out = self.enterContext(redirect_stdout(io.StringIO()))
        self.enterContext(redirect_stderr(io.StringIO()))
        self.addCleanup(cw.plt.close, "all")

    def run_analysis(self, rows, *args, plots=False):
        self.source.write_text("".join(json.dumps(item) + "\n" for item in rows))
        argv = [str(self.source), "--output-dir", str(self.output), *args]
        if plots:
            cw.main(argv)
        else:
            with patch.object(cw, "plots"):
                cw.main(argv)

    def report(self, name):
        with (self.output / (name + ".csv")).open(newline="") as stream:
            return list(csv.DictReader(stream))

    def test_large_counters_and_csv_precision(self):
        base = 2**53 + 1
        self.run_analysis([
            record(0, channel(received=base, corrected=2**32, errors=base)),
            record("0.000000001", channel(received=2*base, corrected=2**32+1, errors=base+3)),
            record(1),
        ], "--reference-frequencies", "387")
        valid, rejected = self.report("channel_deltas")
        self.assertEqual(valid["received_delta"], str(base))
        self.assertEqual(valid["correctable_delta"], "1")
        self.assertEqual(valid["uncorrectable_delta"], "3")
        self.assertEqual(Decimal(valid["interval_seconds"]), Decimal("1e-9"))
        self.assertEqual(rejected["received_delta"], "")
        self.assertEqual(self.report("channel_summary")[0]["received_delta"], str(base))
        self.assertEqual(self.report("reference_summary")[0]["received_delta"], str(base))
        for path in self.output.glob("*.csv"):
            self.assertNotIn("private-test-value", path.read_text())

    def test_zero_and_asynchronous_updates(self):
        self.run_analysis([record(0, channel()), record(1, channel()),
                           record(2, channel(errors=4))])
        zero, async_row = self.report("channel_deltas")
        self.assertEqual(zero["zero_received"], "True")
        self.assertEqual(zero["errors_without_received"], "False")
        self.assertEqual(zero["uncorrectable_delta"], "0")
        self.assertEqual(async_row["errors_without_received"], "True")
        self.assertEqual(async_row["uncorrectable_delta"], "3")
        self.assertEqual(async_row["uncorrectable_to_received"], "")
        self.assertEqual(self.report("channel_summary")[0]["received_progress"], "0")

    def test_no_bridging_reappearance_or_invalid_observations(self):
        self.run_analysis([record(0, channel()), record(1), record(2, channel(errors=80)),
                           record(3, channel(errors=-1)), record(4, channel(errors=200)),
                           record(5, channel(errors=201))])
        rows = self.report("channel_deltas")
        self.assertEqual([r["uncorrectable_delta"] for r in rows], [""] * 4 + ["1"])
        self.assertEqual(self.report("channel_summary")[0]["rejected_comparisons"], "4")
        self.assertEqual(self.report("largest_bursts"), [])

    def test_reset_starts_new_adjacent_baseline(self):
        self.run_analysis([record(1, channel(errors=100)), record(2, channel(errors=2)),
                           record(3, channel(errors=3))])
        self.assertEqual([r["uncorrectable_delta"] for r in self.report("channel_deltas")],
                         ["", "1"])

    def test_reference_and_variable_populations(self):
        b = channel(393, 2)
        self.run_analysis([record(0, channel(), b), record(1, channel(errors=4), b),
                           record(2, channel(errors=300)), record(3)],
                          "--reference-frequencies", "387,393", plots=True)
        rows = self.report("reference_summary")
        self.assertEqual([r["status"] for r in rows], list(cw.STATES))
        self.assertEqual([r["uncorrectable_delta"] for r in rows], ["3", "", ""])
        self.assertEqual([r["coverage"] for r in rows], ["1", "0.5", "0"])
        intervals = self.report("interval_summary")
        self.assertEqual(intervals[1]["variable_uncorrectable_delta"], "296")
        self.assertEqual(intervals[2]["variable_uncorrectable_delta"], "")
        self.assertEqual(len(self.report("largest_bursts")), 1)
        self.assert_plots()

    def test_unavailable_configured_frequency_is_never_replaced(self):
        self.run_analysis([record(0, channel()), record(1, channel(errors=99))],
                          "--reference-frequencies", "393")
        self.assertEqual(self.report("reference_summary")[0]["status"], "unavailable")
        self.assertEqual(self.report("largest_bursts"), [])
        self.assertIn("Configured reference frequencies (MHz): 393", self.out.getvalue())

    def test_derived_intersection_uses_activity_before_counter_validation(self):
        self.run_analysis([record(0, channel(), channel(393, 2)), record(1, channel(errors=None))])
        self.assertIn("Derived reference frequencies (MHz): 387", self.out.getvalue())
        row, = self.report("reference_summary")
        self.assertEqual((row["reference_count"], row["status"]), ("1", "unavailable"))

    def test_rank_positive_only_and_top(self):
        self.run_analysis([record(i, channel(errors=v)) for i, v in enumerate([0, 4, 4, 90, 99])],
                          "--top", "2")
        self.assertEqual([r["uncorrectable_delta"] for r in self.report("largest_bursts")],
                         ["86", "9"])

    def test_both_endpoints_half_open_and_ratio_of_totals(self):
        self.run_analysis([record(i, channel(received=r, errors=e))
                           for i, (r, e) in enumerate([(0, 0), (1, 1), (3, 2), (11, 3), (12, 7)])],
                          "--window", "A,1970-01-01T00:00:01Z,1970-01-01T01:00:04+01:00",
                          "--window", "B,1970-01-02T00:00Z,1970-01-03T00:00Z")
        a, b = self.report("window_summary")
        self.assertEqual((a["complete"], a["received_delta"], a["max_uncorrectable"]),
                         ("2", "10", "1"))
        self.assertEqual(a["uncorrectable_to_received"], "0.2")
        self.assertEqual((b["intervals"], b["aggregate_available"]), ("0", "False"))
        for key in ("uncorrectable_delta", "measurement_coverage", "max_uncorrectable"):
            self.assertEqual(b[key], "")

    def test_incomplete_window(self):
        self.run_analysis([record(0, channel()), record(1, channel(errors=100)), record(2)],
                          "--reference-frequencies", "387,393",
                          "--window", "A,1970-01-01T00:00Z,1970-01-02T00:00Z")
        row, = self.report("window_summary")
        self.assertEqual((row["partial"], row["unavailable"]), ("1", "1"))
        self.assertEqual(row["measurement_coverage"], "0.25")
        self.assertEqual(row["uncorrectable_delta"], "")

    def assert_plots(self):
        self.assertEqual(len(list(self.output.glob("*.csv"))), 6)
        plots = list(self.output.glob("*.png"))
        self.assertEqual(len(plots), 3)
        for path in plots:
            self.assertTrue(path.read_bytes().startswith(b"\x89PNG"))

    def test_empty_archive(self):
        self.run_analysis([], plots=True)
        self.assertEqual(self.report("interval_summary"), [])
        self.assert_plots()

    def test_no_channels_zero_span(self):
        self.run_analysis([record(1), record(1)], plots=True)
        self.assertEqual(self.report("channel_deltas"), [])
        row, = self.report("interval_summary")
        self.assertEqual((row["valid_channels"], row["status"]), ("0", "unavailable"))
        self.assert_plots()

    def test_invalid_arguments(self):
        for flag, arg in [("--max-gap-seconds", "0"), ("--max-gap-seconds", "nan"),
                          ("--top", "-1"), ("--top", "1.5"),
                          ("--reference-frequencies", "1,1.0"), ("--reference-frequencies", "0"),
                          ("--reference-frequencies", "NaN"), ("--reference-frequencies", "1,"),
                          ("--window", "A,2026-01-01T00:00,2026-02-01T00:00Z"),
                          ("--window", "A,2026-01-01T00:00Z,2026-01-01T00:00Z")]:
            with self.subTest(flag=flag, arg=arg), self.assertRaises(SystemExit):
                cw.main([str(self.source), flag, arg])
        self.assertFalse(self.output.exists())

    def test_gap_and_ambiguity_never_bridge(self):
        self.run_analysis([record(0, channel()), record(3, channel(errors=100)),
                           record(4, channel(errors=101)),
                           record(5, channel(errors=300), channel(slot=2)),
                           record(6, channel(errors=400)), record(7, channel(errors=402))],
                          "--max-gap-seconds", "1")
        rows = self.report("channel_deltas")
        self.assertEqual([r["reason"] for r in rows],
                         ["excessive_gap", "", "duplicate_frequency", "duplicate_frequency", ""])
        self.assertEqual([r["uncorrectable_delta"] for r in rows], ["", "1", "", "", "2"])
        self.assertEqual(self.report("channel_summary")[0]["uncorrectable_delta"], "3")

    def test_zero_error_timeline(self):
        self.run_analysis([record(1, channel()), record(2, channel())], plots=True)
        row, = self.report("reference_summary")
        self.assertEqual((row["status"], row["uncorrectable_delta"]), ("complete", "0"))
        self.assertEqual(self.report("largest_bursts"), [])
        self.assert_plots()

    def test_inactive_slot_conflict_rejects_both_intervals_without_bridging(self):
        self.run_analysis([record(0, channel()),
                           record(1, channel(errors=20), channel(0, received=None)),
                           record(2, channel(errors=40)), record(3, channel(errors=42))])
        rows = self.report("channel_deltas")
        self.assertEqual([r["reason"] for r in rows], ["ambiguous_slot", "ambiguous_slot", ""])
        for key in cw.DELTAS:
            self.assertEqual([r[key] for r in rows[:2]], ["", ""])
        self.assertEqual(self.report("channel_summary")[0]["uncorrectable_delta"], "2")

    def test_denominator_includes_absence_at_both_endpoints(self):
        self.run_analysis([record(0, channel()), record(1, channel()), record(2), record(3)])
        row, = self.report("channel_summary")
        self.assertEqual((row["valid_comparisons"], row["rejected_comparisons"]), ("1", "2"))
        self.assertEqual(self.report("channel_deltas")[-1]["reason"], "missing_channel")

    def test_multiple_slots_swapped(self):
        self.run_analysis([record(1, channel(), channel(393, 2)),
                           record(2, channel(387, 2), channel(393, 1))])
        self.assertEqual([r["reason"] for r in self.report("channel_deltas")],
                         ["assignment_change"] * 2)
        self.assertEqual(self.report("interval_summary")[0]["valid_channels"], "0")

    def test_output_directory_is_private_and_not_reused(self):
        self.run_analysis([record(1, channel())])
        self.assertEqual(self.output.stat().st_mode & 0o077, 0)
        original = (self.output / "channel_summary.csv").read_bytes()
        with self.assertRaises(SystemExit):
            self.run_analysis([])
        self.assertEqual((self.output / "channel_summary.csv").read_bytes(), original)

    def test_reject_permissive_empty_output_without_changing_it(self):
        self.output.mkdir()
        for mode in (0o750, 0o701, 0o722, 0o755):
            with self.subTest(mode=oct(mode)):
                self.output.chmod(mode)
                before = self.output.stat()
                with self.assertRaises(SystemExit) as error:
                    self.run_analysis([record(1, channel())])
                self.assertEqual(error.exception.code, 2)
                self.assertEqual(self.output.stat().st_mode, before.st_mode)
                self.assertEqual(self.output.stat().st_mtime_ns, before.st_mtime_ns)
                self.assertEqual(list(self.output.iterdir()), [])

    def test_accept_existing_private_empty_output(self):
        self.output.mkdir(mode=0o700)
        self.run_analysis([record(0, channel()), record(1, channel())], plots=True)
        self.assert_plots()
        self.assertEqual(self.output.stat().st_mode & 0o777, 0o700)

    def test_duplicate_window_names(self):
        window = "A,2026-01-01T00:00Z,2026-01-02T00:00Z"
        with self.assertRaises(SystemExit):
            cw.main([str(self.source), "--window", window, "--window", window])
