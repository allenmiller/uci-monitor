"""Two-walk Linux observations. No service assurance, policy evaluation or launch."""

from dataclasses import InitVar, dataclass, replace
from enum import Enum
from pathlib import Path
from typing import Optional, Tuple

from .deployment import Check, DeploymentPolicy, Readiness, Reason, Retry, Role
from .directory_safety import ComponentStatus, DirectoryComponent, ServiceIdentity
from .linux_access import AccessAcquisition, Probe, _Linux as _AccessOps, acquire_directory_access
from .linux_capacity import (
    CapacityAcquisition, _Linux as _CapacityOps, _error, _verify, acquire_directory_capacity,
)
from .linux_credentials import ExecutionCredentials, _profile
from .linux_directory import DirectoryAcquisition, DirectoryWalk
from .linux_mounts import (
    IdentityAcquisition, _Failure, _disputed, _issue, _topology, acquire_storage_identity,
)
from .storage_identity import Acquisition, parse_mountinfo


class _Linux(_AccessOps, _CapacityOps):
    """One injectable surface. Both walks operate in the calling thread."""


class ObservationState(Enum):
    COHERENT = "coherent"
    INCOMPLETE = "incomplete"
    DISPUTED = "disputed"
    UNAVAILABLE = "unavailable"


def _access_bound(access, directory):
    parts = directory.evidence.components
    return (access.consistent and access.window is directory.window
            and len(access.observations) <= len(parts)
            and all(obs.metadata is parts[obs.index].metadata
                    and (obs.read is not None) == (parts[obs.index].path ==
                                                   directory.evidence.archive_directory)
                    for obs in access.observations))


def _namespace(credentials):
    ns = credentials.mount_namespace
    return ns.device, ns.inode


# A construction guard, never a service attestation. InitVar keeps it out of
# observations so dataclasses.replace cannot silently rebind a finalized result.
_FINALIZED = object()
_PROVIDER_REASONS = (
    Reason.EVIDENCE_UNAVAILABLE, Reason.EVIDENCE_INCONSISTENT,
    Reason.NATIVE_PLATFORM_UNSUPPORTED, Reason.NATIVE_FACILITY_UNSUPPORTED,
    Reason.ACQUISITION_CLEANUP_FAILED, Reason.ACQUISITION_LIMIT_EXCEEDED,
    Reason.FDINFO_INVALID, Reason.MOUNTINFO_INVALID, Reason.UUID_INVALID,
    Reason.CREDENTIAL_EVIDENCE_INVALID, Reason.DIRECTORY_EVIDENCE_INVALID,
    Reason.ACCESS_RESULT_INVALID, Reason.CAPACITY_EVIDENCE_INVALID,
)


