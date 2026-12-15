
"""Decode authenticated UniFi Inform messages."""

import json
import struct
import zlib
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


HEADER_SIZE = 40
INFORM_MAGIC = b"TNBU"
HEADER_FORMAT = ">I6sH16sII"


def load_key(path):
    """Load a hexadecimal UCI authentication key."""
    key = bytes.fromhex(Path(path).read_text().strip())

    if len(key) != 16:
        raise ValueError("Expected a 16-byte UCI authentication key")

    return key


def decode_inform(frame, key):
    """Authenticate, decrypt and decode an Inform message."""

    if len(frame) < HEADER_SIZE:
        raise ValueError("Incomplete Inform header")

    if frame[:4] != INFORM_MAGIC:
        raise ValueError("Invalid Inform magic number")

    version, mac, flags, nonce, payload_version, payload_length = (
        struct.unpack(HEADER_FORMAT, frame[4:HEADER_SIZE])
    )

    if len(frame) != HEADER_SIZE + payload_length:
        raise ValueError("Inform payload length mismatch")

    plaintext = AESGCM(key).decrypt(
        nonce,
        frame[HEADER_SIZE:],
        frame[:HEADER_SIZE],
    )

    document = json.loads(zlib.decompress(plaintext))

    if not isinstance(document, dict):
        raise ValueError("Inform document is not a JSON object")

    header = {
        "version": version,
        "mac": mac.hex(":"),
        "flags": f"0x{flags:04x}",
        "payload_version": payload_version,
        "payload_length": payload_length,
    }

    return header, document


def decode_capture_line(line, key):
    """Decode one line of tshark field output."""

    frame_number, timestamp, stream, payload = (
        line.rstrip("\r\n").split("\t")
    )

    frame = bytes.fromhex(payload)
    header, document = decode_inform(frame, key)

    return {
        "capture": {
            "frame": int(frame_number),
            "timestamp": timestamp,
            "tcp_stream": int(stream),
        },
        "header": header,
        "document": document,
    }
