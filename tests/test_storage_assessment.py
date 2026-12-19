"""Synthetic finalized windows and explicit test-only assurance issuers."""

from contextlib import ExitStack
from dataclasses import FrozenInstanceError, replace
import errno
import os
from pathlib import Path
import stat
import unittest
from unittest.mock import Mock, patch
from uuid import UUID

from tests.test_linux_storage import DATA, EXPECTED, POLICY, ROOT, STATUS, Script
from uci_monitor.deployment import Check, Readiness, Reason, Report, Retry, Role
from uci_monitor.directory_safety import Access, DirectoryAccess
from uci_monitor.linux_access import Corroboration as Fact, DirectoryRole, Probe, WriteEvidence
from uci_monitor.linux_storage import ObservationState, acquire_storage_observation
from uci_monitor.storage_assessment import ContextAssurance, ContextFact, StorageAcquisition, assess_storage
from uci_monitor.storage_identity import Acquisition, evaluate_storage_identity
from uci_monitor.storage_readiness import _IdentityEvaluation, _evaluate_bound


class SyntheticAuthority:
    def __init__(self):
        self.facts = frozenset(ContextFact)
        self.roles = [DirectoryRole.ANCESTOR, DirectoryRole.ANCESTOR, DirectoryRole.ARCHIVE]
        self.tags = [{Fact.SERVICE_CONTEXT, Fact.ID_MAPPING, Fact.POSIX_ACL} for _ in range(3)]
        self.calls = []

    def assess(self, role, expected, observation):
        self.calls.append(observation)
        sample = observation.access
        facts = tuple(WriteEvidence(sample, part, self.roles[part.index], tag)
                      for part in sample.observations for tag in self.tags[part.index])
        return ContextAssurance(role, expected, observation, self.facts, facts)


