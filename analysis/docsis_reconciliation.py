"""Version 1 DOCSIS candidate accounting over one complete logical observation plan."""

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal
import math
import re
from types import MappingProxyType
from zoneinfo import ZoneInfo

import pandas as pd

from .batch_health import BatchView, Point
from .docsis_events import EVENT_RE, classify_event, parse_event_metadata, resolve_timestamp
from .docsis_occurrences import Content, LineEvidence, SnapshotEvidence
from .observation_replay import POLICY_VERSION as OBSERVATION_POLICY


POLICY_VERSION = 1


@dataclass(frozen=True, slots=True)
class Classification:
    event_type: str
    severity: str | None
    cm_status_code: int | None
    docsis_channel_id: int | None
    profile_id: int | None
    cm_status_description: str | None


@dataclass(frozen=True, slots=True)
class Coverage:
    observation: int
    status: str
    entry_count: int | None
    device_known: bool
    clock_status: str
    possible_duplicate: bool
    order_ambiguous: bool


@dataclass(frozen=True, slots=True, order=True)
class Membership:
    """One snapshot's interchangeable entries. Fold choices are provisional."""
    observation: int
    ordinals: tuple[int, ...]
    parsing: str
    provisional_fold: int | None


@dataclass(frozen=True, slots=True)
class Exclusion:
    """D and P stay snapshot-local, even for exactly repeated exports."""
    disposition: str
    classification: Classification | None
    member: Membership


@dataclass(frozen=True, slots=True)
class Signature:
    kind: str
    local_year: int
    event_utc: pd.Timestamp | None


@dataclass(frozen=True, slots=True)
class Support:
    signature: Signature
    members: tuple[Membership, ...]

    @property
    def maximum(self):
        return max(len(m.ordinals) for m in self.members)


@dataclass(frozen=True, slots=True)
class Family:
    reference: int
    classification: Classification
    observed_maximum: int
    supports: tuple[Support, ...]
    unresolved: tuple[Membership, ...]

    @property
    def disposition(self):
        if not self.supports:
            return "U"
        if len(self.supports) > 1:
            return "Q"
        return self.supports[0].signature.kind

    @property
    def candidates(self):
        return self.supports[0].maximum if len(self.supports) == 1 else None

    @property
    def unresolved_maximum(self):
        return max((len(m.ordinals) for m in self.unresolved), default=0)

    @property
    def unique_permissible_assignment(self):
        """Uniqueness of the eligible sighting partition, ignoring identity labels."""
        if len(self.supports) != 1:
            return None
        return len(self.supports[0].members) == 1

    @property
    def unique_minimum_assignment(self):
        if len(self.supports) != 1:
            return None
        # With two or more slots any other observation can change its injection
        # relative to a full snapshot, without increasing the identity count.
        return self.unique_permissible_assignment or self.candidates == 1


@dataclass(frozen=True, slots=True)
class Reconciliation:
    batch_id: str
    observation_policy: int
    occurrence_policy: int
    timezone: str
    assumed_capacity: int
    observations: tuple[Coverage, ...]
    exclusions: tuple[Exclusion, ...]
    families: tuple[Family, ...]
    sightings: Mapping[str, int]
    resolved_candidates: int
    ambiguous_candidates: int
    candidates_by_type: Mapping[str, int]

    @property
    def candidates(self):
        return self.resolved_candidates + self.ambiguous_candidates


def _clock(snapshot):
    """Keep only a disposition and a temporary scalar for resolver validation."""
    raw = snapshot.device_time
    if type(snapshot.device_time_present) is not bool or (not snapshot.device_time_present and raw is not None):
        raise ValueError("Contradictory device clock presence")
    if not snapshot.device_time_present:
        return "missing", None
    if type(raw) is bool:
        # 3A can resolve float(True). Preserve that sighting but exclude it from maxima.
        return "invalid", float(raw)
    if type(raw) in (int, float, Decimal, str):
        try:
            value = float(raw)
        except (ValueError, OverflowError):
            pass
        else:
            if math.isfinite(value):
                return "finite", value
    return "invalid", None


