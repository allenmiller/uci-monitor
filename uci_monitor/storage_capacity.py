"""Evaluate supplied filesystem capacity only. No observation or startup authority."""

from dataclasses import dataclass, fields
from pathlib import Path
from typing import Optional, Tuple

from .deployment import Check, DeploymentPolicy, Readiness, Reason, Report, Retry
from .storage_identity import Acquisition, StorageIdentityEvidence, evaluate_storage_identity


@dataclass(frozen=True, repr=False)
class CapacityMeasurement:
    """Raw integer counters. Evaluate ranges only after verifying their source."""

    fragment_size: int
    total_blocks: int
    free_blocks: int
    available_blocks: int
    total_inodes: int
    free_inodes: int
    available_inodes: int

    def __post_init__(self):
        if any(type(getattr(self, field.name)) is not int for field in fields(self)):
            raise ValueError("Expected integer capacity counters")

    @property
    def total_bytes(self):
        return self.total_blocks * self.fragment_size

    @property
    def free_bytes(self):
        return self.free_blocks * self.fragment_size

    @property
    def available_bytes(self):
        return self.available_blocks * self.fragment_size


@dataclass(frozen=True, repr=False)
class CapacityEvidence:
    """One acquisition window in the storage observation's mount namespace."""

    acquisition: Acquisition
    archive_directory: Path
    consistent: bool
    mount_id: Optional[int] = None
    device: Optional[Tuple[int, int]] = None
    measurement: Optional[CapacityMeasurement] = None

    def __post_init__(self):
        if (not isinstance(self.acquisition, Acquisition)
                or not isinstance(self.archive_directory, Path)
                or type(self.consistent) is not bool
                or (self.mount_id is not None and
                    (type(self.mount_id) is not int or self.mount_id <= 0))
                or (self.device is not None and
                    (type(self.device) is not tuple or len(self.device) != 2
                     or any(type(n) is not int or n < 0 for n in self.device)))
                or (self.measurement is not None and
                    not isinstance(self.measurement, CapacityMeasurement))):
            raise ValueError("Invalid capacity evidence")


def _unknown(reason, retry=Retry.AUTOMATIC):
    return Report((Check(reason, Readiness.UNKNOWN, retry),))


def evaluate_storage_capacity(policy: DeploymentPolicy, storage: StorageIdentityEvidence,
                              evidence: CapacityEvidence) -> Report:
    """Check the common reserve, without admitting any specific compression job."""
    identity = evaluate_storage_identity(policy, storage)
    if identity.readiness is not Readiness.READY:
        return identity

    return _capacity_report(policy, storage, evidence)


def _capacity_report(policy, storage, evidence):
    """Caller has verified this exact storage identity."""
    if not evidence.consistent:
        return _unknown(Reason.EVIDENCE_INCONSISTENT)
    if evidence.acquisition is not Acquisition.COMPLETE:
        return _unknown(Reason.EVIDENCE_UNAVAILABLE)
    # READY identity binds the UUID observation's device to the effective mount.
    if (evidence.archive_directory != policy.archive_directory
            or (evidence.mount_id is not None and evidence.mount_id != storage.effective_mount_id)
            or (evidence.device is not None and evidence.device != storage.uuid.device)):
        return _unknown(Reason.EVIDENCE_INCONSISTENT)
    m = evidence.measurement
    if evidence.mount_id is None or evidence.device is None or m is None:
        return _unknown(Reason.EVIDENCE_UNAVAILABLE)

    if (m.fragment_size <= 0 or m.total_blocks <= 0 or m.total_inodes <= 0
            or not 0 <= m.available_blocks <= m.free_blocks <= m.total_blocks
            or not 0 <= m.available_inodes <= m.free_inodes <= m.total_inodes):
        return _unknown(Reason.CAPACITY_EVIDENCE_INVALID, Retry.OPERATOR)

    checks = []
    if m.available_bytes < policy.minimum_available_bytes:
        checks.append(Check(Reason.CAPACITY_BYTES_LOW, Readiness.BLOCKED, Retry.AUTOMATIC))
    if m.available_inodes < policy.minimum_available_inodes:
        checks.append(Check(Reason.CAPACITY_INODES_LOW, Readiness.BLOCKED, Retry.AUTOMATIC))
    return Report(tuple(checks) or (
        Check(Reason.CAPACITY_VALID, Readiness.READY, Retry.NONE),
    ))
