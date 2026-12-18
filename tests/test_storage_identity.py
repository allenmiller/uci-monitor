"""Synthetic evidence only. No native mounts or device discovery."""

from contextlib import ExitStack
from dataclasses import FrozenInstanceError, replace
from itertools import permutations
from pathlib import Path
import unittest
from unittest.mock import patch

from uci_monitor.deployment import Check, DeploymentPolicy, Readiness, Reason, Report, Retry
from uci_monitor.storage_identity import (
    Acquisition, StorageIdentityEvidence, UUIDEvidence, evaluate_storage_identity,
    parse_mountinfo,
)


ARCHIVE = Path("/example/data")
UUID = "abcdef12-3456-7890-abcd-ef1234567890"
OTHER = "11111111-2222-3333-4444-555555555555"
ROOT = "10 1 8:1 / / rw shared:1 - ext4 /dev/PRIVATE rw\n"
DATA = "20 10 8:2 / /example/data rw - ext4 /dev/fixture rw\n"
PARENT = "15 10 8:3 / /example rw - ext4 /dev/parent rw\n"
POLICY = DeploymentPolicy(ARCHIVE, ARCHIVE, "ext4", UUID,
                          minimum_available_bytes=536870912, minimum_available_inodes=1024)
ROOT_POLICY = replace(POLICY, mountpoint=Path("/"))
EVIDENCE = StorageIdentityEvidence(Acquisition.COMPLETE, ARCHIVE, ROOT + DATA, 20,
                                   UUIDEvidence((8, 2), UUID.upper()))
ROOT_ONLY = replace(EVIDENCE, mountinfo=ROOT, effective_mount_id=10,
                    uuid=UUIDEvidence((8, 1), UUID))


class MountParsing(unittest.TestCase):
    def test_optional_fields_and_device(self):
        mount, = parse_mountinfo(ROOT.replace("shared:1", "shared:1 master:2 future:3"))
        self.assertEqual((mount.mount_id, mount.parent_id, mount.device), (10, 1, (8, 1)))
        self.assertEqual(mount.filesystem_type, "ext4")
        self.assertEqual(mount.filesystem_root, Path("/"))

    def test_escape_sequences_decoded_once(self):
        mount, = parse_mountinfo(DATA.replace("/example/data", r"/a\040b\011c\012d\134040"))
        self.assertEqual(mount.mountpoint, Path("/a b\tc\nd\\040"))

    def test_invalid_fields_never_skipped(self):
        for bad in ("bad", "0 1 8:2 / / rw - ext4 dev rw", DATA.replace("8:2", "x:2"),
                    DATA.replace("20 ", "-1 "), DATA.replace(" - ", " "),
                    DATA.replace("/example", "example"), DATA.replace("/data", "/.."),
                    DATA.replace("/data", "//data"), DATA.replace("/data", r"/\099"),
                    DATA.replace(" rw\n", "\n"), ROOT, "\n"):
            with self.subTest(bad=bad):
                with self.assertRaisesRegex(ValueError, "^Invalid mount information$"):
                    parse_mountinfo(ROOT + bad)

    def test_evidence_is_immutable_and_private(self):
        for item, field in ((EVIDENCE, "mountinfo"), (EVIDENCE.uuid, "device"),
                            (parse_mountinfo(ROOT)[0], "mountpoint")):
            self.assertNotIn("PRIVATE", repr(item))
            self.assertNotIn(UUID, repr(item).lower())
            with self.assertRaises(FrozenInstanceError):
                setattr(item, field, None)

    def test_invalid_contract_values(self):
        for device in ([8, 2], (8, True), (8, -1), (8,)):
            with self.assertRaises(ValueError):
                UUIDEvidence(device, UUID)
        for change in (dict(effective_mount_id=True), dict(acquisition="complete"),
                       dict(uuid=UUID), dict(mountinfo=[])):
            with self.assertRaises(ValueError):
                replace(EVIDENCE, **change)


