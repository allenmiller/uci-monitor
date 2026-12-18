"""Integrated synthetic snapshots and standalone report compatibility."""

from contextlib import ExitStack
from dataclasses import FrozenInstanceError, replace
from pathlib import Path
import stat
import unittest
from unittest.mock import patch

from uci_monitor.deployment import Check, DeploymentPolicy, Readiness, Reason, Report, Retry
from uci_monitor.directory_safety import (
    Access, ComponentStatus, DirectoryAccess, DirectoryComponent, DirectoryMetadata,
    DirectorySafetyEvidence, ServiceIdentity, evaluate_directory_safety,
)
from uci_monitor.storage_capacity import (
    CapacityEvidence, CapacityMeasurement, evaluate_storage_capacity,
)
from uci_monitor.storage_identity import (
    Acquisition, StorageIdentityEvidence, UUIDEvidence, evaluate_storage_identity,
)
from uci_monitor.storage_readiness import StorageEvidence, evaluate_storage_readiness


PATH = Path("/PRIVATE/archive")
UUID = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
POLICY = DeploymentPolicy(PATH, PATH, "ext4", UUID, 4096, 10)
SERVICE = ServiceIdentity(1234, 1235, ())
ROOT = "1 1 8:1 / / rw - ext4 root rw\n"
TABLE = ROOT + "2 1 8:2 / /PRIVATE/archive rw - ext4 data rw\n"
SSD = StorageIdentityEvidence(Acquisition.COMPLETE, PATH, TABLE, 2, UUIDEvidence((8, 2), UUID))
ABSENT = replace(SSD, mountinfo=ROOT, effective_mount_id=1, uuid=UUIDEvidence((8, 1), UUID))
SAFE = DirectoryAccess(write=Access.ADMIN_DENIED, search=Access.ALLOWED)
FULL = DirectoryAccess(Access.ALLOWED, Access.ALLOWED, Access.ALLOWED)


def component(path, inode, mount=1, owner=0, group=0, access=SAFE):
    meta = DirectoryMetadata(stat.S_IFDIR | 0o700, owner, group, (8, mount), inode, mount)
    return DirectoryComponent(path, ComponentStatus.PRESENT, meta, access)


CHAIN = (component(Path("/"), 1), component(PATH.parent, 2),
         component(PATH, 3, 2, SERVICE.uid, SERVICE.gid, FULL))
DIRECTORY = DirectorySafetyEvidence(Acquisition.COMPLETE, PATH, SERVICE, True, CHAIN)
FALLBACK = replace(DIRECTORY, components=CHAIN[:2] + (component(PATH, 3),))
SAMPLE = CapacityMeasurement(4096, 20, 10, 1, 20, 10, 10)
CAPACITY = CapacityEvidence(Acquisition.COMPLETE, PATH, True, 2, (8, 2), SAMPLE)
LOW = replace(CAPACITY, measurement=replace(SAMPLE, available_blocks=0, available_inodes=0))
BUNDLE = StorageEvidence(SSD, DIRECTORY, CAPACITY, True)


def metadata(index=-1, directory=DIRECTORY, **changes):
    chain = list(directory.components)
    item = chain[index]
    chain[index] = replace(item, metadata=replace(item.metadata, **changes))
    return replace(directory, components=tuple(chain))


def ready(reason):
    return Check(reason, Readiness.READY, Retry.NONE)


def blocked(reason, retry=Retry.OPERATOR):
    return Check(reason, Readiness.BLOCKED, retry)


def unknown(reason):
    return Check(reason, Readiness.UNKNOWN, Retry.AUTOMATIC)


ID = ready(Reason.STORAGE_IDENTITY_VALID)
DIR = ready(Reason.DIRECTORY_SAFETY_VALID)
CAP = ready(Reason.CAPACITY_VALID)
RACE = unknown(Reason.EVIDENCE_INCONSISTENT)
UNAVAILABLE = unknown(Reason.EVIDENCE_UNAVAILABLE)
MISSING = blocked(Reason.MOUNT_ABSENT, Retry.AUTOMATIC)
SHORT = (blocked(Reason.CAPACITY_BYTES_LOW, Retry.AUTOMATIC),
         blocked(Reason.CAPACITY_INODES_LOW, Retry.AUTOMATIC))


