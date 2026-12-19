"""Provisional effective access on a live DirectoryWalk. No service attestation."""

from dataclasses import dataclass, field
from enum import Enum
import errno
import os
import stat
import sys
from typing import Optional, Tuple

from .deployment import Check, Readiness, Reason, Retry
from .directory_safety import Access, ComponentStatus, DirectoryAccess, DirectoryMetadata, ServiceIdentity
from .linux_credentials import CredentialAcquisition, _profile, acquire_credentials
from .linux_directory import (
    DirectoryAcquisition, DirectoryWalk, WalkWindow, _Linux as _DirectoryOps, _native_issue,
)
from .linux_mounts import _Failure, _descriptor_mount_id, _disputed, _issue


def _syscall(platform, machine, byteorder, api):
    """Bind only the Linux AArch64 LP64 syscall ABI. api is ctypes or a test double."""
    if platform != "linux" or machine != "aarch64":
        raise _Failure(Reason.NATIVE_PLATFORM_UNSUPPORTED)
    if (byteorder != "little" or api.sizeof(api.c_void_p) != 8
            or api.sizeof(api.c_long) != 8 or api.sizeof(api.c_int) != 4):
        raise _Failure(Reason.NATIVE_FACILITY_UNSUPPORTED)
    try:
        call = api.CDLL(None, use_errno=True).syscall
    except (AttributeError, OSError):
        raise _Failure(Reason.NATIVE_FACILITY_UNSUPPORTED) from None
    call.restype = api.c_long
    call.argtypes = (api.c_long,)  # Only the fixed argument of long syscall(long, ...).

    def invoke(fd, mode):
        if (type(fd) is not int or not 0 <= fd < 2**31 or type(mode) is not int
                or mode not in (os.X_OK, os.R_OK, os.W_OK)):
            raise ValueError("Invalid access arguments")
        api.set_errno(0)
        result = call(api.c_long(439), api.c_int(fd), api.c_char_p(b""),
                      api.c_int(mode), api.c_int(0x1200))  # AT_EMPTY_PATH | AT_EACCESS
        return result, api.get_errno()

    return invoke


class _Linux(_DirectoryOps):
    @staticmethod
    def bind():
        if not _DirectoryOps.supported():
            raise _Failure(Reason.NATIVE_PLATFORM_UNSUPPORTED)
        if not _DirectoryOps.descriptor_supported():
            raise _Failure(Reason.NATIVE_FACILITY_UNSUPPORTED)
        try:
            import ctypes
        except ImportError:
            raise _Failure(Reason.NATIVE_FACILITY_UNSUPPORTED) from None
        return _syscall(sys.platform, os.uname().machine, sys.byteorder, ctypes)

    @staticmethod
    def path_only(fd):
        import fcntl
        return bool(fcntl.fcntl(fd, fcntl.F_GETFL) & os.O_PATH)

    @staticmethod
    def credentials(expected):
        return acquire_credentials(expected)


class Probe(Enum):
    ALLOWED = "allowed"
    DENIED = "denied"
    READ_ONLY = "read_only"
    UNKNOWN = "unknown"

    @property
    def access(self):
        if self is Probe.READ_ONLY:
            return Access.DENIED
        return Access(self.value)


def _probe(call, fd, mode):
    response = call(fd, mode)
    if (type(response) is tuple and len(response) == 2
            and all(type(value) is int for value in response)):
        result, error = response
        if result == 0:
            return Probe.ALLOWED
        if result == -1 and 0 < error <= 4095:
            if error in (errno.ENOSYS, errno.EINVAL):
                raise _Failure(Reason.NATIVE_FACILITY_UNSUPPORTED)
            if error in (errno.EBADF, errno.ESTALE):
                raise _disputed()
            if error == errno.EACCES:
                return Probe.DENIED
            if error == errno.EROFS and mode == os.W_OK:
                return Probe.READ_ONLY
            return Probe.UNKNOWN
    raise _Failure(Reason.ACCESS_RESULT_INVALID)


