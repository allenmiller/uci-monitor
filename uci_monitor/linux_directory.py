"""Linux structural observations only. No access attestation or pathname revalidation."""

from contextlib import ExitStack
from dataclasses import dataclass, field
import errno
import os
import stat
from typing import Tuple

from .deployment import Check, DeploymentPolicy, Readiness, Reason, Retry
from .directory_safety import (
    ComponentStatus, DirectoryComponent, DirectoryMetadata, DirectorySafetyEvidence,
)
from .linux_mounts import (
    _Linux as _MountOperations, _Failure, _descriptor_mount_id, _disputed, _issue,
)
from .storage_identity import Acquisition


_LOCAL_FAILURES = (Reason.EVIDENCE_UNAVAILABLE, Reason.NATIVE_FACILITY_UNSUPPORTED)
_FAILURES = _LOCAL_FAILURES + (
    Reason.EVIDENCE_INCONSISTENT, Reason.NATIVE_PLATFORM_UNSUPPORTED,
    Reason.ACQUISITION_CLEANUP_FAILED, Reason.ACQUISITION_LIMIT_EXCEEDED,
    Reason.DIRECTORY_EVIDENCE_INVALID, Reason.FDINFO_INVALID,
)


class WalkWindow:
    """Process-local association by identity only. No descriptors or authority."""

    __slots__ = ()


@dataclass(frozen=True, repr=False)
class DirectoryAcquisition:
    """Final result. Consistency refers only to the local descriptor observations."""

    evidence: DirectorySafetyEvidence
    consistent: bool
    findings: Tuple[Check, ...]
    window: WalkWindow = field(default_factory=WalkWindow, compare=False)

    def __post_init__(self):
        e = self.evidence
        if (type(self.window) is not WalkWindow or not isinstance(e, DirectorySafetyEvidence)
                or type(self.consistent) is not bool
                or type(self.findings) is not tuple
                or any(not isinstance(c, Check) or c.reason not in _FAILURES
                       or c.readiness is not Readiness.UNKNOWN for c in self.findings)):
            raise ValueError("Invalid directory acquisition")
        if (e.observed_identity is not None or e.context_verified
                or any(part.access is not None for part in e.components)):
            raise ValueError("Unexpected service observations")
        # A partial walk can be locally consistent even when it stops at an obstruction.
        if self.consistent:
            if (not e.components or e.acquisition is Acquisition.UNAVAILABLE
                    or any(c.reason not in _LOCAL_FAILURES for c in self.findings)):
                raise ValueError("Contradictory directory acquisition")
        elif e.components or e.acquisition is Acquisition.COMPLETE or not self.findings:
            raise ValueError("Untrusted directory acquisition")


class _Linux(_MountOperations):
    @staticmethod
    def open_path(name, parent):
        flags = os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC
        if parent is None:
            flags |= os.O_DIRECTORY
        return os.open(name, flags, dir_fd=parent)

    @staticmethod
    def open_readable(fd):
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        return os.open(".", flags, dir_fd=fd)

    @staticmethod
    def inspect(fd):
        info = os.fstat(fd)
        device = os.major(info.st_dev), os.minor(info.st_dev)
        return info.st_mode, info.st_uid, info.st_gid, device, info.st_ino


def _native_issue(exc):
    if exc.errno == errno.ENOSYS:
        return _issue(Reason.NATIVE_FACILITY_UNSUPPORTED)
    if exc.errno in (errno.EBADF, errno.ESTALE):
        return _issue(Reason.EVIDENCE_INCONSISTENT, Retry.AUTOMATIC)
    return _issue(Reason.EVIDENCE_UNAVAILABLE, Retry.AUTOMATIC)


def _open_failure(exc, *, child):
    if child and exc.errno == errno.ENOENT:
        return ComponentStatus.MISSING
    if exc.errno in (errno.EACCES, errno.EPERM):
        return ComponentStatus.INACCESSIBLE
    return ComponentStatus.UNAVAILABLE


