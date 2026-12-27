"""Synthetic per-observation evidence. No cross-observation matching."""

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from dataclasses import fields
import gzip
from io import StringIO
import json
from pathlib import Path
from pprint import pformat
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pandas as pd

from analysis import batch_health, batch_summary
from analysis.archive_replay import ReplayError, prepare_archives
from analysis.docsis_occurrences import Content, LineEvidence, extract_snapshot
from analysis.observation_replay import POLICY_VERSION, reconcile
from tests_analysis.test_batch_health import DAY, MAC, SESSION, sample


UTC = ZoneInfo("UTC")
PACIFIC = ZoneInfo("America/Los_Angeles")
WALL = "01-01 00:00:00"
BODY = "[Notice] CM-STATUS message sent. Event Type Code: 16; Chan ID: 0; private-tail"
A = f"{WALL} {BODY}"
B = f"{WALL} [Critical] T3 timeout"
FOLD = "11-02 01:30:00 T3 timeout"


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.path = self.root / f"inform-{DAY}.jsonl"

    def view(self, *records):
        self.path.write_bytes(b"".join(records))
        snapshot = self.enterContext(prepare_archives([self.path], temp_dir=self.root))
        return batch_health.BatchView(reconcile(snapshot))

    def test_content_distinctions_with_identical_metadata(self):
        messages = [BODY, BODY + "!", BODY.replace("private", "Private"),
                    BODY.replace("message sent", "message  sent")]
        log = "\n".join(f"{WALL} {m}" for m in messages)
        result = extract_snapshot(self.view(sample(9, ev_log_docsis=log)), 0, UTC, 3)
        self.assertEqual(result.status, "populated")
        self.assertEqual(result.entry_count, 4)
        self.assertEqual(result.assumed_capacity, 3)
        self.assertEqual([s.content.text for s in result.sightings], messages)
        self.assertEqual(list(result.multiplicities.values()), [1, 1, 1, 1])
        for s in result.sightings:
            self.assertEqual((s.event_type, s.severity, s.cm_status_code, s.docsis_channel_id,
                              s.profile_id, s.cm_status_description),
                             ("CM-STATUS 16", "Notice", 16, 0, None, "Downstream OFDM profile failure"))

    def test_multiplicity_whitespace_and_ordinals(self):
        log = f"\n{A}\r\n \t\n{B}\n  01-01\t00:00:00   {BODY}  \n{A}\n"
        result = extract_snapshot(self.view(sample(10, ev_log_docsis=log)), 0, UTC, 20)
        self.assertEqual([s.ordinal for s in result.sightings], [0, 1, 2, 3])
        a, b, other, last = result.sightings
        self.assertEqual(a.local_timestamp, WALL)
        self.assertEqual(other.local_timestamp, "01-01\t00:00:00")
        self.assertEqual(a.content, Content("01-01", "00:00:00", BODY))
        self.assertIs(a.content, other.content)
        self.assertIs(a.content, last.content)
        self.assertEqual(result.multiplicities, {a.content: 3, b.content: 1})
        self.assertEqual((a.event_utc, a.status), (pd.Timestamp("2025-01-01T00:00Z"), "resolved"))
        self.assertEqual((b.event_type, b.severity), ("T3 timeout", "Critical"))

    def test_reorder_and_different_local_seconds(self):
        later = A.replace("00:00:00", "00:00:01")
        lines = [A, later, A]
        view = self.view(sample(5, ev_log_docsis="\n".join(lines)),
                         sample(6, ev_log_docsis="\n".join([later, A, A])))
        left, right = (extract_snapshot(view, i, UTC, 20) for i in range(2))
        self.assertEqual(left.multiplicities, right.multiplicities)
        self.assertEqual(list(left.multiplicities.values()), [2, 1])
        self.assertEqual([s.content.clock for s in right.sightings], ["00:00:01", "00:00:00", "00:00:00"])

    def test_unavailable_versus_empty(self):
        view = self.view(sample(0), sample(1, ev_log_docsis=None), sample(2, ev_log_docsis=[]),
                         sample(3, ev_log_docsis=""), sample(4, ev_log_docsis=" \n\t"))
        expected = [("missing", None), ("invalid", None), ("invalid", None), ("empty", 0), ("empty", 0)]
        for i, state in enumerate(expected):
            result = extract_snapshot(view, i, UTC, 20)
            self.assertEqual((result.status, result.entry_count), state)
            self.assertEqual(result.sightings, ())
            self.assertEqual(result.multiplicities, {})

    def test_unparsed_and_invalid_date_remain_distinct(self):
        bad_date = "02-31 00:00:00 [warning] T4 timeout"
        log = f" broken\nbroken\n broken\n{bad_date}\n{bad_date}"
        result = extract_snapshot(self.view(sample(5, ev_log_docsis=log)), 0, UTC, 20)
        self.assertEqual([s.status for s in result.sightings], ["unparsed"] * 3 + ["unresolved"] * 2)
        self.assertTrue(all(s.event_utc is None for s in result.sightings))
        first = result.sightings[0]
        self.assertEqual((first.local_timestamp, first.event_type, first.content.text), (None, None, " broken"))
        last = result.sightings[-1]
        self.assertEqual((last.local_timestamp, last.event_type, last.severity),
                         ("02-31 00:00:00", "T4 timeout", "warning"))
        self.assertEqual(list(result.multiplicities.values()), [2, 1, 2])

    def test_missing_null_and_invalid_device_time(self):
        missing = json.loads(sample(0, ev_log_docsis=A))
        del missing["document"]["time"]
        view = self.view((json.dumps(missing) + "\n").encode(), sample(1, time=None, ev_log_docsis=A),
                         sample(2, time="bad-clock", ev_log_docsis=A))
        for i, expected in enumerate(((False, None), (True, None), (True, "bad-clock"))):
            result = extract_snapshot(view, i, UTC, 20)
            self.assertEqual((result.device_time_present, result.device_time), expected)
            s, = result.sightings
            self.assertEqual((s.status, s.event_utc, s.local_timestamp, s.content.text),
                             ("unresolved", None, WALL, BODY))
            self.assertEqual(s.docsis_channel_id, 0)

    def test_fold_choices_remain_independent(self):
        # Capture stamps deliberately differ from the resolver's device references.
        references = [int(pd.Timestamp(f"2025-11-02T{hour}:40Z").timestamp()) for hour in ("08", "09")]
        view = self.view(*(sample(i, time=t, ev_log_docsis=FOLD) for i, t in enumerate(references)))
        for i in (1, 0, 1):
            result = extract_snapshot(view, i, PACIFIC, 20)
            self.assertEqual(result.zone.key, "America/Los_Angeles")
            self.assertEqual(result.device_time, references[i])
            s, = result.sightings
            self.assertEqual((s.local_timestamp, s.status), ("11-02 01:30:00", "ambiguous"))
            self.assertEqual(s.event_utc, pd.Timestamp(f"2025-11-02T{8+i:02}:30Z"))

    def test_year_interpretations_stay_with_their_observations(self):
        view = self.view(sample(0, ev_log_docsis=A), sample(1, time="1767225600", ev_log_docsis=A))
        for i, year in enumerate((2025, 2026)):
            result = extract_snapshot(view, i, UTC, 20)
            s, = result.sightings
            self.assertEqual((s.local_timestamp, s.content.text), (WALL, BODY))
            self.assertEqual(s.event_utc, pd.Timestamp(f"{year}-01-01T00:00Z"))
            self.assertEqual(result.point.stamp.year, 2025)

    def test_nonexistent_spring_time(self):
        reference = int(pd.Timestamp("2025-03-09T10:40Z").timestamp())
        view = self.view(sample(0, time=reference, ev_log_docsis="03-09 02:30:00 T3 timeout"))
        s, = extract_snapshot(view, 0, PACIFIC, 20).sightings
        self.assertEqual((s.status, s.event_utc, s.local_timestamp), ("unresolved", None, "03-09 02:30:00"))

    def test_new_year_and_forward_tolerance(self):
        log = "12-31 23:59:59 old\n01-01 00:01:00 allowed\n01-01 00:01:01 future"
        result = extract_snapshot(self.view(sample(0, ev_log_docsis=log)), 0, UTC, 20)
        old, allowed, future = result.sightings
        self.assertEqual(old.local_timestamp, "12-31 23:59:59")
        self.assertEqual(old.event_utc, pd.Timestamp("2024-12-31T23:59:59Z"))
        self.assertEqual(allowed.event_utc, pd.Timestamp("2025-01-01T00:01Z"))
        self.assertEqual((future.status, future.event_utc), ("unresolved", None))

    def test_unknown_device_preserves_evidence(self):
        view = self.view(sample(0, seq=1), sample(1, seq=2, modem=None, ev_log_docsis=f"{A}\n{A}"))
        result = extract_snapshot(view, 1, UTC, 20)
        self.assertEqual(result.point.key, (view.manifest["batch_id"], POLICY_VERSION, 1))
        self.assertFalse(result.point.device_known)
        self.assertEqual(result.point.stamp, pd.Timestamp("2025-01-01T00:00:01Z"))
        self.assertEqual(list(result.multiplicities.values()), [2])

    def test_one_point_retains_all_keyed_positions(self):
        record = sample(0, seq=1, ev_log_docsis=A)
        base = self.root / f"inform-{DAY}.jsonl.gz"
        late = self.root / f"inform-{DAY}.late.jsonl"
        base.write_bytes(gzip.compress(record))
        late.write_bytes(record + record)
        with prepare_archives([late, base], temp_dir=self.root) as snapshot:
            view = batch_health.BatchView(reconcile(snapshot))
            result = extract_snapshot(view, 0, UTC, 20)
            self.assertIs(result.point, view.points[0])
            self.assertTrue(result.point.device_known)
            self.assertEqual([(p.source, p.line) for p in result.point.positions], [(0, 1), (1, 1), (1, 2)])
            self.assertEqual(len(result.sightings), 1)
        with self.assertRaises(ReplayError):
            extract_snapshot(view, 0, UTC, 20)

    def test_repeatable_without_source_mutation(self):
        record = sample(0, ev_log_docsis=f"{A}\n{B}", nested=[{"value": 0}])
        view = self.view(record)
        doc = view.document(0)
        original = deepcopy(doc)
        with patch.object(view, "document", return_value=doc):
            first = extract_snapshot(view, 0, UTC, 20)
            second = extract_snapshot(view, 0, UTC, 20)
        self.assertEqual(first, second)
        self.assertEqual(doc, original)
        self.assertEqual(self.path.read_bytes(), record)
        with self.assertRaises(TypeError):
            first.multiplicities[first.sightings[0].content] = 9

    def test_parity_with_detached_batch_sightings(self):
        ref = int(pd.Timestamp("2025-11-02T08:40Z").timestamp())
        log = f"{FOLD}\n11-02 00:30:00 {BODY}\nbad\n13-33 10:10:10 unresolved\n{FOLD}"
        view = self.view(sample(3, time=ref, ev_log_docsis=log))
        result = extract_snapshot(view, 0, PACIFIC, 20)
        batch = batch_health.analyze_batch([self.path], zone=PACIFIC, temp_dir=self.root)
        logs = batch["observations"]["docsis"]
        self.assertEqual(logs["parsing"], dict(ambiguous=2, resolved=1, unresolved=1, unparsed=1))
        expected = []
        for s in result.sightings:
            row = {f.name: getattr(s, f.name) for f in fields(LineEvidence)
                   if f.name not in ("content", "local_timestamp")}
            if s.status == "unparsed":
                row = {k: row[k] for k in ("status", "ordinal", "event_utc")}
            row.update(snapshot=0, capture_utc=result.point.stamp,
                       within_capture_span=None if s.event_utc is None else False)
            expected.append(row)
        self.assertEqual(logs["sightings"], expected)

    def test_private_representations_and_detached_results(self):
        log = f"{A}\nunparsed-private\n{A}"
        view = self.view(sample(0, seq=1, time="private-clock", ev_log_docsis=log),
                         sample(1, seq=2, ev_log_docsis=log))
        output = StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            result = extract_snapshot(view, 0, UTC, 20)
            batch = batch_health.analyze_batch([self.path], temp_dir=self.root, source_local=True)
            with self.assertRaises(TypeError) as error:
                batch_summary.encode(result)
        for value in (result, result.sightings, result.multiplicities, *result.multiplicities,
                      batch, error.exception, output.getvalue()):
            for token in ("private-tail", "unparsed-private", "private-clock", MAC, SESSION):
                self.assertNotIn(token, repr(value))
                self.assertNotIn(token, pformat(value))

    def test_invalid_inputs_fail_before_document_read(self):
        view = self.view(sample(1, ev_log_docsis=A))
        with patch.object(view, "document", side_effect=AssertionError):
            for args in ((-1, UTC, 20), (True, UTC, 20), (1, UTC, 20),
                         (0, "UTC", 20), (0, UTC, 0), (0, UTC, True)):
                with self.assertRaises(ValueError):
                    extract_snapshot(view, *args)
