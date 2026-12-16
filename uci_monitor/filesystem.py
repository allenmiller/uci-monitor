"""Local filesystem operations for private telemetry archives."""

import os
import stat
from contextlib import contextmanager


@contextmanager
def directory_fd(path):
    """Open a directory without following a final symlink."""
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        yield fd
    finally:
        os.close(fd)


def sync_directory(path):
    """Persist directory entry changes or propagate the operating system error."""
    with directory_fd(path) as fd:
        os.fsync(fd)


def ensure_private_directory(path):
    """Create the archive directory or validate it without changing its mode."""
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    validate_private_directory(path)


def validate_private_directory(path):
    """Check an existing archive directory without creating or changing it."""
    with directory_fd(path) as fd:
        info = os.fstat(fd)
        if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
            raise PermissionError(
                f"Archive directory must belong to the effective user and have mode 0700: {path}"
            )


def _check_archive(info, path):
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise OSError(f"Expected a singly linked regular archive: {path}")


def open_archive_file(path):
    """Avoid opening special files and recheck the actual descriptor."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        pass
    else:
        _check_archive(info, path)

    flags = os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW | os.O_NONBLOCK
    fd = os.open(path, flags, 0o600)
    try:
        _check_archive(os.fstat(fd), path)
        os.fchmod(fd, 0o600)
        return os.fdopen(fd, "a+b", buffering=0)
    except BaseException:
        os.close(fd)
        raise