def _interpret(line, clock, zone):
    """Check 3A's observation-local interpretation before applying stricter eligibility."""
    content = line.content
    text = content.text
    if line.local_timestamp is None:
        if content.month_day is not None or content.clock is not None or EVENT_RE.match(text):
            raise ValueError("Inconsistent unparsed DOCSIS content")
        if line != LineEvidence(line.ordinal, content, None, "unparsed", None):
            raise ValueError("Unexpected unparsed DOCSIS metadata")
        return None, None, None

    local = line.local_timestamp
    match = EVENT_RE.fullmatch(local + " ") if type(local) is str else None
    if (not match or match[1] != local or local.splitlines() != [local]
            or local.split() != [content.month_day, content.clock]
            or text != text.strip()):
        raise ValueError("Inconsistent local DOCSIS content")
    # Only parser-derived fields cross the private matching boundary.
    metadata = dict(event_type=classify_event(text), **parse_event_metadata(text))
    for name, value in metadata.items():
        supplied = getattr(line, name)
        if type(supplied) is not type(value) or supplied != value:
            raise ValueError("Inconsistent DOCSIS classification")
    classification = Classification(**metadata)
    clock_status, reference = clock
    stamp = None
    if reference is not None:
        try:
            stamp, ambiguous = resolve_timestamp(local, reference, zone)
        except (ValueError, TypeError, OSError, OverflowError):
            pass
    if stamp is None:
        if line.status != "unresolved" or line.event_utc is not None:
            raise ValueError("Unexpected DOCSIS temporal attribution")
        return classification, None, None

    expected = "ambiguous" if ambiguous else "resolved"
    utc = pd.Timestamp(stamp)
    if (line.status != expected or type(line.event_utc) is not pd.Timestamp
            or line.event_utc.tzinfo != utc.tzinfo or line.event_utc != utc):
        raise ValueError("Inconsistent DOCSIS temporal interpretation")
    wall = stamp.astimezone(zone)
    fold = wall.fold if ambiguous else None
    signature = None
    if clock_status == "finite":
        signature = Signature("F" if ambiguous else "R", wall.year, None if ambiguous else utc)
    return classification, signature, fold


def _entries(snapshot):
    """Validate the complete snapshot, including independently supplied counts."""
    lines = snapshot.sightings
    if type(lines) is not tuple or type(snapshot.status) is not str:
        raise ValueError("Invalid DOCSIS snapshot")
    if snapshot.status in ("missing", "invalid"):
        if lines or snapshot.entry_count is not None:
            raise ValueError("Unexpected entries for unavailable log")
    elif (snapshot.status != ("populated" if lines else "empty")
          or type(snapshot.entry_count) is not int or snapshot.entry_count != len(lines)):
        raise ValueError("Inconsistent DOCSIS entry count")

    groups = defaultdict(list)
    for j, line in enumerate(lines):
        if (type(line) is not LineEvidence or type(line.ordinal) is not int or line.ordinal != j
                or type(line.status) is not str or type(line.content) is not Content):
            raise ValueError("Invalid DOCSIS sighting reference")
        key = line.content
        if (type(key.text) is not str or (key.text and key.text.splitlines() != [key.text])
                or any(v is not None and type(v) is not str for v in (key.month_day, key.clock))
                or (line.local_timestamp is None and not key.text.strip())):
            raise ValueError("Invalid DOCSIS line")
        groups[key].append(j)
    counts = snapshot.multiplicities
    if (not isinstance(counts, Mapping) or len(groups) != len(counts)
            or any(type(key) is not Content or type(n) is not int or key not in groups or n != len(groups[key])
                   for key, n in counts.items())):
        raise ValueError("Invalid DOCSIS multiplicities")
    return groups


def _accumulate(snapshot, zone, families, exclusions):
    point = snapshot.point
    clock = _clock(snapshot)
    for content, ordinals in _entries(snapshot).items():
        lines = snapshot.sightings
        first = lines[ordinals[0]]
        classification, signature, fold = _interpret(first, clock, zone)
        for j in ordinals[1:]:
            if _interpret(lines[j], clock, zone) != (classification, signature, fold):
                raise ValueError("Contradictory simultaneous DOCSIS evidence")
        member = Membership(point.index, tuple(ordinals), first.status, fold)
        if not point.device_known or classification is None:
            exclusions.append(Exclusion("P" if point.device_known else "D", classification, member))
        else:
            if content not in families:
                families[content] = classification, defaultdict(list)
            families[content][1][signature].append(member)
    return Coverage(point.index, snapshot.status, snapshot.entry_count, point.device_known,
                    clock[0], point.possible_duplicate, point.order_ambiguous)