@dataclass(frozen=True, repr=False)
class StorageObservation:
    """Surviving primary observations only. Findings are owned once at this boundary."""

    policy: DeploymentPolicy
    role: Role
    expected: ServiceIdentity
    state: ObservationState
    findings: Tuple[Check, ...]
    credentials: Optional[ExecutionCredentials] = None
    directory: Optional[DirectoryAcquisition] = None
    identity: Optional[IdentityAcquisition] = None
    access: Optional[AccessAcquisition] = None
    capacity: Optional[CapacityAcquisition] = None
    ancestors: Tuple[DirectoryComponent, ...] = ()
    _finalized: InitVar[object] = None

    def __post_init__(self, _finalized):
        if _finalized is not _FINALIZED:
            raise ValueError("Storage observations require finalized reconciliation")
        if (type(self.policy) is not DeploymentPolicy or type(self.role) is not Role
                or type(self.expected) is not ServiceIdentity or type(self.state) is not ObservationState
                or (self.credentials is not None and type(self.credentials) is not ExecutionCredentials)
                or type(self.findings) is not tuple or type(self.ancestors) is not tuple
                or any(type(c) is not Check or c.readiness is Readiness.READY
                       or (c.readiness is Readiness.UNKNOWN and c.reason not in _PROVIDER_REASONS)
                       for c in self.findings)):
            raise ValueError("Invalid storage observation")
        archive = self.policy.archive_directory
        parents = tuple(reversed(archive.parents))
        disputed = self.state is ObservationState.DISPUTED
        profile = tuple(c for c in self.findings if c.readiness is Readiness.BLOCKED)
        if (profile != tuple(_profile(self.expected, self.credentials))
                or disputed != any(c.reason is Reason.EVIDENCE_INCONSISTENT for c in self.findings)
                or (self.state is ObservationState.COHERENT) != (not self.findings)
                or (self.ancestors and not disputed) or len(self.ancestors) > len(parents)
                or any(type(p) is not DirectoryComponent or p.path != path or p.access is not None
                       or p.status is not ComponentStatus.PRESENT or p.metadata.mount_id is None
                       for p, path in zip(self.ancestors, parents))):
            raise ValueError("Contradictory storage observation")
        if disputed or self.state is ObservationState.UNAVAILABLE:
            if any(x is not None for x in (self.credentials, self.directory, self.identity,
                                           self.access, self.capacity)):
                raise ValueError("Untrusted storage observations")
            return
        d, i, a, k = self.directory, self.identity, self.access, self.capacity
        if (type(self.credentials) is not ExecutionCredentials or type(d) is not DirectoryAcquisition
                or not d.consistent or d.evidence.archive_directory != archive
                or type(i) is not IdentityAcquisition or not i.consistent or i.trace is None
                or i.evidence.archive_directory != archive
                or i.trace.namespace != _namespace(self.credentials)
                or i.trace.window is not d.window
                or any(c.reason is Reason.ACQUISITION_CLEANUP_FAILED for c in self.findings)
                or any(c not in self.findings for c in d.findings + i.findings)):
            raise ValueError("Invalid storage context")
        if a is not None and (type(a) is not AccessAcquisition or not _access_bound(a, d)
                              or not a.observations
                              or a.credentials.expected != self.expected
                              or a.credentials.credentials != self.credentials):
            raise ValueError("Invalid access binding")
        if k is not None and (type(k) is not CapacityAcquisition or not k.matches_finalized_walk(d)
                              or k.namespace != i.trace.namespace or i.evidence.uuid is None
                              or k.metadata.mount_id != i.evidence.effective_mount_id
                              or k.metadata.inode != i.trace.inode
                              or k.metadata.device != i.evidence.uuid.device):
            raise ValueError("Invalid capacity binding")
        if self.state is ObservationState.COHERENT and (
                d.evidence.acquisition is not Acquisition.COMPLETE or k is None or a is None
                or not _complete_access(a, d) or d.findings or i.findings):
            raise ValueError("Incomplete storage observation")


def _complete_access(access, directory):
    return (len(access.observations) == len(directory.evidence.components)
            and all(Probe.UNKNOWN not in (o.read, o.write, o.search) for o in access.observations))


def _snapshot(text, archive, mount_id):
    """Compare mount and superblock restrictions separately, ignoring option noise."""
    mounts = parse_mountinfo(text)
    relevant = _topology(mounts, archive, mount_id)
    flags = {}
    for mount, line in zip(mounts, text.split("\n")):
        if mount.mount_id in relevant:
            fields = line.split(" ")
            flags[mount.mount_id] = tuple(opt.split(",")[0] == "ro"
                                          for opt in (fields[5], fields[-1]))
    return relevant, flags


def _cover(snapshot, path):
    mounts, flags = snapshot
    covering = [m for m in mounts.values() if m.mountpoint == path or m.mountpoint in path.parents]
    if not covering:
        return None
    chain = sorted(covering, key=lambda m: len(m.mountpoint.parts))
    root = chain[0]
    if (root.mountpoint != Path("/") or (root.parent_id != root.mount_id and root.parent_id in mounts)
            or any(m.mountpoint == parent.mountpoint or m.parent_id != parent.mount_id
                   for parent, m in zip(chain, chain[1:]))):
        return None
    mount = chain[-1]
    return mount, flags[mount.mount_id]


def _prefix(archive, left, right, snapshots):
    """Only identical, freshly associated structural ancestors can survive."""
    prefix = []
    for path, a, b in zip(reversed(archive.parents), left, right):
        if a != b or a.path != path or a.status is not ComponentStatus.PRESENT:
            break
        covers = [_cover(s, path) for s in snapshots]
        if not covers[0] or any(c != covers[0] for c in covers):
            break
        mount = covers[0][0]
        if (mount.mount_id, mount.device) != (a.metadata.mount_id, a.metadata.device):
            break
        prefix.append(a)
    return tuple(prefix)


