
#!/usr/bin/env python3

import argparse
import json
import struct
import subprocess
import zlib
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.exceptions import InvalidTag


def decode_inform(frame, key):
    if len(frame) < 40:
        raise ValueError("Incomplete Inform header")

    if frame[:4] != b"TNBU":
        raise ValueError("Invalid Inform magic number")

    version, mac, flags, nonce, payload_version, payload_length = (
        struct.unpack(">I6sH16sII", frame[4:40])
    )

    if len(frame) != 40 + payload_length:
        raise ValueError("Inform payload length mismatch")

    plaintext = AESGCM(key).decrypt(
        nonce,
        frame[40:],
        frame[:40],
    )

    document = json.loads(zlib.decompress(plaintext))

    header = {
        "version": version,
        "mac": mac.hex(":"),
        "flags": f"0x{flags:04x}",
        "payload_version": payload_version,
        "payload_length": payload_length,
    }

    return header, document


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

    key = bytes.fromhex(args.key_file.read_text().strip())
    args.output_dir.mkdir(parents=True, exist_ok=True, mode=0o700)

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
            frame_number, timestamp, stream, payload = line.split("\t")
            frame = bytes.fromhex(payload)

            header, document = decode_inform(frame, key)

            output = args.output_dir / f"inform-{int(stream):04d}.json"

            record = {
                "capture": {
                    "frame": int(frame_number),
                    "timestamp": timestamp,
                    "tcp_stream": int(stream),
                },
                "header": header,
                "document": document,
            }

            output.write_text(json.dumps(record, indent=2) + "\n")
            output.chmod(0o600)

            docsis_log = document.get("ev_log_docsis", "")
            event_count = len(docsis_log.splitlines())

            print(
                f"Stream {stream:>3}: "
                f"{len(frame):>5} bytes, "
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
