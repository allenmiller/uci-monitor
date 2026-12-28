"""3C.3 integration checks over temporary synthetic archives only."""

from collections.abc import Mapping
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from dataclasses import fields, is_dataclass, replace
import gc
import gzip
import inspect
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory, TemporaryFile
import traceback
import unittest
from unittest.mock import patch
import weakref

from matplotlib.figure import Figure
from matplotlib.text import Text

from analysis import archive_replay as replay, batch_health as batch, batch_report, batch_summary
from analysis import docsis_occurrences as extraction, docsis_reconciliation as engine
from analysis import docsis_temporal as temporal, health_report, observation_replay
from tests_analysis.test_batch_health import COLLECTOR, DAY, EPOCH, MAC, SESSION, channel, sample
from tests_analysis.test_docsis_reconciliation import PACIFIC, UTC, Y, calendar, memberships, row
from tests_analysis.test_docsis_temporal import FOLD_0, FOLD_1, ORDINARY, stamp


MESSAGE = "COMPARISON_MARKER_46"
UNPARSED = "UNPARSED_MARKER_72"
CLOCK = "CLOCK_MARKER_58"
LINE = "01-01 00:00:00 [warning] T3 timeout " + MESSAGE


def marked_records():
    return [
        sample(1, [channel()], seq=1, ev_log_docsis=LINE + "\n" + UNPARSED,
               time={"raw": [CLOCK]}),
        sample(2, [channel(110)], seq=2, ev_log_docsis=LINE + "\n" + LINE),
        sample(3, [channel(130)], seq=3, ev_log_docsis=LINE),
    ]


