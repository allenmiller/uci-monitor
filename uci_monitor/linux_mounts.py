"""Bounded, descriptor-associated mount observations. No traversal or startup authority."""

from dataclasses import dataclass, field
import errno
import os
from pathlib import Path
import re
import stat
import struct
import sys
from typing import Optional, Tuple
from uuid import UUID

from .deployment import Check, DeploymentPolicy, Readiness, Reason, Report, Retry
from .storage_identity import (
    Acquisition, StorageIdentityEvidence, UUIDEvidence, evaluate_storage_identity, parse_mountinfo,
)


# Linux arm64 generic _IOR(0x15, 0, struct fsuuid2). No native padding.
_FSUUID = struct.Struct("=B16s")
_GETFSUUID = (2 << 30) | (_FSUUID.size << 16) | (0x15 << 8)
_UUID_FAILURES = (Reason.NATIVE_FACILITY_UNSUPPORTED, Reason.UUID_INVALID)


_MOUNTINFO = "/proc/thread-self/mountinfo"
_FDINFO = "/proc/thread-self/fdinfo/"
_NAMESPACE = "/proc/thread-self/ns/mnt"
_TABLE_LIMIT = 4 * 1024 * 1024
_READ_LIMIT = 64 * 1024
_MAX_READS = 4096
_MAX_INTERRUPTS = 3
_REASONS = (
    Reason.NATIVE_PLATFORM_UNSUPPORTED, Reason.NATIVE_FACILITY_UNSUPPORTED,
    Reason.FDINFO_INVALID, Reason.ACQUISITION_LIMIT_EXCEEDED,
    Reason.ACQUISITION_CLEANUP_FAILED, Reason.EVIDENCE_INCONSISTENT,
    Reason.EVIDENCE_UNAVAILABLE, Reason.UUID_INVALID,
)


@dataclass(frozen=True, repr=False)
class _MountTrace:
    """Local association retained for coordination. Contains no live handles."""

    namespace: Tuple[int, int]
    inode: Optional[int]
    final_table: str
    window: object

    def __post_init__(self):
        # DirectoryWalk itself imports the bounded fdinfo reader.
        from .linux_directory import WalkWindow
        if (type(self.window) is not WalkWindow or type(self.namespace) is not tuple or len(self.namespace) != 2
                or any(type(n) is not int or not 0 <= n < 1 << 64 for n in self.namespace)
                or not self.namespace[1] or type(self.final_table) is not str
                or (self.inode is not None and (type(self.inode) is not int or self.inode <= 0))):
            raise ValueError("Invalid mount trace")


@dataclass(frozen=True, repr=False)
class IdentityAcquisition:
    evidence: StorageIdentityEvidence
    consistent: bool
    findings: Tuple[Check, ...] = ()
    trace: Optional[_MountTrace] = field(default=None, compare=False)

    def __post_init__(self):
        e = self.evidence
        if (self.trace is not None and (type(self.trace) is not _MountTrace or not self.consistent)):
            raise ValueError("Untrusted mount trace")
        if (not isinstance(e, StorageIdentityEvidence)
                or type(self.consistent) is not bool or type(self.findings) is not tuple
                or any(not isinstance(c, Check) or c.reason not in _REASONS
                       or c.readiness is not Readiness.UNKNOWN for c in self.findings)):
            raise ValueError("Invalid mount acquisition")
        if self.consistent:
            if e.acquisition is not Acquisition.COMPLETE:
                raise ValueError("Contradictory mount acquisition")
            if self.findings and (len(self.findings) != 1 or e.uuid is not None
                                  or self.findings[0].reason not in _UUID_FAILURES
                                  or self.findings[0].retry is not Retry.OPERATOR):
                raise ValueError("Contradictory UUID finding")
            if self.findings or e.uuid is not None:
                _validate_uuid_target(e)
        else:
            # A bad UUID response alone cannot dispute the mount observation.
            if (not self.findings or all(c.reason is Reason.UUID_INVALID for c in self.findings)
                    or e.acquisition is Acquisition.COMPLETE or e.uuid is not None
                    or e.mountinfo or e.effective_mount_id is not None):
                raise ValueError("Untrusted mount acquisition")

    def identity_report(self, policy: DeploymentPolicy) -> Report:
        """Preserve provider failures alongside independently evaluated mount facts."""
        if not self.consistent:
            return Report(self.findings)
        identity = evaluate_storage_identity(policy, self.evidence)
        return Report(identity.checks + self.findings)


