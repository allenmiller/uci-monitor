"""Prepare explicitly selected offline archives. No cross-file observation order."""

from contextlib import contextmanager, nullcontext
from dataclasses import dataclass, field
from datetime import date, timedelta
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
from tempfile import TemporaryFile
from typing import BinaryIO
import zlib

from .archive_reader import parse_record


_NAME = re.compile(r"inform-([0-9]{4}-[0-9]{2}-[0-9]{2})\.(jsonl|jsonl\.gz|late\.jsonl)")
_BLOCK = 128 * 1024


class ReplayError(ValueError):
    """An unusable selection, input or private spool."""


@dataclass(frozen=True)
class _Source:
    path: Path = field(repr=False)
    info: os.stat_result = field(repr=False)

    def check(self, current):
        if (not stat.S_ISREG(current.st_mode) or current.st_nlink != 1
                or not os.path.samestat(self.info, current)
                or self.info.st_size != current.st_size
                or self.info.st_mtime_ns != current.st_mtime_ns
                or self.info.st_ctime_ns != current.st_ctime_ns):
            raise ReplayError(f"Unsafe or changed input: {self.path.name}")

    @contextmanager
    def open(self):
        self.check(self.path.lstat())
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        with open(self.path, "rb", opener=lambda name, _: os.open(name, flags)) as stream:
            self.check(os.fstat(stream.fileno()))
            yield stream
            self.check(os.fstat(stream.fileno()))
            self.check(self.path.lstat())


@dataclass(frozen=True)
class PhysicalInput:
    source: _Source = field(repr=False)
    sha256: str

    def provenance(self):
        info = self.source.info
        return dict(name=self.source.path.name, bytes=info.st_size, sha256=self.sha256,
                    device=info.st_dev, inode=info.st_ino, mtime_ns=info.st_mtime_ns,
                    ctime_ns=info.st_ctime_ns)


@dataclass(frozen=True)
class LogicalArchive:
    day: date
    role: str
    byte_count: int
    sha256: str
    record_count: int
    ignored_tail_bytes: int
    inputs: tuple[PhysicalInput, ...]  # Selected representation first.
    _offset: int = field(repr=False)

    def identity(self):
        """Identity of the full decompressed stream, including any ignored suffix."""
        return dict(day=self.day.isoformat(), role=self.role, bytes=self.byte_count,
                    sha256=self.sha256)

    def provenance(self):
        selected = self.inputs[0].source.path.name
        return dict(**self.identity(), records=self.record_count,
                    ignored_tail_bytes=self.ignored_tail_bytes, selected=selected,
                    gzip_verified=selected.endswith(".gz"),
                    original_equivalence_verified=len(self.inputs) == 2,
                    physical_inputs=[item.provenance() for item in self.inputs])


def _select(paths, expected_range):
    groups = {}
    seen = set()
    for value in paths:
        path = Path(value).absolute()
        match = _NAME.fullmatch(path.name)
        if not match:
            raise ReplayError("Expected a canonical daily archive name")
        try:
            day = date.fromisoformat(match[1])
        except ValueError:
            raise ReplayError("Invalid archive date") from None
        info = path.lstat()
        source = _Source(path, info)
        source.check(info)
        key = info.st_dev, info.st_ino
        if key in seen:
            raise ReplayError("Duplicate physical input")
        seen.add(key)
        group = groups.setdefault(day, {})
        if match[2] in group:
            raise ReplayError(f"Multiple inputs for {path.name}")
        group[match[2]] = source

    if not groups:
        raise ReplayError("No selected archives")
    first, last = min(groups), max(groups)
    if expected_range is not None:
        if (not isinstance(expected_range, tuple) or len(expected_range) != 2
                or any(type(day) is not date for day in expected_range)):
            raise ReplayError("Expected a pair of UTC dates")
        first, last = expected_range
        if first > last or min(groups) < first or max(groups) > last:
            raise ReplayError("Invalid UTC range or selected date outside range")
    for day, group in groups.items():
        if "late.jsonl" in group and "jsonl.gz" not in group:
            raise ReplayError(f"Supplement selected without corresponding gzip for {day}")
    return groups, first, last


