
#!/usr/bin/env python3

"""Continuously capture and decode UniFi UCI Inform messages."""

import argparse
import sys
import time
from contextlib import ExitStack
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from cryptography.exceptions import InvalidTag

from uci_monitor.capture import CaptureError, live_capture
from uci_monitor.decoder import load_key, decode_capture_line
from uci_monitor.locking import LockBusy
from uci_monitor.storage import StorageError, TelemetryArchive


def parse_args():
    parser = argparse.ArgumentParser(
        description="Continuously collect UCI Inform messages"
    )

    parser.add_argument(
        "--gateway",
        default="Wyatt-Cloud-Gateway-Ultra",
    )

    parser.add_argument(
        "--interface",
        default="eth4",
    )

    parser.add_argument(
        "--mac",
        default="d0:21:f9:00:14:60",
    )

    parser.add_argument(
        "--port",
        type=int,
        default=8080,
    )

    parser.add_argument(
        "--user",
        default="root",
    )

    parser.add_argument(
        "--key-file",
        type=Path,
        default=Path("secrets/uci_authkey"),
    )

    parser.add_argument(
        "--count",
        type=int,
        default=0,
        help="Stop after N decoded messages (0 = unlimited)",
    )

    parser.add_argument(
        "--archive-dir",
        type=Path,
        default=Path("data/telemetry"),
        help="Directory for persistent telemetry archives",
    )

    parser.add_argument(
        "--no-archive",
        action="store_true",
        help="Decode messages without persistent storage",
    )

    parser.add_argument(
        "--no-fsync",
        action="store_true",
        help="Skip file and directory fsync, including recovery (writes still flush)",
    )

    args = parser.parse_args()

    if args.count < 0:
        parser.error("--count must not be negative")

    return args


def print_record(record, sequence, interval):
    """Print a concise summary without exposing raw telemetry."""

    capture = record["capture"]
    header = record["header"]
    document = record["document"]

    timestamp = datetime.fromtimestamp(
        float(capture["timestamp"]),
        tz=timezone.utc,
    ).isoformat(timespec="milliseconds")

    event_count = len(
        document.get("ev_log_docsis", "").splitlines()
    )

    interval_text = (
        f"{interval:.3f}s"
        if interval is not None
        else "-"
    )

    print(
        f"{timestamp} "
        f"message={sequence} "
        f"stream={capture['tcp_stream']} "
        f"bytes={40 + header['payload_length']} "
        f"fields={len(document)} "
        f"docsis_events={event_count} "
        f"uptime={document.get('uptime', '?')} "
        f"interval={interval_text}",
        flush=True,
    )


@dataclass
class CollectorState:
    """Identity and totals for one invocation, across capture pipelines."""

    collector_id: str = field(default_factory=lambda: str(uuid4()))
    decoded: int = 0
    failed: int = 0


def run_capture_session(args, key, archive, collector):
    """Run exactly one pipeline with a fresh identity and acceptance sequence."""
    session_id = str(uuid4())
    session_sequence = 0
    previous_timestamp = None
    print(f"Capture session ID: {session_id}", flush=True)

    with live_capture(
        gateway=args.gateway,
        interface=args.interface,
        mac=args.mac,
        port=args.port,
        user=args.user,
    ) as lines:
        for line in lines:
            try:
                record = decode_capture_line(line, key)
                if record["header"]["mac"] != args.mac.lower():
                    raise ValueError("Unexpected Inform MAC")

                capture = record["capture"]
                timestamp = float(capture["timestamp"])
                interval = (
                    timestamp - previous_timestamp
                    if previous_timestamp is not None
                    else None
                )
            except InvalidTag:
                collector.failed += 1
                print("ERROR: AES-GCM authentication failed", file=sys.stderr, flush=True)
                continue
            except Exception as exc:
                collector.failed += 1
                print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
                continue

            live_capture_fields = {
                **capture,
                "collector_id": collector.collector_id,
                "session_id": session_id,
                "session_sequence": session_sequence + 1,
            }
            record = {**record, "capture": live_capture_fields}
            if archive is not None:
                archive.append(record)

            # Acceptance precedes diagnostics. A failed append exits the session.
            session_sequence += 1
            collector.decoded += 1
            previous_timestamp = timestamp
            try:
                print_record(record, collector.decoded, interval)
            except Exception as exc:
                collector.failed += 1
                print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)

            if args.count and collector.decoded >= args.count:
                print("\nRequested message count reached.")
                break


def main():
    args = parse_args()
    collector = CollectorState()

    try:
        key = load_key(args.key_file)
    except (OSError, ValueError) as exc:
        print(f"Unable to load authentication key: {exc}",
              file=sys.stderr)
        return 1

    started = time.monotonic()
    exit_status = 0
    archive = None

    print("Starting UCI Inform collector", flush=True)
    print(f"Collector ID: {collector.collector_id}", flush=True)
    print(f"Gateway:   {args.gateway}", flush=True)
    print(f"Interface: {args.interface}", flush=True)
    print(f"Modem MAC: {args.mac}", flush=True)
    print(f"Port:      {args.port}", flush=True)
    print(flush=True)

    try:
        with ExitStack() as stack:

            if not args.no_archive:
                archive = stack.enter_context(
                    TelemetryArchive(
                        args.archive_dir,
                        sync=not args.no_fsync,
                    )
                )

                print(
                    f"Archive:   {archive.directory.resolve()}",
                    flush=True,
                )
            else:
                print("Archive:   Disabled", flush=True)

            run_capture_session(args, key, archive, collector)

    except KeyboardInterrupt:
        print("\nCollector interrupted.")

    except LockBusy as exc:
        print(f"\nArchive already in use: {exc}", file=sys.stderr)
        exit_status = 1

    except StorageError as exc:
        print(
            f"\nStorage failed: {exc}",
            file=sys.stderr,
        )
        exit_status = 1

    except (CaptureError, OSError) as exc:
        print(f"\nCapture failed: {exc}", file=sys.stderr)
        exit_status = 1

    finally:
        elapsed = time.monotonic() - started

        print("\nCollector summary")
        print(f"Successfully decoded: {collector.decoded}")
        print(f"Failed:               {collector.failed}")
        print(f"Elapsed time:         {elapsed:.1f}s")

        if archive is not None:
            print(
                f"Records archived:     "
                f"{archive.records_written:,}"
            )
            print(
                f"Bytes archived:       "
                f"{archive.bytes_written:,}"
            )        

    return exit_status or int(collector.failed > 0 or collector.decoded == 0)


if __name__ == "__main__":
    sys.exit(main())