def _changed(left, right):
    # Failure to inspect is not evidence of replacement. A confirmed missing
    # component versus a present one is, even when the shorter walk stopped there.
    known = (ComponentStatus.PRESENT, ComponentStatus.MISSING)
    return any(a.path != b.path or (a.status in known and b.status in known and a != b)
               for a, b in zip(left, right))


class _Binding(Enum):
    MATCH = "match"
    CONFLICT = "conflict"
    UNKNOWN = "unknown"


def _mount_bound(directory, mount, snapshot):
    """Require positive coverage. An unknown component cannot hide a conflict."""
    parts = directory.evidence.components
    result = _Binding.MATCH
    for part in parts:
        if part.metadata is None:
            continue
        cover = _cover(snapshot, part.path)
        if cover is None:
            result = _Binding.UNKNOWN
            continue
        m = cover[0]
        if m.device != part.metadata.device or part.metadata.mount_id not in (None, m.mount_id):
            return _Binding.CONFLICT
        if part.metadata.mount_id is None:
            result = _Binding.UNKNOWN
    mid = mount.evidence.effective_mount_id
    if mid is not None:
        leaf = parts[-1]
        if (leaf.path != directory.evidence.archive_directory or leaf.metadata is None
                or leaf.metadata.mount_id is None or mount.trace.inode is None):
            return _Binding.UNKNOWN
        if (mid, mount.trace.inode) != (leaf.metadata.mount_id, leaf.metadata.inode):
            return _Binding.CONFLICT
    return result


def _exposed_fallback(policy, directory, snapshots):
    """The only supported fallback is a positively observed root-backed leaf."""
    leaf = directory.evidence.components[-1]
    if (policy.mountpoint == Path("/") or leaf.path != policy.mountpoint
            or leaf.status is not ComponentStatus.PRESENT):
        return False
    for snapshot in snapshots:
        if any(m.mountpoint == policy.mountpoint for m in snapshot[0].values()):
            return False
        cover = _cover(snapshot, policy.mountpoint)
        if cover is None or cover[0].mountpoint != Path("/"):
            return False
    return True


def _final_descriptor(walk, ops):
    """Recheck the original readable handle while the replacement walk is pinned."""
    issues = []
    fd = walk.readable_archive_fd
    if fd is not None:
        try:
            _verify(ops, fd, walk.observation.components[-1].metadata, issues, final=True)
        except _Failure as failure:
            issues.append(failure.issue)
        except OSError as exc:
            issues.append(_error(exc))
    return tuple(issues)


def acquire_storage_observation(policy: DeploymentPolicy, role: Role, expected: ServiceIdentity,
                                *, operations=None) -> StorageObservation:
    """No handle leaves either walk. Reconciliation starts after both exits."""
    if (type(policy) is not DeploymentPolicy or type(role) is not Role
            or type(expected) is not ServiceIdentity):
        raise TypeError("Invalid storage request")
    ops = _Linux() if operations is None else operations
    first = ops.credentials(expected)
    with DirectoryWalk(policy, operations=ops) as primary:
        initial = acquire_storage_identity(policy, primary.readable_archive_fd,
                                           operations=ops, _window=primary.window)
        access = acquire_directory_access(primary, expected, operations=ops)
        capacity = acquire_directory_capacity(primary, operations=ops)
        with DirectoryWalk(policy, operations=ops) as secondary:
            final = acquire_storage_identity(policy, secondary.readable_archive_fd,
                                             operations=ops, _window=secondary.window)
            checks = _final_descriptor(primary, ops)
            last = ops.credentials(expected)
    return _reconcile(policy, role, expected, first, primary.result, initial, access, capacity,
                      secondary.result, final, checks, last)