class _Linux:
    """All native calls stay behind this boundary, including platform selection."""

    @staticmethod
    def supported():
        return sys.platform == "linux"

    @staticmethod
    def descriptor_supported():
        return hasattr(os, "O_PATH")

    @staticmethod
    def uuid_supported():
        return (os.uname().machine == "aarch64" and struct.calcsize("P") == 8
                and sys.byteorder == "little")

    @staticmethod
    def get_uuid(fd, buffer):
        import fcntl

        return fcntl.ioctl(fd, _GETFSUUID, buffer, True)

    @staticmethod
    def namespace():
        info = os.stat(_NAMESPACE)
        return info.st_dev, info.st_ino

    @staticmethod
    def open_source(path):
        return os.open(path, os.O_RDONLY | os.O_CLOEXEC)

    @staticmethod
    def read(fd, size):
        return os.read(fd, size)

    @staticmethod
    def close(fd):
        os.close(fd)

    @staticmethod
    def descriptor(fd):
        import fcntl

        info = os.fstat(fd)
        flags = fcntl.fcntl(fd, fcntl.F_GETFL)
        return _Descriptor((os.major(info.st_dev), os.minor(info.st_dev)), info.st_ino,
                           stat.S_IFMT(info.st_mode), flags & (os.O_ACCMODE | os.O_PATH))


@dataclass(frozen=True, repr=False)
class _Descriptor:
    device: Tuple[int, int]
    inode: int
    kind: int
    access_mode: int


def _issue(reason, retry=Retry.OPERATOR):
    return Check(reason, Readiness.UNKNOWN, retry)


class _Failure(Exception):
    def __init__(self, reason, retry=Retry.OPERATOR, status=Acquisition.INCOMPLETE):
        super().__init__(reason.value)
        self.issue = _issue(reason, retry)
        self.status = status


def _disputed():
    return _Failure(Reason.EVIDENCE_INCONSISTENT, Retry.AUTOMATIC)


def _read_source(ops, path, limit, cleanup):
    fd = ops.open_source(path)
    try:
        data = bytearray()
        interrupts = 0
        for _ in range(_MAX_READS):
            try:
                chunk = ops.read(fd, min(_READ_LIMIT, limit + 1 - len(data)))
            except InterruptedError:
                interrupts += 1
                if interrupts > _MAX_INTERRUPTS:
                    raise _Failure(Reason.EVIDENCE_UNAVAILABLE, Retry.AUTOMATIC) from None
                continue
            except OSError:
                raise _Failure(Reason.EVIDENCE_UNAVAILABLE, Retry.AUTOMATIC) from None
            if not chunk:
                if not data.endswith(b"\n"):
                    raise _Failure(Reason.EVIDENCE_UNAVAILABLE, Retry.AUTOMATIC)
                try:
                    return data.decode("utf-8")
                except UnicodeDecodeError:
                    raise _Failure(Reason.EVIDENCE_UNAVAILABLE) from None
            data.extend(chunk)
            if len(data) > limit:
                break
        raise _Failure(Reason.ACQUISITION_LIMIT_EXCEEDED)
    finally:
        try:
            ops.close(fd)
        except OSError:
            # The number may already have been reused. Never retry close.
            cleanup.append(_issue(Reason.ACQUISITION_CLEANUP_FAILED))


