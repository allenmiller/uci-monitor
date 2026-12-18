"""Pure evaluation of supplied mount evidence. No native observation or startup authority."""

import re
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Optional, Tuple

from .config import ConfigurationError
from .deployment import Check, DeploymentPolicy, Readiness, Reason, Report, Retry, filesystem_uuid


class Acquisition(Enum):
    COMPLETE = "complete"
    INCOMPLETE = "incomplete"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True, repr=False)
class MountEvidence:
    mount_id: int
    parent_id: int
    device: Tuple[int, int]
    filesystem_root: Path
    mountpoint: Path
    filesystem_type: str


@dataclass(frozen=True, repr=False)
class UUIDEvidence:
    device: Tuple[int, int]
    value: str

    def __post_init__(self):
        if (type(self.device) is not tuple or len(self.device) != 2
                or any(type(n) is not int or n < 0 for n in self.device)
                or not isinstance(self.value, str)):
            raise ValueError("Invalid UUID evidence")


@dataclass(frozen=True, repr=False)
class StorageIdentityEvidence:
    """One namespace and observation window. Supply the archive's actual mount ID."""

    acquisition: Acquisition
    archive_directory: Path
    mountinfo: str = ""
    effective_mount_id: Optional[int] = None
    uuid: Optional[UUIDEvidence] = None

    def __post_init__(self):
        if (not isinstance(self.acquisition, Acquisition)
                or not isinstance(self.archive_directory, Path)
                or not isinstance(self.mountinfo, str)
                or (self.effective_mount_id is not None and
                    (type(self.effective_mount_id) is not int or self.effective_mount_id <= 0))
                or (self.uuid is not None and not isinstance(self.uuid, UUIDEvidence))):
            raise ValueError("Invalid storage evidence")


_ESCAPES = {"040": " ", "011": "\t", "012": "\n", "134": "\\"}


def _path(field):
    # Decode exactly once, after tokenization. Reject unsupported escapes.
    if re.search(r"\\(?!040|011|012|134)", field):
        raise ValueError
    text = re.sub(r"\\(040|011|012|134)", lambda m: _ESCAPES[m[1]], field)
    path = Path(text)
    if path.anchor != "/" or ".." in path.parts or str(path) != text:
        raise ValueError
    return path


def _number(field):
    if not field.isascii() or not field.isdecimal():
        raise ValueError
    return int(field)


def parse_mountinfo(text: str) -> Tuple[MountEvidence, ...]:
    """Validate record syntax with or without a final LF.

    Only the evaluator checks framing for complete acquisition.
    """
    mounts = []
    ids = set()
    try:
        if not isinstance(text, str) or not text or any(c in text for c in "\0\r\t"):
            raise ValueError
        for line in text.removesuffix("\n").split("\n"):
            fields = line.split(" ")
            separator = fields.index("-", 6)
            if "" in fields or len(fields) != separator + 4:
                raise ValueError
            # Check both option lists structurally, without inferring writability.
            for field in (fields[5], fields[separator + 3]):
                options = field.split(",")
                if options[0] not in ("ro", "rw") or "" in options:
                    raise ValueError
            mid, parent = map(_number, fields[:2])
            major, minor = map(_number, fields[2].split(":"))
            if mid == 0 or parent == 0 or mid in ids:
                raise ValueError
            ids.add(mid)
            mounts.append(MountEvidence(mid, parent, (major, minor), _path(fields[3]),
                                        _path(fields[4]), fields[separator + 1]))
    except ValueError:
        raise ValueError("Invalid mount information") from None
    return tuple(mounts)


def _unknown(reason, retry=Retry.AUTOMATIC):
    return Report((Check(reason, Readiness.UNKNOWN, retry),))


def evaluate_storage_identity(policy: DeploymentPolicy, evidence: StorageIdentityEvidence) -> Report:
    """Require agreement between mount topology, effective mount and UUID source."""
    if evidence.acquisition is not Acquisition.COMPLETE:
        return _unknown(Reason.EVIDENCE_UNAVAILABLE)
    if evidence.mountinfo and not evidence.mountinfo.endswith("\n"):
        # A partial final line could hide a covering mount.
        return _unknown(Reason.EVIDENCE_UNAVAILABLE)
    archive = policy.archive_directory
    if evidence.archive_directory != archive:
        return _unknown(Reason.EVIDENCE_INCONSISTENT)
    try:
        mounts = parse_mountinfo(evidence.mountinfo)
    except ValueError:
        return _unknown(Reason.MOUNTINFO_INVALID, Retry.OPERATOR)

    # Only mounts on the archive's component path can affect this decision.
    chain = sorted((m for m in mounts if m.mountpoint == archive or m.mountpoint in archive.parents),
                   key=lambda m: len(m.mountpoint.parts))
    if not chain or chain[0].mountpoint != Path("/"):
        return _unknown(Reason.EVIDENCE_UNAVAILABLE)
    if len({m.mountpoint for m in chain}) != len(chain):
        return _unknown(Reason.MOUNT_AMBIGUOUS)
    root = chain[0]
    if root.parent_id != root.mount_id and any(m.mount_id == root.parent_id for m in mounts):
        return _unknown(Reason.EVIDENCE_INCONSISTENT)
    if any(child.parent_id != parent.mount_id for parent, child in zip(chain, chain[1:])):
        return _unknown(Reason.EVIDENCE_INCONSISTENT)

    actual = chain[-1]
    if evidence.effective_mount_id is not None and actual.mount_id != evidence.effective_mount_id:
        return _unknown(Reason.EVIDENCE_INCONSISTENT)
    if policy.mountpoint != Path("/") and actual.mountpoint != policy.mountpoint:
        # A complete table can prove absence even if the archive path cannot be opened.
        return Report((Check(Reason.MOUNT_ABSENT, Readiness.BLOCKED, Retry.AUTOMATIC),))
    if evidence.effective_mount_id is None:
        return _unknown(Reason.EVIDENCE_UNAVAILABLE)
    if actual.mountpoint != policy.mountpoint:
        return Report((Check(Reason.MOUNT_UNEXPECTED, Readiness.BLOCKED, Retry.OPERATOR),))

    checks = []
    if actual.filesystem_root != Path("/"):
        checks.append(Check(Reason.MOUNT_SUBDIRECTORY, Readiness.BLOCKED, Retry.OPERATOR))
    if actual.filesystem_type != policy.filesystem_type:
        checks.append(Check(Reason.FILESYSTEM_TYPE_MISMATCH, Readiness.BLOCKED, Retry.OPERATOR))
    if evidence.uuid is None:
        checks.append(Check(Reason.UUID_UNAVAILABLE, Readiness.UNKNOWN, Retry.AUTOMATIC))
    elif evidence.uuid.device != actual.device:
        checks.append(Check(Reason.EVIDENCE_INCONSISTENT, Readiness.UNKNOWN, Retry.AUTOMATIC))
    else:
        try:
            observed = filesystem_uuid(evidence.uuid.value)
        except ConfigurationError:
            checks.append(Check(Reason.UUID_INVALID, Readiness.UNKNOWN, Retry.OPERATOR))
        else:
            if observed != policy.filesystem_uuid:
                checks.append(Check(Reason.UUID_MISMATCH, Readiness.BLOCKED, Retry.OPERATOR))
    if not checks:
        checks.append(Check(Reason.STORAGE_IDENTITY_VALID, Readiness.READY, Retry.NONE))
    return Report(tuple(checks))
