"""Synthetic batch computation checks. No historical or operational inputs."""

from datetime import date, datetime, timedelta
from decimal import Decimal
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory, TemporaryFile
import unittest
from unittest.mock import patch

from analysis import batch_health as batch
from analysis.archive_replay import ReplayError, ReplaySnapshot
from analysis.batch_channels import DOWNSTREAM as DS


DAY = date(2025, 1, 1)
EPOCH = 1735689600
MIDNIGHT = 86400
MAC = "02:00:00:00:00:01"
SESSION = "aaaaaaaa-0000-4000-8000-000000000001"
COLLECTOR = "bbbbbbbb-0000-4000-8000-000000000002"
OTHER = "cccccccc-0000-4000-8000-000000000003"
UPSTREAM_MHZ = (16.4, 22.8, 29.2, 35.6)
A = "01-01 00:00:00 [warning] T3 timeout synthetic-message"
B = "01-01 00:00:01 [notice] CM-STATUS Event Type Code: 16"
MISSING = object()


def channel(total=100, errors=0, freq=387, slot=1, **extra):
    row = dict(ch_id=slot, freq=freq, state="Locked", pwr=1, snr=38,
               total_received=total, correctable=0, uncorrectable=errors)
    return {**row, **extra}


def upstream(power):
    return [channel(freq=f, slot=i, pwr=power) for i, f in enumerate(UPSTREAM_MHZ)]


def sample(t, rows=MISSING, *, seq=None, session=SESSION, collector=COLLECTOR, modem=MAC, **fields):
    stamp = str(Decimal(EPOCH) + Decimal(str(t)))
    capture = dict(timestamp=stamp)
    if seq is not None:
        capture.update(session_sequence=seq, session_id=session, collector_id=collector)
    doc = {"time": stamp, "uptime": 100, **fields}
    if rows is not MISSING:
        doc["ds_table"] = rows
    header = {} if modem is None else {"mac": modem}
    return (json.dumps(dict(header=header, capture=capture, document=doc)) + "\n").encode()


class BatchTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))

    def write(self, content, day=0, form="jsonl"):
        path = self.root / f"inform-{DAY + timedelta(days=day)}.{form}"
        path.write_bytes(gzip.compress(content) if form.endswith(".gz") else content)
        return path

    def analyze(self, *paths, **settings):
        settings.setdefault("zone", "UTC")
        return batch.analyze_batch(paths, temp_dir=self.root, **settings)

    def one(self, *rows, **settings):
        return self.analyze(self.write(b"".join(rows)), **settings)

    def test_independent_sources_still_supply_rf_and_logs(self):
        a = self.write(sample(0, [channel()], ev_log_docsis=A) + sample(10, [channel(110)]))
        b = self.write(sample(MIDNIGHT, [channel(pwr=3)]) +
                       sample(MIDNIGHT+10, [channel(120, pwr=3)]), 1)
        with patch.object(batch, "reconcile", wraps=batch.reconcile) as reconcile, \
                patch("analysis.codeword_errors.compare", side_effect=AssertionError), \
                patch("analysis.docsis_log_coverage.compare", side_effect=AssertionError):
            result = self.analyze(b, a, reference=[387])
        reconcile.assert_called_once()
        obs, g = result["observations"], result["global_intervals"]
        self.assertEqual((obs["capture"]["count"], obs["capture"]["ambiguous"]), (4, 4))
        self.assertEqual(obs["rf"]["distributions"][0]["power_median"], 2)
        self.assertEqual(obs["docsis"]["by_type"], {"T3 timeout": 1})
        self.assertEqual((g["candidates"], g["eligible"], g["suppressed"]), (3, 0, 3))
        self.assertEqual(g["suppression_reasons"], {"order_ambiguous": 3, "legacy_cross_source": 1})
        self.assertEqual((g["shared_source"], g["disjoint_sources"]), (2, 1))
        self.assertEqual(g["eligible_share"], 0)
        self.assertEqual(g["long_separations"], [])
        self.assertEqual(g["codewords"]["slots"]["potential"], 3)
        self.assertIsNone(g["codewords"]["slots"]["valid_of_checked"])
        self.assertIsNone(g["codewords"]["complete"]["totals"])
        self.assertIsNone(g["codewords"]["complete"]["largest_uncorrectable_burst"])
        self.assertEqual(g["rolling_log"]["pairs"], [])
        self.assertEqual(len(g["transitions"]["channels"][DS, 387]["runs"]), 4)
        for private in (MAC, SESSION, "synthetic-message", str(self.root)):
            self.assertNotIn(private, repr(result))

    def test_modern_midnight_exact_increments_rates_and_peak(self):
        big = 2**60
        first = self.write(sample("86399.5", [channel(big, 2)], seq=10))
        second = self.write(sample(86400, [channel(big+10, 5, correctable=2)], seq=11) +
                            sample(86402, [channel(big+40, 8, correctable=3)], seq=12), 1)
        g = self.analyze(second, first, verified_slots={DS: [1]})["global_intervals"]
        self.assertEqual(g["dispositions"], {"session": 2})
        self.assertEqual(g["disjoint_sources"], 1)
        self.assertEqual(g["eligible_seconds"], Decimal("2.5"))
        first_pair = g["pairs"][0]
        self.assertEqual((first_pair.left.sources, first_pair.right.sources), ((0,), (1,)))
        self.assertEqual(first_pair.seconds, Decimal(".5"))
        total = g["codewords"]["complete"]
        self.assertEqual(total["totals"]["received_delta"], 40)
        self.assertEqual(total["totals"]["correctable_to_received"], Decimal(".075"))
        self.assertEqual(total["totals"]["uncorrectable_to_received"], Decimal(".15"))
        self.assertEqual(total["totals"]["uncorrectable_per_second"], Decimal("2.4"))
        self.assertEqual(total["largest_uncorrectable_burst"]["left"], 0)
        self.assertEqual(total["largest_uncorrectable_burst"]["uncorrectable_per_second"], 6)

    def test_larger_slower_increment_wins_over_faster_burst(self):
        result = self.one(sample(0, [channel(100, 1)]), sample(10, [channel(200, 11)]),
                          sample(11, [channel(220, 17)]), reference=[387])
        cw = result["global_intervals"]["codewords"]
        self.assertEqual(cw["pairs"][1]["complete"]["uncorrectable_per_second"], 6)
        for summary in (cw["complete"], cw["per_frequency"][387]):
            peak = summary["largest_uncorrectable_burst"]
            self.assertEqual((peak["left"], peak["right"], peak["elapsed_seconds"]), (0, 1, 10))
            self.assertEqual((peak["uncorrectable_delta"], peak["uncorrectable_per_second"]), (10, 1))
            self.assertEqual(summary["totals"]["uncorrectable_delta"], 16)

    def test_equivalent_representations_and_reconciled_supplement(self):
        a, b, c = (sample(t, [channel(100+t)], seq=t+1) for t in range(3))
        plain = self.write(a+b)
        gz = self.write(a+b, form="jsonl.gz")
        late = self.write(b+b+c, form="late.jsonl")
        self.assertEqual(self.analyze(plain)["observations"], self.analyze(gz)["observations"])
        result = self.analyze(late, gz, plain, reference=[387])
        alternate = self.analyze(gz, late, reference=[387])
        self.assertEqual(alternate["global_intervals"], result["global_intervals"])
        stats = result["provenance"]["observations"]
        self.assertEqual([stats[k] for k in ("physical_records", "redundant_representation_records",
                                              "prepared_records", "duplicate_records", "logical_records")],
                         [7, 2, 5, 2, 3])
        shared = result["observations"]["points"][1]
        self.assertEqual(shared.sources, (0, 1))
        self.assertEqual([p.line for p in shared.positions], [2, 1, 2])
        self.assertEqual(result["global_intervals"]["shared_source"], 2)
        self.assertEqual(result["global_intervals"]["codewords"]["complete"]["totals"]["received_delta"], 2)

    def test_session_reaches_new_supplement_then_changes_collector(self):
        first = self.write(sample(86399, [channel()], seq=1))
        second = self.write(sample(86400, [channel(103)], seq=2), 1, "jsonl.gz")
        changed = sample(86402, [channel(150)], seq=1, session=OTHER, collector=SESSION)
        late = self.write(sample(86401, [channel(108)], seq=3) + changed, 1, "late.jsonl")
        g = self.analyze(late, second, first, reference=[387])["global_intervals"]
        self.assertEqual([p.continuity for p in g["pairs"]], ["session", "session", "suppressed"])
        self.assertEqual(g["pairs"][-1].reasons, ("collector_change", "session_change"))
        self.assertEqual(g["disjoint_sources"], 2)
        self.assertEqual(g["codewords"]["complete"]["totals"]["received_delta"], 8)

    def test_conflict_cycle_and_orphan_fail_closed(self):
        a = sample(0, seq=1)
        gz = self.write(a, form="jsonl.gz")
        late = self.write(sample(1, seq=1), form="late.jsonl")
        with self.assertRaisesRegex(ReplayError, "Conflicting records"):
            self.analyze(gz, late)
        with self.assertRaises(ReplayError):
            self.analyze(late)
        with self.assertRaises(ReplayError):
            self.analyze(gz, self.write(sample(2)))
        with self.assertRaisesRegex(ReplayError, "Contradictory"):
            self.one(sample(1, seq=2), a)
        with self.assertRaisesRegex(ReplayError, "Conflicting known"):
            self.one(a, sample(1, modem="02:00:00:00:00:02"))

    def test_inventory_intersection_availability_and_exclusions(self):
        other = channel(freq=393, slot=2)
        rows = [sample(0), sample(1, "invalid"), sample(2, []),
                sample(3, [channel()]), sample(4, [channel(), other]),
                sample(5, [channel(), channel(freq=399, slot=2)]),
                sample(6, [channel(), {**other, "state": "Unlocked"}])]
        result = self.one(*rows, verified_slots={DS: [1, 2]})
        rf = result["observations"]["rf"]
        self.assertEqual(rf["table_counts"][DS],
                         dict(missing=1, invalid=1, incomplete=2, complete=3))
        self.assertEqual(rf["reference"]["frequencies_mhz"], (387,))
        self.assertEqual(rf["reference"]["contributing_indexes"], [4, 5, 6])
        self.assertEqual(rf["reference"]["excluded_inventories"],
                         dict(missing=1, invalid=1, incomplete=2))
        state = rf["availability"][DS, 393]
        self.assertEqual((state["active"], state["inactive"], state["absent"], state["unknown"]),
                         (1, 1, 1, 4))
        self.assertEqual(state["measured_availability"], Decimal(1)/3)
        self.assertEqual(state["sample_presence"], Decimal(1)/7)
        self.assertEqual(result["global_intervals"]["codewords"]["slots"]["checked"], 3)

    def test_unverified_plan_cannot_establish_absence(self):
        a = sample(0, [channel()])
        b = sample(1, [channel(105)])
        obs = self.one(a, b)["observations"]
        self.assertEqual(obs["rf"]["reference"]["empty_reason"], "no_complete_inventory")
        overridden = self.one(a, b, reference=[387, 393])
        radio = overridden["observations"]["rf"]
        self.assertEqual(radio["reference"]["method"], "explicit")
        self.assertIsNone(radio["availability"][DS, 393]["measured_availability"])
        pair = overridden["global_intervals"]["codewords"]["pairs"][0]
        self.assertEqual(pair["status"], "partial")
        self.assertEqual(pair["channels"][393]["reason"], "unknown_membership")
        self.assertEqual(pair["channels"][387]["received_delta"], 5)
        proven = self.one(a, b, reference=[387, 393], verified_slots={DS: [1]})
        state = proven["observations"]["rf"]["availability"][DS, 393]
        self.assertEqual((state["absent"], state["measured_availability"]), (2, 0))
        pair = proven["global_intervals"]["codewords"]["pairs"][0]
        self.assertEqual(pair["channels"][393]["reason"], "missing_channel")

    def test_missing_extra_and_changed_slots_do_not_prove_absence(self):
        second = channel(freq=393, slot=2)
        rows = [sample(0, [channel(), second]), sample(1, [channel(102)]),
                sample(2, [channel(105), second, channel(freq=399, slot=3)]),
                sample(3, [channel(109), channel(freq=399, slot=3)])]
        result = self.one(*rows, verified_slots={DS: [2, 1]})
        self.assertEqual(result["parameters"]["verified_slots"], {DS: frozenset({1, 2})})
        rf = result["observations"]["rf"]
        self.assertEqual(rf["reference"]["contributing_indexes"], [0])
        self.assertEqual(rf["reference"]["excluded_inventories"], {"incomplete": 3})
        self.assertEqual(rf["reference"]["frequencies_mhz"], (387, 393))
        self.assertEqual([t.state(393) for t in rf["tables"][DS]],
                         ["active", "unknown", "active", "unknown"])
        self.assertEqual([t.state(399) for t in rf["tables"][DS]],
                         ["absent", "unknown", "active", "active"])
        cw = result["global_intervals"]["codewords"]
        self.assertEqual(cw["per_frequency"][387]["totals"]["received_delta"], 9)
        self.assertIsNone(cw["complete"]["totals"])

    def test_explicit_reference_works_without_plan_and_with_empty_intersection(self):
        rows = [sample(0, [channel()]), sample(1, [channel(112)]),
                sample(2, [channel(freq=393)])]
        for plan, reason in ((None, "no_complete_inventory"), ({DS: [1]}, "no_common_frequency")):
            with self.subTest(plan=plan):
                derived = self.one(*rows, verified_slots=plan)
                rf = derived["observations"]["rf"]
                self.assertEqual(rf["reference"]["empty_reason"], reason)
                self.assertIsNone(derived["global_intervals"]["codewords"]["complete"]["totals"])
                explicit = self.one(*rows, verified_slots=plan, reference=[387])
                override = explicit["observations"]["rf"]
                self.assertEqual(override["distributions"], rf["distributions"])
                self.assertEqual(override["availability"][DS, 387]["reported_active"], 2)
                self.assertEqual(override["availability"][DS, 387]["absent"], int(plan is not None))
                cw = explicit["global_intervals"]["codewords"]
                self.assertEqual(cw["statuses"], dict(complete=1, partial=0, unavailable=1))
                self.assertEqual(cw["complete"]["totals"]["received_delta"], 12)
                self.assertEqual(cw["channel_rejections"], {"assignment_change": 1})

    def test_wholly_unusable_endpoint_rejects_pair_before_channel_checks(self):
        for rows, status in ((None, "missing"), ([{}], "invalid"), ([None], "invalid"),
                             ([], "incomplete"), ([channel(freq=0)], "incomplete")):
            with self.subTest(rows=rows):
                result = self.one(sample(0, [channel()]), sample(1, rows),
                                  sample(2, [channel(115)]), verified_slots={DS: [1]})
                radio = result["observations"]["rf"]
                self.assertEqual(radio["reference"]["contributing_indexes"], [0, 2])
                self.assertEqual(radio["availability"][DS, 387]["unknown"], 1)
                cw = result["global_intervals"]["codewords"]
                self.assertEqual(cw["pair_rejections"], {f"previous_table_{status}": 1,
                                                         f"current_table_{status}": 1})
                self.assertEqual(cw["slots"]["checked"], 0)
                self.assertEqual(cw["slots"]["pair_rejected"], 2)
                self.assertIsNone(cw["complete"]["totals"])

    def test_empty_references_and_override_validation(self):
        for rows, reason in (([channel(state="Unlocked")], "no_active_channels"),
                             ([channel(freq=393)], "no_common_frequency"),
                             ([], "no_complete_inventory")):
            first = [channel()] if rows else []
            r = self.one(sample(0, first), sample(1, rows), verified_slots={DS: [1]})
            self.assertEqual(r["observations"]["rf"]["reference"]["empty_reason"], reason)
            cw = r["global_intervals"]["codewords"]
            self.assertIsNone(cw["complete"]["totals"])
            self.assertEqual(cw["statuses"]["unavailable"], 1)
            self.assertEqual(cw["slots"]["potential"], 0)
            self.assertIsNone(cw["slots"]["valid_of_all"])
        for ref in ([], "387", [False], [0], [-1], ["NaN"], [387, "387.0"]):
            with self.subTest(ref=ref), self.assertRaises(ValueError):
                self.one(sample(0), reference=ref)
        with self.assertRaises(ValueError):
            self.one(sample(0), verified_slots={DS: [True]})

    def test_duplicate_rf_rows_and_missing_measurements(self):
        r = self.one(sample(0, [channel(pwr=None, snr=-3), channel(pwr=3, snr=None)],
                            ofdm_table=[channel(freq=700, snr=0)]),
                     sample(1, [channel(pwr=1, snr=-5)]))
        radio = r["observations"]["rf"]
        self.assertIsNone(radio["readings"][0]["pwr"])
        self.assertEqual(radio["readings"][0]["snr"], -3)
        groups = {(x["channel_type"], x["freq"]): x for x in radio["distributions"]}
        ds = groups[DS, 387]
        self.assertEqual([ds[k] for k in ("observations", "channel_rows", "duplicate_rows",
                                           "valid_power_count", "valid_snr_count")], [2, 3, 1, 2, 2])
        self.assertEqual((ds["power_median"], ds["snr_median"]), (2, -4))
        self.assertEqual(groups["DS-OFDM", 700]["snr_median"], 0)
        self.assertIsNone(groups["DS-OFDM", 700]["snr_std"])

    def test_boolean_readings_are_missing_but_zero_and_negative_readings_are_valid(self):
        missing = channel()
        del missing["pwr"], missing["snr"]
        result = self.one(sample(0, [channel(pwr=False, snr=True)]),
                          sample(1, [channel(pwr=True, snr=False)]),
                          sample(2, [channel(pwr=0, snr=0)]),
                          sample(3, [channel(pwr=2, snr=-6)]), sample(4, [missing]))
        radio = result["observations"]["rf"]
        self.assertEqual([(r["pwr"], r["snr"]) for r in radio["readings"]],
                         [(None, None), (None, None), (0, 0), (2, -6), (None, None)])
        group, = radio["distributions"]
        self.assertEqual((group["observations"], group["channel_rows"]), (5, 5))
        self.assertEqual((group["valid_power_count"], group["valid_snr_count"]), (2, 2))
        self.assertEqual((group["power_median"], group["snr_median"]), (1, -3))
        self.assertEqual(radio["availability"][DS, 387]["active"], 5)

    def test_boolean_power_breaks_upstream_vectors_without_bridging(self):
        invalid = upstream(0)
        invalid[2]["pwr"] = False
        result = self.one(sample(0, us_table=upstream(0)), sample(1, us_table=invalid),
                          sample(2, us_table=upstream(1)))
        radio = result["observations"]["rf"]
        self.assertEqual(radio["upstream_frequencies_mhz"], UPSTREAM_MHZ)
        self.assertEqual(radio["upstream_vectors"], [(0, 0, 0, 0), None, (1, 1, 1, 1)])
        vector = result["global_intervals"]["transitions"]["upstream"]
        self.assertEqual(vector["rejections"], {"unknown_endpoint": 2})
        self.assertEqual(vector["changes"], [])
        self.assertEqual([run["observations"] for run in vector["runs"]], [1, 1])

    def test_decimal_frequency_collision_cannot_fill_or_bias_vector(self):
        close = "16.4000000000000001"
        self.assertNotEqual(Decimal(close), Decimal("16.4"))
        self.assertEqual(float(close), 16.4)
        exact = upstream(2)
        exact[0]["freq"] = "16.4000"
        neighbor = channel(freq=close, slot=4, pwr=90)
        result = self.one(sample(0, us_table=exact + [neighbor]),
                          sample(1, us_table=exact[1:] + [neighbor]))
        radio = result["observations"]["rf"]
        self.assertEqual(radio["upstream_vectors"], [(2, 2, 2, 2), None])
        self.assertEqual(len(radio["distributions"]), 5)
        self.assertEqual(radio["availability"]["US-SCQAM", Decimal(close)]["active"], 2)
        self.assertEqual(result["global_intervals"]["transitions"]["upstream"]["coverage"]["valid"], 0)

    def test_conflicting_membership_preserves_readings_without_asserting_availability(self):
        result = self.one(sample(0, [channel(), channel(state="Unlocked", slot=2)]),
                          sample(1, [channel(), channel(freq=0, slot=2)]),
                          verified_slots={DS: [1, 2]}, reference=[387])
        radio = result["observations"]["rf"]
        self.assertEqual(radio["table_counts"][DS]["incomplete"], 2)
        state = radio["availability"][DS, 387]
        self.assertEqual((state["reported_active"], state["known"], state["unknown"]), (2, 1, 1))
        self.assertEqual(state["sample_presence"], 1)
        g = result["global_intervals"]
        self.assertEqual(g["codewords"]["channel_rejections"], {"unknown_membership": 1})
        self.assertEqual(g["transitions"]["channels"][DS, 387]["coverage"]["valid"], 0)

    def test_ambiguous_assignments_preserve_reports_and_unaffected_neighbor(self):
        cases = [
            ([channel(), channel(freq=393, slot="1.0")], "ambiguous_slot", 1),
            ([channel(freq=0), channel()], "ambiguous_slot", 1),
            ([channel(), channel(slot=2)], "duplicate_frequency", 2),
            ([channel(slot=None)], "invalid_slot", 1),
            ([channel(slot="1.5")], "invalid_slot", 1),
            ([channel(slot=True)], "invalid_slot", 1),
        ]
        for bad, diagnostic, row_count in cases:
            with self.subTest(bad=bad):
                result = self.one(
                    sample(0, [channel(), channel(200, freq=399, slot=3)]),
                    sample(1, bad + [channel(205, freq=399, slot=3)]),
                    sample(2, [channel(state="Unlocked"), channel(214, freq=399, slot=3)]),
                    verified_slots={DS: [1, 3]}, reference=[387, 399])
                radio = result["observations"]["rf"]
                self.assertEqual(radio["reference"]["complete_inventories"], 2)
                state = radio["availability"][DS, 387]
                self.assertEqual((state["active"], state["inactive"], state["unknown"]), (1, 1, 1))
                self.assertEqual(state["measured_availability"], Decimal(".5"))
                self.assertEqual(state["sample_presence"], Decimal(2)/3)
                if any(row["freq"] == 393 for row in bad):
                    second = radio["availability"][DS, 393]
                    self.assertEqual((second["reported_active"], second["unknown"], second["absent"]),
                                     (1, 1, 2))
                group = next(r for r in radio["distributions"] if r["freq"] == 387)
                self.assertEqual((group["observations"], group["channel_rows"]), (2, 1 + row_count))
                self.assertEqual(group["valid_power_count"], 1 + row_count)
                self.assertEqual(radio["availability"][DS, 399]["active"], 3)
                g = result["global_intervals"]
                transitions = g["transitions"]["channels"]
                self.assertEqual(transitions[DS, 387]["rejections"], {"unknown_endpoint": 2})
                self.assertEqual(transitions[DS, 399]["coverage"]["valid"], 2)
                cw = g["codewords"]
                self.assertEqual(cw["channel_rejections"], {diagnostic: 2})
                self.assertEqual(cw["statuses"]["partial"], 2)
                self.assertIsNone(cw["complete"]["totals"])
                self.assertEqual(cw["per_frequency"][399]["totals"]["received_delta"], 14)

    def test_conflicting_inactive_and_active_claims_establish_neither_state(self):
        rows = [channel(state="Unlocked"), channel(freq=393)]
        for order in (rows, rows[::-1]):
            result = self.one(sample(0, order), verified_slots={DS: [1]})
            radio = result["observations"]["rf"]
            for freq, presence in ((387, 0), (393, 1)):
                state = radio["availability"][DS, freq]
                self.assertEqual((state["known"], state["unknown"]), (0, 1))
                self.assertIsNone(state["measured_availability"])
                self.assertEqual(state["sample_presence"], presence)
            self.assertEqual(radio["reference"]["empty_reason"], "no_complete_inventory")

    def test_conflicting_membership_precedes_decreases_and_invalid_counters(self):
        for total in (90, None):
            with self.subTest(total=total):
                conflict = [channel(total, 1), channel(state="Unlocked", slot=2)]
                g = self.one(sample(0, [channel(100, 3)]), sample(1, conflict),
                             sample(2, [channel(110, 4)]), sample(3, [channel(127, 6)]),
                             reference=[387])["global_intervals"]
                cw = g["codewords"]
                self.assertEqual(cw["channel_rejections"], {"unknown_membership": 2})
                self.assertEqual(cw["statuses"], dict(complete=1, partial=0, unavailable=2))
                self.assertEqual(cw["slots"]["valid"], 1)
                for summary in (cw["complete"], cw["per_frequency"][387]):
                    self.assertEqual(summary["totals"]["received_delta"], 17)
                    self.assertEqual(summary["totals"]["uncorrectable_delta"], 2)
                    self.assertEqual(summary["valid_seconds"], 1)

    def test_structural_diagnostics_precede_other_endpoint_counter_defects(self):
        for bad, reason in (([channel(), channel(freq=0)], "ambiguous_slot"),
                            ([channel(), channel(slot=2)], "duplicate_frequency"),
                            ([channel(slot=None)], "invalid_slot"),
                            ([channel(freq=0), channel(freq=393, slot=2)], "zero_or_invalid_frequency"),
                            ([channel(slot=2)], "assignment_change")):
            with self.subTest(reason=reason):
                g = self.one(sample(0, [channel(total=None)]), sample(1, bad),
                             reference=[387])["global_intervals"]
                self.assertEqual(g["codewords"]["channel_rejections"], {reason: 1})
                self.assertIsNone(g["codewords"]["complete"]["totals"])

    def test_four_stage_slot_accounting_and_partial_per_frequency(self):
        def pair(a, b):
            return [channel(a, errors=a//10), channel(b, freq=393, slot=2)]
        result = self.one(sample(0, pair(90, 90), seq=1),
                          sample(1, pair(95, 95), seq=3),  # suppressed
                          sample(62, pair(100, 100), seq=4),  # excessive gap
                          sample(63, pair(110, 120), seq=5),  # complete
                          sample(64, pair(140, 1), seq=6),  # partial
                          sample(65, pair(10, 0), seq=7),  # both decrease
                          verified_slots={DS: [1, 2]})
        g = result["global_intervals"]
        self.assertEqual(g["long_separations"], [(1, 2)])
        self.assertEqual(g["suppression_reasons"], {"sequence_gap": 1})
        cw = g["codewords"]
        slots = cw["slots"]
        self.assertEqual([slots[k] for k in ("potential", "eligible", "checked", "valid")],
                         [10, 8, 6, 3])
        self.assertEqual([slots[k] for k in ("suppressed", "pair_rejected", "channel_rejected")],
                         [2, 2, 3])
        self.assertEqual([slots[k] for k in ("valid_of_all", "valid_of_eligible", "valid_of_checked")],
                         [Decimal(".3"), Decimal(".375"), Decimal(".5")])
        self.assertEqual(cw["statuses"], dict(complete=1, partial=1, unavailable=2))
        self.assertEqual(cw["pair_rejections"], {"excessive_gap": 1})
        self.assertEqual(cw["complete"]["totals"]["received_delta"], 30)
        self.assertEqual(cw["complete"]["largest_uncorrectable_burst"]["uncorrectable_delta"], 1)
        self.assertEqual(cw["per_frequency"][387]["totals"]["received_delta"], 40)
        self.assertEqual(cw["per_frequency"][387]["valid_seconds"], 2)
        self.assertEqual(cw["per_frequency"][387]["valid_of_checked"], Decimal(2)/3)

    def test_bad_counter_endpoints_never_bridged(self):
        valid = sample(0, [channel()])
        end = sample(2, [channel(250)])
        for bad, reason in (([channel(slot=2)], "assignment_change"),
                            ([channel(slot=None)], "invalid_slot"),
                            ([channel(), channel(freq=393)], "ambiguous_slot"),
                            ([channel(), channel()], "duplicate_frequency"),
                            ([channel(total=True)], "invalid_counter"),
                            ([channel(state="Unlocked")], "unlocked"),
                            ([channel(state=None)], "unknown_membership")):
            with self.subTest(reason=reason):
                pairs = self.one(valid, sample(1, bad), end, reference=[387])["global_intervals"]
                cw = pairs["codewords"]
                self.assertEqual(cw["channel_rejections"], {reason: 2})
                self.assertEqual(cw["slots"]["valid"], 0)
                self.assertIsNone(cw["complete"]["largest_uncorrectable_burst"])

    def test_zero_errors_zero_received_and_invalid_uptime(self):
        rows = [sample(0, [channel()]), sample(1, [channel()]),
                sample(2, [channel(errors=3)]), sample(3, [channel()], uptime=1)]
        cw = self.one(*rows[:2], reference=[387])["global_intervals"]["codewords"]
        self.assertEqual(cw["complete"]["largest_uncorrectable_burst"]["uncorrectable_delta"], 0)
        self.assertIsNone(cw["complete"]["totals"]["uncorrectable_to_received"])
        cw = self.one(*rows, reference=[387])["global_intervals"]["codewords"]
        self.assertEqual(cw["pair_rejections"], {"uptime_decrease": 1})
        self.assertEqual(cw["complete"]["errors_without_progress"], 1)
        self.assertEqual(cw["complete"]["totals"]["uncorrectable_delta"], 3)
        self.assertIsNone(cw["complete"]["totals"]["uncorrectable_to_received"])

    def test_clock_regression_tie_and_gap_threshold(self):
        rows = [sample(t, [channel(100+i)], seq=i+1, ev_log_docsis=A)
                for i, t in enumerate([0, 60, 60, 45, "105.000000001"])]
        result = self.one(*rows, reference=[387])
        g = result["global_intervals"]
        self.assertEqual([p.seconds for p in g["pairs"]], [60, 0, -15, Decimal("60.000000001")])
        self.assertEqual(g["suppression_reasons"], dict(equal_timestamp=1, clock_regression=1))
        self.assertEqual(g["long_separations"], [(3, 4)])
        self.assertEqual(result["observations"]["capture"]["presentation_indexes"], [0, 3, 1, 2, 4])
        self.assertEqual(g["codewords"]["complete"]["totals"]["received_delta"], 1)
        self.assertEqual(g["rolling_log"]["rejections"], {"excessive_gap": 1})
        transitions = g["transitions"]["channels"][DS, 387]
        self.assertEqual([r["span_seconds"] for r in transitions["runs"]], [60, 0, 0, 0])
        self.assertEqual(transitions["rejections"], {"transition_gap": 1})

    def test_fractional_comparison_limit_and_independent_transition_limit(self):
        rows = [sample(t, [channel(100+i)], ev_log_docsis=A)
                for i, t in enumerate([0, ".1", ".200000001"])]
        g = self.one(*rows, max_gap="0.1", reference=[387])["global_intervals"]
        self.assertEqual(g["long_separations"], [(1, 2)])
        self.assertEqual(g["rolling_log"]["valid_seconds"], Decimal(".1"))
        self.assertEqual(g["rolling_log"]["rejections"], {"excessive_gap": 1})
        self.assertEqual(g["codewords"]["complete"]["valid_seconds"], Decimal(".1"))
        self.assertEqual(g["transitions"]["channels"][DS, 387]["valid_seconds"],
                         Decimal(".200000001"))

    def test_missing_uptime_excludes_only_counters(self):
        g = self.one(sample(0, [channel()], ev_log_docsis=A),
                     sample(1, [channel(120)], uptime=None, ev_log_docsis=B),
                     sample(2, [channel(130)], ev_log_docsis=A),
                     reference=[387])["global_intervals"]
        self.assertEqual(g["codewords"]["pair_rejections"], {"invalid_uptime": 2})
        self.assertIsNone(g["codewords"]["complete"]["totals"])
        self.assertEqual(g["rolling_log"]["content_changed"], 2)

    def test_transition_runs_states_vectors_and_qualification(self):
        r = self.one(sample(0, [channel()], us_table=upstream(1.001)),
                     sample(60, [channel()], us_table=upstream(1.002)),
                     sample(61, [channel(slot=2)], us_table=upstream(1.02)),
                     sample(62, [channel(state="Unlocked")], us_table=[]),
                     sample(63, [], us_table=upstream(1.02)),
                     sample(124, [channel()], us_table=upstream(1.02)), max_gap=120)
        g = r["global_intervals"]
        self.assertEqual(g["long_separations"], [])
        u = g["transitions"]["upstream"]
        self.assertEqual(u["changes"], [(1, 2)])
        self.assertEqual(u["runs"][0]["span_seconds"], 60)
        self.assertEqual(u["change_fraction"], Decimal(".5"))
        self.assertEqual(u["coverage"]["valid"], 2)
        ds = g["transitions"]["channels"][DS, 387]
        self.assertEqual(ds["changes"], [(1, 2), (2, 3)])
        self.assertEqual(ds["coverage"]["valid"], 3)

    def test_unknown_modem_and_session_boundary_block_deltas(self):
        rows = [sample(i, [channel(100+i)], seq=i+1, modem=None if i==1 else MAC,
                       session=OTHER if i>2 else SESSION, ev_log_docsis=A) for i in range(5)]
        g = self.one(*rows, reference=[387])["global_intervals"]
        self.assertEqual(g["suppression_reasons"], {"device_unknown": 2, "session_change": 1})
        self.assertEqual(g["codewords"]["complete"]["totals"]["received_delta"], 1)
        self.assertEqual(g["rolling_log"]["coverage"]["valid"], 1)
        self.assertEqual([x["observations"] for x in g["transitions"]["channels"][DS, 387]["runs"]],
                         [1, 1, 1, 2])

    def test_missing_and_tied_sequences_preserve_all_suppression_reasons(self):
        missing = json.loads(sample(1, [channel(105)], seq=2))
        del missing["capture"]["session_sequence"]
        rows = [sample(0, [channel()], seq=1), (json.dumps(missing)+"\n").encode(),
                sample(2, [channel(110)], seq=3), sample(3, [channel(120)], seq=3, modem=None)]
        g = self.one(*rows, reference=[387])["global_intervals"]
        self.assertEqual(g["suppression_reasons"],
                         dict(incomplete_identity=2, device_unknown=1, sequence_tie=1))
        self.assertEqual(g["eligible"], 0)
        self.assertEqual(g["codewords"]["pairs"], [])

    def test_legacy_repetitions_and_missing_date(self):
        a = sample(0, [channel()])
        result = self.one(a, a, sample(1, [channel(101)]), reference=[387])
        self.assertEqual(result["provenance"]["observations"]["possible_duplicates"], [0, 1])
        self.assertEqual(result["global_intervals"]["dispositions"], dict(suppressed=1, legacy_local=1))
        first = self.write(sample(0, seq=1))
        last = self.write(sample(2*MIDNIGHT, seq=2), 2)
        r = self.analyze(first, last, expected_range=(DAY, DAY+timedelta(days=2)))
        self.assertEqual(r["provenance"]["unselected_dates"], ["2025-01-02"])
        self.assertEqual(r["global_intervals"]["suppression_reasons"], {"unselected_day": 1})

    def test_sightings_preserve_repeats_and_unresolved_times(self):
        log = "\n".join([A, A, B, "bad", "13-40 00:00:08 [warning] T4 timeout"])
        obs = self.one(sample(1, ev_log_docsis=log), sample(2, ev_log_docsis=A))["observations"]
        stats = obs["docsis"]
        self.assertEqual(stats["parsing"], dict(resolved=4, ambiguous=0, unparsed=1, unresolved=1))
        self.assertEqual(stats["by_type"]["T3 timeout"], 3)
        self.assertEqual(stats["outside_span"], 3)
        sightings = stats["sightings"]
        self.assertEqual([s["ordinal"] for s in sightings], [0, 1, 2, 3, 4, 0])
        self.assertEqual(sightings[2]["cm_status_code"], 16)
        self.assertIsNone(sightings[4]["event_utc"])
        self.assertNotEqual(sightings[0]["capture_utc"], sightings[-1]["capture_utc"])
        self.assertEqual(sightings[0]["event_utc"], sightings[-1]["event_utc"])
        self.assertNotIn("first_seen", repr(stats))
        self.assertNotIn("synthetic-message", repr(stats))

    def test_dst_folds_are_observation_local(self):
        times = [datetime.fromisoformat("2025-11-02T"+t+":40:00+00:00") for t in ("08","09")]
        log = "11-02 01:30:00 T3 timeout"
        data = b"".join(sample(int(t.timestamp())-EPOCH, ev_log_docsis=log) for t in times)
        result = self.analyze(self.write(data, (times[0].date()-DAY).days),
                              zone="America/Los_Angeles")
        sightings = result["observations"]["docsis"]["sightings"]
        self.assertEqual([s["status"] for s in sightings], ["ambiguous"]*2)
        self.assertEqual([s["event_utc"].hour for s in sightings], [8, 9])

    def test_log_changes_saturation_and_broken_cadence(self):
        contents = [A, B+"\n"+B, A, None, A, B, "", B+"\n"+A, A+"\n"+B]
        rows = [sample(i, ev_log_docsis=log) for i, log in enumerate(contents)]
        result = self.one(*rows, sample(9), capacity=2)
        obs = result["observations"]["docsis"]
        self.assertEqual(obs["statuses"], dict(populated=7, invalid=1, empty=1, missing=1))
        self.assertEqual(obs["capacity_fraction"], Decimal(3)/8)
        logs = result["global_intervals"]["rolling_log"]
        self.assertEqual(logs["coverage"]["valid"], 6)
        self.assertEqual(logs["order_only"], 1)
        self.assertEqual(logs["zero_overlap_populated"], 3)
        self.assertEqual(logs["possible_saturation"], 1)
        self.assertEqual(logs["saturation_of_replacements"], Decimal(1)/3)
        self.assertEqual(logs["pairs"][1]["since_previous_change_seconds"], 1)
        self.assertIsNone(logs["pairs"][4]["since_previous_change_seconds"])

    def test_suppression_resets_change_timing_between_valid_changes(self):
        records = [(0, 1, A), (1, 2, B), (3, 3, A), (4, 5, B), (7, 6, A), (11, 7, B)]
        g = self.one(*(sample(t, seq=seq, ev_log_docsis=log)
                       for t, seq, log in records))["global_intervals"]
        self.assertEqual(g["suppression_reasons"], {"sequence_gap": 1})
        logs = g["rolling_log"]
        self.assertEqual(logs["content_changed"], 4)
        self.assertEqual([(p["previous_snapshot"], p["current_snapshot"]) for p in logs["pairs"]],
                         [(0, 1), (1, 2), (3, 4), (4, 5)])
        self.assertEqual([p["since_previous_change_seconds"] for p in logs["pairs"]],
                         [None, 2, None, 4])

    def test_empty_and_singleton_boundaries(self):
        for data in (b"", sample(0)):
            r = self.analyze(self.write(data+b"tail"))
            self.assertEqual(r["provenance"]["archives"][0]["ignored_tail_bytes"], 4)
            g = r["global_intervals"]
            self.assertEqual(g["candidates"], 0)
            self.assertIsNone(g["eligible_share"])
            self.assertIsNone(g["rolling_log"]["changes_of_valid"])
            self.assertEqual(r["observations"]["capture"]["count"], int(bool(data)))

    def test_repeatable_view_and_context_lifetime(self):
        path = self.write(sample(0)+sample(1))
        with batch.prepare_archives([path], temp_dir=self.root) as snapshot:
            view = batch.BatchView(batch.reconcile(snapshot))
            self.assertEqual(list(view.global_pairs()), list(view.global_pairs()))
            point, observation = next(iter(view))
            self.assertEqual(point.key, (snapshot.batch_id, 1, 0))
            self.assertEqual(point.positions[0].line, 1)
            self.assertEqual(view.document(0), observation.envelope["document"])
        self.assertTrue(snapshot._spool.closed)
        for action in (lambda: list(view), lambda: list(view.global_pairs()), lambda: view.document(0)):
            with self.assertRaises(ReplayError):
                action()

    def test_final_checks_reject_mutation_and_close_spool(self):
        verify = ReplaySnapshot.verify
        for target in ("source", "spool"):
            path = self.write(sample(0))
            calls = []

            def intercept(snapshot):
                calls.append(snapshot)
                if len(calls) == 2:
                    if target == "source":
                        path.write_bytes(sample(1))
                    else:
                        snapshot._spool.seek(0)
                        snapshot._spool.write(b"!")
                verify(snapshot)

            with patch.object(ReplaySnapshot, "verify", intercept), self.assertRaises(ReplayError):
                self.analyze(path)
            self.assertEqual(len(calls), 2)
            self.assertTrue(calls[0]._spool.closed)

    def test_cleanup_failure_prevents_return(self):
        with TemporaryFile(dir=self.root) as spool:
            with patch("analysis.archive_replay.TemporaryFile", return_value=spool), \
                    patch.object(spool, "close", side_effect=OSError), \
                    self.assertRaisesRegex(ReplayError, "cleanup failed"):
                self.one(sample(0, [channel()]), sample(1, [channel()]))
