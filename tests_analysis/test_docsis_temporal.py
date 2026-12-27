"""Hand-calculated capture evidence from synthetic, finalized 3B.1 results."""

from collections.abc import Mapping
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import fields, is_dataclass, replace
from io import StringIO
from itertools import permutations
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import pandas as pd

from analysis.archive_replay import prepare_archives
from analysis.batch_health import BatchView
from analysis.batch_summary import encode
from analysis.docsis_occurrences import extract_snapshot
from analysis.docsis_reconciliation import reconcile_snapshots
from analysis.docsis_temporal import Threshold, summarize_temporal
from analysis.observation_replay import reconcile
from tests_analysis.test_batch_health import MAC, MIDNIGHT, OTHER, SESSION, sample
from tests_analysis.test_docsis_reconciliation import LINES, PACIFIC, UTC, Y, calendar, evidence, row


START = pd.Timestamp("2025-01-01T00:00:00Z")
ORDINARY = "2024-11-02T08:40Z"
FOLD_0 = "2025-11-02T08:40Z"
FOLD_1 = "2025-11-02T09:40Z"


def stamp(seconds):
    return START + pd.Timedelta(seconds=seconds)


def inputs(records, zone=UTC, **options):
    """Return detached metadata only after verified exit."""
    with evidence(records, zone, **options) as (view, snapshots):
        result = reconcile_snapshots(view, snapshots, zone=zone, capacity=2)
        return result, view.points, dict(manifest=view.manifest, zone=zone, capacity=2)


def compute(records, zone=UTC, **options):
    result, points, settings = inputs(records, zone, **options)
    return summarize_temporal(result, points, **settings)


