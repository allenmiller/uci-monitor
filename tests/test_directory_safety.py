"""Directory safety checks using synthetic immutable observations only."""

import stat
import unittest
from contextlib import ExitStack
from dataclasses import FrozenInstanceError, replace
from pathlib import Path
from unittest.mock import patch

from uci_monitor.deployment import Check, DeploymentPolicy, Readiness, Reason, Retry
from uci_monitor.directory_safety import (
    Access, ComponentStatus, DirectoryAccess, DirectoryComponent, DirectoryMetadata,
    DirectorySafetyEvidence, ServiceIdentity, evaluate_directory_safety,
)
from uci_monitor.storage_identity import Acquisition, StorageIdentityEvidence, UUIDEvidence


ARCHIVE = Path("/PRIVATE/telemetry")
UUID = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
POLICY = DeploymentPolicy(ARCHIVE, ARCHIVE, "ext4", UUID,
                          minimum_available_bytes=536870912, minimum_available_inodes=1024)
SERVICE = ServiceIdentity(1234, 1235, (1236, 1237))
ROOT = "10 1 8:1 / / rw - ext4 /dev/fixture rw\n"
TABLE = ROOT + "20 10 8:2 / /PRIVATE/telemetry rw - ext4 /dev/fake rw\n"
SSD = StorageIdentityEvidence(Acquisition.COMPLETE, ARCHIVE, TABLE, 20, UUIDEvidence((8, 2), UUID))
ROOT_ONLY = replace(SSD, mountinfo=ROOT, effective_mount_id=10, uuid=UUIDEvidence((8, 1), UUID))
PRESENT = ComponentStatus.PRESENT
SAFE = DirectoryAccess(Access.ALLOWED, Access.UNKNOWN, Access.ADMIN_DENIED)
FULL = DirectoryAccess(Access.ALLOWED, Access.ALLOWED, Access.ALLOWED)
CHAIN = (
    DirectoryComponent(Path("/"), PRESENT, DirectoryMetadata(
        stat.S_IFDIR | 0o755, 0, 0, (8, 1), 2, 10), SAFE),
    DirectoryComponent(ARCHIVE.parent, PRESENT, DirectoryMetadata(
        stat.S_IFDIR | 0o750, 0, SERVICE.gid, (8, 1), 3, 10), SAFE),
    DirectoryComponent(ARCHIVE, PRESENT, DirectoryMetadata(
        stat.S_IFDIR | 0o700, SERVICE.uid, SERVICE.gid, (8, 2), 2, 20), FULL),
)
OBS = DirectorySafetyEvidence(Acquisition.COMPLETE, ARCHIVE, SERVICE, True, CHAIN)


def change(index=-1, source=OBS, **fields):
    parts = list(source.components)
    parts[index] = replace(parts[index], **fields)
    return replace(source, components=tuple(parts))


def metadata(index=-1, source=OBS, **fields):
    return change(index, source, metadata=replace(source.components[index].metadata, **fields))


ON_ROOT = metadata(mount_id=10, device=(8, 1), inode=4)
FALLBACK = change(source=metadata(source=ON_ROOT, uid=0, gid=0),
                  access=DirectoryAccess(write=Access.ADMIN_DENIED))


