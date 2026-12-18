"""Local Linux credential observations only. No account lookup or service attestation."""

from dataclasses import dataclass
import errno
import os
import re
import threading
from typing import Optional, Tuple

from .deployment import Check, Readiness, Reason, Retry
from .directory_safety import ServiceIdentity
from .linux_mounts import _Linux, _Failure, _disputed, _issue, _read_source


_PROC = "/proc/thread-self/"
_STATUS_LIMIT = 128 * 1024
_MAP_LIMIT = 64 * 1024
_GROUPS = 4096
_RANGES = 340
_SENTINEL = (1 << 32) - 1
_CAPS = ("CapEff", "CapPrm", "CapInh", "CapAmb", "CapBnd")
_FIELDS = ("Uid", "Gid", "Groups", "NoNewPrivs", *_CAPS)


def _uint(value, limit):
    return type(value) is int and 0 <= value < limit


@dataclass(frozen=True, repr=False)
class CredentialIDs:
    real: int
    effective: int
    saved: int
    filesystem: int

    def __post_init__(self):
        if not all(_uint(v, _SENTINEL) for v in (
                self.real, self.effective, self.saved, self.filesystem)):
            raise ValueError("Invalid credential IDs")

    def matches(self, expected):
        return self.real == self.effective == self.saved == self.filesystem == expected


@dataclass(frozen=True, repr=False)
class NamespaceIdentity:
    device: int
    inode: int

    def __post_init__(self):
        if not (_uint(self.device, 1 << 64) and _uint(self.inode, 1 << 64) and self.inode):
            raise ValueError("Invalid namespace identity")


@dataclass(frozen=True, repr=False)
class IDRange:
    inside: int
    outside: int
    length: int

    def __post_init__(self):
        # The exclusive end may equal the reserved all-ones ID.
        if (not _uint(self.length, 1 << 32) or not self.length
                or any(not _uint(start, _SENTINEL) or start + self.length > _SENTINEL
                       for start in (self.inside, self.outside))):
            raise ValueError("Invalid mapping range")


@dataclass(frozen=True, repr=False)
class IDMapping:
    ranges: Tuple[IDRange, ...]

    def __post_init__(self):
        if (type(self.ranges) is not tuple or not 1 <= len(self.ranges) <= _RANGES
                or any(type(r) is not IDRange for r in self.ranges)):
            raise ValueError("Invalid mapping")
        inside = tuple(sorted(self.ranges, key=lambda r: r.inside))
        outside = sorted(self.ranges, key=lambda r: r.outside)
        if (any(a.inside + a.length > b.inside for a, b in zip(inside, inside[1:]))
                or any(a.outside + a.length > b.outside for a, b in zip(outside, outside[1:]))):
            raise ValueError("Overlapping mapping")
        object.__setattr__(self, "ranges", inside)


@dataclass(frozen=True, repr=False)
class ExecutionCredentials:
    thread_id: int
    mount_namespace: NamespaceIdentity
    user_namespace: NamespaceIdentity
    uid_map: IDMapping
    gid_map: IDMapping
    uid: CredentialIDs
    gid: CredentialIDs
    supplementary_gids: Tuple[int, ...]
    cap_effective: int
    cap_permitted: int
    cap_inheritable: int
    cap_ambient: int
    cap_bounding: int
    no_new_privileges: bool

    @property
    def capabilities(self):
        return (self.cap_effective, self.cap_permitted, self.cap_inheritable,
                self.cap_ambient, self.cap_bounding)

    def __post_init__(self):
        groups = self.supplementary_gids
        if (not _uint(self.thread_id, 1 << 31) or not self.thread_id
                or type(self.mount_namespace) is not NamespaceIdentity
                or type(self.user_namespace) is not NamespaceIdentity
                or type(self.uid_map) is not IDMapping or type(self.gid_map) is not IDMapping
                or type(self.uid) is not CredentialIDs or type(self.gid) is not CredentialIDs
                or type(groups) is not tuple or len(groups) > _GROUPS
                or any(not _uint(g, _SENTINEL) for g in groups)
                or any(not _uint(mask, 1 << 64) for mask in self.capabilities)
                or type(self.no_new_privileges) is not bool):
            raise ValueError("Invalid execution credentials")
        object.__setattr__(self, "supplementary_gids", tuple(sorted(set(groups))))


def _profile(expected, observed):
    if any(not 0 < v < _SENTINEL for v in (
            expected.uid, expected.gid, *expected.supplementary_gids)):
        yield Check(Reason.SERVICE_IDENTITY_INVALID, Readiness.BLOCKED, Retry.OPERATOR)
    if observed is None:
        return
    if (not observed.uid.matches(expected.uid) or not observed.gid.matches(expected.gid)
            or observed.supplementary_gids != expected.supplementary_gids):
        yield Check(Reason.SERVICE_IDENTITY_MISMATCH, Readiness.BLOCKED, Retry.OPERATOR)
    if any(observed.capabilities) or not observed.no_new_privileges:
        yield Check(Reason.SERVICE_PRIVILEGE_MISMATCH, Readiness.BLOCKED, Retry.OPERATOR)