class IntegrationChecks(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.options = dict(temp_dir=self.root, zone=UTC, capacity=2, reference=[387])
        self.diagnostics = StringIO()
        self.enterContext(redirect_stderr(self.diagnostics))
        self.enterContext(redirect_stdout(self.diagnostics))

    def archive(self, records, form="jsonl"):
        path = self.root / f"inform-{DAY}.{form}"
        raw = b"".join(records)
        path.write_bytes(gzip.compress(raw, mtime=0) if form.endswith("gz") else raw)
        return path

    def private_free(self, text):
        for marker in (MESSAGE, UNPARSED, CLOCK, MAC, SESSION, COLLECTOR, str(self.root)):
            self.assertFalse(marker in text, "Private sentinel escaped")

    def compare(self, paths, labels, zone=UTC):
        """Run the standalone engines on a separate verified replay."""
        expected = {(i, j): d for i, group in enumerate(labels) for j, d in enumerate(group)}
        with replay.prepare_archives(paths, temp_dir=self.root) as snapshot:
            view = batch.BatchView(observation_replay.reconcile(snapshot))
            evidence = (extraction.extract_snapshot(view, p.index, zone, 2) for p in view.points)
            result = engine.reconcile_snapshots(view, evidence, zone=zone, capacity=2)
            times = temporal.summarize_temporal(result, view.points, manifest=view.manifest,
                                                zone=zone, capacity=2)
        self.assertEqual(memberships(result), expected)
        for local in (False, True):
            options = dict(self.options, zone=zone, source_local=local)
            ordinary = batch.analyze_batch(paths, **options)
            health, private = batch.analyze_batch_with_occurrences(reversed(paths), **options)
            self.assertEqual(health, ordinary)
            self.assertEqual(private.reconciliation, result)
            self.assertEqual(private.temporal, times)
            self.assertEqual(sum(result.sightings.values()), len(expected))
            self.assertEqual(sum(result.candidates_by_type.values()), result.candidates)
            self.assertEqual(sum(len(t.thresholds or ()) for t in times.families), result.candidates)
            if not local:
                global_only = health
                first = private
        self.assertEqual({k: health[k] for k in global_only}, global_only)
        self.assertEqual(private, first)
        return health, private

    def test_all_six_dispositions_in_one_finalized_population(self):
        records = [
            sample(1, modem=None, ev_log_docsis=LINE),
            sample(2, time=CLOCK, ev_log_docsis=LINE + "\n" + UNPARSED),
            calendar(10, FOLD_0, extra=(Y,)),
            calendar(20, FOLD_1, extra=(Y, Y)),
            calendar(30, ORDINARY, count=0, extra=(Y,)),
            sample(40, time=EPOCH + 86400, ev_log_docsis=LINE + "\n" + LINE),
        ]
        # Y's last export has a different year. Withdraw all four Y sightings.
        health, private = self.compare([self.archive(records)], ["D", "UP", "FQ", "FQQ", "Q", "RR"],
                                       PACIFIC)
        self.assertEqual(private.reconciliation.sightings, dict(D=1, P=1, U=1, Q=4, R=2, F=2))
        self.assertEqual(private.reconciliation.candidates_by_type, {"T3 timeout": 3})
        resolved, ambiguous, conflict = private.temporal.families
        self.assertEqual(resolved.earliest_content_capture_utc, stamp(2))
        self.assertEqual(resolved.thresholds, (temporal.Threshold(stamp(40), 1),) * 2)
        self.assertEqual(ambiguous.thresholds, (temporal.Threshold(stamp(10), 1),))
        self.assertIsNone(conflict.thresholds)
        self.private_free(repr((health, private)))

    def test_shared_pair_and_repeated_positions_have_one_log_population(self):
        a = sample(1, [channel()], seq=1, ev_log_docsis=LINE)
        b = sample(2, [channel(109, 2)], seq=2, ev_log_docsis=LINE + "\n" + LINE)
        paths = [self.archive([a, b]), self.archive([a, b], "jsonl.gz"),
                 self.archive([a, a, b, b], "late.jsonl")]
        health, private = self.compare(paths, ["R", "RR"])
        counts = health["provenance"]["observations"]
        self.assertEqual([counts[k] for k in ("physical_records", "prepared_records",
                                               "logical_records")], [8, 6, 2])
        self.assertEqual(health["pair_overlap"], dict(global_eligible=1, local_eligible_memberships=2,
                         distinct_local_eligible=1, eligible_in_multiple_sources=1,
                         global_only=0, shared=1, local_only=0))
        for domain in (health["global_intervals"], *health["source_intervals"].values()):
            self.assertEqual(domain["codewords"]["complete"]["totals"]["received_delta"], 9)
            pair, = domain["rolling_log"]["pairs"]
            self.assertEqual((pair["common"], pair["added"], pair["removed"]), (1, 1, 0))
        self.assertEqual(private.temporal.witnesses(0, 2), (1,))

    def test_forced_interior_suppresses_pair_but_keeps_evidence(self):
        a, c = row(1, "A", seq=1), row(2, "A", seq=2)
        paths = [self.archive([a, c], "jsonl.gz"),
                 self.archive([a, row(4, "AAA"), c], "late.jsonl")]
        health, private = self.compare(paths, ["R", "RRR", "R"])
        base, supplement = health["source_intervals"].values()
        pair, = base["pairs"]
        self.assertEqual(pair.reasons, ("forced_interior",))
        self.assertIsNone(pair.global_candidate)
        self.assertEqual(supplement["suppression_reasons"], {"incomplete_identity": 2,
                                                            "clock_regression": 1})
        self.assertEqual(health["global_intervals"]["eligible"], 0)
        self.assertEqual(health["pair_overlap"]["local_eligible_memberships"], 0)
        self.assertEqual(private.temporal.witnesses(0, 3), (1,))

    def test_possible_interior_still_allows_local_measurement(self):
        a = sample(1, [channel()], seq=1, ev_log_docsis=LINE)
        b = row(2, "B")
        c = sample(3, [channel(130)], seq=2, ev_log_docsis=LINE)
        for first, second, index in ((b, c, 1), (c, b, 0)):
            paths = [self.archive([a, first], "jsonl.gz"), self.archive([a, second], "late.jsonl")]
            health, private = self.compare(paths, ["R"] * 3)
            local = list(health["source_intervals"].values())[index]
            pair, = local["pairs"]
            self.assertEqual(pair.interior, "possible")
            self.assertEqual(local["codewords"]["complete"]["totals"]["received_delta"], 30)
            self.assertEqual(health["pair_overlap"]["local_only"], 1)
            self.assertEqual(private.reconciliation.candidates_by_type, {"T3 timeout": 1, "T4 timeout": 1})

    def test_reports_bypass_private_engines_and_preserve_different_counts(self):
        path = self.archive(marked_records())
        single, multi = self.root / "single", self.root / "batch"
        _, private = self.compare([path], ["UP", "RR", "R"])
        self.assertEqual(private.reconciliation.candidates, 2)
        rendered = []
        save = Figure.savefig

        def check_labels(figure, *args, **kwargs):
            save(figure, *args, **kwargs)
            rendered.extend(text.get_text() for text in figure.findobj(Text))

        with patch.object(Figure, "savefig", check_labels), \
                patch.object(batch, "_logs_with_occurrences", side_effect=AssertionError), \
                patch.object(extraction, "_measure_snapshot", side_effect=AssertionError), \
                patch.object(engine, "reconcile_snapshots", side_effect=AssertionError), \
                patch.object(temporal, "summarize_temporal", side_effect=AssertionError):
            self.assertEqual(health_report.generate_report(path, single, UTC, 60, 2, [387]), 0)
            self.assertEqual(batch_report.generate_report([path], multi, source_local=True,
                                                          **self.options), 0)
        self.assertTrue(rendered)
        self.private_free("\n".join(rendered))
        for directory in (single, multi):
            for artifact in directory.iterdir():
                self.private_free(artifact.read_bytes().decode("latin1"))
            status = json.loads((directory / "report-status.json").read_text())
            self.assertEqual(status["disposition"], "complete")
        old = json.loads((single / "health-summary.json").read_text())
        self.assertEqual(old["events"]["observed_occurrences"], 2)
        self.assertEqual(old["events"]["parsing_counts"]["raw_lines"], 5)
        summary = json.loads((multi / "health-summary.json").read_text())
        self.assertTrue(batch_report.verify_report(multi, summary["run_id"]))
        self.assertEqual(summary["schema_version"], 1)
        self.assertEqual(summary["observations"]["docsis"]["nonblank_lines"], 5)
        self.assertNotIn("occurrences", summary)
        self.private_free(self.diagnostics.getvalue())

    def test_detached_fields_and_serialization_reject_private_inputs(self):
        path = self.archive(marked_records())
        pair = batch.analyze_batch_with_occurrences([path], source_local=True, **self.options)
        self.private_free(repr(pair))

        def inspect_value(value):
            self.assertNotIsInstance(value, (batch.BatchView, replay.ReplaySnapshot,
                                            observation_replay.Observation, extraction.Content,
                                            extraction.SnapshotEvidence, extraction.LineEvidence))
            if is_dataclass(value):
                for f in fields(value):  # Include repr=False fields.
                    inspect_value(getattr(value, f.name))
            elif isinstance(value, Mapping):
                for key, item in value.items():
                    inspect_value(key)
                    inspect_value(item)
            elif isinstance(value, (list, tuple, set, frozenset)):
                for item in value:
                    inspect_value(item)
            else:
                self.private_free(repr(value))

        inspect_value(pair)
        with replay.prepare_archives([path], temp_dir=self.root) as snapshot:
            view = batch.BatchView(observation_replay.reconcile(snapshot))
            raw = extraction.extract_snapshot(view, 0, UTC, 2)
        private = pair[1]
        for obj in (raw, raw.sightings[0], raw.sightings[0].content, private,
                    private.reconciliation, private.temporal):
            self.private_free(repr(obj))
            for encode in (batch_summary.encode, health_report.json_bytes):
                with self.assertRaises(TypeError) as caught:
                    encode({"nested": [obj]})
                self.private_free(repr(caught.exception))
        raw.device_time["raw"].append("mutated")
        self.assertEqual(private.reconciliation.observations[0].clock_status, "invalid")
        self.assertEqual(private.temporal.witnesses(0, 1), (1,))
        self.private_free(self.diagnostics.getvalue())

    def test_mutable_clock_and_lookup_lifetime(self):
        class Clock(dict):
            pass

        path = self.archive(marked_records())
        measure, consume = extraction._measure_snapshot, engine._consume
        clocks, lookups = [], []

        def track(point, doc, zone, capacity):
            if point.index == 0:
                doc["time"] = Clock(doc["time"])
                clocks.append(weakref.ref(doc["time"]))
            measured = measure(point, doc, zone, capacity)
            if point.index == 0:
                self.assertIs(measured[2].device_time, clocks[-1]())
            return measured

        def observe(view, stream, zone, capacity, private):
            lookups.append(private)
            result = consume(view, stream, zone, capacity, private)
            self.assertTrue(private)
            if fail:
                raise ValueError("Interrupted before finalization")
            return result

        with patch.object(extraction, "_measure_snapshot", track), patch.object(engine, "_consume", observe):
            for fail in (False, True):
                if fail:
                    with self.assertRaisesRegex(ValueError, "Interrupted"):
                        batch.analyze_batch_with_occurrences([path], **self.options)
                else:
                    pair = batch.analyze_batch_with_occurrences([path], **self.options)
                gc.collect()
                self.assertIsNone(clocks[-1]())
                self.assertEqual(lookups[-1], {})
                self.assertEqual(pair[1].temporal.witnesses(0, 2), (1,))
        self.assertEqual(len(clocks), 2)

    @contextmanager
    def failure(self, error, pattern):
        """Observe real close and check public diagnostics even on abnormal exit."""
        with TemporaryFile(dir=self.root) as spool:
            with patch.object(replay, "TemporaryFile", return_value=spool) as opened:
                try:
                    yield spool
                except error as exc:
                    self.private_free("".join(traceback.format_exception(exc)))
                    self.private_free(repr(exc))
                    self.assertRegex(str(exc), pattern)
                else:
                    self.fail("Integrated computation returned after a failure")
                opened.assert_called_once()
                self.assertTrue(spool.closed)
            self.private_free(self.diagnostics.getvalue())

    def test_change_each_physical_input_during_measurement(self):
        measure = extraction._measure_snapshot
        for target in range(3):
            with self.subTest(target=target):
                rows = marked_records()
                paths = [self.archive(rows[:2]), self.archive(rows[:2], "jsonl.gz"),
                         self.archive(rows[2:], "late.jsonl")]

                def edit(*args):
                    output = measure(*args)
                    if args[0].index == 0:
                        with paths[target].open("ab") as stream:
                            stream.write(b"!")
                    return output

                with patch.object(extraction, "_measure_snapshot", edit), \
                        patch.object(temporal, "summarize_temporal", wraps=temporal.summarize_temporal) as done, \
                        self.failure(replay.ReplayError, "changed input"):
                    batch.analyze_batch_with_occurrences(paths, **self.options)
                done.assert_called_once()

    def test_source_replacement_and_spool_changes_after_last_measurement(self):
        path = self.archive(marked_records())
        overlap = batch.pair_overlap
        for change, reason in (("replace", "changed input"), ("edit", "integrity check"),
                               ("truncate", "spool length")):
            def corrupt(*args):
                result = overlap(*args)
                if change == "replace":
                    # Same bytes and length, different physical input.
                    replacement = self.root / "replacement"
                    replacement.write_bytes(path.read_bytes())
                    replacement.replace(path)
                elif change == "edit":
                    spool.seek(0)
                    spool.write(b"!")
                else:
                    spool.truncate(1)
                spool.flush()
                return result

            with self.subTest(change=change), patch.object(batch, "pair_overlap", corrupt), \
                    self.failure(replay.ReplayError, reason) as spool:
                batch.analyze_batch_with_occurrences([path], source_local=True, **self.options)

    def test_conflicting_replay_identity_aborts_before_occurrence_pass(self):
        path = self.archive(marked_records() + [row(4, "A", seq=3)])
        with patch.object(batch, "_logs_with_occurrences", side_effect=AssertionError), \
                self.failure(replay.ReplayError, "Conflicting records"):
            batch.analyze_batch_with_occurrences([path], **self.options)

    def test_real_reconciliation_rejects_missing_repeated_or_foreign_points(self):
        path = self.archive(marked_records())
        measure = extraction._measure_snapshot
        for defect in ("missing", "duplicate", "foreign"):
            seen = []

            def substitute(point, *args):
                snapshot, rows, evidence = measure(point, *args)
                if seen and defect == "duplicate":
                    evidence = seen[0]
                elif defect == "foreign":
                    evidence = replace(evidence, point=replace(point))
                seen.append(evidence)
                return snapshot, rows, evidence

            consume = engine.reconcile_snapshots

            def corrupt(view, stream, **settings):
                streams.append(stream)
                items = (s for s in stream if s.point.index != 1) if defect == "missing" else stream
                return consume(view, items, **settings)

            streams = []
            reason = "Missing logical" if defect == "missing" else "duplicate logical"
            with self.subTest(defect=defect), patch.object(engine, "reconcile_snapshots", corrupt), \
                    patch.object(extraction, "_measure_snapshot", substitute), \
                    patch.object(temporal, "summarize_temporal", side_effect=AssertionError), \
                    self.failure(ValueError, reason):
                batch.analyze_batch_with_occurrences([path], **self.options)
            self.assertEqual(inspect.getgeneratorstate(streams[0]), inspect.GEN_CLOSED)

    def test_interrupted_evidence_producer_midstream_and_after_last_yield(self):
        path = self.archive(marked_records())
        original = batch.BatchView.__iter__
        compute = batch._logs_with_occurrences
        for limit in (1, 3):
            delivered = []

            def interrupted(view):
                for pair in original(view):
                    delivered.append(pair[0].index)
                    yield pair
                    if len(delivered) == limit:
                        raise InterruptedError("producer interrupted")

            def disrupt(*args):
                with patch.object(batch.BatchView, "__iter__", interrupted):
                    return compute(*args)

            with patch.object(batch, "_logs_with_occurrences", disrupt), \
                    patch.object(temporal, "summarize_temporal", side_effect=AssertionError), \
                    self.failure(InterruptedError, "producer interrupted"):
                batch.analyze_batch_with_occurrences([path], **self.options)
            self.assertEqual(delivered, list(range(limit)))

    def test_temporal_rejection_after_finalization(self):
        path = self.archive(marked_records())
        summarize = temporal.summarize_temporal

        def truncate(result, points, **settings):
            return summarize(result, points[:-1], **settings)

        with patch.object(temporal, "summarize_temporal", truncate), \
                patch.object(batch, "measure_intervals", side_effect=AssertionError), \
                self.failure(ValueError, "Missing DOCSIS observation point"):
            batch.analyze_batch_with_occurrences([path], **self.options)

    def test_requested_local_failure_never_falls_back_to_global(self):
        path = self.archive(marked_records())
        measure = batch.measure_intervals

        def fail_local(*args, **kwargs):
            if "source" in kwargs:
                raise RuntimeError("local interval failure")
            return measure(*args, **kwargs)

        with patch.object(batch, "measure_intervals", fail_local), \
                self.failure(RuntimeError, "local interval failure"):
            batch.analyze_batch_with_occurrences([path], source_local=True, **self.options)

    def test_close_failure_with_and_without_prior_failure(self):
        path = self.archive(marked_records())
        for fail_first in (False, True):
            with TemporaryFile(dir=self.root) as spool:
                close = spool.close

                def fail_close():
                    close()
                    raise OSError("synthetic close failure")

                with patch.object(replay, "TemporaryFile", return_value=spool), \
                        patch.object(spool, "close", fail_close), \
                        patch.object(temporal, "summarize_temporal", wraps=temporal.summarize_temporal,
                                     side_effect=ValueError("temporal failure") if fail_first else None) as times, \
                        self.assertRaisesRegex(replay.ReplayError, "cleanup failed") as caught:
                    batch.analyze_batch_with_occurrences([path], **self.options)
                times.assert_called_once()
                self.assertTrue(spool.closed)
                self.private_free(repr(caught.exception))
                self.private_free(self.diagnostics.getvalue())
