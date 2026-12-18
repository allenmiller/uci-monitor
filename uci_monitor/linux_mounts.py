"""Bounded, descriptor-associated mount observations. No traversal or UUID query."""

from dataclasses import dataclass
import errno
import os
import re
import stat
import sys
from typing import Optional, Tuple

from .deployment import Check, DeploymentPolicy, Readiness, Reason, Retry
from .storage_identity import Acquisition, StorageIdentityEvidence, parse_mountinfo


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
    Reason.EVIDENCE_UNAVAILABLE,
)


@dataclass(frozen=True, repr=False)
class IdentityAcquisition:
    evidence: StorageIdentityEvidence
    consistent: bool
    findings: Tuple[Check, ...] = ()

    def __post_init__(self):
        e = self.evidence
        if (not isinstance(e, StorageIdentityEvidence) or e.uuid is not None
                or type(self.consistent) is not bool or type(self.findings) is not tuple
                or any(not isinstance(c, Check) or c.reason not in _REASONS
                       or c.readiness is not Readiness.UNKNOWN for c in self.findings)):
            raise ValueError("Invalid mount acquisition")
        if self.consistent:
            if e.acquisition is not Acquisition.COMPLETE or self.findings:
                raise ValueError("Contradictory mount acquisition")
        elif (not self.findings or e.acquisition is Acquisition.COMPLETE
              or e.mountinfo or e.effective_mount_id is not None):
            raise ValueError("Untrusted mount acquisition")


class _Linux:
    """All native calls stay behind this boundary, including platform selection."""

    @staticmethod
    def supported():
        return sys.platform == "linux"

    @staticmethod
    def descriptor_supported():
        return hasattr(os, "O_PATH")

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


def _observe(ops, archive, fd, cleanup):
    try:
        namespace = ops.namespace()
        first, before = _table(ops, cleanup)
    except OSError:
        raise _Failure(Reason.EVIDENCE_UNAVAILABLE, Retry.AUTOMATIC,
                       Acquisition.UNAVAILABLE) from None
    mount_id = None
    if fd is not None and before is not None:
        if not ops.descriptor_supported():
            raise _Failure(Reason.NATIVE_FACILITY_UNSUPPORTED)
        descriptor = ops.descriptor(fd)
        if descriptor.kind != stat.S_IFDIR or descriptor.access_mode != os.O_RDONLY:
            if ops.descriptor(fd) != descriptor:
                raise _disputed()
            raise _Failure(Reason.EVIDENCE_UNAVAILABLE)
        source = _FDINFO + str(fd)
        mount_id = _mount_id(_read_source(ops, source, _READ_LIMIT, cleanup))

    last, after = _table(ops, cleanup)
    if mount_id is not None:
        final_info = _read_source(ops, source, _READ_LIMIT, cleanup)
        if _mount_id(final_info, revalidating=True) != mount_id or ops.descriptor(fd) != descriptor:
            raise _disputed()
    if namespace != ops.namespace():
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
    return StorageIdentityEvidence(Acquisition.COMPLETE, archive, first, mount_id)


def acquire_storage_identity(policy: DeploymentPolicy, directory_fd: Optional[int], *,
                             operations=None) -> IdentityAcquisition:
    """Borrow a stable directory fd in one thread. None requests topology only."""
    if directory_fd is not None and (type(directory_fd) is not int
                                     or not 0 <= directory_fd <= 0x7fffffff):
        raise ValueError("Invalid borrowed descriptor")
    ops = _Linux() if operations is None else operations
    archive = policy.archive_directory
    issues = []
    status = Acquisition.INCOMPLETE
    try:
        if not ops.supported():
            raise _Failure(Reason.NATIVE_PLATFORM_UNSUPPORTED, status=Acquisition.UNAVAILABLE)
        evidence = _observe(ops, archive, directory_fd, issues)
    except _Failure as failure:
        issues.append(failure.issue)
        status = failure.status
    except OSError as exc:
        reason = (Reason.EVIDENCE_INCONSISTENT if exc.errno in (errno.EBADF, errno.ESTALE)
                  else Reason.EVIDENCE_UNAVAILABLE)
        issues.append(_issue(reason, Retry.AUTOMATIC))
    if issues:
        # Strip stale observations even for callers evaluating the nested value alone.
        return IdentityAcquisition(StorageIdentityEvidence(status, archive), False, tuple(issues))
    return IdentityAcquisition(evidence, True)