@dataclass(frozen=True, repr=False)
class ComponentAccessObservation:
    window: WalkWindow = field(compare=False)
    index: int
    metadata: DirectoryMetadata
    search: Probe
    write: Probe
    read: Optional[Probe]  # None for ancestors. The terminal component is role-neutral.

    def __post_init__(self):
        m = self.metadata
        if (type(self.window) is not WalkWindow or type(self.index) is not int or not 0 <= self.index < 32
                or type(m) is not DirectoryMetadata or not stat.S_ISDIR(m.mode)
                or m.mount_id is None or type(self.write) is not Probe
                or type(self.search) is not Probe or self.search is Probe.READ_ONLY
                or (self.read is not None and
                    (type(self.read) is not Probe or self.read is Probe.READ_ONLY))
                or (self.read is None and (m.uid or m.mode & 0o022))):
            raise ValueError("Invalid access observation")

    @property
    def provisional(self):
        return DirectoryAccess(self.search.access, self.read.access if self.read else Access.UNKNOWN,
                               self.write.access)

    @property
    def stops_chain(self):
        return (self.read is not None or self.search is not Probe.ALLOWED
                or self.write in (Probe.ALLOWED, Probe.UNKNOWN))


_FAILURES = (
    Reason.EVIDENCE_INCONSISTENT, Reason.EVIDENCE_UNAVAILABLE, Reason.ACCESS_RESULT_INVALID,
    Reason.NATIVE_PLATFORM_UNSUPPORTED, Reason.NATIVE_FACILITY_UNSUPPORTED,
    Reason.ACQUISITION_CLEANUP_FAILED, Reason.ACQUISITION_LIMIT_EXCEEDED,
    Reason.FDINFO_INVALID, Reason.CREDENTIAL_EVIDENCE_INVALID,
)


@dataclass(frozen=True, repr=False)
class AccessAcquisition:
    """Local observations only. Disputed windows carry no dependent credentials or probes."""

    credentials: Optional[CredentialAcquisition]
    observations: Tuple[ComponentAccessObservation, ...]
    consistent: bool
    findings: Tuple[Check, ...]
    window: Optional[WalkWindow] = field(default=None, compare=False)

    def __post_init__(self):
        if (type(self.consistent) is not bool or type(self.findings) is not tuple
                or type(self.observations) is not tuple
                or any(type(c) is not Check for c in self.findings)):
            raise ValueError("Invalid access acquisition")
        if not self.consistent:
            failures = tuple(c for c in self.findings if c.reason in _FAILURES)
            if (self.window is not None or self.observations or self.credentials is not None
                    or not self.findings
                    or any(c.readiness is not Readiness.UNKNOWN for c in failures)
                    or any(c.reason not in _FAILURES and c.reason is not Reason.SERVICE_IDENTITY_INVALID
                           for c in self.findings)):
                raise ValueError("Untrusted access acquisition")
            return
        if (type(self.window) is not WalkWindow or type(self.credentials) is not CredentialAcquisition
                or not self.credentials.consistent
                or self.findings != self.credentials.findings
                or bool(self.observations) == bool(self.findings)):
            raise ValueError("Contradictory access acquisition")
        seen = set()
        for i, part in enumerate(self.observations):
            if (type(part) is not ComponentAccessObservation or part.window is not self.window
                    or part.index != i
                    or (i and self.observations[i - 1].stops_chain)):
                raise ValueError("Invalid access sequence")
            key = part.metadata.device, part.metadata.inode
            if key in seen:
                raise ValueError("Repeated access object")
            seen.add(key)


def _verify(ops, fd, meta, issues, *, final):
    if not ops.path_only(fd) or ops.inspect(fd) != (
            meta.mode, meta.uid, meta.gid, meta.device, meta.inode):
        raise _disputed()
    mount = _descriptor_mount_id(ops, fd, issues, revalidating=final)
    if issues or mount != meta.mount_id:
        raise _disputed()


def _observe(walk, ops, issues):
    evidence = walk.observation
    call = ops.bind()
    parts = []
    for i, component in enumerate(evidence.components):
        if component.status is not ComponentStatus.PRESENT:
            break
        meta = component.metadata
        leaf = component.path == evidence.archive_directory
        if not stat.S_ISDIR(meta.mode) or (not leaf and (meta.uid or meta.mode & 0o022)):
            break
        fd = walk.borrow_component(i)
        _verify(ops, fd, meta, issues, final=False)
        search = _probe(call, fd, os.X_OK)
        read = _probe(call, fd, os.R_OK) if leaf else None
        write = _probe(call, fd, os.W_OK)
        _verify(ops, fd, meta, issues, final=True)
        part = ComponentAccessObservation(walk.window, i, meta, search, write, read)
        parts.append(part)
        if part.stops_chain:
            break
    if not parts:
        raise _Failure(Reason.EVIDENCE_UNAVAILABLE, Retry.AUTOMATIC)
    return tuple(parts)


