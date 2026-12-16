
"""Persistent storage of decoded UniFi Inform telemetry."""

import json
import logging
import math
import os
import re
import tempfile
import time
from contextlib import ExitStack
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_FLOOR
from pathlib import Path
from uuid import UUID

from .filesystem import (
    ensure_private_directory,
    open_archive_file,
    publication_state,
    sync_directory,
)
from .locking import LockBusy, archive_lock, collector_lock


class ArchiveWaitCancelled(RuntimeError):
    """Shutdown cancelled a busy date lock wait before archive access."""


class StorageError(RuntimeError):
    """A telemetry storage operation failed."""


def _write_checked(file, data):
    if file.write(data) != len(data):
        raise StorageError("Incomplete telemetry archive write")


def _tail_start(file, size):
    file.seek(size - 1)
    if file.read(1) == b"\n":
        return size
    position = size
    while position:
        start = max(0, position - 65536)
        file.seek(start)
        block = file.read(position - start)
        if len(block) != position - start:
            raise StorageError("Short read locating archive tail")
        index = block.rfind(b"\n")
        if index >= 0:
            return start + index + 1
        position = start
    return 0


def _unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate JSON key")
    return obj


def _finite_number(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("Non-finite number")
    return number


def validate_epoch_seconds(seconds):
    """Require finite Decimal epoch seconds within the UTC datetime range."""
    # Bound conversion to datetime years 1 through 9999 before allocating an int.
    if not seconds.is_finite() or not -62135596800 <= seconds < 253402300800:
        raise ValueError("Capture timestamp outside datetime range")


def _capture_date(timestamp):
    """Assign the UTC day without rounding fractional epoch seconds."""
    if type(timestamp) not in (str, int, float):
        raise ValueError("Invalid capture timestamp type")
    try:
        seconds = Decimal(timestamp)
    except InvalidOperation:
        # Synthetic ISO timestamps may carry a UTC offset. Never use host time.
        try:
            instant = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        except ValueError:
            raise ValueError("Invalid capture timestamp") from None
        if instant.tzinfo is None:
            instant = instant.replace(tzinfo=timezone.utc)
        return instant.astimezone(timezone.utc).date()

    validate_epoch_seconds(seconds)
    whole = int(seconds.to_integral_value(rounding=ROUND_FLOOR))
    return datetime.fromtimestamp(whole, tz=timezone.utc).date()


def _valid_session_metadata(capture):
    """Historical records may lack any of the live collector fields."""
    for name in ("collector_id", "session_id"):
        if name in capture:
            value = capture[name]
            if not isinstance(value, str):
                return False
            try:
                identifier = UUID(value)
            except ValueError:
                return False
            if identifier.version != 4 or str(identifier) != value:
                return False
    if "session_sequence" in capture:
        sequence = capture["session_sequence"]
        if type(sequence) is not int or sequence < 1:
            return False
    return True


def _valid_record(data):
    """Recognize the decoder envelope without imposing a telemetry schema."""
    try:
        record = json.loads(
            data.decode("utf-8"),
            object_pairs_hook=_unique_object,
            parse_constant=_finite_number,
            parse_float=_finite_number,
        )
        if not isinstance(record, dict) or not all(
            isinstance(record.get(key), dict) for key in ("capture", "header", "document")
        ):
            return False
        capture, header = record["capture"], record["header"]
        _capture_date(capture["timestamp"])
        integers = (capture["frame"], capture["tcp_stream"], header["payload_length"])
        return (
            _valid_session_metadata(capture)
            and all(type(value) is int and value >= 0 for value in integers)
            and isinstance(header["mac"], str)
            and re.fullmatch(r"(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}", header["mac"]) is not None
        )
    except (KeyError, ValueError, OverflowError, RecursionError, OSError):
        return False


class TelemetryArchive:
    """Append complete Inform records to daily JSONL archives.

    Archive dates are derived from packet capture timestamps
    in UTC.

    Entering the context (or the first direct append) claims the directory
    until close(). A busy directory raises LockBusy before any capture.
    sync=False still flushes writes but skips all file and directory fsyncs.
    """

    def __init__(self, directory, sync=True, *, stop_requested=None):
        self._stop_requested = stop_requested
        self.directory = Path(directory)
        self.sync = sync

        self._file = None
        self._date = None
        self._path = None

        self.records_written = 0
        self.bytes_written = 0

        self._owner = None
        self._daily = ExitStack()

    def _claim_directory(self):
        if self._owner is not None:
            return
        try:
            ensure_private_directory(self.directory)
            with ExitStack() as pending:
                pending.enter_context(collector_lock(self.directory))
                pending.callback(self.close_active_archive)
                self._owner = pending.pop_all()
        except OSError as exc:
            raise StorageError(f"Cannot initialize {self.directory}: {exc}") from exc

    @property
    def current_path(self):
        """Return the currently open archive path."""
        return self._path

    @staticmethod
    def record_date(record):
        """Return the UTC capture date of a record."""

        return _capture_date(record["capture"]["timestamp"])

    def _flush(self, file):
        file.flush()
        if self.sync:
            os.fsync(file.fileno())

    def _preserve_tail(self, path, tail):
        # Keep failed attempts for inspection. Never reuse a recovery filename.
        prefix = f"{path.name}.recovery-"
        with tempfile.NamedTemporaryFile(
            mode="wb", dir=self.directory, prefix=prefix, suffix=".bin",
            delete=False, buffering=0,
        ) as saved:
            _write_checked(saved, tail)
            self._flush(saved)
        if self.sync:
            sync_directory(self.directory)
        return saved.name

    def recover_partial_record(self, file, path):
        """Repair only an unterminated tail while holding its date lock."""
        size = file.seek(0, os.SEEK_END)
        if not size:
            return
        start = _tail_start(file, size)
        if start == size:
            return

        length = size - start
        file.seek(start)
        tail = file.read(length)
        if len(tail) != length:
            raise StorageError("Short read during recovery")
        if _valid_record(tail):
            file.seek(0, os.SEEK_END)
            _write_checked(file, b"\n")
            self._flush(file)
            logging.warning("Restored missing newline in %s", path)
            return

        saved = self._preserve_tail(path, tail)
        logging.warning("Preserved %d trailing bytes in %s", length, saved)
        file.truncate(start)
        file.seek(0, os.SEEK_END)
        self._flush(file)
        logging.warning("Truncated %s to %d bytes after preservation", path, start)

    def _open_archive(self, date):
        """Open the archive corresponding to a UTC date."""
        self.close_active_archive()
        path = self.directory / f"inform-{date}.jsonl"
        with ExitStack() as pending:
            if self._stop_requested is None:
                pending.enter_context(archive_lock(self.directory, date))
            else:
                while True:
                    try:
                        pending.enter_context(archive_lock(self.directory, date, blocking=False))
                        break
                    except LockBusy:
                        if self._stop_requested():
                            raise ArchiveWaitCancelled from None
                        time.sleep(0.1)
                        if self._stop_requested():
                            raise ArchiveWaitCancelled
            published, _ = publication_state(path)
            if published is not None:
                path = path.with_suffix(".late.jsonl")

            file = pending.enter_context(open_archive_file(path))
            if self.sync:
                # Also retry a directory sync that failed during a previous open.
                sync_directory(self.directory)
            self.recover_partial_record(file, path)
            if published is not None:
                logging.warning("Selected supplemental telemetry archive %s", path)

            # LIFO cleanup closes the file before releasing its date lock.
            self._daily = pending.pop_all()
            self._file = file
            self._date = date
            self._path = path

    def append(self, record):
        """Append one complete decoded Inform record."""

        try:
            date = self.record_date(record)

            encoded = (
                json.dumps(
                    record,
                    separators=(",", ":"),
                    ensure_ascii=False,
                    allow_nan=False,
                ) + "\n"
            ).encode("utf-8")

            self._claim_directory()
            if self._file is None or date != self._date:
                self._open_archive(date)

            try:
                _write_checked(self._file, encoded)
                self._flush(self._file)
            except BaseException:
                # A retry must inspect any partially written tail under lock.
                self.close_active_archive()
                raise

            self.records_written += 1
            self.bytes_written += len(encoded)

            return self._path

        except (OSError, ValueError, KeyError, TypeError, MemoryError,
                OverflowError) as exc:
            raise StorageError(
                f"Unable to archive Inform record: {exc}"
            ) from exc

    def close_active_archive(self):
        """Close the daily file and release its lock, retaining writer ownership."""
        self._file = None
        self._date = None
        self._path = None
        try:
            self._daily.close()
        except OSError as exc:
            raise StorageError(f"Cannot close active archive: {exc}") from exc

    def close(self):
        """Release the daily archive, then directory ownership."""
        if self._owner is None:
            return
        try:
            self._owner.close()
        except OSError as exc:
            raise StorageError(f"Cannot close archive: {exc}") from exc
        finally:
            self._owner = None

    def __enter__(self):
        self._claim_directory()
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()
