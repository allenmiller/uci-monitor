"""Synthetic qualification, with no historical data source or parameter."""

from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from decimal import Decimal
import gzip
from io import StringIO
import traceback
import unittest
from unittest.mock import patch

import pandas as pd

from analysis import docsis_temporal
from tests_analysis.reference_docsis_3d import reference
from tests_analysis.verify_3d import (Mismatch, compare_control, compare_synthetic, control_projection,
                                      same, verify)
from tests_analysis.test_batch_health import DAY, EPOCH, MIDNIGHT, channel, sample
from tests_analysis.test_docsis_reconciliation import calendar, row, Y
from tests_analysis.test_docsis_temporal import FOLD_0, FOLD_1, ORDINARY


BASE = f"inform-{DAY}.jsonl"
GZ = BASE + ".gz"
LATE = f"inform-{DAY}.late.jsonl"
MARKER = "SYNTHETIC_PRIVATE_81"
CLOCK = "SYNTHETIC_CLOCK_19"
LINE = "01-01 00:00:00 T3 timeout " + MARKER


class ExactComparison(unittest.TestCase):
    def test_nested_types_keys_order_and_missing_values(self):
        for a, b in ((True, 1), (0, False), (1, 1.0), (None, pd.NA), (None, pd.NaT),
                     ({}, {"x": None}), ((), []), ([1, 2], [2, 1]), ((1, 2), (1, 1)),
                     ({(True,): 2}, {(1,): 2}), ({True}, {1}), (frozenset(), set()),
                     ({Decimal("387"): 0}, {387: 0}), (0.0, -0.0)):
            with self.subTest(kind=type(a).__name__):
                self.assertFalse(same({"k": [(a,)]}, {"k": [(b,)]}))
                self.assertTrue(same(a, a))

    def test_decimal_counter_and_nanosecond_precision(self):
        self.assertFalse(same(2**60, 2**60 + 1))
        self.assertFalse(same(Decimal("387.000000000000001"), Decimal("387")))
        moment = pd.Timestamp(EPOCH * 10**9, unit="ns", tz="UTC")
        self.assertFalse(same(moment, moment + pd.Timedelta(1, "ns")))
        self.assertFalse(same(moment, moment.as_unit("us")))
        self.assertFalse(same(moment, moment.tz_convert("America/Los_Angeles")))
        self.assertTrue(same(pd.NaT, pd.NaT))
        self.assertTrue(same(pd.NA, pd.NA))


class Fixtures(unittest.TestCase):
    def compute(self, files, zone="UTC", capacity=2):
        return compare_synthetic(files, zone=zone, capacity=capacity)[:3]


