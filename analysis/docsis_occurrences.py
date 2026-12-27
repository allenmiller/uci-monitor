"""Private DOCSIS evidence for one logical observation. Never serialize these records."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

import pandas as pd

from . import docsis_log_coverage
from .docsis_events import EVENT_RE

if TYPE_CHECKING:
    from .batch_health import BatchView, Point


@dataclass(frozen=True, slots=True)
class Content:
    """Snapshot equality only. For unparsed lines text is the entire nonblank line."""

    month_day: str | None
    clock: str | None
    text: str = field(repr=False)


@dataclass(frozen=True, slots=True)
class LineEvidence:
    """Addressed by the parent point's key and this nonblank ordinal."""

    ordinal: int
    content: Content
    local_timestamp: str | None
    status: str
    event_utc: pd.Timestamp | None
    event_type: str | None = None
    severity: str | None = None
    cm_status_code: int | None = None
    docsis_channel_id: int | None = None
    profile_id: int | None = None
    cm_status_description: str | None = None


@dataclass(frozen=True, slots=True)
class SnapshotEvidence:
    point: Point
    zone: ZoneInfo
    device_time_present: bool
    device_time: object = field(repr=False)
    status: str
    entry_count: int | None
    assumed_capacity: int
    sightings: tuple[LineEvidence, ...]
    multiplicities: Mapping[Content, int]


def extract_snapshot(view: BatchView, index: int, zone: ZoneInfo, capacity: int) -> SnapshotEvidence:
    """Read one point from an open replay. No state or time choices cross observations."""
    if type(index) is not int or not 0 <= index < len(view.points):
        raise ValueError("Expected a logical observation index")
    if not isinstance(zone, ZoneInfo) or type(capacity) is not int or capacity <= 0:
        raise ValueError("Expected a modem timezone and positive integer log capacity")
    _, _, evidence = _measure_snapshot(view.points[index], view.document(index), zone, capacity)
    return evidence


def _measure_snapshot(point: Point, doc: dict, zone: ZoneInfo,
                      capacity: int) -> tuple[dict, list[dict], SnapshotEvidence]:
    """Produce health rows and private evidence from the same observation-local measurement."""
    rows = []
    snapshot, lines = docsis_log_coverage.measure(
        point.index, point.stamp, doc, zone, capacity, {}, sightings=rows)
    if (snapshot["snapshot"], snapshot["capture_utc"]) != (point.index, point.stamp):
        raise ValueError("Misaligned DOCSIS snapshot reference")

    # measure owns parsing, metadata and time interpretation. Recover only the
    # private comparison fields it intentionally omits from detached sighting rows.
    contents = {}
    sightings = []
    for ordinal, (line, row) in enumerate(zip(lines or (), rows, strict=True)):
        if (row["snapshot"], row["capture_utc"], row["ordinal"]) != (point.index, point.stamp, ordinal):
            raise ValueError("Misaligned DOCSIS sighting reference")
        match = EVENT_RE.match(line)
        if (match is None) != (row["status"] == "unparsed"):
            raise ValueError("DOCSIS sighting and line evidence disagree")
        if match:
            local = match[1]
            day, clock = local.split()
            key = Content(day, clock, match[2].strip())
        else:
            local = None
            key = Content(None, None, line)
        # Keep one comparison string per distinct content within this snapshot.
        content = contents.setdefault(key, key)
        fields = {k: v for k, v in row.items() if k not in ("snapshot", "capture_utc")}
        sightings.append(LineEvidence(content=content, local_timestamp=local, **fields))

    counts = Counter(s.content for s in sightings)
    evidence = SnapshotEvidence(
        point=point, zone=zone, device_time_present="time" in doc, device_time=doc.get("time"),
        status=snapshot["status"], entry_count=snapshot["entry_count"], assumed_capacity=capacity,
        sightings=tuple(sightings), multiplicities=MappingProxyType(counts),
    )
    return snapshot, rows, evidence
