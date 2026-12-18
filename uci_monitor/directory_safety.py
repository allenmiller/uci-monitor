"""Evaluate supplied directory observations without opening paths or resolving accounts."""

import stat
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Optional, Tuple

from .deployment import Check, DeploymentPolicy, Readiness, Reason, Report, Retry
from .storage_identity import (
    Acquisition, StorageIdentityEvidence, evaluate_storage_identity, parse_mountinfo,
)


class ComponentStatus(Enum):
    PRESENT = "present"
    MISSING = "missing"
    INACCESSIBLE = "inaccessible"
    UNAVAILABLE = "unavailable"


class Access(Enum):
    UNKNOWN = "unknown"
    ALLOWED = "allowed"
    DENIED = "denied"  # Confirmed denial, unresolved cause.
    ADMIN_DENIED = "admin_denied"
    TEMPORARY_DENIED = "temporary_denied"


def _natural(value):
    return type(value) is int and value >= 0


@dataclass(frozen=True, repr=False)
class ServiceIdentity:
    uid: int
    gid: int
    supplementary_gids: Tuple[int, ...]

    def __post_init__(self):
        groups = self.supplementary_gids
        if (type(groups) is not tuple or not _natural(self.uid) or not _natural(self.gid)
                or not all(map(_natural, groups))):
            raise ValueError("Invalid service identity")
        object.__setattr__(self, "supplementary_gids", tuple(sorted(set(groups))))


@dataclass(frozen=True, repr=False)
class DirectoryAccess:
    search: Access = Access.UNKNOWN
    read: Access = Access.UNKNOWN
    write: Access = Access.UNKNOWN

    def __post_init__(self):
        if not all(isinstance(a, Access) for a in (self.search, self.read, self.write)):
            raise ValueError("Invalid access evidence")


@dataclass(frozen=True, repr=False)
class DirectoryMetadata:
    mode: int  # Full st_mode, including object type.
    uid: int
    gid: int
    device: Tuple[int, int]
    inode: int
    mount_id: Optional[int]

    def __post_init__(self):
        if (type(self.device) is not tuple or len(self.device) != 2
                or not all(map(_natural, (self.mode, self.uid, self.gid, self.inode, *self.device)))
                or self.mode > 0o177777 or not stat.S_IFMT(self.mode) or not self.inode
                or (self.mount_id is not None and
                    (not _natural(self.mount_id) or not self.mount_id))):
            raise ValueError("Invalid directory metadata")


@dataclass(frozen=True, repr=False)
class DirectoryComponent:
    path: Path
    status: ComponentStatus
    metadata: Optional[DirectoryMetadata] = None
    access: Optional[DirectoryAccess] = None

    def __post_init__(self):
        if (not isinstance(self.path, Path) or not isinstance(self.status, ComponentStatus)
                or (self.access is not None and not isinstance(self.access, DirectoryAccess))):
            raise ValueError("Invalid directory observation")
        if self.status is ComponentStatus.PRESENT:
            if not isinstance(self.metadata, DirectoryMetadata):
                raise ValueError("Missing component metadata")
        elif self.metadata is not None or self.access is not None:
            raise ValueError("Unexpected component evidence")


@dataclass(frozen=True, repr=False)
class DirectorySafetyEvidence:
    acquisition: Acquisition
    archive_directory: Path
    observed_identity: Optional[ServiceIdentity]
    context_verified: bool  # Provider attests to service restrictions and observation context.
    components: Tuple[DirectoryComponent, ...]

    def __post_init__(self):
        if (not isinstance(self.acquisition, Acquisition)
                or not isinstance(self.archive_directory, Path)
                or (self.observed_identity is not None and
                    not isinstance(self.observed_identity, ServiceIdentity))
                or type(self.context_verified) is not bool or type(self.components) is not tuple
                or not all(isinstance(c, DirectoryComponent) for c in self.components)):
            raise ValueError("Invalid directory evidence")


def _blocked(reason, retry=Retry.OPERATOR):
    return Check(reason, Readiness.BLOCKED, retry)


def _unknown(reason=Reason.EVIDENCE_UNAVAILABLE, retry=Retry.AUTOMATIC):
    return Check(reason, Readiness.UNKNOWN, retry)


def _required(access):
    if access is Access.UNKNOWN:
        return _unknown(Reason.ACCESS_UNAVAILABLE)
    if access is Access.ADMIN_DENIED:
        return _blocked(Reason.ADMINISTRATIVE_DENIAL)
    if access is Access.TEMPORARY_DENIED:
        return _blocked(Reason.TEMPORARY_RESTRICTION, Retry.AUTOMATIC)
    if access is Access.DENIED:
        return _blocked(Reason.ACCESS_DENIED, Retry.AUTOMATIC)
    return None


def _protected(meta, access, fallback):
    """Ancestors and the exposed mountpoint must resist service writes."""
    if meta.uid != 0:
        yield _blocked(Reason.FALLBACK_OWNER_INVALID if fallback else Reason.ANCESTOR_OWNER_INVALID)
    if meta.mode & 0o022 or access.write is Access.ALLOWED:
        yield _blocked(Reason.FALLBACK_WRITABLE if fallback else Reason.ANCESTOR_WRITABLE)
    elif access.write is not Access.ADMIN_DENIED:
        # An unexplained denial may be temporary too.
        yield _unknown(Reason.ACCESS_UNAVAILABLE)
    if not fallback:
        issue = _required(access.search)
        if issue:
            yield issue


