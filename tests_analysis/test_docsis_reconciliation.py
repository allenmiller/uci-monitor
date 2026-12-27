"""Hand-calculated 3B.1 fixtures. Only the abstract bridge bypasses the resolver."""

from collections.abc import Mapping
from contextlib import contextmanager, redirect_stdout, redirect_stderr
from dataclasses import fields, is_dataclass, replace
from decimal import Decimal
import gzip
from io import StringIO
from itertools import permutations
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zoneinfo import ZoneInfo

import pandas as pd

from analysis.archive_replay import prepare_archives
from analysis.batch_health import BatchView
from analysis.docsis_occurrences import Content, SnapshotEvidence, extract_snapshot
from analysis.docsis_reconciliation import (Classification, Membership, Signature, _finalize,
                                             reconcile_snapshots)
from analysis.observation_replay import reconcile
from tests_analysis.test_batch_health import DAY, MAC, SESSION, sample


UTC = ZoneInfo("UTC")
PACIFIC = ZoneInfo("America/Los_Angeles")
WALL = "01-01 00:00:00"
LINES = {name: f"{WALL} {msg}" for name, msg in zip("ABCD", (
    "T3 timeout private-message", "T4 timeout", "SYNC lost", "Other ranging"))}
X = "11-02 01:30:00 T3 timeout"
Y = "11-02 01:30:00 T4 timeout"


def row(i, text, **fields):
    return sample(i, ev_log_docsis="\n".join(LINES[k] for k in text), **fields)


def calendar(i, reference, count=1, extra=()):
    clock = int(pd.Timestamp(reference).timestamp()) if reference else None
    return sample(i, time=clock, ev_log_docsis="\n".join([X] * count + list(extra)))


@contextmanager
def evidence(records, zone=UTC, *, late=None, local=False, twins=False):
    with TemporaryDirectory() as folder:
        root = Path(folder)
        base = root / f"inform-{DAY}.jsonl"
        raw = b"".join(records)
        base.write_bytes(raw)
        paths = [base]
        if twins or late is not None:
            gz = root / f"inform-{DAY}.jsonl.gz"
            gz.write_bytes(gzip.compress(raw))
            paths = [base, gz] if twins else [gz]
        if late is not None:
            path = root / f"inform-{DAY}.late.jsonl"
            path.write_bytes(b"".join(late))
            paths.append(path)
        with prepare_archives(paths, temp_dir=root) as snapshot:
            view = BatchView(reconcile(snapshot, source_local=local))
            yield view, tuple(extract_snapshot(view, i, zone, 2) for i in range(len(view.points)))


def compute(records, zone=UTC, **options):
    with evidence(records, zone, **options) as (view, snapshots):
        return reconcile_snapshots(view, snapshots, zone=zone, capacity=2)


def memberships(result):
    """Expand detached references for tests only. Reject duplicate assignments."""
    found = {}

    def add(member, disposition):
        for ordinal in member.ordinals:
            key = member.observation, ordinal
            if key in found:
                raise AssertionError("Repeated membership")
            found[key] = disposition

    for exclusion in result.exclusions:
        add(exclusion.member, exclusion.disposition)
    for family in result.families:
        for member in family.unresolved:
            add(member, "U")
        for support in family.supports:
            for member in support.members:
                add(member, family.disposition)
    return found


