"""Versioned, lossless projection of detached batch computations into JSON values."""

from collections import Counter
from datetime import date
from dataclasses import fields
from decimal import Decimal
import math
import re
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from .batch_channels import Table
from .batch_health import Candidate, LOCAL_POLICY_VERSION, Point
from .observation_replay import POLICY_VERSION, Position
from .source_projection import SourceKey


SCHEMA = "uci-monitor.batch-health"
VERSION = 1
OCCURRENCE_VERSION = 2
DAILY_VERSION = 3


def _frequencies(mapping):
    """Numeric identities remain values, never rounded or coerced to object keys."""
    return [{"frequency_mhz": encode(freq), "value": encode(value)}
            for freq, value in sorted(mapping.items())]


def _channels(mapping):
    return [{"channel_type": kind, "frequency_mhz": encode(freq), "value": encode(value)}
            for (kind, freq), value in sorted(mapping.items())]


def encode(value):
    if value is None or type(value) in (bool, int, str):
        return value
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError("Nonfinite measurement")
        return str(value)
    if isinstance(value, pd.Timestamp):
        return value.tz_convert("UTC").isoformat()
    if isinstance(value, (np.integer, np.bool_, np.float32, np.float64)):
        return encode(value.item())
    if type(value) is float and math.isfinite(value):
        return value
    if isinstance(value, (set, frozenset)):
        return [encode(v) for v in sorted(value)]
    if isinstance(value, (tuple, list)):
        return [encode(v) for v in value]
    if isinstance(value, (SourceKey, Position, Point, Table, Candidate)):
        data = {f.name: getattr(value, f.name) for f in fields(value)}
        if isinstance(value, Candidate):
            # Foreign keys into observations.points, including for global_candidate.
            data.update(left=value.left.index, right=value.right.index)
        if isinstance(value, Table):
            data.update(states=_frequencies(value.states), slots=_frequencies(value.slots))
        return encode(data)
    if isinstance(value, dict) and all(type(k) is str for k in value):
        return {k: encode(v) for k, v in value.items()}
    raise TypeError("Unsupported analytical value or key")


def _intervals(domain):
    cw = domain["codewords"]
    coverage = cw["complete"]["coverage"]
    reason = None
    if not coverage["valid"]:
        if not domain["candidates"]:
            reason = "no_candidates"
        elif not domain["eligible"]:
            reason = "no_eligible_pairs"
        elif not cw["per_frequency"]:
            reason = "empty_reference"
        else:
            reason = "no_complete_comparisons"
    rows = [dict(row, channels=_frequencies(row["channels"])) for row in cw["pairs"]]
    counters = dict(cw, pairs=rows, per_frequency=_frequencies(cw["per_frequency"]),
                    unavailable_reason=reason)
    transitions = domain["transitions"]
    return dict(domain, codewords=counters,
                transitions=dict(transitions, channels=_channels(transitions["channels"])))


def summary(result, run_id, scope, evidence, *, occurrences=None, daily=None):
    observations = result["observations"]
    rf = observations["rf"]
    local = None
    if scope["source_local"]:
        local = [dict(_intervals(domain), source=source,
                      points=[p.index for p in domain["points"]])
                 for source, domain in result["source_intervals"].items()]
    extra = {} if occurrences is None else {"occurrences": occurrences}
    version = OCCURRENCE_VERSION if extra else VERSION
    if daily is not None:
        extra["daily"] = daily
        version = DAILY_VERSION
    return encode(dict(
        result, **extra, schema=SCHEMA, schema_version=version, run_id=run_id,
        requested_scope=scope, completed_scope=scope,
        policies=dict(global_continuity=POLICY_VERSION, source_local=LOCAL_POLICY_VERSION),
        parameters=dict(result["parameters"], slot_evidence=evidence),
        observations=dict(observations, rf=dict(rf, availability=_channels(rf["availability"]))),
        global_intervals=_intervals(result["global_intervals"]),
        source_intervals=local, pair_overlap=result["pair_overlap"] if local is not None else None,
    ))


def _capture_days(points, snapshots, parameters):
    """Recover local coverage from the two serialized views of each logical capture."""
    zone = ZoneInfo(parameters["event_timezone"])
    capacity = parameters["log_capacity"]
    if type(capacity) is not int or capacity < 1 or type(points) is not list or type(snapshots) is not list:
        raise ValueError("Invalid capture context")
    days = {}
    for i, (point, snapshot) in enumerate(zip(points, snapshots, strict=True)):
        raw = point["stamp"]
        if (type(point["index"]) is not int or point["index"] != i
                or type(snapshot["snapshot"]) is not int or snapshot["snapshot"] != i
                or any(type(point[k]) is not bool for k in ("order_ambiguous", "possible_duplicate", "device_known"))
                or snapshot["capture_utc"] != raw
                or not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,9})?\+00:00", raw)):
            raise ValueError("Inconsistent capture evidence")
        stamp = pd.Timestamp(raw).as_unit("ns")
        if encode(stamp) != raw:
            raise ValueError("Invalid capture timestamp")

        status, n = snapshot["status"], snapshot["entry_count"]
        if status in ("missing", "invalid"):
            if n is not None:
                raise ValueError("Unexpected log entries")
        elif (type(n) is not int or n < 0 or status != ("populated" if n else "empty")
              or snapshot["at_or_above_capacity"] is not (n >= capacity)):
            raise ValueError("Invalid log snapshot")

        day = stamp.tz_convert(zone).date().isoformat()
        if day not in days:
            days[day] = dict(points=0, missing=0, invalid=0, empty=0, populated=0,
                             at_or_above_capacity=0, order_ambiguous=0, possible_duplicate=0,
                             unknown_device=0, earliest_utc=stamp, latest_utc=stamp)
        row = days[day]
        row["points"] += 1
        row[status] += 1
        row["at_or_above_capacity"] += (n or 0) >= capacity
        row["order_ambiguous"] += point["order_ambiguous"]
        row["possible_duplicate"] += point["possible_duplicate"]
        row["unknown_device"] += not point["device_known"]
        row["earliest_utc"] = min(stamp, row["earliest_utc"])
        row["latest_utc"] = max(stamp, row["latest_utc"])
    return days


