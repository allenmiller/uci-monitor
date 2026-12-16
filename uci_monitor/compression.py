"""Prepare, publish and recover verified gzip copies under the UTC date lock.

prepare_compression and compress_archive acquire locks. preview_archive is
advisory and unlocked. Other helpers require the caller to hold the date lock.
"""

import gzip
import hashlib
import math
import os
import shutil
import stat
import tempfile
import zlib
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from .filesystem import (
    InvalidArchive,
    publication_state,
    stat_if_present,
    sync_directory,
    validate_private_directory,
)
from .locking import archive_lock


BUFFER_SIZE = 128 * 1024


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
                if current.st_nlink == 1 and os.path.samestat(identity, current):
                    path.unlink()


@dataclass(frozen=True)
class PreparedArchive:
    """Temporary copy and source metadata, valid only inside the locked context."""

    source_path: Path
    temporary_path: Path
    digest: Digest
    source_identity: os.stat_result
    temporary_identity: os.stat_result

    def check_source(self):
        """Recheck the source pathname before a future publication step."""
        _check_source(self.source_path, self.source_identity)


class IneligibleDate(InvalidArchive):
    """The UTC date has not completed its grace period."""


class RemovalError(OSError):
    """The JSONL source may already have been unlinked."""

    operation = "original removal"


@dataclass(frozen=True)
class CompressionResult:
    """Action is published, recovered, already_compressed or missing."""

    action: str
    original_retained: bool
    # Measurements are supplemental to the original action/retention identity.
    original_bytes: int = field(default=0, compare=False)
    gzip_bytes: int = field(default=0, compare=False)


@contextmanager
def _locked_archive(directory, day):
    directory = Path(directory)
    validate_private_directory(directory)
    with archive_lock(directory, day, blocking=False):
        yield directory / f"inform-{day.isoformat()}.jsonl"


def _check_eligibility(day, grace_hours, now, *, missing=False):
    if not math.isfinite(grace_hours) or grace_hours < 0:
        raise ValueError("grace_hours must be finite and nonnegative")
    reference = datetime.now(timezone.utc) if now is None else now
    if reference.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    if missing:
        return
    utc = reference.astimezone(timezone.utc)
    if day >= utc.date():
        raise IneligibleDate("Expected a completed UTC day")
    end = datetime.combine(day + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc)
    if (utc - end).total_seconds() < grace_hours * 3600:
        raise IneligibleDate("UTC archive day or grace period has not ended")


def _inspect_date(path, day, grace_hours, now):
    """Read metadata only. The caller must hold the lock for authoritative use."""
    info, temporary = publication_state(path)
    source = stat_if_present(path)
    if source is not None and (not stat.S_ISREG(source.st_mode) or source.st_nlink != 1):
        raise InvalidArchive("Expected a singly linked regular archive")
    if info is not None:
        late = stat_if_present(path.with_suffix(".late.jsonl"))
        if late is not None and (not stat.S_ISREG(late.st_mode) or late.st_nlink != 1):
            raise InvalidArchive("Unsafe supplemental archive")
    _check_eligibility(day, grace_hours, now, missing=source is None and info is None)
    if source is not None and not source.st_size:
        raise InvalidArchive("Empty archive")
    return source, info, temporary


def preview_archive(directory, day, *, grace_hours=24, now=None):
    """Return an advisory action without opening payloads or acquiring locks."""
    if type(day) is not date:
        raise TypeError("day must be a datetime.date")
    directory = Path(directory)
    validate_private_directory(directory)
    path = directory / f"inform-{day.isoformat()}.jsonl"
    source, info, _ = _inspect_date(path, day, grace_hours, now)
    if source is None:
        return "missing" if info is None else "already_compressed"
    return "would_publish" if info is None else "would_recover"


@contextmanager
def _prepare_locked(path, level):
    with open_source(path) as (source, original):
        expected = stream_digest(source)
        _check_source(path, original, source)
        if expected.byte_count != original.st_size:
            raise SourceChanged("Source size changed while hashing")
        with temporary_gzip(source, path.parent, level=level) as raw:
            _check_source(path, original, source)
            temporary = Path(raw.name)
            identity = os.fstat(raw.fileno())
            verify_gzip(raw, expected)
            _check_source(path, original, source)
            _check_gzip(temporary, identity, raw)
            yield PreparedArchive(path, temporary, expected, original, identity)


