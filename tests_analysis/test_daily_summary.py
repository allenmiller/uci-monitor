"""Synthetic daily partitions over verified batch results."""

from datetime import timedelta
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from analysis.batch_health import analyze_batch_with_occurrences
from analysis.batch_revision import compare_revisions
from analysis.batch_summary import encode
from analysis.daily_summary import daily_summary
from tests_analysis.test_batch_health import DAY, MIDNIGHT, channel, sample, upstream
from tests_analysis.test_docsis_reconciliation import calendar, PACIFIC, row
from tests_analysis.test_docsis_temporal import FOLD_0, ORDINARY


class DailyTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))

    def archive(self, *records, day=0, form="jsonl"):
        path = self.root / f"inform-{DAY + timedelta(days=day)}.{form}"
        raw = b"".join(records)
        path.write_bytes(gzip.compress(raw) if form.endswith("gz") else raw)
        return path

    def replay(self, *paths, zone="UTC", **options):
        return analyze_batch_with_occurrences(paths, zone=zone, reference=[387],
                                              temp_dir=self.root, **options)

    def test_local_midnight_exact_partition_and_peaks(self):
        base = 2**60
        path = self.archive(*(sample(28798+i, [channel(base+n, e, pwr=i)], us_table=upstream(40+i))
                              for i, (n, e) in enumerate([(0, 0), (10, 1), (30, 5), (60, 7)])))
        result = daily_summary(*self.replay(path, zone=PACIFIC))
        self.assertEqual(list(result["days"]), ["2024-12-31", "2025-01-01"])
        first, last = result["days"].values()
        self.assertEqual(first["coverage"]["points"], 2)
        self.assertEqual(first["rf"][0]["power_median"], 0.5)
        self.assertEqual(last["rf"][0]["power_median"], 2.5)
        self.assertEqual(len(first["rf"]), 5)
        for part, rx, errors in [(first["intervals"], 10, 1), (result["cross_day"], 20, 4),
                                 (last["intervals"], 30, 2)]:
            cw = part["codewords"]
            self.assertEqual(cw["coverage"]["valid"], 1)
            self.assertEqual(cw["totals"]["received_delta"], rx)
            self.assertEqual(cw["largest_uncorrectable_burst"]["uncorrectable_delta"], errors)

    def test_gap_partial_reference_and_absent_measurements(self):
        path = self.archive(sample(0, [channel()]), sample(61, [channel(300)]),
                            sample(62, [channel(400, freq=393)]), sample(63))
        result = daily_summary(*self.replay(path))
        day, = result["days"].values()
        intervals = day["intervals"]
        self.assertEqual(intervals["long_separations"][0]["seconds"], "61")
        self.assertEqual(intervals["rejected"]["excessive_gap"], 1)
        self.assertIsNone(intervals["codewords"]["totals"])
        self.assertEqual(day["coverage"]["missing"], 4)
        self.assertEqual(day["rf"][0]["observations"], 2)
        self.assertEqual(result["reference"]["frequencies_mhz"], ["387"])

    def test_suppression_and_sparse_dates(self):
        a = self.archive(sample(0, [channel()]))
        b = self.archive(sample(2*MIDNIGHT, [channel(200)]), day=2)
        result = daily_summary(*self.replay(a, b))
        self.assertEqual(list(result["days"]), ["2025-01-01", "2025-01-03"])
        self.assertEqual(result["cross_day"]["codewords"]["coverage"]["suppressed"], 1)
        self.assertIsNone(result["cross_day"]["codewords"]["totals"])
        self.assertEqual(result, daily_summary(*self.replay(b, a, source_local=True)))

    def test_event_only_day_and_withdrawal(self):
        base = self.archive(calendar(20, ORDINARY, 2), form="jsonl.gz")
        late = self.archive(calendar(10, FOLD_0), form="late.jsonl")
        initial = self.replay(base, zone=PACIFIC)
        prior = daily_summary(*initial)
        event = prior["days"]["2024-11-02"]
        self.assertIsNone(event["coverage"])
        self.assertIsNone(event["intervals"])
        self.assertEqual(event["resolved"]["total"], 2)
        current = self.replay(base, late, zone=PACIFIC)
        self.assertEqual(compare_revisions(initial, current)["candidate_deltas"]["resolved"], -2)
        revised = daily_summary(*current)
        self.assertNotIn("2024-11-02", revised["days"])
        self.assertEqual(revised["batch_occurrences"]["sightings"]["Q"], 3)
        self.assertEqual(prior, daily_summary(*initial))

    def test_fold_excluded_and_no_private_evidence(self):
        path = self.archive(calendar(0, FOLD_0), row(28801, "AA"))
        result = daily_summary(*self.replay(path, zone=PACIFIC))
        self.assertEqual(result["batch_occurrences"]["ambiguous"], 1)
        self.assertEqual(sum(d["resolved"]["total"] for d in result["days"].values()), 2)
        raw = json.dumps(result, allow_nan=False)
        for marker in ("private-message", "ordinals", str(self.root)):
            self.assertNotIn(marker, raw)

    def test_empty_and_single_day_parity(self):
        self.assertEqual(daily_summary(*self.replay(self.archive()))["days"], {})
        pair = self.replay(self.archive(sample(0, [channel()]), sample(1, [channel(200, 3)])))
        day, = daily_summary(*pair)["days"].values()
        self.assertEqual(day["rf"], encode(pair[0]["observations"]["rf"]["distributions"]))
        self.assertEqual(day["intervals"]["codewords"], encode(pair[0]["global_intervals"]["codewords"]["complete"]))

    def test_bad_alignment_or_accounting_fails_closed(self):
        path = self.archive(sample(0, [channel()]), sample(1, [channel(200)]))
        for fault in ("missing", "extra", "changed"):
            pair = self.replay(path)
            rows = pair[0]["global_intervals"]["codewords"]["pairs"]
            if fault == "missing":
                rows.clear()
            elif fault == "extra":
                rows.append(rows[0])
            else:
                rows[0]["complete"]["received_delta"] += 1
            with self.assertRaises(ValueError):
                daily_summary(*pair)

    def test_missing_rf_and_zero_delta(self):
        path = self.archive(sample(1, [channel(pwr=None, snr=None)]),
                            sample(2, [channel(pwr=None, snr=None)]))
        pair = self.replay(path)
        day, = daily_summary(*pair)["days"].values()
        self.assertEqual(day["rf"][0]["valid_power_count"], 0)
        self.assertIsNone(day["rf"][0]["power_median"])
        self.assertEqual(day["intervals"]["codewords"]["totals"]["received_delta"], 0)
