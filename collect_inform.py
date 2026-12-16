
#!/usr/bin/env python3

"""Continuously capture and decode UniFi UCI Inform messages."""

import argparse
import math
import signal
import sys
import time
import zlib
from contextlib import ExitStack
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from cryptography.exceptions import InvalidTag

from uci_monitor.capture import CaptureError, TransportError, live_capture
from uci_monitor.decoder import load_key, decode_capture_line
from uci_monitor.locking import LockBusy
from uci_monitor.storage import ArchiveWaitCancelled, StorageError, TelemetryArchive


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

    parser.add_argument(
        "--no-reconnect", action="store_true",
        help="Exit on the first transport failure",
    )
    parser.add_argument(
        "--retry-initial-delay", type=float, default=5,
        help="First retry delay in seconds (default 5)",
    )
    parser.add_argument(
        "--retry-max-delay", type=float, default=60,
        help="Maximum retry delay in seconds (default 60)",
    )
    parser.add_argument(
        "--retry-reset-after", type=float, default=300,
        help="Session seconds required with at least one accepted record (default 300)",
    )
    parser.add_argument(
        "--max-retries", type=int, default=0,
        help="Total replacement pipelines allowed (0 = unlimited)",
    )

    args = parser.parse_args()
    for name in ("retry_initial_delay", "retry_max_delay", "retry_reset_after"):
        value = getattr(args, name)
        if not math.isfinite(value) or value <= 0:
            parser.error(f"--{name.replace('_', '-')} must be finite and positive")
    if args.retry_max_delay < args.retry_initial_delay:
        parser.error("--retry-max-delay must be at least --retry-initial-delay")
    if args.max_retries < 0:
        parser.error("--max-retries must not be negative")
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")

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
    sessions: int = 0
    transport_failures: int = 0
    backoff_seconds: float = 0.0
    shutdown_signal: int = 0

    @property
    def retries(self):
        return max(0, self.sessions - 1)

    def request_shutdown(self, signum, frame):
        # Do not unwind subprocess startup, archive writes or cleanup.
        self.shutdown_signal = signum

    def stopping(self):
        return bool(self.shutdown_signal)


def lifecycle(message):
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    print(f"{stamp}  {message}", flush=True)


def run_capture_session(args, key, archive, collector):
    """Run exactly one pipeline with a fresh identity and acceptance sequence."""
    session_id = str(uuid4())
    session_sequence = 0
    previous_timestamp = None
    if collector.stopping():
        return
    collector.sessions += 1
    lifecycle(f"Starting capture session {collector.sessions}, session_id={session_id}")

    with live_capture(
        gateway=args.gateway,
        interface=args.interface,
        mac=args.mac,
        port=args.port,
        user=args.user,
        stop_requested=collector.stopping,
    ) as lines:
        for line in lines:
            if collector.stopping():
                return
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
            except (ValueError, zlib.error, KeyError, OverflowError) as exc:
                collector.failed += 1
                print(f"ERROR: {type(exc).__name__}", file=sys.stderr, flush=True)
                continue

            live_capture_fields = {
                **capture,
                "collector_id": collector.collector_id,
                "session_id": session_id,
                "session_sequence": session_sequence + 1,
            }
            record = {**record, "capture": live_capture_fields}
            if archive is not None:
                try:
                    archive.append(record)
                except ArchiveWaitCancelled:
                    lifecycle("Shutdown while waiting for date lock, pending record not archived")
                    return

            # Acceptance precedes diagnostics. A failed append exits the session.
            session_sequence += 1
            collector.decoded += 1
            previous_timestamp = timestamp
            if session_sequence == 1 and collector.retries:
                lifecycle(f"First accepted record after reconnection, session_id={session_id}")
            try:
                print_record(record, collector.decoded, interval)
            except (ValueError, OverflowError, AttributeError) as exc:
                collector.failed += 1
                print(f"ERROR: {type(exc).__name__}", file=sys.stderr, flush=True)

            if args.count and collector.decoded >= args.count:
                print("\nRequested message count reached.")
                break


