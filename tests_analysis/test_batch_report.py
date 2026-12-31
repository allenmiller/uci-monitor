"""Offline multi-archive reporting checks, using synthetic archives only."""

from contextlib import redirect_stderr
from datetime import timedelta
from decimal import Decimal
import gzip
import hashlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from matplotlib.backends.backend_agg import FigureCanvasAgg

from analysis import batch_health, batch_report as report, batch_summary
from analysis.archive_replay import ReplaySnapshot
from tests_analysis.measure_batch_report import example
from tests_analysis.test_batch_health import DAY, MAC, SESSION, MIDNIGHT, channel, sample


class BatchReportTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.output = self.root / "report"
        self.problem = io.StringIO()
        self.enterContext(redirect_stderr(self.problem))

    def archive(self, data, day=0, form="jsonl"):
        path = self.root / f"inform-{DAY + timedelta(days=day)}.{form}"
        path.write_bytes(gzip.compress(data) if form.endswith("gz") else data)
        return path

    def generate(self, *paths, **options):
        options.setdefault("reference", [387])
        options.setdefault("source_local", True)
        return report.generate_report(paths, self.output, temp_dir=self.root, zone="UTC", **options)

    def status(self):
        return json.loads((self.output / "report-status.json").read_text())

    def inspect(self, n_sources, version=1):
        status = self.status()
        self.assertEqual(status["disposition"], "complete")
        self.assertEqual(status["requested_scope"], status["completed_scope"])
        self.assertEqual(status["completed_scope"]["source_local"], bool(n_sources))
        self.assertEqual(status["completed_scope"]["source_indexes"], list(range(n_sources)))
        self.assertEqual(self.output.stat().st_mode & 0o077, 0)
        expected = {"rf-overview.png", "codewords-and-events.png", "health-summary.md", "health-summary.json"}
        expected.update(f"source-{i:03d}-intervals.png" for i in range(n_sources))
        self.assertEqual({p.name for p in self.output.iterdir()}, expected | {"report-status.json"})
        self.assertEqual(set(status["required"]), expected)
        self.assertEqual(status["artifacts"].keys(), expected)
        for name in expected:
            content = (self.output / name).read_bytes()
            self.assertEqual(status["artifacts"][name],
                             dict(bytes=len(content), sha256=hashlib.sha256(content).hexdigest()))
            if name.endswith(".png"):
                self.assertTrue(content.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertTrue(report.verify_report(self.output, status["run_id"]))
        raw = (self.output / "health-summary.json").read_text()
        md = (self.output / "health-summary.md").read_text()
        for private in (MAC, SESSION, "synthetic-message", str(self.root)):
            self.assertNotIn(private, raw + md)
        result = json.loads(raw)
        self.assertEqual(result["schema"], "uci-monitor.batch-health")
        self.assertEqual(result["schema_version"], version)
        self.assertEqual(status["schema_version"], version)
        if version == 1:
            self.assertNotIn("occurrences", result)
            self.assertNotIn("occurrences", status["completed_scope"])
            self.assertNotIn("DOCSIS candidate occurrences", md)
        else:
            self.assertIs(status["completed_scope"]["occurrences"], True)
        self.assertEqual(result["run_id"], status["run_id"])
        self.assertEqual(result["completed_scope"], status["completed_scope"])
        return result, md

    def failed(self):
        self.assertEqual(self.status()["disposition"], "failed")
        self.assertFalse(report.verify_report(self.output, self.status()["run_id"]))
        self.assertNotIn(str(self.root), self.problem.getvalue())
        self.assertNotIn("synthetic-message", self.problem.getvalue())

    def test_cli_shared_anchors_derived_reference_and_evidence(self):
        inputs = self.root / "example"
        example(inputs)
        args = [str(inputs / f"inform-{DAY}.{form}") for form in ("jsonl.gz", "late.jsonl")]
        args.extend(["--output-dir", str(self.output), "--temp-dir", str(self.root),
                     "--timezone", "UTC", "--expected-range", str(DAY), "2025-01-02",
                     "--slot-inventory", str(inputs / "slots.json"), "--source-local",
                     "--capacity", "3", "--max-gap-seconds", "60.000000001"])
        with patch.object(report, "analyze_batch", wraps=report.analyze_batch) as analyze:
            self.assertEqual(report.main(args), 0, self.problem.getvalue())
        analyze.assert_called_once()
        data, md = self.inspect(2)
        self.assertEqual(data["provenance"]["unselected_dates"], ["2025-01-02"])
        self.assertEqual(data["parameters"]["max_gap_seconds"], "60.000000001")
        self.assertEqual(data["parameters"]["verified_slots"], {"DS-SCQAM": [1, 2]})
        self.assertEqual(data["parameters"]["slot_evidence"], json.loads((inputs / "slots.json").read_text()))
        obs = data["observations"]
        self.assertEqual(obs["rf"]["reference"]["frequencies_mhz"], ["387", "393"])
        self.assertEqual(obs["docsis"]["nonblank_lines"], 101)
        self.assertEqual(data["pair_overlap"]["shared"], 46)
        self.assertEqual(data["pair_overlap"]["local_eligible_memberships"], 47)
        self.assertEqual(data["pair_overlap"]["eligible_in_multiple_sources"], 1)
        self.assertEqual([s["observations"] for s in data["source_intervals"]], [30, 20])
        self.assertEqual(data["source_intervals"][1]["points"][0], 28)
        cw = data["global_intervals"]["codewords"]
        self.assertEqual(cw["statuses"], {"complete": 43, "partial": 2, "unavailable": 1})
        self.assertEqual([cw["slots"][k] for k in ("potential", "eligible", "checked", "valid")],
                         [94, 92, 90, 88])
        self.assertEqual(cw["complete"]["totals"]["received_delta"], 43 * 220)
        self.assertEqual(cw["complete"]["totals"]["uncorrectable_delta"], 80)
        self.assertEqual(cw["per_frequency"][0]["value"]["totals"]["received_delta"], 4500)
        self.assertIn("94 potential, 92 eligible, 90 checked, 88 valid", md)
        self.assertIn("| Complete | 43 | 430 | 9460 | 0 | 80 |", md)
        self.assertIn("increment **72** on 18 → 19", md)
        self.assertIn("101 nonblank lines", md)

    def test_suppressed_global_legacy_and_separate_local_values(self):
        a = self.archive(sample(0, [channel()]) + sample(2, [channel(120, 3)]))
        b = self.archive(sample(MIDNIGHT, [channel()]) + sample(MIDNIGHT+5, [channel(180)]), 1)
        self.assertEqual(self.generate(a, b), 0)
        data, md = self.inspect(2)
        g = data["global_intervals"]
        self.assertEqual((g["suppressed"], g["eligible"]), (3, 0))
        self.assertIsNone(g["codewords"]["complete"]["totals"])
        first, second = data["source_intervals"]
        self.assertEqual(first["codewords"]["complete"]["totals"]["uncorrectable_per_second"], "1.5")
        self.assertEqual(second["codewords"]["complete"]["largest_uncorrectable_burst"]["uncorrectable_delta"], 0)
        self.assertEqual(first["pairs"][0]["global_candidate"]["continuity"], "suppressed")
        self.assertEqual(data["pair_overlap"]["local_only"], 2)
        global_text, local_text = md.split("## Source-local intervals")
        self.assertIn("unavailable (no_eligible_pairs)", global_text)
        self.assertIn("increment **0**", local_text)
        self.assertNotIn("increment **3**", global_text)

    def test_longest_transition_spans_across_shared_anchors(self):
        inputs = self.root / "example"
        example(inputs)
        paths = [inputs / f"inform-{DAY}.{s}" for s in ("jsonl.gz", "late.jsonl")]
        self.assertEqual(self.generate(*paths, slot_inventory=inputs / "slots.json",
                                       reference=None, capacity=3), 0)
        data, md = self.inspect(2)
        global_text, base, supplement = md.split("### Source ")
        self.assertIn("| Upstream vector | 45/46 | 2/45 | 5 | 130 |", global_text)
        self.assertIn("| Upstream vector | 28/28 | 2/28 | 4 | 120 |", base)
        self.assertIn("| Upstream vector | 18/19 | 0/18 | 2 | 110 |", supplement)
        for channel_name in ("DS-SCQAM 387", "DS-SCQAM 393", "US-SCQAM 16.4",
                             "US-SCQAM 22.8", "US-SCQAM 29.2", "US-SCQAM 35.6"):
            self.assertIn(f"| {channel_name} MHz | 18/19 | 0/18 | 2 | 110 |", supplement)
        upstream = data["global_intervals"]["transitions"]["upstream"]
        self.assertEqual([r["span_seconds"] for r in upstream["runs"]],
                         ["120", "40", "30", "130", "110"])

    def test_fractional_and_unavailable_transition_spans(self):
        # The 61-second gap splits two measured runs. No upstream table was supplied.
        rows = [sample(t, [channel()]) for t in (0, "9.75", "70.75", "81.000000001")]
        self.assertEqual(self.generate(self.archive(b"".join(rows))), 0)
        data, md = self.inspect(1)
        self.assertEqual(md.count("| DS-SCQAM 387 MHz | 2/3 | 0/2 | 2 | 10.250000001 |"), 2)
        self.assertEqual(md.count("| Upstream vector | 0/3 | 0/0 | 0 | — |"), 2)
        for domain in (data["global_intervals"], data["source_intervals"][0]):
            series, = domain["transitions"]["channels"]
            self.assertEqual([r["span_seconds"] for r in series["value"]["runs"]],
                             ["9.75", "10.250000001"])
            self.assertEqual(domain["transitions"]["upstream"]["runs"], [])

    def test_product_specific_exclusions_and_empty_log_evidence(self):
        a = self.archive(sample(0, [channel()]) + sample(2, [channel(120)]))
        b = self.archive(sample(MIDNIGHT, [channel()], ev_log_docsis="") +
                         sample(MIDNIGHT + 5, [channel(180)], ev_log_docsis=" "), 1)
        result = batch_health.analyze_batch([a, b], reference=[387], zone="UTC", source_local=True)
        for item, valid, label in zip(result["source_intervals"].items(), (0, 1),
                                      ("0 observed empty · 2 missing", "2 observed empty · 0 missing"),
                                      strict=True):
            self.assertEqual(item[1]["rolling_log"]["coverage"]["valid"], valid)
            figure = report.batch_figures.timeline(result, item)
            _, exclusions, events = figure.axes
            self.assertEqual(exclusions.texts[0].get_text(), "No excluded codeword comparisons")
            self.assertIn(label, events.texts[0].get_text())
            figure.clear()

    def test_modern_cross_midnight_disabled_and_precision(self):
        big = 2**65 + 3
        freq = "387.000000000000000000000000001"
        a = self.archive(sample("86399.000000001", [channel(0), channel(0, freq=freq, slot=2)], seq=1))
        b = self.archive(sample(86400, [channel(big, 1), channel(5, freq=freq, slot=2)], seq=2), 1)
        with patch("analysis.observation_replay.project_sources", side_effect=AssertionError):
            self.assertEqual(report.main([str(a), str(b), "--output-dir", str(self.output),
                                          "--reference-frequencies", "387," + freq]), 0)
        data, md = self.inspect(0)
        self.assertIsNone(data["source_intervals"])
        self.assertIsNone(data["pair_overlap"])
        self.assertIn("Disabled by request", md)
        g = data["global_intervals"]
        self.assertEqual(g["pairs"][0]["seconds"], "0.999999999")
        self.assertEqual(g["pairs"][0]["continuity"], "session")
        self.assertEqual(g["codewords"]["complete"]["totals"]["received_delta"], big + 5)
        self.assertIn(str(big + 5), md)
        self.assertEqual([r["frequency_mhz"] for r in g["codewords"]["pairs"][0]["channels"]], ["387", freq])
        self.assertIn(".000000001", data["observations"]["points"][0]["stamp"])
        self.assertEqual([c["frequency_mhz"] for c in data["observations"]["rf"]["availability"]], ["387", freq])

    def test_twins_shared_pair_globally_ambiguous(self):
        rows = sample(0, [channel()], seq=1) + sample(1, [channel(111)], seq=2)
        paths = [self.archive(rows, form=form) for form in ("jsonl", "jsonl.gz", "late.jsonl")]
        paths.append(self.archive(sample(MIDNIGHT), day=1))
        self.assertEqual(self.generate(*paths), 0)
        data, md = self.inspect(3)
        counts = data["provenance"]["observations"]
        self.assertEqual([counts[k] for k in ("physical_records", "prepared_records", "logical_records")], [7, 5, 3])
        base, supplement, singleton = data["source_intervals"]
        self.assertEqual([base["records"], supplement["records"], singleton["records"]], [2, 2, 1])
        self.assertEqual(base["pairs"][0]["local_sources"], [base["source"], supplement["source"]])
        self.assertEqual([s["codewords"]["complete"]["totals"]["received_delta"]
                          for s in (base, supplement)], [11, 11])
        self.assertEqual(data["pair_overlap"]["local_eligible_memberships"], 2)
        self.assertEqual(data["pair_overlap"]["local_only"], 1)
        self.assertIn("verified twins", md)
        self.assertIn("Source 002", md)

    def test_empty_and_singleton_sources_unknown_and_unobserved(self):
        a = self.archive(b"", form="jsonl.gz")
        b = self.archive(sample(1, modem=None, ev_log_docsis="synthetic-message"), form="late.jsonl")
        self.assertEqual(self.generate(a, b, reference=None), 0)
        data, md = self.inspect(2)
        self.assertEqual(data["observations"]["docsis"]["parsing"]["unparsed"], 1)
        self.assertEqual(data["observations"]["rf"]["reference"]["empty_reason"], "no_complete_inventory")
        for local in data["source_intervals"]:
            self.assertIsNone(local["eligible_share"])
            self.assertEqual(local["codewords"]["unavailable_reason"], "no_candidates")
        self.assertIn("no_complete_inventory", md)

    def test_empty_batch_and_figures(self):
        self.assertEqual(self.generate(self.archive(b""), reference=None), 0, self.problem.getvalue())
        data, md = self.inspect(1)
        self.assertIsNone(data["observations"]["capture"]["earliest_utc"])
        self.assertIn("No observed RF channels", md)

    def test_missing_membership_invalid_measurements_and_excluded_device(self):
        rows = [sample(0, [channel()]), sample(1, [channel(freq=393, slot=2)]),
                sample(2, [channel(120)]), sample(3, [channel(None)]), sample(4, modem=None)]
        self.assertEqual(self.generate(self.archive(b"".join(rows))), 0)
        data, md = self.inspect(1)
        local, = data["source_intervals"]
        self.assertEqual(local["codewords"]["channel_rejections"], {"unknown_membership": 2, "invalid_counter": 1})
        self.assertEqual(local["suppression_reasons"], {"device_unknown": 1})
        self.assertIn("unknown_membership 2", md)

    def test_timeline_uses_qualified_points_only(self):
        inputs = self.root / "example"
        example(inputs)
        paths = [inputs / f"inform-{DAY}.{s}" for s in ("jsonl.gz", "late.jsonl")]
        result = batch_health.analyze_batch(paths, reference=[387, 393], zone="UTC", source_local=True)
        figure = report.batch_figures.timeline(result)
        FigureCanvasAgg(figure).draw()
        rate, exclusions, events = figure.axes
        self.assertEqual(rate.get_yscale(), "symlog")
        self.assertIn("symmetric log", rate.get_ylabel())
        self.assertGreater(rate.get_legend().get_window_extent().x0, rate.get_window_extent().x1)
        self.assertEqual(len(rate.collections[0].get_offsets()), 43)
        self.assertAlmostEqual(rate.collections[1].get_offsets()[0, 1], 7.2)
        self.assertEqual(len(exclusions.collections), 3)
        self.assertEqual([c.get_label() for c in events.collections], ["Capture", "Reconstructed"])
        self.assertEqual(len(events.collections[1].get_offsets()), 6)
        self.assertFalse(any(axis.lines for axis in figure.axes))
        figure.clear()
        empty = batch_health.analyze_batch([self.archive(b"")])
        for fig in (report.batch_figures.rf_overview(empty), report.batch_figures.timeline(empty)):
            self.assertEqual(len(fig.axes[0].get_yticks()), 0)
            self.assertIn("No ", fig.axes[0].texts[0].get_text())
            fig.clear()

    def test_unknown_and_nonfinite_values_fail_closed(self):
        for value in (float("nan"), float("inf"), Decimal("NaN"), Decimal("Infinity"), object(), {(1, 2): 1}):
            with self.assertRaises((TypeError, ValueError)):
                batch_summary.encode(value)
        self.assertEqual(batch_summary.encode(frozenset([3, 1])), [1, 3])

    def test_inventory_attestation_required_for_selected_window(self):
        path = self.archive(sample(0))
        entry = dict(slots=[1], evidence_source="synthetic-example",
                     applies_to_selected_device=True, utc_dates=[str(DAY), str(DAY)])
        inventory = self.root / "plan.json"
        for i, invalid in enumerate((dict(entry, evidence_source=""), dict(entry, applies_to_selected_device=False),
                                     dict(entry, utc_dates=["2024-01-01", "2024-12-31"]), {"slots": [1]})):
            self.output = self.root / f"invalid-{i}"
            inventory.write_text(json.dumps({"DS-SCQAM": invalid}))
            with patch.object(report, "analyze_batch") as analyze:
                self.assertEqual(self.generate(path, slot_inventory=inventory), 1)
                analyze.assert_not_called()
            self.failed()

    def test_output_must_be_new_and_diagnostics_are_private(self):
        path = self.archive(b"synthetic-message\n")
        self.assertEqual(self.generate(path), 1)
        self.failed()
        original = (self.output / "report-status.json").read_bytes()
        self.assertEqual(self.generate(self.archive(sample(0))), 1)
        self.assertEqual((self.output / "report-status.json").read_bytes(), original)
        with self.assertRaises(SystemExit):
            report.main([str(path), "--output-dir", str(self.output), "--capacity", "synthetic-message"])
        self.assertNotIn("synthetic-message", self.problem.getvalue())
        self.assertNotIn(str(self.root), self.problem.getvalue())

    def test_in_progress_declares_all_sources_and_missing_result_blocks_render(self):
        paths = [self.archive(sample(0), form="jsonl.gz"), self.archive(b"", form="late.jsonl")]
        captured = []

        def drop_source(*args, **kwargs):
            captured.append(self.status())
            data = batch_health.analyze_batch(*args, **kwargs)
            data["source_intervals"].popitem()
            return data

        with patch.object(report, "analyze_batch", drop_source), patch.object(report, "summary") as serialize:
            self.assertEqual(self.generate(*paths), 1)
            serialize.assert_not_called()
        initial, = captured
        self.assertEqual(initial["disposition"], "in_progress")
        self.assertEqual(initial["requested_scope"]["source_indexes"], [0, 1])
        self.assertEqual(initial["required"][-2:], ["source-000-intervals.png", "source-001-intervals.png"])
        self.failed()

    def test_local_computation_and_serialization_failures(self):
        path = self.archive(sample(0, [channel()]) + sample(1, [channel(120)]))
        measure = batch_health.measure_intervals

        def fail_local(*args, **kwargs):
            if kwargs.get("source") is not None:
                raise MemoryError("synthetic-message")
            return measure(*args, **kwargs)

        with patch.object(batch_health, "measure_intervals", fail_local):
            self.assertEqual(self.generate(path), 1)
        self.failed()
        self.output = self.root / "serialization"

        def unsupported(*args, **kwargs):
            result = batch_health.analyze_batch(*args, **kwargs)
            local, = result["source_intervals"].values()
            local["unexpected"] = object()
            return result

        with patch.object(report, "analyze_batch", unsupported):
            self.assertEqual(self.generate(path), 1)
        self.failed()
        self.assertEqual(self.status()["stage"], "serializing summaries")

    def test_local_figure_failure_never_falls_back(self):
        draw = report.batch_figures.timeline

        def fail_local(result, local=None):
            if local is not None:
                raise OSError("synthetic-message")
            return draw(result)

        with patch.object(report.batch_figures, "timeline", fail_local):
            self.assertEqual(self.generate(self.archive(sample(0))), 1)
        self.assertTrue((self.output / "codewords-and-events.png").exists())
        self.failed()
        self.assertEqual(self.status()["stage"], "rendering source intervals")

    def test_final_input_spool_and_cleanup_failure_before_summary(self):
        verify = ReplaySnapshot.verify
        for target in ("input", "spool", "cleanup"):
            self.output = self.root / target
            path = self.archive(sample(0) + sample(1))
            calls = []

            def intercept(snapshot):
                calls.append(snapshot)
                if len(calls) == 2:
                    if target == "input":
                        path.write_bytes(sample(0) + sample(2))
                    elif target == "spool":
                        snapshot._spool.seek(0)
                        snapshot._spool.write(b"!")
                    else:
                        close = snapshot._spool.close

                        def fail_close():
                            close()
                            raise OSError("synthetic-message")

                        self.enterContext(patch.object(snapshot._spool, "close", fail_close))
                verify(snapshot)

            with patch.object(ReplaySnapshot, "verify", intercept), patch.object(report, "summary") as serialize:
                self.assertEqual(self.generate(path), 1)
                serialize.assert_not_called()
            self.assertEqual(len(calls), 2)
            self.assertTrue(calls[-1]._spool.closed)
            self.failed()

    def test_missing_extra_or_same_length_damage_before_completion(self):
        verify = report._verify
        path = self.archive(sample(0))
        for fault in ("missing", "extra", "damage"):
            self.output = self.root / fault

            def intercept(output, required, artifacts):
                target = output / "source-000-intervals.png"
                if fault == "missing":
                    target.unlink()
                elif fault == "extra":
                    (output / "extra").write_bytes(b"unexpected")
                else:
                    with target.open("r+b") as stream:
                        stream.write(b"!")
                verify(output, required, artifacts)

            with patch.object(report, "_verify", intercept):
                self.assertEqual(self.generate(path), 1)
            self.failed()
            self.assertEqual(self.status()["stage"], "verifying artifacts")

    def test_atomic_completion_replace_failure(self):
        original = Path.replace
        dispositions = []

        def interrupt(temporary, path):
            if path.name == "report-status.json":
                disposition = json.loads(temporary.read_bytes())["disposition"]
                dispositions.append(disposition)
                if disposition == "complete":
                    raise OSError("synthetic-message")
            return original(temporary, path)

        with patch.object(Path, "replace", interrupt):
            self.assertEqual(self.generate(self.archive(sample(0))), 1)
        self.assertEqual(dispositions, ["in_progress", "complete", "failed"])
        self.assertFalse(list(self.output.glob(".report-status-*")))
        self.failed()

    def test_serialized_completion_validated_before_replace(self):
        original = report.json_bytes
        replace = Path.replace
        attempts = []

        def serialize(value):
            if value.get("disposition") == "complete":
                # True compares equal to 1 under ordinary Python equality.
                return original(dict(value, schema_version=True))
            return original(value)

        def record(temporary, target):
            attempts.append(json.loads(temporary.read_bytes())["disposition"])
            return replace(temporary, target)

        with patch.object(report, "json_bytes", serialize), patch.object(Path, "replace", record):
            self.assertEqual(self.generate(self.archive(sample(0))), 1)
        self.assertEqual(attempts, ["in_progress", "failed"])
        self.assertFalse(list(self.output.glob(".report-status-*")))
        self.failed()

    def test_failed_status_recovery_leaves_only_in_progress(self):
        replace = Path.replace
        attempts = []

        def interrupt(temporary, target):
            disposition = json.loads(temporary.read_bytes())["disposition"]
            attempts.append(disposition)
            if disposition != "in_progress":
                raise OSError("synthetic-message")
            return replace(temporary, target)

        with patch.object(Path, "replace", interrupt):
            self.assertEqual(self.generate(self.archive(sample(0))), 1)
        self.assertEqual(attempts, ["in_progress", "complete", "failed"])
        self.assertEqual(self.status()["disposition"], "in_progress")
        self.assertFalse(report.verify_report(self.output, self.status()["run_id"]))
        self.assertFalse(list(self.output.glob(".report-status-*")))
        self.assertNotIn("synthetic-message", self.problem.getvalue())

    def test_completion_replace_is_terminal(self):
        replace, open_file, unlink = Path.replace, Path.open, Path.unlink
        committed = False
        after_commit = []

        def publish(temporary, target):
            nonlocal committed
            complete = json.loads(temporary.read_bytes())["disposition"] == "complete"
            result = replace(temporary, target)
            committed = complete
            return result

        def guard(operation):
            def checked(path, *args, **kwargs):
                if committed and path.parent == self.output:
                    after_commit.append(operation.__name__)
                    raise OSError("synthetic-message")
                return operation(path, *args, **kwargs)
            return checked

        with patch.object(Path, "replace", guard(publish)), patch.object(Path, "open", guard(open_file)), \
                patch.object(Path, "unlink", guard(unlink)), patch.object(report, "verify_report") as consumer:
            self.assertEqual(self.generate(self.archive(sample(0))), 0)
            consumer.assert_not_called()
        self.assertTrue(committed)
        self.assertEqual(after_commit, [])
        self.inspect(1)

    def test_strict_completion_manifest_types_and_inventory(self):
        self.assertEqual(self.generate(self.archive(sample(0))), 0)
        status = self.status()
        path = self.output / report.STATUS
        run = status["run_id"]
        artifact = "health-summary.md"
        entry = status["artifacts"][artifact]
        invalid = [dict(status, schema_version=v) for v in (True, 1.0, "1")]
        invalid.extend((dict(status, required=status["required"][:-1]),
                        dict(status, required=status["required"] + [artifact]),
                        dict(status, unexpected=True), dict(status, artifacts={})))
        for key in ("requested_scope", "completed_scope"):
            scope = status[key]
            for field in ("source_local", "observations", "global_intervals"):
                invalid.append(dict(status, **{key: dict(scope, **{field: 1})}))
            for indexes in ([False], [0.0], [1], [], [0, 0]):
                invalid.append(dict(status, **{key: dict(scope, source_indexes=indexes)}))
            invalid.append(dict(status, **{key: dict(scope, extra=True)}))
        for bad in (dict(entry, bytes=True), dict(entry, bytes=float(entry["bytes"])),
                    dict(entry, bytes=0), dict(entry, sha256="bad"), dict(entry, extra=True)):
            invalid.append(dict(status, artifacts={**status["artifacts"], artifact: bad}))
        for i, candidate in enumerate(invalid):
            with self.subTest(case=i):
                path.write_text(json.dumps(candidate))
                with self.assertRaises(ValueError):
                    report._validate_completion(candidate, run)
                self.assertFalse(report.verify_report(self.output, run))
        path.write_text(json.dumps(status))
        self.assertTrue(report.verify_report(self.output, run))

    def test_summary_scope_types_checked_even_with_matching_digest(self):
        self.assertEqual(self.generate(self.archive(sample(0))), 0)
        status = self.status()
        name = "health-summary.json"
        path = self.output / name
        original = path.read_bytes()
        for section, key, value in (("requested_scope", "source_local", 1),
                                    ("completed_scope", "source_indexes", [False]),
                                    ("source_intervals", "source_index", False)):
            data = json.loads(original)
            target = data[section][0] if section == "source_intervals" else data[section]
            target[key] = value
            content = json.dumps(data).encode()
            path.write_bytes(content)
            status["artifacts"][name] = dict(bytes=len(content), sha256=hashlib.sha256(content).hexdigest())
            (self.output / report.STATUS).write_text(json.dumps(status))
            self.assertFalse(report.verify_report(self.output, status["run_id"]))

    def test_consumer_rejects_stale_absent_unreadable_and_damaged_results(self):
        self.assertEqual(self.generate(self.archive(sample(0))), 0)
        run = self.status()["run_id"]
        status = self.output / "report-status.json"
        original = status.read_bytes()
        self.assertFalse(report.verify_report(self.output, "old-run"))
        status.unlink()
        self.assertFalse(report.verify_report(self.output, run))
        status.write_bytes(b"{")
        self.assertFalse(report.verify_report(self.output, run))
        for disposition in ("in_progress", "failed"):
            status.write_text(json.dumps(dict(json.loads(original), disposition=disposition)))
            self.assertFalse(report.verify_report(self.output, run))
        status.write_bytes(original)
        self.assertTrue(report.verify_report(self.output, run))
        (self.output / "health-summary.md").write_bytes(b"invalidated")
        self.assertFalse(report.verify_report(self.output, run))

    def test_reconciled_results_agree_with_json_and_markdown(self):
        path = self.archive(sample(0, [channel(120, 1)]) + sample(5, [channel(160, 4)]))
        direct = batch_health.analyze_batch([path], reference=[387], zone="UTC", source_local=True)
        self.assertEqual(self.generate(path), 0)
        data, md = self.inspect(1)
        for supplied, stored in [(direct["global_intervals"], data["global_intervals"]),
                                 (next(iter(direct["source_intervals"].values())), data["source_intervals"][0])]:
            a = supplied["codewords"]["complete"]["totals"]
            b = stored["codewords"]["complete"]["totals"]
            self.assertEqual(a["uncorrectable_delta"], b["uncorrectable_delta"])
            self.assertEqual(a["uncorrectable_to_received"], Decimal(b["uncorrectable_to_received"]))
            self.assertEqual(b["uncorrectable_to_received"], "0.075")
        self.assertEqual(md.count("| Complete | 1 | 5 | 40 | 0 | 3 | 8 | 0 | 0.6 | 0 | 0.075 |"), 2)

    def test_forced_interior_and_off_mode_preserve_global_results(self):
        a = sample(0, [channel()], seq=1)
        c = sample(2, [channel(190)], seq=2)
        paths = [self.archive(a+c, form="jsonl.gz"), self.archive(a+sample(1)+c, form="late.jsonl")]
        self.assertEqual(self.generate(*paths), 0)
        data, md = self.inspect(2)
        pair, = data["source_intervals"][0]["pairs"]
        self.assertEqual((pair["left"], pair["right"]), (0, 2))
        self.assertEqual(pair["reasons"], ["forced_interior"])
        self.assertIsNone(pair["global_candidate"])
        self.assertIn("forced_interior 1", md)
        self.output = self.root / "global"
        self.assertEqual(self.generate(*reversed(paths), source_local=False), 0)
        other, _ = self.inspect(0)
        for key in ("observations", "global_intervals", "parameters", "provenance", "policies"):
            self.assertEqual(data[key], other[key])

    def test_empty_derived_reference_with_eligible_pairs_and_unresolved_sightings(self):
        path = self.archive(sample(0, [channel()], ev_log_docsis="synthetic-message") +
                            sample(1, [channel(110)], ev_log_docsis="01-01 00:00:00 [warning] T3 timeout"))
        self.assertEqual(self.generate(path, reference=None), 0)
        data, md = self.inspect(1)
        self.assertIn("unavailable (empty_reference)", md)
        domain, = data["source_intervals"]
        self.assertEqual(domain["eligible"], 1)
        self.assertIsNone(domain["codewords"]["slots"]["valid_of_checked"])
        self.assertEqual(domain["codewords"]["pair_rejections"], {"empty_reference": 1})
        self.assertEqual(data["observations"]["docsis"]["parsing"]["unparsed"], 1)
        self.assertEqual(data["observations"]["docsis"]["parsing"]["resolved"], 1)

    def test_occurrences_cli_single_pass_and_unchanged_health_and_figures(self):
        a = "12-31 23:59:59 T3 timeout synthetic-message"
        b = "01-01 00:00:02 T4 timeout"
        path = self.archive(sample(0, ev_log_docsis=a) + sample(3, ev_log_docsis=f"{a}\n{b}\n{b}"))
        self.assertEqual(self.generate(path), 0)
        ordinary, _ = self.inspect(1)
        first = self.output
        self.output = self.root / "v2"
        with patch.object(report, "analyze_batch", side_effect=AssertionError), \
                patch.object(report, "analyze_batch_with_occurrences",
                             wraps=batch_health.analyze_batch_with_occurrences) as integrated:
            self.assertEqual(report.main([str(path), "--output-dir", str(self.output), "--occurrences",
                "--source-local", "--timezone", "UTC", "--reference-frequencies", "387",
                "--temp-dir", str(self.root)]), 0, self.problem.getvalue())
            integrated.assert_called_once()
        extended, md = self.inspect(1, 2)
        for key in ordinary.keys() - {"run_id", "requested_scope", "completed_scope", "schema_version"}:
            self.assertEqual(ordinary[key], extended[key])
        for image in first.glob("*.png"):
            self.assertEqual(image.read_bytes(), (self.output / image.name).read_bytes())
        data = extended["occurrences"]
        self.assertEqual(data["resolved_span"], dict(carry_in=1, in_span=2, after_span=0))
        self.assertEqual(data["by_type"], {"T3 timeout": 1, "T4 timeout": 2})
        self.assertEqual(list(data["observation_days"]), ["2025-01-01"])
        for text in ("4 sightings", "3 candidates", "2024-12-31 | 1", "2025-01-01 | 2",
                     "Observation coverage", "Initial eligible membership", "Carry-in"):
            self.assertIn(text, md)

    def test_occurrences_fold_without_event_day_and_missing_first(self):
        path = self.archive(sample(0) + sample(1, time=1762076400, ev_log_docsis="11-02 01:30:00 T3 timeout"))
        self.assertEqual(report.generate_report([path], self.output, occurrences=True,
                                                temp_dir=self.root), 0, self.problem.getvalue())
        result, md = self.inspect(0, 2)
        data = result["occurrences"]
        self.assertEqual(data["ambiguous"], 1)
        self.assertFalse(data["resolved_days"])
        self.assertEqual(data["initial"], dict(state="missing", eligible=None))
        self.assertIn("No resolved event days", md)
        self.assertIn("unavailable (missing)", md)

    def test_occurrences_empty_and_unavailable(self):
        for i, (raw, text) in enumerate(((b"", "No observations"), (sample(0), "No usable logs"),
                                        (sample(0, ev_log_docsis=""), "Only empty logs available"),
                                        (sample(0, ev_log_docsis="synthetic-message"), "No eligible family"))):
            self.output = self.root / str(i)
            self.assertEqual(self.generate(self.archive(raw), occurrences=True, source_local=False), 0)
            data, md = self.inspect(0, 2)
            self.assertEqual(data["occurrences"]["candidates"], 0)
            self.assertIn(text, md)

    def test_occurrences_failure_cannot_complete(self):
        path = self.archive(sample(0))
        for i, (module, name) in enumerate(((report, "project_occurrences"),
                                            (report.batch_markdown, "_occurrences"),
                                            (report, "_publish_completion"))):
            self.output = self.root / str(i)
            with patch.object(module, name, side_effect=ValueError("synthetic-message")) as fault:
                self.assertEqual(self.generate(path, occurrences=True), 1)
                fault.assert_called_once()
            self.failed()
            self.assertIs(self.status()["requested_scope"]["occurrences"], True)

    def test_occurrences_reject_rebound_schema_and_accounting(self):
        path = self.archive(sample(0, ev_log_docsis="01-01 00:00:00 T3 timeout"))
        self.assertEqual(self.generate(path, occurrences=True, source_local=False), 0)
        original = (self.output / "health-summary.json").read_bytes()
        for keys, value in (
                (("schema_version",), 1), (("completed_scope", "occurrences"), 1),
                (("occurrences",), None), (("occurrences", "candidates"), True),
                (("occurrences", "resolved_span", "carry_in"), 1),
                (("occurrences", "resolved_days"), {}), (("occurrences", "observation_days"), {}),
                (("occurrences", "initial", "state"), "missing"),
                (("occurrences", "qualifications", "private"), 1)):
            with self.subTest(keys=keys):
                data = json.loads(original)
                target = data
                for key in keys[:-1]:
                    target = target[key]
                target[keys[-1]] = value
                self.reject_rebound_summary(data)

    def test_occurrences_serialized_projection_required_before_completion(self):
        original = report.json_bytes

        def drop_projection(data):
            if "occurrences" in data:
                data = dict(data)
                del data["occurrences"]
            return original(data)

        with patch.object(report, "json_bytes", drop_projection):
            self.assertEqual(self.generate(self.archive(sample(0)), occurrences=True), 1)
        self.failed()
        self.assertEqual(self.status()["stage"], "verifying artifacts")

    def test_occurrences_reject_rebound_local_day_and_bounds(self):
        # One UTC date straddles Pacific midnight. Two captures differ by one ns
        # and arrive in reverse timestamp order.
        path = self.archive(sample("28799.999999999") + sample("28800.000000002", ev_log_docsis="") +
                            sample("28800.000000001", ev_log_docsis=None))
        self.assertEqual(report.generate_report([path], self.output, occurrences=True,
                                                temp_dir=self.root), 0, self.problem.getvalue())
        valid, _ = self.inspect(0, 2)
        days = valid["occurrences"]["observation_days"]
        self.assertEqual(list(days), ["2024-12-31", "2025-01-01"])
        earliest = "2025-01-01T08:00:00.000000001+00:00"
        latest = "2025-01-01T08:00:00.000000002+00:00"
        self.assertEqual(days["2025-01-01"]["earliest_utc"], earliest)
        self.assertEqual(days["2025-01-01"]["latest_utc"], latest)
        for fault in ("wrong local day", "malformed UTC", "reversed bounds", "one ns", "snapshot time",
                      "snapshot index", "point index", "excess precision"):
            with self.subTest(fault=fault):
                data = json.loads(report.json_bytes(valid))
                days = data["occurrences"]["observation_days"]
                row = days["2025-01-01"]
                obs = data["observations"]
                snapshot = obs["docsis"]["snapshots"][1]
                if fault == "wrong local day":
                    days["2025-01-02"] = days.pop("2024-12-31")
                elif fault == "malformed UTC":
                    row["latest_utc"] = "invalid+00:00"
                elif fault == "reversed bounds":
                    row.update(earliest_utc=latest, latest_utc=earliest)
                elif fault == "one ns":
                    row["latest_utc"] = earliest
                elif fault == "snapshot time":
                    snapshot["capture_utc"] = earliest
                elif fault == "snapshot index":
                    snapshot["snapshot"] = True
                elif fault == "point index":
                    obs["points"][1]["index"] = 0
                else:
                    invalid = latest.replace("002+", "0021+")
                    obs["points"][1]["stamp"] = snapshot["capture_utc"] = row["latest_utc"] = invalid
                self.reject_rebound_summary(data)

    def reject_rebound_summary(self, data):
        status = self.status()
        name = "health-summary.json"
        raw = report.json_bytes(data)
        (self.output / name).write_bytes(raw)
        status["artifacts"][name] = dict(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
        (self.output / report.STATUS).write_bytes(report.json_bytes(status))
        self.assertFalse(report.verify_report(self.output, status["run_id"]))

    def test_occurrences_reject_rebound_daily_counts_preserving_batch_totals(self):
        log = "01-01 00:00:00 T3 timeout"
        duplicate = sample(28799, ev_log_docsis=log)
        path = self.archive(sample(28798, modem=None) + duplicate + duplicate +
                            sample(28800, ev_log_docsis=None) + sample(28801, ev_log_docsis=log + "\n" + log) +
                            sample(28802, ev_log_docsis=""))
        self.assertEqual(report.generate_report([path], self.output, occurrences=True, capacity=2,
                                                temp_dir=self.root), 0, self.problem.getvalue())
        valid, _ = self.inspect(0, 2)
        for keys in (("missing", "invalid"), ("unknown_device",), ("at_or_above_capacity",),
                     ("possible_duplicate",)):
            with self.subTest(keys=keys):
                data = json.loads(report.json_bytes(valid))
                left, right = data["occurrences"]["observation_days"].values()
                for key in keys:
                    self.assertNotEqual(left[key], right[key])
                    left[key], right[key] = right[key], left[key]
                self.reject_rebound_summary(data)

    def test_occurrences_reject_wrong_day_before_publication(self):
        original = report.json_bytes

        def move_day(data):
            if "occurrences" in data:
                days = data["occurrences"]["observation_days"]
                days["2025-01-02"] = days.pop("2025-01-01")
            return original(data)

        with patch.object(report, "json_bytes", move_day):
            self.assertEqual(self.generate(self.archive(sample(0)), occurrences=True), 1)
        self.failed()
        self.assertEqual(self.status()["stage"], "verifying artifacts")

    def test_daily_cli_midnight_and_unchanged_versions(self):
        from analysis.daily_summary import daily_summary

        path = self.archive(b"".join(sample(28798+i, [channel(2**60+n, i, pwr=i)],
            ev_log_docsis="12-31 23:59:58 T3 timeout synthetic-message")
            for i, n in enumerate((0, 10, 30, 60))))
        args = [str(path), "--source-local", "--reference-frequencies", "387",
                "--temp-dir", str(self.root), "--output-dir"]
        results = []
        for version, flags in enumerate(([], ["--occurrences"], ["--daily"]), 1):
            self.output = self.root / str(version)
            self.assertEqual(report.main(args + [str(self.output)] + flags), 0, self.problem.getvalue())
            data, md = self.inspect(1, version)
            self.assertEqual("daily" in data, version == 3)
            self.assertEqual("daily" in data["requested_scope"], version == 3)
            results.append(data)
        for key in ("observations", "global_intervals", "source_intervals", "parameters", "provenance"):
            self.assertEqual(results[0][key], results[2][key])
        self.assertEqual(results[1]["occurrences"], results[2]["occurrences"])
        self.assertIs(data["completed_scope"]["daily"], True)
        direct = batch_health.analyze_batch_with_occurrences([path], temp_dir=self.root,
                                                            source_local=True, reference=[387])
        self.assertEqual(data["daily"], daily_summary(*direct))
        self.assertEqual(data["daily"]["cross_day"]["codewords"]["totals"]["received_delta"], 20)
        for text in ("Daily summaries · America/Los_Angeles", "Cross-day", "Valid s", "Daily locked RF",
                     "2024-12-31", "2025-01-01", "Late data requires full replay"):
            self.assertIn(text, md)
        for image in self.output.glob("*.png"):
            self.assertEqual(image.read_bytes(), (self.root / "1" / image.name).read_bytes())

    def test_daily_sparse_gap_and_event_only_day(self):
        path = self.archive(sample(0, ev_log_docsis="12-31 23:59:59 T3 timeout") + sample(65))
        self.assertEqual(self.generate(path, daily=True, occurrences=True, source_local=False), 0)
        data, md = self.inspect(0, 3)
        before, current = data["daily"]["days"].values()
        self.assertIsNone(before["coverage"])
        self.assertEqual(before["resolved"]["total"], 1)
        self.assertIsNone(current["intervals"]["codewords"]["totals"])
        self.assertIn("Event evidence only", md)
        self.assertIn("Gap start UTC", md)

    def test_daily_empty(self):
        self.assertEqual(self.generate(self.archive(b""), daily=True), 0)
        data, md = self.inspect(1, 3)
        self.assertEqual(data["daily"]["days"], {})
        self.assertIn("No capture or resolved event days", md)

    def test_daily_reject_rebound_artifacts(self):
        path = self.archive(sample(0, [channel()]) + sample(1, [channel(103)]))
        self.assertEqual(self.generate(path, daily=True), 0)
        valid, _ = self.inspect(1, 3)
        day = ("daily", "days", "2025-01-01")
        for keys, value in (
                (("schema_version",), 2), (("completed_scope", "daily"), 1),
                (("daily", "reference"), {}), (("daily", "batch_id"), "a"*64),
                (("daily", "timezone"), "Asia/Tokyo"), (("daily", "cross_day"), None),
                (day + ("intervals", "codewords", "valid_seconds"), "2"),
                (day + ("intervals", "codewords", "totals", "received_delta"), 3.0),
                (day + ("rf", 0, "observations"), 3), (day + ("resolved", "total"), 1),
                (day + ("coverage", "points"), 4)):
            with self.subTest(keys=keys):
                data = json.loads(report.json_bytes(valid))
                target = data
                for key in keys[:-1]:
                    target = target[key]
                target[keys[-1]] = value
                self.reject_rebound_summary(data)

    def test_daily_failure_blocks_publication(self):
        path = self.archive(sample(0))
        for i, (module, fn) in enumerate(((report, "project_daily"), (report.batch_markdown, "_daily"),
                                          (report, "validate_daily"))):
            self.output = self.root / str(i)
            with patch.object(module, fn, side_effect=ValueError("synthetic-message")) as fault:
                self.assertEqual(self.generate(path, daily=True), 1)
                fault.assert_called_once()
            self.failed()
            self.assertIs(self.status()["requested_scope"]["daily"], True)

    def test_daily_serialized_boundary_required_before_commit(self):
        original = report.json_bytes

        def corrupt(data):
            if "daily" in data:
                data["daily"]["cross_day"]["codewords"]["valid_seconds"] = "0"
            return original(data)

        path = self.archive(sample(MIDNIGHT - 1, [channel()], seq=1))
        next_day = self.archive(sample(MIDNIGHT, [channel(105)], seq=2), day=1)
        with patch.object(report, "json_bytes", corrupt):
            self.assertEqual(self.generate(path, next_day, daily=True), 1)
        self.failed()
        self.assertEqual(self.status()["stage"], "verifying artifacts")
