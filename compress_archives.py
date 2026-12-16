#!/usr/bin/env python3
"""Publish or recover completed UCI telemetry archives."""

import argparse
from collections import Counter
from datetime import date
import math
import os
from pathlib import Path
import re
import sys

if __name__ == "__main__":
    sys.dont_write_bytecode = True

from uci_monitor.compression import (
    IneligibleDate, InvalidArchive, RemovalError, VerificationError,
    compress_archive, preview_archive,
)
from uci_monitor.filesystem import directory_fd, validate_private_directory
from uci_monitor.locking import LockBusy


ARCHIVE_NAME = re.compile(r"inform-([0-9]{4}-[0-9]{2}-[0-9]{2})\.(?:jsonl(?:\.gz)?|late\.jsonl)")


def canonical_date(text):
    try:
        day = date.fromisoformat(text)
        if day.isoformat() == text:
            return day
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("expected a valid UTC date in YYYY-MM-DD form")


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Publish or recover daily gzip archives. Originals are kept by default.",
        allow_abbrev=False,
    )
    parser.add_argument("--archive-dir", required=True, metavar="PATH",
                        help="existing private archive directory (0700)")
    parser.add_argument("--date", type=canonical_date, metavar="YYYY-MM-DD",
                        help="limit processing to one UTC date")
    parser.add_argument("--dry-run", action="store_true",
                        help="preview metadata without locks, verification or writes")
    parser.add_argument("--remove-original", action="store_true",
                        help="remove originals after verified publication or recovery")
    parser.add_argument("--grace-hours", type=float, default=24, metavar="HOURS",
                        help="hours after UTC day end (default 24)")
    parser.add_argument("--level", type=int, choices=range(10), default=6, metavar="LEVEL",
                        help="gzip level 0 through 9 (default 6)")
    parser.add_argument("--verbose", action="store_true", help="show settings and per-date sizes")
    args = parser.parse_args(argv)
    if not args.archive_dir:
        parser.error("--archive-dir requires a nonempty path")
    if not math.isfinite(args.grace_hours) or args.grace_hours < 0:
        parser.error("--grace-hours must be finite and nonnegative")
    args.archive_dir = Path(args.archive_dir)
    return args


def discover_dates(directory):
    """Collect candidate names only. Unsafe entries are reported during inspection."""
    days = set()
    with directory_fd(directory) as fd, os.scandir(fd) as entries:
        for entry in entries:
            match = ARCHIVE_NAME.fullmatch(entry.name)
            if match:
                try:
                    days.add(date.fromisoformat(match[1]))
                except ValueError:
                    continue
    return sorted(days)


def process_date(day, args, counts):
    if args.dry_run:
        action = preview_archive(args.archive_dir, day, grace_hours=args.grace_hours)
        counts[action] += 1
        detail = ""
        if action.startswith("would_"):
            policy = "remove" if args.remove_original else "retain"
            detail = f", {policy} original on success"
        print(f"{day}  {action.replace('_', ' ')}{detail}")
        return

    result = compress_archive(args.archive_dir, day, level=args.level,
                              grace_hours=args.grace_hours,
                              keep_original=not args.remove_original)
    counts[result.action] += 1
    label = result.action.replace("_", " ")
    if result.action != "missing":
        bucket = "new_gzip" if result.action == "published" else "existing_gzip"
        counts[bucket] += result.gzip_bytes
        if result.action != "already_compressed":
            counts["original"] += result.original_bytes
            if result.original_retained:
                counts["retained"] += 1
                label += ", original retained"
            else:
                counts["removed"] += result.original_bytes
                label += ", original removed"
        if args.verbose:
            label += f" (original={result.original_bytes} {bucket}={result.gzip_bytes} bytes)"
    print(f"{day}  {label}")


def summary(counts, dry_run):
    fields = ("examined", "published", "recovered", "already_compressed",
              "retained", "busy", "ineligible", "missing", "conflicts", "failures")
    for label, group in (("Summary", fields[:5]), ("Other", fields[5:])):
        print(label + "  " + " ".join(f"{key}={counts[key]}" for key in group))
    if dry_run:
        print(f"Preview  would_publish={counts['would_publish']} "
              f"would_recover={counts['would_recover']}")
    else:
        delta = counts["new_gzip"] - counts["removed"]
        print(f"Completed operations (bytes)\n  original={counts['original']} "
              f"new_gzip={counts['new_gzip']} existing_gzip={counts['existing_gzip']}\n  "
              f"removed={counts['removed']} net_change={delta:+d}")


def main(argv=None):
    args = parse_args(argv)
    counts = Counter()
    if args.dry_run:
        print("Dry run — advisory and unverified. No locks acquired or changes made.", flush=True)
    if args.verbose:
        print(f"Directory={args.archive_dir} grace_hours={args.grace_hours:g} "
              f"level={args.level} remove_original={args.remove_original}")
    try:
        validate_private_directory(args.archive_dir)
        days = [args.date] if args.date else discover_dates(args.archive_dir)
        for day in days:
            counts["examined"] += 1
            try:
                process_date(day, args, counts)
            except RemovalError as exc:
                counts["failures"] += 1
                print(f"{day}  stopped — original removal may already have occurred. "
                      "Durability or cleanup is uncertain.", file=sys.stderr)
                if args.verbose:
                    # Exception text and filenames can contain private data.
                    number = getattr(exc.__cause__, "errno", None)
                    detail = "I/O error"
                    if isinstance(number, int) and 0 < number < 65536:
                        detail = f"[Errno {number}] {os.strerror(number)}"
                    print(f"  Cause: {exc.operation} — {detail}", file=sys.stderr)
                break
            except LockBusy:
                counts["busy"] += 1
                print(f"{day}  busy, skipped")
            except IneligibleDate:
                counts["ineligible"] += 1
                print(f"{day}  ineligible, skipped")
            except (InvalidArchive, VerificationError) as exc:
                counts["conflicts"] += 1
                print(f"{day}  conflict — {exc}", file=sys.stderr)
            except OSError as exc:
                counts["failures"] += 1
                print(f"{day}  filesystem failure — {exc}", file=sys.stderr)
    except OSError as exc:
        counts["failures"] += 1
        print(f"Archive directory failure — {exc}", file=sys.stderr)
    except KeyboardInterrupt:
        print("Interrupted. Check the current date before retrying.", file=sys.stderr)
        return 130
    finally:
        summary(counts, args.dry_run)
    return int(bool(counts["conflicts"] or counts["failures"] or
                    (args.date and counts["missing"])))


if __name__ == "__main__":
    sys.exit(main())