def wait_for_retry(delay, collector):
    """Wait in short monotonic intervals and account for actual time waited."""
    started = time.monotonic()
    deadline = started + delay
    try:
        while not collector.stopping():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return
            time.sleep(min(remaining, 0.25))
    finally:
        collector.backoff_seconds += time.monotonic() - started


def supervise_capture(args, key, archive, collector):
    """Retry only classified transport loss after the session has unwound."""
    delay = args.retry_initial_delay
    while not collector.stopping():
        before = collector.decoded
        started = time.monotonic()
        try:
            run_capture_session(args, key, archive, collector)
            return
        except TransportError as exc:
            elapsed = time.monotonic() - started
            collector.transport_failures += 1
            lifecycle(f"Session {collector.sessions} transport failure: {exc}")

        if collector.stopping():
            return
        if args.no_reconnect:
            raise CaptureError("Reconnection disabled")
        if args.max_retries and collector.retries >= args.max_retries:
            lifecycle(f"Retry budget exhausted after {collector.retries} retries")
            raise CaptureError("Retry budget exhausted")

        if archive is not None:
            archive.close_active_archive()
        if collector.stopping():
            return
        if elapsed >= args.retry_reset_after and collector.decoded > before:
            delay = args.retry_initial_delay
            lifecycle(f"Healthy session reset retry delay to {delay:g}s")
        # Sub-resolution delays can round back to the current clock reading.
        scheduled = max(0.001, delay)
        lifecycle(f"Scheduled retry {collector.retries + 1} in {scheduled:g}s")
        wait_for_retry(scheduled, collector)
        if delay >= args.retry_max_delay / 2:
            delay = args.retry_max_delay
        else:
            delay *= 2


def main():
    args = parse_args()
    collector = CollectorState()

    try:
        key = load_key(args.key_file)
    except (OSError, ValueError) as exc:
        print(f"Unable to load authentication key: {type(exc).__name__}", file=sys.stderr)
        return 1

    started = time.monotonic()
    exit_status = 0
    archive = None

    lifecycle(f"Starting UCI Inform collector, collector_id={collector.collector_id}")

    try:
        with ExitStack() as stack:
            for signum in (signal.SIGINT, signal.SIGTERM):
                previous = signal.signal(signum, collector.request_shutdown)
                stack.callback(signal.signal, signum, previous)

            print(f"Interface: {args.interface}", flush=True)
            print(f"Port:      {args.port}", flush=True)
            if not args.no_archive:
                archive = stack.enter_context(
                    TelemetryArchive(
                        args.archive_dir,
                        sync=not args.no_fsync,
                        stop_requested=collector.stopping,
                    )
                )

                print(f"Archive:   Enabled (fsync={not args.no_fsync})", flush=True)
            else:
                print("Archive:   Disabled", flush=True)

            supervise_capture(args, key, archive, collector)

    except KeyboardInterrupt:
        collector.shutdown_signal = signal.SIGINT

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

    except Exception as exc:
        # Fatal boundary only. Exception text may contain decoded data.
        print(f"\nUnexpected collector failure: {type(exc).__name__}", file=sys.stderr)
        exit_status = 1

    finally:
        elapsed = time.monotonic() - started

        if collector.stopping():
            lifecycle(f"Intentional shutdown ({signal.Signals(collector.shutdown_signal).name})")
        print("\nCollector summary")
        print(f"Capture sessions attempted: {collector.sessions}")
        print(f"Retryable transport failures: {collector.transport_failures}")
        print(f"Reconnection attempts: {collector.retries}")
        print(f"Time in backoff: {collector.backoff_seconds:.3f}s")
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

    empty_run = collector.decoded == 0 and not collector.stopping()
    return exit_status or int(collector.failed > 0 or empty_run)


if __name__ == "__main__":
    sys.exit(main())