class SyntheticComparison(Fixtures):
    def test_all_dispositions_and_competing_signatures(self):
        records = [sample(1, modem=None, ev_log_docsis=LINE),
                   sample(2, time={CLOCK: [True]}, ev_log_docsis=LINE + "\n" + MARKER),
                   calendar(10, FOLD_0, extra=(Y,)), calendar(20, FOLD_1, extra=(Y, Y)),
                   calendar(30, ORDINARY, count=0, extra=(Y,)),
                   sample(40, time=EPOCH + 86400, ev_log_docsis=LINE + "\n" + LINE)]
        ref, _, _ = self.compute({BASE: b"".join(records)}, "America/Los_Angeles")
        self.assertEqual(ref["groups"]["sightings"], dict(D=1, P=1, U=1, Q=4, R=2, F=2))
        resolved, fold, conflict = ref["groups"]["families"]
        self.assertEqual(resolved["first"].value, (EPOCH + 2) * 10**9)
        self.assertEqual([(t.value, n) for t, n in resolved["levels"]], [((EPOCH + 40) * 10**9, 1)] * 2)
        self.assertEqual([(d, m[:2]) for d, _, m in ref["groups"]["exclusions"]],
                         [("D", (0, (0,))), ("P", (1, (1,)))])
        self.assertEqual(fold["supports"][0][0], ("F", 2025, None))
        self.assertEqual([m[3] for m in fold["supports"][0][1]], [0, 1])
        self.assertEqual([(t.value, n) for t, n in fold["levels"]], [((EPOCH + 10) * 10**9, 1)])
        self.assertEqual([(sig[:2], m) for sig, _, m in conflict["supports"]],
                         [(("F", 2025), 2), (("R", 2024), 1)])
        self.assertIsNone(conflict["levels"])
        self.assertEqual(ref["groups"]["candidates"], 3)
        self.assertEqual(ref["groups"]["candidates_by_type"], {"T3 timeout": 3})
        for word in (MARKER, CLOCK):
            self.assertNotIn(word, repr(ref))

    def test_unresolved_in_conflict_and_unresolved_only(self):
        data = (row(0, "AAB", time=False) + row(1, "A") + row(2, "A", time=EPOCH + 365*86400))
        ref, _, _ = self.compute({BASE: data})
        self.assertEqual(ref["groups"]["sightings"]["U"], 3)
        self.assertEqual([f["disposition"] for f in ref["groups"]["families"]], ["Q", "U"])
        self.assertEqual(ref["state"], "no_eligible_family")

    def test_empty_unavailable_and_zero_point_selections(self):
        for data, state in [(b"", "no_points"), (sample(1) + sample(2, ev_log_docsis=1), "no_available_logs"),
                            (row(1, "") + b"partial", "empty_logs_only")]:
            self.assertEqual(self.compute({BASE: data})[0]["state"], state)

    def test_exact_message_keys_and_structured_metadata(self):
        text = ("01-01 00:00:00 [warning] CM-STATUS message sent. Event Type Code: 16; "
                "Chan ID: 21; OFDM/OFDMA Profile ID: 8")
        lines = [text, text + "  ", text + ".", text.replace("21", "20"), text + "; Chan ID: 2"]
        ref, _, _ = self.compute({BASE: sample(1, ev_log_docsis="\n".join(lines))})
        self.assertEqual(len(ref["groups"]["families"]), 4)
        self.assertEqual(ref["groups"]["candidates_by_type"], {"CM-STATUS 16": 5})
        self.assertIsNone(ref["sightings"][-1]["docsis_channel_id"])

    def test_modern_rollover_and_counter_precision(self):
        a = sample("86399.999999999", [channel(2**60)], seq=1, ev_log_docsis=LINE)
        b = sample(MIDNIGHT, [channel(2**60 + 1)], seq=2, ev_log_docsis=LINE)
        ref, health, _ = self.compute({BASE: a, "inform-2025-01-02.jsonl": b})
        self.assertEqual(ref["overlap"]["global_only"], 1)
        self.assertEqual(health["global_intervals"]["codewords"]["complete"]["totals"]["received_delta"], 1)

    def test_legacy_interleaving_twins_and_duplicate_positions(self):
        a, b = row(1, "A"), row(2, "AA")
        ref, _, _ = self.compute({BASE: a+b, GZ: gzip.compress(a+b), LATE: a+b})
        self.assertEqual(ref["overlap"]["local_only"], 2)
        self.assertEqual(ref["counts"]["physical_records"], 6)
        self.assertTrue(all(c[5] and c[6] for c in ref["coverage"]))
        self.assertEqual(ref["groups"]["families"][0]["levels"][1][1], 2)
        members = ref["groups"]["families"][0]["supports"][0][1]
        self.assertEqual([(m[0], len(m[1])) for m in members], [(0, 1), (1, 2), (2, 1), (3, 2)])
        self.assertEqual([(t.value, n) for t, n in ref["groups"]["families"][0]["levels"]],
                         [((EPOCH + 1) * 10**9, 2), ((EPOCH + 2) * 10**9, 2)])
        a, b = row(1, "A", seq=1), row(2, "AA", seq=2)
        ref, _, _ = self.compute({BASE: a+b, GZ: gzip.compress(a+b), LATE: a+a+b+b})
        self.assertEqual(ref["counts"], dict(physical_records=8, redundant_representation_records=2,
                                             prepared_records=6, duplicate_records=4, logical_records=2))
        self.assertEqual(ref["overlap"]["eligible_in_multiple_sources"], 1)
        self.assertEqual(ref["groups"]["families"][0]["levels"][1][1], 1)

    def test_forced_interior_and_clock_regression(self):
        a, c = row(1, "A", seq=1), row(2, "A", seq=2)
        ref, _, _ = self.compute({GZ: gzip.compress(a+c), LATE: a+row(5, "AAA")+c})
        self.assertEqual(ref["domains"][1][1][0][-1], "forced")
        self.assertEqual(ref["overlap"]["local_eligible_memberships"], 0)

    def test_rolling_replacement_order_gap_and_rejections(self):
        data = (row(0, "AA") + row(1, "BC") + row(2, "CB") + row(65, "A")
                + sample(66, uptime=1) + row(67, "B"))
        ref, ordinary, pair = self.compute({BASE: data})
        rows = ref["rolling"][0]
        self.assertTrue(rows[0]["possible_saturation"])
        self.assertTrue(rows[1]["order_only"])
        self.assertEqual([r["reason"] for r in rows[2:]],
                         ["excessive_gap", "current_missing|uptime_decrease", "previous_missing"])
        for health in (ordinary, pair[0]):
            health["global_intervals"]["rolling_log"]["pairs"][0]["common"] = 1
        with self.assertRaisesRegex(Mismatch, "^rolling pair$"):
            verify(ref, ordinary, pair)

    def test_clock_gap_and_exact_text(self):
        clock = int(pd.Timestamp("2025-03-09T11:00Z").timestamp())
        gap = "03-09 02:30:00 T3 timeout"
        data = sample(0, time=clock, ev_log_docsis="\n".join(
            (gap, gap+"  ", gap.lower(), gap.replace("T3 ", "T3  "))))
        ref, _, _ = self.compute({BASE: data}, "America/Los_Angeles")
        self.assertEqual(ref["groups"]["sightings"]["U"], 4)
        self.assertEqual(len(ref["groups"]["families"]), 3)

    def test_reference_at_synthetic_record_limit(self):
        data = b"".join(row(i, "AA", seq=i+1) for i in range(128))
        ref, _, _ = self.compute({BASE: data})
        self.assertEqual(ref["groups"]["sightings"]["R"], 256)
        self.assertEqual(ref["groups"]["candidates"], 2)

    def test_reject_malformed_input_without_content_in_diagnostics(self):
        a = row(1, "A", seq=1)
        for files in ({BASE: MARKER.encode()+b"\n"}, {BASE: a, GZ: gzip.compress(a+a)},
                      {BASE: a+row(2, "B", seq=1)}, {LATE: a}, {BASE: a*129},
                      {GZ: gzip.compress(a+b"partial")}, {BASE: a+row(2, "B", seq=2)+a}):
            with self.assertRaisesRegex(ValueError, "Synthetic reference input rejected"):
                reference(files)

    def test_reject_equal_corruption_in_both_health_results(self):
        ref, health, pair = self.compute({BASE: row(1, "A")})
        for value in (health, pair[0]):
            value["observations"]["docsis"]["sightings"][0]["ordinal"] = False
        self.assertTrue(same(health, pair[0]))
        with self.assertRaisesRegex(Mismatch, "^sightings$"):
            verify(ref, health, pair)

    def test_malformed_result_error_suppresses_payload(self):
        ref, health, pair = self.compute({BASE: sample(1, ev_log_docsis=LINE)})
        with patch.object(docsis_temporal.TemporalEvidence, "witnesses", side_effect=ValueError(MARKER)):
            with self.assertRaisesRegex(Mismatch, "^invalid result$") as failure:
                verify(ref, health, pair)
        self.assertIsNone(failure.exception.__context__)

    def test_health_hidden_dataclass_and_type_corruption(self):
        ref, health, pair = self.compute({BASE: row(1, "A")})
        pair[0]["observations"]["docsis"]["nonblank_lines"] = True
        with self.assertRaisesRegex(Mismatch, "^health$"):
            verify(ref, health, pair)
        t = pair[1].temporal
        self.assertFalse(same(t, replace(t, _capture_utc=())))

    def test_bound_control_inventory_and_exact_counters(self):
        data = sample(1, [channel(0)], seq=1) + sample(2, [channel(2**60+1)], seq=2)
        _, health, _ = self.compute({BASE: data})
        # Supply fixed synthetic provenance even in a checkout without a Git directory.
        health["provenance"].update(git_revision="a"*40, analysis_worktree_dirty=False)
        prior = control_projection(health, {})
        p = prior["provenance"]
        prior["run_id"] = "b"*32
        p["git_revision"] = "c"*40
        physical = p["archives"][0]["physical_inputs"][0]
        physical.update(device=1, inode=2, mtime_ns=3, ctime_ns=4)
        binding = ("b"*32, "c"*40, ((1, 2, 3, 4),))
        compare_control(health, prior, binding, {})
        with self.assertRaisesRegex(Mismatch, "^control binding$"):
            compare_control(health, prior, ("d"*32, *binding[1:]), {})
        totals = prior["source_intervals"][0]["codewords"]["complete"]["totals"]
        self.assertEqual(totals["received_delta"], 2**60+1)
        totals["received_delta"] -= 1
        with self.assertRaisesRegex(Mismatch, "^v1 control$"):
            compare_control(health, prior, binding, {})
        totals["received_delta"] += 1
        prior["global_intervals"]["eligible"] = True
        with self.assertRaisesRegex(Mismatch, "^v1 control$"):
            compare_control(health, prior, binding, {})

    def test_selected_frequency_and_counter_changes_fail_health_comparison(self):
        data = sample(1, [channel(0)], seq=1) + sample(2, [channel(2**60)], seq=2)
        ref, ordinary, pair = self.compute({BASE: data})
        totals = pair[0]["global_intervals"]["codewords"]["complete"]["totals"]
        totals["received_delta"] += 1
        with self.assertRaisesRegex(Mismatch, "^health$"):
            verify(ref, ordinary, pair)
        totals["received_delta"] -= 1
        pair[0]["observations"]["rf"]["reference"]["frequencies_mhz"] = (387,)
        with self.assertRaisesRegex(Mismatch, "^health$"):
            verify(ref, ordinary, pair)