class IdentityTests(unittest.TestCase):
    def expect(self, evidence, reason, state=Readiness.UNKNOWN, retry=Retry.AUTOMATIC,
               policy=POLICY):
        result = evaluate_storage_identity(policy, evidence)
        self.assertEqual(result, Report((Check(reason, state, retry),)))
        text = repr(result) + result.checks[0].diagnostic
        for value in ("PRIVATE", str(ARCHIVE), UUID, OTHER, "8:2"):
            self.assertNotIn(value.lower(), text.lower())

    def ready(self, evidence, policy=POLICY):
        self.expect(evidence, Reason.STORAGE_IDENTITY_VALID, Readiness.READY, Retry.NONE, policy)

    def test_dedicated_uuid_case_and_root(self):
        self.ready(EVIDENCE)
        self.ready(ROOT_ONLY, ROOT_POLICY)

    def test_component_boundary_and_descendant(self):
        for path in ("/example/database", "/example/data/other"):
            self.ready(replace(ROOT_ONLY, mountinfo=ROOT + DATA.replace(str(ARCHIVE), path)),
                       ROOT_POLICY)

    def test_dedicated_absent_despite_matching_root_uuid(self):
        self.expect(ROOT_ONLY, Reason.MOUNT_ABSENT, Readiness.BLOCKED)
        self.expect(replace(ROOT_ONLY, effective_mount_id=None, uuid=None),
                    Reason.MOUNT_ABSENT, Readiness.BLOCKED)

    def test_containing_parent_is_not_exact_mount(self):
        evidence = replace(EVIDENCE, mountinfo=ROOT + PARENT, effective_mount_id=15,
                           uuid=UUIDEvidence((8, 3), UUID))
        self.expect(evidence, Reason.MOUNT_ABSENT, Readiness.BLOCKED)
        self.expect(evidence, Reason.MOUNT_UNEXPECTED, Readiness.BLOCKED, Retry.OPERATOR,
                    ROOT_POLICY)

    def test_exact_unexpected_mount_over_root(self):
        self.expect(EVIDENCE, Reason.MOUNT_UNEXPECTED, Readiness.BLOCKED, Retry.OPERATOR,
                    ROOT_POLICY)

    def test_nested_topology_order_independent(self):
        for order in permutations([ROOT, PARENT, DATA.replace("20 10", "20 15")]):
            self.ready(replace(EVIDENCE, mountinfo="".join(order)))

    def test_stacked_mounts_ambiguous_in_every_order(self):
        over = DATA.replace("20 10", "30 20").replace("8:2", "8:3")
        for order in permutations([ROOT, DATA, over]):
            self.expect(replace(EVIDENCE, mountinfo="".join(order)), Reason.MOUNT_AMBIGUOUS)

    def test_hidden_or_inconsistent_mount_chain(self):
        for order in permutations([ROOT, DATA, PARENT]):
            self.expect(replace(EVIDENCE, mountinfo="".join(order)),
                        Reason.EVIDENCE_INCONSISTENT)

    def test_effective_mount_must_be_observed_for_this_path(self):
        self.expect(replace(EVIDENCE, effective_mount_id=None), Reason.EVIDENCE_UNAVAILABLE)
        self.expect(replace(EVIDENCE, effective_mount_id=10), Reason.EVIDENCE_INCONSISTENT)
        self.expect(replace(EVIDENCE, archive_directory=Path("/other")),
                    Reason.EVIDENCE_INCONSISTENT)

    def test_escaped_mountpoint(self):
        archive = Path("/example/my data")
        evidence = replace(EVIDENCE, archive_directory=archive,
                           mountinfo=ROOT + DATA.replace("/data", r"/my\040data"))
        self.ready(evidence, replace(POLICY, archive_directory=archive, mountpoint=archive))

    def test_subdirectory_mount(self):
        self.expect(replace(EVIDENCE, mountinfo=ROOT + DATA.replace(" / ", " /subdir ")),
                    Reason.MOUNT_SUBDIRECTORY, Readiness.BLOCKED, Retry.OPERATOR)

    def test_incomplete_or_unavailable_cannot_prove_absence_or_success(self):
        for state in (Acquisition.INCOMPLETE, Acquisition.UNAVAILABLE):
            for source in (ROOT_ONLY, EVIDENCE):
                self.expect(replace(source, acquisition=state), Reason.EVIDENCE_UNAVAILABLE)

    def test_valid_unterminated_record_is_not_complete_evidence(self):
        for source in (ROOT_ONLY, EVIDENCE):
            text = source.mountinfo.removesuffix("\n")
            self.assertEqual(parse_mountinfo(text), parse_mountinfo(source.mountinfo))
            self.expect(replace(source, mountinfo=text), Reason.EVIDENCE_UNAVAILABLE)

    def test_malformed_option_lists(self):
        for index in (5, -1):
            for options in ("", ",rw", "rw,", "ro,,PRIVATE", "PRIVATE,rw"):
                with self.subTest(index=index, options=options):
                    fields = DATA.split()
                    fields[index] = options
                    text = ROOT + " ".join(fields) + "\n"
                    with self.assertRaisesRegex(ValueError, "^Invalid mount information$"):
                        parse_mountinfo(text)
                    self.expect(replace(EVIDENCE, mountinfo=text), Reason.MOUNTINFO_INVALID,
                                retry=Retry.OPERATOR)

    def test_option_framing_does_not_evaluate_writability(self):
        for mount, superblock in (("ro,nodev", "rw,errors=remount-ro"),
                                  ("rw,noatime", "ro,unknown=1")):
            text = DATA.replace(" rw -", f" {mount} -").replace(" rw\n", f" {superblock}\n")
            self.ready(replace(EVIDENCE, mountinfo=ROOT + text))

    def test_truncated_final_line_cannot_establish_absence(self):
        self.expect(replace(ROOT_ONLY, mountinfo=ROOT + DATA[:14]), Reason.EVIDENCE_UNAVAILABLE)

    def test_root_cannot_be_parented_by_the_dedicated_mount(self):
        self.expect(replace(EVIDENCE, mountinfo=ROOT.replace("10 1 ", "10 20 ") + DATA),
                    Reason.EVIDENCE_INCONSISTENT)

    def test_missing_root_evidence(self):
        self.expect(replace(EVIDENCE, mountinfo=DATA), Reason.EVIDENCE_UNAVAILABLE)

    def test_malformed_evidence_never_proves_absence(self):
        for text in ("", ROOT + "broken\n", ROOT + DATA + "broken\n"):
            self.expect(replace(EVIDENCE, mountinfo=text), Reason.MOUNTINFO_INVALID,
                        retry=Retry.OPERATOR)

    def test_uuid_association(self):
        for value in (UUID, OTHER):
            self.expect(replace(EVIDENCE, uuid=UUIDEvidence((8, 1), value)),
                        Reason.EVIDENCE_INCONSISTENT)

    def test_uuid_missing_or_invalid(self):
        self.expect(replace(EVIDENCE, uuid=None), Reason.UUID_UNAVAILABLE)
        self.expect(replace(EVIDENCE, uuid=UUIDEvidence((8, 2), "PRIVATE")),
                    Reason.UUID_INVALID, retry=Retry.OPERATOR)

    def test_wrong_uuid(self):
        self.expect(replace(EVIDENCE, uuid=UUIDEvidence((8, 2), OTHER)),
                    Reason.UUID_MISMATCH, Readiness.BLOCKED, Retry.OPERATOR)

    def test_wrong_type(self):
        self.expect(replace(EVIDENCE, mountinfo=ROOT + DATA.replace("ext4", "xfs")),
                    Reason.FILESYSTEM_TYPE_MISMATCH, Readiness.BLOCKED, Retry.OPERATOR)

    def test_multiple_results_and_retry_priority(self):
        result = evaluate_storage_identity(POLICY, replace(
            EVIDENCE, mountinfo=ROOT + DATA.replace("ext4", "xfs"), uuid=None))
        self.assertEqual({c.reason for c in result.checks},
                         {Reason.FILESYSTEM_TYPE_MISMATCH, Reason.UUID_UNAVAILABLE})
        self.assertEqual((result.readiness, result.retry), (Readiness.BLOCKED, Retry.OPERATOR))

    def test_invalid_storage_dispositions(self):
        for reason in (Reason.MOUNT_ABSENT, Reason.MOUNT_AMBIGUOUS,
                       Reason.UUID_MISMATCH, Reason.MOUNTINFO_INVALID):
            with self.assertRaises(ValueError):
                Check(reason, Readiness.READY, Retry.NONE)

    def test_no_external_operations(self):
        with ExitStack() as stack:
            for name in ("builtins.open", "io.open", "os.open", "os.stat", "os.lstat",
                         "os.mkdir", "os.unlink", "os.rename", "os.chmod", "os.statvfs",
                         "subprocess.Popen", "socket.socket", "socket.getaddrinfo", "fcntl.flock"):
                stack.enter_context(patch(name, side_effect=AssertionError))
            self.ready(EVIDENCE)
            self.expect(ROOT_ONLY, Reason.MOUNT_ABSENT, Readiness.BLOCKED)