def validate_occurrences(report):
    """Check the closed v2 projection and its independent accounting partitions."""
    def require(condition):
        if not condition:
            raise ValueError("Invalid occurrence summary")

    def counts(values, keys=None):
        require(isinstance(values, dict) and (keys is None or set(values) == set(keys)))
        require(all(type(n) is int and n >= 0 for n in values.values()))
        return sum(values.values())

    data = report["occurrences"]
    obs = report["observations"]
    logs = obs["docsis"]
    require(isinstance(data, dict) and set(data) == {
        "policy_version", "occurrence_policy", "attribution_policy", "timezone", "evidence_state",
        "sightings", "excluded_sightings", "families", "candidates", "resolved", "ambiguous",
        "by_type", "ambiguous_by_type", "resolved_days", "resolved_span", "observation_days",
        "initial", "qualifications"})
    for key in ("policy_version", "occurrence_policy", "attribution_policy"):
        require(type(data[key]) is int and data[key] == 1)
    require(data["timezone"] == report["parameters"]["event_timezone"])
    counts({k: data[k] for k in ("candidates", "resolved", "ambiguous", "excluded_sightings")})
    total, r, f = data["candidates"], data["resolved"], data["ambiguous"]
    sightings = data["sightings"]
    require(counts(sightings, "DPUQRF") == logs["nonblank_lines"])
    require(data["excluded_sightings"] == sum(sightings[k] for k in "DPUQ"))
    families = data["families"]
    counts(families, "UQRF")
    require(all(families[k] <= sightings[k] for k in families))
    for k, n in (("R", r), ("F", f)):
        require(families[k] <= n <= sightings[k] and bool(families[k]) == bool(n))
    require(counts(data["resolved_span"], ("carry_in", "in_span", "after_span")) == r)
    require(counts(data["by_type"]) == total == r + f and counts(data["ambiguous_by_type"]) == f)
    types = Counter(data["ambiguous_by_type"])
    require(isinstance(data["resolved_days"], dict))
    for day, row in data["resolved_days"].items():
        require(date.fromisoformat(day).isoformat() == day and set(row) == {"total", "by_type"})
        require(type(row["total"]) is int and counts(row["by_type"]) == row["total"] > 0)
        types.update(row["by_type"])
    require(dict(types) == data["by_type"] and all(
        0 < n <= logs["by_type"].get(name, 0) for name, n in types.items()))
    q = data["qualifications"]
    counts(q, ("tied_thresholds", "multiplicity_above_one_families",
               "nonunique_assignment_families", "nonunique_minimum_families"))
    eligible = families["R"] + families["F"]
    require(q["tied_thresholds"] <= total)
    require(q["nonunique_minimum_families"] <= q["nonunique_assignment_families"] <= eligible)
    require(q["nonunique_minimum_families"] <= q["multiplicity_above_one_families"] <= min(eligible, total - eligible))
    initial = data["initial"]
    require(set(initial) == {"state", "eligible"})
    points = obs["points"]
    first = logs["snapshots"][0]["status"] if points else None
    state = ("no_points" if not points else "order_ambiguous" if points[0]["order_ambiguous"]
             else first if first in ("missing", "invalid")
             else "unknown_device" if not points[0]["device_known"] else "available")
    require(initial["state"] == state)
    if state == "available":
        require(counts(initial["eligible"], "RF") <= logs["snapshots"][0]["entry_count"])
        require(initial["eligible"]["R"] <= r and initial["eligible"]["F"] <= f)
    else:
        require(initial["eligible"] is None)
    expected = ("no_points" if not points else "no_available_logs" if not logs["valid_logs"]
                else "empty_logs_only" if not logs["nonblank_lines"]
                else "no_eligible_family" if not total else "qualified")
    require(data["evidence_state"] == expected)
    expected_days = _capture_days(points, logs["snapshots"], report["parameters"])
    require(isinstance(data["observation_days"], dict) and set(data["observation_days"]) == set(expected_days))
    require(set(logs["statuses"]) == {"missing", "invalid", "empty", "populated"})
    coverage = Counter()
    for day, expected in expected_days.items():
        row = data["observation_days"][day]
        require(isinstance(row, dict) and set(row) == set(expected) | {"missing_clock", "invalid_clock"})
        # Compare canonical UTC strings only after computing extrema at ns precision.
        require(all(row[k] == encode(v) for k, v in expected.items()))
        values = {k: v for k, v in row.items() if k not in ("earliest_utc", "latest_utc")}
        counts(values)
        # Raw device clock status is private and absent from both serialized views.
        require(values["missing_clock"] + values["invalid_clock"] <= values["points"])
        coverage.update(values)
    require(coverage["points"] == len(points) and coverage["at_or_above_capacity"] == logs["at_or_above_capacity"])
    require(all(coverage[k] == n for k, n in logs["statuses"].items()))
    require(coverage["order_ambiguous"] == obs["capture"]["ambiguous"])
    require(coverage["possible_duplicate"] == sum(p["possible_duplicate"] for p in points))
    require(coverage["unknown_device"] == sum(not p["device_known"] for p in points))
