
"""Persistent storage of decoded UniFi Inform telemetry."""

import json
import os
from datetime import datetime, timezone
from pathlib import Path


class StorageError(RuntimeError):
    """A telemetry storage operation failed."""


class TelemetryArchive:
    """Append complete Inform records to daily JSONL archives.

    Archive dates are derived from packet capture timestamps
    in UTC.

    This implementation assumes a single archive writer.
    """

    def __init__(self, directory, sync=True):
        self.directory = Path(directory)
        self.sync = sync

        self._file = None
        self._date = None
        self._path = None

        self.records_written = 0
        self.bytes_written = 0

        self.directory.mkdir(
            parents=True,
            exist_ok=True,
            mode=0o700,
        )
        self.directory.chmod(0o700)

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

        self.close()

        path = self.directory / f"inform-{date}.jsonl"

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

        try:
            removed = self.recover_partial_record(file)

            if removed:
                import logging

                logging.warning(
                    "Removed %d incomplete trailing bytes "
                    "from %s",
                    removed,
                    path,
                )

                file.flush()

                if self.sync:
                    os.fsync(file.fileno())

        except BaseException:
            file.close()
            raise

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

    def close(self):
        """Close the current archive."""

        file = self._file

        self._file = None
        self._date = None
        self._path = None

        if file is not None:
            file.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()
