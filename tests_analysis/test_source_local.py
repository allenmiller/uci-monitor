"""Source-local analytical integration with explicit synthetic inputs only."""

from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory, TemporaryFile
import unittest
from unittest.mock import patch

from analysis import batch_health as batch
from analysis.archive_replay import ReplayError, ReplaySnapshot
from analysis.batch_intervals import measure_intervals
from tests_analysis.test_batch_health import (A, B, DAY, MAC, MIDNIGHT, OTHER, SESSION,
                                             channel, sample, upstream)


def omit(line, field):
    record = json.loads(line)
    del record["capture"][field]
    return (json.dumps(record) + "\n").encode()


class LocalTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))

    def write(self, data, day=0, form="jsonl"):
        path = self.root / f"inform-{DAY + timedelta(days=day)}.{form}"
        path.write_bytes(gzip.compress(data) if form.endswith(".gz") else data)
        return path

    def split(self, base, supplement):
        return self.write(base, form="jsonl.gz"), self.write(supplement, form="late.jsonl")

    def analyze(self, *paths, **options):
        options.setdefault("source_local", True)
        options.setdefault("reference", [387])
        return batch.analyze_batch(paths, temp_dir=self.root, zone="UTC", **options)

    def both(self, *paths, **options):
        with patch("analysis.observation_replay.project_sources", side_effect=AssertionError):
            original = self.analyze(*paths, source_local=False, **options)
        self.assertNotIn("source_intervals", original)
        self.assertNotIn("pair_overlap", original)
        with patch.object(batch, "reconcile", wraps=batch.reconcile) as reconcile:
            result = self.analyze(*reversed(paths), **options)
        reconcile.assert_called_once()
        self.assertEqual({k: result[k] for k in original}, original)
        self.assertEqual(len(result["source_intervals"]), len(result["provenance"]["archives"]))
        return result

    def test_independent_days_full_global_suppression(self):
        a = self.write(sample(0, [channel()], ev_log_docsis=A) +
                       sample(2, [channel(120, 3)], ev_log_docsis=B+"\n"+B))
        b = self.write(sample(MIDNIGHT, [channel(200, 4)], ev_log_docsis=A) +
                       sample(MIDNIGHT+5, [channel(280, 4)], ev_log_docsis=A), 1)
        r = self.both(a, b, capacity=2)
        g = r["global_intervals"]
        self.assertEqual((g["candidates"], g["suppressed"], g["eligible"]), (3, 3, 0))
        self.assertIsNone(g["codewords"]["complete"]["totals"])
        first, second = r["source_intervals"].values()
        for local in (first, second):
            pair, = local["pairs"]
            self.assertTrue(pair.left.order_ambiguous)
            self.assertEqual(pair.continuity, "source_legacy")
            self.assertTrue(pair.eligible)
            self.assertEqual(pair.policy_version, 1)
            self.assertEqual(pair.interior, "possible")
            self.assertEqual(pair.global_candidate.continuity, "suppressed")
            self.assertEqual(pair.global_candidate.key, pair.key)
            self.assertEqual(local["codewords"]["statuses"]["complete"], 1)
        self.assertEqual(first["eligible_seconds"], 2)
        self.assertEqual(second["eligible_seconds"], 5)
        totals = first["codewords"]["complete"]["totals"]
        self.assertEqual(totals["received_delta"], 20)
        self.assertEqual(totals["uncorrectable_to_received"], Decimal(".15"))
        self.assertEqual(totals["uncorrectable_per_second"], Decimal("1.5"))
        self.assertEqual(second["codewords"]["complete"]["totals"]["received_delta"], 80)
        self.assertEqual(second["codewords"]["complete"]["largest_uncorrectable_burst"]
                         ["uncorrectable_delta"], 0)
        self.assertEqual(first["rolling_log"]["possible_saturation"], 1)
        self.assertEqual(second["rolling_log"]["possible_saturation"], 0)
        self.assertEqual(r["pair_overlap"], dict(global_eligible=0, local_eligible_memberships=2,
                          distinct_local_eligible=2, eligible_in_multiple_sources=0,
                          global_only=0, shared=0, local_only=2))
        self.assertNotIn(MAC, repr(r))

    def test_overlapping_clocks_and_equal_durations_are_distinct_pairs(self):
        base = sample(1, [channel()]) + sample(2, [channel(105)])
        late = sample(1, [channel(300)]) + sample(2, [channel(305)])
        r = self.both(*self.split(base, late))
        first, second = r["source_intervals"].values()
        self.assertNotEqual(first["pairs"][0].key, second["pairs"][0].key)
        self.assertEqual(r["pair_overlap"]["local_only"], 2)
        for source in (first, second):
            self.assertEqual(source["codewords"]["complete"]["totals"]["received_delta"], 5)

    def test_shared_pair_twins_and_consecutive_copies(self):
        a, b = sample(0, [channel()], seq=1), sample(1, [channel(109, 2)], seq=2)
        base, late = self.split(a+b, a+a+b+b)
        plain = self.write(a+b)
        r = self.both(plain, base, late)
        sources = r["source_intervals"]
        self.assertEqual(sources, self.analyze(late, base)["source_intervals"])
        self.assertEqual([s.role for s in sources], ["base", "supplement"])
        self.assertEqual([s["collapsed_copies"] for s in sources.values()], [0, 2])
        for key, local in sources.items():
            pair, = local["pairs"]
            self.assertEqual(pair.source, key)
            self.assertEqual(pair.local_sources, tuple(sources))
            self.assertEqual(pair.interior, "none")
            self.assertEqual(pair.continuity, "source_session")
            self.assertEqual(pair.global_candidate.continuity, "session")
            self.assertEqual(pair.left.sources, (0, 1))
            self.assertEqual([p.line for p in pair.left.positions], [1, 1, 2])
            self.assertEqual([p.line for p in pair.right.positions], [2, 3, 4])
            self.assertEqual(local["codewords"]["complete"]["totals"]["received_delta"], 9)
        self.assertEqual(r["pair_overlap"], dict(global_eligible=1, local_eligible_memberships=2,
                          distinct_local_eligible=1, eligible_in_multiple_sources=1,
                          global_only=0, shared=1, local_only=0))
        self.assertNotIn(SESSION, repr(r))

    def test_forced_interior_with_shared_anchors_and_mixed_identity(self):
        a, b, c = sample(1, [channel()], seq=1), sample(4), sample(2, [channel(120)], seq=2)
        r = self.both(*self.split(a+c, a+b+c))
        base, late = r["source_intervals"].values()
        pair, = base["pairs"]
        self.assertEqual((pair.left.index, pair.right.index), (0, 2))
        self.assertEqual(pair.interior, "forced")  # B's timestamp is outside A..C.
        self.assertIsNone(pair.global_candidate)
        self.assertEqual(pair.reasons, ("forced_interior",))
        self.assertEqual(base["codewords"]["slots"]["checked"], 0)
        self.assertEqual(late["suppression_reasons"], {"incomplete_identity": 2, "clock_regression": 1})
        self.assertEqual(r["pair_overlap"]["distinct_local_eligible"], 0)

    def test_possible_intervention_independent_of_priority_and_global_neighbors(self):
        a, c = sample(0, [channel()], seq=1), sample(2, [channel(130)], seq=2)
        x = sample(1)
        for first, second, i in ((a+x, a+c, 1), (a+c, a+x, 0)):
            r = self.both(*self.split(first, second))
            local = list(r["source_intervals"].values())[i]
            pair, = local["pairs"]
            self.assertEqual(pair.interior, "possible")
            self.assertTrue(pair.eligible)
            self.assertEqual(pair.left.sources, (0, 1))
            self.assertEqual(pair.right.index, i+1)
            if i:
                self.assertIsNone(pair.global_candidate)
            else:
                self.assertIn("order_ambiguous", pair.global_candidate.reasons)
            self.assertEqual(local["codewords"]["complete"]["totals"]["received_delta"], 30)
            self.assertEqual(r["pair_overlap"]["local_only"], 1)

    def test_midnight_global_only_boundary_and_one_batch_reference(self):
        def row(t, seq, second):
            return sample(t, [channel(100+seq), channel(200+seq, freq=second, slot=2)], seq=seq)
        a = self.write(row(86398, 1, 393) + row(86399, 2, 393))
        b = self.write(row(86400, 3, 399) + row(86401, 4, 399), 1)
        r = self.both(a, b, reference=None, verified_slots={"DS-SCQAM": [1, 2]})
        self.assertEqual(r["observations"]["rf"]["reference"]["frequencies_mhz"], (387,))
        self.assertEqual(r["pair_overlap"], dict(global_eligible=3, local_eligible_memberships=2,
                          distinct_local_eligible=2, eligible_in_multiple_sources=0,
                          global_only=1, shared=2, local_only=0))
        for local in r["source_intervals"].values():
            self.assertEqual(local["candidates"], 1)
            self.assertEqual(tuple(local["codewords"]["per_frequency"]), (387,))
            self.assertEqual(local["codewords"]["complete"]["totals"]["received_delta"], 1)
        self.assertEqual(r["global_intervals"]["codewords"]["complete"]["totals"]["received_delta"], 3)

    def test_session_continues_into_supplement_with_and_without_missing_day(self):
        first = self.write(sample(MIDNIGHT - 1, [channel()], seq=1))
        for day in (1, 2):
            start = day * MIDNIGHT
            base = self.write(sample(start, [channel(110)], seq=2), day, "jsonl.gz")
            late = self.write(sample(start + 1, [channel(120)], seq=3) +
                              sample(start + 2, [channel(126)], seq=4), day, "late.jsonl")
            r = self.both(first, base, late)
            early, middle, last = r["source_intervals"].values()
            self.assertEqual([s["candidates"] for s in (early, middle, last)], [0, 0, 1])
            self.assertEqual(last["codewords"]["complete"]["totals"]["received_delta"], 6)
            self.assertEqual(r["global_intervals"]["pairs"][0].reasons,
                             () if day == 1 else ("unselected_day",))
            self.assertEqual(r["pair_overlap"]["global_only"], 2 if day == 1 else 1)
            self.assertEqual(r["pair_overlap"]["shared"], 1)

    def test_unkeyed_repeats_and_clock_boundaries(self):
        a = sample(1, [channel()])
        r = self.both(self.write(a+a+sample(0, [channel(110)])+sample(1, [channel(115)])))
        local, = r["source_intervals"].values()
        self.assertEqual(local["observations"], 4)
        self.assertEqual([p.possible_duplicate for p in local["points"]], [True, True, False, False])
        self.assertEqual([p.seconds for p in local["pairs"]], [0, -1, 1])
        self.assertEqual(local["suppression_reasons"], {"equal_timestamp": 1, "clock_regression": 1})
        self.assertEqual(local["codewords"]["complete"]["totals"]["received_delta"], 5)

    def test_endpoint_rules_and_multiple_reasons(self):
        lines = [sample(0, seq=1), omit(sample(1, seq=2), "collector_id"),
                 sample(2, seq=4), sample(2, seq=4, modem=None),
                 omit(sample(3, seq=5), "session_sequence"),
                 sample(4, seq=1, session=OTHER, collector=SESSION), sample(5)]
        local, = self.both(self.write(b"".join(lines)))["source_intervals"].values()
        self.assertEqual([p.reasons for p in local["pairs"]], [
            (), ("sequence_gap",), ("device_unknown", "equal_timestamp", "sequence_tie"),
            ("device_unknown", "incomplete_identity"),
            ("collector_change", "session_change", "incomplete_identity"), ("incomplete_identity",)])
        self.assertEqual(local["dispositions"], {"source_session": 1, "suppressed": 5})

    def test_tied_groups_auxiliary_only_and_real_witness(self):
        # Both lower nodes precede both upper nodes via a bookkeeping vertex.
        a, c = sample(0, seq=1), sample(4, seq=2)
        x, y = sample(1, seq=1, modem=None), sample(3, seq=2, modem=None)
        r = self.both(*self.split(a+c, x+y))
        base, late = r["source_intervals"].values()
        self.assertEqual(base["pairs"][0].interior, "possible")
        self.assertEqual(base["eligible"], 1)
        self.assertEqual(late["suppression_reasons"], {"device_unknown": 1})
        # Shared A before X now forces the real X inside A..C via the auxiliary.
        r = self.both(*self.split(a+c, a+x+y))
        base, late = r["source_intervals"].values()
        self.assertEqual(base["pairs"][0].reasons, ("forced_interior",))
        self.assertEqual(late["pairs"][0].reasons, ("device_unknown", "sequence_tie"))

    def test_four_stage_accounting_resets_assignments_and_run_spans(self):
        def row(t, seq, x, y, slot=2):
            return sample(t, [channel(x, x//10), channel(y, freq=393, slot=slot)],
                          seq=seq, us_table=upstream(1))
        rows = [row(0, 1, 90, 90), row(1, 3, 95, 95), row(62, 4, 100, 100),
                row(63, 5, 110, 120), row(64, 6, 140, 1), row(65, 7, 10, 50, 3)]
        r = self.both(*self.split(b"".join(rows), sample(20)), reference=[387, 393])
        self.assertEqual(r["global_intervals"]["eligible"], 0)
        local, empty = r["source_intervals"].values()
        self.assertEqual(local["long_separations"], [(1, 2)])
        self.assertEqual(local["suppression_reasons"], {"sequence_gap": 1})
        cw = local["codewords"]
        self.assertEqual([cw["slots"][k] for k in ("potential", "eligible", "checked", "valid")],
                         [10, 8, 6, 3])
        self.assertEqual(cw["statuses"], dict(complete=1, partial=1, unavailable=2))
        self.assertEqual(cw["channel_rejections"],
                         {"decrease:total_received": 1, "decrease:total_received+uncorrectable": 1,
                          "assignment_change": 1})
        self.assertEqual(cw["complete"]["totals"]["received_delta"], 30)
        self.assertEqual(cw["complete"]["largest_uncorrectable_burst"]["uncorrectable_delta"], 1)
        self.assertEqual(cw["per_frequency"][387]["totals"]["received_delta"], 40)
        self.assertEqual(local["transitions"]["channels"]["DS-SCQAM", 393]["changes"], [(4, 5)])
        self.assertEqual([x["span_seconds"] for x in local["transitions"]["upstream"]["runs"]],
                         [0, 0, 3])
        self.assertIsNone(empty["codewords"]["complete"]["totals"])

    def test_no_bridge_and_no_cadence_across_exclusions(self):
        rows = [sample(i, [channel(total)], seq=seq, ev_log_docsis=log)
                for i, (seq, total, log) in enumerate([
                    (1, 100, A), (2, 103, B), (4, None, A), (5, 130, B),
                    (6, None, None), (7, 150, A), (8, 170, B)])]
        r = self.both(*self.split(b"".join(rows), sample(5)))
        local, _ = r["source_intervals"].values()
        cw = local["codewords"]
        self.assertEqual(cw["channel_rejections"], {"invalid_counter": 3})
        self.assertEqual(cw["complete"]["totals"]["received_delta"], 23)
        self.assertEqual([p["since_previous_change_seconds"] for p in local["rolling_log"]["pairs"]
                          if p["valid"]], [None, None, None])

    def test_independent_threshold_and_uptime_rules(self):
        rows = [sample(t, [channel(100 + i)], uptime=up, ev_log_docsis=A)
                for i, (t, up) in enumerate([(0, 1), (60, 61), (61, 1), (62, 2)])]
        r = self.both(*self.split(b"".join(rows), sample(0)), max_gap=30)
        local, _ = r["source_intervals"].values()
        self.assertEqual(local["long_separations"], [(0, 1)])
        states = local["transitions"]["channels"]["DS-SCQAM", 387]
        self.assertEqual([run["span_seconds"] for run in states["runs"]], [62])
        self.assertEqual(local["rolling_log"]["rejections"], {"excessive_gap": 1, "uptime_decrease": 1})
        self.assertEqual(local["rolling_log"]["valid_seconds"], 1)
        self.assertEqual(local["codewords"]["pair_rejections"]["uptime_decrease"], 1)
        self.assertEqual(local["codewords"]["complete"]["totals"]["received_delta"], 1)

    def test_empty_reference_never_rederived_from_one_source(self):
        base = sample(0, [channel()]) + sample(1, [channel(110)])
        late = sample(2, [channel(freq=393)]) + sample(3, [channel(120, freq=393)])
        r = self.both(*self.split(base, late), reference=None, verified_slots={"DS-SCQAM": [1]})
        self.assertEqual(r["observations"]["rf"]["reference"]["frequencies_mhz"], ())
        for local in r["source_intervals"].values():
            self.assertEqual(local["eligible"], 1)
            self.assertEqual(local["codewords"]["pair_rejections"], {"empty_reference": 1})
            self.assertIsNone(local["codewords"]["complete"]["totals"])
            self.assertIsNone(local["codewords"]["slots"]["valid_of_all"])

    def test_empty_and_singleton_projections(self):
        r = self.both(*self.split(b"", sample(0)))
        self.assertEqual([s["observations"] for s in r["source_intervals"].values()], [0, 1])
        for local in r["source_intervals"].values():
            self.assertEqual(local["pairs"], ())
            self.assertIsNone(local["eligible_share"])
            self.assertIsNone(local["codewords"]["complete"]["largest_uncorrectable_burst"])

    def test_preflight_rejects_misalignment_even_on_suppressed_pair(self):
        path = self.write(sample(0)+sample(0)+sample(1))
        local, = self.analyze(path)["source_intervals"].values()
        points = local["points"]
        a, b = local["pairs"]
        self.assertFalse(a.eligible)
        self.assertFalse(replace(a, continuity="session").eligible)
        self.assertFalse(replace(b, continuity="legacy_local").eligible)
        for bad in ((b,), (a, b, b), (b, a), (replace(a, right=a.left), b),
                    (a, replace(b, left=b.right, right=b.left)), (a, replace(b, seconds=99)),
                    (a, replace(b, domain="global")), (a, replace(b, source=None))):
            with self.assertRaises(ReplayError):
                measure_intervals(points, bad, None, None, None, 60, source=a.source)
        for plans in ({}, {a.source: (points, (b,))}, {a.source: (points[1:], (b,))}):
            with patch.object(batch.BatchView, "source_plans", return_value=plans), \
                    patch.object(batch.batch_channels, "observe", side_effect=AssertionError), \
                    self.assertRaises(ReplayError):
                self.analyze(path)

    def test_requested_scope_cannot_fall_back(self):
        paths = self.split(sample(0)+sample(1), sample(2)+sample(3))
        with self.assertRaises(ValueError):
            self.analyze(*paths, source_local="false")
        with patch("analysis.observation_replay.project_sources", side_effect=MemoryError), \
                self.assertRaises(MemoryError):
            self.analyze(*paths)
        calls = []

        def fail_last(*args, **kwargs):
            calls.append(kwargs.get("source"))
            if len(calls) == 3:
                raise ReplayError("synthetic failure")
            return measure_intervals(*args, **kwargs)

        with patch.object(batch, "measure_intervals", fail_last), self.assertRaises(ReplayError):
            self.analyze(*paths)
        self.assertIsNone(calls[0])
        self.assertEqual([key.role for key in calls[1:]], ["base", "supplement"])

    def test_reconciliation_conflicts_fail_before_local_analysis(self):
        a, b = sample(0, seq=1), sample(1, seq=2)
        for base, late in ((a+b, b+a), (a, sample(1, seq=1)),
                           (a, sample(1, seq=2, modem="02:00:00:00:00:02"))):
            with patch.object(batch, "measure_intervals", side_effect=AssertionError), \
                    self.assertRaises(ReplayError):
                self.analyze(*self.split(base, late))

    def test_final_integrity_and_cleanup_failures_prevent_return(self):
        verify = ReplaySnapshot.verify
        for target in ("source", "spool"):
            path = self.write(sample(0)+sample(1))
            calls = []

            def intercept(snapshot):
                calls.append(snapshot)
                if len(calls) == 2:
                    if target == "source":
                        path.write_bytes(sample(1)+sample(2))
                    else:
                        snapshot._spool.seek(0)
                        snapshot._spool.write(b"!")
                verify(snapshot)

            with patch.object(ReplaySnapshot, "verify", intercept), self.assertRaises(ReplayError):
                self.analyze(path)
            self.assertEqual(len(calls), 2)
            self.assertTrue(calls[0]._spool.closed)
        with TemporaryFile(dir=self.root) as spool:
            with patch("analysis.archive_replay.TemporaryFile", return_value=spool), \
                    patch.object(spool, "close", side_effect=OSError), \
                    self.assertRaisesRegex(ReplayError, "cleanup failed"):
                self.analyze(path)