@contextmanager
def prepare_compression(directory, day: date, *, level=6, grace_hours=24, now=None):
    """Yield a temporary copy under the date lock without publishing it."""
    with _locked_archive(directory, day) as path:
        _check_eligibility(day, grace_hours, now)
        publication_state(path)
        with _prepare_locked(path, level) as prepared:
            yield prepared


def _check_gzip(path, expected, stream=None):
    current = path.lstat()
    fingerprint = _fingerprint(expected)
    if _fingerprint(current) != fingerprint:
        raise VerificationError("Gzip path or metadata changed")
    if stream is not None and _fingerprint(os.fstat(stream.fileno())) != fingerprint:
        raise VerificationError("Open gzip changed")


def _after_link_change(path, previous, links):
    # link/unlink change ctime and link count. All other fields must match.
    current = path.lstat()
    if (not os.path.samestat(current, previous) or current.st_nlink != links
            or current.st_size != previous.st_size
            or current.st_mtime_ns != previous.st_mtime_ns
            or current.st_mode != previous.st_mode
            or current.st_uid != previous.st_uid or current.st_gid != previous.st_gid):
        raise VerificationError("Unexpected gzip changes during publication")
    return current


def _remove_temporary(temporary, final, linked):
    _check_gzip(final, linked)
    _check_gzip(temporary, linked)
    temporary.unlink()
    single = _after_link_change(final, linked, 1)
    sync_directory(final.parent)
    return single


def _publish(prepared, final):
    """Publish under the caller's uninterrupted exclusive date lock."""
    prepared.check_source()
    temporary = prepared.temporary_path
    _check_gzip(temporary, prepared.temporary_identity)
    os.link(temporary, final, follow_symlinks=False)
    linked = _after_link_change(final, prepared.temporary_identity, 2)
    sync_directory(final.parent)
    return _remove_temporary(temporary, final, linked)


@contextmanager
def _read_gzip(final, info):
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with open(final, "rb", opener=lambda name, _: os.open(name, flags)) as stream:
        _check_gzip(final, info, stream)
        yield stream


def _recover(path, final, info, temporary):
    """Verify existing files before changing any namespace entries."""
    with open_source(path) as (source, original), _read_gzip(final, info) as stream:
        digest = stream_digest(source)
        if digest.byte_count != original.st_size:
            raise SourceChanged("Source size changed while hashing")
        verify_gzip(stream, digest)
        _check_source(path, original, source)
        _check_gzip(final, info, stream)
        os.fsync(stream.fileno())
        sync_directory(path.parent)
        _check_source(path, original, source)
        _check_gzip(final, info, stream)
        if temporary is not None:
            info = _remove_temporary(temporary, final, info)
            _check_gzip(final, info, stream)
            verify_gzip(stream, digest)
    return original, info


def compress_archive(directory, day: date, *, keep_original=True, level=6,
                     grace_hours=24, now=None):
    """Publish or recover one date under one nonblocking exclusive writer lock.

    Pass keep_original=False to remove the verified source. LockBusy and
    IneligibleDate permit skipping a date. RemovalError means the original
    may have been unlinked but final durability or cleanup could not be confirmed.
    """
    if type(keep_original) is not bool:
        raise TypeError("keep_original must be a boolean")
    removal_stage = None
    try:
        with _locked_archive(directory, day) as path:
            final = path.with_suffix(".jsonl.gz")
            source, info, temporary = _inspect_date(path, day, grace_hours, now)
            if source is None:
                action = "missing" if info is None else "already_compressed"
                return CompressionResult(action, False, gzip_bytes=info.st_size if info else 0)

            if info is None:
                with _prepare_locked(path, level) as prepared:
                    info = _publish(prepared, final)
                    original = prepared.source_identity
                    # Verify the published inode after both ctime transitions.
                    with _read_gzip(final, info) as stream:
                        verify_gzip(stream, prepared.digest)
                action = "published"
            else:
                original, info = _recover(path, final, info, temporary)
                action = "recovered"

            _check_gzip(final, info)
            _check_source(path, original)
            if not keep_original:
                removal_stage = "original unlink"
                path.unlink()
                removal_stage = "archive directory synchronization"
                sync_directory(path.parent)
                removal_stage = "post-removal lock cleanup"
            return CompressionResult(action, keep_original, original.st_size, info.st_size)
    except OSError as exc:
        if removal_stage:
            error = RemovalError(
                "Original may already be unlinked, removal durability or cleanup uncertain"
            )
            error.operation = removal_stage
            raise error from exc
        raise
