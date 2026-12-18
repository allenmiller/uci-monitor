"""Synthetic capacity snapshots. No filesystem inspection."""

from contextlib import ExitStack
from dataclasses import FrozenInstanceError, fields, replace
from pathlib import Path
import unittest
from unittest.mock import patch

from uci_monitor.deployment import Check, DeploymentPolicy, Readiness, Reason, Report, Retry
from uci_monitor.storage_capacity import (
    CapacityEvidence, CapacityMeasurement, evaluate_storage_capacity,
)
from uci_monitor.storage_identity import Acquisition, StorageIdentityEvidence, UUIDEvidence


ARCHIVE = Path("/example/PRIVATE")
UUID = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
POLICY = DeploymentPolicy(ARCHIVE, ARCHIVE, "ext4", UUID,
                          minimum_available_bytes=536870912, minimum_available_inodes=1024)
ROOT = "10 1 8:1 / / rw - ext4 root rw\n"
DATA = "20 10 8:2 / /example/PRIVATE rw - ext4 fixture rw\n"
STORAGE = StorageIdentityEvidence(Acquisition.COMPLETE, ARCHIVE, ROOT + DATA, 20,
                                  UUIDEvidence((8, 2), UUID))
ROOT_ONLY = StorageIdentityEvidence(Acquisition.COMPLETE, ARCHIVE, ROOT, 10,
                                    UUIDEvidence((8, 1), UUID))
SAMPLE = CapacityMeasurement(4096, 200000, 150000, 131072, 4096, 2048, 1024)
EVIDENCE = CapacityEvidence(Acquisition.COMPLETE, ARCHIVE, True, 20, (8, 2), SAMPLE)


