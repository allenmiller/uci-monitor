"""Aggregate projection of a verified batch pair. No replay, rendering or publication."""

from collections import Counter, defaultdict
from zoneinfo import ZoneInfo

from .batch_health import BatchOccurrences


POLICY_VERSION = 1
_SPANS = ("carry_in", "in_span", "after_span")


def _coverage(points, result, zone):
    """Sparse local capture dates. Absence means no point, never an observed empty log."""
    days = {}
    for i, (point, row) in enumerate(zip(points, result.observations, strict=True)):
        if (point.batch_id != result.batch_id or point.index != i or row.observation != i
                or point.policy_version != result.observation_policy):
            raise ValueError("Inconsistent occurrence observation")
        stamp = point.stamp
        day = stamp.tz_convert(zone).date().isoformat()
        if day not in days:
            days[day] = dict(points=0, missing=0, invalid=0, empty=0, populated=0,
                             at_or_above_capacity=0, order_ambiguous=0, possible_duplicate=0,
                             unknown_device=0, missing_clock=0, invalid_clock=0,
                             earliest_utc=stamp, latest_utc=stamp)
        counts = days[day]
        counts["points"] += 1
        counts[row.status] += 1
        counts["at_or_above_capacity"] += (row.entry_count or 0) >= result.assumed_capacity
        counts["order_ambiguous"] += row.order_ambiguous
        counts["possible_duplicate"] += row.possible_duplicate
        counts["unknown_device"] += not row.device_known
        counts["missing_clock"] += row.clock_status == "missing"
        counts["invalid_clock"] += row.clock_status == "invalid"
        counts["earliest_utc"] = min(stamp, counts["earliest_utc"])
        counts["latest_utc"] = max(stamp, counts["latest_utc"])
    return dict(sorted(days.items()))


def _initial(rows):
    """Only a fixed first replay point can establish initial eligible membership."""
    if not rows:
        return "no_points"
    first = rows[0]
    if first.order_ambiguous:
        return "order_ambiguous"
    if first.status in ("missing", "invalid"):
        return first.status
    if not first.device_known:
        return "unknown_device"
    return "available"


def project_occurrences(health, evidence: BatchOccurrences):
    """Use the unchanged pair returned together by analyze_batch_with_occurrences."""
    result = evidence.reconciliation
    parameters = health["parameters"]
    observations = health["observations"]
    points = observations["points"]
    logs = observations["docsis"]
    if (health["provenance"]["batch_id"] != result.batch_id
            or parameters["event_timezone"] != result.timezone
            or parameters["log_capacity"] != result.assumed_capacity):
        raise ValueError("Inconsistent occurrence context")

    zone = ZoneInfo(result.timezone)
    coverage = _coverage(points, result, zone)
    start = min((day["earliest_utc"] for day in coverage.values()), default=None)
    end = max((day["latest_utc"] for day in coverage.values()), default=None)
    if (start != observations["capture"]["earliest_utc"] or end != observations["capture"]["latest_utc"]
            or any(sum(day[k] for day in coverage.values()) != n for k, n in logs["statuses"].items())
            or sum(day["at_or_above_capacity"] for day in coverage.values()) != logs["at_or_above_capacity"]
            or sum(result.sightings.values()) != logs["nonblank_lines"]):
        raise ValueError("Inconsistent occurrence coverage")

    initial_state = _initial(result.observations)
    initial = dict(R=0, F=0) if initial_state == "available" else None
    families = dict.fromkeys("UQRF", 0)
    types = {"R": Counter(), "F": Counter()}
    days = defaultdict(Counter)
    spans = dict.fromkeys(_SPANS, 0)
    tied = multiple = nonunique = nonunique_minimum = 0
    for family, time in zip(result.families, evidence.temporal.families, strict=True):
        kind = family.disposition
        families[kind] += 1
        levels = time.thresholds
        if (time.reference != family.reference
                or (None if levels is None else len(levels)) != family.candidates):
            raise ValueError("Inconsistent occurrence thresholds")
        if levels is None:
            continue
        support, = family.supports
        weight = len(levels)
        event_type = family.classification.event_type
        types[kind][event_type] += weight
        tied += sum(level.witness_count > 1 for level in levels)
        multiple += weight > 1
        nonunique += not family.unique_permissible_assignment
        nonunique_minimum += not family.unique_minimum_assignment
        # Finalized members are ordered by point index. Count simultaneous positions,
        # never levels tied at the earliest capture or the later family maximum.
        if initial is not None and support.members[0].observation == 0:
            initial[kind] += len(support.members[0].ordinals)
        if kind == "F":
            continue
        stamp = support.signature.event_utc
        day = stamp.tz_convert(zone).date().isoformat()
        days[day][event_type] += weight
        span = "carry_in" if stamp < start else "after_span" if stamp > end else "in_span"
        spans[span] += weight

    resolved, ambiguous = types["R"], types["F"]
    by_day = Counter()
    for counts in days.values():
        by_day.update(counts)
    if (by_day != resolved or sum(spans.values()) != result.resolved_candidates
            or ambiguous.total() != result.ambiguous_candidates
            or dict(resolved + ambiguous) != result.candidates_by_type):
        raise ValueError("Inconsistent occurrence totals")

    return dict(
        policy_version=POLICY_VERSION, occurrence_policy=result.occurrence_policy,
        attribution_policy=evidence.temporal.attribution_policy, timezone=result.timezone,
        evidence_state=evidence.evidence_state, sightings=dict(result.sightings),
        excluded_sightings=sum(result.sightings[k] for k in "DPUQ"), families=families,
        candidates=result.candidates, resolved=result.resolved_candidates,
        ambiguous=result.ambiguous_candidates, by_type=dict(sorted(result.candidates_by_type.items())),
        ambiguous_by_type=dict(sorted(ambiguous.items())),
        resolved_days={day: dict(total=counts.total(), by_type=dict(sorted(counts.items())))
                       for day, counts in sorted(days.items())},
        resolved_span=spans, observation_days=coverage,
        initial=dict(state=initial_state, eligible=initial),
        qualifications=dict(tied_thresholds=tied, multiplicity_above_one_families=multiple,
                            nonunique_assignment_families=nonunique,
                            nonunique_minimum_families=nonunique_minimum),
    )
