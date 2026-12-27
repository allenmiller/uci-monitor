"""Private in-memory batch computation. No report, discovery or publication."""

from collections import Counter
from dataclasses import dataclass
from decimal import Decimal
from itertools import pairwise
from zoneinfo import ZoneInfo

import pandas as pd

from . import batch_channels, codeword_errors, docsis_log_coverage
from .archive_replay import prepare_archives
from .batch_channels import ratio
from .batch_intervals import measure_intervals
from .health_report import source_revision
from .observation_replay import POLICY_VERSION, Position, reconcile


@dataclass(frozen=True, slots=True)
class Point:
    batch_id: str
    policy_version: int
    index: int
    stamp: pd.Timestamp
    positions: tuple[Position, ...]
    sources: tuple[int, ...]
    identity: str
    device_known: bool
    possible_duplicate: bool
    order_ambiguous: bool

    @property
    def key(self):
        return self.batch_id, self.policy_version, self.index


@dataclass(frozen=True, slots=True)
class Candidate:
    domain: str
    policy_version: int
    left: Point
    right: Point
    seconds: Decimal
    continuity: str
    reasons: tuple[str, ...]

    @property
    def eligible(self):
        return self.continuity in ("session", "legacy_local")


class BatchView:
    """One open ObservationReplay. Only the metadata points survive context exit."""

    def __init__(self, replay):
        self._replay = replay
        self.manifest = replay.manifest()
        batch_id = self.manifest["batch_id"]
        self._items = tuple(replay)
        self.points = tuple(
            Point(batch_id, POLICY_VERSION, i, row.stamp, row.positions,
                  tuple(dict.fromkeys(p.source for p in row.positions)), row.identity,
                  row.modem is not None, row.possible_duplicate, row.order_ambiguous)
            for i, row in enumerate(self._items)
        )

    def __iter__(self):
        return zip(self.points, self._replay, strict=True)

    def document(self, index):
        return self._items[index].envelope["document"]

    def global_pairs(self):
        for (left, _), (right, observation) in pairwise(self):
            seconds = Decimal(right.stamp.value - left.stamp.value) / 1_000_000_000
            yield Candidate("global", POLICY_VERSION, left, right, seconds,
                            observation.continuity, observation.reasons)

    def capture(self):
        stamps = [point.stamp for point in self.points]
        fixed = sum(not point.order_ambiguous for point in self.points)
        return dict(count=len(stamps), fixed=fixed, ambiguous=len(stamps) - fixed,
                    first_replay_utc=stamps[0] if stamps else None,
                    last_replay_utc=stamps[-1] if stamps else None,
                    earliest_utc=min(stamps, default=None), latest_utc=max(stamps, default=None),
                    presentation_indexes=self._replay.presentation_order())


def log_observations(view, zone, capacity, capture):
    snapshots, sightings = [], []
    for point, observation in view:
        # Provisional DST choices are scoped to a single observation.
        row, _ = docsis_log_coverage.measure(
            point.index, point.stamp, observation.envelope["document"],
            zone, capacity, {}, sightings=sightings)
        snapshots.append(row)
    states = Counter(row["status"] for row in snapshots)
    usable = states["populated"] + states["empty"]
    at_limit = sum(row.get("at_or_above_capacity", False) for row in snapshots)
    parsing = Counter(row["status"] for row in sightings)
    for row in sightings:
        event = row["event_utc"]
        row["within_capture_span"] = (None if event is None else
                                      capture["earliest_utc"] <= event <= capture["latest_utc"])
    return dict(snapshots=snapshots,
                statuses={k: states[k] for k in ("missing", "invalid", "empty", "populated")},
                valid_logs=usable, at_or_above_capacity=at_limit,
                capacity_fraction=ratio(at_limit, usable), sightings=sightings,
                nonblank_lines=len(sightings),
                parsing={k: parsing[k] for k in ("unparsed", "unresolved", "ambiguous", "resolved")},
                outside_span=sum(row["within_capture_span"] is False for row in sightings),
                by_type=dict(Counter(row["event_type"] for row in sightings if "event_type" in row)))


def analyze_batch(paths, *, expected_range=None, temp_dir=None, zone="America/Los_Angeles",
                  max_gap=60, capacity=20, reference=None, verified_slots=None):
    """Return detached private measurements only after successful verification and cleanup.

    verified_slots maps channel types to externally verified complete slot inventories.
    reference is an optional explicit collection of downstream frequencies in MHz.
    """
    max_gap = codeword_errors.number(max_gap)
    if not max_gap or type(capacity) is not int or capacity <= 0:
        raise ValueError("Expected a positive maximum gap and positive integer log capacity")
    zone = ZoneInfo(zone) if isinstance(zone, str) else zone
    if not isinstance(zone, ZoneInfo):
        raise ValueError("Expected a modem event timezone")
    explicit = batch_channels.frequencies(reference)
    plan = batch_channels.slot_plan(verified_slots if verified_slots is not None else {})
    with prepare_archives(paths, expected_range=expected_range, temp_dir=temp_dir) as snapshot:
        view = BatchView(reconcile(snapshot))
        capture = view.capture()
        radio = batch_channels.observe(view, plan, explicit)
        logs = log_observations(view, zone, capacity, capture)
        intervals = measure_intervals(view.points, tuple(view.global_pairs()), view.document,
                                      radio, logs["snapshots"], max_gap)
        result = dict(
            provenance=dict(**view.manifest, **source_revision()),
            parameters=dict(event_timezone=zone.key, max_gap_seconds=max_gap, log_capacity=capacity,
                            transition_gap_seconds=60, verified_slots=plan, reference=explicit),
            observations=dict(points=view.points, capture=capture, rf=radio, docsis=logs),
            global_intervals=intervals,
        )
    return result
