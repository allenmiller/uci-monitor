"""Advisory locks for cooperating processes in a private local archive directory.

Keep lock files in place, even after release. Replacing a file would let
different processes lock different inodes for the same archive.
"""

import errno
import fcntl
import os
import stat
from contextlib import ExitStack, contextmanager
from datetime import date
from pathlib import Path


class LockBusy(RuntimeError):
    """Another process holds a requested nonblocking lock."""


def collector_lock(directory):
    """Return a nonblocking exclusive lock for the collector's lifetime."""
    return _exclusive_lock(Path(directory), ".collector.lock", blocking=False)


def archive_lock(directory, day: date, *, blocking=True):
    """Lock a UTC capture date. Use blocking=False to skip busy dates."""
    if type(day) is not date:
        raise TypeError("day must be a datetime.date")
    return _exclusive_lock(
        Path(directory), f".inform-{day.isoformat()}.lock", blocking=blocking
    )


def _check_file(info, path):
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise OSError(errno.EINVAL, "Expected a singly linked regular lock file", path)


@contextmanager
def _exclusive_lock(directory, name, *, blocking):
    path = directory / name
    with ExitStack() as stack:
        directory_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        directory_fd = os.open(directory, directory_flags)
        stack.callback(os.close, directory_fd)
        # Avoid opening devices and FIFOs. Check the opened descriptor too.
        try:
            info = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            _check_file(info, path)

        flags = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK
        fd = os.open(name, flags, 0o600, dir_fd=directory_fd)
        stack.callback(os.close, fd)

        _check_file(os.fstat(fd), path)
        operation = fcntl.LOCK_EX
        if not blocking:
            operation |= fcntl.LOCK_NB
        try:
            fcntl.flock(fd, operation)
        except OSError as exc:
            if not blocking and exc.errno in (errno.EAGAIN, errno.EWOULDBLOCK):
                raise LockBusy(f"Lock already held: {path}") from exc
            raise
        os.fchmod(fd, 0o600)
        yield path
