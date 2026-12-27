"""Synthetic observation identity, partial order and continuity checks."""

from datetime import date, timedelta
from decimal import Decimal
import gzip
from itertools import combinations, pairwise, permutations
import json
from pathlib import Path
import tempfile
import unittest

from analysis.archive_replay import prepare_archives, ReplayError
from analysis.observation_replay import Position, _order, reconcile


DAY = date(2025, 1, 1)
EPOCH = 1735689600
MIDNIGHT = 86400
MODEM = "02:00:00:00:00:ab"
COLLECTOR = "aaaabbbb-0000-4000-8000-000000000001"
SESSION = "bbbbcccc-0000-4000-8000-000000000002"
OTHER = "ccccdddd-0000-4000-8000-000000000003"
PRIVATE = "synthetic-only-value"


def record(second=0, *, modem=MODEM, **fields):
    stamp = str(Decimal(EPOCH) + Decimal(second))
    envelope = dict(capture=dict(timestamp=stamp, frame=1, tcp_stream=1, **fields),
                    document=dict(text=PRIVATE, reading=1.25))
    if modem is not None:
        envelope["header"] = {"mac": modem}
    return (json.dumps(envelope) + "\n").encode()


def modern(seq, second=0, *, session=SESSION, collector=COLLECTOR, modem=MODEM):
    return record(second, modem=modem, collector_id=collector,
                  session_id=session, session_sequence=seq)


class ObservationTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def write(self, data, day=0, form="jsonl"):
        path = self.root / f"inform-{DAY + timedelta(days=day)}.{form}"
        path.write_bytes(gzip.compress(data) if form == "jsonl.gz" else data)
        return path

    def split(self, base, late):
        return self.write(base, form="jsonl.gz"), self.write(late, form="late.jsonl")

    def prepare(self, *paths, **options):
        return prepare_archives(paths, temp_dir=self.root, **options)

    def reject(self, *paths, reason):
        with self.assertRaisesRegex(ReplayError, reason) as caught:
            with self.prepare(*paths) as snapshot:
                reconcile(snapshot)
        self.assertTrue(snapshot._spool.closed)
        for value in (str(self.root), MODEM, SESSION, COLLECTOR, OTHER, PRIVATE):
            self.assertNotIn(value, str(caught.exception))

    def test_full_envelope_precision_and_positions(self):
        a = modern(1, "0.123456789987")
        b = modern(2, 1).replace(b"\n", b"\r\n")
        path = self.write(a + b + b"tail")
        with self.prepare(path) as snapshot:
            replay = reconcile(snapshot)
            first, second = replay
            self.assertEqual(first.identity, "identified")
            self.assertEqual(first.stamp.value, EPOCH * 10**9 + 123456789)
            self.assertEqual(first.envelope["capture"]["timestamp"], "1735689600.123456789987")
            self.assertEqual(first.envelope["document"]["reading"], Decimal("1.25"))
            self.assertEqual((first.modem, first.collector_id, first.session_id, first.session_sequence),
                             (MODEM, COLLECTOR, SESSION, 1))
            self.assertEqual(second.positions, (Position(0, 2, len(a), len(b)),))
            self.assertEqual(snapshot.archives[second.positions[0].source].day, DAY)
            self.assertEqual(second.raw, b)
            self.assertEqual([x.continuity for x in replay], ["initial", "session"])
            self.assertNotIn(PRIVATE, repr(first))
            self.assertNotIn(MODEM, repr(first))
        self.assertEqual(path.read_bytes(), a + b + b"tail")

    def test_malformed_capture_fields(self):
        for field in ("session_id", "collector_id"):
            for bad in (None, False, 1, PRIVATE, SESSION.upper(), SESSION.replace("-", ""),
                        SESSION.replace("-4000-", "-1000-"), SESSION.replace("-8000-", "-0000-")):
                with self.subTest(field=field, value=bad):
                    self.reject(self.write(record(**{field: bad})), reason=field)
        for bad in (None, False, True, 0, -1, 1.0, "1"):
            with self.subTest(sequence=bad):
                self.reject(self.write(record(session_sequence=bad)), reason="session_sequence")

    def test_invalid_and_conflicting_modem(self):
        self.reject(self.write(record(modem=PRIVATE)), reason="Invalid modem")
        self.reject(*self.split(record(), record(modem="02:00:00:00:00:cd")),
                    reason="Conflicting known modem")

    def test_missing_device_never_inherited(self):
        unknown = modern(2, 1, modem=None)
        path = self.write(modern(1) + unknown + unknown + modern(3, 2, modem=MODEM.upper()))
        with self.prepare(path) as snapshot:
            replay = reconcile(snapshot)
            items = list(replay)
            self.assertEqual([x.modem for x in items], [MODEM, None, None, MODEM])
            self.assertTrue(all("device_unknown" in x.reasons for x in items[1:]))
            self.assertIn("sequence_tie", items[2].reasons)
            self.assertNotIn("sequence_gap", items[2].reasons)
            stats = replay.manifest()["observations"]
            self.assertFalse(stats["device_fully_identified"])
            self.assertEqual((stats["device_known"], stats["device_unknown"]), (2, 2))
            self.assertEqual(stats["possible_duplicates"], [1, 2])

    def test_all_unknown_legacy_and_empty_selection_populations(self):
        for data, n in ((b"", 0), (record(modem=None) + record(1, modem=None), 2)):
            with self.prepare(self.write(data)) as snapshot:
                replay = reconcile(snapshot)
                stats = replay.manifest()["observations"]
                self.assertFalse(stats["device_fully_identified"])
                self.assertEqual(stats["device_unknown"], n)
                self.assertEqual(sum(stats["continuity_counts"].values()), max(0, n - 1))
                if n:
                    self.assertEqual(list(replay)[1].reasons, ("device_unknown",))

    def test_partial_with_session_key_and_incomplete_without_key(self):
        partial = record(1, session_id=SESSION, session_sequence=2)
        data = modern(1) + partial + partial + record(2, collector_id=COLLECTOR) + record(3)
        with self.prepare(self.write(data)) as snapshot:
            replay = reconcile(snapshot)
            first, second, third, fourth = replay
            self.assertEqual(second.continuity, "session")
            self.assertIsNone(second.collector_id)
            self.assertEqual(len(second.positions), 2)
            self.assertEqual(third.reasons, ("incomplete_identity",))
            self.assertEqual(fourth.reasons, ("incomplete_identity",))
            stats = replay.manifest()["observations"]
            self.assertEqual(stats["identity_counts"], {"identified": 1, "partial": 2, "legacy": 1})
            self.assertEqual(stats["logical_records"], 4)
            self.assertEqual((stats["session_sizes"], stats["missing_session"]), ([2], 2))
            self.assertEqual((stats["collector_sizes"], stats["missing_collector"]), ([2], 2))

    def test_collector_consistency_even_without_sequence(self):
        data = modern(1) + record(1, collector_id=OTHER, session_id=SESSION)
        self.reject(self.write(data), reason="Conflicting collector")

    def test_conflicting_bytes_same_key(self):
        a = modern(1)
        for other in (modern(1, 1), a.replace(b": ", b":"), a.replace(b"1.25", b"1.26")):
            self.reject(*self.split(a, other), reason="Conflicting records")

    def test_duplicate_groups_and_accounting(self):
        a, b, c = modern(1), modern(2, 1), modern(3, 2)
        plain = self.write(a + b)
        paths = self.split(a + b, b + b + c)
        with self.prepare(plain, *paths) as snapshot:
            replay = reconcile(snapshot)
            self.assertEqual([x.raw for x in replay], [a, b, c])
            group = list(replay)[1].positions
            self.assertEqual(group, (Position(0, 2, len(a), len(b)), Position(1, 1, 0, len(b)),
                                     Position(1, 2, len(b), len(b))))
            self.assertEqual([p.read(snapshot) for p in group], [b] * 3)
            manifest = replay.manifest()
            self.assertEqual(manifest["batch_id"], snapshot.batch_id)
            stats = manifest["observations"]
            self.assertEqual(stats["policy_version"], 1)
            self.assertEqual((stats["physical_records"], stats["redundant_representation_records"],
                              stats["prepared_records"], stats["duplicate_records"],
                              stats["logical_records"]), (7, 2, 5, 2, 3))
            self.assertEqual(stats["duplicate_groups"][0]["index"], 1)
            self.assertEqual(len(stats["duplicate_groups"][0]["positions"]), 3)
            self.assertTrue(stats["device_fully_identified"])
            self.assertEqual(stats["continuity_counts"]["session"], 2)
            for value in (MODEM, SESSION, COLLECTOR, PRIVATE, str(self.root)):
                self.assertNotIn(value, json.dumps(manifest))

    def test_same_timestamp_and_document_distinct_identities(self):
        with self.prepare(self.write(modern(1) + modern(2) + modern(3, 1))) as snapshot:
            a, b, c = reconcile(snapshot)
            self.assertEqual(a.envelope["document"], b.envelope["document"])
            self.assertEqual(b.reasons, ("equal_timestamp",))
            self.assertEqual(c.continuity, "session")
            self.assertFalse(a.possible_duplicate or b.possible_duplicate)

    def test_unkeyed_records_preserved_and_flagged(self):
        a = record()
        b = record(1, session_id=SESSION)
        with self.prepare(self.write(a + a + b + b + record(2))) as snapshot:
            replay = reconcile(snapshot)
            self.assertEqual([x.possible_duplicate for x in replay], [True] * 4 + [False])
            self.assertEqual(replay.manifest()["observations"]["duplicate_records"], 0)

    def test_legacy_local_and_cross_file(self):
        with self.prepare(self.write(record() + record(1))) as snapshot:
            a, b = reconcile(snapshot)
            self.assertEqual(b.continuity, "legacy_local")
            self.assertFalse(b.reasons)
        with self.prepare(self.write(record()), self.write(record(MIDNIGHT), 1)) as snapshot:
            a, b = reconcile(snapshot)
            self.assertTrue(a.order_ambiguous and b.order_ambiguous)
            self.assertEqual(b.reasons, ("order_ambiguous", "legacy_cross_source"))

    def test_consecutive_session_across_midnight(self):
        first = self.write(modern(8, MIDNIGHT - 1))
        second = self.write(modern(9, MIDNIGHT), 1)
        with self.prepare(second, first) as snapshot:
            a, b = reconcile(snapshot)
            self.assertEqual([a.session_sequence, b.session_sequence], [8, 9])
            self.assertEqual(b.continuity, "session")
            self.assertFalse(a.order_ambiguous or b.order_ambiguous)

    def test_continuation_into_supplement(self):
        with self.prepare(*self.split(modern(4), modern(5, 1))) as snapshot:
            a, b = reconcile(snapshot)
            self.assertEqual(b.positions[0].source, 1)
            self.assertEqual(b.continuity, "session")

    def test_alternating_capture_dates_and_display_order(self):
        paths = self.split(modern(1, MIDNIGHT - 3), modern(3, MIDNIGHT - 2))
        next_day = self.write(modern(2, MIDNIGHT) + modern(4, MIDNIGHT + 1), 1)
        with self.prepare(next_day, *paths) as snapshot:
            replay = reconcile(snapshot)
            self.assertEqual([x.session_sequence for x in replay], [1, 2, 3, 4])
            self.assertEqual([x.positions[0].source for x in replay], [0, 2, 1, 2])
            self.assertEqual(replay.presentation_order(), [0, 2, 1, 3])
            self.assertEqual([x.continuity for x in replay], ["initial", "session", "suppressed", "session"])
            self.assertEqual(list(replay)[2].reasons, ("clock_regression",))

    def test_sequence_gap_and_no_bridging(self):
        data = modern(1) + modern(3, 1) + record(2) + modern(4, 3) + modern(5, 4)
        with self.prepare(self.write(data)) as snapshot:
            a, b, c, d, e = reconcile(snapshot)
            self.assertEqual(b.reasons, ("sequence_gap",))
            self.assertEqual(c.reasons, ("incomplete_identity",))
            self.assertEqual(d.reasons, ("incomplete_identity",))
            self.assertEqual(e.continuity, "session")

    def test_session_and_collector_transitions(self):
        data = (modern(1) + modern(1, 1, session=OTHER)
                + modern(1, 2, session=COLLECTOR, collector=OTHER))
        with self.prepare(self.write(data)) as snapshot:
            replay = reconcile(snapshot)
            a, b, c = replay
            self.assertEqual(b.reasons, ("session_change",))
            self.assertEqual(c.reasons, ("collector_change", "session_change"))
            stats = replay.manifest()["observations"]
            self.assertEqual((stats["distinct_sessions"], stats["distinct_collectors"]), (3, 2))
            self.assertEqual(stats["session_sizes"], [1, 1, 1])
            self.assertEqual(stats["collector_sizes"], [2, 1])
            self.assertEqual(stats["continuity_counts"]["suppressed"], 2)
            self.assertEqual([r["index"] for r in stats["discontinuities"]], [1, 2])

    def test_missing_intermediate_date_only_breaks_affected_pair(self):
        later = 2 * MIDNIGHT
        with self.prepare(self.write(modern(1)), self.write(modern(2, later) + modern(3, later + 1), 2),
                          expected_range=(DAY - timedelta(days=1), DAY + timedelta(days=2))) as snapshot:
            a, b, c = reconcile(snapshot)
            self.assertEqual(b.reasons, ("unselected_day",))
            self.assertEqual(c.continuity, "session")

    def test_reverse_sequence_contradicts_physical_source(self):
        self.reject(self.write(modern(2) + modern(1, 1)), reason="Contradictory")

    def test_nonconsecutive_duplicate_retains_cycle(self):
        self.reject(self.write(modern(1) + record(1) + modern(1)), reason="Contradictory")

    def test_duplicate_edges_across_sources_cannot_be_discarded(self):
        a, b = modern(1), modern(1, 1, session=OTHER)
        self.reject(*self.split(a + b, b + a), reason="Contradictory")

    def test_shared_duplicate_closes_indirect_session_cycle(self):
        # Physical paths 2 -> legacy -> anchor and anchor -> legacy -> 1
        # combine with the session constraint 1 -> 2 only after contraction.
        anchor = modern(1, 2, session=OTHER)
        base = modern(2) + record(1) + anchor
        late = anchor + record(3) + modern(1, 4)
        self.reject(*self.split(base, late), reason="Contradictory")

    def test_local_ambiguity_preserves_forced_prefix_and_suffix(self):
        a, b, c, d, e, f = (modern(i, i) for i in range(1, 7))
        # c and the legacy observation can swap between the shared anchors b and d.
        paths = self.split(a + b + c + d + e + f, b + record(3) + d)
        with self.prepare(*paths) as snapshot:
            replay = reconcile(snapshot)
            self.assertEqual([x.order_ambiguous for x in replay],
                             [False, False, True, True, False, False, False])
            self.assertEqual([x.continuity for x in replay],
                             ["initial", "session", "suppressed", "suppressed",
                              "suppressed", "session", "session"])
            self.assertEqual(replay.manifest()["observations"]["ambiguous_order"], [2, 3])
            self.assertIn("order_ambiguous", list(replay)[2].reasons)

    def test_independent_source_can_intervene_between_session_neighbors(self):
        with self.prepare(*self.split(modern(1) + modern(2, 1), record(2))) as snapshot:
            a, b, c = reconcile(snapshot)
            self.assertTrue(all(x.order_ambiguous for x in (a, b, c)))
            self.assertEqual(b.reasons, ("order_ambiguous",))

    def test_unknown_device_sequence_ties_do_not_force_order(self):
        data = modern(1, modem=None) + modern(2, 1, modem=None) + modern(3, 2)
        with self.prepare(*self.split(data, modern(1, modem=None) + modern(2, 1, modem=None))) as snapshot:
            items = list(reconcile(snapshot))
            self.assertEqual([x.session_sequence for x in items], [1, 1, 2, 2, 3])
            self.assertEqual([x.order_ambiguous for x in items], [True] * 4 + [False])
            self.assertTrue(all(x.modem is None for x in items[:-1]))

    def assert_ordering(self, actual, count, constraints, expected_orders=None):
        # Enumerate only real observations, independently of the graph traversal.
        valid = [p for p in permutations(range(count))
                 if all(p.index(i) < p.index(j) for i, j in constraints)]
        self.assertTrue(valid)
        if expected_orders is not None:
            self.assertEqual(len(valid), expected_orders)
        # Labels are first-source priorities. The lowest valid tuple wins.
        expected = [(i, len({p.index(i) for p in valid}) > 1) for i in min(valid)]
        self.assertEqual(actual, expected)

        universal = set.intersection(*(set(pairwise(p)) for p in valid))
        fixed_pairs = {(i, j) for (i, moves_i), (j, moves_j) in pairwise(actual)
                       if not moves_i and not moves_j}
        self.assertEqual(fixed_pairs, universal)

    def test_ambiguity_against_all_linear_orders_of_small_graphs(self):
        vertices = range(4)
        candidates = list(combinations(vertices, 2))
        distinct = set()
        for mask in range(1 << len(candidates)):
            for labels in permutations(vertices):
                with self.subTest(mask=mask, labels=labels):
                    constraints = frozenset((labels[i], labels[j])
                                            for k, (i, j) in enumerate(candidates)
                                            if mask & (1 << k))
                    distinct.add(constraints)
                    edges = [set() for _ in vertices]
                    for i, j in constraints:
                        edges[i].add(j)
                    self.assert_ordering(_order(4, edges), 4, constraints)
        self.assertEqual(len(distinct), 543)

    def assert_projected_replay(self, base, late, sequence_edges, expected_orders):
        # Expand tied groups directly in the oracle, without any auxiliary nodes.
        lines = base + late
        boundary = len(base)
        physical = set(pairwise(range(boundary))) | set(pairwise(range(boundary, len(lines))))
        with self.prepare(*self.split(b"".join(base), b"".join(late))) as snapshot:
            items = list(reconcile(snapshot))
            actual = [(lines.index(item.raw), item.order_ambiguous) for item in items]
            self.assert_ordering(actual, len(lines), physical | sequence_edges, expected_orders)
            return [item.continuity for item in items]

    def test_tied_groups_with_fixed_session_suffix(self):
        base = [modern(1, modem=None), modern(2, 2, modem=None), modern(3, 4), modern(4, 5)]
        late = [modern(1, 1, modem=None), modern(2, 3, modem=None)]
        # Both lower observations precede both upper ones. Only 3 -> 4 is fixed.
        sequence_edges = {(0, 1), (0, 5), (4, 1), (4, 5), (1, 2), (5, 2), (2, 3)}
        dispositions = self.assert_projected_replay(base, late, sequence_edges, 4)
        self.assertEqual(dispositions, ["initial"] + ["suppressed"] * 4 + ["session"])

    def test_tied_groups_compete_with_real_observation_in_both_walks(self):
        lower = [modern(1, modem=None), modern(1, 1, modem=None)]
        upper = [modern(2, 2, modem=None), modern(2, 3, modem=None)]
        # The legacy record becomes ready alongside the auxiliary vertex
        # after the lower group forwards, or after the upper group backwards.
        with self.subTest(walk="forward"):
            self.assert_projected_replay(upper, lower + [record(4)],
                                         {(2, 0), (2, 1), (3, 0), (3, 1)}, 3)
        with self.subTest(walk="reverse"):
            self.assert_projected_replay([record(4)] + upper, lower,
                                         {(3, 1), (3, 2), (4, 1), (4, 2)}, 3)

    def test_stability_across_permutations_and_equivalent_representations(self):
        base = self.write(record() + record(1))
        gz = self.write(base.read_bytes(), form="jsonl.gz")
        other = self.write(modern(1, MIDNIGHT), day=1)
        results = []
        for paths in ((base, other), (other, gz), (base, gz, other), (other, gz, base)):
            with self.prepare(*paths) as snapshot:
                replay = reconcile(snapshot)
                stats = replay.manifest()["observations"]
                results.append((snapshot.batch_id, [(x.raw, x.order_ambiguous, x.reasons) for x in replay],
                                stats["logical_records"], stats["prepared_records"]))
        self.assertEqual(results, [results[0]] * 4)

    def test_repeated_traversal_and_lifetime(self):
        with self.prepare(self.write(modern(1) + modern(2, 1))) as snapshot:
            replay = reconcile(snapshot)
            iterator = iter(replay)
            first = next(iterator)
            first.envelope["document"].clear()
            self.assertEqual([x.raw for x in replay], [modern(1), modern(2, 1)])
            self.assertEqual(first.envelope["document"]["text"], PRIVATE)
            snapshot.verify()
            self.assertEqual([x.raw for x in replay], [modern(1), modern(2, 1)])
        for action in (lambda: next(iterator), lambda: list(replay), replay.manifest,
                       replay.presentation_order, lambda: first.raw, lambda: first.envelope):
            with self.assertRaises(ReplayError):
                action()
        self.assertTrue(snapshot._spool.closed)

    def test_record_reads_stay_inside_complete_source_lines(self):
        line = modern(1)
        paths = self.split(line + modern(2, 1), line + b"tail")
        with self.prepare(*paths) as snapshot:
            for args in ((-1, 0, len(line)), (0, -1, len(line)), (0, 0, len(line) - 1),
                         (0, 0, len(line) + 1), (0, 1, len(line) - 1), (1, len(line), 4)):
                with self.subTest(args=args), self.assertRaises(ReplayError):
                    snapshot.record_bytes(*args)
            self.assertEqual(snapshot.record_bytes(1, 0, len(line)), line)

    def test_unknown_does_not_merge_with_identified_session_slot(self):
        data = modern(1) + modern(1, modem=None) + modern(2, 1) + modern(3, 2)
        with self.prepare(self.write(data)) as snapshot:
            replay = reconcile(snapshot)
            a, b, c, d = replay
            self.assertEqual([x.modem for x in replay], [MODEM, None, MODEM, MODEM])
            self.assertEqual(b.reasons, ("device_unknown", "equal_timestamp", "sequence_tie"))
            self.assertEqual(c.reasons, ("device_unknown",))
            self.assertEqual(d.continuity, "session")

    def test_context_exit_rechecks_sources_after_replay(self):
        path = self.write(modern(1))
        with self.assertRaises(ReplayError):
            with self.prepare(path) as snapshot:
                replay = reconcile(snapshot)
                self.assertEqual(next(iter(replay)).raw, modern(1))
                path.write_bytes(modern(2))
        self.assertTrue(snapshot._spool.closed)

    def test_spool_corruption_fails_lookup_and_final_verification(self):
        with self.assertRaisesRegex(ReplayError, "integrity"):
            with self.prepare(self.write(modern(1))) as snapshot:
                first = next(iter(reconcile(snapshot)))
                snapshot._spool.seek(0)
                snapshot._spool.write(b"X")
                with self.assertRaisesRegex(ReplayError, "digest"):
                    _ = first.raw
        self.assertTrue(snapshot._spool.closed)
