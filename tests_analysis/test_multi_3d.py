"""Generated inputs only. Check separate admission, full comparison and receipt readback."""

from copy import deepcopy
from hashlib import sha256
from functools import cache
import errno
import itertools
import json
import math
from pathlib import Path
import subprocess
import sys
import time
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from tests_analysis import multi_3d as multi
from tests_analysis.measure_multi_3d import emit
from tests_analysis.reference_replay_3d import _order, Node, replay


@cache
def frozen_sources():
    """Read the exact Git tree locally. Verify the full inventory before importing it."""
    def git(*args):
        return subprocess.check_output(["git", "--no-lazy-fetch", *args],
                                       cwd=Path(__file__).resolve().parents[1])

    tree = multi.EXPORT_REVISION + ":analysis"
    names = git("ls-tree", "--name-only", tree).decode().splitlines()
    files = {name: git("cat-file", "blob", tree + "/" + name) for name in names}
    hashes = {name: sha256(data).hexdigest() for name, data in files.items()}
    if sha256(multi.job._encoded(hashes)).hexdigest() != multi.EXPORT_SHA256:
        raise ValueError("Historical analysis inventory mismatch")
    return files


def frozen_fixture(root):
    """Generate the synthetic v1 control with the pinned analytical implementation."""
    raw = subprocess.check_output([sys.executable, "-B", "-W", "error::UserWarning", "-c", """
import json
from tests_analysis.measure_multi_3d import fixture
files, prior, plan = fixture(6)
print(json.dumps([{k: v.hex() for k, v in files.items()}, prior, plan], allow_nan=False))
"""], cwd=root, timeout=90)
    files, prior, plan = json.loads(raw)
    return {k: bytes.fromhex(v) for k, v in files.items()}, prior, plan


