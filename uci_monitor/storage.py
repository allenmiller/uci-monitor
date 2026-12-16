
"""Persistent storage of decoded UniFi Inform telemetry."""

import json
import os
from contextlib import ExitStack
from datetime import datetime, timezone
from pathlib import Path

from .locking import archive_lock, collector_lock


class StorageError(RuntimeError):
    """A telemetry storage operation failed."""


class TelemetryArchive:
    """Append complete Inform records to daily JSONL archives.

    Archive dates are derived from packet capture timestamps
    in UTC.

    Entering the context (or the first direct append) claims the directory
    until close(). A busy directory raises LockBusy before any capture.
    """

    def __init__(self, directory, sync=True):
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
            self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
            flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
            fd = os.open(self.directory, flags)
            try:
                os.fchmod(fd, 0o700)
            finally:
                os.close(fd)
            with ExitStack() as pending:
                pending.enter_context(collector_lock(self.directory))
                pending.callback(self._close_daily)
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

        timestamp = float(
            record["capture"]["timestamp"]
        )

        return datetime.fromtimestamp(
            timestamp,
            tz=timezone.utc,
        ).date()

    @staticmethod
    def recover_partial_record(file):
        """Remove an incomplete trailing JSONL record.

        Complete records always end with a newline.
        Only the incomplete final line is removed.
        """

        file.seek(0, os.SEEK_END)
        size = file.tell()

        if size == 0:
            return 0

        file.seek(-1, os.SEEK_END)

        if file.read(1) == b"\n":
            return 0

        position = size

        while position > 0:
            start = max(0, position - 4096)

            file.seek(start)
            block = file.read(position - start)

            index = block.rfind(b"\n")

            if index >= 0:
                boundary = start + index + 1
                file.truncate(boundary)
                file.seek(0, os.SEEK_END)
                return size - boundary

            position = start

        file.truncate(0)
        file.seek(0)

        return size

    def _open_archive(self, date):
        """Open the archive corresponding to a UTC date."""

        self._close_daily()
        path = self.directory / f"inform-{date}.jsonl"
        with ExitStack() as pending:
            pending.enter_context(archive_lock(self.directory, date))
            file = pending.enter_context(self._open_file(path))
            removed = self.recover_partial_record(file)
            if removed:
                import logging

                logging.warning(
                    "Removed %d incomplete trailing bytes from %s", removed, path
                )
                file.flush()
                if self.sync:
                    os.fsync(file.fileno())

            # LIFO cleanup closes the file before releasing its date lock.
            self._daily = pending.pop_all()
            self._file = file
            self._date = date
            self._path = path

    @staticmethod
    def _open_file(path):
        compressed_path = path.with_suffix(".jsonl.gz")

        if compressed_path.exists():
            raise StorageError(
                f"Archive is already compressed: "
                f"{compressed_path}"
            )

        flags = (
            os.O_RDWR
            | os.O_CREAT
            | os.O_APPEND
            | os.O_NOFOLLOW
        )

        fd = os.open(path, flags, 0o600)

        try:
            os.fchmod(fd, 0o600)
            file = os.fdopen(fd, "a+b")
        except BaseException:
            os.close(fd)
            raise

        return file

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

            written = self._file.write(encoded)

            if written != len(encoded):
                raise StorageError(
                    "Incomplete telemetry archive write"
                )

            self._file.flush()

            if self.sync:
                os.fsync(self._file.fileno())

            self.records_written += 1
            self.bytes_written += written

            return self._path

        except (OSError, ValueError, KeyError, TypeError,
                OverflowError) as exc:
            raise StorageError(
                f"Unable to archive Inform record: {exc}"
            ) from exc

    def _close_daily(self):
        self._file = None
        self._date = None
        self._path = None
        self._daily.close()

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
