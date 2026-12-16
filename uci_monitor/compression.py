"""Prepare verified temporary gzip copies under the writer's UTC date lock.

Only prepare_compression acquires a lock. Callers using lower-level helpers
on archive files must hold that same lock for the entire operation.
"""

import gzip
import hashlib
import os
import shutil
import stat
import tempfile
import zlib
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path

from .filesystem import validate_private_directory
from .locking import archive_lock


BUFFER_SIZE = 128 * 1024


class InvalidArchive(ValueError):
    """The source is unsafe, incomplete or ineligible."""


class SourceChanged(InvalidArchive):
    """The source path or open file changed during preparation."""


class VerificationError(ValueError):
    """Gzip decoding or comparison with the original failed."""


@dataclass(frozen=True)
class Digest:
    sha256: str
    byte_count: int


def stream_digest(stream):
    """Hash a binary stream from its current position through EOF."""
    digest = hashlib.sha256()
    count = 0
    while True:
        chunk = stream.read(BUFFER_SIZE)
        if not chunk:
            return Digest(digest.hexdigest(), count)
        count += len(chunk)
        digest.update(chunk)


def verify_gzip(stream, expected):
    """Read a seekable gzip stream through its trailer and compare both fields."""
    if stream.seek(0, os.SEEK_END) == 0:
        raise VerificationError("Empty gzip stream")
    stream.seek(0)
    try:
        with gzip.GzipFile(fileobj=stream, mode="rb") as decoded:
            actual = stream_digest(decoded)
    except (gzip.BadGzipFile, EOFError, zlib.error):
        raise VerificationError("Invalid or truncated gzip stream") from None
    if actual != expected:
        raise VerificationError("Uncompressed SHA-256 or byte count mismatch")
    return actual


def _fingerprint(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns,
            info.st_ctime_ns, info.st_nlink)


def _check_source(path, original, source=None):
    try:
        current = path.lstat()
    except FileNotFoundError as exc:
        raise SourceChanged("Source disappeared") from exc
    expected = _fingerprint(original)
    if _fingerprint(current) != expected:
        raise SourceChanged("Source identity or metadata changed")
    if source is not None and _fingerprint(os.fstat(source.fileno())) != expected:
        raise SourceChanged("Source identity or metadata changed")


@contextmanager
def open_source(path):
    """Open a locked, nonempty, newline-terminated regular archive read-only."""
    path = Path(path)
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise InvalidArchive("Expected a singly linked regular archive")
    if not info.st_size:
        raise InvalidArchive("Empty archive")
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with open(path, "rb", opener=lambda name, _: os.open(name, flags)) as source:
        original = info
        _check_source(path, original, source)
        source.seek(-1, os.SEEK_END)
        if source.read(1) != b"\n":
            raise InvalidArchive("Missing final newline")
        source.seek(0)
        yield source, original


@contextmanager
def temporary_gzip(source, directory, *, level=6):
    """Compress a locked source into a private scratch file scoped to this block."""
    with tempfile.NamedTemporaryFile(
        dir=directory, prefix=".inform-", suffix=".gz.tmp", delete=False
    ) as raw:
        path = Path(raw.name)
        identity = os.fstat(raw.fileno())
        try:
            source.seek(0)
            with gzip.GzipFile(
                filename="", mode="wb", fileobj=raw, compresslevel=level, mtime=0
            ) as compressed:
                shutil.copyfileobj(source, compressed, length=BUFFER_SIZE)
            raw.flush()
            os.fsync(raw.fileno())
            yield raw
        finally:
            # Never remove a different file put at our temporary pathname.
            try:
                current = path.lstat()
            except FileNotFoundError:
                pass
            else:
                if os.path.samestat(identity, current):
                    path.unlink()


@dataclass(frozen=True)
class PreparedArchive:
    """Temporary copy and source metadata, valid only inside the locked context."""

    source_path: Path
    temporary_path: Path
    digest: Digest
    source_identity: os.stat_result

    def check_source(self):
        """Recheck the source pathname before a future publication step."""
        _check_source(self.source_path, self.source_identity)


@contextmanager
def prepare_compression(directory, day: date, *, level=6):
    """Yield a verified copy while retaining the nonblocking exclusive date lock.

    LockBusy means skip this date. The temporary name is removed on context
    exit. No final archive is published and the source is never opened writable.
    """
    directory = Path(directory)
    validate_private_directory(directory)
    with archive_lock(directory, day, blocking=False):
        if day >= datetime.now(timezone.utc).date():
            raise InvalidArchive("Expected a completed UTC day")
        path = directory / f"inform-{day.isoformat()}.jsonl"
        with open_source(path) as (source, original):
            expected = stream_digest(source)
            _check_source(path, original, source)
            if expected.byte_count != original.st_size:
                raise SourceChanged("Source size changed while hashing")
            with temporary_gzip(source, directory, level=level) as raw:
                _check_source(path, original, source)
                verify_gzip(raw, expected)
                _check_source(path, original, source)
                temporary = Path(raw.name)
                if not os.path.samestat(temporary.lstat(), os.fstat(raw.fileno())):
                    raise VerificationError("Temporary path changed")
                yield PreparedArchive(path, temporary, expected, original)
