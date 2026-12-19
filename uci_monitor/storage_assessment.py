"""Assemble finalized observations without native operations or startup authority."""

from dataclasses import InitVar, dataclass, field, replace
from enum import Enum
from typing import FrozenSet, Optional, Protocol, Tuple

from .deployment import Check, DeploymentPolicy, Readiness, Reason, Report, Retry, Role
from .directory_safety import (
    Access, ComponentStatus, DirectoryAccess, DirectorySafetyEvidence, ServiceIdentity, _components,
)
from .linux_access import Corroboration, DirectoryRole, WriteEvidence, classify_write
from .linux_capacity import _FAILURES as _CAPACITY_FAILURES
from .linux_storage import (
    ObservationState, StorageObservation, _access_bound, _exposed_fallback, _snapshot,
)
from .storage_capacity import CapacityEvidence
from .storage_identity import Acquisition, parse_mountinfo
from .storage_readiness import StorageEvidence, _IdentityEvaluation, _evaluate_bound


class ContextFact(Enum):
    SERVICE_INVOCATION = "service_invocation"
    EXECUTION_CREDENTIALS = "execution_credentials"
    MOUNT_NAMESPACE = "mount_namespace"
    USER_NAMESPACE = "user_namespace"
    PROCFS_PROVENANCE = "procfs_provenance"
    UID_MAPPING = "uid_mapping"
    GID_MAPPING = "gid_mapping"
    SERVICE_RESTRICTIONS = "service_restrictions"


@dataclass(frozen=True, repr=False)
class ContextAssurance:
    """Independent facts about this invocation and its exact component samples."""

    role: Role
    expected: ServiceIdentity
    observation: StorageObservation
    facts: FrozenSet[ContextFact]
    components: Tuple[WriteEvidence, ...]
    # Preserve the original binding across dataclasses.replace, even without
    # component facts. This guards accidental reuse, not a malicious issuer.
    _source: Optional[StorageObservation] = field(default=None, compare=False, kw_only=True)

    def __post_init__(self):
        if self._source is None:
            object.__setattr__(self, "_source", self.observation)
        if (self._source is not self.observation or type(self.observation) is not StorageObservation
                or self.role is not self.observation.role or self.expected is not self.observation.expected
                or type(self.facts) is not frozenset or any(type(f) is not ContextFact for f in self.facts)
                or type(self.components) is not tuple
                or any(type(e) is not WriteEvidence or e.sample is not self.observation.access
                       or e.fact is Corroboration.FINAL_ASSOCIATION for e in self.components)):
            raise ValueError("Invalid context assurance")


class ContextAuthority(Protocol):
    def assess(self, role: Role, expected: ServiceIdentity,
               observation: StorageObservation) -> Optional[ContextAssurance]:
        """Absent or insufficient independent evidence cannot establish context."""
        ...


_ASSEMBLED = object()


@dataclass(frozen=True, repr=False)
class StorageAcquisition:
    """One assessment, including coordinator findings exactly once in report."""

    observation: StorageObservation
    evidence: Optional[StorageEvidence]
    report: Report
    _assembled: InitVar[object] = None

    def __post_init__(self, _assembled):
        if (_assembled is not _ASSEMBLED or type(self.observation) is not StorageObservation
                or type(self.report) is not Report):
            raise ValueError("Storage assessment requires finalized assembly")
        e = self.evidence
        if e is None:
            if self.report.readiness is Readiness.READY:
                raise ValueError("Missing storage evidence")
        elif (type(e) is not StorageEvidence or self.observation.identity is None
              or e.identity is not self.observation.identity.evidence or not e.consistent
              or (self.report.readiness is Readiness.READY and (
                  self.observation.state is not ObservationState.COHERENT
                  or not e.directory.context_verified or self.observation.capacity is None
                  or e.capacity is not self.observation.capacity.evidence))):
            raise ValueError("Unbound storage evidence")


def _leaf_role(policy, observation, identity):
    if identity.readiness is Readiness.READY:
        return DirectoryRole.ARCHIVE
    if any(c.reason is Reason.MOUNT_ABSENT for c in identity.checks):
        # d.4b already compared all four relevant snapshots. Apply its exact
        # exposure rule to the retained representative and finalized walk.
        storage = observation.identity.evidence
        snapshot = _snapshot(storage.mountinfo, policy.archive_directory, storage.effective_mount_id)
        if _exposed_fallback(policy, observation.directory, (snapshot,)):
            return DirectoryRole.FALLBACK
    return None


