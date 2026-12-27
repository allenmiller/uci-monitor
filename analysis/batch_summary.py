"""Versioned, lossless projection of detached batch computations into JSON values."""

from dataclasses import fields
from decimal import Decimal
import math

import numpy as np
import pandas as pd

from .batch_channels import Table
from .batch_health import Candidate, LOCAL_POLICY_VERSION, Point
from .observation_replay import POLICY_VERSION, Position
from .source_projection import SourceKey


SCHEMA = "uci-monitor.batch-health"
VERSION = 1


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


def summary(result, run_id, scope, evidence):
    observations = result["observations"]
    rf = observations["rf"]
    local = None
    if scope["source_local"]:
        local = [dict(_intervals(domain), source=source,
                      points=[p.index for p in domain["points"]])
                 for source, domain in result["source_intervals"].items()]
    return encode(dict(
        result, schema=SCHEMA, schema_version=VERSION, run_id=run_id,
        requested_scope=scope, completed_scope=scope,
        policies=dict(global_continuity=POLICY_VERSION, source_local=LOCAL_POLICY_VERSION),
        parameters=dict(result["parameters"], slot_evidence=evidence),
        observations=dict(observations, rf=dict(rf, availability=_channels(rf["availability"]))),
        global_intervals=_intervals(result["global_intervals"]),
        source_intervals=local, pair_overlap=result["pair_overlap"] if local is not None else None,
    ))