class AssessmentTests(unittest.TestCase):
    def setUp(self):
        self.ops = Script()
        self.addCleanup(self.assertFalse, self.ops.handles)
        self.policy = POLICY
        self.role = Role.COLLECTOR
        self.expected = EXPECTED
        self.authority = SyntheticAuthority()

    def observe(self):
        return acquire_storage_observation(self.policy, self.role, self.expected, operations=self.ops)

    def assess(self, observation=None):
        return assess_storage(self.policy, self.role, self.expected, observation or self.observe(),
                              authority=self.authority)

    def root(self):
        self.ops.tables = [ROOT] * 4
        for fd in (2, 3, 12, 13):
            self.ops.metadata[fd] = (*self.ops.metadata[fd][:3], (8, 1), 4)
            self.ops.mounts[fd] = 10

    def fallback(self):
        self.root()
        self.authority.roles[2] = DirectoryRole.FALLBACK
        for fd in (2, 3, 12, 13):
            self.ops.metadata[fd] = (stat.S_IFDIR | 0o755, 0, 0, (8, 1), 4)
        self.ops.answers[2, os.W_OK] = (-1, errno.EACCES)

    def readonly(self):
        self.ops.flags = 1
        self.ops.tables = [t.replace("fake rw", "fake ro") for t in self.ops.tables]

    def reasons(self, result):
        return [c.reason for c in result.report.checks]

    def ready(self, result):
        self.assertIs(result.report.readiness, Readiness.READY)
        self.assertIs(result.report.retry, Retry.NONE)
        self.assertCountEqual(self.reasons(result), [
            Reason.STORAGE_IDENTITY_VALID, Reason.DIRECTORY_SAFETY_VALID, Reason.CAPACITY_VALID])

    def access(self, result, index):
        return result.evidence.directory.components[index].access

    def test_dedicated(self):
        self.ready(self.assess())

    def test_root_backed(self):
        self.root()
        self.policy = replace(POLICY, mountpoint=Path("/"))
        self.ready(self.assess())

    def test_compressor(self):
        self.role = Role.COMPRESSOR
        self.ready(self.assess())

    def test_default_unavailable(self):
        obs = self.observe()
        r = assess_storage(POLICY, self.role, EXPECTED, obs)
        self.assertIs(obs.state, ObservationState.COHERENT)
        self.assertIs(r.report.readiness, Readiness.UNKNOWN)
        self.assertFalse(r.evidence.directory.context_verified)
        self.assertIsNone(self.access(r, 2))
        self.assertIn(Reason.CAPACITY_VALID, self.reasons(r))

    def test_missing_each_global_fact(self):
        obs = self.observe()
        for fact in ContextFact:
            with self.subTest(fact=fact):
                self.authority.facts = frozenset(ContextFact) - {fact}
                self.assertIs(self.assess(obs).report.readiness, Readiness.UNKNOWN)

    def test_missing_mapping(self):
        self.authority.tags[1].remove(Fact.ID_MAPPING)
        r = self.assess()
        self.assertFalse(r.evidence.directory.context_verified)
        self.assertIsNone(self.access(r, 0))

    def test_missing_service_context(self):
        self.authority.tags[2].remove(Fact.SERVICE_CONTEXT)
        self.assertIs(self.assess().report.readiness, Readiness.UNKNOWN)

    def test_explicit_conflict(self):
        self.authority.tags[0].add(Fact.CONFLICT)
        r = self.assess()
        self.assertFalse(r.evidence.directory.context_verified)
        self.assertIsNone(self.access(r, 2))

    def test_no_boolean_override(self):
        self.authority = Mock()
        self.authority.assess.return_value = True
        self.assertIs(self.assess().report.readiness, Readiness.UNKNOWN)

    def test_wrong_role(self):
        with self.assertRaises(ValueError):
            assess_storage(POLICY, Role.COMPRESSOR, EXPECTED, self.observe())

    def test_equal_policy_copy(self):
        with self.assertRaises(ValueError):
            assess_storage(replace(POLICY), self.role, EXPECTED, self.observe())

    def test_equal_identity_copy(self):
        with self.assertRaises(ValueError):
            assess_storage(POLICY, self.role, replace(EXPECTED), self.observe())

    def test_unrelated_observation(self):
        other = acquire_storage_observation(POLICY, self.role, EXPECTED, operations=Script())
        assurance = self.authority.assess(self.role, EXPECTED, other)
        self.authority = Mock()
        self.authority.assess.return_value = assurance
        self.assertIs(self.assess().report.readiness, Readiness.UNKNOWN)

    def test_assurance_role_binding(self):
        obs = self.observe()
        with self.assertRaises(ValueError):
            ContextAssurance(Role.COMPRESSOR, EXPECTED, obs, frozenset(ContextFact), ())

    def test_assurance_identity_binding(self):
        obs = self.observe()
        with self.assertRaises(ValueError):
            ContextAssurance(self.role, replace(EXPECTED), obs, frozenset(ContextFact), ())

    def test_foreign_component(self):
        obs = self.observe()
        other = acquire_storage_observation(POLICY, self.role, EXPECTED, operations=Script())
        assertion = self.authority.assess(self.role, EXPECTED, obs)
        with self.assertRaises(ValueError):
            replace(assertion, observation=other)

    def test_no_authority_final_association(self):
        self.authority.tags[1].add(Fact.FINAL_ASSOCIATION)
        with self.assertRaises(ValueError):
            self.assess()

    def test_wrong_leaf_role(self):
        self.authority.roles[2] = DirectoryRole.FALLBACK
        self.assertIs(self.assess().report.readiness, Readiness.UNKNOWN)

    def test_bad_assurance_types(self):
        obs = self.observe()
        for facts in (True, set(ContextFact), frozenset({"private"})):
            with self.assertRaises(ValueError):
                ContextAssurance(self.role, EXPECTED, obs, facts, ())

    def test_observed_stable_mismatch(self):
        self.expected = replace(EXPECTED, uid=3000)
        r = self.assess()
        self.assertEqual(self.reasons(r).count(Reason.SERVICE_IDENTITY_MISMATCH), 1)
        self.assertIs(r.report.retry, Retry.OPERATOR)
        self.assertFalse(self.authority.calls)

    def test_privilege_mismatch(self):
        for sample in self.ops.samples:
            sample.docs[::3] = [STATUS.replace(b"CapEff: 0", b"CapEff: 1")] * 2
        r = self.assess()
        self.assertEqual(self.reasons(r).count(Reason.SERVICE_PRIVILEGE_MISMATCH), 1)
        self.assertIs(r.report.readiness, Readiness.BLOCKED)

    def test_expected_invalid_once(self):
        self.expected = replace(EXPECTED, gid=0)
        self.assertEqual(self.reasons(self.assess()).count(Reason.SERVICE_IDENTITY_INVALID), 1)

    def test_invalid_expected_during_dispute(self):
        self.expected = replace(EXPECTED, uid=0)
        self.ops.uuids[-1] = str(UUID(int=7))
        r = self.assess()
        self.assertIsNone(r.evidence)
        self.assertEqual(self.reasons(r).count(Reason.SERVICE_IDENTITY_INVALID), 1)
        self.assertIs(r.report.retry, Retry.OPERATOR)

    def test_wrong_uuid(self):
        self.ops.uuids = [str(UUID(int=7))] * 2
        r = self.assess()
        self.assertIn(Reason.UUID_MISMATCH, self.reasons(r))
        self.assertNotIn(Reason.CAPACITY_VALID, self.reasons(r))
        self.assertIsNone(r.evidence.capacity.measurement)
        self.assertFalse(self.authority.calls)

    def test_missing_uuid(self):
        self.ops.uuids[1] = OSError(errno.EIO, "private")
        r = self.assess()
        self.assertIn(Reason.UUID_UNAVAILABLE, self.reasons(r))
        self.assertIs(r.report.readiness, Readiness.UNKNOWN)
        self.assertIsNone(self.access(r, 2))

    def test_fallback(self):
        self.fallback()
        r = self.assess()
        self.assertEqual(self.reasons(r).count(Reason.MOUNT_ABSENT), 1)
        self.assertIs(self.access(r, 2).write, Access.ADMIN_DENIED)
        self.assertNotIn(Reason.CAPACITY_VALID, self.reasons(r))
        self.assertIs(r.report.retry, Retry.AUTOMATIC)

    def test_fallback_writable(self):
        self.fallback()
        self.ops.answers[2, os.W_OK] = (0, 0)
        r = self.assess()
        self.assertIn(Reason.FALLBACK_WRITABLE, self.reasons(r))
        self.assertIs(r.report.retry, Retry.OPERATOR)

    def test_fallback_wrong_role(self):
        self.fallback()
        self.authority.roles[2] = DirectoryRole.ARCHIVE
        self.assertIsNone(self.access(self.assess(), 2))

    def test_intervening_mount(self):
        self.ops.tables = [ROOT + "30 10 8:3 / /example rw - ext4 other rw\n"] * 4
        for fd in (1, 2, 3, 11, 12, 13):
            self.ops.metadata[fd] = (*self.ops.metadata[fd][:3], (8, 3), 3 if fd % 10 == 1 else 4)
            self.ops.mounts[fd] = 30
        r = self.assess()
        self.assertIsNone(r.evidence)
        self.assertNotIn(Reason.FALLBACK_OWNER_INVALID, self.reasons(r))
        self.assertFalse(self.authority.calls)

    def test_ambiguous_mount(self):
        self.ops.tables = [ROOT + DATA + DATA.replace("20 10", "30 10")] * 4
        r = self.assess()
        self.assertIsNone(r.evidence)
        self.assertIs(r.report.readiness, Readiness.UNKNOWN)

    def test_missing_context_window(self):
        self.ops.samples[-1].docs[0] = PermissionError("private")
        r = self.assess()
        self.assertIsNone(r.evidence)
        self.assertFalse(self.authority.calls)
        self.assertIs(r.report.readiness, Readiness.UNKNOWN)

    def test_disputed_prefix(self):
        self.ops.uuids[1] = str(UUID(int=2))
        r = self.assess()
        self.assertEqual(len(r.observation.ancestors), 2)
        self.assertIsNone(r.evidence)
        self.assertEqual(self.reasons(r).count(Reason.EVIDENCE_INCONSISTENT), 1)
        self.assertFalse(self.authority.calls)
        self.assertNotIn(Reason.STORAGE_IDENTITY_VALID, self.reasons(r))

    def test_disputed_without_prefix(self):
        self.ops.namespaces[3] = (4, 9)
        r = self.assess()
        self.assertIsNone(r.evidence)
        self.assertEqual(r.observation.ancestors, ())
        self.assertIs(r.report.readiness, Readiness.UNKNOWN)

    def test_no_identity_for_discarded_observation(self):
        self.ops.uuids[1] = str(UUID(int=9))
        with patch("uci_monitor.storage_readiness.evaluate_storage_identity",
                   side_effect=AssertionError):
            self.assess()

    def test_exactly_once(self):
        with patch("uci_monitor.storage_readiness.evaluate_storage_identity",
                   wraps=evaluate_storage_identity) as evaluate:
            r = self.assess()
        evaluate.assert_called_once_with(POLICY, r.evidence.identity)
        self.ready(r)

    def test_exactly_once_fallback(self):
        self.fallback()
        with patch("uci_monitor.storage_readiness.evaluate_storage_identity",
                   wraps=evaluate_storage_identity) as evaluate:
            self.assess()
        self.assertEqual(evaluate.call_count, 1)

    def test_identity_binding(self):
        r = self.assess()
        e = r.evidence
        bound = _IdentityEvaluation(POLICY, e.identity, True)
        for policy, bundle in ((replace(POLICY), e), (POLICY, replace(e, identity=replace(e.identity))),
                               (POLICY, replace(e, consistent=False))):
            with self.assertRaises(ValueError):
                _evaluate_bound(policy, EXPECTED, bundle, bound)

    def test_no_report_override(self):
        r = self.assess()
        with self.assertRaises(TypeError):
            _evaluate_bound(POLICY, EXPECTED, r.evidence, r.report)
        with self.assertRaises(TypeError):
            _IdentityEvaluation(POLICY, r.evidence.identity, True, report=r.report)

    def test_finalized_access(self):
        r = self.assess()
        self.assertEqual(self.access(r, 2), DirectoryAccess(Access.ALLOWED, Access.ALLOWED,
                                                            Access.ALLOWED))
        self.assertIs(self.access(r, 0).write, Access.ADMIN_DENIED)

    def test_read_denied(self):
        self.ops.answers[2, os.R_OK] = (-1, errno.EACCES)
        self.assertIn(Reason.ACCESS_DENIED, self.reasons(self.assess()))

    def test_search_denied(self):
        self.ops.answers[2, os.X_OK] = (-1, errno.EACCES)
        self.assertIn(Reason.ACCESS_DENIED, self.reasons(self.assess()))

    def test_write_denied(self):
        self.ops.answers[2, os.W_OK] = (-1, errno.EACCES)
        self.assertIs(self.access(self.assess(), 2).write, Access.DENIED)

    def test_temporary_denial(self):
        self.ops.answers[2, os.W_OK] = (-1, errno.EACCES)
        self.authority.tags[2].add(Fact.TEMPORARY_WRITE_RESTRICTION)
        r = self.assess()
        self.assertIs(self.access(r, 2).write, Access.TEMPORARY_DENIED)
        self.assertIn(Reason.TEMPORARY_RESTRICTION, self.reasons(r))

    def test_unresolved_ancestor(self):
        self.authority.tags[1].remove(Fact.POSIX_ACL)
        r = self.assess()
        self.assertIs(self.access(r, 1).write, Access.DENIED)
        self.assertIs(r.report.readiness, Readiness.UNKNOWN)

    def test_erofs_is_not_admin(self):
        self.ops.answers[0, os.W_OK] = (-1, errno.EROFS)
        self.assertIs(self.access(self.assess(), 0).write, Access.DENIED)

    def test_conflicting_temporary_claim(self):
        self.authority.tags[2].add(Fact.TEMPORARY_WRITE_RESTRICTION)
        r = self.assess()
        self.assertIs(self.access(r, 2).write, Access.UNKNOWN)
        self.assertIs(r.report.readiness, Readiness.UNKNOWN)

    def test_unknown_probe(self):
        self.ops.answers[2, os.W_OK] = (-1, errno.EIO)
        self.assertIs(self.access(self.assess(), 2).write, Access.UNKNOWN)

    def test_no_probe_assurance_after_cleanup(self):
        self.ops.close_errors.add(3)
        r = self.assess()
        self.assertIsNone(r.evidence)
        self.assertFalse(self.authority.calls)

    def test_read_only(self):
        self.readonly()
        r = self.assess()
        self.assertIn(Check(Reason.FILESYSTEM_READ_ONLY, Readiness.BLOCKED,
                            Retry.AUTOMATIC), r.report.checks)
        self.assertIn(Reason.CAPACITY_VALID, self.reasons(r))

    def test_read_only_without_context(self):
        self.readonly()
        self.authority = None
        r = self.assess()
        self.assertIn(Reason.FILESYSTEM_READ_ONLY, self.reasons(r))

    def test_read_only_dispositions(self):
        for state in Readiness:
            for retry in Retry:
                if (state, retry) != (Readiness.BLOCKED, Retry.AUTOMATIC):
                    with self.assertRaises(ValueError):
                        Check(Reason.FILESYSTEM_READ_ONLY, state, retry)

    def test_read_only_wrong_uuid(self):
        self.readonly()
        self.ops.uuids = [str(UUID(int=9))] * 2
        self.assertNotIn(Reason.FILESYSTEM_READ_ONLY, self.reasons(self.assess()))

    def test_read_only_fallback(self):
        self.fallback()
        self.readonly()
        self.assertNotIn(Reason.FILESYSTEM_READ_ONLY, self.reasons(self.assess()))

    def test_read_only_disputed(self):
        self.ops.flags = 1
        self.assertNotIn(Reason.FILESYSTEM_READ_ONLY, self.reasons(self.assess()))

    def test_capacity_shortages(self):
        self.policy = replace(POLICY, minimum_available_bytes=2**24, minimum_available_inodes=100)
        self.readonly()
        reasons = self.reasons(self.assess())
        for reason in (Reason.CAPACITY_BYTES_LOW, Reason.CAPACITY_INODES_LOW, Reason.FILESYSTEM_READ_ONLY):
            self.assertEqual(reasons.count(reason), 1)

    def test_capacity_absent(self):
        self.ops.errors["sample"] = PermissionError(errno.EACCES, "private")
        r = self.assess()
        self.assertIsNone(r.evidence.capacity.measurement)
        self.assertEqual(self.reasons(r).count(Reason.EVIDENCE_UNAVAILABLE), 1)
        self.assertIn(Reason.DIRECTORY_SAFETY_VALID, self.reasons(r))
        self.assertIs(r.report.readiness, Readiness.UNKNOWN)

    def test_missing_capacity_with_bad_owner(self):
        self.ops.errors["sample"] = PermissionError(errno.EACCES, "private")
        for fd in (2, 3, 12, 13):
            self.ops.metadata[fd] = (stat.S_IFDIR | 0o700, 500, EXPECTED.gid, (8, 2), 2)
        r = self.assess()
        self.assertIn(Reason.ARCHIVE_OWNER_MISMATCH, self.reasons(r))
        self.assertIs(r.report.retry, Retry.OPERATOR)

    def test_repeated_cleanup_failures(self):
        self.ops.close_errors.update((3, 13))
        r = self.assess()
        self.assertEqual(self.reasons(r).count(Reason.ACQUISITION_CLEANUP_FAILED), 2)
        self.assertIs(r.report.retry, Retry.OPERATOR)

    def test_repeated_uuid_failures(self):
        self.ops.uuids = [OSError(errno.ENOTTY, "private")] * 2
        r = self.assess()
        self.assertEqual(self.reasons(r).count(Reason.NATIVE_FACILITY_UNSUPPORTED), 2)
        self.assertIs(r.report.retry, Retry.OPERATOR)

    def test_encoding_disposition(self):
        self.ops.samples[0].docs[0] = b"\xff\n"
        self.assertIn(Check(Reason.EVIDENCE_UNAVAILABLE, Readiness.UNKNOWN,
                            Retry.OPERATOR), self.assess().report.checks)

    def test_precedence(self):
        self.readonly()
        for sample in self.ops.samples:
            sample.docs[::3] = [STATUS.replace(b"CapEff: 0", b"CapEff: 1")] * 2
        r = self.assess()
        self.assertIn(Reason.FILESYSTEM_READ_ONLY, self.reasons(r))
        self.assertIn(Reason.SERVICE_PRIVILEGE_MISMATCH, self.reasons(r))
        self.assertEqual((r.report.readiness, r.report.retry), (Readiness.BLOCKED, Retry.OPERATOR))

    def test_frozen(self):
        r = self.assess()
        with self.assertRaises(FrozenInstanceError):
            r.report = None
        with self.assertRaises(ValueError):
            replace(r, evidence=None)
        with self.assertRaises(ValueError):
            StorageAcquisition(r.observation, None, r.report)

    def test_sanitized(self):
        self.ops.errors["sample"] = OSError(errno.EIO, "private")
        r = self.assess()
        self.assertNotIn("private", repr(r.report))
        self.assertNotIn(str(POLICY.archive_directory), repr(r))

    def test_isolation(self):
        with ExitStack() as guards:
            for name in ("os.open", "os.close", "os.stat", "os.fstat", "os.read", "os.write",
                         "os.statvfs", "os.fstatvfs", "fcntl.fcntl", "fcntl.ioctl",
                         "subprocess.Popen", "socket.socket", "ctypes.CDLL", "threading.get_native_id"):
                guards.enter_context(patch(name, side_effect=AssertionError(name)))
            self.ready(self.assess())

    def test_missing_archive_permissions(self):
        self.authority.tags[2].remove(Fact.POSIX_ACL)
        r = self.assess()
        self.assertIs(r.report.readiness, Readiness.UNKNOWN)
        self.assertFalse(r.evidence.directory.context_verified)

    def test_missing_fallback_acl(self):
        self.fallback()
        self.authority.tags[2].remove(Fact.POSIX_ACL)
        r = self.assess()
        self.assertIs(self.access(r, 2).write, Access.DENIED)
        self.assertIn(Reason.ACCESS_UNAVAILABLE, self.reasons(r))

    def test_temporary_ancestor_denial(self):
        self.authority.tags[1].add(Fact.TEMPORARY_WRITE_RESTRICTION)
        r = self.assess()
        self.assertIs(self.access(r, 1).write, Access.TEMPORARY_DENIED)
        self.assertIs(r.report.readiness, Readiness.UNKNOWN)

    def test_independent_access_failures(self):
        for mode in (os.R_OK, os.W_OK, os.X_OK):
            self.ops.answers[2, mode] = (-1, errno.EACCES)
        self.assertEqual(self.reasons(self.assess()).count(Reason.ACCESS_DENIED), 3)

    def test_capacity_error_and_identity_violation(self):
        self.ops.uuids = [str(UUID(int=3))] * 2
        self.ops.errors["sample"] = OSError(errno.EIO, "private")
        r = self.assess()
        self.assertIn(Reason.UUID_MISMATCH, self.reasons(r))
        self.assertEqual(self.reasons(r).count(Reason.EVIDENCE_UNAVAILABLE), 1)

    def test_read_only_preserves_directory_violation(self):
        self.readonly()
        self.ops.answers[2, os.W_OK] = (-1, errno.EROFS)
        r = self.assess()
        self.assertIn(Reason.ACCESS_DENIED, self.reasons(r))
        self.assertIn(Reason.FILESYSTEM_READ_ONLY, self.reasons(r))
        self.assertNotIn(Reason.ADMINISTRATIVE_DENIAL, self.reasons(r))

    def test_malformed_flags(self):
        self.ops.flags = False
        r = self.assess()
        self.assertIn(Reason.CAPACITY_EVIDENCE_INVALID, self.reasons(r))
        self.assertNotIn(Reason.FILESYSTEM_READ_ONLY, self.reasons(r))
        self.assertIs(r.report.retry, Retry.OPERATOR)

    def test_stable_filesystem_identity_projection(self):
        for sample in self.ops.samples:
            sample.docs[::3] = [STATUS.replace(b"Uid: 1100", b"Uid: 1101")] * 2
        r = self.assess()
        self.assertEqual(r.evidence.directory.observed_identity, EXPECTED)
        self.assertEqual(self.reasons(r).count(Reason.SERVICE_IDENTITY_MISMATCH), 1)
        self.assertFalse(r.evidence.directory.context_verified)

    def test_unavailable_authority_response(self):
        self.authority = Mock()
        self.authority.assess.return_value = None
        self.assertIs(self.assess().report.readiness, Readiness.UNKNOWN)

    def test_no_acquisition_during_assembly(self):
        obs = self.observe()
        before = list(self.ops.events)
        self.ready(self.assess(obs))
        self.assertEqual(self.ops.events, before)

    def test_writable_ancestor_without_leaf_assurance(self):
        self.ops.answers[1, os.W_OK] = (0, 0)
        self.authority.tags[2].clear()
        r = self.assess()
        self.assertEqual(len(r.observation.access.observations), 2)
        self.assertIsNone(self.access(r, 2))
        self.assertEqual(self.reasons(r).count(Reason.ANCESTOR_WRITABLE), 1)
        self.assertIs(r.report.retry, Retry.OPERATOR)

    def test_search_denial_with_later_conflict_configured(self):
        self.ops.answers[1, os.X_OK] = (-1, errno.EACCES)
        self.authority.tags[2].add(Fact.CONFLICT)
        r = self.assess()
        self.assertEqual(len(r.observation.access.observations), 2)
        self.assertIsNone(self.access(r, 2))
        self.assertIn(Reason.ACCESS_DENIED, self.reasons(r))

    def test_later_probe_after_unsafe_ancestor_is_impossible(self):
        sample = self.observe().access
        root, parent, leaf = sample.observations
        for unsafe in (replace(parent, write=Probe.ALLOWED), replace(parent, search=Probe.DENIED)):
            with self.assertRaises(ValueError):
                replace(sample, observations=(root, unsafe, leaf))

    def test_conflicting_leaf_with_partial_context(self):
        self.authority.tags[2].add(Fact.CONFLICT)
        r = self.assess()
        self.assertFalse(r.evidence.directory.context_verified)
        self.assertTrue(all(p.access is None for p in r.evidence.directory.components))
        self.assertIs(r.report.readiness, Readiness.UNKNOWN)

    def test_no_global_assurance_for_unsafe_probe(self):
        self.ops.answers[1, os.W_OK] = (0, 0)
        self.authority.facts = frozenset()
        r = self.assess()
        self.assertNotIn(Reason.ANCESTOR_WRITABLE, self.reasons(r))
        self.assertIs(r.report.readiness, Readiness.UNKNOWN)

    def test_empty_assurance(self):
        self.authority.tags = [set(), set(), set()]
        r = self.assess()
        self.assertFalse(r.evidence.directory.context_verified)
        self.assertIs(r.report.readiness, Readiness.UNKNOWN)

    def test_empty_assurance_cannot_rebind(self):
        self.authority.tags = [set(), set(), set()]
        obs = self.observe()
        assertion = self.authority.assess(self.role, EXPECTED, obs)
        other = acquire_storage_observation(POLICY, self.role, EXPECTED, operations=Script())
        with self.assertRaises(ValueError):
            replace(assertion, observation=other)

    def test_no_access_after_stable_rejection(self):
        self.expected = replace(EXPECTED, uid=2000)
        r = self.assess()
        self.assertIsNone(r.observation.access)
        self.assertFalse(self.authority.calls)
        self.assertFalse(r.evidence.directory.context_verified)

    def test_missing_provisioned_leaf(self):
        self.root()
        self.ops.errors = {fd: FileNotFoundError(errno.ENOENT, "private") for fd in (2, 12)}
        r = self.assess()
        self.assertIn(Reason.MOUNT_ABSENT, self.reasons(r))
        self.assertIn(Reason.DIRECTORY_MISSING, self.reasons(r))
        self.assertIs(r.report.retry, Retry.OPERATOR)
        self.assertFalse(self.authority.calls)

    def test_inaccessible_fallback(self):
        self.root()
        self.ops.errors = {fd: PermissionError(errno.EACCES, "private") for fd in (2, 12)}
        r = self.assess()
        self.assertIn(Reason.MOUNT_ABSENT, self.reasons(r))
        self.assertNotIn(Reason.DIRECTORY_MISSING, self.reasons(r))
        self.assertIs(r.report.retry, Retry.AUTOMATIC)
        self.assertFalse(self.authority.calls)

    def test_present_fallback_without_readable_handle(self):
        self.fallback()
        self.ops.errors = {fd: PermissionError(errno.EACCES, "private") for fd in (3, 13)}
        r = self.assess()
        self.assertIs(self.access(r, 2).write, Access.ADMIN_DENIED)
        self.assertIsNone(r.evidence.capacity.measurement)

    def test_intervening_mount_unsafe_ancestor(self):
        self.ops.tables = [ROOT + "30 10 8:3 / /example rw - ext4 other rw\n"] * 4
        for fd in (1, 11):
            self.ops.metadata[fd] = (stat.S_IFDIR | 0o777, 0, 0, (8, 3), 3)
            self.ops.mounts[fd] = 30
        r = self.assess()
        self.assertIn(Reason.MOUNT_ABSENT, self.reasons(r))
        self.assertIn(Reason.ANCESTOR_WRITABLE, self.reasons(r))
        self.assertNotIn(Reason.FALLBACK_WRITABLE, self.reasons(r))
        self.assertIsNone(r.evidence)

    def test_unavailable_capacity_error_ownership(self):
        for code, reason in ((errno.EIO, Reason.EVIDENCE_UNAVAILABLE),
                             (errno.ENOSYS, Reason.NATIVE_FACILITY_UNSUPPORTED),
                             (errno.EOVERFLOW, Reason.CAPACITY_EVIDENCE_INVALID)):
            with self.subTest(code=code):
                ops = Script()
                ops.errors["sample"] = OSError(code, "private")
                obs = acquire_storage_observation(POLICY, self.role, EXPECTED, operations=ops)
                r = self.assess(obs)
                self.assertIs(obs.state, ObservationState.INCOMPLETE)
                self.assertIs(r.report.readiness, Readiness.UNKNOWN)
                self.assertEqual(self.reasons(r).count(reason), 1)
                self.assertEqual(self.reasons(r).count(Reason.EVIDENCE_UNAVAILABLE),
                                 int(reason is Reason.EVIDENCE_UNAVAILABLE))
                self.assertIn(Reason.DIRECTORY_SAFETY_VALID, self.reasons(r))
                self.assertNotIn(Reason.CAPACITY_VALID, self.reasons(r))
                self.assertFalse(ops.handles)

    def test_missing_sample_and_independent_access_failure(self):
        self.ops.errors["sample"] = OSError(errno.EIO, "private")
        self.ops.answers[2, os.R_OK] = (-1, errno.EACCES)
        r = self.assess()
        self.assertEqual(self.reasons(r).count(Reason.EVIDENCE_UNAVAILABLE), 1)
        self.assertIn(Reason.ACCESS_DENIED, self.reasons(r))
        self.assertIs(r.report.readiness, Readiness.BLOCKED)

    def test_invalid_expected_precludes_coherent(self):
        self.expected = replace(EXPECTED, uid=0)
        r = self.assess()
        self.assertIs(r.observation.state, ObservationState.INCOMPLETE)
        self.assertEqual(self.reasons(r).count(Reason.SERVICE_IDENTITY_INVALID), 1)
        self.assertIs(r.report.retry, Retry.OPERATOR)

    def test_invalid_expected_unavailable(self):
        self.expected = replace(EXPECTED, supplementary_gids=(0,))
        self.ops.samples[0].docs[0] = PermissionError("private")
        r = self.assess()
        self.assertIs(r.observation.state, ObservationState.UNAVAILABLE)
        self.assertEqual(self.reasons(r).count(Reason.SERVICE_IDENTITY_INVALID), 1)
        self.assertIs(r.report.retry, Retry.OPERATOR)

    def test_filesystem_id_mismatch_and_privilege(self):
        status = STATUS.replace(b"1100\nGid", b"1111\nGid").replace(b"CapEff: 0", b"CapEff: 1")
        for sample in self.ops.samples:
            sample.docs[::3] = [status] * 2
        r = self.assess()
        self.assertEqual(r.evidence.directory.observed_identity.uid, 1111)
        self.assertEqual(self.reasons(r).count(Reason.SERVICE_IDENTITY_MISMATCH), 1)
        self.assertEqual(self.reasons(r).count(Reason.SERVICE_PRIVILEGE_MISMATCH), 1)
        self.assertIs(r.report.retry, Retry.OPERATOR)

    def test_independent_repeated_failures(self):
        self.ops.uuids = [OSError(errno.ENOTTY, "private")] * 2
        self.ops.close_errors.update((3, 13))
        r = self.assess()
        for reason in (Reason.NATIVE_FACILITY_UNSUPPORTED, Reason.ACQUISITION_CLEANUP_FAILED):
            self.assertEqual(self.reasons(r).count(reason), 2)
        self.assertIs(r.report.retry, Retry.OPERATOR)

    def unsafe_prefix(self):
        for fd in (1, 11):
            self.ops.metadata[fd] = (stat.S_IFDIR | 0o777, 0, 0, (8, 1), 3)
        self.ops.tables[-1] = ROOT + DATA.replace("rw", "ro", 1)

    def test_unsafe_prefix_with_leaf_dispute(self):
        self.unsafe_prefix()
        with patch("uci_monitor.storage_readiness.evaluate_storage_identity",
                   side_effect=AssertionError):
            r = self.assess()
        self.assertEqual(len(r.observation.ancestors), 2)
        self.assertTrue(all(p.access is None and p.path != POLICY.archive_directory
                            for p in r.observation.ancestors))
        self.assertIsNone(r.observation.credentials)
        self.assertIsNone(r.evidence)
        self.assertFalse(self.authority.calls)
        self.assertEqual(self.reasons(r).count(Reason.ANCESTOR_WRITABLE), 1)
        self.assertIn(Reason.EVIDENCE_INCONSISTENT, self.reasons(r))
        self.assertEqual((r.report.readiness, r.report.retry), (Readiness.BLOCKED, Retry.OPERATOR))

    def assert_no_prefix(self):
        r = self.assess()
        self.assertFalse(r.observation.ancestors)
        self.assertIsNone(r.evidence)
        self.assertNotIn(Reason.ANCESTOR_WRITABLE, self.reasons(r))
        self.assertIsNot(r.report.readiness, Readiness.READY)

    def test_prefix_namespace_change(self):
        self.unsafe_prefix()
        self.ops.namespaces[2:4] = [(4, 9)] * 2
        self.assert_no_prefix()

    def test_prefix_credentials_change(self):
        self.unsafe_prefix()
        self.ops.samples[-1].threads = [90] * 3
        self.assert_no_prefix()

    def test_prefix_cleanup_failure(self):
        self.unsafe_prefix()
        self.ops.close_errors.add(11)
        self.assert_no_prefix()

    def test_result_substitution(self):
        r = self.assess()
        other = acquire_storage_observation(POLICY, self.role, EXPECTED, operations=Script())
        with self.assertRaises(ValueError):
            replace(r, observation=other)
        with self.assertRaises(ValueError):
            replace(r, evidence=replace(r.evidence))
        with self.assertRaises(ValueError):
            replace(r, report=Report(r.report.checks))

    def test_no_affirmative_report_without_bundle(self):
        self.ops.close_errors.add(3)
        r = self.assess()
        self.assertIsNone(r.evidence)
        affirmative = Report((Check(Reason.CAPACITY_VALID, Readiness.READY, Retry.NONE),))
        with self.assertRaises(ValueError):
            replace(r, report=affirmative)

    def test_bound_identity_replacement_recomputes(self):
        r = self.assess()
        bound = _IdentityEvaluation(POLICY, r.evidence.identity, True)
        policy = replace(POLICY, filesystem_uuid=str(UUID(int=7)))
        with patch("uci_monitor.storage_readiness.evaluate_storage_identity",
                   wraps=evaluate_storage_identity) as evaluate:
            other = replace(bound, policy=policy)
        evaluate.assert_called_once_with(policy, r.evidence.identity)
        self.assertIs(other.report.readiness, Readiness.BLOCKED)
        with self.assertRaises(ValueError):
            _evaluate_bound(POLICY, EXPECTED, r.evidence, other)
        with self.assertRaises((TypeError, ValueError)):
            replace(bound, report=other.report)