def _mount_id(text, *, revalidating=False):
    lines = [line for line in text.split("\n") if re.match(r"[ \t]*mnt_id\b", line)]
    if len(lines) == 1 and "\0" not in text:
        match = re.fullmatch(r"mnt_id:[ \t]*([0-9]{1,10})[ \t]*", lines[0])
        if match and 0 < int(match[1]) <= 0x7fffffff:
            return int(match[1])
    if revalidating:
        raise _disputed()
    raise _Failure(Reason.FDINFO_INVALID)


def _descriptor_mount_id(ops, fd, cleanup, *, revalidating=False):
    text = _read_source(ops, _FDINFO + str(fd), _READ_LIMIT, cleanup)
    return _mount_id(text, revalidating=revalidating)


def _table(ops, cleanup):
    text = _read_source(ops, _MOUNTINFO, _TABLE_LIMIT, cleanup)
    try:
        return text, parse_mountinfo(text)
    except ValueError:
        # The standalone evaluator owns complete but malformed table syntax.
        return text, None


def _topology(mounts, archive, mount_id):
    relevant = {m.mount_id: m for m in mounts if m.mountpoint == archive
                or m.mountpoint in archive.parents or m.mount_id == mount_id}
    # Include parent records even when outside the lexical chain. In particular,
    # a newly visible parent of the namespace root changes topology validity.
    parents = {m.parent_id for m in relevant.values()}
    relevant.update((m.mount_id, m) for m in mounts if m.mount_id in parents)
    return relevant


def _uuid_target(mounts, archive, mount_id):
    """Limit the query to an unambiguous covering ext4 directory mount."""
    chain = sorted((m for m in mounts if m.mountpoint == archive or m.mountpoint in archive.parents),
                   key=lambda m: len(m.mountpoint.parts))
    if (not chain or chain[0].mountpoint != Path("/")
            or len({m.mountpoint for m in chain}) != len(chain)
            or any(child.parent_id != parent.mount_id for parent, child in zip(chain, chain[1:]))):
        return None
    root = chain[0]
    if root.parent_id != root.mount_id and any(m.mount_id == root.parent_id for m in mounts):
        return None
    actual = chain[-1]
    if actual.mount_id == mount_id and actual.filesystem_type == "ext4":
        return actual
    return None


def _validate_uuid_target(e):
    if not e.mountinfo.endswith("\n"):
        raise ValueError("Incomplete UUID association")
    mount = _uuid_target(parse_mountinfo(e.mountinfo), e.archive_directory, e.effective_mount_id)
    if mount is None:
        raise ValueError("Invalid UUID association")
    if e.uuid is not None:
        try:
            parsed = UUID(e.uuid.value)
        except ValueError:
            raise ValueError("Invalid observed UUID") from None
        if not parsed.int or str(parsed) != e.uuid.value or e.uuid.device != mount.device:
            raise ValueError("Invalid observed UUID")


def _query_uuid(ops, fd, device, findings):
    """Keep UUID-only operator findings separate from mount-window failures."""
    if not ops.uuid_supported():
        findings.append(_issue(Reason.NATIVE_FACILITY_UNSUPPORTED))
        return None
    buffer = bytearray(_FSUUID.size)
    try:
        result = ops.get_uuid(fd, buffer)
    except OSError as exc:
        if exc.errno in (errno.EBADF, errno.ESTALE, errno.ENODEV):
            raise _disputed() from None
        if exc.errno in (errno.ENOTTY, errno.EOPNOTSUPP, errno.ENOSYS):
            findings.append(_issue(Reason.NATIVE_FACILITY_UNSUPPORTED))
        # The existing evaluator reports UUID_UNAVAILABLE for missing values.
        return None
    if type(result) is int and result == 0 and len(buffer) == _FSUUID.size:
        length, raw = _FSUUID.unpack(buffer)
        if length == 16 and any(raw):
            return UUIDEvidence(device, str(UUID(bytes=raw)))
    findings.append(_issue(Reason.UUID_INVALID))
    return None