def _digest(stream, size):
    digest = hashlib.sha256()
    while size:
        block = stream.read(min(size, _BLOCK))
        if not block:
            raise ReplayError("Unexpected end of frozen input")
        digest.update(block)
        size -= len(block)
    return digest.hexdigest()


class _BoundedInput(io.RawIOBase):
    """Hash the physical bytes supplied to either reader, never following appends."""

    def __init__(self, stream, size):
        self.stream = stream
        self.remaining = size
        self.digest = hashlib.sha256()

    def readable(self):
        return True

    def readinto(self, buffer):
        if not self.remaining:
            return 0
        view = memoryview(buffer)[:self.remaining]
        count = self.stream.readinto(view)
        if not count:
            raise ReplayError("Selected input shortened during preparation")
        self.digest.update(view[:count])
        self.remaining -= count
        return count


def _validate(line, number, day, role):
    try:
        stamp, _ = parse_record(line, number, strict=True)
    except ValueError:
        raise ReplayError(f"Invalid {role} record for {day} at line {number}") from None
    if stamp.date() != day:
        raise ReplayError(f"Wrong UTC day in {role} for {day} at line {number}")


def _prepare(day, role, source, original, spool):
    """Copy one logical archive. Check the gzip trailer even for gzip-only input."""
    offset = spool.tell()
    compressed = source.path.suffix == ".gz"
    if compressed and not source.info.st_size:
        raise ReplayError("Empty gzip stream")
    digest = hashlib.sha256()
    size = count = tail = 0
    with source.open() as stream:
        raw = _BoundedInput(stream, source.info.st_size)
        try:
            with io.BufferedReader(raw) as reader:
                decoder = gzip.GzipFile(fileobj=reader, mode="rb") if compressed else nullcontext(reader)
                with decoder as decoded:
                    for line in decoded:
                        if line.endswith(b"\n"):
                            count += 1
                            _validate(line, count, day, role)
                        elif compressed:
                            raise ReplayError("Unterminated published gzip content")
                        else:
                            tail = len(line)
                        digest.update(line)
                        size += len(line)
                        if spool.write(line) != len(line):
                            raise ReplayError("Short private spool write")
        except (gzip.BadGzipFile, EOFError, zlib.error):
            raise ReplayError(f"Invalid gzip: {source.path.name}") from None
        if raw.remaining:
            raise ReplayError("Incomplete physical input read")

    content = digest.hexdigest()
    inputs = (PhysicalInput(source, raw.digest.hexdigest()),)
    if original is not None:
        with original.open() as stream:
            other = _digest(stream, original.info.st_size)
        if (original.info.st_size, other) != (size, content):
            raise ReplayError(f"Conflicting base representations for {day}")
        inputs += (PhysicalInput(original, other),)
    return LogicalArchive(day, role, size, content, count, tail, inputs, offset)


