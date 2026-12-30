"""Synthetic 3E.1 aggregate expectations independent of the projection."""

from dataclasses import replace
from datetime import timedelta
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from analysis.batch_health import analyze_batch_with_occurrences
from analysis.batch_summary import encode
from analysis.occurrence_summary import project_occurrences
from tests_analysis.test_batch_health import DAY, MAC, MIDNIGHT, SESSION, sample
from tests_analysis.test_docsis_reconciliation import PACIFIC, UTC, calendar, row
from tests_analysis.test_docsis_temporal import FOLD_0, FOLD_1, ORDINARY


class ProjectionTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))

    def pair(self, records, *, zone=UTC, late=None, other_days=(), local=False):
        paths = []

        def write(day, suffix, rows):
            path = self.root / f"inform-{DAY + timedelta(days=day)}.{suffix}"
            data = b"".join(rows)
            path.write_bytes(gzip.compress(data) if suffix.endswith(".gz") else data)
            paths.append(path)

        write(0, "jsonl" if late is None else "jsonl.gz", records)
        if late is not None:
            write(0, "late.jsonl", late)
        for day, rows in other_days:
            write(day, "jsonl", rows)
        return analyze_batch_with_occurrences(paths, zone=zone, capacity=2,
                                              temp_dir=self.root, source_local=local)

    def project(self, *args, **kwargs):
        return project_occurrences(*self.pair(*args, **kwargs))

    def test_local_midnight_year_and_multiplicity(self):
        a = "12-31 23:59:00 T3 timeout"
        b = "01-01 00:00:00 T4 timeout"
        midnight = 8 * 3600
        p = self.project([sample(midnight + 60, ev_log_docsis=a),
                          sample(midnight + 300, ev_log_docsis=f"{a}\n{b}\n{b}"),
                          sample(midnight + 420, ev_log_docsis=b)], zone=PACIFIC)
        self.assertEqual(p["timezone"], "America/Los_Angeles")
        self.assertEqual(p["sightings"], dict(D=0, P=0, U=0, Q=0, R=5, F=0))
        self.assertEqual(p["by_type"], {"T3 timeout": 1, "T4 timeout": 2})
        self.assertEqual(p["resolved_days"], {
            "2024-12-31": dict(total=1, by_type={"T3 timeout": 1}),
            "2025-01-01": dict(total=2, by_type={"T4 timeout": 2})})
        self.assertEqual(list(p["observation_days"]), ["2025-01-01"])
        self.assertEqual(p["resolved_span"], dict(carry_in=3, in_span=0, after_span=0))
        self.assertEqual(p["initial"], dict(state="available", eligible=dict(R=1, F=0)))
        self.assertEqual(p["qualifications"], dict(tied_thresholds=0, multiplicity_above_one_families=1,
                                                  nonunique_assignment_families=2,
                                                  nonunique_minimum_families=1))

    def test_repeated_export_across_local_midnight(self):
        before = "12-31 23:59:59 T3 timeout"
        after = "01-01 00:00:00 T3 timeout"
        p = self.project([sample(28799, ev_log_docsis=before),
                          sample(28800, ev_log_docsis=f"{before}\n{after}")], zone=PACIFIC)
        self.assertEqual(list(p["observation_days"]), ["2024-12-31", "2025-01-01"])
        self.assertEqual([d["total"] for d in p["resolved_days"].values()], [1, 1])
        self.assertEqual(p["resolved_span"], dict(carry_in=0, in_span=2, after_span=0))
        self.assertEqual(p["sightings"]["R"], 3)

    def test_resolved_and_ambiguous_same_classification(self):
        p = self.project([calendar(10, FOLD_0, 2, extra=("11-02 00:05:00 T3 timeout",))],
                         zone=PACIFIC)
        self.assertEqual(p["by_type"], {"T3 timeout": 3})
        self.assertEqual(p["ambiguous_by_type"], {"T3 timeout": 2})
        self.assertEqual(p["resolved_days"], {"2025-11-02": dict(total=1, by_type={"T3 timeout": 1})})
        self.assertEqual(p["initial"]["eligible"], dict(R=1, F=2))

    def test_inclusive_endpoints_and_after_span(self):
        p = self.project([row(0, "A"), sample(10, ev_log_docsis=(
            "01-01 00:00:10 T4 timeout\n01-01 00:00:11 T4 timeout"))])
        self.assertEqual(p["resolved_span"], dict(carry_in=0, in_span=2, after_span=1))
        self.assertEqual(p["initial"]["eligible"], dict(R=1, F=0))
        self.assertEqual(p["resolved_days"]["2025-01-01"]["total"], 3)
        self.assertEqual(self.project([row(0, "A")])["resolved_span"]["in_span"], 1)
        self.assertEqual(self.project([row("0.000000001", "A")])["resolved_span"]["carry_in"], 1)

    def test_initial_is_fixed_acquisition_even_across_regression(self):
        p = self.project([row(10, "A"), row(0, "AAB")])
        self.assertEqual(p["initial"]["eligible"], dict(R=1, F=0))
        self.assertEqual(p["resolved_span"], dict(carry_in=0, in_span=3, after_span=0))
        self.assertEqual(p["observation_days"]["2025-01-01"]["earliest_utc"].second, 0)

    def test_unordered_starts_and_tied_thresholds(self):
        p = self.project([row(10, "AA")], late=[row(10, "A")])
        self.assertEqual(p["initial"], dict(state="order_ambiguous", eligible=None))
        self.assertEqual(p["qualifications"]["tied_thresholds"], 1)
        self.assertEqual(p["observation_days"]["2025-01-01"]["order_ambiguous"], 2)
        self.assertEqual(p["candidates"], 2)

    def test_fall_fold_never_supplies_resolved_day_or_span(self):
        p = self.project([calendar(10, FOLD_0), calendar(20, FOLD_1, 2)], zone=PACIFIC)
        self.assertEqual(p["initial"]["eligible"], dict(R=0, F=1))
        self.assertEqual(p["sightings"]["F"], 3)
        self.assertEqual(p["candidates"], 2)
        self.assertEqual(p["ambiguous"], 2)
        self.assertEqual(p["ambiguous_by_type"], {"T3 timeout": 2})
        self.assertEqual(p["resolved_days"], {})
        self.assertEqual(p["resolved_span"], dict(carry_in=0, in_span=0, after_span=0))

    def test_spring_gap_unresolved_and_valid_sides(self):
        # Pacific March 9 starts at 08 UTC. The clock jumps at 10 UTC.
        day = 67
        t = day * MIDNIGHT + 10 * 3600
        lines = "03-09 01:59:59 T3 timeout\n03-09 02:30:00 T3 timeout\n03-09 03:00:00 T3 timeout"
        p = self.project([], zone=PACIFIC, other_days=[(day, [row(t - 1, ""), sample(t, ev_log_docsis=lines)])])
        self.assertEqual(p["resolved_days"], {"2025-03-09": dict(total=2, by_type={"T3 timeout": 2})})
        self.assertEqual(p["sightings"]["U"], 1)
        self.assertEqual(p["resolved_span"]["in_span"], 2)

    def test_supplement_withdraws_prior_qualification_including_initial(self):
        base = [calendar(10, ORDINARY, 2)]
        prior = self.project(base, zone=PACIFIC)
        self.assertEqual(prior["resolved"], 2)
        self.assertEqual(prior["initial"]["eligible"]["R"], 2)
        p = self.project(base, late=[calendar(5, FOLD_0)], zone=PACIFIC)
        self.assertEqual(p["sightings"]["Q"], 3)
        self.assertEqual(p["families"]["Q"], 1)
        self.assertEqual(p["excluded_sightings"], 3)
        self.assertEqual(p["candidates"], 0)
        self.assertEqual(p["resolved_days"], {})
        self.assertEqual(p["by_type"], {})
        self.assertEqual(p["evidence_state"], "no_eligible_family")
        fixed = self.project(base + [calendar(15, FOLD_0)], zone=PACIFIC)
        self.assertEqual(fixed["initial"]["eligible"], dict(R=0, F=0))

    def test_missing_day_and_incomplete_logs(self):
        p = self.project([sample(0), sample(1, ev_log_docsis=None), row(2, "")],
                         other_days=[(2, [row(2 * MIDNIGHT, "AA")])])
        # Independent archives do not imply acquisition order across the gap.
        self.assertEqual(p["initial"], dict(state="order_ambiguous", eligible=None))
        self.assertEqual(list(p["observation_days"]), ["2025-01-01", "2025-01-03"])
        first, last = p["observation_days"].values()
        self.assertEqual([first[k] for k in ("points", "missing", "invalid", "empty", "populated")],
                         [3, 1, 1, 1, 0])
        self.assertEqual(last["at_or_above_capacity"], 1)
        self.assertEqual(list(p["resolved_days"]), ["2025-01-01"])

    def test_unavailable_empty_and_exclusions(self):
        for rows, state, initial in [
                ([], "no_points", "no_points"),
                ([sample(0), row(1, "A", time=None)], "no_eligible_family", "missing"),
                ([sample(1, ev_log_docsis=None)], "no_available_logs", "invalid"),
                ([row(1, "")], "empty_logs_only", "available"),
                ([row(1, "A", modem=None)], "no_eligible_family", "unknown_device")]:
            with self.subTest(state=state):
                p = self.project(rows)
                self.assertEqual(p["evidence_state"], state)
                self.assertEqual(p["candidates"], 0)
                self.assertEqual(p["initial"]["state"], initial)
                self.assertEqual(p["initial"]["eligible"], dict(R=0, F=0) if initial == "available" else None)
        p = self.project([row(0, "AA", time=True), row(1, "A"), sample(2, ev_log_docsis="private"),
                          row(3, "B", modem=None)])
        self.assertEqual(p["sightings"], dict(D=1, P=1, U=2, Q=0, R=1, F=0))
        self.assertEqual(p["excluded_sightings"], 4)
        self.assertEqual(p["observation_days"]["2025-01-01"]["invalid_clock"], 1)
        self.assertEqual(p["initial"]["eligible"]["R"], 0)
        self.assertEqual(p["candidates"], 1)

    def test_private_projection_and_duplicate_invariance(self):
        one = row(1, "AA", seq=1)
        p = self.project([one])
        self.assertEqual(p, self.project([one], late=[one], local=True))
        copies = self.project([row(1, "A")], late=[row(1, "A")])
        self.assertEqual(copies["observation_days"]["2025-01-01"]["possible_duplicate"], 2)
        self.assertEqual(copies["candidates"], 1)
        rendered = json.dumps(encode(p), allow_nan=False)
        for marker in ("private-message", MAC, SESSION, "ordinals", "reference", "witness", "1735689601"):
            self.assertNotIn(marker, rendered)

    def test_reject_mismatched_context_coverage_thresholds_and_totals(self):
        health, evidence = self.pair([row(0, "AA")])
        foreign, _ = self.pair([row(0, "BB")])
        with self.assertRaisesRegex(ValueError, "context"):
            project_occurrences(foreign, evidence)
        temporal = evidence.temporal
        family, = temporal.families
        wrong = replace(temporal, families=(replace(family, thresholds=()),))
        with self.assertRaisesRegex(ValueError, "thresholds"):
            project_occurrences(health, replace(evidence, temporal=wrong))
        result = replace(evidence.reconciliation, candidates_by_type={"Other": 2})
        with self.assertRaisesRegex(ValueError, "totals"):
            project_occurrences(health, replace(evidence, temporal=replace(temporal, reconciliation=result)))
        health["observations"]["docsis"]["nonblank_lines"] = 1
        with self.assertRaisesRegex(ValueError, "coverage"):
            project_occurrences(health, evidence)
