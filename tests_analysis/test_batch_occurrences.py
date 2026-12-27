"""Synthetic verified replay checks for the private occurrence entry point."""

from datetime import timedelta
import gzip
import inspect
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo

from analysis import archive_replay, batch_health as batch, docsis_log_coverage as logs
from analysis import docsis_occurrences as extraction, docsis_reconciliation as reconciliation
from analysis import docsis_temporal as temporal, observation_replay
from analysis.batch_channels import DOWNSTREAM
from analysis.batch_summary import encode
from tests_analysis.test_batch_health import DAY, MIDNIGHT, channel, sample
from tests_analysis.test_docsis_reconciliation import LINES, PACIFIC, UTC, calendar, memberships, row
from tests_analysis.test_docsis_temporal import FOLD_0, FOLD_1, ORDINARY, compute, stamp


class BatchOccurrenceTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))

    def write(self, records, form="jsonl", day=0):
        path = self.root / f"inform-{DAY + timedelta(days=day)}.{form}"
        raw = b"".join(records)
        path.write_bytes(gzip.compress(raw) if form.endswith(".gz") else raw)
        return path

    def check_batch(self, paths, dispositions, *, zone=UTC, **settings):
        """Compare full health, then account for every ordinal using fixture labels."""
        options = dict(temp_dir=self.root, zone=zone, capacity=2, **settings)
        ordinary = batch.analyze_batch(paths, **options)
        health, result = batch.analyze_batch_with_occurrences(iter(paths), **options)
        self.assertEqual(health, ordinary)
        r = result.reconciliation
        self.assertIs(r, result.temporal.reconciliation)
        self.assertEqual(r.batch_id, health["provenance"]["batch_id"])
        docsis = health["observations"]["docsis"]
        self.assertEqual([(c.observation, c.status, c.entry_count) for c in r.observations],
                         [(s["snapshot"], s["status"], s["entry_count"]) for s in docsis["snapshots"]])
        self.assertEqual(len(r.observations), len(dispositions))
        expected = {(i, j): code for i, labels in enumerate(dispositions) for j, code in enumerate(labels)}
        self.assertEqual(memberships(r), expected)
        self.assertEqual([(s["snapshot"], s["ordinal"]) for s in docsis["sightings"]], list(expected))
        self.assertEqual(sum(r.sightings.values()), docsis["nonblank_lines"])
        self.assertEqual(sum(r.candidates_by_type.values()), r.candidates)
        self.assertEqual(sum(len(f.thresholds or ()) for f in result.temporal.families), r.candidates)
        return health, result

    def test_no_occurrence_work_or_new_options_on_ordinary_path(self):
        self.assertEqual(inspect.signature(batch.analyze_batch),
                         inspect.signature(batch.analyze_batch_with_occurrences))
        paths = [self.write([row(10, "AA")])]
        with patch.object(extraction, "_measure_snapshot", side_effect=AssertionError), \
                patch.object(reconciliation, "reconcile_snapshots", side_effect=AssertionError), \
                patch.object(temporal, "summarize_temporal", side_effect=AssertionError):
            health = batch.analyze_batch(paths, temp_dir=self.root)
            self.assertEqual(health["observations"]["docsis"]["nonblank_lines"], 2)
            with self.assertRaises(TypeError):
                batch.analyze_batch(paths, occurrences=True)

    def test_only_occurrence_path_requires_a_named_zone(self):
        class AnonymousZone(ZoneInfo):
            key = None

        paths = [self.write([row(10, "A")])]
        zone = AnonymousZone("UTC")
        ordinary = batch.analyze_batch(paths, zone=zone, temp_dir=self.root)
        self.assertIsNone(ordinary["parameters"]["event_timezone"])
        with patch.object(batch, "prepare_archives", side_effect=AssertionError), \
                self.assertRaisesRegex(ValueError, "named"):
            batch.analyze_batch_with_occurrences(paths, zone=zone, temp_dir=self.root)

    def test_one_verified_plan_stream_and_log_pass(self):
        shared = row(10, "AA", seq=1)
        paths = [self.write([shared], "jsonl.gz"),
                 self.write([shared, sample(20, seq=2), row(30, "", seq=3)], "late.jsonl")]
        options = dict(zone=UTC, temp_dir=self.root, source_local=True, capacity=3)
        with patch.object(observation_replay, "parse_record", wraps=observation_replay.parse_record) as parse:
            ordinary = batch.analyze_batch(paths, **options)
            ordinary_decodes = parse.call_count
        verified = []
        verify = archive_replay.ReplaySnapshot.verify
        consume = reconciliation.reconcile_snapshots

        def check_verify(snapshot):
            verify(snapshot)
            if verified:
                summarize.assert_called_once()
            verified.append(snapshot)

        def check_stream(view, stream, **settings):
            self.assertEqual(len(verified), 1)
            self.assertIs(iter(stream), stream)
            measure.assert_not_called()
            return consume(view, stream, **settings)

        with patch.object(archive_replay.ReplaySnapshot, "verify", check_verify), \
                patch.object(archive_replay, "TemporaryFile", wraps=archive_replay.TemporaryFile) as spool, \
                patch.object(batch, "prepare_archives", wraps=batch.prepare_archives) as prepare, \
                patch.object(batch, "reconcile", wraps=batch.reconcile) as plan, \
                patch.object(batch, "BatchView", wraps=batch.BatchView) as create_view, \
                patch.object(observation_replay, "parse_record", wraps=observation_replay.parse_record) as parse, \
                patch.object(logs, "measure", wraps=logs.measure) as measure, \
                patch.object(extraction, "extract_snapshot", side_effect=AssertionError), \
                patch.object(reconciliation, "reconcile_snapshots", side_effect=check_stream) as engine, \
                patch.object(temporal, "summarize_temporal", wraps=temporal.summarize_temporal) as summarize:
            health, result = batch.analyze_batch_with_occurrences(paths, **options)
        self.assertEqual(health, ordinary)
        for operation in (prepare, spool, plan, create_view, engine, summarize):
            operation.assert_called_once()
        self.assertEqual(parse.call_count, ordinary_decodes)
        self.assertEqual([call.args[0] for call in measure.call_args_list], [0, 1, 2])
        self.assertEqual(len({id(c.args[5]) for c in measure.call_args_list}), 3)
        self.assertEqual(len(verified), 2)
        self.assertIs(verified[0], verified[1])
        self.assertTrue(verified[0]._spool.closed)
        view, stream = engine.call_args.args
        self.assertEqual(inspect.getgeneratorstate(stream), inspect.GEN_CLOSED)
        self.assertIs(view.points, health["observations"]["points"])
        self.assertIs(summarize.call_args.args[0], result.reconciliation)
        self.assertIs(summarize.call_args.args[1], view.points)
        self.assertIs(summarize.call_args.kwargs["manifest"], view.manifest)
        for call in (engine.call_args, summarize.call_args):
            self.assertIs(call.kwargs["zone"], UTC)
            self.assertEqual(call.kwargs["capacity"], 3)

    def test_measurement_rows_unchanged_and_ordinals_preserved(self):
        a = LINES["A"]
        records = [sample(0, ev_log_docsis=f" \n{a}\r\n\t\ninvalid\n{a}  \n")]
        paths = [self.write(records)]
        saved = []
        measure = logs.measure

        def remember(*args, sightings, **kwargs):
            output = measure(*args, sightings=sightings, **kwargs)
            saved.extend((s, dict(s)) for s in sightings)
            return output

        with patch.object(logs, "measure", remember):
            health, result = batch.analyze_batch_with_occurrences(paths, zone="UTC", capacity=2,
                                                                  temp_dir=self.root)
            standalone = compute(records)
        self.assertEqual(len(saved), 6)
        for original, before in saved:
            self.assertEqual(original, before)
        self.assertEqual(result.temporal, standalone)
        self.assertEqual(memberships(result.reconciliation), {(0, 0): "R", (0, 1): "P", (0, 2): "R"})
        sightings = health["observations"]["docsis"]["sightings"]
        self.assertEqual([s["within_capture_span"] for s in sightings], [True, None, True])
        self.assertEqual([s["ordinal"] for s in sightings], [0, 1, 2])
        self.assertNotIn("private-message", repr((health, result)))
        with self.assertRaises(TypeError):
            encode(result)

    def test_state_precedence_and_coverage_including_unavailable_logs(self):
        records = [sample(0), sample(1, ev_log_docsis=None), row(2, ""), row(3, "AA", modem=None),
                   sample(4, ev_log_docsis="unparsed"), row(5, "AA", time=True), row(6, "A")]
        labels = ["", "", "", "DD", "P", "UU", "R"]
        for n, state in [(0, "no_points"), (2, "no_available_logs"), (3, "empty_logs_only"),
                         (5, "no_eligible_family"), (6, "no_eligible_family"), (7, "qualified")]:
            with self.subTest(n=n):
                _, result = self.check_batch([self.write(records[:n])], labels[:n])
                self.assertEqual(result.evidence_state, state)
                self.assertEqual(result.reconciliation.candidates, int(n == 7))
                self.assertEqual(result.temporal, compute(records[:n]))
        r = result.reconciliation
        self.assertEqual([c.entry_count for c in r.observations], [None, None, 0, 2, 1, 2, 1])
        self.assertEqual(r.sightings, dict(D=2, P=1, U=2, Q=0, R=1, F=0))
        family, = result.temporal.families
        self.assertEqual(family.earliest_content_capture_utc, stamp(5))
        self.assertEqual(family.thresholds, (temporal.Threshold(stamp(6), 1),))

    def test_repeats_and_order_only_change_with_equal_classifications(self):
        _, repeated = self.check_batch([self.write([row(i, "A") for i in range(3)])], ["R"] * 3)
        self.assertEqual(repeated.reconciliation.candidates, 1)
        a = LINES["A"]
        b = a + "!"
        records = [sample(t, ev_log_docsis="\n".join(lines))
                   for t, lines in [(10, [a, a, b]), (20, [b, a, a])]]
        health, result = self.check_batch([self.write(records)], ["RRR", "RRR"])
        self.assertEqual(health["global_intervals"]["rolling_log"]["order_only"], 1)
        self.assertEqual(result.reconciliation.candidates_by_type, {"T3 timeout": 3})
        self.assertEqual([f.candidates for f in result.reconciliation.families], [2, 1])
        self.assertEqual(result.temporal, compute(records))

    def test_independent_chains_with_local_intervals_off_and_on(self):
        base = [row(10, "A"), row(20, "AA")]
        late = [row(10, "A"), row(30, "A")]
        paths = [self.write(base, "jsonl.gz"), self.write(late, "late.jsonl")]
        labels = ["R", "RR", "R", "R"]
        _, global_result = self.check_batch(paths, labels)
        health, result = self.check_batch(paths[::-1], labels, source_local=True)
        self.assertEqual(global_result, result)
        self.assertEqual(result.temporal, compute(base, late=late))
        self.assertEqual(result.temporal.witnesses(0, 1), (0, 2))
        self.assertEqual(result.temporal.witnesses(0, 2), (1,))
        self.assertEqual(health["global_intervals"]["suppressed"], 3)
        self.assertEqual([s["eligible"] for s in health["source_intervals"].values()], [1, 1])

    def test_twins_and_shared_key_count_once_unkeyed_duplicates_remain(self):
        keyed = [row(10, "AA", seq=1)]
        paths = [self.write(keyed, form) for form in ("jsonl", "jsonl.gz", "late.jsonl")]
        health, result = self.check_batch(paths, ["RR"], source_local=True)
        counts = health["provenance"]["observations"]
        self.assertEqual([counts[k] for k in ("physical_records", "prepared_records", "logical_records")],
                         [3, 2, 1])
        point, = health["observations"]["points"]
        self.assertEqual(len(point.positions), 2)
        self.assertEqual(result.temporal.witnesses(0, 2), (0,))
        self.assertEqual(result.temporal, compute(keyed, late=keyed, twins=True))
        _, without_plain = self.check_batch([paths[2], paths[1]], ["RR"])
        self.assertEqual(result, without_plain)
        legacy = [row(10, "AA")]
        paths = [self.write(legacy, form) for form in ("jsonl.gz", "late.jsonl")]
        _, result = self.check_batch(paths, ["RR", "RR"])
        self.assertTrue(all(c.possible_duplicate for c in result.reconciliation.observations))
        self.assertEqual(result.temporal.witnesses(0, 2), (0, 1))

    def test_midnight_session_and_gaps_do_not_split_families(self):
        def daily(day, t, seq):
            record = sample(t, [channel(100 + seq)], seq=seq, ev_log_docsis="\n".join([LINES["A"]] * 2))
            return self.write([record], day=day)

        paths = [daily(0, MIDNIGHT - 1, 1), daily(1, MIDNIGHT, 2), daily(3, 3 * MIDNIGHT, 4)]
        health, result = self.check_batch(paths, ["RR"] * 3, source_local=True, max_gap=15,
                                          verified_slots={DOWNSTREAM: [1]}, reference=[387],
                                          expected_range=(DAY, DAY + timedelta(days=3)))
        intervals = health["global_intervals"]
        self.assertEqual(intervals["dispositions"], {"session": 1, "suppressed": 1})
        self.assertEqual(intervals["codewords"]["complete"]["totals"]["received_delta"], 1)
        self.assertEqual(health["pair_overlap"]["local_eligible_memberships"], 0)
        self.assertEqual(health["observations"]["docsis"]["at_or_above_capacity"], 3)
        self.assertEqual(result.temporal.families[0].thresholds,
                         (temporal.Threshold(stamp(MIDNIGHT - 1), 1),) * 2)

    def test_fold_choices_are_local_and_ambiguous_candidates_are_qualified(self):
        records = [calendar(10, FOLD_0), calendar(20, FOLD_1, 2)]
        health, result = self.check_batch([self.write(records)], ["F", "FF"], zone=PACIFIC)
        sightings = health["observations"]["docsis"]["sightings"]
        self.assertEqual([s["event_utc"].hour for s in sightings], [8, 9, 9])
        self.assertEqual(result.evidence_state, "qualified")
        self.assertEqual(result.temporal, compute(records, PACIFIC))
        self.assertEqual(result.reconciliation.ambiguous_candidates, 2)

    def test_local_rollover_and_spring_gap(self):
        records = [sample(10, time=1735718400, ev_log_docsis="12-31 23:59:59 T3 timeout"),
                   sample(20, time=1741516800, ev_log_docsis="03-09 02:30:00 T3 timeout")]
        _, result = self.check_batch([self.write(records)], ["R", "U"], zone=PACIFIC)
        self.assertEqual(result.temporal, compute(records, PACIFIC))
        self.assertEqual(result.reconciliation.families[0].supports[0].signature.local_year, 2024)
        self.assertIsNone(result.temporal.families[1].thresholds)

    def test_clock_regression_and_ties_preserve_nanosecond_thresholds(self):
        records = [row("10.000000002", "AA", seq=1), row("10.000000001", "A", seq=2),
                   row("10.000000001", "AA", seq=3)]
        health, result = self.check_batch([self.write(records)], ["RR", "R", "RR"])
        self.assertEqual(health["global_intervals"]["suppressed"], 2)
        self.assertEqual(result.temporal, compute(records))
        self.assertEqual(result.temporal.witnesses(0, 1), (1, 2))
        self.assertEqual(result.temporal.witnesses(0, 2), (2,))
        self.assertEqual(result.temporal.families[0].thresholds[1].capture_utc.nanosecond, 1)

    def test_supplement_can_extend_then_withdraw_all_thresholds(self):
        base = [calendar(20, ORDINARY), calendar(40, ORDINARY, 2)]
        late = [calendar(10, ORDINARY), calendar(30, ORDINARY, 3), calendar(50, "2026-11-02T09:40Z")]
        gz = self.write(base, "jsonl.gz")
        _, extended = self.check_batch([gz, self.write(late[:2], "late.jsonl")],
                                       ["R", "RR", "R", "RRR"], zone=PACIFIC)
        _, conflict = self.check_batch([gz, self.write(late, "late.jsonl")],
                                       ["Q", "QQ", "Q", "QQQ", "Q"], zone=PACIFIC)
        self.assertEqual(extended.temporal, compute(base, PACIFIC, late=late[:2]))
        self.assertEqual([t.capture_utc for t in extended.temporal.families[0].thresholds],
                         [stamp(10), stamp(30), stamp(30)])
        self.assertEqual(conflict.evidence_state, "no_eligible_family")
        self.assertEqual(conflict.reconciliation.sightings["Q"], 8)
        self.assertIsNone(conflict.temporal.families[0].thresholds)

    def test_consumer_failure_closes_suspended_producer(self):
        paths = [self.write([row(1, "A"), row(2, "AA")])]

        def reject(view, stream, **settings):
            self.assertIs(next(stream).point, view.points[0])
            raise ValueError("rejected evidence")

        with patch.object(reconciliation, "reconcile_snapshots", side_effect=reject) as engine, \
                patch.object(temporal, "summarize_temporal", side_effect=AssertionError), \
                self.assertRaisesRegex(ValueError, "rejected evidence"):
            batch.analyze_batch_with_occurrences(paths, temp_dir=self.root)
        view, stream = engine.call_args.args
        self.assertEqual(inspect.getgeneratorstate(stream), inspect.GEN_CLOSED)
        with self.assertRaises(archive_replay.ReplayError):
            view.document(0)

    def test_final_verification_failure_prevents_return_and_closes_spool(self):
        paths = [self.write([row(10, "A")])]
        verified = []
        verify = archive_replay.ReplaySnapshot.verify

        def fail_at_exit(snapshot):
            verified.append(snapshot)
            if len(verified) == 2:
                raise archive_replay.ReplayError("final verification failed")
            verify(snapshot)

        with patch.object(archive_replay.ReplaySnapshot, "verify", fail_at_exit), \
                self.assertRaisesRegex(archive_replay.ReplayError, "final verification failed"):
            batch.analyze_batch_with_occurrences(paths, temp_dir=self.root)
        self.assertTrue(verified[0]._spool.closed)