def _finalize(families):
    # Order by original references only for reproducibility. No first-seen inference.
    ordered = []
    for classification, membership in families.values():
        for members in membership.values():
            members.sort()
        unresolved = tuple(membership.pop(None, ()))
        supports = tuple(sorted((Support(key, tuple(ms)) for key, ms in membership.items()),
                                key=lambda support: support.members[0]))
        groups = [s.members for s in supports]
        if unresolved:
            groups.append(unresolved)
        maximum = max(len(m.ordinals) for group in groups for m in group)
        ordered.append((min(group[0] for group in groups), classification, maximum, supports, unresolved))
    ordered.sort(key=lambda item: item[0])
    return tuple(Family(i, classification, maximum, supports, unresolved)
                 for i, (_, classification, maximum, supports, unresolved) in enumerate(ordered))


def _consume(view, snapshots, zone, capacity, private):
    """The original BatchView declares the population independently of the iterable."""
    points = view.points
    batch_id = view.manifest["batch_id"]
    plan = view.manifest["observations"]
    if (type(batch_id) is not str or not re.fullmatch("[0-9a-f]{64}", batch_id)
            or type(plan["logical_records"]) is not int or len(points) != plan["logical_records"]
            or type(plan["policy_version"]) is not int or plan["policy_version"] != OBSERVATION_POLICY):
        raise ValueError("Inconsistent declared observation population")

    coverage = [None] * len(points)
    exclusions = []
    for snapshot in snapshots:
        if (type(snapshot) is not SnapshotEvidence or snapshot.zone is not zone
                or type(snapshot.assumed_capacity) is not int or snapshot.assumed_capacity != capacity
                or type(snapshot.point) is not Point):
            raise ValueError("Inconsistent DOCSIS snapshot context")
        point = snapshot.point
        i = point.index
        if (type(i) is not int or not 0 <= i < len(points) or points[i] is not point
                or point.batch_id != batch_id or type(point.policy_version) is not int
                or point.policy_version != OBSERVATION_POLICY or type(point.device_known) is not bool
                or coverage[i] is not None):
            raise ValueError("Unexpected or duplicate logical observation")
        coverage[i] = _accumulate(snapshot, zone, private, exclusions)
    if any(row is None for row in coverage):
        raise ValueError("Missing logical observation")
    return batch_id, tuple(coverage), tuple(sorted(exclusions, key=lambda item: item.member))


def reconcile_snapshots(view: BatchView, snapshots: Iterable[SnapshotEvidence], *,
                        zone: ZoneInfo, capacity: int, policy_version: int = POLICY_VERSION) -> Reconciliation:
    """Consume exactly one 3A snapshot per declared point, in any order. No archive reads."""
    if (type(policy_version) is not int or policy_version != POLICY_VERSION
            or type(capacity) is not int or capacity < 1 or not isinstance(zone, ZoneInfo) or not zone.key):
        raise ValueError("Invalid DOCSIS reconciliation settings")

    # No signature contributes until the entire family is known.
    private = {}
    try:
        batch_id, coverage, exclusions = _consume(view, snapshots, zone, capacity, private)
        families = _finalize(private)
    finally:
        private.clear()
    counts = dict.fromkeys("DPUQRF", 0)
    candidates = Counter()
    by_type = Counter()
    for exclusion in exclusions:
        counts[exclusion.disposition] += len(exclusion.member.ordinals)
    for family in families:
        counts["U"] += sum(len(m.ordinals) for m in family.unresolved)
        kind = family.disposition
        for support in family.supports:
            counts[kind] += sum(len(m.ordinals) for m in support.members)
        n = family.candidates
        if n is not None:
            candidates[kind] += n
            by_type[family.classification.event_type] += n
    if sum(counts.values()) != sum(row.entry_count or 0 for row in coverage):
        raise ValueError("DOCSIS sighting population mismatch")
    return Reconciliation(batch_id, OBSERVATION_POLICY, policy_version, zone.key, capacity,
                          coverage, exclusions, families, MappingProxyType(counts),
                          candidates["R"], candidates["F"], MappingProxyType(dict(by_type)))