class TemporalTests(unittest.TestCase):
    def check_family(self, output, content, expected, reference=0):
        family = output.families[reference]
        self.assertEqual(family.reference, reference)
        self.assertEqual(family.earliest_content_capture_utc, stamp(content))
        if expected is None:
            self.assertIsNone(family.thresholds)
            with self.assertRaises(ValueError):
                output.witnesses(reference, 1)
            return
        self.assertEqual(len(family.thresholds), len(expected))
        for k, (time, witnesses) in enumerate(expected, 1):
            self.assertEqual(family.thresholds[k - 1], Threshold(stamp(time), len(witnesses)))
            self.assertEqual(output.witnesses(reference, k), witnesses)

    def test_increasing_decreasing_repeating_and_initial_exports(self):
        for exports, expected in (
                (["A", "AA", "A", "AAA"], [(10, (0,)), (20, (1,)), (40, (3,))]),
                (["AAA", "A", "", "AA"], [(10, (0,))] * 3),
                (["A", "A", "A"], [(10, (0,))]),
                (["AA", "AA", "A"], [(10, (0,))] * 2)):
            with self.subTest(exports=exports):
                actual = compute([row(i * 10, text) for i, text in enumerate(exports, 1)])
                self.check_family(actual, 10, expected)
                self.assertEqual(actual.reconciliation.sightings["R"], sum(map(len, exports)))

    def test_separate_families_despite_same_classification_and_reordering(self):
        a = LINES["A"]
        b = a + "!"
        output = compute([sample(t, ev_log_docsis="\n".join(entries))
                          for t, entries in [(10, [a, a, b]), (20, [b, a, a])]])
        self.assertEqual(output.reconciliation.candidates_by_type, {"T3 timeout": 3})
        self.check_family(output, 10, [(10, (0,))] * 2)
        self.check_family(output, 10, [(10, (0,))], 1)

    def test_regression_ties_and_exact_nanoseconds(self):
        actual = compute([row(30, "AA", seq=1), row(10, "A", seq=2), row(10, "AA", seq=3)])
        self.check_family(actual, 10, [(10, (1, 2)), (10, (2,))])
        fine = compute([row("10.000000002", "AA"), row("10.000000001", "A"),
                        row("10.000000002", "AAA")])
        first = pd.Timestamp("2025-01-01T00:00:10.000000001Z")
        second = pd.Timestamp("2025-01-01T00:00:10.000000002Z")
        family, = fine.families
        self.assertEqual(family.earliest_content_capture_utc, first)
        self.assertEqual(family.thresholds, (Threshold(first, 1), Threshold(second, 2), Threshold(second, 1)))
        self.assertEqual(fine.witnesses(0, 2), (0, 2))

    def test_independent_chains_and_all_input_permutations(self):
        base = [row(10, "A"), row(20, "AA")]
        late = [row(10, "A"), row(30, "A")]
        expected = compute(base, late=late)
        self.check_family(expected, 10, [(10, (0, 2)), (20, (1,))])
        self.assertTrue(all(c.order_ambiguous for c in expected.reconciliation.observations))
        with evidence(base, late=late, local=True) as (view, snapshots):
            for order in permutations(range(4)):
                r = reconcile_snapshots(view, (snapshots[i] for i in order), zone=UTC, capacity=2)
                points = (view.points[i] for i in reversed(order))
                self.assertEqual(summarize_temporal(r, points, manifest=view.manifest,
                                                    zone=UTC, capacity=2), expected)

    def test_shared_positions_and_unkeyed_identical_copies(self):
        keyed = row(10, "AA", seq=1)
        shared = compute([keyed], late=[keyed], twins=True)
        self.assertEqual(shared, compute([keyed], late=[keyed]))
        self.check_family(shared, 10, [(10, (0,))] * 2)
        legacy = row(10, "AA")
        separate = compute([legacy], late=[legacy])
        self.assertTrue(all(o.possible_duplicate for o in separate.reconciliation.observations))
        self.check_family(separate, 10, [(10, (0, 1))] * 2)

    def test_midnight_session(self):
        with TemporaryDirectory() as folder:
            paths = [Path(folder) / f"inform-2025-01-0{i}.jsonl" for i in (1, 2)]
            for i, t in enumerate((MIDNIGHT - 1, MIDNIGHT)):
                paths[i].write_bytes(row(t, "AA", seq=i + 1, time="1735689600"))
            with prepare_archives(reversed(paths), temp_dir=folder) as snapshot:
                view = BatchView(reconcile(snapshot))
                items = (extract_snapshot(view, i, UTC, 2) for i in (0, 1))
                r = reconcile_snapshots(view, items, zone=UTC, capacity=2)
                points, manifest = view.points, view.manifest
        output = summarize_temporal(r, points, manifest=manifest, zone=UTC, capacity=2)
        self.assertEqual(r.sightings["R"], 4)
        self.check_family(output, MIDNIGHT - 1, [(MIDNIGHT - 1, (0,))] * 2)

    def test_gaps_missing_exports_and_restart_leave_one_family(self):
        output = compute([row(10, "AA", seq=1), sample(20, seq=3), sample(30, seq=4, ev_log_docsis=None),
                          row(900, "A", seq=1, session=OTHER, uptime=1),
                          row(910, "AAA", seq=2, session=OTHER)])
        self.assertEqual(output.reconciliation.assumed_capacity, 2)
        self.assertEqual(output.reconciliation.sightings["R"], 6)
        self.check_family(output, 10, [(10, (0,)), (10, (0,)), (910, (4,))])

    def test_local_year_and_nonexistent_wall_time(self):
        rollover = "12-31 23:59:59 T3 timeout"
        gap = "03-09 02:30:00 T3 timeout"
        output = compute([sample(10, time=1735718400, ev_log_docsis=rollover),
                          sample(20, time=1741516800, ev_log_docsis=gap)], PACIFIC)
        resolved, unresolved = output.reconciliation.families
        signature = resolved.supports[0].signature
        self.assertEqual((signature.local_year, signature.event_utc),
                         (2024, pd.Timestamp("2025-01-01T07:59:59Z")))
        self.assertEqual(unresolved.disposition, "U")
        self.check_family(output, 10, [(10, (0,))])
        self.check_family(output, 20, None, 1)

    def test_unresolved_content_precedes_eligible_thresholds(self):
        mixed = compute([row(5, "AAA", time=None), row(20, "A")])
        self.check_family(mixed, 5, [(20, (1,))])
        self.assertEqual(mixed.reconciliation.families[0].unresolved_maximum, 3)
        only = compute([row(10, "A", time=True), row(5, "AAA", time=None)])
        self.assertEqual(only.reconciliation.families[0].disposition, "U")
        self.check_family(only, 5, None)

    def test_no_points_unavailable_empty_and_excluded(self):
        excluded = [sample(0), sample(1, ev_log_docsis=None), row(2, ""),
                    row(3, "AA", modem=None), sample(4, ev_log_docsis="unparsed")]
        for records in ([], excluded[:2], excluded[:3], excluded):
            output = compute(records)
            self.assertEqual(output.families, ())
            self.assertEqual(len(output.reconciliation.observations), len(records))
        mixed = compute(excluded + [row(5, "AA", time=False), row(6, "A")])
        self.assertEqual(mixed.reconciliation.sightings, dict(D=2, P=1, U=2, Q=0, R=1, F=0))
        self.check_family(mixed, 5, [(6, (6,))])

    def test_ambiguous_calendar_preserves_each_provisional_choice(self):
        for clock, folds in ((FOLD_1, [0, 1]), (FOLD_0, [0, 0])):
            output = compute([calendar(10, FOLD_0), calendar(20, clock, 2)], PACIFIC)
            self.check_family(output, 10, [(10, (0,)), (20, (1,))])
            r = output.reconciliation
            self.assertEqual((r.resolved_candidates, r.ambiguous_candidates), (0, 2))
            support, = r.families[0].supports
            self.assertIsNone(support.signature.event_utc)
            self.assertEqual([m.provisional_fold for m in support.members], folds)

    def test_late_evidence_moves_then_extends_then_withdraws_thresholds(self):
        base = [calendar(20, ORDINARY, extra=[Y]), calendar(40, ORDINARY, 2)]
        late = [calendar(10, ORDINARY), calendar(30, ORDINARY, 3), calendar(50, "2026-11-02T09:40Z")]
        original = compute(base, PACIFIC)
        earlier, larger, conflict = [compute(base, PACIFIC, late=late[:i]) for i in (1, 2, 3)]
        self.check_family(original, 20, [(20, (0,)), (40, (1,))])
        self.check_family(earlier, 10, [(10, (2,)), (40, (1,))])
        self.check_family(larger, 10, [(10, (2,)), (30, (3,)), (30, (3,))])
        self.check_family(conflict, 10, None)
        self.check_family(conflict, 20, [(20, (0,))], 1)
        self.assertEqual(conflict.reconciliation.sightings["Q"], 8)
        self.assertEqual(conflict.reconciliation.candidates_by_type, {"T4 timeout": 1})
        self.assertEqual(len({r.reconciliation.batch_id for r in (original, earlier, larger, conflict)}), 4)

    def test_quarantine_includes_unresolved_and_all_competing_supports(self):
        for early, expected in ((5, 5), (30, 10)):
            output = compute([calendar(20, ORDINARY), calendar(10, FOLD_1, 2), calendar(early, None)], PACIFIC)
            self.assertEqual(output.reconciliation.sightings, dict(D=0, P=0, U=1, Q=3, R=0, F=0))
            self.check_family(output, expected, None)

    def test_batch_binding_including_empty_population(self):
        r, points, settings = inputs([row(10, "A")])
        other, foreign, context = inputs([row(11, "A")])
        self.assertEqual(r.observations, other.observations)
        for args in ((r, foreign, settings), (other, points, settings), (r, points, context),
                     (r, foreign, context), (r, points, dict(settings, manifest={}))):
            with self.assertRaises(ValueError):
                summarize_temporal(args[0], args[1], **args[2])
        empty, _, _ = inputs([])
        _, _, with_supplement = inputs([], late=[])
        with self.assertRaises(ValueError):
            summarize_temporal(empty, (), **with_supplement)

    def test_policy_zone_capacity_and_declared_count(self):
        r, points, settings = inputs([row(10, "A")])
        manifest = settings["manifest"]
        for changes in (dict(logical_records=True), dict(logical_records=2),
                        dict(policy_version=True), dict(policy_version=2)):
            altered = dict(manifest, observations=dict(manifest["observations"], **changes))
            with self.assertRaises(ValueError):
                summarize_temporal(r, points, **dict(settings, manifest=altered))
        for changes in (dict(zone=PACIFIC), dict(zone="UTC"), dict(capacity=1), dict(capacity=2.0),
                        dict(policy_version=True), dict(policy_version=2)):
            with self.assertRaises(ValueError):
                summarize_temporal(r, points, **dict(settings, **changes))
        for changes in (dict(observation_policy=True), dict(occurrence_policy=True),
                        dict(observation_policy=2), dict(occurrence_policy=2), dict(assumed_capacity=2.0),
                        dict(assumed_capacity=1), dict(timezone="other"), dict(observations=())):
            with self.assertRaises(ValueError):
                summarize_temporal(replace(r, **changes), points, **settings)

    def test_duplicate_missing_misaligned_and_invalid_points(self):
        r, (a, b), settings = inputs([row(10, "A"), row(20, "AA")])
        for points in ([a], [a, a], [a, b, b], [a, replace(b, index=True)],
                       [a, replace(b, index=-1)], [a, replace(b, index=2)],
                       [a, replace(b, policy_version=True)], [a, replace(b, policy_version=2)],
                       [a, replace(b, device_known=False)], [a, replace(b, order_ambiguous=True)],
                       [a, replace(b, possible_duplicate=True)], [a, replace(b, stamp=pd.NaT)],
                       [a, replace(b, stamp=b.stamp.tz_localize(None))],
                       [a, replace(b, stamp=b.stamp.tz_convert(PACIFIC))]):
            with self.assertRaises(ValueError):
                summarize_temporal(r, points, **settings)
        first, second = r.observations
        for bad in (replace(second, observation=True), first, replace(second, entry_count=1),
                    replace(second, status="empty"), replace(second, order_ambiguous=True)):
            with self.assertRaises(ValueError):
                summarize_temporal(replace(r, observations=(first, bad)), (a, b), **settings)

    def test_invalid_memberships_and_family_references(self):
        r, points, settings = inputs([row(10, "AA"), row(20, "A")])
        family, = r.families
        support, = family.supports
        a, b = support.members
        split = (replace(a, ordinals=(0,)), replace(a, ordinals=(1,)), b)
        for members in ((), (a,), split, (a, replace(b, observation=True)),
                        (a, replace(b, observation=-1)), (a, replace(b, observation=2)),
                        (a, replace(b, ordinals=())), (a, replace(b, ordinals=(1,))),
                        (a, replace(b, ordinals=(False,))), (replace(a, ordinals=(0, 0)), b)):
            bad = replace(family, supports=(replace(support, members=members),))
            with self.assertRaises(ValueError):
                summarize_temporal(replace(r, families=(bad,)), points, **settings)
        for bad in (replace(r, resolved_candidates=3), replace(r, ambiguous_candidates=1),
                    replace(r, ambiguous_candidates=False),
                    replace(r, families=(replace(family, reference=False),)),
                    replace(r, families=(replace(family, reference=1),))):
            with self.assertRaises(ValueError):
                summarize_temporal(bad, points, **settings)

    def test_bound_witness_lookup_and_compact_ties(self):
        output = compute([row(10, "AAA", seq=i) for i in (1, 2, 3)])
        self.check_family(output, 10, [(10, (0, 1, 2))] * 3)
        self.assertEqual([f.name for f in fields(Threshold)], ["capture_utc", "witness_count"])
        for key in ((False, 1), (1, 1), (-1, 1), (0, True), (0, 1.0), (0, 0), (0, -1), (0, 4)):
            with self.assertRaises(ValueError):
                output.witnesses(*key)

    def test_detached_private_result_and_no_reinterpretation(self):
        r, points, settings = inputs([row(10, "A", seq=1, time=["private-clock"]),
                                      row(20, "A", seq=2), sample(30, ev_log_docsis="private-unparsed")])
        output = StringIO()
        with redirect_stdout(output), redirect_stderr(output), \
                patch("analysis.docsis_reconciliation.resolve_timestamp", side_effect=AssertionError), \
                patch.object(BatchView, "document", side_effect=AssertionError):
            result = summarize_temporal(r, points, **settings)
            self.assertIs(result.reconciliation, r)
            self.assertEqual(result.attribution_policy, 1)
            settings["manifest"].clear()
            self.check_family(result, 10, [(20, (1,))])
            with self.assertRaises(TypeError):
                encode(result)
            with self.assertRaises(ValueError) as error:
                summarize_temporal(r, points, **settings)
        self.assertEqual(output.getvalue(), "")

        def check_detached(value):
            if is_dataclass(value):
                for f in fields(value):
                    check_detached(getattr(value, f.name))
            elif isinstance(value, tuple):
                for item in value:
                    check_detached(item)
            elif isinstance(value, Mapping):
                self.assertNotIsInstance(value, dict)
                for item in value.items():
                    check_detached(item)
            else:
                self.assertIn(type(value), (bool, int, str, pd.Timestamp, type(None)))
                if isinstance(value, str):
                    for marker in (MAC, SESSION, "private-message", "private-clock", "private-unparsed"):
                        self.assertNotIn(marker, value)

        check_detached((result, repr(result), str(error.exception)))