class Corruption(Fixtures):
    # Use two equal-weight families. Every mutation keeps the aggregate counts fixed.
    def setUp(self):
        files = {BASE: row(1, "AB", seq=1) + row(1, "AB", seq=2) + row(2, "AB", seq=3)}
        self.ref, self.health, (self.paired, self.evidence) = self.compute(files)
        self.time = self.evidence.temporal
        self.r = self.evidence.reconciliation
        self.a, self.b = self.r.families

    def reject(self, reason, *, families=None, times=None):
        r = replace(self.r, families=families or self.r.families)
        self.assertEqual(r.sightings, self.r.sightings)
        self.assertEqual(r.candidates_by_type, self.r.candidates_by_type)
        self.assertEqual(sum(f.candidates for f in r.families), self.r.candidates)
        t = replace(self.time, reconciliation=r, families=times or self.time.families)
        pair = self.paired, replace(self.evidence, temporal=t)
        self.assertEqual(sum(x.witness_count for f in t.families for x in f.thresholds), 4)
        output = StringIO()
        with redirect_stderr(output), redirect_stdout(output):
            try:
                verify(self.ref, self.health, pair)
            except Mismatch as exc:
                self.assertEqual(str(exc), reason)
                self.assertNotIn(MARKER, "".join(traceback.format_exception(exc)))
            else:
                self.fail("Undetected corruption")
        self.assertEqual(output.getvalue(), "")

    def test_swapped_ordinals(self):
        def shift(f, ordinal):
            s, = f.supports
            updated = (*s.members[:-1], replace(s.members[-1], ordinals=(ordinal,)))
            return replace(f, supports=(replace(s, members=updated),))
        self.reject("membership", families=(shift(self.a, 1), shift(self.b, 0)))

    def test_swapped_classifications(self):
        self.reject("classification", families=(replace(self.a, classification=self.b.classification),
                                                replace(self.b, classification=self.a.classification)))

    def test_signature_year(self):
        s, = self.a.supports
        changed = replace(s, signature=replace(s.signature, local_year=2024))
        self.reject("signature", families=(replace(self.a, supports=(changed,)), self.b))

    def test_boolean_ordinal_is_not_index_zero(self):
        s, = self.a.supports
        first = replace(s.members[0], ordinals=(False,))
        self.assertEqual(first, s.members[0])
        changed = replace(s, members=(first, *s.members[1:]))
        self.reject("membership", families=(replace(self.a, supports=(changed,)), self.b))

    def test_threshold_one_nanosecond(self):
        a, b = self.time.families
        level, = a.thresholds
        new = replace(level, capture_utc=level.capture_utc + pd.Timedelta(1, "ns"))
        self.reject("threshold", times=(replace(a, thresholds=(new,)), b))

    def test_earliest_content_one_nanosecond(self):
        a, b = self.time.families
        self.reject("earliest content", times=(
            replace(a, earliest_content_capture_utc=a.earliest_content_capture_utc - pd.Timedelta(1, "ns")), b))

    def test_same_count_wrong_witnesses(self):
        for bad in ((0, 2), (0, 0), (1, 0), (False, 1)):
            with self.subTest(bad=bad), patch.object(docsis_temporal.TemporalEvidence, "witnesses", return_value=bad):
                self.reject("witnesses")