class StorageReadinessTests(unittest.TestCase):
    def evaluate(self, policy=POLICY, expected=SERVICE, **changes):
        return evaluate_storage_readiness(policy, expected, replace(BUNDLE, **changes))

    def assert_report(self, result, *checks):
        expected = Report(checks)
        self.assertEqual(result.checks, expected.checks)
        self.assertEqual((result.readiness, result.retry), (expected.readiness, expected.retry))

    def test_dedicated(self):
        self.assert_report(self.evaluate(), ID, DIR, CAP)

    def test_root_backed(self):
        result = self.evaluate(policy=replace(POLICY, mountpoint=Path("/")), identity=ABSENT,
                               directory=metadata(mount_id=1, device=(8, 1)),
                               capacity=replace(CAPACITY, mount_id=1, device=(8, 1)))
        self.assert_report(result, ID, DIR, CAP)

    def test_single_authoritative_identity_call(self):
        for storage, consistent in ((SSD, True), (ABSENT, True), (SSD, False)):
            with ExitStack() as stack:
                for module in ("directory_safety", "storage_capacity"):
                    stack.enter_context(patch(f"uci_monitor.{module}.evaluate_storage_identity",
                                              side_effect=AssertionError("duplicate evaluation")))
                observe = stack.enter_context(patch(
                    "uci_monitor.storage_readiness.evaluate_storage_identity",
                    wraps=evaluate_storage_identity))
                self.evaluate(identity=storage, consistent=consistent)
                observe.assert_called_once_with(POLICY, storage)

    def test_independent_failures_and_retry_precedence(self):
        report = self.evaluate(directory=metadata(uid=0), capacity=LOW)
        self.assert_report(report, ID, blocked(Reason.ARCHIVE_OWNER_MISMATCH), *SHORT)
        self.assertEqual((report.readiness, report.retry), (Readiness.BLOCKED, Retry.OPERATOR))

    def test_independent_duplicate_codes(self):
        result = self.evaluate(directory=replace(DIRECTORY, acquisition=Acquisition.UNAVAILABLE),
                               capacity=replace(CAPACITY, measurement=None))
        self.assert_report(result, ID, UNAVAILABLE, UNAVAILABLE)

    def test_failed_identity_has_no_duplicate_or_dependent_results(self):
        wrong = replace(SSD, mountinfo=TABLE.replace("ext4 data", "xfs data"), uuid=None)
        self.assert_report(self.evaluate(identity=wrong, directory=metadata(uid=0), capacity=LOW),
                           blocked(Reason.FILESYSTEM_TYPE_MISMATCH), unknown(Reason.UUID_UNAVAILABLE))

    def test_unverified_mount_preserves_independent_ancestor(self):
        result = self.evaluate(identity=replace(SSD, uuid=None), directory=metadata(1, uid=7))
        self.assert_report(result, unknown(Reason.UUID_UNAVAILABLE),
                           blocked(Reason.ANCESTOR_OWNER_INVALID))

    def test_unavailable_identity(self):
        self.assert_report(self.evaluate(identity=replace(SSD, acquisition=Acquisition.UNAVAILABLE)),
                           UNAVAILABLE)

    def test_capacity_only_inconsistent(self):
        self.assert_report(self.evaluate(capacity=replace(LOW, consistent=False)), ID, DIR, RACE)

    def test_directory_only_incomplete(self):
        partial = replace(DIRECTORY, acquisition=Acquisition.INCOMPLETE)
        self.assert_report(self.evaluate(directory=partial), ID, UNAVAILABLE, CAP)

    def test_capacity_conflict_suppresses_shortages(self):
        for changes in (dict(mount_id=1), dict(device=(8, 1)), dict(archive_directory=Path("/"))):
            self.assert_report(self.evaluate(capacity=replace(LOW, **changes)), ID, DIR, RACE)

    def test_disputed_directory_metadata_with_independent_capacity(self):
        for changes in (dict(mount_id=1), dict(device=(8, 1))):
            self.assert_report(self.evaluate(directory=metadata(uid=0, **changes), capacity=LOW),
                               ID, RACE, *SHORT)

    def test_two_distinct_association_conflicts(self):
        self.assert_report(self.evaluate(directory=replace(DIRECTORY, archive_directory=Path("/")),
                                         capacity=replace(LOW, mount_id=1)), ID, RACE, RACE)

    def test_protected_fallback_and_return(self):
        self.assert_report(self.evaluate(identity=ABSENT, directory=FALLBACK, capacity=LOW), MISSING)
        self.assert_report(self.evaluate(), ID, DIR, CAP)

    def test_unsafe_fallback(self):
        unsafe = metadata(directory=FALLBACK, uid=7, mode=stat.S_IFDIR | 0o777)
        self.assert_report(self.evaluate(identity=ABSENT, directory=unsafe), MISSING,
                           blocked(Reason.FALLBACK_OWNER_INVALID), blocked(Reason.FALLBACK_WRITABLE))

    def test_missing_or_inaccessible_fallback(self):
        for status, issue in ((ComponentStatus.MISSING, blocked(Reason.DIRECTORY_MISSING)),
                              (ComponentStatus.INACCESSIBLE, UNAVAILABLE)):
            obs = replace(DIRECTORY, components=CHAIN[:2] + (DirectoryComponent(PATH, status),))
            self.assert_report(self.evaluate(identity=ABSENT, directory=obs), MISSING, issue)

    def test_disputed_fallback(self):
        self.assert_report(self.evaluate(identity=ABSENT, directory=metadata(uid=7)), MISSING, RACE)

    def test_inconsistent_complete_bundle_withholds_all_successes(self):
        self.assert_report(self.evaluate(consistent=False), RACE)

    def test_stale_complete_chain_and_shortage(self):
        stale = metadata(1, uid=9, directory=metadata(uid=9))
        self.assert_report(self.evaluate(consistent=False, directory=stale, capacity=LOW), RACE)

    def test_stale_identity_and_fallback_not_interpreted(self):
        self.assert_report(self.evaluate(consistent=False, identity=ABSENT, directory=FALLBACK),
                           RACE)

    def test_revalidated_prefix_before_disputed_leaf(self):
        directory = metadata(1, uid=9, directory=metadata(mount_id=1, uid=7))
        self.assert_report(self.evaluate(consistent=False, revalidated_ancestors=2,
                                         directory=directory, capacity=LOW),
                           RACE, blocked(Reason.ANCESTOR_OWNER_INVALID))

    def test_prefix_stops_before_stale_ancestor(self):
        self.assert_report(self.evaluate(consistent=False, revalidated_ancestors=1,
                                         directory=metadata(1, uid=9)), RACE)

    def test_revalidated_access_violation(self):
        obs = replace(DIRECTORY, acquisition=Acquisition.INCOMPLETE,
                      components=(CHAIN[0], replace(CHAIN[1], access=FULL)))
        self.assert_report(self.evaluate(consistent=False, revalidated_ancestors=2, directory=obs),
                           RACE, blocked(Reason.ANCESTOR_WRITABLE))

    def test_rejected_prefix_stops_descendant_interpretation(self):
        obs = metadata(0, mode=stat.S_IFLNK | 0o777, directory=metadata(1, uid=7))
        self.assert_report(self.evaluate(consistent=False, revalidated_ancestors=2, directory=obs),
                           RACE, blocked(Reason.PATH_SYMLINK))

    def test_untrusted_service_access_in_prefix(self):
        obs = replace(DIRECTORY, context_verified=False, components=(replace(CHAIN[0], access=FULL),))
        self.assert_report(self.evaluate(consistent=False, revalidated_ancestors=1, directory=obs),
                           RACE, *([unknown(Reason.ACCESS_UNAVAILABLE)] * 3))

    def test_invalid_expected_account_independent_of_snapshot(self):
        self.assert_report(self.evaluate(consistent=False, expected=replace(SERVICE, uid=0)),
                           RACE, blocked(Reason.SERVICE_IDENTITY_INVALID))

    def test_recovery_has_no_cached_findings(self):
        self.assert_report(self.evaluate(consistent=False, capacity=LOW), RACE)
        self.assert_report(self.evaluate(), ID, DIR, CAP)

    def test_prefix_cannot_include_leaf_or_missing_components(self):
        for count in (-1, True, 1.5, 3, 4):
            with self.assertRaises(ValueError):
                self.evaluate(consistent=False, revalidated_ancestors=count)
        with self.assertRaises(ValueError):
            self.evaluate(revalidated_ancestors=1)

    def test_prefix_must_be_present_ordered_and_identified(self):
        for obs in (replace(DIRECTORY, components=CHAIN[1:]),
                    replace(DIRECTORY, components=()),
                    replace(DIRECTORY, acquisition=Acquisition.UNAVAILABLE),
                    replace(DIRECTORY, components=(DirectoryComponent(Path("/"),
                                                                      ComponentStatus.MISSING),)),
                    metadata(0, mount_id=None)):
            with self.assertRaisesRegex(ValueError, "^Invalid revalidated ancestor prefix$"):
                self.evaluate(consistent=False, revalidated_ancestors=1, directory=obs)

    def test_bundle_types_immutable_and_private(self):
        for field in ("identity", "directory", "capacity", "consistent"):
            with self.assertRaisesRegex(ValueError, "^Invalid storage evidence$"):
                replace(BUNDLE, **{field: None})
            with self.assertRaises(FrozenInstanceError):
                setattr(BUNDLE, field, None)
        report = self.evaluate(directory=metadata(uid=9))
        public = repr(BUNDLE) + repr(report) + "".join(c.diagnostic for c in report.checks)
        for secret in ("PRIVATE", UUID, "1234", "8:2"):
            self.assertNotIn(secret, public)

    def test_no_external_operations(self):
        with ExitStack() as stack:
            for target in ("builtins.open", "os.open", "os.stat", "os.statvfs", "os.fstatvfs",
                           "pathlib.Path.open", "subprocess.Popen", "socket.socket"):
                stack.enter_context(patch(target, side_effect=AssertionError(target)))
            self.assert_report(self.evaluate(), ID, DIR, CAP)
            self.assert_report(self.evaluate(consistent=False), RACE)

    def test_standalone_directory_multiplicity_and_order(self):
        obs = replace(DIRECTORY, components=CHAIN[:2] + (replace(CHAIN[2], access=None),))
        report = evaluate_directory_safety(POLICY, SERVICE, SSD, metadata(directory=obs, uid=0))
        self.assertEqual(report.checks, (unknown(Reason.ACCESS_UNAVAILABLE),) * 3 +
                         (blocked(Reason.ARCHIVE_OWNER_MISMATCH),))
        self.assertEqual((report.readiness, report.retry), (Readiness.BLOCKED, Retry.OPERATOR))

    def test_standalone_directory_fallback(self):
        result = evaluate_directory_safety(POLICY, SERVICE, ABSENT, FALLBACK)
        self.assert_report(result, MISSING)

    def test_standalone_capacity_contents(self):
        report = evaluate_storage_capacity(POLICY, SSD, LOW)
        self.assertEqual(report.checks, SHORT)
        self.assertEqual((report.readiness, report.retry), (Readiness.BLOCKED, Retry.AUTOMATIC))
        self.assert_report(evaluate_storage_capacity(POLICY, ABSENT, LOW), MISSING)

    def test_standalone_successes(self):
        self.assert_report(evaluate_directory_safety(POLICY, SERVICE, SSD, DIRECTORY), DIR)
        self.assert_report(evaluate_storage_capacity(POLICY, SSD, CAPACITY), CAP)