class CapacityTests(unittest.TestCase):
    def evaluate(self, measurement=SAMPLE, policy=POLICY, storage=STORAGE, **changes):
        evidence = replace(EVIDENCE, measurement=measurement, **changes)
        return evaluate_storage_capacity(policy, storage, evidence)

    def expect(self, report, *reasons, state=Readiness.BLOCKED, retry=Retry.AUTOMATIC):
        self.assertEqual(report, Report(tuple(Check(r, state, retry) for r in reasons)))

    def ready(self, report):
        self.expect(report, Reason.CAPACITY_VALID, state=Readiness.READY, retry=Retry.NONE)

    def invalid(self, **values):
        self.expect(self.evaluate(replace(SAMPLE, **values)), Reason.CAPACITY_EVIDENCE_INVALID,
                    state=Readiness.UNKNOWN, retry=Retry.OPERATOR)

    def test_dedicated_exact_allocation_boundary(self):
        self.ready(self.evaluate())

    def test_root_backed(self):
        self.ready(self.evaluate(policy=replace(POLICY, mountpoint=Path("/")),
                                 storage=ROOT_ONLY, mount_id=10, device=(8, 1)))

    def test_fragment_arithmetic(self):
        self.assertEqual(SAMPLE.total_bytes, 819200000)
        self.assertEqual(SAMPLE.free_bytes, 614400000)
        self.assertEqual(SAMPLE.available_bytes, 536870912)

    def test_one_fragment_below(self):
        self.expect(self.evaluate(replace(SAMPLE, available_blocks=131071)),
                    Reason.CAPACITY_BYTES_LOW)

    def test_one_fragment_above(self):
        self.ready(self.evaluate(replace(SAMPLE, available_blocks=131073)))

    def test_single_byte_boundaries(self):
        policy = replace(POLICY, minimum_available_bytes=131072)
        for delta in (-1, 0, 1):
            result = self.evaluate(replace(SAMPLE, fragment_size=1,
                                           available_blocks=131072 + delta), policy)
            if delta < 0:
                self.expect(result, Reason.CAPACITY_BYTES_LOW)
            else:
                self.ready(result)

    def test_unaligned_threshold(self):
        self.expect(self.evaluate(policy=replace(POLICY, minimum_available_bytes=536870913)),
                    Reason.CAPACITY_BYTES_LOW)

    def test_large_integer_precision(self):
        blocks = 2**54 + 1
        m = replace(SAMPLE, total_blocks=blocks, free_blocks=blocks, available_blocks=blocks)
        self.assertEqual(m.available_bytes, 2**66 + 4096)
        self.ready(self.evaluate(m, replace(POLICY, minimum_available_bytes=m.available_bytes)))
        self.expect(self.evaluate(m, replace(POLICY, minimum_available_bytes=m.available_bytes + 1)),
                    Reason.CAPACITY_BYTES_LOW)

    def test_reserved_blocks_unavailable(self):
        self.expect(self.evaluate(replace(SAMPLE, available_blocks=0)), Reason.CAPACITY_BYTES_LOW)

    def test_zero_free_blocks(self):
        self.expect(self.evaluate(replace(SAMPLE, free_blocks=0, available_blocks=0)),
                    Reason.CAPACITY_BYTES_LOW)

    def test_one_inode_below_despite_free_inodes(self):
        self.expect(self.evaluate(replace(SAMPLE, available_inodes=1023)),
                    Reason.CAPACITY_INODES_LOW)

    def test_one_inode_above(self):
        self.ready(self.evaluate(replace(SAMPLE, available_inodes=1025)))

    def test_inode_exhaustion(self):
        self.expect(self.evaluate(replace(SAMPLE, free_inodes=0, available_inodes=0)),
                    Reason.CAPACITY_INODES_LOW)

    def test_both_exhausted(self):
        self.expect(self.evaluate(replace(SAMPLE, available_blocks=0, available_inodes=0)),
                    Reason.CAPACITY_BYTES_LOW, Reason.CAPACITY_INODES_LOW)

    def test_shortage_and_administrative_violation(self):
        owner = Check(Reason.ARCHIVE_OWNER_MISMATCH, Readiness.BLOCKED, Retry.OPERATOR)
        low = self.evaluate(replace(SAMPLE, available_blocks=0))
        combined = Report((*low.checks, owner))
        self.assertEqual(combined, Report((owner, *low.checks)))
        self.assertEqual(combined.retry, Retry.OPERATOR)
        self.assertEqual(len(combined.checks), 2)

    def test_capacity_can_recover_and_drop_again(self):
        low = replace(SAMPLE, available_blocks=10)
        self.expect(self.evaluate(low), Reason.CAPACITY_BYTES_LOW)
        self.ready(self.evaluate())
        self.expect(self.evaluate(low), Reason.CAPACITY_BYTES_LOW)

    def test_zero_fragment_size(self):
        self.invalid(fragment_size=0)

    def test_zero_total_blocks(self):
        self.invalid(total_blocks=0, free_blocks=0, available_blocks=0)

    def test_zero_total_inodes(self):
        self.invalid(total_inodes=0, free_inodes=0, available_inodes=0)

    def test_negative_counters(self):
        for field in fields(SAMPLE):
            with self.subTest(field=field.name):
                self.invalid(**{field.name: -1})

    def test_counter_type_contract(self):
        for field in fields(SAMPLE):
            for value in (True, 1.5, "PRIVATE", None, []):
                with self.assertRaisesRegex(ValueError, "^Expected integer capacity counters$"):
                    replace(SAMPLE, **{field.name: value})

    def test_block_inconsistency(self):
        self.invalid(free_blocks=200001)
        self.invalid(available_blocks=150001)

    def test_inode_inconsistency(self):
        self.invalid(free_inodes=4097)
        self.invalid(available_inodes=2049)

    def test_evidence_type_contract(self):
        for key, value in (("consistent", 1), ("device", [8, 2]), ("device", (8,)),
                           ("device", (8, -1)), ("device", (True, 1)), ("mount_id", False),
                           ("mount_id", 0), ("measurement", {}), ("acquisition", "COMPLETE"),
                           ("archive_directory", "PRIVATE")):
            with self.assertRaisesRegex(ValueError, "^Invalid capacity evidence$"):
                replace(EVIDENCE, **{key: value})

    def test_immutable(self):
        for obj, key in ((EVIDENCE, "device"), (SAMPLE, "available_blocks")):
            with self.assertRaises(FrozenInstanceError):
                setattr(obj, key, None)

    def test_unavailable_or_partial_even_with_counters(self):
        for status in (Acquisition.INCOMPLETE, Acquisition.UNAVAILABLE):
            self.expect(self.evaluate(acquisition=status), Reason.EVIDENCE_UNAVAILABLE,
                        state=Readiness.UNKNOWN)

    def test_missing_measurement(self):
        self.expect(self.evaluate(None), Reason.EVIDENCE_UNAVAILABLE, state=Readiness.UNKNOWN)

    def test_missing_association(self):
        for key in ("mount_id", "device"):
            self.expect(self.evaluate(**{key: None}), Reason.EVIDENCE_UNAVAILABLE,
                        state=Readiness.UNKNOWN)

    def test_wrong_path(self):
        self.expect(self.evaluate(archive_directory=Path("/other")), Reason.EVIDENCE_INCONSISTENT,
                    state=Readiness.UNKNOWN)

    def test_mount_replaced(self):
        self.expect(self.evaluate(mount_id=21), Reason.EVIDENCE_INCONSISTENT,
                    state=Readiness.UNKNOWN)

    def test_device_conflict_precedes_measurement_validation(self):
        self.expect(self.evaluate(replace(SAMPLE, free_blocks=-1), device=(8, 1)),
                    Reason.EVIDENCE_INCONSISTENT, state=Readiness.UNKNOWN)

    def test_transient_acquisition_inconsistency(self):
        self.expect(self.evaluate(replace(SAMPLE, available_blocks=-1), consistent=False),
                    Reason.EVIDENCE_INCONSISTENT, state=Readiness.UNKNOWN)

    def test_absent_ssd_and_return(self):
        self.expect(self.evaluate(storage=ROOT_ONLY, mount_id=10, device=(8, 1)),
                    Reason.MOUNT_ABSENT)
        self.ready(self.evaluate())

    def test_wrong_filesystem_suppresses_shortage(self):
        other = replace(STORAGE, uuid=UUIDEvidence((8, 2), "1" * 8 + UUID[8:]))
        self.expect(self.evaluate(replace(SAMPLE, available_blocks=0), storage=other),
                    Reason.UUID_MISMATCH, retry=Retry.OPERATOR)

    def test_unverified_filesystem(self):
        self.expect(self.evaluate(storage=replace(STORAGE, uuid=None)),
                    Reason.UUID_UNAVAILABLE, state=Readiness.UNKNOWN)

    def test_ambiguous_mount(self):
        storage = replace(STORAGE, mountinfo=ROOT + DATA + DATA.replace("20 ", "21 "))
        self.expect(self.evaluate(storage=storage), Reason.MOUNT_AMBIGUOUS,
                    state=Readiness.UNKNOWN)

    def test_sanitized_diagnostics(self):
        report = self.evaluate(replace(SAMPLE, available_blocks=1))
        self.assertEqual(report.checks[0].diagnostic, "capacity_bytes_low: blocked, retry=automatic")
        for value in ("PRIVATE", UUID, "131072", "536870912"):
            self.assertNotIn(value, repr((report, EVIDENCE, SAMPLE)))

    def test_no_external_operations(self):
        with ExitStack() as stack:
            for target in ("builtins.open", "os.open", "os.stat", "os.statvfs", "os.fstatvfs",
                           "pathlib.Path.open", "subprocess.Popen", "socket.socket"):
                stack.enter_context(patch(target, side_effect=AssertionError(target)))
            self.ready(self.evaluate())
            self.expect(self.evaluate(replace(SAMPLE, available_inodes=0)),
                        Reason.CAPACITY_INODES_LOW)