def _observe(ops, policy, fd, cleanup, uuid_findings, window):
    archive = policy.archive_directory
    try:
        namespace = ops.namespace()
        first, before = _table(ops, cleanup)
    except OSError:
        raise _Failure(Reason.EVIDENCE_UNAVAILABLE, Retry.AUTOMATIC,
                       Acquisition.UNAVAILABLE) from None
    mount_id = None
    uuid = None
    if fd is not None and before is not None:
        if not ops.descriptor_supported():
            raise _Failure(Reason.NATIVE_FACILITY_UNSUPPORTED)
        descriptor = ops.descriptor(fd)
        if descriptor.kind != stat.S_IFDIR or descriptor.access_mode != os.O_RDONLY:
            if ops.descriptor(fd) != descriptor:
                raise _disputed()
            raise _Failure(Reason.EVIDENCE_UNAVAILABLE)
        mount_id = _descriptor_mount_id(ops, fd, cleanup)

        target = _uuid_target(before, archive, mount_id)
        if (not cleanup and target is not None and target.mountpoint == policy.mountpoint
                and target.device == descriptor.device):
            uuid = _query_uuid(ops, fd, descriptor.device, uuid_findings)

    last, after = _table(ops, cleanup)
    if mount_id is not None:
        final_id = _descriptor_mount_id(ops, fd, cleanup, revalidating=True)
        if final_id != mount_id or ops.descriptor(fd) != descriptor:
            raise _disputed()
    end_namespace = ops.namespace()
    if namespace != end_namespace:
        raise _disputed()
    if before is None or after is None:
        if first != last:
            raise _disputed()
    else:
        topology = _topology(before, archive, mount_id)
        if topology != _topology(after, archive, mount_id):
            raise _disputed()
        if mount_id is not None:
            mount = topology.get(mount_id)
            if mount is None or mount.device != descriptor.device:
                raise _disputed()
            # Keep stacked mounts for the existing ambiguity check. A descriptor
            # from outside the deepest covering set cannot support this sample.
            covering = [m for m in before if m.mountpoint == archive
                        or m.mountpoint in archive.parents]
            if (mount not in covering or
                    any(len(m.mountpoint.parts) > len(mount.mountpoint.parts) for m in covering)):
                raise _disputed()
    trace = None
    if window is not None:
        inode = descriptor.inode if mount_id is not None else None
        try:
            trace = _MountTrace(namespace, inode, last, window)
            # Python compares True equal to 1. Validate both raw pairs.
            _MountTrace(end_namespace, inode, last, window)
        except ValueError:
            raise _disputed() from None
    return StorageIdentityEvidence(Acquisition.COMPLETE, archive, first, mount_id, uuid), trace


def acquire_storage_identity(policy: DeploymentPolicy, directory_fd: Optional[int], *,
                             operations=None, _window=None) -> IdentityAcquisition:
    """Borrow a stable directory fd in one thread. None requests topology only."""
    if directory_fd is not None and (type(directory_fd) is not int
                                     or not 0 <= directory_fd <= 0x7fffffff):
        raise ValueError("Invalid borrowed descriptor")
    ops = _Linux() if operations is None else operations
    archive = policy.archive_directory
    issues = []
    uuid_findings = []
    status = Acquisition.INCOMPLETE
    try:
        if not ops.supported():
            raise _Failure(Reason.NATIVE_PLATFORM_UNSUPPORTED, status=Acquisition.UNAVAILABLE)
        evidence, trace = _observe(ops, policy, directory_fd, issues, uuid_findings, _window)
    except _Failure as failure:
        issues.append(failure.issue)
        status = failure.status
    except OSError as exc:
        reason = (Reason.EVIDENCE_INCONSISTENT if exc.errno in (errno.EBADF, errno.ESTALE)
                  else Reason.EVIDENCE_UNAVAILABLE)
        issues.append(_issue(reason, Retry.AUTOMATIC))
    if issues:
        # Strip stale observations even for callers evaluating the nested value alone.
        return IdentityAcquisition(StorageIdentityEvidence(status, archive), False,
                                   tuple(issues + uuid_findings))
    return IdentityAcquisition(evidence, True, tuple(uuid_findings), trace)