def _archive(meta, access, expected):
    if meta.uid != expected.uid:
        yield _blocked(Reason.ARCHIVE_OWNER_MISMATCH)
    if meta.gid != expected.gid:
        yield _blocked(Reason.ARCHIVE_GROUP_MISMATCH)
    if stat.S_IMODE(meta.mode) != 0o700:
        yield _blocked(Reason.ARCHIVE_MODE_INVALID)
    for permission in (access.search, access.read, access.write):
        issue = _required(permission)
        if issue:
            yield issue


def _components(policy, expected, evidence, mounts, fallback, trusted_access,
                *, prefix_count=None):
    archive = policy.archive_directory
    paths = (*reversed(archive.parents), archive)
    if evidence.archive_directory != archive:
        yield _unknown(Reason.EVIDENCE_INCONSISTENT)
        return
    if evidence.acquisition is Acquisition.UNAVAILABLE:
        yield _unknown()
        return
    if evidence.acquisition is Acquisition.INCOMPLETE and prefix_count is None:
        yield _unknown()

    chain = evidence.components[:prefix_count]
    seen = set()
    if len(chain) > len(paths):
        yield _unknown(Reason.DIRECTORY_EVIDENCE_INVALID, Retry.OPERATOR)
    for path, component in zip(paths, chain):
        if component.path != path:
            yield _unknown(Reason.DIRECTORY_EVIDENCE_INVALID, Retry.OPERATOR)
            return
        leaf = path == archive
        if component.status is not ComponentStatus.PRESENT:
            if component.status is ComponentStatus.MISSING and (not leaf or mounts):
                yield _blocked(Reason.DIRECTORY_MISSING)
            else:
                yield _unknown()
            return

        meta = component.metadata
        # The leaf may denote a different object after a mount change.
        # Establish association before interpreting even its file type.
        if leaf and not mounts:
            return
        if mounts:
            covering = (m for m in mounts if m.mountpoint == path or m.mountpoint in path.parents)
            mount = max(covering, key=lambda m: len(m.mountpoint.parts))
            if meta.mount_id is None:
                yield _unknown()
                return
            if (meta.mount_id, meta.device) != (mount.mount_id, mount.device):
                yield _unknown(Reason.EVIDENCE_INCONSISTENT)
                return

        key = (meta.device, meta.inode)
        if key in seen:
            yield _unknown(Reason.EVIDENCE_INCONSISTENT)
            return
        seen.add(key)

        if stat.S_ISLNK(meta.mode):
            yield _blocked(Reason.PATH_SYMLINK)
            return
        if not stat.S_ISDIR(meta.mode):
            yield _blocked(Reason.PATH_NOT_DIRECTORY)
            return

        access = component.access if trusted_access and component.access else DirectoryAccess()
        if leaf and not fallback:
            yield from _archive(meta, access, expected)
        else:
            issues = list(_protected(meta, access, leaf))
            yield from issues
            # Never rely on descendants reached through a rejected ancestor.
            if any(issue.readiness is Readiness.BLOCKED for issue in issues):
                return
    if len(chain) < len(paths) and prefix_count is None:
        yield _unknown()


def evaluate_directory_safety(policy: DeploymentPolicy, expected_identity: ServiceIdentity,
                              storage: StorageIdentityEvidence,
                              evidence: DirectorySafetyEvidence) -> Report:
    """Bind checks to the same immutable mount evidence used by the identity evaluator."""
    identity = evaluate_storage_identity(policy, storage)
    checks = _directory_checks(policy, expected_identity, storage, evidence, identity)
    if identity.readiness is not Readiness.READY:
        checks.extend(identity.checks)
    return Report(tuple(checks))


def _directory_checks(policy, expected, storage, evidence, identity, *, revalidated_count=None):
    """Return local findings only. A revalidated prefix never uses stale mounts."""
    checks = []
    if not expected.uid or not expected.gid or 0 in expected.supplementary_gids:
        checks.append(_blocked(Reason.SERVICE_IDENTITY_INVALID))
    if revalidated_count == 0:
        return checks
    if evidence.observed_identity is None:
        checks.append(_unknown())
    elif evidence.observed_identity != expected:
        checks.append(_blocked(Reason.SERVICE_IDENTITY_MISMATCH))
    if not evidence.context_verified:
        checks.append(_unknown(Reason.ACCESS_UNAVAILABLE))
    trusted_access = not checks

    if revalidated_count is not None:
        checks.extend(_components(policy, expected, evidence, (), False, trusted_access,
                                  prefix_count=revalidated_count))
        return checks

    fallback = any(c.reason is Reason.MOUNT_ABSENT for c in identity.checks)
    # The identity evaluator has already excluded stacked or inconsistent
    # covering paths for both positive cases. Reuse its exact input snapshot.
    mounts = ()
    if fallback or identity.readiness is Readiness.READY:
        mounts = parse_mountinfo(storage.mountinfo)
    checks.extend(_components(policy, expected, evidence, mounts, fallback, trusted_access))
    if not checks and identity.readiness is Readiness.READY:
        checks.append(Check(Reason.DIRECTORY_SAFETY_VALID, Readiness.READY, Retry.NONE))
    return checks