class Multi(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.packet = self.root / "input"
        self.plan = self.root / "plan"
        source = Path(__file__).resolve().parent
        analysis = self.root / "analysis"
        tools = self.root / "tests_analysis"
        analysis.mkdir()
        tools.mkdir()
        for name, data in frozen_sources().items():
            (analysis / name).write_bytes(data)
        for name in ("multi_3d", "pilot_3d", "synthetic_job_3d", "supervision_3d",
                     "verify_3d", "reference_docsis_3d", "reference_replay_3d",
                     "measure_multi_3d", "test_batch_health"):
            path = source / (name + ".py")
            (tools / path.name).write_bytes(path.read_bytes())
        if not hasattr(Multi, "generated"):
            Multi.generated = frozen_fixture(self.root)
        self.files, self.prior, self.p = deepcopy(Multi.generated)
        self.assertEqual(self.p["analysis_sha256"], multi.EXPORT_SHA256)
        self.assertEqual(self.p["revision"], multi.EXPORT_REVISION)
        self.stage()

    def stage(self):
        self.packet.unlink(missing_ok=True)
        with self.packet.open("xb") as out:
            emit(self.files, self.prior, self.p, out)
        self.packet.chmod(0o400)
        self.p["packet"] = multi._identity(self.packet.stat())
        self.pin()

    def pin(self):
        raw = multi.job._encoded(self.p)
        self.plan.write_bytes(raw)
        self.plan.chmod(0o600)
        self.digest = sha256(raw).hexdigest()

    def invoke(self, mode, *args):
        with self.packet.open("rb") as stream:
            return subprocess.run([sys.executable, "-B", "-W", "error::UserWarning", "-m",
                                   "tests_analysis.multi_3d", mode, str(self.plan), self.digest, *args],
                                  cwd=self.root, stdin=stream, capture_output=True, timeout=90)

    def test_end_to_end(self):
        self.assertEqual(self.invoke("preflight").returncode, 0)
        r = self.invoke("run")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn(b"timeout generated", r.stdout)
        metrics = json.loads(r.stdout.splitlines()[1])
        self.assertEqual(metrics["control_rounding"], {"power_std": 0, "snr_std": 0})
        for key in ("elapsed_ms", "worker_rss", "reserved_and_visible"):
            metrics.pop(key)
        for invalid in (None, {}, {"power_std": True, "snr_std": 0},
                        {"power_std": 1, "snr_std": 0}, {"power_std": -1, "snr_std": 0}):
            with self.assertRaises(multi.job.Incomplete):
                multi._validate(dict(metrics, control_rounding=invalid), self.p)
        self.assertNotIn(self.p["files"][0]["name"].encode(), r.stdout)
        data, receipt = self.root/"evidence", self.root/"receipt"
        multi.job._write(data, r.stdout)
        multi.job._write(receipt, r.stderr)
        self.assertEqual(self.invoke("check", data, receipt).returncode, 0)
        data.write_bytes(r.stdout[:-3]+b"x}\n")
        self.assertNotEqual(self.invoke("check", data, receipt).returncode, 0)

    def test_limits_and_form_selection(self):
        original = deepcopy(self.p)
        for key, field, value in (("files", "bytes", multi.MULTI_BYTES), ("files", "name", "../unsafe"),
                                  ("logical", "records", 8192), ("logical", "tail", 1),
                                  ("logical", "day", "2024-12-20")):
            self.p = deepcopy(original)
            self.p[key][0][field] = value
            self.pin()
            with self.assertRaises(multi.job.Incomplete):
                multi._plan(self.plan)
        self.p = original
        self.p["settings"]["reference"] = [387]
        self.pin()
        with self.assertRaises(multi.job.Incomplete):
            multi._plan(self.plan)

    def test_control_ceiling_only(self):
        self.assertEqual(multi.CONTROL_BYTES, 272 * 1024**2)
        self.assertEqual(multi.MULTI_BYTES, 128 * 1024**2)
        for n in (multi.CONTROL_BYTES, multi.CONTROL_BYTES+1):
            self.p["control"]["bytes"] = n
            self.p["packet"]["bytes"] = n + sum(f["bytes"] for f in self.p["files"])
            self.pin()
            if n == multi.CONTROL_BYTES:
                multi._plan(self.plan)
            else:
                with self.assertRaises(multi.job.Incomplete):
                    multi._plan(self.plan)

    def test_other_control_remains_exact(self):
        from tests_analysis.verify_3d import compare_control, Mismatch

        self.prior["observations"]["rf"]["distributions"][0]["power_std"] = 1.
        self.stage()
        current = deepcopy(self.prior)
        current["observations"]["rf"]["distributions"][0]["power_std"] = math.nextafter(1., 2.)
        pread = multi.os.pread
        with self.packet.open("rb") as stream, \
                patch.object(multi.os, "pread", lambda fd, size, offset: pread(stream.fileno(), size, offset)), \
                patch("tests_analysis.verify_3d.control_projection", return_value=current), \
                self.assertRaisesRegex(Mismatch, "v1 control"):
            compare_control(current, None, None, {}, frozen_plan=self.p)

    def test_reviewed_control_only(self):
        from tests_analysis.verify_3d import compare_control, Mismatch

        self.prior["observations"]["rf"]["distributions"][0].update(power_std=1.0, snr_std=2.0)
        self.prior["provenance"]["analysis_worktree_dirty"] = True
        self.stage()
        self.assertNotEqual(self.invoke("preflight").returncode, 0)
        ctl = self.p["control"]
        ctl["review_nonce"] = "d"*64
        self.pin()
        with self.assertRaises(multi.job.Incomplete):
            multi._plan(self.plan)
        pin = sha256(bytes.fromhex(ctl["review_nonce"] + ctl["sha256"])).hexdigest()
        current = deepcopy(self.prior)
        current["provenance"]["analysis_worktree_dirty"] = False
        with patch.object(multi, "REVIEWED_CONTROL", pin), self.packet.open("rb") as stream:
            plan = multi._plan(self.plan)
            pread = multi.os.pread
            with patch.object(multi.os, "pread", lambda fd, size, offset: pread(stream.fileno(), size, offset)), \
                    patch("tests_analysis.verify_3d.control_projection", side_effect=lambda h, _: deepcopy(h)):
                row = current["observations"]["rf"]["distributions"][0]
                row.update(power_std=math.nextafter(1., 2.), snr_std=math.nextafter(2., 1.))
                self.assertEqual(compare_control(current, None, None, {}, frozen_plan=plan),
                                 {"power_std": 1, "snr_std": 1})
                row.update(power_std=1., snr_std=2.)
                self.assertIs(current["provenance"]["analysis_worktree_dirty"], False)
                current["provenance"]["analysis_worktree_dirty"] = True
                with self.assertRaisesRegex(Mismatch, "control clean"):
                    compare_control(current, None, None, {}, frozen_plan=plan)
                current["provenance"]["analysis_worktree_dirty"] = False
                current["global_intervals"]["eligible"] += 1
                before = deepcopy(current)
                with self.assertRaisesRegex(Mismatch, "v1 control") as rejected:
                    compare_control(current, None, None, {}, frozen_plan=plan)
                frame = rejected.exception.projection_detail
                self.assertEqual(json.loads(frame[2:])[0], "P value int int global_intervals.eligible")
                self.assertEqual(current, before)
                plan["control"]["review_nonce"] = "e"*64
                with self.assertRaises(multi.job.Incomplete):
                    multi._control(plan)
            ctl["sha256"] = "0"*64
            self.pin()
            with self.assertRaises(multi.job.Incomplete):
                multi._plan(self.plan)

    def test_packet_and_pin(self):
        self.assertEqual(self.invoke("preflight").returncode, 0)
        module = self.root / "analysis" / "batch_summary.py"
        original = module.read_bytes()
        extra = module.with_name("unexpected.py")
        for violation in ("modified", "missing", "extra"):
            with self.subTest(violation=violation):
                if violation == "modified":
                    module.write_bytes(original + b"\n")
                elif violation == "missing":
                    module.unlink()
                else:
                    extra.write_bytes(b"")
                result = self.invoke("preflight")
                self.assertEqual((result.returncode, result.stdout, result.stderr), (1, b"",
                    b"Multi-archive incomplete stage=plan category=validation reason=rejected\n"))
                module.write_bytes(original)
                extra.unlink(missing_ok=True)
        self.assertEqual(self.invoke("preflight").returncode, 0)
        self.digest = "0"*64
        self.assertNotEqual(self.invoke("preflight").returncode, 0)
        self.p["control"]["sha256"] = "0"*64
        self.pin()
        self.assertNotEqual(self.invoke("preflight").returncode, 0)
        self.stage()
        self.packet.chmod(0o600)
        self.assertNotEqual(self.invoke("preflight").returncode, 0)

    def test_control_rebinding_and_numerical_corruption(self):
        self.p["control"]["physical"][0][0] += 1
        self.pin()
        self.assertNotEqual(self.invoke("preflight").returncode, 0)
        self.p["control"]["physical"][0][0] -= 1
        self.prior["global_intervals"]["eligible"] += 1
        self.prior["observations"]["rf"]["distributions"][0]["power_std"] = 13.125
        self.prior["unlisted-private-key"] = "PRIVATE"
        self.stage()
        result = self.invoke("run")
        self.assertEqual((result.returncode, result.stdout), (1, b""))
        header, raw = result.stderr.split(b" inventory=")
        self.assertEqual(header,
            b"Multi-archive incomplete stage=control category=control reason=projection_difference "
            b"path=global_intervals.eligible prior=int current=int mismatch=value")
        self.assertNotIn(b"PRIVATE", raw)
        self.assertNotIn(b"unlisted-private-key", raw)
        inventory = json.loads(raw)
        self.assertEqual(inventory["total"], 3)
        self.assertEqual(inventory["counts"]["missing"], 1)
        self.assertEqual(inventory["finite"]["power_std"]["count"], 1)

    def test_reject_wrong_parameters_and_unbound_control(self):
        self.prior["parameters"]["reference"].pop()
        self.stage()
        result = self.invoke("preflight")
        self.assertEqual((result.returncode, result.stdout, result.stderr), (1, b"",
            b"Multi-archive incomplete stage=control category=control reason=incompatible\n"))
        size = self.p["control"]["bytes"]
        self.p["control"]["bytes"] = multi.CONTROL_BYTES + 1
        self.pin()
        with self.assertRaises(multi.job.Incomplete):
            multi._plan(self.plan)
        self.p["control"]["bytes"] = size
        self.p["analysis_sha256"] = "0"*64
        self.pin()
        with self.assertRaises(multi.job.Incomplete):
            multi._plan(self.plan)

    def test_worker_stage_and_redaction(self):
        from tests_analysis import verify_3d as verifier

        marker = "PRIVATE-SYNTHETIC-PAYLOAD"
        # Exercise real phase transitions up to each injected failure.
        for target, error, expected in (
                ("reference", MemoryError(marker), "reference resource memory"),
                ("_instrumented", OSError(errno.ENOSPC, marker), "ordinary resource storage"),
                ("verify", verifier.Mismatch("threshold"), "reconcile numerical threshold"),
                ("verify", verifier.Mismatch(marker), "reconcile numerical exact_comparison"),
                ("_compare", MemoryError(marker), "reconcile resource memory"),
                ("_compare", OSError(errno.EFBIG, marker), "reconcile resource file_size"),
                ("_compare", RuntimeError(marker), "reconcile unexpected result_comparison")):
            with self.subTest(target=target, expected=expected), \
                    patch.object(multi, "_inputs", return_value=self.files), \
                    patch.object(verifier, target, side_effect=error), \
                    self.assertRaises(multi.job.WorkerFailure) as failure:
                multi._measure(self.p)
            self.assertEqual(failure.exception.args, (expected.encode(),))
            self.assertEqual(multi._diagnostic("supervisor", failure.exception),
                             tuple(expected.split(" ", 1)))
            self.assertIsNone(failure.exception.__context__)

    def test_integrated_exception_does_not_expose_payload(self):
        from tests_analysis import verify_3d as verifier

        original = verifier._instrumented

        def fail_integrated(paths, options, integrated, ref):
            if integrated:
                raise RuntimeError("PRIVATE-SYNTHETIC-PAYLOAD")
            return original(paths, options, integrated, ref)

        with patch.object(multi, "_inputs", return_value=self.files), \
                patch.object(verifier, "_instrumented", fail_integrated), \
                self.assertRaises(multi.job.WorkerFailure) as failure:
            multi._measure(self.p)
        self.assertEqual(failure.exception.args, (b"integrated unexpected exception",))

    def test_supervisor_rejects_untrusted_failure_and_reports_limits(self):
        for error, category, reason in (
                (multi.job.WorkerFailure(b"control control PRIVATE\n"), "supervision", "protocol"),
                (multi.job.Incomplete("rss threshold"), "resource", "memory"),
                (multi.job.Incomplete("wall threshold"), "resource", "deadline"),
                (multi.job.Incomplete("worker failed"), "supervision", "worker_exit"),
                (RuntimeError("PRIVATE"), "unexpected", "exception")):
            with self.subTest(reason=reason), patch.object(multi, "_run", side_effect=error), \
                    patch.object(multi.job, "__file__", str(self.root / "tests_analysis/synthetic_job_3d.py")), \
                    patch.object(multi.os, "isatty", return_value=False), \
                    patch("sys.stdout") as output, patch("sys.stderr") as diagnostic:
                self.assertEqual(multi.main(["run", str(self.plan), self.digest]), 1)
                output.buffer.write.assert_not_called()
                self.assertEqual("".join(c.args[0] for c in diagnostic.write.call_args_list),
                                 f"Multi-archive incomplete stage=supervisor category={category} reason={reason}\n")

    def test_failure_frame_cannot_publish_or_override_metrics(self):
        for multi_mode, status, frame in (
                (False, 1, b"F reference resource memory\n"),
                (True, 0, b"F reference resource memory\n"),
                (True, 1, b"F reference resource memory\nD {}\n"),
                (True, 1, b"D {}\nF reference resource memory\n"),
                (True, 1, b"F " + b"x"*100 + b"\n")):
            worker = Mock()
            worker.stdout.read.side_effect = [frame, b""]
            worker.wait.return_value = status
            with self.subTest(frame=frame), self.assertRaises(multi.job.Incomplete) as failure:
                multi.job._monitor(worker, self.root, multi.LIMITS, time.monotonic(), multi=multi_mode)
            self.assertNotIsInstance(failure.exception, multi.job.WorkerFailure)

    def test_tail_and_control_identity(self):
        self.p["logical"][1]["tail"] += 1
        self.pin()
        self.assertNotEqual(self.invoke("preflight").returncode, 0)
        self.p["logical"][1]["tail"] -= 1
        self.p["control"]["run_id"] = "0"*32
        self.pin()
        self.assertNotEqual(self.invoke("preflight").returncode, 0)

    def test_expanded_bounds_and_pilot_isolation(self):
        files = dict(self.files)
        name = next(reversed(files))
        files[name] = files[name].split(b"\n", 1)[0] + b"\n"
        files[name] *= 130
        with self.assertRaises(ValueError):
            replay(files)
        self.assertEqual(replay(files, multi=True)[4]["prepared_records"], 133)
        record = b'{"capture":{"timestamp":1735776000},"document":{}}\n'
        files[name] = record * 8189
        self.assertEqual(replay(files, multi=True)[4]["prepared_records"], 8192)
        files[name] += record
        with self.assertRaises(ValueError):
            replay(files, multi=True)


class HistoricalRounding(unittest.TestCase):
    @staticmethod
    def projection(power=1., snr=2.):
        return {"observations": {"rf": {"distributions": [
            {"power_std": power, "snr_std": snr, "power_median": 1.}]}}}

    def test_absolute_and_relative_bounds_without_mutation(self):
        from tests_analysis.verify_3d import _historical_rf_check, same

        old = self.projection(1e-6, 1e6)
        new = self.projection(1e-6 + 9e-13, 1e6 + 9e-7)
        before = deepcopy((old, new))
        self.assertFalse(same(old, new))
        self.assertEqual(_historical_rf_check(old, new), {"power_std": 1, "snr_std": 1})
        self.assertTrue(same(before, (old, new)))
        self.assertFalse(same(old, new))

    def test_reject_outside_policy_and_keep_special_values_exact(self):
        from tests_analysis.verify_3d import _historical_rf_check, Mismatch

        for a, b in ((1e-6, 1e-6 + 1.1e-12), (1e6, 1e6 + 1.1e-6), (1., 1), (1., True),
                     (-1., math.nextafter(-1., 0.)), (0., -0.), (-0., 1e-15), (0., 1e-15),
                     (math.inf, -math.inf), (math.inf, 1.), (math.nan, math.inf), (None, 0.)):
            for key in ("power", "snr"):
                with self.subTest(a=a, b=b, key=key), self.assertRaises(Mismatch):
                    _historical_rf_check(self.projection(**{key: a}), self.projection(**{key: b}))
        for value in (None, -0., 0., math.inf, math.nan):
            self.assertEqual(_historical_rf_check(self.projection(value), self.projection(value)),
                             {"power_std": 0, "snr_std": 0})

    def test_wrong_paths_and_structure_stay_exact(self):
        from tests_analysis.verify_3d import _historical_rf_check, Mismatch

        for path in ((), ("observations",), ("observations", "rf"),
                     ("observations", "rf", "distributions", 0, "nested")):
            old = self.projection()
            obj = old
            for key in path:
                if key == "nested":
                    obj[key] = {}
                obj = obj[key]
            obj["power_std"] = 1.
            new = deepcopy(old)
            obj["power_std"] = math.nextafter(1., 2.)
            with self.assertRaises(Mismatch):
                _historical_rf_check(old, new)
        for change in ("median", "missing", "length", "container"):
            new = self.projection()
            rf = new["observations"]["rf"]
            rows = rf["distributions"]
            if change == "median":
                rows[0]["power_median"] = math.nextafter(1., 2.)
            elif change == "missing":
                del rows[0]["snr_std"]
            elif change == "length":
                rows.append(rows[0])
            else:
                rf["distributions"] = tuple(rows)
            with self.assertRaises(Mismatch):
                _historical_rf_check(self.projection(), new)


class ProjectionDiagnostics(unittest.TestCase):
    def detail(self, prior, current, *, inventory=False):
        from tests_analysis.verify_3d import same

        self.assertFalse(same(prior, current))
        frame = multi._projection_detail(prior, current, same)
        self.assertLessEqual(len(frame), multi.job.INVENTORY_BYTES)
        stage, code = multi._diagnostic("supervisor", multi.job.WorkerFailure(frame))
        self.assertEqual(stage, "control")
        self.assertTrue(code.startswith("control projection_difference "))
        first, raw = code.removeprefix("control projection_difference ").split(" inventory=")
        return json.loads(raw) if inventory else first

    def test_exact_float_bits_and_redacted_array_position(self):
        def rf(value):
            return {"observations": {"rf": {"distributions": [{"power_std": 1.0},
                                                                {"power_std": value}]}}}

        for old, new in ((0.0, -0.0), (1.0, math.nextafter(1.0, 2.0))):
            self.assertEqual(self.detail(rf(old), rf(new)),
                             "path=observations.rf.distributions.[].power_std "
                             "prior=float current=float mismatch=float_bits")

    def test_shape_types_and_first_difference_only(self):
        for old, new, expected in (
                ({"eligible": True}, {"eligible": 1}, "eligible prior=bool current=int mismatch=type"),
                ({"pairs": [1]}, {"pairs": []}, "pairs prior=array current=array mismatch=length"),
                ({"stamp": None}, {}, "stamp prior=null current=absent mismatch=missing"),
                ({}, {"stamp": None}, "stamp prior=absent current=null mismatch=extra"),
                ({"seconds": "1.0", "valid": True}, {"valid": False, "seconds": "1"},
                 "seconds prior=string current=string mismatch=value")):
            self.assertEqual(self.detail(old, new), "path=" + expected)

    def test_dynamic_keys_values_and_long_paths(self):
        for key in ("SECRET.123\n", "power_std"):
            old = {"docsis": {"by_type": {key: "PRIVATE"}}}
            self.assertEqual(self.detail(old, {"docsis": {"by_type": {}}}),
                             "path=docsis.by_type.* prior=string current=absent mismatch=missing")
        self.assertEqual(self.detail({"SECRET": {"name": 1}}, {"SECRET": {"name": 2}}),
                         "path=* prior=int current=int mismatch=value")

        def nested(value):
            return {"source_intervals": [{"codewords": {"pairs": [{"channels": [
                {"value": {"uncorrectable_per_second": value}}]}]}}]}
        self.assertEqual(self.detail(nested("PRIVATE"), nested("OTHER")),
                         "path=source_intervals.*.uncorrectable_per_second "
                         "prior=string current=string mismatch=value")

    def test_aggregate_errors_and_full_walk(self):
        tiny = math.ulp(0.0)
        data = self.detail(
            {"power_std": [1., -1., 0., -0.], "snr_std": [-tiny], "pairs": [1, True, 4],
             "PRIVATE": "sensitive", "by_type": {"power_std": 0.}, "extra_key": None},
            {"power_std": [1.+math.ulp(1.), -1.5, tiny, 0.], "snr_std": [tiny],
             "pairs": [2, 1], "PRIVATE": "other", "by_type": {"power_std": tiny}, "new": 2},
            inventory=True)
        self.assertEqual(data["counts"], dict(float_bits=6, missing=2, extra=1, type=1,
                                               length=1, value=2, nonfinite=0))
        self.assertEqual(data["total"], 13)
        self.assertEqual(data["finite"]["power_std"], dict(count=4, max_abs="5.00000e-1",
                         max_rel="5.00000e-1", max_ulp=2**51, zero_prior=2, signed_zero=1))
        self.assertEqual(data["finite"]["snr_std"]["max_ulp"], 2)
        self.assertEqual(data["finite"]["snr_std"]["max_rel"], "2.00000e+0")
        self.assertIsNone(data["finite"]["other"]["max_rel"])
        self.assertNotIn("PRIVATE", repr(data))

    def test_nonfinite_and_extreme_finite_differences(self):
        big = sys.float_info.max
        data = self.detail({"power_std": [big, math.ulp(0.), math.inf, math.nan]},
                           {"power_std": [-big, big, -math.inf, 1.]}, inventory=True)
        self.assertEqual(data["counts"]["nonfinite"], 2)
        row = data["finite"]["power_std"]
        self.assertEqual((row["count"], row["max_abs"], row["max_rel"]),
                         (2, "3.59539e+308", "3.63857e+631"))
        self.assertEqual(row["max_ulp"], 2 * 0x7fefffffffffffff)

    def test_bounded_inventory_and_unknown_key_collapse(self):
        old = dict.fromkeys(multi._METRICS, 1.)
        old.update({f"SECRET-{i}": 1. for i in range(1000)})
        new = dict.fromkeys(old, math.nextafter(1., 2.))
        data = self.detail(old, new, inventory=True)
        self.assertEqual(data["total"], len(old))
        self.assertEqual(set(data["finite"]), multi._METRICS | {"other"})
        self.assertEqual(data["finite"]["other"]["count"], 1000)
        self.assertEqual(data["finite"]["power_std"]["max_ulp"], 1)
        self.assertNotIn("SECRET", repr(data))

    def test_malformed_inventory_rejected(self):
        row = [1, 0, 0, "1.00000e+0", "1.00000e+0", 1]
        for field, values in (("SECRET", row), ("pwr", row[:-1]+[True]),
                              ("pwr", [2]+row[1:]), ("pwr", row[:3]+["SECRET"]+row[4:])):
            frame = b"A " + multi.job._encoded(["P float_bits float float pwr",
                      [0, 0, 0, 0, 0, 0, 1], {field: values}])
            self.assertEqual(multi._diagnostic("supervisor", multi.job.WorkerFailure(frame)),
                             ("supervisor", "supervision protocol"))

    def test_reject_forged_projection_frames(self):
        for frame in (b"P value int int observations.123", b"P value int int SECRET",
                      b"P value int int docsis.by_type.power_std",
                      b"P value str int pairs", b"P value int int pairs\n",
                      b"P SECRET int int pairs", b"P type int int \xff", b"P " + b"x"*95):
            self.assertEqual(multi._diagnostic("supervisor", multi.job.WorkerFailure(frame)),
                             ("supervisor", "supervision protocol"))


class Closure(unittest.TestCase):
    def test_rank_ranges_against_all_permitted_orders(self):
        for sequence in ([None]*5, [1, 3, None, 2, 4], [1, 2, 2, 2, 3]):
            nodes = [Node(i, {}, None, "s", None, v) for i, v in enumerate(sequence)]
            chains = [[0, 1, 2], [3, 4]]
            constraints = [(0, 1), (1, 2), (3, 4)]
            constraints += [(a, b) for a, x in enumerate(sequence) for b, y in enumerate(sequence)
                            if x and y and x < y]
            orders = [p for p in itertools.permutations(range(5))
                      if all(p.index(a) < p.index(b) for a, b in constraints)]
            ordered, _, (before, after) = _order(nodes, chains)
            self.assertEqual(tuple(x.stamp for x in ordered), min(orders))
            for i, node in enumerate(ordered):
                ranks = {p.index(node.stamp) for p in orders}
                self.assertEqual((before[i].bit_count(), 4-after[i].bit_count(), node.ambiguous),
                                 (min(ranks), max(ranks), len(ranks)>1))
