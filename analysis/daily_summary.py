"""Private daily projection of one verified batch. No file or publication side effects."""

from collections import Counter, defaultdict
from decimal import Decimal
import json
from zoneinfo import ZoneInfo

import pandas as pd

from .batch_health import Candidate, Point
from .batch_intervals import CounterTotals
from .batch_summary import encode
from .codeword_errors import DELTAS
from .occurrence_summary import project_occurrences
from .rf_statistics import summarize_channels


def _radio(rows, samples):
    if not rows:
        return []
    frame = pd.DataFrame(rows)
    for column in ("pwr", "snr"):
        frame[column] = frame[column].astype(float)
    stats = summarize_channels(frame, samples, include_measurement_counts=True).reset_index()
    stats = stats.drop(columns="availability_pct")
    stats["duplicate_rows"] = stats.channel_rows - stats.observations
    return stats.astype(object).where(stats.notna(), None).to_dict("records")


def _intervals(rows, max_gap):
    totals = CounterTotals()
    rejected = Counter()
    suppressed = Counter()
    gaps = []
    eligible = 0
    for pair, measurement in rows:
        if not pair.eligible:
            suppressed.update(pair.reasons)
            continue
        eligible += 1
        if pair.seconds > max_gap:
            gaps.append(dict(start=pair.left.stamp, end=pair.right.stamp, seconds=pair.seconds))
        complete = measurement["complete"]
        if complete is None:
            rejected[measurement["pair_error"] or measurement["status"]] += 1
        else:
            totals.add(pair, tuple(complete[k] for k in DELTAS))
    return dict(codewords=totals.result(len(rows), eligible), rejected=dict(rejected),
                suppression_reasons=dict(suppressed), long_separations=gaps)


def daily_summary(health, evidence):
    """Pass the unchanged pair from analyze_batch_with_occurrences. Use global pairs only."""
    return project_daily(health, project_occurrences(health, evidence))


def project_daily(health, projection):
    """Share the already finalized occurrence projection with the batch report."""
    zone = ZoneInfo(projection["timezone"])
    obs = health["observations"]
    radio = obs["rf"]
    domain = health["global_intervals"]
    settings = health["parameters"]
    dates = [point.stamp.tz_convert(zone).date().isoformat() for point in obs["points"]]
    readings = defaultdict(list)
    for row in radio["readings"]:
        readings[dates[row["snapshot"]]].append(row)

    # Preserve acquisition adjacency. Never manufacture a pair by filtering points first.
    by_day = defaultdict(list)
    measurements = iter(domain["codewords"]["pairs"])
    for pair in domain["pairs"]:
        left, right = pair.left.index, pair.right.index
        measurement = None
        if pair.eligible:
            measurement = next(measurements, None)
            if measurement is None or (measurement["left"], measurement["right"]) != (left, right):
                raise ValueError("Daily codeword pair mismatch")
        by_day[dates[left] if dates[left] == dates[right] else None].append((pair, measurement))
    if next(measurements, None) is not None:
        raise ValueError("Extra daily codeword measurement")

    coverage = projection["observation_days"]
    events = projection["resolved_days"]
    days = {}
    for day in sorted(coverage.keys() | events.keys()):
        observed = coverage.get(day)
        days[day] = dict(
            coverage=observed, resolved=events.get(day, dict(total=0, by_type={})),
            rf=_radio(readings[day], observed["points"]) if observed else None,
            intervals=_intervals(by_day[day], settings["max_gap_seconds"]) if observed else None)
    boundary = _intervals(by_day[None], settings["max_gap_seconds"])
    parts = [d["intervals"] for d in days.values() if d["intervals"] is not None] + [boundary]
    whole = domain["codewords"]["complete"]
    if (sum(d["resolved"]["total"] for d in days.values()) != projection["resolved"]
            or sum(len(p["long_separations"]) for p in parts) != len(domain["long_separations"])
            or any(sum(p["codewords"]["coverage"][key] for p in parts) != whole["coverage"][key]
                   for key in ("candidates", "eligible", "valid"))
            or sum(p["codewords"]["valid_seconds"] for p in parts) != whole["valid_seconds"]
            or any(sum(p["codewords"]["totals"][key] for p in parts if p["codewords"]["totals"])
                   != (whole["totals"][key] if whole["totals"] else 0) for key in DELTAS)):
        raise ValueError("Daily accounting mismatch")

    return encode(dict(batch_id=health["provenance"]["batch_id"], timezone=zone.key,
                       max_gap_seconds=settings["max_gap_seconds"], log_capacity=settings["log_capacity"],
                       reference=radio["reference"], days=days, cross_day=boundary,
                       batch_occurrences={k: v for k, v in projection.items()
                                          if k not in ("observation_days", "resolved_days")}))


def validate_daily(report):
    """Rebuild the daily partition from serialized global evidence, without archive access."""
    obs = report["observations"]
    settings = report["parameters"]
    domain = report["global_intervals"]
    radio = obs["rf"]
    points = [Point(**dict(row, stamp=pd.Timestamp(row["stamp"]).as_unit("ns")))
              for row in obs["points"]]
    pairs = []
    for i, row in enumerate(domain["pairs"]):
        if (type(row["left"]) is not int or type(row["right"]) is not int
                or (row["left"], row["right"]) != (i, i + 1)):
            raise ValueError("Invalid daily interval endpoints")
        left, right = points[i], points[i + 1]
        seconds = Decimal(right.stamp.value - left.stamp.value) / 1_000_000_000
        if row["seconds"] != str(seconds):
            raise ValueError("Invalid daily interval duration")
        pairs.append(Candidate(**dict(row, left=left, right=right, seconds=seconds)))
    if len(pairs) != max(0, len(points) - 1):
        raise ValueError("Incomplete daily intervals")

    readings = []
    for row in radio["readings"]:
        if type(row["snapshot"]) is not int or not 0 <= row["snapshot"] < len(points):
            raise ValueError("Invalid daily RF position")
        readings.append(dict(row, freq=Decimal(row["freq"])))
    cw = domain["codewords"]
    complete = dict(cw["complete"], valid_seconds=Decimal(cw["complete"]["valid_seconds"]))
    health = dict(provenance=report["provenance"],
                  observations=dict(points=points, rf=dict(radio, readings=readings)),
                  parameters=dict(settings, max_gap_seconds=Decimal(settings["max_gap_seconds"])),
                  global_intervals=dict(domain, pairs=pairs, codewords=dict(cw, complete=complete)))
    expected = project_daily(health, report["occurrences"])
    # JSON comparison distinguishes bool, integer, float and signed zero.
    if json.dumps(expected, sort_keys=True, allow_nan=False) != json.dumps(
            report["daily"], sort_keys=True, allow_nan=False):
        raise ValueError("Inconsistent daily partition")