_FAILURES = (
    Reason.NATIVE_PLATFORM_UNSUPPORTED, Reason.NATIVE_FACILITY_UNSUPPORTED,
    Reason.EVIDENCE_UNAVAILABLE, Reason.EVIDENCE_INCONSISTENT,
    Reason.ACQUISITION_LIMIT_EXCEEDED, Reason.ACQUISITION_CLEANUP_FAILED,
    Reason.CREDENTIAL_EVIDENCE_INVALID,
)


@dataclass(frozen=True, repr=False)
class CredentialAcquisition:
    expected: ServiceIdentity
    credentials: Optional[ExecutionCredentials]
    consistent: bool
    findings: Tuple[Check, ...]

    def __post_init__(self):
        if (type(self.expected) is not ServiceIdentity or type(self.consistent) is not bool
                or (self.credentials is not None and type(self.credentials) is not ExecutionCredentials)
                or self.consistent != (self.credentials is not None)
                or type(self.findings) is not tuple or any(type(c) is not Check for c in self.findings)):
            raise ValueError("Invalid credential acquisition")
        profile = tuple(_profile(self.expected, self.credentials))
        failures = tuple(c for c in self.findings if c.reason in _FAILURES)
        if (self.consistent == bool(failures)
                or any(c.readiness is not Readiness.UNKNOWN for c in failures)
                or self.findings != profile + failures):
            raise ValueError("Contradictory credential findings")


class _Operations(_Linux):
    @staticmethod
    def thread_id():
        return threading.get_native_id()

    @staticmethod
    def namespace_identity(kind):
        info = os.stat(_PROC + "ns/" + kind)
        return NamespaceIdentity(info.st_dev, info.st_ino)


def _numbers(value, count=None):
    if not re.fullmatch(r"[0-9 \t]*", value):
        raise ValueError("Invalid numeric field")
    fields = value.split()
    if count is None and len(fields) > _GROUPS:
        raise _Failure(Reason.ACQUISITION_LIMIT_EXCEEDED)
    if (count is not None and len(fields) != count) or any(len(x) > 10 for x in fields):
        raise ValueError("Invalid numeric field")
    return tuple(map(int, fields))


def _mapping(text):
    lines = text[:-1].split("\n")
    if len(lines) > _RANGES:
        raise _Failure(Reason.ACQUISITION_LIMIT_EXCEEDED)
    return IDMapping(tuple(IDRange(*_numbers(line, 3)) for line in lines))


def _status(text):
    fields = {}
    for line in text.split("\n"):
        name, sep, value = line.partition(":")
        if name.strip(" \t") in _FIELDS:
            if not sep or name not in _FIELDS or name in fields:
                raise ValueError("Invalid credential field")
            fields[name] = value.strip(" \t")
    if (len(fields) != len(_FIELDS) or fields["NoNewPrivs"] not in ("0", "1")
            or any(not re.fullmatch(r"[0-9A-Fa-f]{1,16}", fields[k]) for k in _CAPS)):
        raise ValueError("Invalid credential status")
    return (CredentialIDs(*_numbers(fields["Uid"], 4)),
            CredentialIDs(*_numbers(fields["Gid"], 4)),
            _numbers(fields["Groups"]), *(int(fields[k], 16) for k in _CAPS),
            fields["NoNewPrivs"] == "1")


def _binding(ops):
    return ops.thread_id(), ops.namespace_identity("mnt"), ops.namespace_identity("user")


def _sample(ops, binding, cleanup):
    def read(name, limit):
        text = _read_source(ops, _PROC + name, limit, cleanup)
        if "\x00" in text:
            raise ValueError("Invalid credential source")
        return text

    status = _status(read("status", _STATUS_LIMIT))
    uid = _mapping(read("uid_map", _MAP_LIMIT))
    gid = _mapping(read("gid_map", _MAP_LIMIT))
    return ExecutionCredentials(*binding, uid, gid, *status)


def _observe(ops, cleanup):
    if not ops.supported():
        raise _Failure(Reason.NATIVE_PLATFORM_UNSUPPORTED)
    revalidating = False
    try:
        binding = _binding(ops)
        first = _sample(ops, binding, cleanup)
        revalidating = True
        if _binding(ops) != binding:
            raise _disputed()
        last = _sample(ops, binding, cleanup)
        if _binding(ops) != binding or first != last:
            raise _disputed()
        return first
    except ValueError:
        if revalidating:
            raise _disputed() from None
        raise _Failure(Reason.CREDENTIAL_EVIDENCE_INVALID) from None


def acquire_credentials(expected: ServiceIdentity, *, operations=None) -> CredentialAcquisition:
    """Compare two same-thread samples. Never establish service-context trust."""
    if type(expected) is not ServiceIdentity:
        raise TypeError("Expected independent service identity")
    ops = _Operations() if operations is None else operations
    issues = []
    credentials = None
    try:
        sample = _observe(ops, issues)
        if not issues:
            credentials = sample
    except _Failure as failure:
        issues.append(failure.issue)
    except OSError as exc:
        if exc.errno == errno.ENOSYS:
            issues.append(_issue(Reason.NATIVE_FACILITY_UNSUPPORTED))
        elif exc.errno in (errno.EBADF, errno.ESTALE):
            issues.append(_disputed().issue)
        else:
            issues.append(_issue(Reason.EVIDENCE_UNAVAILABLE, Retry.AUTOMATIC))
    findings = tuple(_profile(expected, credentials)) + tuple(issues)
    return CredentialAcquisition(expected, credentials, credentials is not None, findings)
