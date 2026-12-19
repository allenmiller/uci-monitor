"""Provisional descriptor capacity observations. No policy or startup decisions."""

from dataclasses import dataclass
import errno
import os
import stat
from typing import Optional, Tuple

from .deployment import Check, Readiness, Reason, Retry
from .directory_safety import DirectoryMetadata
from .linux_directory import DirectoryAcquisition, DirectoryWalk, WalkWindow, _Linux as _DirectoryOps
from .linux_mounts import _Failure, _descriptor_mount_id, _disputed, _issue
from .storage_capacity import CapacityEvidence, CapacityMeasurement
from .storage_identity import Acquisition


_FAILURES = (
    Reason.EVIDENCE_INCONSISTENT, Reason.EVIDENCE_UNAVAILABLE,
    Reason.NATIVE_PLATFORM_UNSUPPORTED, Reason.NATIVE_FACILITY_UNSUPPORTED,
    Reason.ACQUISITION_CLEANUP_FAILED, Reason.ACQUISITION_LIMIT_EXCEEDED,
    Reason.FDINFO_INVALID, Reason.CAPACITY_EVIDENCE_INVALID,
)
_DISPUTES = (Reason.EVIDENCE_INCONSISTENT, Reason.ACQUISITION_CLEANUP_FAILED)


def _namespace_valid(value):
    return (type(value) is tuple and len(value) == 2
            and all(type(n) is int and 0 <= n < (1 << 64) for n in value)
            and value[1] > 0)


@dataclass(frozen=True, repr=False)
class CapacityAcquisition:
    """Local consistency only. No descriptor, path revalidation or mount assurance."""

    evidence: CapacityEvidence
    window: WalkWindow
    metadata: Optional[DirectoryMetadata]
    namespace: Optional[Tuple[int, int]]
    read_only: Optional[bool]
    consistent: bool
    findings: Tuple[Check, ...]

    def __post_init__(self):
        e = self.evidence
        if (type(e) is not CapacityEvidence or type(self.window) is not WalkWindow
                or type(self.consistent) is not bool or self.consistent != e.consistent
                or type(self.findings) is not tuple
                or any(type(c) is not Check or c.readiness is not Readiness.UNKNOWN
                       or c.reason not in _FAILURES
                       or (c.reason is Reason.EVIDENCE_UNAVAILABLE and c.retry is not Retry.AUTOMATIC)
                       for c in self.findings)):
            raise ValueError("Invalid capacity acquisition")
        if e.acquisition is Acquisition.COMPLETE:
            m = self.metadata
            if (not self.consistent or self.findings or type(self.read_only) is not bool
                    or not _namespace_valid(self.namespace) or type(m) is not DirectoryMetadata
                    or not stat.S_ISDIR(m.mode) or m.mount_id is None
                    or (m.mount_id, m.device) != (e.mount_id, e.device)
                    or type(e.measurement) is not CapacityMeasurement):
                raise ValueError("Invalid capacity association")
            return

        disputed = any(c.reason in _DISPUTES for c in self.findings)
        expected = Acquisition.INCOMPLETE if disputed else Acquisition.UNAVAILABLE
        payload = (self.metadata, self.namespace, self.read_only, e.mount_id, e.device, e.measurement)
        if (not self.findings or e.acquisition is not expected or self.consistent == disputed
                or any(value is not None for value in payload)):
            raise ValueError("Contradictory capacity failure")

    def matches_finalized_walk(self, result: DirectoryAcquisition) -> bool:
        """Necessary local binding only. Never establishes coordinated consistency."""
        return (self.metadata is not None and result.consistent and self.window is result.window
                and result.evidence.acquisition is Acquisition.COMPLETE
                and result.evidence.archive_directory == self.evidence.archive_directory
                and result.evidence.components[-1].path == self.evidence.archive_directory
                and result.evidence.components[-1].metadata is self.metadata)


class _Linux(_DirectoryOps):
    @staticmethod
    def readonly_mask():
        return getattr(os, "ST_RDONLY", None)

    @staticmethod
    def sample(fd):
        if not hasattr(os, "fstatvfs"):
            raise _Failure(Reason.NATIVE_FACILITY_UNSUPPORTED)
        return os.fstatvfs(fd)


