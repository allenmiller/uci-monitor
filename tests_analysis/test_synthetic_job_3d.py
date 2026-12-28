"""Qualification of private completion and failure paths on generated input only."""

import json
import os
from pathlib import Path
import signal
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tests_analysis import synthetic_job_3d as job
from tests_analysis.reference_docsis_3d import reference
from tests_analysis.test_batch_health import DAY, sample


class PrivateEvidence(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.directory = self.root / "job"
        self.status = self.directory / "status.json"
        self.output = self.directory / "measurements.json"
        launch = subprocess.Popen

        def guarded(*args, **kwargs):
            self.assertTrue(kwargs["start_new_session"])
            worker = launch(*args, **kwargs)
            self.addCleanup(self.emergency_cleanup, worker)
            return worker

        self.enterContext(patch.object(job.subprocess, "Popen", guarded))

    @staticmethod
    def emergency_cleanup(worker):
        if worker.returncode is None:
            try:
                os.killpg(worker.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            finally:
                worker.wait(timeout=2)
        worker.stdout.close()

    def measurements(self):
        return dict(worker_rss=1, reserved_and_visible=2, elapsed_ms=3,
                    population=[3, 4, 1, 2, 6], calls=[3, 13, 10, 3, 4], timings=[1]*8,
                    allocated=[4096]*2, rechecks=4, spool=597, input_sha256=job.FIXTURE_DIGEST)

    def incomplete(self):
        self.assertIs(json.loads(self.status.read_bytes())["complete"], False)
        self.assertFalse(any(path.is_dir() for path in self.directory.iterdir()))

    def test_supervised_comparison_and_evidence_tampering(self):
        digest = job.run_synthetic(self.directory)
        job.check_evidence(self.directory, digest)
        self.assertEqual(self.directory.stat().st_mode & 0o777, 0o700)
        for path in self.directory.iterdir():
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            for forbidden in ("PRIVATE_SYNTHETIC_3D", "02:00:00:00:00:01", "1735689601", str(self.root)):
                self.assertNotIn(forbidden, path.read_text())
        results = json.loads(self.output.read_bytes())
        self.assertEqual(results["population"], [3, 4, 1, 2, 6])
        self.assertEqual(results["calls"], [3, 13, 10, 3, 4])
        with self.assertRaisesRegex(job.Incomplete, "manifest digest"):
            job.check_evidence(self.directory, "0"*64)
        data = self.output.read_bytes()
        self.output.write_bytes(b"!" + data[1:])
        with self.assertRaisesRegex(job.Incomplete, "measurement digest"):
            job.check_evidence(self.directory, digest)

    def test_admission_before_launch_and_no_reuse(self):
        with patch.object(job, "_supervised", side_effect=AssertionError):
            for policy in (job.Limits(rss=True), job.Limits(wall_ms=0), job.Limits(scratch=1),
                           job.Limits(floor=1), job.Limits(rss=513*job.MIB)):
                with self.assertRaises(job.Incomplete):
                    job.run_synthetic(self.directory, policy)
                self.assertFalse(self.directory.exists())
            with patch.object(job.shutil, "disk_usage") as usage:
                usage.return_value.free = 0
                with self.assertRaisesRegex(job.Incomplete, "reserve"):
                    job.run_synthetic(self.directory)
            self.directory.mkdir()
            with self.assertRaises(FileExistsError):
                job.run_synthetic(self.directory)

    def test_prepared_line_limits_before_keyed_collapse(self):
        name = f"inform-{DAY}.jsonl"
        for log, count in (("a\n"*129, 1), ("x"*131073, 1), ("a\n"*128, 65)):
            with self.assertRaisesRegex(ValueError, "reference input rejected"):
                reference({name: sample(1, seq=1, ev_log_docsis=log)*count})

    def test_wall_interruption_prevents_completion(self):
        with self.assertRaisesRegex(job.Incomplete, "wall threshold"):
            job.run_synthetic(self.directory, job.Limits(wall_ms=1))
        self.incomplete()

    def test_rss_stop_prevents_completion(self):
        with self.assertRaisesRegex(job.Incomplete, "rss threshold"):
            job.run_synthetic(self.directory, job.Limits(rss=1024))
        self.incomplete()

    def test_keyboard_interrupt_reaps_real_worker(self):
        processes = []
        def interrupt(worker, *_):
            processes.append(worker)
            raise KeyboardInterrupt

        with patch.object(job, "_monitor", interrupt), self.assertRaises(KeyboardInterrupt):
            job.run_synthetic(self.directory)
        self.assertIsNotNone(processes[0].returncode)
        self.incomplete()

    def test_cleanup_failure_cannot_publish(self):
        cleanup = TemporaryDirectory.cleanup

        def fail(obj):
            cleanup(obj)
            raise OSError("simulated cleanup failure")

        with patch.object(job, "_supervised", return_value={}), patch.object(TemporaryDirectory, "cleanup", fail):
            with self.assertRaisesRegex(OSError, "cleanup failure"):
                job.run_synthetic(self.directory)
        self.incomplete()

    def test_exit_uncertainty_blocks_an_otherwise_successful_job(self):
        confirm = job._confirm_exit

        def uncertain(group):
            confirm(group)
            raise RuntimeError("injected exit uncertainty")

        with patch.object(job, "_confirm_exit", uncertain), self.assertRaisesRegex(RuntimeError, "exit uncertainty"):
            job.run_synthetic(self.directory)
        self.incomplete()
        self.assertFalse(self.output.exists())

    def test_reject_extra_or_type_corrupt_evidence(self):
        for index, field in enumerate(({"data": "PRIVATE_MARKER"}, {"population": [3, 4, True, 2, 6]})):
            metrics = self.measurements()
            metrics.update(field)
            directory = self.root / str(index)
            with patch.object(job, "_supervised", return_value=metrics), self.assertRaises(job.Incomplete):
                job.run_synthetic(directory)
            self.assertEqual([p.name for p in directory.iterdir()], ["status.json"])

    def test_status_install_failure_leaves_incomplete_status(self):
        with patch.object(job, "_supervised", return_value=self.measurements()), \
                patch.object(job.os, "replace", side_effect=OSError), self.assertRaises(OSError):
            job.run_synthetic(self.directory)
        self.incomplete()

    def test_pending_readback_failure_prevents_replacement(self):
        write = job._write

        def corrupt(path, data):
            write(path, data)
            if path.name == "pending":
                path.write_bytes(b"!" + data[1:])

        with patch.object(job, "_supervised", return_value=self.measurements()), \
                patch.object(job, "_write", corrupt), patch.object(job.os, "replace") as install, \
                self.assertRaisesRegex(job.Incomplete, "manifest digest"):
            job.run_synthetic(self.directory)
        install.assert_not_called()
        self.incomplete()

    def test_published_status_without_observed_return_has_no_receipt(self):
        install = os.replace

        def interrupt(source, destination):
            install(source, destination)
            raise KeyboardInterrupt

        receipt = None
        with patch.object(job, "_supervised", return_value=self.measurements()), \
                patch.object(job.os, "replace", interrupt), self.assertRaises(KeyboardInterrupt):
            receipt = job.run_synthetic(self.directory)
        self.assertIs(json.loads(self.status.read_bytes())["complete"], True)
        self.assertIsNone(receipt)
        with self.assertRaisesRegex(job.Incomplete, "manifest digest"):
            job.check_evidence(self.directory, receipt)

    def test_reader_rejects_failed_verification_after_terminal_replacement(self):
        installed = False
        install = os.replace
        read = job._private_bytes

        def replace(source, destination):
            nonlocal installed
            install(source, destination)
            installed = True

        def read_before_install(path):
            self.assertFalse(installed, "unexpected post-publication writer read")
            return read(path)

        with patch.object(job, "_supervised", return_value=self.measurements()), \
                patch.object(job.os, "replace", replace), patch.object(job, "_private_bytes", read_before_install):
            receipt = job.run_synthetic(self.directory)
        self.assertTrue(installed)
        self.assertIs(json.loads(self.status.read_bytes())["complete"], True)
        self.output.write_bytes(b"!" + self.output.read_bytes()[1:])
        with self.assertRaisesRegex(job.Incomplete, "measurement digest"):
            job.check_evidence(self.directory, receipt)