def acquire_directory_access(walk: DirectoryWalk, expected: ServiceIdentity, *,
                             operations=None) -> AccessAcquisition:
    """Borrow only during the live walk. Its final cleanup remains an independent gate."""
    if type(expected) is not ServiceIdentity:
        raise TypeError("Expected independent service identity")
    independent = tuple(_profile(expected, None))
    components = walk.observation.components
    if not components or components[0].status is not ComponentStatus.PRESENT:
        independent += (_issue(Reason.EVIDENCE_UNAVAILABLE, Retry.AUTOMATIC),)
    if independent:
        return AccessAcquisition(None, (), False, independent)
    ops = _Linux() if operations is None else operations
    before = ops.credentials(expected)
    if not before.consistent:
        return AccessAcquisition(None, (), False, before.findings)
    if before.expected != expected:
        return AccessAcquisition(None, (), False, (_disputed().issue,))

    issues = []
    try:
        # Revalidate even a rejected profile without probing under that identity.
        parts = () if before.findings else _observe(walk, ops, issues)
    except _Failure as failure:
        issues.append(failure.issue)
    except OSError as exc:
        issues.append(_native_issue(exc))

    after = ops.credentials(expected)
    if not after.consistent:
        issues.extend(after.findings)
    elif before != after:
        issues.append(_disputed().issue)
    if issues:
        return AccessAcquisition(None, (), False, tuple(issues))
    return AccessAcquisition(before, parts, True, before.findings, walk.window)


class DirectoryRole(Enum):
    ANCESTOR = "ancestor"
    ARCHIVE = "archive"
    FALLBACK = "fallback"


class Corroboration(Enum):
    """Independent prerequisites for interpretation. No native issuer in this phase."""

    FINAL_ASSOCIATION = "final_association"
    SERVICE_CONTEXT = "service_context"
    ID_MAPPING = "id_mapping"
    POSIX_ACL = "posix_acl"
    TEMPORARY_WRITE_RESTRICTION = "temporary_write_restriction"
    CONFLICT = "conflict"


@dataclass(frozen=True, repr=False)
class WriteEvidence:
    """One independent conclusion scoped to a particular sample, directory and role."""

    sample: AccessAcquisition
    component: ComponentAccessObservation
    role: DirectoryRole
    fact: Corroboration

    def __post_init__(self):
        if (type(self.sample) is not AccessAcquisition
                or type(self.component) is not ComponentAccessObservation
                or type(self.role) is not DirectoryRole or type(self.fact) is not Corroboration
                or not any(p is self.component for p in self.sample.observations)
                or (self.role is DirectoryRole.ANCESTOR) != (self.component.read is None)):
            raise ValueError("Invalid write corroboration")


def classify_write(sample, index, evidence=(), *, finalized=None):
    """Pure rule for independently corroborated facts. Never called by native acquisition."""
    if (type(sample) is not AccessAcquisition or type(index) is not int
            or not 0 <= index < len(sample.observations)
            or type(evidence) is not tuple or any(type(e) is not WriteEvidence for e in evidence)):
        raise ValueError("Invalid write classification input")
    part = sample.observations[index]
    # Finalization gates every outcome, including successful native probes.
    if (type(finalized) is not DirectoryAcquisition or not finalized.consistent
            or finalized.window is not sample.window or index >= len(finalized.evidence.components)):
        return Access.UNKNOWN
    component = finalized.evidence.components[index]
    if (component.metadata is not part.metadata
            or (component.path == finalized.evidence.archive_directory) != (part.read is not None)):
        return Access.UNKNOWN
    raw = part.write.access
    if not evidence:
        return raw
    role = evidence[0].role
    if any(e.sample is not sample or e.component is not part or e.role is not role
           for e in evidence):
        return Access.UNKNOWN
    facts = {e.fact for e in evidence}
    if (Corroboration.CONFLICT in facts
            or (raw is Access.ALLOWED and Corroboration.TEMPORARY_WRITE_RESTRICTION in facts)):
        return Access.UNKNOWN
    if (raw is not Access.DENIED or not {
            Corroboration.FINAL_ASSOCIATION, Corroboration.SERVICE_CONTEXT,
            Corroboration.ID_MAPPING}.issubset(facts)):
        return raw
    if Corroboration.TEMPORARY_WRITE_RESTRICTION in facts:
        return Access.TEMPORARY_DENIED
    meta = part.metadata
    if (part.write is Probe.DENIED and role in (DirectoryRole.ANCESTOR, DirectoryRole.FALLBACK)
            and Corroboration.POSIX_ACL in facts and meta.uid == 0 and not meta.mode & 0o022):
        return Access.ADMIN_DENIED
    return raw