class DirectoryTests(unittest.TestCase):
    def expect(self, evidence=OBS, *reasons, storage=SSD, policy=POLICY, expected=SERVICE,
               state=Readiness.BLOCKED, retry=Retry.OPERATOR):
        report = evaluate_directory_safety(policy, expected, storage, evidence)
        self.assertEqual((report.readiness, report.retry), (state, retry))
        self.assertEqual({c.reason for c in report.checks}, set(reasons))
        for secret in ("PRIVATE", "1234", UUID, "8:2"):
            self.assertNotIn(secret, repr(report) + "".join(c.diagnostic for c in report.checks))
        return report

    def unknown(self, evidence, reason, **kwargs):
        return self.expect(evidence, reason, state=Readiness.UNKNOWN,
                           retry=Retry.AUTOMATIC, **kwargs)

    def ready(self, evidence=OBS, **kwargs):
        self.expect(evidence, Reason.DIRECTORY_SAFETY_VALID,
                    state=Readiness.READY, retry=Retry.NONE, **kwargs)

    def test_dedicated_mount(self):
        self.ready()

    def test_root_backed_storage(self):
        self.ready(ON_ROOT, storage=ROOT_ONLY, policy=replace(POLICY, mountpoint=Path("/")))

    def test_service_groups_are_a_set(self):
        observed = replace(SERVICE, supplementary_gids=(1237, 1236, 1237))
        self.ready(replace(OBS, observed_identity=observed))

    def test_reserved_service_ids(self):
        for fields in (dict(uid=0), dict(gid=0), dict(supplementary_gids=(0,))):
            identity = replace(SERVICE, **fields)
            evidence = replace(OBS, observed_identity=identity)
            report = evaluate_directory_safety(POLICY, identity, SSD, evidence)
            self.assertIn(Reason.SERVICE_IDENTITY_INVALID, {c.reason for c in report.checks})
            self.assertEqual(report.retry, Retry.OPERATOR)

    def test_wrong_execution_identity(self):
        for fields in (dict(uid=0), dict(uid=42), dict(gid=42), dict(supplementary_gids=()),
                       dict(supplementary_gids=(0, 1236, 1237))):
            self.expect(replace(OBS, observed_identity=replace(SERVICE, **fields)),
                        Reason.SERVICE_IDENTITY_MISMATCH, Reason.ACCESS_UNAVAILABLE)

    def test_missing_observed_identity(self):
        self.expect(replace(OBS, observed_identity=None), Reason.EVIDENCE_UNAVAILABLE,
                    Reason.ACCESS_UNAVAILABLE, state=Readiness.UNKNOWN, retry=Retry.AUTOMATIC)

    def test_matching_ids_do_not_prove_context(self):
        evidence = change(1, access=FULL)
        self.unknown(replace(evidence, context_verified=False), Reason.ACCESS_UNAVAILABLE)

    def test_archive_owner_and_group(self):
        self.expect(metadata(uid=0), Reason.ARCHIVE_OWNER_MISMATCH)
        self.expect(metadata(gid=0), Reason.ARCHIVE_GROUP_MISMATCH)
        self.expect(metadata(uid=4, gid=5), Reason.ARCHIVE_OWNER_MISMATCH,
                    Reason.ARCHIVE_GROUP_MISMATCH)

    def test_archive_exact_mode(self):
        for mode in (0, 0o500, 0o600, 0o750, 0o755, 0o777, 0o1700, 0o2700, 0o4700):
            self.expect(metadata(mode=stat.S_IFDIR | mode), Reason.ARCHIVE_MODE_INVALID)

    def test_untrusted_parent_or_root(self):
        for index in (0, 1):
            self.expect(metadata(index, uid=SERVICE.uid), Reason.ANCESTOR_OWNER_INVALID)

    def test_writable_parent_modes(self):
        for mode in (0o770, 0o757, 0o1777):
            self.expect(metadata(1, mode=stat.S_IFDIR | mode), Reason.ANCESTOR_WRITABLE)

    def test_writable_by_service_despite_mode(self):
        self.expect(change(1, access=FULL), Reason.ANCESTOR_WRITABLE)

    def test_ancestor_read_optional(self):
        self.ready(change(1, access=replace(SAFE, read=Access.ADMIN_DENIED)))

    def test_unknown_ancestor_protection(self):
        for write in (Access.UNKNOWN, Access.DENIED, Access.TEMPORARY_DENIED):
            self.unknown(change(1, access=replace(SAFE, write=write)), Reason.ACCESS_UNAVAILABLE)

    def test_unknown_archive_access(self):
        self.unknown(change(access=None), Reason.ACCESS_UNAVAILABLE)
        for field in ("read", "write", "search"):
            self.unknown(change(access=replace(FULL, **{field: Access.UNKNOWN})),
                         Reason.ACCESS_UNAVAILABLE)

    def test_required_access_classification(self):
        for access, reason, retry in (
            (Access.DENIED, Reason.ACCESS_DENIED, Retry.AUTOMATIC),
            (Access.ADMIN_DENIED, Reason.ADMINISTRATIVE_DENIAL, Retry.OPERATOR),
            (Access.TEMPORARY_DENIED, Reason.TEMPORARY_RESTRICTION, Retry.AUTOMATIC),
        ):
            self.expect(change(1, access=replace(SAFE, search=access)), reason, retry=retry)
            for field in ("search", "read", "write"):
                self.expect(change(access=replace(FULL, **{field: access})), reason, retry=retry)

    def test_independent_structure_overrides_access_retry(self):
        for access, reason in (
            (Access.UNKNOWN, Reason.ACCESS_UNAVAILABLE),
            (Access.DENIED, Reason.ACCESS_DENIED),
            (Access.ADMIN_DENIED, Reason.ADMINISTRATIVE_DENIAL),
            (Access.TEMPORARY_DENIED, Reason.TEMPORARY_RESTRICTION),
        ):
            bad = change(source=metadata(uid=0), access=replace(FULL, write=access))
            self.expect(bad, reason, Reason.ARCHIVE_OWNER_MISMATCH)

    def test_multiple_access_findings_preserved(self):
        access = DirectoryAccess(Access.UNKNOWN, Access.DENIED, Access.ADMIN_DENIED)
        self.expect(change(access=access), Reason.ACCESS_UNAVAILABLE,
                    Reason.ACCESS_DENIED, Reason.ADMINISTRATIVE_DENIAL)

    def test_symlink_anywhere_ignores_target_and_access(self):
        for i in (0, 1, 2):
            unsafe = metadata(i, metadata(uid=0), mode=stat.S_IFLNK | 0o777)
            self.expect(change(i, unsafe, access=FULL), Reason.PATH_SYMLINK)

    def test_dangling_symlink_ends_walk(self):
        link = metadata(1, mode=stat.S_IFLNK)
        self.expect(replace(link, components=link.components[:2]), Reason.PATH_SYMLINK)

    def test_special_objects(self):
        for kind in (stat.S_IFREG, stat.S_IFIFO, stat.S_IFSOCK, stat.S_IFCHR, stat.S_IFBLK):
            for i in (1, 2):
                self.expect(metadata(i, mode=kind | 0o700), Reason.PATH_NOT_DIRECTORY)

    def test_missing_ancestor_or_leaf(self):
        for index in (1, 2):
            part = DirectoryComponent(CHAIN[index].path, ComponentStatus.MISSING)
            self.expect(replace(OBS, components=CHAIN[:index] + (part,)), Reason.DIRECTORY_MISSING)

    def test_inspection_failure_does_not_mean_missing(self):
        for status in (ComponentStatus.UNAVAILABLE, ComponentStatus.INACCESSIBLE):
            part = DirectoryComponent(ARCHIVE.parent, status)
            self.unknown(replace(OBS, components=(CHAIN[0], part, CHAIN[2])),
                         Reason.EVIDENCE_UNAVAILABLE)

    def test_rejected_parent_suppresses_descendant(self):
        for parent in (metadata(1, uid=42), change(1, access=FULL)):
            result = evaluate_directory_safety(POLICY, SERVICE, SSD, metadata(-1, parent, uid=0))
            self.assertEqual(len(result.checks), 1)
            self.assertNotEqual(result.checks[0].reason, Reason.ARCHIVE_OWNER_MISMATCH)

    def test_incomplete_chain(self):
        for n in range(3):
            self.unknown(replace(OBS, components=CHAIN[:n]), Reason.EVIDENCE_UNAVAILABLE)
        for state in (Acquisition.UNAVAILABLE, Acquisition.INCOMPLETE):
            self.unknown(replace(OBS, acquisition=state), Reason.EVIDENCE_UNAVAILABLE)

    def test_partial_evidence_retains_parent_violation(self):
        self.expect(replace(metadata(1, uid=42), acquisition=Acquisition.INCOMPLETE),
                    Reason.EVIDENCE_UNAVAILABLE, Reason.ANCESTOR_OWNER_INVALID)

    def test_malformed_component_order(self):
        for chain in (CHAIN[::-1], CHAIN[::2], CHAIN + CHAIN[-1:],
                      (CHAIN[0], CHAIN[0]), (CHAIN[0], replace(CHAIN[1], path=Path("/PRIV")))):
            self.expect(replace(OBS, components=chain), Reason.DIRECTORY_EVIDENCE_INVALID,
                        state=Readiness.UNKNOWN)

    def test_wrong_target(self):
        self.unknown(replace(OBS, archive_directory=Path("/other")), Reason.EVIDENCE_INCONSISTENT)

    def test_mismatched_component_mount_or_device(self):
        for i in (0, 1, 2):
            self.unknown(metadata(i, device=(8, 7)), Reason.EVIDENCE_INCONSISTENT)
            self.unknown(metadata(i, mount_id=99), Reason.EVIDENCE_INCONSISTENT)
            self.unknown(metadata(i, mount_id=None), Reason.EVIDENCE_UNAVAILABLE)

    def test_unknown_storage_never_classifies_leaf_owner(self):
        self.unknown(metadata(uid=0), Reason.EVIDENCE_UNAVAILABLE,
                     storage=replace(SSD, acquisition=Acquisition.INCOMPLETE))
        self.unknown(metadata(uid=0), Reason.EVIDENCE_INCONSISTENT,
                     storage=replace(SSD, effective_mount_id=10))

    def test_unknown_storage_retains_ancestor_violation(self):
        self.expect(change(1, access=FULL), Reason.EVIDENCE_UNAVAILABLE,
                    Reason.ANCESTOR_WRITABLE, storage=replace(SSD, acquisition=Acquisition.INCOMPLETE))

    def test_uuid_association_required(self):
        self.unknown(OBS, Reason.EVIDENCE_INCONSISTENT,
                     storage=replace(SSD, uuid=UUIDEvidence((8, 1), UUID)))

    def test_absent_ssd_can_recover(self):
        self.expect(FALLBACK, Reason.MOUNT_ABSENT, storage=ROOT_ONLY, retry=Retry.AUTOMATIC)
        self.ready()

    def test_unprotected_fallback(self):
        for fields, reason in (
            (dict(uid=SERVICE.uid), Reason.FALLBACK_OWNER_INVALID),
            (dict(mode=stat.S_IFDIR | 0o722), Reason.FALLBACK_WRITABLE),
            (dict(mode=stat.S_IFLNK), Reason.PATH_SYMLINK),
            (dict(mode=stat.S_IFIFO), Reason.PATH_NOT_DIRECTORY),
        ):
            self.expect(metadata(source=FALLBACK, **fields), Reason.MOUNT_ABSENT, reason,
                        storage=ROOT_ONLY)
        self.expect(change(source=FALLBACK, access=FULL), Reason.MOUNT_ABSENT,
                    Reason.FALLBACK_WRITABLE, storage=ROOT_ONLY)

    def test_unknown_fallback_access(self):
        self.expect(change(source=FALLBACK, access=None), Reason.MOUNT_ABSENT,
                    Reason.ACCESS_UNAVAILABLE, retry=Retry.AUTOMATIC, storage=ROOT_ONLY)

    def test_fallback_device_conflict(self):
        self.expect(OBS, Reason.MOUNT_ABSENT, Reason.EVIDENCE_INCONSISTENT,
                    retry=Retry.AUTOMATIC, storage=ROOT_ONLY)

    def test_absent_ssd_and_untrusted_ancestor(self):
        self.expect(metadata(1, FALLBACK, uid=42), Reason.MOUNT_ABSENT,
                    Reason.ANCESTOR_OWNER_INVALID, storage=ROOT_ONLY)

    def test_same_device_and_inode_at_two_levels(self):
        self.unknown(metadata(1, inode=2), Reason.EVIDENCE_INCONSISTENT)

    def test_contradictory_component_is_not_independent_evidence(self):
        self.unknown(metadata(1, uid=4, mount_id=99), Reason.EVIDENCE_INCONSISTENT)

    def test_conflicting_object_type_on_archive_and_ancestors(self):
        for index in (0, 1, 2):
            for kind in (stat.S_IFLNK, stat.S_IFIFO):
                self.unknown(metadata(index, mode=kind, mount_id=99),
                             Reason.EVIDENCE_INCONSISTENT)

    def test_fallback_object_requires_consistent_association(self):
        for kind in (stat.S_IFLNK, stat.S_IFREG):
            for conflict in (dict(mount_id=20), dict(device=(8, 2))):
                leaf = metadata(source=FALLBACK, mode=kind, **conflict)
                self.expect(leaf, Reason.MOUNT_ABSENT, Reason.EVIDENCE_INCONSISTENT,
                            retry=Retry.AUTOMATIC, storage=ROOT_ONLY)

    def test_rejected_parent_precedes_conflicting_fallback(self):
        leaf = metadata(source=FALLBACK, mode=stat.S_IFLNK, mount_id=20)
        self.expect(metadata(1, leaf, uid=4), Reason.MOUNT_ABSENT,
                    Reason.ANCESTOR_OWNER_INVALID, storage=ROOT_ONLY)

    def test_unverified_storage_withholds_leaf_type_only(self):
        storage = replace(SSD, acquisition=Acquisition.INCOMPLETE)
        for kind in (stat.S_IFLNK, stat.S_IFREG):
            self.unknown(metadata(mode=kind), Reason.EVIDENCE_UNAVAILABLE, storage=storage)
        self.expect(metadata(1, mode=stat.S_IFLNK), Reason.EVIDENCE_UNAVAILABLE,
                    Reason.PATH_SYMLINK, storage=storage)

    def test_fallback_write_protection_requires_administrative_denial(self):
        for write in (Access.UNKNOWN, Access.DENIED, Access.TEMPORARY_DENIED):
            leaf = change(source=FALLBACK, access=DirectoryAccess(write=write))
            self.expect(leaf, Reason.MOUNT_ABSENT, Reason.ACCESS_UNAVAILABLE,
                        retry=Retry.AUTOMATIC, storage=ROOT_ONLY)
        self.expect(FALLBACK, Reason.MOUNT_ABSENT, storage=ROOT_ONLY, retry=Retry.AUTOMATIC)
        self.ready()

    def test_missing_provisioned_fallback_requires_correction(self):
        part = DirectoryComponent(ARCHIVE, ComponentStatus.MISSING)
        self.expect(replace(OBS, components=CHAIN[:2] + (part,)), Reason.MOUNT_ABSENT,
                    Reason.DIRECTORY_MISSING, storage=replace(ROOT_ONLY, effective_mount_id=None))

    def test_inaccessible_fallback_preserves_automatic_retry(self):
        part = DirectoryComponent(ARCHIVE, ComponentStatus.INACCESSIBLE)
        self.expect(replace(OBS, components=CHAIN[:2] + (part,)), Reason.MOUNT_ABSENT,
                    Reason.EVIDENCE_UNAVAILABLE, storage=replace(ROOT_ONLY, effective_mount_id=None),
                    retry=Retry.AUTOMATIC)

    def test_fallback_without_service_context(self):
        self.expect(replace(FALLBACK, context_verified=False), Reason.MOUNT_ABSENT,
                    Reason.ACCESS_UNAVAILABLE, storage=ROOT_ONLY, retry=Retry.AUTOMATIC)

    def test_ancestor_access_and_mode_aggregate(self):
        unsafe = metadata(1, mode=stat.S_IFDIR | 0o777)
        self.expect(change(1, unsafe, access=replace(SAFE, search=Access.DENIED)),
                    Reason.ANCESTOR_WRITABLE, Reason.ACCESS_DENIED)

    def test_repeated_observation_deterministic(self):
        invalid = metadata(uid=0, gid=0)
        a = evaluate_directory_safety(POLICY, SERVICE, SSD, invalid)
        b = evaluate_directory_safety(POLICY, SERVICE,
                                      replace(SSD, mountinfo="".join(reversed(TABLE.splitlines(True)))),
                                      invalid)
        self.assertEqual(a, b)

    def test_immutable_and_sanitized(self):
        for obj, field in ((SERVICE, "uid"), (OBS, "components"),
                           (CHAIN[0], "path"), (FULL, "write"), (CHAIN[0].metadata, "inode")):
            with self.assertRaises(FrozenInstanceError):
                setattr(obj, field, None)
            self.assertNotIn("PRIVATE", repr(obj))
            self.assertNotIn("1234", repr(obj))

    def test_bad_numbers_and_types(self):
        for field in ("uid", "gid", "inode", "mount_id", "mode"):
            for value in (-1, True):
                with self.assertRaises(ValueError):
                    replace(CHAIN[0].metadata, **{field: value})
        for obj, fields in ((SERVICE, dict(supplementary_gids=(True,))),
                            (SERVICE, dict(supplementary_gids=[1])),
                            (SERVICE, dict(uid=False)), (CHAIN[0].metadata, dict(device=(8,))),
                            (SAFE, dict(write="PRIVATE")), (OBS, dict(components=list(CHAIN))),
                            (OBS, dict(context_verified=1)), (OBS, dict(observed_identity=42)),
                            (CHAIN[0], dict(metadata=None)), (CHAIN[0], dict(status="PRIVATE")),
                            (CHAIN[0], dict(status=ComponentStatus.MISSING))):
            with self.assertRaisesRegex(ValueError, "^[A-Za-z ]+$"):
                replace(obj, **fields)

    def test_invalid_dispositions(self):
        for reason in (Reason.DIRECTORY_SAFETY_VALID, Reason.ACCESS_DENIED,
                       Reason.TEMPORARY_RESTRICTION, Reason.ACCESS_UNAVAILABLE):
            with self.assertRaises(ValueError):
                Check(reason, Readiness.BLOCKED, Retry.OPERATOR)

    def test_no_external_operations(self):
        with ExitStack() as stack:
            for target in ("builtins.open", "io.open", "os.open", "os.stat", "os.lstat",
                           "os.mkdir", "os.chmod", "os.chown", "os.unlink", "os.rename",
                           "os.access", "os.geteuid", "os.getgroups", "pwd.getpwnam",
                           "subprocess.Popen", "socket.socket", "socket.getaddrinfo", "fcntl.flock"):
                stack.enter_context(patch(target, side_effect=AssertionError))
            self.ready()
            self.expect(FALLBACK, Reason.MOUNT_ABSENT, storage=ROOT_ONLY, retry=Retry.AUTOMATIC)