def _reconcile(policy, role, expected, first, primary, initial, access, capacity,
               secondary, final, checks, last):
    request = policy, role, expected
    # Own profile findings once. Keep *every* independent acquisition failure.
    issues = list(_profile(expected, None))
    for source in (first, primary, initial, access, capacity, secondary, final, last):
        issues.extend(c for c in source.findings if c.readiness is Readiness.UNKNOWN)
    issues.extend(checks)

    def reject(dispute, ancestors=()):
        if dispute:
            issues.append(_disputed().issue)
        if any(c.reason is Reason.EVIDENCE_INCONSISTENT for c in issues):
            state = ObservationState.DISPUTED
        else:
            state = ObservationState.UNAVAILABLE
            if not any(c.readiness is Readiness.UNKNOWN for c in issues):
                issues.append(_issue(Reason.EVIDENCE_UNAVAILABLE, Retry.AUTOMATIC))
        return StorageObservation(*request, state, tuple(issues), ancestors=ancestors,
                                  _finalized=_FINALIZED)

    samples = [first, last]
    if access.credentials is not None:
        samples.append(access.credentials)
    known = [s.credentials for s in samples if s.credentials is not None]
    namespaces = [m.trace.namespace for m in (initial, final) if m.trace is not None]
    namespaces.extend(_namespace(c) for c in known)
    if capacity.namespace is not None:
        namespaces.append(capacity.namespace)
    if (any(s.expected != expected for s in samples) or len(set(known)) > 1
            or len(set(namespaces)) > 1 or primary.window is secondary.window
            or (initial.trace and initial.trace.window is not primary.window)
            or (final.trace and final.trace.window is not secondary.window)
            or capacity.window is not primary.window
            or (access.consistent and access.window is not primary.window)):
        return reject(True)
    left, right = primary.evidence.components, secondary.evidence.components
    a, b = initial.evidence, final.evidence
    changed = (_changed(left, right)
               or (a.uuid is not None and b.uuid is not None and a.uuid != b.uuid))
    if any(c.reason is Reason.EVIDENCE_INCONSISTENT for c in issues):
        # A provider dispute may have discarded namespace or credential evidence.
        # Only contradictions localized by reconciliation below can salvage a prefix.
        return reject(False)
    if (not first.consistent or not last.consistent or not primary.consistent
            or not secondary.consistent or initial.trace is None or final.trace is None
            or checks or any(c.reason is Reason.ACQUISITION_CLEANUP_FAILED for c in issues)):
        return reject(changed)

    archive = policy.archive_directory
    if any(e.archive_directory != archive for e in (a, b, primary.evidence, secondary.evidence)):
        return reject(True)
    try:
        snapshots = [_snapshot(text, archive, mount.evidence.effective_mount_id)
                     for mount in (initial, final)
                     for text in (mount.evidence.mountinfo, mount.trace.final_table)]
    except ValueError:
        issues.append(_issue(Reason.MOUNTINFO_INVALID))
        return reject(changed)

    if access.consistent and not _access_bound(access, primary):
        return reject(True)
    bindings = (_mount_bound(primary, initial, snapshots[0]),
                _mount_bound(secondary, final, snapshots[-1]))
    changed = (changed or any(s != snapshots[0] for s in snapshots)
               or _Binding.CONFLICT in bindings
               or (capacity.metadata is not None and not capacity.matches_finalized_walk(primary)))
    cover = _cover(snapshots[0], archive)
    if capacity.metadata and cover and capacity.read_only != any(cover[1]):
        changed = True
    if changed:
        return reject(True, _prefix(archive, left, right, snapshots))
    if _Binding.UNKNOWN in bindings or left != right or not cover:
        return reject(False)

    # A failed second query never leaves the initial UUID authoritative.
    if a.uuid is None or b.uuid is None:
        initial = replace(initial, evidence=replace(a, uuid=None))
    if a.effective_mount_id != b.effective_mount_id:
        return reject(False)
    fallback = _exposed_fallback(policy, primary, snapshots)
    if (fallback or initial.evidence.uuid is not None) and access.observations:
        usable_access = access
    else:
        usable_access = None
    usable_capacity = capacity if capacity.metadata and initial.evidence.uuid else None
    issues.extend(c for c in _profile(expected, first.credentials)
                  if c.reason is not Reason.SERVICE_IDENTITY_INVALID)
    if (usable_capacity is None or usable_access is None or not _complete_access(access, primary)
            or primary.evidence.acquisition is not Acquisition.COMPLETE):
        state = ObservationState.INCOMPLETE
        if not issues:
            issues.append(_issue(Reason.EVIDENCE_UNAVAILABLE, Retry.AUTOMATIC))
    else:
        state = ObservationState.COHERENT
    return StorageObservation(*request, state, tuple(issues), first.credentials, primary,
                              initial, usable_access, usable_capacity, _finalized=_FINALIZED)
