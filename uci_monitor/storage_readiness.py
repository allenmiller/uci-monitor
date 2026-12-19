"""Pure storage assessment. A report grants no authority to start a service."""

from dataclasses import dataclass, field

from .deployment import Check, DeploymentPolicy, Readiness, Reason, Report, Retry
from .directory_safety import (
    ComponentStatus, DirectorySafetyEvidence, ServiceIdentity, _directory_checks,
)
from .storage_capacity import CapacityEvidence, _capacity_report
from .storage_identity import Acquisition, StorageIdentityEvidence, evaluate_storage_identity


@dataclass(frozen=True, repr=False)
class StorageEvidence:
    """One observation window, or only an explicitly revalidated ancestor prefix.

    A positive count attests to fresh root-first components, their associations
    and the service context observations used for those components.
    """

    identity: StorageIdentityEvidence
    directory: DirectorySafetyEvidence
    capacity: CapacityEvidence
    consistent: bool
    revalidated_ancestors: int = 0

    def __post_init__(self):
        count = self.revalidated_ancestors
        if (not isinstance(self.identity, StorageIdentityEvidence)
                or not isinstance(self.directory, DirectorySafetyEvidence)
                or not isinstance(self.capacity, CapacityEvidence)
                or type(self.consistent) is not bool or type(count) is not int or count < 0):
            raise ValueError("Invalid storage evidence")
        if not count:
            return
        directory = self.directory
        ancestors = tuple(reversed(directory.archive_directory.parents))
        if (self.consistent or directory.acquisition is Acquisition.UNAVAILABLE
                or count > min(len(ancestors), len(directory.components))):
            raise ValueError("Invalid revalidated ancestor prefix")
        for path, component in zip(ancestors, directory.components[:count]):
            if (component.path != path or component.status is not ComponentStatus.PRESENT
                    or component.metadata.mount_id is None):
                raise ValueError("Invalid revalidated ancestor prefix")


@dataclass(frozen=True, repr=False)
class _IdentityEvaluation:
    """Compute once from these exact inputs. A caller cannot supply the report."""

    policy: DeploymentPolicy
    storage: StorageIdentityEvidence
    consistent: bool
    report: Report = field(init=False)

    def __post_init__(self):
        if type(self.consistent) is not bool:
            raise ValueError("Invalid storage consistency")
        object.__setattr__(self, "report", evaluate_storage_identity(self.policy, self.storage))

    def bound_report(self, policy, storage, consistent):
        if policy is not self.policy or storage is not self.storage or consistent is not self.consistent:
            raise ValueError("Unrelated storage identity evaluation")
        return self.report


def evaluate_storage_readiness(policy: DeploymentPolicy, expected_identity: ServiceIdentity,
                               evidence: StorageEvidence) -> Report:
    """Own identity findings once. Retain repeated independent subsystem findings."""
    evaluation = _IdentityEvaluation(policy, evidence.identity, evidence.consistent)
    structural, capacity = _evaluate_bound(policy, expected_identity, evidence, evaluation)
    return Report(structural + capacity)


def _evaluate_bound(policy, expected_identity, evidence, evaluation):
    """Keep capacity findings separate so a provider can own its unavailable sample."""
    storage = evidence.identity
    if type(evaluation) is not _IdentityEvaluation:
        raise TypeError("Expected bound identity evaluation")
    identity = evaluation.bound_report(policy, storage, evidence.consistent)
    if not evidence.consistent:
        # No identity result, archive observation or capacity sample survives
        # a disputed window. Only an independently attested prefix is usable.
        checks = [Check(Reason.EVIDENCE_INCONSISTENT, Readiness.UNKNOWN, Retry.AUTOMATIC)]
        checks.extend(_directory_checks(
            policy, expected_identity, storage, evidence.directory, identity,
            revalidated_count=evidence.revalidated_ancestors,
        ))
        return tuple(checks), ()

    checks = list(identity.checks)
    checks.extend(_directory_checks(policy, expected_identity, storage, evidence.directory,
                                    identity))
    capacity = ()
    if identity.readiness is Readiness.READY:
        capacity = _capacity_report(policy, storage, evidence.capacity).checks
    return tuple(checks), capacity
