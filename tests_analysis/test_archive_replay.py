"""Explicit offline selections only. All inputs and temporary storage are synthetic."""

from datetime import date
import gzip
import hashlib
import json
import os
from pathlib import Path
import random
import stat
import tempfile
import unittest
from unittest.mock import patch

from analysis.archive_reader import ArchiveSnapshot, parse_record
from analysis.archive_replay import prepare_archives, ReplayError


DAY = date(2025, 1, 1)
EPOCH = 1735689600
SECRET = "synthetic-private-value"


def row(stamp=EPOCH, **extra):
    return (json.dumps(dict(capture=dict(timestamp=str(stamp)), document=extra),
                       ensure_ascii=False) + "\n").encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.temp = self.root / "scratch"
        self.temp.mkdir(mode=0o700)
        self.plain = self.root / "inform-2025-01-01.jsonl"
        self.gz = self.root / "inform-2025-01-01.jsonl.gz"
        self.late = self.root / "inform-2025-01-01.late.jsonl"
        self.data = row(text="Δ" + SECRET) + row(EPOCH + 1)
        self.plain.write_bytes(self.data)
        self.gz.write_bytes(gzip.compress(self.data))

    def prepare(self, *paths, **kwargs):
        return prepare_archives(paths, temp_dir=self.temp, **kwargs)

    def reject(self, *paths, reason=None, **kwargs):
        with self.assertRaisesRegex(ReplayError, reason or ".") as caught:
            with self.prepare(*paths, **kwargs):
                self.fail("Invalid selection exposed to caller")
        self.assertNotIn(SECRET, str(caught.exception))
        self.assertNotIn(str(self.root), str(caught.exception))
        self.assertEqual(list(self.temp.iterdir()), [])

    def test_plain_source_positions_and_repeated_iteration(self):
        with self.prepare(self.plain) as batch:
            archive, = batch.archives
            first, second = self.data.splitlines(keepends=True)
            expected = [(1, 0, first), (2, len(first), second)]
            self.assertEqual(list(batch.records(archive)), expected)
            self.assertEqual(list(batch.records(archive)), expected)
            self.assertEqual(archive.record_count, 2)
            self.assertEqual(archive.ignored_tail_bytes, 0)
            item = archive.provenance()
            self.assertFalse(item["gzip_verified"])
            self.assertEqual(item["sha256"], sha(self.data))
            self.assertEqual(item["bytes"], len(self.data))
            self.assertNotIn(SECRET, json.dumps(batch.manifest()))
            self.assertNotIn(str(self.root), json.dumps(batch.manifest()))
            self.assertEqual(self.plain.read_bytes(), self.data)

    def test_gzip_without_selected_original(self):
        with self.prepare(self.gz) as batch:
            item, = batch.manifest()["archives"]
            self.assertTrue(item["gzip_verified"])
            self.assertFalse(item["original_equivalence_verified"])
            self.assertEqual(item["sha256"], sha(self.data))
            self.assertEqual(item["bytes"], len(self.data))
            physical, = item["physical_inputs"]
            self.assertEqual(physical["bytes"], self.gz.stat().st_size)
            self.assertEqual(physical["sha256"], sha(self.gz.read_bytes()))
            self.assertEqual(item["records"], 2)

    def test_verified_pair_consumed_once_and_stable_logical_identity(self):
        ids = []
        for selection in ((self.plain,), (self.gz,), (self.plain, self.gz)):
            with self.prepare(*selection) as batch:
                ids.append(batch.batch_id)
                archive, = batch.archives
                self.assertEqual(b"".join(line for _, _, line in batch.records(archive)), self.data)
        self.assertEqual(len(set(ids)), 1)
        self.assertEqual(archive.provenance()["selected"], self.gz.name)
        self.assertTrue(archive.provenance()["original_equivalence_verified"])
        self.assertEqual(len(archive.inputs), 2)

    def test_conflicting_retained_original_including_extra_tail(self):
        for data in (row(EPOCH + 3), self.data + b"x", self.data.replace(b" ", b"\t")):
            self.plain.write_bytes(data)
            self.reject(self.gz, self.plain, reason="Conflicting")
            self.assertEqual(self.plain.read_bytes(), data)

    def test_supplement_is_independent_no_observation_deduplication(self):
        self.late.write_bytes(self.data + b"tail")
        with self.prepare(self.gz) as original:
            base_id = original.batch_id
        with self.prepare(self.late, self.gz, self.plain) as batch:
            base, supplement = batch.archives
            self.assertNotEqual(batch.batch_id, base_id)
            self.assertEqual([base.role, supplement.role], ["base", "supplement"])
            self.assertEqual(list(batch.records(base)), list(batch.records(supplement)))
            self.assertEqual(supplement.ignored_tail_bytes, 4)
            self.assertEqual(supplement.sha256, sha(self.data + b"tail"))

    def test_supplement_requires_selected_gzip_even_if_present_on_disk(self):
        self.late.write_bytes(row())
        self.reject(self.late, reason="selected without")
        self.reject(self.plain, self.late, reason="selected without")

    def test_bad_names_and_calendar_dates(self):
        for name in ("inform-2025-02-29.jsonl", "inform-2025-1-01.jsonl", SECRET,
                     "inform-2025-01-01.late.jsonl.gz", self.plain.name + ".recovery-x.bin",
                     ".inform-abcdefgh.gz.tmp", self.plain.name + "\n", ".collector.lock"):
            with self.subTest(name=name):
                self.reject(self.root / name, reason="date|canonical")

    def test_duplicate_paths_and_competing_same_role(self):
        self.reject()
        self.reject(self.plain, self.plain, reason="Duplicate")
        other = self.root / "other" / self.plain.name
        other.parent.mkdir()
        for data in (self.data, row()):
            other.write_bytes(data)
            self.reject(self.plain, other, reason="Multiple inputs")

    def test_unsafe_physical_types_and_missing_file(self):
        self.plain.unlink()
        self.reject(self.plain)
        self.plain.symlink_to(self.gz)
        self.reject(self.plain)
        self.plain.unlink()
        self.plain.mkdir()
        self.reject(self.plain)
        self.plain.rmdir()
        os.mkfifo(self.plain)
        self.reject(self.plain)
        self.plain.unlink()
        os.link(self.gz, self.plain)
        self.reject(self.gz)

    def test_capture_day_precision_and_wrong_day(self):
        self.plain.write_bytes(row("1735775999.999999999999"))
        with self.prepare(self.plain) as batch:
            self.assertEqual(batch.archives[0].day, DAY)
        for stamp in ("1735689599.9999999999", EPOCH + 86400):
            self.late.write_bytes(row(stamp))
            self.reject(self.gz, self.late, reason="Wrong UTC day")
            self.gz.write_bytes(gzip.compress(row(stamp)))
            self.reject(self.gz, reason="Wrong UTC day")
            self.gz.write_bytes(gzip.compress(self.data))

    def test_missing_dates_and_empty_selected_day(self):
        third = self.root / "inform-2025-01-03.jsonl"
        third.touch()
        with self.prepare(third, self.plain) as batch:
            self.assertEqual(batch.manifest()["unselected_dates"], ["2025-01-02"])
            empty = batch.archives[1]
            self.assertEqual(empty.record_count, 0)
            self.assertEqual(list(batch.records(empty)), [])
            identity = batch.batch_id
        with self.prepare(self.plain, third, expected_range=(
                date(2024, 12, 31), date(2025, 1, 4))) as batch:
            self.assertEqual(batch.manifest()["unselected_dates"],
                             ["2024-12-31", "2025-01-02", "2025-01-04"])
            self.assertEqual(identity, batch.batch_id)

    def test_invalid_expected_range(self):
        end = date(2025, 1, 2)
        for bounds in ((end, DAY), (end, end), (DAY,), (DAY, "2025-01-02")):
            self.reject(self.plain, expected_range=bounds)

    def test_gzip_corruption_truncation_and_trailing_junk(self):
        good = self.gz.read_bytes()
        damaged = bytearray(good)
        damaged[-8] ^= 1
        for data in (b"", SECRET.encode(), good[:-1], damaged, good + b"junk", good + good[:-4]):
            self.gz.write_bytes(data)
            self.reject(self.gz, reason="gzip")
            self.reject(self.plain, self.gz, reason="gzip")

    def test_gzip_multiple_members_checked_to_eof(self):
        self.gz.write_bytes(gzip.compress(self.data) + gzip.compress(row()))
        with self.prepare(self.gz) as batch:
            archive, = batch.archives
            self.assertEqual(archive.sha256, sha(self.data + row()))
            self.assertEqual(archive.record_count, 3)

    def test_multiblock_input_and_interleaved_traversals(self):
        data = row(blob=random.Random(42).randbytes(160000).hex()) + self.data
        self.plain.write_bytes(data)
        self.gz.write_bytes(gzip.compress(data))
        self.late.write_bytes(row() + b"partial")
        with self.prepare(self.plain, self.gz, self.late) as batch:
            base, late = batch.archives
            self.assertEqual(base.sha256, sha(data))
            self.assertEqual(base.inputs[0].sha256, sha(self.gz.read_bytes()))
            iterator = batch.records(base)
            first = next(iterator)
            self.assertEqual(list(batch.records(late)), [(1, 0, row())])
            batch.verify()
            self.assertEqual(first[2] + b"".join(item[2] for item in iterator), data)

    def test_append_during_preparation_never_consumes_new_bytes(self):
        def append(line, number, **options):
            if number == 1:
                with self.plain.open("ab") as stream:
                    stream.write(row())
            return parse_record(line, number, **options)

        with patch("analysis.archive_replay.parse_record", side_effect=append) as parse:
            self.reject(self.plain, reason="changed input")
            self.assertEqual(parse.call_count, 2)

    def test_recheck_earlier_archives_before_exposing_snapshot(self):
        second = self.root / "inform-2025-01-02.jsonl"
        second.write_bytes(row(EPOCH + 86400))

        def remove(line, number, **options):
            stamp, record = parse_record(line, number, **options)
            if stamp.date() != DAY:
                self.plain.unlink()
            return stamp, record

        with patch("analysis.archive_replay.parse_record", side_effect=remove):
            self.reject(self.plain, second)

    def test_malformed_complete_record_sanitized(self):
        for bad in (SECRET.encode(), b"\xff", b"", b"{}", row()[:-1].replace(b"{}", b"[]"),
                    row()[:-1].replace(b"{}", b'{"a":1,"a":2}'),
                    row()[:-1].replace(b"{}", b'{"x":NaN}')):
            self.plain.write_bytes(row() + bad + b"\n")
            self.reject(self.plain, reason="line 2")

    def test_plain_tail_excluded_but_hashed_unchanged(self):
        for tail in (row()[:-1], b"bad\xff"):
            self.plain.write_bytes(self.data + tail)
            with self.prepare(self.plain) as batch:
                archive, = batch.archives
                self.assertEqual(archive.ignored_tail_bytes, len(tail))
                self.assertEqual(archive.sha256, sha(self.data + tail))
                self.assertEqual(len(list(batch.records(archive))), 2)
            self.assertEqual(self.plain.read_bytes(), self.data + tail)

    def test_unterminated_published_content(self):
        self.gz.write_bytes(gzip.compress(self.data[:-1]))
        self.reject(self.gz, reason="Unterminated")

    def test_selected_input_mutations_block_successful_exit(self):
        for change in ("append", "replace", "remove", "same_size", "truncate"):
            with self.subTest(change=change):
                self.plain.write_bytes(self.data)
                with self.assertRaises(ReplayError):
                    with self.prepare(self.plain) as batch:
                        archive, = batch.archives
                        if change == "replace":
                            other = self.root / "replacement"
                            other.write_bytes(self.data)
                            other.replace(self.plain)
                        elif change == "append":
                            with self.plain.open("ab") as stream:
                                stream.write(row())
                        elif change == "remove":
                            self.plain.unlink()
                        elif change == "truncate":
                            self.plain.write_bytes(b"")
                        else:
                            self.plain.write_bytes(self.data.replace(b"private", b"changed"))
                        # The spool itself is unaffected even during source mutation.
                        self.assertEqual(b"".join(r[2] for r in batch.records(archive)), self.data)
                        with self.assertRaises(ReplayError):
                            batch.verify()
                self.assertTrue(batch._spool.closed)

    def test_same_size_mutation_detected_by_sha256_without_metadata_checks(self):
        changed = self.data.replace(b"private", b"changed")
        self.assertEqual(len(changed), len(self.data))
        self.assertNotEqual(sha(changed), sha(self.data))
        with self.assertRaisesRegex(ReplayError, "^Selected input digest changed$"):
            with self.prepare(self.plain) as batch:
                self.assertEqual(batch.archives[0].inputs[0].sha256, sha(self.data))
                # Keep the real file reads and hashing active through context exit.
                metadata = self.enterContext(patch("analysis.archive_replay._Source.check"))
                self.plain.write_bytes(changed)
                self.assertEqual(self.plain.stat().st_size, len(self.data))
        metadata.assert_called()
        self.assertTrue(batch._spool.closed)

    def test_nonchosen_original_gzip_and_supplement_rechecked(self):
        self.late.write_bytes(row())
        for path in (self.plain, self.gz, self.late):
            before = path.read_bytes()
            with self.assertRaises(ReplayError):
                with self.prepare(self.gz, self.plain, self.late):
                    path.write_bytes(before + b"x")
            path.write_bytes(before)

    def test_deterministic_selection_across_days_and_representations(self):
        second = self.root / "inform-2025-01-02.jsonl"
        second.write_bytes(row(EPOCH + 86400))
        self.late.write_bytes(row())
        paths = [second, self.plain, self.late, self.gz]
        with self.prepare(*paths) as batch:
            first = batch.manifest()
        with self.prepare(*reversed(paths)) as batch:
            self.assertEqual(first, batch.manifest())
            self.assertEqual([item.role for item in batch.archives], ["base", "supplement", "base"])

    def test_new_copy_and_gzip_container_same_logical_batch(self):
        other = self.root / "copy" / self.gz.name
        other.parent.mkdir()
        other.write_bytes(gzip.compress(self.data, mtime=123))
        with self.prepare(self.gz) as batch:
            first = batch.manifest()
        with self.prepare(other) as batch:
            self.assertNotEqual(first, batch.manifest())
            self.assertEqual(first["batch_id"], batch.batch_id)
        other.write_bytes(gzip.compress(row()))
        with self.prepare(other) as batch:
            self.assertNotEqual(first["batch_id"], batch.batch_id)

    def test_private_storage_lifetime_and_caller_failure(self):
        with self.assertRaisesRegex(RuntimeError, "caller"):
            with self.prepare(self.gz) as batch:
                info = os.fstat(batch._spool.fileno())
                self.assertEqual(stat.S_IMODE(info.st_mode) & 0o077, 0)
                self.assertEqual(info.st_nlink, 0)
                self.assertEqual(list(self.temp.iterdir()), [])
                raise RuntimeError("caller")
        self.assertTrue(batch._spool.closed)
        with self.assertRaises(ReplayError):
            list(batch.records(batch.archives[0]))

    def test_temporary_storage_failure_and_short_write_cleanup(self):
        with patch("analysis.archive_replay.TemporaryFile", side_effect=OSError(SECRET)):
            self.reject(self.plain)
        for error in (OSError(SECRET), None):
            spool = tempfile.TemporaryFile(dir=self.temp)
            with (patch("analysis.archive_replay.TemporaryFile", return_value=spool),
                  patch.object(spool, "write", side_effect=error, return_value=1)):
                self.reject(self.gz)
            self.assertTrue(spool.closed)

    def test_corrupted_spool_blocks_completion(self):
        with self.assertRaisesRegex(ReplayError, "integrity"):
            with self.prepare(self.plain) as batch:
                batch._spool.seek(0)
                batch._spool.write(b"X")
        self.assertTrue(batch._spool.closed)

    def test_single_archive_compatibility_and_legacy_envelope(self):
        self.plain.write_bytes(self.data + row()[:-1])
        original = ArchiveSnapshot(self.plain)
        expected = list(original)
        with self.prepare(self.plain) as batch:
            archive, = batch.archives
            parsed = [parse_record(line, n) for n, _, line in batch.records(archive)]
            self.assertEqual([(time, record["document"]) for time, record in parsed], expected)
            self.assertNotIn("header", parsed[0][1])
            self.assertEqual(original.ignored_tail_bytes, archive.ignored_tail_bytes)
        with self.assertRaisesRegex(ValueError, "uncompressed"):
            ArchiveSnapshot(self.gz)