def _verify(ops, fd, leaf, cleanup, *, final=False):
    desc = ops.descriptor(fd)
    if (desc.kind != stat.S_IFDIR or desc.access_mode != os.O_RDONLY
            or (desc.device, desc.inode) != (leaf.device, leaf.inode)
            or ops.inspect(fd) != (leaf.mode, leaf.uid, leaf.gid, leaf.device, leaf.inode)):
        raise _disputed()
    try:
        mount = _descriptor_mount_id(ops, fd, cleanup, revalidating=final)
    except _Failure as failure:
        # The shared procfs reader reports unsupported encoding as operator-unavailable.
        if (failure.issue.reason is Reason.EVIDENCE_UNAVAILABLE
                and failure.issue.retry is Retry.OPERATOR):
            raise _Failure(Reason.FDINFO_INVALID) from None
        raise
    if mount != leaf.mount_id or cleanup:
        raise _disputed()


def _decode(raw, mask):
    # Scalar shape only. Range checks belong to the portable identity-gated evaluator.
    values = tuple(getattr(raw, name, None) for name in (
        "f_frsize", "f_blocks", "f_bfree", "f_bavail", "f_files", "f_ffree", "f_favail",
    ))
    flags = getattr(raw, "f_flag", None)
    if type(flags) is not int or flags < 0 or any(type(n) is not int for n in values):
        raise _Failure(Reason.CAPACITY_EVIDENCE_INVALID)
    return CapacityMeasurement(*values), bool(flags & mask)


def _error(exc):
    if exc.errno in (errno.EBADF, errno.ESTALE, errno.ENODEV):
        return _disputed().issue
    if exc.errno == errno.ENOSYS:
        return _issue(Reason.NATIVE_FACILITY_UNSUPPORTED)
    if exc.errno == errno.EOVERFLOW:
        return _issue(Reason.CAPACITY_EVIDENCE_INVALID)
    return _issue(Reason.EVIDENCE_UNAVAILABLE, Retry.AUTOMATIC)


def acquire_directory_capacity(walk: DirectoryWalk, *, operations=None) -> CapacityAcquisition:
    """Borrow only during an active walk. Recheck even after a malformed sample."""
    ops = _Linux() if operations is None else operations
    observation = walk.observation
    path = observation.archive_directory
    fd = walk.readable_archive_fd
    findings = []
    cleanup = []
    try:
        if fd is None:
            raise _Failure(Reason.EVIDENCE_UNAVAILABLE, Retry.AUTOMATIC)
        if not ops.supported():
            raise _Failure(Reason.NATIVE_PLATFORM_UNSUPPORTED)
        mask = ops.readonly_mask()
        if (not ops.descriptor_supported() or type(mask) is not int
                or mask <= 0 or mask & (mask - 1)):
            raise _Failure(Reason.NATIVE_FACILITY_UNSUPPORTED)
        leaf = observation.components[-1].metadata
        namespace = ops.namespace()
        if not _namespace_valid(namespace):
            raise _disputed()
        _verify(ops, fd, leaf, cleanup)
        try:
            measurement, read_only = _decode(ops.sample(fd), mask)
        except _Failure as failure:
            findings.append(failure.issue)
        except OSError as exc:
            issue = _error(exc)
            if issue.reason is Reason.EVIDENCE_INCONSISTENT:
                raise _disputed() from None
            findings.append(issue)
        _verify(ops, fd, leaf, cleanup, final=True)
        end = ops.namespace()
        if not _namespace_valid(end) or namespace != end:
            raise _disputed()
        if not findings:
            evidence = CapacityEvidence(Acquisition.COMPLETE, path, True, leaf.mount_id,
                                        leaf.device, measurement)
            return CapacityAcquisition(evidence, walk.window, leaf, namespace, read_only, True, ())
    except _Failure as failure:
        findings.append(failure.issue)
    except OSError as exc:
        findings.append(_error(exc))

    findings.extend(cleanup)
    consistent = not any(c.reason in _DISPUTES for c in findings)
    status = Acquisition.UNAVAILABLE if consistent else Acquisition.INCOMPLETE
    return CapacityAcquisition(CapacityEvidence(status, path, consistent), walk.window,
                               None, None, None, consistent, tuple(findings))
