"""Generated inputs only. Check separate admission, full comparison and receipt readback."""

from copy import deepcopy
from hashlib import sha256
import itertools
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from tests_analysis import multi_3d as multi
from tests_analysis.measure_multi_3d import emit, fixture
from tests_analysis.reference_replay_3d import _order, Node, replay


class Multi(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.packet = self.root / "input"
        self.plan = self.root / "plan"
        self.files, self.prior, self.p = fixture(6)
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
                                  stdin=stream, capture_output=True, timeout=90)

    def test_end_to_end(self):
        self.assertEqual(self.invoke("preflight").returncode, 0)
        r = self.invoke("run")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn(b"timeout generated", r.stdout)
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

    def test_packet_and_pin(self):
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
        self.stage()
        result = self.invoke("run")
        self.assertEqual((result.returncode, result.stdout, result.stderr), (1, b"", b"Multi-archive incomplete\n"))

    def test_reject_wrong_parameters_and_unbound_control(self):
        self.prior["parameters"]["reference"].pop()
        self.stage()
        self.assertNotEqual(self.invoke("preflight").returncode, 0)
        self.p["control"]["bytes"] = multi.CONTROL_BYTES + 1
        self.pin()
        with self.assertRaises(multi.job.Incomplete):
            multi._plan(self.plan)
        self.p["analysis_sha256"] = "0"*64
        self.pin()
        with self.assertRaises(multi.job.Incomplete):
            multi._plan(self.plan)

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