def _directory(observation, leaf_role, authority):
    walk = observation.directory
    sample = observation.access
    credentials = observation.credentials
    observed = ServiceIdentity(credentials.uid.filesystem, credentials.gid.filesystem,
                               credentials.supplementary_gids)
    base = replace(walk.evidence, observed_identity=observed)
    if (leaf_role is None or authority is None or sample is None or not sample.observations
            or not walk.consistent or not _access_bound(sample, walk)
            or sample.credentials.findings or sample.credentials.credentials != credentials):
        return base
    assurance = authority.assess(observation.role, observation.expected, observation)
    if (type(assurance) is not ContextAssurance or assurance.observation is not observation
            or assurance.facts != frozenset(ContextFact)):
        return base

    # A writable ancestor or denied search terminates the native sample.
    # AccessAcquisition rejects later probes. Require assurance for the
    # observed chain only, never for unobserved descendants.
    components = list(base.components)
    for part in sample.observations:
        role = DirectoryRole.ANCESTOR if part.read is None else leaf_role
        facts = tuple(e for e in assurance.components if e.component is part)
        tags = {e.fact for e in facts}
        # Protected directories need ACL corroboration to classify a denial
        # as administrative. Without it an observed denial stays unresolved.
        if (any(e.role is not role for e in facts) or Corroboration.CONFLICT in tags
                or (role is DirectoryRole.ARCHIVE and Corroboration.POSIX_ACL not in tags)
                or not {Corroboration.SERVICE_CONTEXT, Corroboration.ID_MAPPING} <= tags):
            return base
        final = WriteEvidence(sample, part, role, Corroboration.FINAL_ASSOCIATION)
        write = classify_write(sample, part.index, facts + (final,), finalized=walk)
        access = DirectoryAccess(part.search.access, part.read.access if part.read else Access.UNKNOWN,
                                 write)
        components[part.index] = replace(components[part.index], access=access)
    return replace(base, components=tuple(components), context_verified=True)


def _without_bundle(observation):
    checks = list(observation.findings)
    if observation.ancestors:
        # No identity, leaf, credentials or access survived. Use only the
        # already revalidated structural prefix. Never create dummy mounts.
        prefix = DirectorySafetyEvidence(Acquisition.INCOMPLETE, observation.policy.archive_directory,
                                         None, False, observation.ancestors)
        checks.extend(_components(observation.policy, observation.expected, prefix, (), False,
                                  False, prefix_count=len(observation.ancestors)))
    return StorageAcquisition(observation, None, Report(tuple(checks)), _assembled=_ASSEMBLED)


def _unexposed(observation, identity):
    """Keep associated ancestor checks and explicit absence, never leaf metadata."""
    directory = observation.directory.evidence
    terminal = directory.components[-1]
    count = len(directory.components)
    if terminal.path == directory.archive_directory and terminal.status is ComponentStatus.PRESENT:
        count -= 1
    mounts = parse_mountinfo(observation.identity.evidence.mountinfo)
    structural = _components(observation.policy, observation.expected, directory, mounts,
                             False, False, prefix_count=count)
    checks = observation.findings + identity.checks + tuple(structural)
    return StorageAcquisition(observation, None, Report(checks), _assembled=_ASSEMBLED)


def assess_storage(policy: DeploymentPolicy, role: Role, expected: ServiceIdentity,
                   observation: StorageObservation, *,
                   authority: Optional[ContextAuthority] = None) -> StorageAcquisition:
    """Assess the exact finalized request. No implicit acquisition or default trust."""
    if (type(observation) is not StorageObservation or policy is not observation.policy
            or role is not observation.role or expected is not observation.expected):
        raise ValueError("Unrelated storage request")
    if observation.state in (ObservationState.UNAVAILABLE, ObservationState.DISPUTED):
        return _without_bundle(observation)

    storage = observation.identity.evidence
    evaluation = _IdentityEvaluation(policy, storage, True)
    identity = evaluation.bound_report(policy, storage, True)
    leaf_role = _leaf_role(policy, observation, identity)
    if leaf_role is None and any(c.reason is Reason.MOUNT_ABSENT for c in identity.checks):
        return _unexposed(observation, identity)
    directory = _directory(observation, leaf_role, authority)
    capacity = observation.capacity if leaf_role is DirectoryRole.ARCHIVE else None
    if capacity is not None and not capacity.matches_finalized_walk(observation.directory):
        raise ValueError("Unbound capacity observation")
    # Explicit absence marker only. No counter or restriction is inferred.
    counters = (capacity.evidence if capacity is not None else
                CapacityEvidence(Acquisition.UNAVAILABLE, policy.archive_directory, True))
    bundle = StorageEvidence(storage, directory, counters, True)
    structural, capacity_checks = _evaluate_bound(policy, expected, bundle, evaluation)
    checks = list(observation.findings)
    for check in structural:
        # The coordinator owns the complete execution profile, including
        # mismatches invisible in a projection to filesystem IDs alone.
        if (check.reason in (Reason.SERVICE_IDENTITY_INVALID, Reason.SERVICE_IDENTITY_MISMATCH)
                and any(c.reason is check.reason for c in observation.findings)):
            continue
        checks.append(check)
    # With verified identity a missing sample always has a provider failure
    # today. Retain the portable marker if that contract ever changes.
    if capacity is not None or not any(c.reason in _CAPACITY_FAILURES for c in observation.findings):
        checks.extend(capacity_checks)
    if capacity is not None and capacity.read_only:
        checks.append(Check(Reason.FILESYSTEM_READ_ONLY, Readiness.BLOCKED, Retry.AUTOMATIC))
    return StorageAcquisition(observation, bundle, Report(tuple(checks)), _assembled=_ASSEMBLED)
