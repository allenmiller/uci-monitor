"""Synthetic staged selections with hand expectations and independent fresh replays."""

from dataclasses import replace
from datetime import timedelta
import gzip
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from analysis.archive_replay import ReplayError
from analysis.batch_health import analyze_batch_with_occurrences
from analysis.batch_revision import compare_revisions
from analysis.batch_summary import summary, validate_occurrences
from analysis.occurrence_summary import project_occurrences
from tests_analysis.test_batch_health import DAY
from tests_analysis.test_docsis_reconciliation import calendar, row, PACIFIC
from tests_analysis.test_docsis_temporal import FOLD_0, ORDINARY, stamp


class BatchRevisionTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.base = self.root / f"inform-{DAY}.jsonl.gz"
        self.plain = self.root / f"inform-{DAY}.jsonl"
        self.late = self.root / f"inform-{DAY}.late.jsonl"

    def replay(self, *paths, **options):
        options.setdefault("zone", "UTC")
        return analyze_batch_with_occurrences(paths, temp_dir=self.root, **options)

    def reports(self, pair):
        health, evidence = pair
        scope = dict(observations=True, global_intervals=True, source_local=False, source_indexes=[])
        v1 = summary(health, "0"*32, scope, {})
        v2 = summary(health, "0"*32, dict(scope, occurrences=True), {},
                     occurrences=project_occurrences(health, evidence))
        validate_occurrences(v2)
        self.assertEqual((v1["schema_version"], v2["schema_version"]), (1, 2))
        self.assertNotIn("occurrences", v1)
        return v1, v2

    def test_earlier_supplement_then_larger_maximum(self):
        self.base.write_bytes(gzip.compress(row(20, "A")))
        first = self.replay(self.base)
        saved = self.reports(first)
        self.late.write_bytes(row(10, "A"))
        second = self.replay(self.base, self.late)
        delta = compare_revisions(first, second)
        self.assertTrue(delta["revised"])
        self.assertEqual(delta["added"], 1)
        self.assertEqual(delta["candidate_deltas"]["candidates"], 0)
        self.assertEqual(delta["sighting_deltas"]["R"], 1)
        self.assertEqual(second[1].temporal.families[0].thresholds[0].capture_utc, stamp(10))
        self.late.write_bytes(row(10, "A") + row(30, "AAA"))
        third = self.replay(self.late, self.base)
        change = compare_revisions(second, third)
        self.assertEqual(change["changed"], 1)
        self.assertEqual(change["candidate_deltas"], dict(resolved=2, ambiguous=0, candidates=2))
        levels = third[1].temporal.families[0].thresholds
        self.assertEqual([t.capture_utc for t in levels], [stamp(10), stamp(30), stamp(30)])
        fresh = self.replay(self.base, self.late)
        self.assertEqual(third, fresh)
        self.assertEqual(self.reports(third), self.reports(fresh))
        self.assertEqual(self.reports(first), saved)
        self.assertEqual(compare_revisions(third, first)["removed"], 1)

    def test_twins_range_and_keyed_duplicate(self):
        record = row(10, "AA", seq=1)
        self.plain.write_bytes(record)
        self.base.write_bytes(gzip.compress(record))
        one = self.replay(self.plain)
        twins = self.replay(self.plain, self.base)
        delta = compare_revisions(one, twins)
        self.assertFalse(delta["revised"])
        self.assertEqual(delta["physical_changes_on_unchanged_sources"], 1)
        self.assertEqual(one[1], twins[1])
        wider = self.replay(self.base, self.plain, expected_range=(DAY, DAY + timedelta(days=1)))
        change = compare_revisions(twins, wider)
        self.assertTrue(change["coverage_request_changed"])
        self.assertFalse(change["revised"])
        self.late.write_bytes(record)
        repeated = self.replay(self.base, self.plain, self.late)
        change = compare_revisions(twins, repeated)
        self.assertTrue(change["revised"])
        self.assertEqual(change["sighting_deltas"]["R"], 0)
        self.assertEqual(repeated[1].reconciliation.candidates, 2)
        self.assertEqual(repeated[0]["provenance"]["observations"]["duplicate_records"], 1)

    def test_conflicting_supplement_withdraws_days_and_thresholds(self):
        self.base.write_bytes(gzip.compress(calendar(20, ORDINARY, 2)))
        initial = self.replay(self.base, zone=PACIFIC)
        self.late.write_bytes(calendar(10, FOLD_0))
        final = self.replay(self.late, self.base, zone=PACIFIC)
        delta = compare_revisions(initial, final)
        self.assertEqual(delta["candidate_deltas"]["candidates"], -2)
        self.assertEqual(delta["sighting_deltas"], dict(D=0, P=0, U=0, Q=3, R=-2, F=0))
        self.assertIsNone(final[1].temporal.families[0].thresholds)
        self.assertEqual(project_occurrences(*final)["resolved_days"], {})
        self.assertEqual(final, self.replay(self.base, self.late, zone=PACIFIC))
        self.assertEqual(initial, self.replay(self.base, zone=PACIFIC))
        self.assertNotIn(str(self.root), repr(delta))

    def test_tail_change_and_rejected_replacement(self):
        record = row(10, "A")
        self.plain.write_bytes(record)
        first = self.replay(self.plain)
        self.plain.write_bytes(record + b"unfinished")
        second = self.replay(self.plain)
        self.assertTrue(compare_revisions(first, second)["revised"])
        self.assertEqual(project_occurrences(*first), project_occurrences(*second))
        self.plain.write_bytes(record + b"unfinished\n")
        with self.assertRaises(ReplayError):
            self.replay(self.plain)
        self.assertEqual(first[1].reconciliation.candidates, 1)

    def test_incompatible_settings_and_inconsistent_evidence(self):
        self.plain.write_bytes(row(10, "A"))
        first = self.replay(self.plain)
        for settings in (dict(capacity=3), dict(zone=PACIFIC), dict(source_local=True)):
            with self.subTest(settings=settings), self.assertRaisesRegex(ValueError, "settings"):
                compare_revisions(first, self.replay(self.plain, **settings))
        health, evidence = first
        altered = replace(evidence, evidence_state="no_points")
        with self.assertRaisesRegex(ValueError, "different occurrence"):
            compare_revisions(first, (health, altered))
        other = self.replay(self.plain)
        other[0]["provenance"]["archives"][0]["bytes"] += 1
        with self.assertRaisesRegex(ValueError, "identity"):
            compare_revisions(first, other)

    def test_completed_tail_and_unkeyed_copy_across_stages(self):
        record = row(20, "A")
        late = row(10, "AA")
        self.base.write_bytes(gzip.compress(record))
        self.late.write_bytes(record + late[:-1])
        partial = self.replay(self.base, self.late, source_local=True)
        self.assertEqual(partial[1].reconciliation.sightings["R"], 2)
        self.assertEqual(partial[1].reconciliation.candidates, 1)
        self.assertEqual(partial[0]["provenance"]["observations"]["possible_duplicates"], [0, 1])
        self.assertEqual(partial[0]["provenance"]["archives"][1]["ignored_tail_bytes"], len(late)-1)
        with self.late.open("ab") as stream:
            stream.write(b"\n")
        final = self.replay(self.late, self.base, source_local=True)
        delta = compare_revisions(partial, final)
        self.assertEqual(delta["changed"], 1)
        self.assertEqual(delta["sighting_deltas"]["R"], 2)
        self.assertEqual(delta["candidate_deltas"]["resolved"], 1)
        self.assertEqual(final, self.replay(self.base, self.late, source_local=True))
        self.assertEqual(final[1], self.replay(self.base, self.late)[1])
