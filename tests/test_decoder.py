
"""Unit tests for the UniFi Inform decoder."""

import json
import struct
import tempfile
import unittest
import zlib
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from uci_monitor.decoder import (
    load_key,
    decode_inform,
    decode_capture_line,
)


# Synthetic test data. No real device credentials.
TEST_KEY = bytes.fromhex("00112233445566778899aabbccddeeff")
TEST_MAC = bytes.fromhex("020000000001")
TEST_NONCE = bytes(range(16))

TEST_DOCUMENT = {
    "model": "UCI",
    "mac": "02:00:00:00:00:01",
    "time": 1797294983,
    "uptime": 19814,
    "ev_log_docsis": "Synthetic DOCSIS event",
    "ds_table": [
        {
            "ch_id": 1,
            "freq": "405.0",
            "state": "Locked",
            "pwr": "4.1",
        }
    ],
}


def make_frame(document=TEST_DOCUMENT, key=TEST_KEY):
    """Construct a synthetic encrypted Inform frame."""

    plaintext = zlib.compress(
        json.dumps(document).encode("utf-8")
    )

    # AES-GCM appends a 16-byte authentication tag.
    payload_length = len(plaintext) + 16

    header = struct.pack(
        ">4sI6sH16sII",
        b"TNBU",
        0,
        TEST_MAC,
        0x000B,
        TEST_NONCE,
        1,
        payload_length,
    )

    ciphertext = AESGCM(key).encrypt(
        TEST_NONCE,
        plaintext,
        header,
    )

    return header + ciphertext


class TestLoadKey(unittest.TestCase):

    def test_valid_key(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "authkey"
            path.write_text(TEST_KEY.hex() + "\n")

            self.assertEqual(load_key(path), TEST_KEY)

    def test_invalid_key_length(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "authkey"
            path.write_text("00112233\n")

            with self.assertRaises(ValueError):
                load_key(path)

    def test_invalid_hexadecimal_key(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "authkey"
            path.write_text("not-a-hexadecimal-key\n")

            with self.assertRaises(ValueError):
                load_key(path)

    def test_missing_key_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "missing"

            with self.assertRaises(FileNotFoundError):
                load_key(path)


class TestDecodeInform(unittest.TestCase):

    def test_valid_frame(self):
        frame = make_frame()

        header, document = decode_inform(frame, TEST_KEY)

        self.assertEqual(document, TEST_DOCUMENT)
        self.assertEqual(header["version"], 0)
        self.assertEqual(header["mac"], "02:00:00:00:00:01")
        self.assertEqual(header["flags"], "0x000b")
        self.assertEqual(header["payload_version"], 1)
        self.assertEqual(
            header["payload_length"],
            len(frame) - 40,
        )

    def test_incomplete_header(self):
        with self.assertRaisesRegex(
            ValueError, "Incomplete Inform header"
        ):
            decode_inform(b"TNBU", TEST_KEY)

    def test_invalid_magic(self):
        frame = b"XXXX" + make_frame()[4:]

        with self.assertRaisesRegex(
            ValueError, "Invalid Inform magic number"
        ):
            decode_inform(frame, TEST_KEY)

    def test_truncated_payload(self):
        frame = make_frame()[:-1]

        with self.assertRaisesRegex(
            ValueError, "Inform payload length mismatch"
        ):
            decode_inform(frame, TEST_KEY)

    def test_extra_payload_bytes(self):
        frame = make_frame() + b"\x00"

        with self.assertRaisesRegex(
            ValueError, "Inform payload length mismatch"
        ):
            decode_inform(frame, TEST_KEY)

    def test_incorrect_key(self):
        wrong_key = bytes(16)

        with self.assertRaises(InvalidTag):
            decode_inform(make_frame(), wrong_key)

    def test_corrupted_ciphertext(self):
        frame = bytearray(make_frame())
        frame[-1] ^= 0x01

        with self.assertRaises(InvalidTag):
            decode_inform(bytes(frame), TEST_KEY)

    def test_modified_authenticated_header(self):
        frame = bytearray(make_frame())
        frame[15] ^= 0x01

        with self.assertRaises(InvalidTag):
            decode_inform(bytes(frame), TEST_KEY)

    def test_non_object_document(self):
        frame = make_frame(["not", "a", "JSON", "object"])

        with self.assertRaisesRegex(
            ValueError, "Inform document is not a JSON object"
        ):
            decode_inform(frame, TEST_KEY)


class TestDecodeCaptureLine(unittest.TestCase):

    def test_valid_capture_line(self):
        frame = make_frame()

        line = (
            f"42\t1797294983.950000000\t7\t{frame.hex()}\n"
        )

        record = decode_capture_line(line, TEST_KEY)

        self.assertEqual(record["capture"]["frame"], 42)
        self.assertEqual(
            record["capture"]["timestamp"],
            "1797294983.950000000",
        )
        self.assertEqual(record["capture"]["tcp_stream"], 7)
        self.assertEqual(record["document"], TEST_DOCUMENT)

    def test_missing_fields(self):
        with self.assertRaises(ValueError):
            decode_capture_line("42\t1234567890\n", TEST_KEY)

    def test_invalid_payload_hex(self):
        with self.assertRaises(ValueError):
            decode_capture_line(
                "42\t1234567890\t7\tinvalid-hex\n",
                TEST_KEY,
            )

    def test_invalid_frame_number(self):
        line = f"invalid\t1234567890\t7\t{make_frame().hex()}"

        with self.assertRaises(ValueError):
            decode_capture_line(line, TEST_KEY)

    def test_invalid_stream_number(self):
        line = f"42\t1234567890\tinvalid\t{make_frame().hex()}"

        with self.assertRaises(ValueError):
            decode_capture_line(line, TEST_KEY)


if __name__ == "__main__":
    unittest.main()
