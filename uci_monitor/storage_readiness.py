"""Pure storage assessment. A report grants no authority to start a service."""

from dataclasses import dataclass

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


def evaluate_storage_readiness(policy: DeploymentPolicy, expected_identity: ServiceIdentity,
                               evidence: StorageEvidence) -> Report:
    """Own identity findings once. Retain repeated independent subsystem findings."""
    storage = evidence.identity
    identity = evaluate_storage_identity(policy, storage)
    if not evidence.consistent:
        # No identity result, archive observation or capacity sample survives
        # a disputed window. Only an independently attested prefix is usable.
        checks = [Check(Reason.EVIDENCE_INCONSISTENT, Readiness.UNKNOWN, Retry.AUTOMATIC)]
        checks.extend(_directory_checks(
            policy, expected_identity, storage, evidence.directory, identity,
            revalidated_count=evidence.revalidated_ancestors,
        ))
        return Report(tuple(checks))

    checks = list(identity.checks)
    checks.extend(_directory_checks(policy, expected_identity, storage, evidence.directory,
                                    identity))
    if identity.readiness is Readiness.READY:
        checks.extend(_capacity_report(policy, storage, evidence.capacity).checks)
    return Report(tuple(checks))