class DirectoryWalk:
    """Single-use owner. Borrowers must never close, modify or retain descriptors."""

    def __init__(self, policy: DeploymentPolicy, *, operations=None):
        self._archive = policy.archive_directory
        self._ops = _Linux() if operations is None else operations
        self._window = WalkWindow()
        self._stack = ExitStack()
        self._started = self._live = False
        self._handles = []
        self._readable = None
        self._issues = []
        self._result = None

    @property
    def result(self):
        if self._result is None:
            raise RuntimeError("Acquisition has not finalized")
        return self._result

    @property
    def window(self):
        return self._window

    @property
    def observation(self):
        if not self._live:
            raise RuntimeError("Directory walk is not active")
        return self._observation

    @property
    def readable_archive_fd(self):
        """Borrow the verified readable descriptor, if available."""
        if not self._live:
            raise RuntimeError("Directory walk is not active")
        return self._readable

    def borrow_component(self, index):
        """Borrow an inspected O_PATH descriptor by root-first component index."""
        if not self._live:
            raise RuntimeError("Directory walk is not active")
        if type(index) is not int or not 0 <= index < len(self._handles):
            raise IndexError("No inspected component")
        return self._handles[index]

    def _own(self, fd):
        self._stack.callback(self._close, fd)
        return fd

    def _close(self, fd):
        try:
            self._ops.close(fd)
        except OSError:
            self._issues.append(_issue(Reason.ACQUISITION_CLEANUP_FAILED))

    def _metadata(self, fd):
        values = self._ops.inspect(fd)
        mount_id = _descriptor_mount_id(self._ops, fd, self._issues)
        if self._issues:
            raise _disputed()
        try:
            return DirectoryMetadata(*values, mount_id)
        except ValueError:
            raise _Failure(Reason.DIRECTORY_EVIDENCE_INVALID) from None

    def _evidence(self, status, components=()):
        return DirectorySafetyEvidence(status, self._archive, None, False, tuple(components))

    def _walk(self):
        ops = self._ops
        if not ops.supported():
            raise _Failure(Reason.NATIVE_PLATFORM_UNSUPPORTED, status=Acquisition.UNAVAILABLE)
        if not ops.descriptor_supported():
            raise _Failure(Reason.NATIVE_FACILITY_UNSUPPORTED, status=Acquisition.UNAVAILABLE)
        names = self._archive.parts
        if (len(names) > 32 or len(os.fsencode(self._archive)) > 4096
                or any(len(os.fsencode(name)) > 255 for name in names)):
            raise _Failure(Reason.ACQUISITION_LIMIT_EXCEEDED)

        components = []
        seen = set()
        parent = None
        for path in (*reversed(self._archive.parents), self._archive):
            name = "/" if parent is None else path.name
            try:
                fd = self._own(ops.open_path(name, parent))
            except OSError as exc:
                issue = _native_issue(exc)
                if issue.reason is Reason.EVIDENCE_INCONSISTENT:
                    raise _disputed() from None
                if issue.retry is Retry.OPERATOR:
                    self._issues.append(issue)
                status = _open_failure(exc, child=parent is not None)
                components.append(DirectoryComponent(path, status))
                return self._evidence(Acquisition.INCOMPLETE, components)

            meta = self._metadata(fd)
            key = meta.device, meta.inode
            if key in seen:
                raise _disputed()
            seen.add(key)
            self._handles.append(fd)
            components.append(DirectoryComponent(path, ComponentStatus.PRESENT, meta))
            if not stat.S_ISDIR(meta.mode):
                break
            if path == self._archive:
                try:
                    readable = self._own(ops.open_readable(fd))
                except OSError as exc:
                    # The pinned object still matters for exposed fallback protection.
                    issue = _native_issue(exc)
                    if issue.reason is Reason.EVIDENCE_INCONSISTENT:
                        raise _disputed() from None
                    self._issues.append(issue)
                else:
                    if self._metadata(readable) != meta:
                        raise _disputed()
                    self._readable = readable
            elif meta.uid != 0 or meta.mode & 0o022:
                break  # Stop before traversing an unsafe ancestor.
            parent = fd
        status = Acquisition.COMPLETE if len(components) == len(names) else Acquisition.INCOMPLETE
        return self._evidence(status, components)

    def _discard(self, status=Acquisition.INCOMPLETE):
        self._handles.clear()
        self._readable = None
        self._observation = self._evidence(status)

    def __enter__(self):
        if self._started:
            raise RuntimeError("Directory walk cannot be reused")
        self._started = True
        try:
            self._observation = self._walk()
        except _Failure as failure:
            self._issues.append(failure.issue)
            self._discard(failure.status)
        except OSError as exc:
            self._issues.append(_native_issue(exc))
            self._discard()
        except BaseException:
            self._stack.close()
            raise
        self._live = True
        return self

    def __exit__(self, exc_type, exc, traceback):
        self._live = False
        self._handles.clear()
        self._readable = None
        self._stack.close()
        if exc_type is not None:
            self._issues.append(_issue(Reason.EVIDENCE_INCONSISTENT, Retry.AUTOMATIC))
        if exc_type is not None or any(
                issue.reason is Reason.ACQUISITION_CLEANUP_FAILED for issue in self._issues):
            self._discard()
        self._result = DirectoryAcquisition(
            self._observation, bool(self._observation.components), tuple(self._issues), self._window
        )
