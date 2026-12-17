"""Synthetic exported log coverage and timing regressions."""

import csv
import io
import sys
from contextlib import redirect_stderr, redirect_stdout
from datetime import timezone
from unittest.mock import patch

from analysis import docsis_log_coverage as coverage
from tests_analysis.test_analysis import BASE, PACIFIC, Fixture, local_record, record

A = "01-01 00:00:00 A"
B = "01-01 00:00:01 B"
C = "01-01 00:00:02 C"


class CoverageTests(Fixture):
    def analyze(self, capacity=20, gap=60, zone=timezone.utc):
        return coverage.analyze(coverage.ArchiveSnapshot(self.path), zone, capacity, gap)

    def run_coverage(self, *options):
        argv = ["coverage", str(self.path), "--timezone", "UTC",
                "--output-dir", str(self.output), *options]
        with patch.object(sys, "argv", argv), redirect_stdout(io.StringIO()) as log:
            coverage.main()
        return log.getvalue()

    def test_bounds_and_cadence(self):
        for i, line in enumerate((A, A, B, B, B, C)):
            self.append(record(BASE + i * 5, log=line))
        snapshots, pairs, changes = self.analyze()
        self.assertEqual((len(snapshots), len(pairs), len(changes)), (6, 5, 2))
        self.assertFalse(pairs[0]["content_changed"])
        self.assertEqual(changes[0]["previous_snapshot"], 1)
        self.assertEqual(changes[0]["current_snapshot"], 2)
        self.assertEqual(changes[0]["window_seconds"], 5)
        self.assertIsNone(changes[0]["since_previous_change_seconds"])
        self.assertEqual(changes[1]["since_previous_change_seconds"], 15)

    def test_exact_lines_and_order(self):
        for i, lines in enumerate(((A, A, B), (B, A, A), (B, A, B), (" " + A, B))):
            self.append(record(BASE + i, log="\n".join(lines)))
        _, pairs, changes = self.analyze()
        self.assertTrue(pairs[0]["order_only"])
        self.assertFalse(pairs[0]["content_changed"])
        self.assertEqual(len(changes), 2)
        self.assertTrue(changes[0]["partial_overlap"])
        self.assertEqual([p["common"] for p in pairs], [3, 2, 1])
        for p in pairs:
            self.assertEqual(p["common"] + p["removed"], p["previous_count"])
            self.assertEqual(p["common"] + p["added"], p["current_count"])

    def test_full_replacement_and_excess(self):
        for i, line in enumerate((A, B, C, A)):
            self.append(record(BASE + i, log="\n".join([line] * (i + 1))))
        rows, _, changes = self.analyze(capacity=3)
        self.assertTrue(all(c["zero_overlap_populated"] for c in changes))
        self.assertEqual([c["possible_saturation"] for c in changes], [False, True, True])
        self.assertTrue(rows[2]["at_capacity"])
        self.assertFalse(rows[3]["at_capacity"])
        self.assertTrue(rows[3]["above_capacity"])
        self.assertEqual(changes[1]["separation_seconds"], 1)

    def test_empty_boundaries_are_not_saturation(self):
        for i, line in enumerate((A, "  \n", "", B)):
            self.append(record(BASE + i, log=line))
        rows, pairs, changes = self.analyze(capacity=1)
        self.assertEqual(rows[1]["status"], "empty")
        self.assertEqual(rows[1]["entry_count"], 0)
        self.assertEqual(pairs[0]["empty_transition"], "to_empty")
        self.assertEqual(pairs[2]["empty_transition"], "from_empty")
        self.assertEqual(len(changes), 2)
        self.assertFalse(any(c["zero_overlap_populated"] or c["possible_saturation"]
                             for c in changes))

    def test_unavailable_breaks_history(self):
        missing = record(BASE + 2)
        del missing["document"]["ev_log_docsis"]
        self.append(record(log=A), record(BASE+1, log=B), missing,
                    record(BASE+3, log=None), record(BASE+4, log=C), record(BASE+5, log=A))
        rows, pairs, changes = self.analyze()
        self.assertEqual([r["status"] for r in rows[2:4]], ["missing", "invalid"])
        self.assertIsNone(rows[2]["entry_count"])
        self.assertEqual(pairs[2]["reason"], "previous_missing|current_invalid")
        self.assertTrue(all("common" not in p for p in pairs[1:4]))
        self.assertEqual(len(changes), 2)
        self.assertIsNone(changes[-1]["since_previous_change_seconds"])

    def test_discontinuities(self):
        for i, (offset, up) in enumerate([(0, 10), (10, 11), (21, 12), (22, 13),
                                         (22, 14), (20, 15), (23, 1), (24, 2)]):
            self.append(record(BASE + offset, log=A + str(i), uptime=up))
        _, pairs, changes = self.analyze(gap=10)
        self.assertEqual([p["reason"] for p in pairs],
                         ["", "excessive_gap", "", "equal_timestamp",
                          "clock_regression", "uptime_decrease", ""])
        self.assertEqual(len(changes), 3)
        self.assertTrue(all(c["since_previous_change_seconds"] is None for c in changes))

    def test_malformed_and_future(self):
        self.append(record(log=A + "\nbad\n02-31 10:00:00 invalid"), record(BASE+1, log=C))
        rows, _, changes = self.analyze()
        self.assertEqual(rows[0]["timestamped_count"], 1)
        self.assertEqual(rows[0]["malformed_count"], 2)
        self.assertFalse(rows[0]["timestamps_usable"])
        self.assertEqual(rows[1]["newest_age_seconds"], -1)
        self.assertIsNone(changes[0]["separation_seconds"])

    def test_negative_age_excludes_both_adjacent_separations(self):
        self.append(record(log=A), record(BASE + 1, log=C),
                    record(BASE + 3, log="01-01 00:00:03 D"),
                    record(BASE + 7, log="01-01 00:00:07 E"))
        rows, pairs, changes = self.analyze()
        self.assertTrue(all(r["timestamps_usable"] for r in rows))
        self.assertEqual([r["newest_age_seconds"] for r in rows], [0, -1, 0, 0])
        self.assertEqual([c["separation_seconds"] for c in changes], [2, 1, 4])
        with redirect_stdout(io.StringIO()) as log:
            coverage.summarize(rows, pairs, changes, [])
        self.assertIn("Positive separations excluded for negative age: 2", log.getvalue())
        self.assertIn("Positive separation (seconds): n=1 min=4.000000", log.getvalue())

    def test_full_log_span_populations(self):
        for i, lines in enumerate(((A, B), (A, B), (A, C), (A, C), (A,), (A, "bad"))):
            self.append(record(BASE + 3 + i, log="\n".join(lines)))
        with redirect_stdout(io.StringIO()) as log:
            coverage.summarize(*self.analyze(capacity=2), [])
        self.assertIn("Full log span, observation-weighted (seconds): n=4 min=1.000000 "
                      "median=1.500000", log.getvalue())
        self.assertIn("Full log span, at valid changes (seconds): n=1 min=2.000000",
                      log.getvalue())

    def test_ambiguous_fold(self):
        line = "11-02 01:30:00 retained"
        self.append(local_record("2025-11-02T08:00Z", ""),
                    local_record("2025-11-02T08:40Z", line),
                    local_record("2025-11-02T09:40Z", line))
        rows, _, _ = self.analyze(zone=PACIFIC)
        self.assertEqual(rows[1]["ambiguous_count"], 1)
        self.assertEqual(rows[1]["oldest_event_utc"], rows[2]["oldest_event_utc"])
        self.assertFalse(rows[2]["timestamps_usable"])
        with redirect_stdout(io.StringIO()):
            self.assertEqual(coverage.delays(self.extract(PACIFIC)[0]), [])

    def test_delay_exclusions(self):
        self.append(record(log=A), record(BASE+1, log=C + "\n12-31 23:59:59 outside"),
                    record(BASE+10, log=B))
        with redirect_stdout(io.StringIO()) as log:
            self.assertEqual(coverage.delays(self.extract()[0]), [9])
        self.assertIn("initial=1 subsequent=3 ambiguous=0 negative=1 invalid=0 outside=1",
                      log.getvalue())

    def test_empty_schemas(self):
        log = self.run_coverage()
        for name, columns in (("snapshots", coverage.SNAPSHOTS),
                              ("transitions", coverage.TRANSITIONS),
                              ("changes", coverage.CHANGES)):
            with (self.output / f"docsis_log_{name}.csv").open() as stream:
                self.assertEqual(list(csv.reader(stream)), [list(columns)])
        self.assertFalse(list(self.output.glob("*.png")))
        self.assertIn("n=0 unavailable", log)

    def test_single_empty_sample(self):
        self.append(record())
        log = self.run_coverage()
        self.assertIn("Skipped cadence", log)
        self.assertEqual([p.name for p in self.output.glob("*.png")], ["02_log_saturation.png"])

    def test_reports_private_and_fixed_boundary(self):
        for i, line in enumerate((A, B, C)):
            self.append(record(BASE + i * 3, log=line + " private-value aa:bb:cc:dd:ee:ff"))
        original = coverage.extract_events

        def append_between(archive, zone):
            self.append(record(BASE+20, log=A))
            return original(archive, zone)

        with patch.object(coverage, "extract_events", side_effect=append_between):
            log = self.run_coverage("--capacity", "1", "--max-gap-seconds", "3")
        self.assertIn("initial=1 subsequent=2", log)
        self.assertIn("Changed at_capacity: 2/2", log)
        self.assertEqual(len(list(self.output.glob("*.png"))), 3)
        for text in [log] + [p.read_text() for p in self.output.glob("*.csv")]:
            self.assertNotIn("private-value", text)
            self.assertNotIn("aa:bb:cc:dd:ee:ff", text)

    def test_invalid_limits(self):
        for flag, value in [("--capacity", "0"), ("--max-gap-seconds", "nan"),
                            ("--max-gap-seconds", "-1"), ("--max-gap-seconds", "inf")]:
            with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
                self.run_coverage(flag, value)
        self.assertFalse(self.output.exists())
