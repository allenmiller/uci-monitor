"""Private in-memory batch computation. No report, discovery or publication."""

from collections import Counter, defaultdict
from contextlib import closing
from dataclasses import dataclass, field
from decimal import Decimal
from itertools import pairwise
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

import pandas as pd

from . import batch_channels, codeword_errors, docsis_log_coverage
from .archive_replay import ReplayError, prepare_archives
from .batch_channels import ratio
from .batch_intervals import measure_intervals, validate_pairs
from .health_report import source_revision
from .observation_replay import POLICY_VERSION, Position, endpoint_reasons, reconcile
from .source_projection import SourceKey

if TYPE_CHECKING:
    from .docsis_temporal import TemporalEvidence


LOCAL_POLICY_VERSION = 1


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
    def key(self):
        return self.left.key, self.right.key

    @property
    def eligible(self):
        return self.continuity in ("session", "legacy_local")


@dataclass(frozen=True, slots=True)
class LocalCandidate(Candidate):
    source: SourceKey
    local_sources: tuple[SourceKey, ...]
    global_candidate: Candidate | None
    interior: str

    @property
    def eligible(self):
        return self.continuity in ("source_session", "source_legacy")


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

    def source_plans(self, global_pairs):
        """Qualify exact physical neighbors using the shared reconciled observations."""
        projections = self._replay.projections
        if projections is None:
            raise ReplayError("Missing requested source projections")
        global_by_key = {pair.key: pair for pair in global_pairs}
        memberships = defaultdict(list)
        plans = {}
        for projection in projections:
            key = projection.source
            if key in plans:
                raise ReplayError("Repeated source projection")
            points = tuple(self.points[j] for j in projection.indexes)
            for left, right in pairwise(points):
                memberships[left.key, right.key].append(key)
            plans[key] = points

        sources = {key: tuple(value) for key, value in memberships.items()}
        result = {}
        for projection in projections:
            source = projection.source
            points = plans[source]
            pairs = []
            for (left, right), interior in zip(pairwise(points), projection.interiors, strict=True):
                if interior not in ("none", "possible", "forced"):
                    raise ReplayError("Missing interior classification")
                a, b = self._items[left.index], self._items[right.index]
                reasons = endpoint_reasons(a, b)
                if interior == "forced":
                    reasons.append("forced_interior")
                continuity = "source_legacy" if a.identity == b.identity == "legacy" else "source_session"
                key = left.key, right.key
                seconds = Decimal(right.stamp.value - left.stamp.value) / 1_000_000_000
                pairs.append(LocalCandidate(
                    "source_local", LOCAL_POLICY_VERSION, left, right, seconds,
                    "suppressed" if reasons else continuity, tuple(reasons),
                    source, sources[key], global_by_key.get(key), interior))
            result[source] = points, tuple(pairs)
        return result

    def validate_plans(self, archives, plans):
        """Check the entire scope against original memberships before measuring."""
        if tuple(plans) != tuple(SourceKey(**archive.identity()) for archive in archives):
            raise ReplayError("Source plans do not match the frozen inventory")
        # Each point contributes once per source, even with repeated positions.
        expected = [[] for _ in archives]
        for point in self.points:
            for source in point.sources:
                expected[source].append(point)
        for (source, (points, pairs)), chain in zip(plans.items(), expected, strict=True):
            if points != tuple(chain):
                raise ReplayError("Source points do not match reconciled memberships")
            validate_pairs(points, pairs, source=source)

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
    return _log_summary(snapshots, sightings, capture)


def _log_summary(snapshots, sightings, capture):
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


@dataclass(frozen=True, slots=True)
class BatchOccurrences:
    """Private batch evidence. The temporal result owns the single finalized reconciliation."""
    evidence_state: str
    temporal: "TemporalEvidence" = field(repr=False)

    @property
    def reconciliation(self):
        return self.temporal.reconciliation


def _occurrence_state(logs, reconciliation):
    if not logs["snapshots"]:
        return "no_points"
    if not logs["valid_logs"]:
        return "no_available_logs"
    if not logs["nonblank_lines"]:
        return "empty_logs_only"
    if not reconciliation.candidates:
        return "no_eligible_family"
    return "qualified"


def _logs_with_occurrences(view, zone, capacity, capture):
    # The standalone engines depend on Point. Load them only for this opt-in pass.
    from .docsis_occurrences import _measure_snapshot
    from .docsis_reconciliation import reconcile_snapshots
    from .docsis_temporal import summarize_temporal

    snapshots, sightings = [], []

    def stream_snapshots():
        for point, observation in view:
            snapshot, rows, evidence = _measure_snapshot(
                point, observation.envelope["document"], zone, capacity)
            snapshots.append(snapshot)
            # Only the health copies will be annotated with capture-span flags.
            sightings.extend(row.copy() for row in rows)
            yield evidence

    with closing(stream_snapshots()) as stream:
        reconciliation = reconcile_snapshots(view, stream, zone=zone, capacity=capacity)
    temporal = summarize_temporal(reconciliation, view.points, manifest=view.manifest,
                                  zone=zone, capacity=capacity)
    logs = _log_summary(snapshots, sightings, capture)
    return logs, BatchOccurrences(_occurrence_state(logs, reconciliation), temporal)


