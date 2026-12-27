"""Read a fixed prefix of one append-only, uncompressed JSONL archive."""

import hashlib
import json
import os
from decimal import Decimal, InvalidOperation, ROUND_FLOOR, localcontext
from pathlib import Path

import pandas as pd


def _invalid_constant(value):
    raise ValueError("Nonfinite JSON number")


def _unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate JSON key")
    return obj


def capture_timestamp(value):
    """Convert decimal epoch seconds to UTC without an intermediate float."""
    seconds = Decimal(str(value))
    if not seconds.is_finite() or not -62135596800 <= seconds < 253402300800:
        raise ValueError("Invalid epoch")
    with localcontext() as context:
        context.prec = 40
        context.rounding = ROUND_FLOOR
        nanoseconds = seconds * 1_000_000_000
        ns = int(nanoseconds.to_integral_value(rounding=ROUND_FLOOR))
    stamp = pd.Timestamp(ns, unit="ns", tz="UTC")
    if pd.isna(stamp):
        raise ValueError("Invalid timestamp")
    return stamp


def parse_record(line, number, *, strict=False):
    """Return UTC capture time and the original envelope, with safe diagnostics."""
    try:
        record = json.loads(
            line.decode("utf-8") if strict else line,
            parse_float=Decimal, parse_constant=_invalid_constant,
            object_pairs_hook=_unique_object if strict else None,
        )
        stamp = capture_timestamp(record["capture"]["timestamp"])
        if not isinstance(record["document"], dict):
            raise ValueError
        if strict and "header" in record and not isinstance(record["header"], dict):
            raise ValueError
    except (ValueError, InvalidOperation, TypeError, KeyError, OverflowError, RecursionError):
        raise ValueError(f"Invalid archive record at line {number}") from None
    return stamp, record


class ArchiveSnapshot:
    """Replay the same byte boundary, retaining both order and time bounds."""

    def __init__(self, path):
        self.path = Path(path)
        if self.path.suffix == ".gz":
            raise ValueError("Expected one uncompressed JSONL file")
        self.original = self.path.stat()
        self.size = self.original.st_size
        self.first = self.last = self.start = self.end = None
        self.ignored_tail_bytes = 0

    def _check_prefix(self, stream):
        current = os.fstat(stream.fileno())
        if not os.path.samestat(self.original, current) or current.st_size < self.size:
            raise OSError("Analysis archive replaced or truncated")

    def prefix_sha256(self):
        """Hash exactly the snapshot boundary, including any ignored tail."""
        digest = hashlib.sha256()
        with self.path.open("rb") as stream:
            self._check_prefix(stream)
            remaining = self.size
            while remaining:
                block = stream.read(min(remaining, 1024 * 1024))
                if not block:
                    raise OSError("Archive shortened during analysis")
                digest.update(block)
                remaining -= len(block)
        return digest.hexdigest()

    def __iter__(self):
        with self.path.open("rb") as stream:
            self._check_prefix(stream)
            remaining = self.size
            number = 0
            while remaining:
                line = stream.readline(remaining)
                number += 1
                remaining -= len(line)
                if not line.endswith(b"\n"):
                    if remaining:
                        raise OSError("Archive shortened during analysis")
                    self.ignored_tail_bytes = len(line)
                    break
                stamp, record = parse_record(line, number)

                if number == 1:
                    self.first = self.start = self.end = stamp
                self.last = stamp
                self.start = min(self.start, stamp)
                self.end = max(self.end, stamp)
                yield stamp, record["document"]

    def report(self):
        print(f"Archive snapshot bytes: {self.size:,}")
        print(f"First record: {self.first}")
        print(f"Last record:  {self.last}")
        print(f"Earliest capture: {self.start}")
        print(f"Latest capture:   {self.end}")
