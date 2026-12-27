"""Private capture evidence for finalized DOCSIS families. No event lineage or archive reads."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import timezone
import re
from zoneinfo import ZoneInfo

import pandas as pd

from .batch_health import Point
from .docsis_reconciliation import (POLICY_VERSION as OCCURRENCE_POLICY, Coverage, Family,
                                    Membership, Reconciliation, Support)
from .observation_replay import POLICY_VERSION as OBSERVATION_POLICY


POLICY_VERSION = 1


@dataclass(frozen=True, slots=True)
class Threshold:
    capture_utc: pd.Timestamp
    witness_count: int


@dataclass(frozen=True, slots=True)
class FamilyTime:
    reference: int
    earliest_content_capture_utc: pd.Timestamp
    # Entry k-1 describes at least k simultaneous eligible entries. U and Q have no levels.
    thresholds: tuple[Threshold, ...] | None


@dataclass(frozen=True, slots=True)
class TemporalEvidence:
    reconciliation: Reconciliation = field(repr=False)
    attribution_policy: int
    families: tuple[FamilyTime, ...]
    _capture_utc: tuple[pd.Timestamp, ...] = field(repr=False)

    def witnesses(self, reference: int, k: int) -> tuple[int, ...]:
        """Recover all logical observation indexes for one threshold in this result."""
        if type(reference) is not int or not 0 <= reference < len(self.families):
            raise ValueError("Unknown DOCSIS family reference")
        levels = self.families[reference].thresholds
        if levels is None or type(k) is not int or not 1 <= k <= len(levels):
            raise ValueError("Unavailable DOCSIS multiplicity threshold")
        stamp = levels[k - 1].capture_utc
        support, = self.reconciliation.families[reference].supports
        return tuple(m.observation for m in support.members
                     if len(m.ordinals) >= k and self._capture_utc[m.observation] == stamp)


def _captures(result, points, manifest, zone, capacity):
    """Bind detached point keys and coverage to the independently declared population."""
    plan = manifest.get("observations") if isinstance(manifest, Mapping) else None
    if (type(result) is not Reconciliation or not isinstance(plan, Mapping)
            or type(result.batch_id) is not str or not re.fullmatch("[0-9a-f]{64}", result.batch_id)
            or manifest.get("batch_id") != result.batch_id
            or type(plan.get("logical_records")) is not int
            or plan["logical_records"] != len(result.observations)
            or type(plan.get("policy_version")) is not int or plan["policy_version"] != OBSERVATION_POLICY
            or type(result.observation_policy) is not int or result.observation_policy != OBSERVATION_POLICY
            or type(result.occurrence_policy) is not int or result.occurrence_policy != OCCURRENCE_POLICY
            or not isinstance(zone, ZoneInfo) or not zone.key or result.timezone != zone.key
            or type(capacity) is not int or capacity < 1
            or type(result.assumed_capacity) is not int or result.assumed_capacity != capacity):
        raise ValueError("Inconsistent DOCSIS temporal context")

    stamps = [None] * len(result.observations)
    for point in points:
        if (type(point) is not Point or point.batch_id != result.batch_id
                or type(point.policy_version) is not int or point.policy_version != OBSERVATION_POLICY
                or type(point.index) is not int or not 0 <= point.index < len(stamps)
                or stamps[point.index] is not None):
            raise ValueError("Unexpected or duplicate DOCSIS observation point")
        row = result.observations[point.index]
        if (type(row) is not Coverage or type(row.observation) is not int or row.observation != point.index
                or type(row.device_known) is not bool or row.device_known is not point.device_known
                or type(row.possible_duplicate) is not bool or row.possible_duplicate is not point.possible_duplicate
                or type(row.order_ambiguous) is not bool or row.order_ambiguous is not point.order_ambiguous):
            raise ValueError("DOCSIS coverage disagrees with observation point")
        stamp = point.stamp
        if type(stamp) is not pd.Timestamp or stamp.tzinfo != timezone.utc or stamp.unit != "ns":
            raise ValueError("Expected a replay capture timestamp")
        stamps[point.index] = stamp
    if None in stamps:
        raise ValueError("Missing DOCSIS observation point")
    return tuple(stamps)


def _earlier(left, right):
    """Combine minima from disjoint populations of logical points."""
    if left is None or right.capture_utc < left.capture_utc:
        return right
    if left.capture_utc < right.capture_utc:
        return left
    return Threshold(left.capture_utc, left.witness_count + right.witness_count)


def _thresholds(support: Support, stamps):
    levels = [None] * support.maximum
    for member in support.members:
        i = len(member.ordinals) - 1
        levels[i] = _earlier(levels[i], Threshold(stamps[member.observation], 1))
    # The maximum bucket is populated. Each suffix covers all points with width >= k.
    for i in range(len(levels) - 2, -1, -1):
        levels[i] = _earlier(levels[i], levels[i + 1])
    return tuple(levels)


def _groups(family):
    yield family.unresolved
    for support in family.supports:
        if not support.members or support.signature.kind not in ("R", "F"):
            raise ValueError("Invalid DOCSIS support")
        yield support.members


def _summaries(result, stamps):
    """Check membership references and population sizes without expanding ordinal tuples."""
    remaining = []
    for row in result.observations:
        count = row.entry_count
        if row.status in ("missing", "invalid") and count is None:
            remaining.append(0)
        elif type(count) is int and count >= 0 and row.status == ("populated" if count else "empty"):
            remaining.append(count)
        else:
            raise ValueError("Inconsistent DOCSIS observation counts")

    def consume(member, known):
        if (type(member) is not Membership or type(member.observation) is not int
                or not 0 <= member.observation < len(stamps)
                or type(member.ordinals) is not tuple or not member.ordinals):
            raise ValueError("Invalid DOCSIS membership")
        i = member.observation
        row = result.observations[i]
        # 3B.1 supplies distinct sorted ordinals. Check the available range and width here.
        first, last = member.ordinals[0], member.ordinals[-1]
        width = len(member.ordinals)
        remaining[i] -= width
        if (remaining[i] < 0 or row.device_known is not known
                or type(first) is not int or type(last) is not int
                or first < 0 or last >= row.entry_count or last - first + 1 < width):
            raise ValueError("DOCSIS membership disagrees with coverage")
        return i

    for exclusion in result.exclusions:
        if exclusion.disposition not in ("D", "P"):
            raise ValueError("Invalid DOCSIS exclusion")
        consume(exclusion.member, exclusion.disposition == "P")

    last_family = [None] * len(stamps)
    totals = {"R": 0, "F": 0}
    summaries = []
    for reference, family in enumerate(result.families):
        if (type(family) is not Family or type(family.reference) is not int
                or family.reference != reference):
            raise ValueError("Unexpected DOCSIS family reference")
        earliest = None
        for members in _groups(family):
            previous = -1
            for member in members:
                i = consume(member, True)
                # Finalized supports are ordered. A point belongs to only one group per family.
                if i <= previous or last_family[i] == reference:
                    raise ValueError("Inconsistent DOCSIS family membership")
                previous = i
                last_family[i] = reference
                if earliest is None or stamps[i] < earliest:
                    earliest = stamps[i]
        if earliest is None:
            raise ValueError("Empty DOCSIS family")
        levels = None
        if family.disposition in totals:
            levels = _thresholds(family.supports[0], stamps)
            totals[family.disposition] += len(levels)
        summaries.append(FamilyTime(reference, earliest, levels))
    if (any(remaining)
            or type(result.resolved_candidates) is not int or totals["R"] != result.resolved_candidates
            or type(result.ambiguous_candidates) is not int or totals["F"] != result.ambiguous_candidates):
        raise ValueError("Inconsistent DOCSIS temporal populations")
    return tuple(summaries)


def summarize_temporal(result: Reconciliation, points: Iterable[Point], *, manifest: Mapping,
                       zone: ZoneInfo, capacity: int, policy_version: int = POLICY_VERSION) -> TemporalEvidence:
    """Use trusted finalized evidence and unchanged point metadata from one batch, in any point order."""
    if type(policy_version) is not int or policy_version != POLICY_VERSION:
        raise ValueError("Invalid DOCSIS attribution policy")
    stamps = _captures(result, points, manifest, zone, capacity)
    return TemporalEvidence(result, policy_version, _summaries(result, stamps), stamps)
