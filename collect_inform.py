
#!/usr/bin/env python3

"""Continuously capture and decode UniFi UCI Inform messages."""

import argparse
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from cryptography.exceptions import InvalidTag

from uci_monitor.capture import CaptureError, live_capture
from uci_monitor.decoder import load_key, decode_capture_line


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


def main():
    args = parse_args()

    try:
        key = load_key(args.key_file)
    except (OSError, ValueError) as exc:
        print(f"Unable to load authentication key: {exc}",
              file=sys.stderr)
        return 1

    decoded = 0
    failed = 0
    previous_timestamp = None
    started = time.monotonic()
    exit_status = 0

    print("Starting UCI Inform collector", flush=True)
    print(f"Gateway:   {args.gateway}", flush=True)
    print(f"Interface: {args.interface}", flush=True)
    print(f"Modem MAC: {args.mac}", flush=True)
    print(f"Port:      {args.port}", flush=True)
    print(flush=True)

    try:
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

                    timestamp = float(
                        record["capture"]["timestamp"]
                    )

                    interval = (
                        timestamp - previous_timestamp
                        if previous_timestamp is not None
                        else None
                    )

                    print_record(
                        record,
                        decoded + 1,
                        interval,
                    )

                    decoded += 1
                    previous_timestamp = timestamp

                except InvalidTag:
                    failed += 1
                    print(
                        "ERROR: AES-GCM authentication failed",
                        file=sys.stderr,
                        flush=True,
                    )
                    continue

                except Exception as exc:
                    failed += 1
                    print(
                        f"ERROR: {type(exc).__name__}: {exc}",
                        file=sys.stderr,
                        flush=True,
                    )
                    continue

                if args.count and decoded >= args.count:
                    print("\nRequested message count reached.")
                    break

    except KeyboardInterrupt:
        print("\nCollector interrupted.")

    except (CaptureError, OSError) as exc:
        print(f"\nCapture failed: {exc}", file=sys.stderr)
        exit_status = 1

    finally:
        elapsed = time.monotonic() - started

        print("\nCollector summary")
        print(f"Successfully decoded: {decoded}")
        print(f"Failed:               {failed}")
        print(f"Elapsed time:         {elapsed:.1f}s")

    return exit_status or int(failed > 0 or decoded == 0)


if __name__ == "__main__":
    sys.exit(main())