@dataclass(frozen=True)
class ReplaySnapshot:
    archives: tuple[LogicalArchive, ...]
    first_day: date
    last_day: date
    range_supplied: bool
    _spool: BinaryIO = field(repr=False)

    @property
    def batch_id(self):
        logical = dict(version=1, archives=[item.identity() for item in self.archives])
        encoded = json.dumps(logical, sort_keys=True, separators=(",", ":")).encode()
        return hashlib.sha256(encoded).hexdigest()

    def manifest(self):
        """Private inventory. The coverage request is separate from content identity."""
        selected = {item.day for item in self.archives}
        days = (self.first_day + timedelta(days=i)
                for i in range((self.last_day - self.first_day).days + 1))
        return dict(version=1, batch_id=self.batch_id,
                    range_supplied=self.range_supplied,
                    inventory_range=[self.first_day.isoformat(), self.last_day.isoformat()],
                    unselected_dates=[day.isoformat() for day in days if day not in selected],
                    archives=[item.provenance() for item in self.archives])

    def records(self, archive):
        """Yield (one-based line, decompressed byte offset, original bytes) in source order."""
        if self._spool.closed or not any(item is archive for item in self.archives):
            raise ReplayError("Expected an open snapshot and a selected logical archive")
        yield from self._records(archive)

    def _records(self, archive):
        position = 0
        limit = archive.byte_count - archive.ignored_tail_bytes
        try:
            for number in range(1, archive.record_count + 1):
                self._spool.seek(archive._offset + position)
                line = self._spool.readline(limit - position)
                if not line.endswith(b"\n"):
                    raise ReplayError("Incomplete private spool record")
                yield number, position, line
                position += len(line)
            if position != limit:
                raise ReplayError("Unexpected private spool boundary")
        except OSError:
            raise ReplayError("Private spool read failed") from None

    def source_records(self):
        """Walk the inventory once, with zero-based source indexes for later reads."""
        self.require_open()
        for index, archive in enumerate(self.archives):
            for number, offset, line in self._records(archive):
                yield index, number, offset, line

    def require_open(self):
        if self._spool.closed:
            raise ReplayError("Private spool is closed")

    def record_bytes(self, source, offset, length):
        """Read one complete record by its source-relative position in the spool."""
        self.require_open()
        if not 0 <= source < len(self.archives):
            raise ReplayError("Invalid source index")
        archive = self.archives[source]
        limit = archive.byte_count - archive.ignored_tail_bytes
        if offset < 0 or length <= 0 or offset + length > limit:
            raise ReplayError("Invalid record position")
        try:
            start = archive._offset + offset
            self._spool.seek(start - 1 if offset else start)
            if offset and self._spool.read(1) != b"\n":
                raise ReplayError("Invalid record start")
            line = self._spool.readline(length)
            if len(line) != length or not line.endswith(b"\n"):
                raise ReplayError("Invalid record end")
            return line
        except OSError:
            raise ReplayError("Private spool read failed") from None

    def verify(self):
        """Recheck every selected physical file and the full decompressed spool."""
        self.require_open()
        try:
            if self._spool.seek(0, os.SEEK_END) != sum(a.byte_count for a in self.archives):
                raise ReplayError("Unexpected private spool length")
            for archive in self.archives:
                self._spool.seek(archive._offset)
                if _digest(self._spool, archive.byte_count) != archive.sha256:
                    raise ReplayError("Private spool integrity check failed")
                for item in archive.inputs:
                    with item.source.open() as stream:
                        if _digest(stream, item.source.info.st_size) != item.sha256:
                            raise ReplayError("Selected input digest changed")
        except OSError:
            raise ReplayError("Frozen input verification failed") from None


@contextmanager
def prepare_archives(paths, *, expected_range=None, temp_dir=None):
    """Freeze explicit private inputs and verify again on successful context exit."""
    try:
        groups, first, last = _select(paths, expected_range)
        spool = TemporaryFile(mode="w+b", dir=temp_dir)
    except OSError:
        raise ReplayError("Cannot inspect selection or create private spool") from None
    try:
        try:
            archives = []
            for day, group in sorted(groups.items()):
                if "jsonl.gz" in group:
                    base = _prepare(day, "base", group["jsonl.gz"], group.get("jsonl"), spool)
                else:
                    base = _prepare(day, "base", group["jsonl"], None, spool)
                archives.append(base)
                if "late.jsonl" in group:
                    archives.append(_prepare(day, "supplement", group["late.jsonl"], None, spool))
            spool.flush()
            snapshot = ReplaySnapshot(tuple(archives), first, last, expected_range is not None, spool)
            snapshot.verify()
        except OSError:
            raise ReplayError("Cannot read selected input or prepare private spool") from None
        yield snapshot
        snapshot.verify()
    finally:
        try:
            spool.close()
        except OSError:
            raise ReplayError("Private spool cleanup failed") from None
