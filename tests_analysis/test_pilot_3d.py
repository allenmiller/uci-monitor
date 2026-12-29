"""Generated prefix only. Exercise the same file descriptors and wrapper as the pilot."""

from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tests_analysis import pilot_3d as pilot
from tests_analysis.test_docsis_reconciliation import DAY, row


class Pilot(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.source = self.root / f"inform-{DAY}.jsonl"
        self.path = self.root / "plan"
        self.raw = b"".join(row(i, "AA", seq=i+1) for i in range(128))
        self.stage(self.raw)

    def stage(self, data):
        self.source.unlink(missing_ok=True)
        self.source.write_bytes(data)
        self.source.chmod(0o400)
        self.plan = dict(pilot._identity(self.source.stat()), name=self.source.name,
                         parent_sha256=sha256(data + b"more").hexdigest(), start=0,
                         records=128, sha256=sha256(data).hexdigest(), zone="UTC", capacity=20)
        self.path.write_bytes(pilot.job._encoded(self.plan))
        self.path.chmod(0o600)

    def invoke(self, *args):
        with self.source.open("rb") as f:
            return subprocess.run([sys.executable, "-B", "-W", "error::UserWarning", "-m",
                                   "tests_analysis.pilot_3d", args[0], str(self.path), *args[1:]],
                                  stdin=f, capture_output=True, timeout=60)

    def test_complete_and_private_receipt(self):
        check = self.invoke("preflight")
        self.assertEqual((check.returncode, check.stdout, check.stderr), (0, b"", b""))
        done = self.invoke("run")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertRegex(done.stderr, rb"^[a-f0-9]{64}\n$")
        for token in (b"private-message", b"02:00:", b"17356896", self.source.name.encode(),
                      str(self.root).encode(), b"ev_log_docsis"):
            self.assertNotIn(token, done.stdout)
        status, data = map(json.loads, done.stdout.splitlines())
        self.assertEqual(status["execution"]["plan_sha256"], sha256(self.path.read_bytes()).hexdigest())
        self.assertEqual(data["calls"][0], 128)
        self.assertEqual(data["population"][:4], [128, 256, 1, 2])
        receipt = done.stderr.decode().strip()
        pilot.check_evidence(done.stdout, receipt, self.plan)
        result = self.root / "result"
        received = self.root / "receipt"
        pilot.job._write(result, done.stdout)
        pilot.job._write(received, done.stderr)
        self.assertEqual(self.invoke("check", result, received).returncode, 0)
        for packet, digest, plan in ((done.stdout, "", self.plan),
                                     (done.stdout, "0"*64, self.plan),
                                     (done.stdout, receipt, dict(self.plan, capacity=5)),
                                     (b"!" + done.stdout[1:], receipt, self.plan),
                                     (done.stdout[:-2] + b"!\n", receipt, self.plan)):
            with self.assertRaises(pilot.job.Incomplete):
                pilot.check_evidence(packet, digest, plan)

    def test_bounds_and_complete_lines(self):
        for data in (self.raw.split(b"\n", 1)[1], self.raw + row(129, "A"), self.raw[:-1],
                     self.raw + b"tail", b"\n" + self.raw.split(b"\n", 1)[1],
                     b"x" * (4 * 1024**2) + self.raw, b"x" * pilot.MAX_BYTES + self.raw):
            self.stage(data)
            with self.source.open("rb") as f, self.assertRaises(pilot.job.Incomplete):
                pilot._read(pilot._plan(self.path), f.fileno())

    def test_wrong_identity_and_permissions(self):
        with self.source.open("rb") as f:
            for field in ("device", "inode", "bytes", "ctime_ns", "mtime_ns", "sha256"):
                with self.assertRaises(pilot.job.Incomplete):
                    pilot._read(dict(self.plan, **{field: 0}), f.fileno())
            self.source.chmod(0o600)
            with self.assertRaises(pilot.job.Incomplete):
                pilot._read(dict(self.plan, **pilot._identity(self.source.stat())), f.fileno())
        self.stage(self.raw)
        os.link(self.source, self.root/"link")
        with self.source.open("rb") as f, self.assertRaises(pilot.job.Incomplete):
            pilot._read(dict(self.plan, **pilot._identity(self.source.stat())), f.fileno())

    def test_invalid_plan(self):
        for change in (dict(name=self.source.name+".gz"), dict(name="../"+self.source.name),
                       dict(records=127), dict(start=True), dict(bytes=pilot.MAX_BYTES+1),
                       dict(parent_sha256=""), dict(zone="unknown"), dict(capacity=False),
                       dict(sources=2)):
            self.path.write_bytes(pilot.job._encoded(dict(self.plan, **change)))
            with self.assertRaises((ValueError, pilot.job.Incomplete)):
                pilot._plan(self.path)
        alias = self.root / "alias"
        alias.symlink_to(self.path)
        with self.assertRaises(pilot.job.Incomplete):
            pilot._plan(alias)

    def test_malformed_stops_without_echo(self):
        self.stage(b"PRIVATE_SENTINEL\n" + self.raw.split(b"\n", 1)[1])
        for mode in ("preflight", "run"):
            result = self.invoke(mode)
            self.assertEqual((result.returncode, result.stdout, result.stderr), (1, b"", b"Pilot incomplete\n"))

    def test_reference_rejects_shared_error_and_calls_once(self):
        from tests_analysis import verify_3d as compare
        order = []
        reference = compare.reference
        run = compare._instrumented

        def expected(*args, **kwargs):
            order.append("reference")
            return reference(*args, **kwargs)

        def corrupt(paths, options, integrated, ref):
            order.append("integrated" if integrated else "ordinary")
            result, metrics = run(paths, options, integrated, ref)
            health = result[0] if integrated else result
            health["observations"]["docsis"]["sightings"][0]["ordinal"] = False
            return result, metrics

        with patch.object(pilot, "_read", return_value=self.raw), \
                patch.object(compare, "reference", expected), patch.object(compare, "_instrumented", corrupt):
            with self.assertRaisesRegex(compare.Mismatch, "^sightings$"):
                pilot._measure(self.plan)
        self.assertEqual(order, ["reference", "ordinary", "integrated"])

    def test_exact_byte_ceiling_and_digest(self):
        head, tail = self.raw.split(b"\n", 1)
        padding = b" " * ((pilot.MAX_BYTES - len(self.raw)) // 2)
        data = head + padding + b"\n" + tail
        data = data[:-1] + b" " * (pilot.MAX_BYTES - len(data)) + b"\n"
        self.stage(data)
        with self.source.open("rb") as f:
            self.assertEqual(len(pilot._read(self.plan, f.fileno())), pilot.MAX_BYTES)
            with self.assertRaises(pilot.job.Incomplete):
                pilot._read(dict(self.plan, sha256="a"*64), f.fileno())

    def test_postflight_substitution_and_invalid_metrics(self):
        with patch.object(pilot, "_read", side_effect=[self.raw, pilot.job.Incomplete()]), \
                patch.object(pilot.job, "_supervised", return_value={}), \
                patch.object(pilot.job.os, "replace") as publish:
            with self.assertRaises(pilot.job.Incomplete):
                pilot._run(self.path, self.plan)
            publish.assert_not_called()
        metrics = dict(population=[128, 256, 1, 2, 256], calls=[128, 1, 1, 128, 1],
                       rechecks=1, timings=[0]*8, allocated=[0, 0], spool=len(self.raw),
                       input_sha256=self.plan["sha256"])
        for change in (dict(spool=0), dict(calls=[0]*5), dict(input_sha256="0"*64),
                       dict(raw="PRIVATE"), dict(rechecks=True), dict(population=[129]*5)):
            with self.assertRaises(pilot.job.Incomplete):
                pilot._validate(dict(metrics, **change), self.plan)
