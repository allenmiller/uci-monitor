
#!/usr/bin/env python3

import argparse
import json
import subprocess
from pathlib import Path

from cryptography.exceptions import InvalidTag

from uci_monitor.decoder import (
    load_key,
    decode_capture_line,
)


def main():
    parser = argparse.ArgumentParser(
        description="Decode captured UniFi UCI Inform messages"
    )

    parser.add_argument("pcap", type=Path)
    parser.add_argument(
        "--key-file",
        type=Path,
        default=Path("secrets/uci_authkey"),
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("decoded"),
    )

    args = parser.parse_args()

    key = load_key(args.key_file)
    args.output_dir.mkdir(
        parents=True,
        exist_ok=True,
        mode=0o700,
    )

    command = [
        "tshark",
        "-r", str(args.pcap),
        "-d", "tcp.port==8080,http",
        "-Y", 'http.request.method == "POST" && http.request.uri == "/inform"',
        "-T", "fields",
        "-e", "frame.number",
        "-e", "frame.time_epoch",
        "-e", "tcp.stream",
        "-e", "http.file_data",
    ]

    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        check=True,
    )

    decoded = 0
    failed = 0

    for line in result.stdout.splitlines():
        try:
            record = decode_capture_line(line, key)

            stream = record["capture"]["tcp_stream"]
            header = record["header"]
            document = record["document"]

            output = (
                args.output_dir / f"inform-{stream:04d}.json"
            )

            output.write_text(
                json.dumps(record, indent=2) + "\n"
            )
            output.chmod(0o600)

            docsis_log = document.get("ev_log_docsis", "")
            event_count = len(docsis_log.splitlines())
            frame_size = 40 + header["payload_length"]

            print(
                f"Stream {stream:>3}: "
                f"{frame_size:>5} bytes, "
                f"{len(document):>3} JSON fields, "
                f"{event_count:>3} DOCSIS log lines"
            )

            decoded += 1

        except InvalidTag:
            print("ERROR: AES-GCM authentication failed")
            failed += 1

        except Exception as exc:
            print(f"ERROR: {exc}")
            failed += 1

    print()
    print(f"Successfully decoded: {decoded}")
    print(f"Failed:               {failed}")

    if failed or not decoded:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