def pair_overlap(global_pairs, plans):
    """Count directed continuity opportunities only. Never combine measurements."""
    global_keys = {p.key for p in global_pairs if p.eligible}
    local_counts = Counter(p.key for _, pairs in plans.values() for p in pairs if p.eligible)
    local_keys = local_counts.keys()
    return dict(global_eligible=len(global_keys), local_eligible_memberships=sum(local_counts.values()),
                distinct_local_eligible=len(local_keys),
                eligible_in_multiple_sources=sum(n > 1 for n in local_counts.values()),
                global_only=len(global_keys - local_keys), shared=len(global_keys & local_keys),
                local_only=len(local_keys - global_keys))


def analyze_batch(paths, *, expected_range=None, temp_dir=None, zone="America/Los_Angeles",
                  max_gap=60, capacity=20, reference=None, verified_slots=None, source_local=False):
    """Return detached private measurements only after successful verification and cleanup.

    verified_slots maps channel types to externally verified complete slot inventories.
    reference is an optional explicit collection of downstream frequencies in MHz.
    source_local=True requires independent interval results for every logical source.
    """
    return _analyze_batch(paths, expected_range=expected_range, temp_dir=temp_dir, zone=zone,
                          max_gap=max_gap, capacity=capacity, reference=reference,
                          verified_slots=verified_slots, source_local=source_local, occurrences=False)


def analyze_batch_with_occurrences(paths, *, expected_range=None, temp_dir=None,
                                   zone="America/Los_Angeles", max_gap=60, capacity=20,
                                   reference=None, verified_slots=None, source_local=False):
    """Return (health, BatchOccurrences) privately after verified exit. Requires a named event zone."""
    return _analyze_batch(paths, expected_range=expected_range, temp_dir=temp_dir, zone=zone,
                          max_gap=max_gap, capacity=capacity, reference=reference,
                          verified_slots=verified_slots, source_local=source_local, occurrences=True)


def _analyze_batch(paths, *, expected_range, temp_dir, zone, max_gap, capacity, reference,
                   verified_slots, source_local, occurrences):
    if type(source_local) is not bool:
        raise ValueError("Expected a Boolean source_local selection")
    max_gap = codeword_errors.number(max_gap)
    if not max_gap or type(capacity) is not int or capacity <= 0:
        raise ValueError("Expected a positive maximum gap and positive integer log capacity")
    zone = ZoneInfo(zone) if isinstance(zone, str) else zone
    if not isinstance(zone, ZoneInfo):
        raise ValueError("Expected a modem event timezone")
    if occurrences and not zone.key:
        raise ValueError("Expected a named modem event timezone")
    explicit = batch_channels.frequencies(reference)
    plan = batch_channels.slot_plan(verified_slots if verified_slots is not None else {})
    with prepare_archives(paths, expected_range=expected_range, temp_dir=temp_dir) as snapshot:
        view = BatchView(reconcile(snapshot, source_local=source_local))
        global_pairs = tuple(view.global_pairs())
        validate_pairs(view.points, global_pairs)
        if source_local:
            plans = view.source_plans(global_pairs)
            view.validate_plans(snapshot.archives, plans)
        capture = view.capture()
        radio = batch_channels.observe(view, plan, explicit)
        if occurrences:
            logs, evidence = _logs_with_occurrences(view, zone, capacity, capture)
        else:
            logs = log_observations(view, zone, capacity, capture)
        intervals = measure_intervals(view.points, global_pairs, view.document,
                                      radio, logs["snapshots"], max_gap)
        result = dict(
            provenance=dict(**view.manifest, **source_revision()),
            parameters=dict(event_timezone=zone.key, max_gap_seconds=max_gap, log_capacity=capacity,
                            transition_gap_seconds=60, verified_slots=plan, reference=explicit),
            observations=dict(points=view.points, capture=capture, rf=radio, docsis=logs),
            global_intervals=intervals,
        )
        if source_local:
            local = {}
            for i, (source, (points, pairs)) in enumerate(plans.items()):
                measured = measure_intervals(points, pairs, view.document, radio,
                                             logs["snapshots"], max_gap, source=source)
                records = snapshot.archives[i].record_count
                local[source] = dict(source_index=i, policy_version=LOCAL_POLICY_VERSION,
                                     points=points, observations=len(points), records=records,
                                     collapsed_copies=records - len(points), **measured)
            result["source_intervals"] = local
            result["pair_overlap"] = pair_overlap(global_pairs, plans)
    return (result, evidence) if occurrences else result