class ReconciliationTests(unittest.TestCase):
    def test_hand_calculated_multiplicities_and_replacements(self):
        for exports, expected in (
                (["A", "A", "A"], [1]), (["A", "AA", "AAA"], [3]),
                (["AAA", "AA", "A"], [3]), (["AA", "A", "", "AA", "AAA"], [3]),
                (["A", "", "A"], [1]), (["ABC", "BCD"], [1, 1, 1, 1]),
                (["ABC", "CBA"], [1, 1, 1]), (["AB", "CD"], [1, 1, 1, 1]),
                (["AB"], [1, 1]), (["AAB", "ABA"], [2, 1])):
            with self.subTest(exports=exports):
                r = compute([row(i, text) for i, text in enumerate(exports)])
                self.assertEqual([g.candidates for g in r.families], expected)
                self.assertEqual(r.candidates, sum(expected))
                self.assertEqual(r.sightings["R"], sum(map(len, exports)))
                self.assertEqual(memberships(r), {(i, j): "R" for i, text in enumerate(exports)
                                                  for j in range(len(text))})
                self.assertEqual(sum(r.candidates_by_type.values()), r.candidates)

    def test_entry_reordering_and_exact_message_semantics(self):
        a = f"{WALL} [Notice] CM-STATUS Event Type Code: 16; Chan ID: 0; tail"
        b = a + "!"
        for lines, expected in (((a, b, a), (0, 2)), ((b, a, a), (1, 2))):
            r = compute([sample(0, ev_log_docsis="\n".join(lines))])
            self.assertEqual(r.candidates_by_type, {"CM-STATUS 16": 3})
            self.assertEqual(len(r.families), 2)
            first, second = r.families
            self.assertEqual(first.classification, second.classification)
            self.assertEqual(first.classification.docsis_channel_id, 0)
            self.assertIsNone(first.classification.profile_id)
            double, = [f for f in r.families if f.candidates == 2]
            self.assertEqual(double.supports[0].members[0].ordinals, expected)

    def test_coverage_and_empty_populations(self):
        gaps = [sample(1), sample(2, ev_log_docsis=None), row(3, "")]
        for records in ([], gaps):
            r = compute(records)
            self.assertEqual((r.candidates, r.families, sum(r.sightings.values())), (0, (), 0))
            self.assertEqual(len(r.observations), len(records))
        r = compute([row(0, "A"), *gaps, row(1000, "A")])
        self.assertEqual([(o.status, o.entry_count) for o in r.observations[1:4]],
                         [("missing", None), ("invalid", None), ("empty", 0)])
        self.assertEqual((r.candidates, memberships(r)), (1, {(0, 0): "R", (4, 0): "R"}))

    def test_unknown_device_and_unparsed_precedence(self):
        r = compute([row(0, "A"), row(1, "AA", modem=None), sample(2, modem=None, ev_log_docsis="bad"),
                     sample(3, ev_log_docsis="bad\nbad")])
        self.assertEqual(r.sightings, dict(D=3, P=2, U=0, Q=0, R=1, F=0))
        self.assertEqual([x.member.ordinals for x in r.exclusions], [(0, 1), (0,), (0, 1)])
        self.assertEqual(r.candidates, 1)

    def test_unknown_clock_multiplicity_separate_from_candidates(self):
        r = compute([row(0, "A"), row(1, "AAA", time=None), row(2, "A")])
        family, = r.families
        self.assertEqual((family.observed_maximum, family.unresolved_maximum, family.candidates), (3, 3, 1))
        self.assertEqual((r.sightings["R"], r.sightings["U"]), (2, 3))
        self.assertEqual(family.unresolved[0].ordinals, (0, 1, 2))

    def test_inadmissible_clocks_and_preserved_boolean_sighting(self):
        missing = json.loads(row(0, "A"))
        del missing["document"]["time"]
        invalid = [None, "bad", "NaN", "inf", {}, [], False, True]
        records = [(json.dumps(missing) + "\n").encode()]
        records.extend(row(i, "A", time=value) for i, value in enumerate(invalid, 1))
        r = compute(records)
        self.assertEqual([o.clock_status for o in r.observations], ["missing"] + ["invalid"] * 8)
        g, = r.families
        self.assertEqual((g.disposition, g.candidates, r.sightings["U"]), ("U", None, 9))
        self.assertEqual([m.parsing for m in g.unresolved[-2:]], ["resolved", "resolved"])
        with evidence([row(0, "A", time="bad")]) as (view, snapshots):
            for value in (float("inf"), Decimal("NaN"), 10**400):
                changed = replace(snapshots[0], device_time=value)
                self.assertEqual(reconcile_snapshots(view, [changed], zone=UTC, capacity=2).sightings["U"], 1)

    def test_ambiguous_folds_no_utc_attribution(self):
        early = calendar(0, "2025-11-02T08:40Z", 2)
        for t, folds in (("08", [0, 0]), ("09", [0, 1])):
            r = compute([early, calendar(1, f"2025-11-02T{t}:40Z")], PACIFIC)
            g, = r.families
            support, = g.supports
            self.assertEqual((support.signature.local_year, support.signature.event_utc), (2025, None))
            self.assertEqual([m.provisional_fold for m in support.members], folds)
            self.assertEqual((g.disposition, r.sightings["F"], r.resolved_candidates,
                              r.ambiguous_candidates), ("F", 3, 0, 2))

    def test_calendar_rollover_uses_local_year_and_spring_gap_is_unresolved(self):
        old = "12-31 23:59:59 T3 timeout"
        gap = "03-09 02:30:00 T3 timeout"
        r = compute([sample(0, time="1735718400", ev_log_docsis=old),
                     sample(1, time="1735718401", ev_log_docsis=old),
                     sample(2, time=int(pd.Timestamp("2025-03-09T10:40Z").timestamp()), ev_log_docsis=gap)],
                    PACIFIC)
        g, unresolved = r.families
        sig = g.supports[0].signature
        self.assertEqual((sig.local_year, sig.event_utc), (2024, pd.Timestamp("2025-01-01T07:59:59Z")))
        self.assertEqual((g.candidates, unresolved.disposition), (1, "U"))

    def test_conflicting_years_mixed_fold_and_unresolved_diagnostics(self):
        records = [calendar(0, "2024-11-02T08:40Z", 2), calendar(1, "2025-11-02T08:40Z"),
                   calendar(2, "2026-11-02T09:40Z"), calendar(3, None, 3)]
        with evidence(records, PACIFIC) as (view, snapshots):
            r = reconcile_snapshots(view, snapshots, zone=PACIFIC, capacity=2)
            # Real calendar conflicts, including all permutations of the three usable inputs.
            for order in permutations(snapshots):
                self.assertEqual(reconcile_snapshots(view, iter(order), zone=PACIFIC, capacity=2), r)
        g, = r.families
        self.assertEqual((g.disposition, g.observed_maximum, g.candidates, g.unresolved_maximum),
                         ("Q", 3, None, 3))
        self.assertEqual([(s.signature.local_year, s.signature.kind, s.maximum,
                           s.members[0].observation) for s in g.supports],
                         [(2024, "R", 2, 0), (2025, "F", 1, 1), (2026, "R", 1, 2)])
        self.assertEqual(g.unresolved[0].observation, 3)
        self.assertEqual((r.sightings["Q"], r.sightings["U"], r.candidates), (4, 3, 0))

    def test_late_conflict_withdraws_only_affected_family(self):
        ref = "2024-11-02T08:40Z"
        base = [calendar(0, ref, 2, [Y]), calendar(1, ref, 1, [Y])]
        late = [calendar(2, ref, 3, [Y])]
        conflict = calendar(3, "2026-11-02T09:40Z")
        initial = compute(base, PACIFIC)
        extended = compute(base, PACIFIC, late=late)
        revised = compute(base, PACIFIC, late=late + [conflict])
        self.assertEqual([r.candidates for r in (initial, extended, revised)], [3, 4, 1])
        self.assertEqual(revised.candidates_by_type, {"T4 timeout": 1})
        self.assertEqual(revised.sightings, dict(D=0, P=0, U=0, Q=7, R=3, F=0))
        self.assertEqual(revised.families[0].observed_maximum, 3)

    def test_abstract_bridge_is_never_a_single_qualified_signature(self):
        # Policy only. A real fold cannot generate two resolved singletons under
        # one zone. Model the labels {early}, {early, late}, {late} after validation.
        labels = (Signature("R", 2025, pd.Timestamp("2025-11-02T08:30Z")),
                  Signature("F", 2025, None),
                  Signature("R", 2025, pd.Timestamp("2025-11-02T09:30Z")))
        classification = Classification("T3 timeout", None, None, None, None, None)
        for order in permutations(range(3)):
            members = {labels[i]: [Membership(i, (0,), "ambiguous" if i == 1 else "resolved",
                                             0 if i == 1 else None)] for i in order}
            group, = _finalize({"abstract": (classification, members)})
            self.assertEqual(tuple(s.signature for s in group.supports), labels)
            self.assertEqual((group.disposition, group.candidates), ("Q", None))
            self.assertIsNone(group.unique_minimum_assignment)
            self.assertIsNone(group.unique_permissible_assignment)

    def test_wrong_fold_or_ambiguity_is_malformed_evidence(self):
        with evidence([calendar(0, "2025-11-02T08:40Z")], PACIFIC) as (view, items):
            item, = items
            line, = item.sightings
            for changed in (replace(line, status="resolved"),
                            replace(line, event_utc=pd.Timestamp("2025-11-02T09:30Z"))):
                with self.assertRaises(ValueError):
                    reconcile_snapshots(view, [replace(item, sightings=(changed,))], zone=PACIFIC, capacity=2)

    def test_case_order_and_iterator_failure(self):
        with evidence([row(0, "AB"), row(1, "AA"), row(2, "C", modem=None)]) as (view, items):
            expected = reconcile_snapshots(view, items, zone=UTC, capacity=2)
            for ordering in permutations(items):
                self.assertEqual(reconcile_snapshots(view, iter(ordering), zone=UTC, capacity=2), expected)

            def fail_after_last():
                yield from items
                raise RuntimeError("synthetic failure")

            with self.assertRaises(RuntimeError):
                reconcile_snapshots(view, fail_after_last(), zone=UTC, capacity=2)

    def test_sessions_gaps_restart_and_regression_do_not_split(self):
        r = compute([row(3, "A", seq=1), row(2, "A", seq=2, uptime=0),
                     row(500, "A", seq=1, session="cccccccc-0000-4000-8000-000000000003")])
        self.assertEqual((r.candidates, r.sightings["R"]), (1, 3))

    def test_independent_sources_and_local_option(self):
        base, late = [row(0, "A"), row(1, "AA")], [row(2, "AA"), row(3, "A")]
        r = compute(base, late=late)
        self.assertEqual(r, compute(base, late=late, local=True))
        self.assertTrue(all(o.order_ambiguous for o in r.observations))
        self.assertEqual((r.sightings["R"], r.candidates), (6, 2))

    def test_shared_positions_twins_and_legacy_copies(self):
        keyed = row(0, "AA", seq=1)
        one = compute([keyed])
        self.assertEqual(one, compute([keyed], twins=True))
        shared = compute([keyed], late=[keyed, keyed], local=True)
        self.assertEqual((len(shared.observations), shared.sightings["R"], shared.candidates), (1, 2, 2))
        legacy = row(0, "A")
        repeated = compute([legacy, legacy])
        self.assertTrue(all(o.possible_duplicate for o in repeated.observations))
        self.assertEqual((repeated.sightings["R"], repeated.candidates), (2, 1))

    def test_population_and_configuration_rejections(self):
        with evidence([row(0, "A"), row(1, "A")]) as (view, items):
            a, b = items
            for bad in ([], [a], [a, a], [a, b, b], [a, replace(b, zone=PACIFIC)],
                        [a, replace(b, assumed_capacity=True)], [a, replace(b, assumed_capacity=3)]):
                with self.assertRaises(ValueError):
                    reconcile_snapshots(view, bad, zone=UTC, capacity=2)
            for changes in (dict(index=-1), dict(index=True), dict(index=2), dict(batch_id="wrong"),
                            dict(policy_version=2), dict(device_known=False)):
                with self.assertRaises(ValueError):
                    reconcile_snapshots(view, [a, replace(b, point=replace(b.point, **changes))],
                                        zone=UTC, capacity=2)
            for version in (1.0, True, 2):
                with self.assertRaises(ValueError):
                    reconcile_snapshots(view, items, zone=UTC, capacity=2, policy_version=version)
            view.manifest["observations"]["logical_records"] = 1
            with self.assertRaises(ValueError):
                reconcile_snapshots(view, items, zone=UTC, capacity=2)

    def test_contradictory_snapshot_rejections(self):
        with evidence([row(0, "A")]) as (view, items):
            item, = items
            for changes in (dict(entry_count=True), dict(entry_count=0), dict(status="missing"),
                            dict(status="empty"), dict(status="invalid"), dict(status="other"),
                            dict(sightings=()), dict(multiplicities={}),
                            dict(multiplicities={item.sightings[0].content: True})):
                with self.assertRaises(ValueError):
                    reconcile_snapshots(view, [replace(item, **changes)], zone=UTC, capacity=2)

    def test_contradictory_sighting_rejections(self):
        with evidence([row(0, "A")]) as (view, items):
            item, = items
            s, = item.sightings
            for changes in (dict(ordinal=False), dict(ordinal=1), dict(status="unresolved", event_utc=None),
                            dict(status="ambiguous"), dict(event_utc=None), dict(local_timestamp=None),
                            dict(local_timestamp="01-02 00:00:00"), dict(event_type="secret-field"),
                            dict(event_utc=s.event_utc.tz_localize(None)),
                            dict(event_utc=s.event_utc + pd.Timedelta(seconds=1)),
                            dict(content=replace(s.content, clock="23:00:00"))):
                line = replace(s, **changes)
                invalid = replace(item, sightings=(line,), multiplicities={line.content: 1})
                with self.assertRaises(ValueError) as failure:
                    reconcile_snapshots(view, [invalid], zone=UTC, capacity=2)
                self.assertNotIn("secret", str(failure.exception))
            with self.assertRaises(ValueError):
                reconcile_snapshots(view, [replace(item, device_time=None)], zone=UTC, capacity=2)

    def test_detached_allowlist_and_mutable_clock_ownership(self):
        raw = {"secret-clock": ["private-compound"]}
        records = [row(0, "A", seq=1, time=raw), sample(1, ev_log_docsis="private-unparsed"),
                   row(2, "A", modem=None), row(3, "A")]
        output = StringIO()
        with evidence(records) as (view, items), redirect_stdout(output), redirect_stderr(output):
            r = reconcile_snapshots(view, items, zone=UTC, capacity=2)
            before = repr(r)
            items[0].device_time["secret-clock"].append("later")
            self.assertEqual(before, repr(r))
        self.assertEqual(output.getvalue(), "")

        def inspect(value):
            self.assertNotIsInstance(value, (Content, SnapshotEvidence, list, dict))
            if is_dataclass(value):
                for f in fields(value):
                    inspect(getattr(value, f.name))
            elif isinstance(value, tuple):
                for item in value:
                    inspect(item)
            elif isinstance(value, Mapping):
                for pair in value.items():
                    inspect(pair)
            else:
                self.assertIn(type(value), (int, bool, str, pd.Timestamp, type(None)))
                for token in ("private-", "secret-clock", "later", MAC, SESSION):
                    self.assertNotIn(token, str(value))

        inspect(r)
        self.assertEqual(r.sightings, dict(D=1, P=1, U=1, Q=0, R=1, F=0))
