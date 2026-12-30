"""In-memory checks for synthetic 3D results. No result serialization or value diagnostics."""

from collections import Counter
from collections.abc import Mapping
from contextlib import ExitStack
from dataclasses import fields, is_dataclass
from decimal import Decimal
from hashlib import sha256
import errno
import math
import os
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from time import monotonic_ns, process_time_ns
from types import MappingProxyType
from unittest.mock import patch

import numpy as np
import pandas as pd

from analysis import batch_health, docsis_reconciliation as engine, docsis_temporal as temporal
from analysis import archive_replay, observation_replay, docsis_log_coverage, docsis_occurrences, batch_summary
from analysis.observation_replay import Position
from analysis.source_projection import SourceKey
from tests_analysis.reference_docsis_3d import reference


class Mismatch(ValueError):
    """Only fixed comparison categories are safe to report."""
    projection_detail = None


def _masked_failure(label, exc):
    # Retain only known resource conditions across the comparison privacy boundary.
    if isinstance(exc, MemoryError):
        return Mismatch("memory exhausted")
    if isinstance(exc, OSError):
        label = {errno.ENOMEM: "memory exhausted", errno.EFBIG: "file size",
                 errno.ENOSPC: "storage exhausted", errno.EDQUOT: "storage exhausted"}.get(exc.errno, label)
    return Mismatch(label)


def same(left, right):
    """Exact equality for the closed health value vocabulary, including keys and hidden fields."""
    if type(left) is not type(right):
        return False
    if left is None or left is pd.NA or left is pd.NaT:
        return left is right
    if isinstance(left, pd.Timestamp):
        return (left.unit == right.unit and left.value == right.value and left.fold == right.fold
                and type(left.tzinfo) is type(right.tzinfo) and left.tzinfo == right.tzinfo)
    if isinstance(left, Decimal):
        return left.as_tuple() == right.as_tuple()
    if type(left) is float:
        return struct.pack("!d", left) == struct.pack("!d", right)
    if isinstance(left, (np.integer, np.floating, np.bool_)):
        return left.dtype == right.dtype and left.tobytes() == right.tobytes()
    if type(left) in (bool, int, str, bytes):
        return left == right
    if is_dataclass(left) and not isinstance(left, type):
        return all(same(getattr(left, f.name), getattr(right, f.name)) for f in fields(left))
    if isinstance(left, Mapping):
        # Even tuple and dataclass keys can contain mutually equal values of different types.
        if len(left) != len(right):
            return False
        keys = {key: key for key in right}
        return all(key in keys and same(key, keys[key]) and same(value, right[key])
                   for key, value in left.items())
    if type(left) in (tuple, list):
        return len(left) == len(right) and all(same(a, b) for a, b in zip(left, right))
    if type(left) in (set, frozenset):
        return same(dict.fromkeys(left), dict.fromkeys(right))
    return False


def _check(label, expected, value):
    if not same(expected, value):
        raise Mismatch(label)


def _typed(value, kind):
    if type(value) is not kind:
        raise Mismatch("structure")
    return value


def _values(value, kind):
    return tuple(getattr(value, f.name) for f in fields(_typed(value, kind)))


def _members(items):
    return tuple(_values(m, engine.Membership) for m in _typed(items, tuple))


def _classification(value):
    if value is None:
        return None
    return {f.name: getattr(value, f.name) for f in fields(_typed(value, engine.Classification))}


def _compare_health(ref, health):
    manifest = health["provenance"]
    _check("batch", ref["batch_id"], manifest["batch_id"])
    _check("archives", ref["inventory"],
           [{k: a[k] for k in ref["inventory"][0]} for a in manifest["archives"]])
    _check("population", ref["counts"], {k: manifest["observations"][k] for k in ref["counts"]})
    obs = health["observations"]
    logs = obs["docsis"]
    _check("sightings", ref["sightings"], logs["sightings"])
    _check("line count", len(ref["sightings"]), logs["nonblank_lines"])
    _check("snapshots", len(ref["coverage"]), len(logs["snapshots"]))
    _check("points", len(ref["points"]), len(obs["points"]))
    for i, (positions, identity) in enumerate(ref["points"]):
        point = _typed(obs["points"][i], batch_health.Point)
        _, status, count, device, _, duplicate, ambiguous = ref["coverage"][i]
        sources = tuple(dict.fromkeys(p[0] for p in positions))
        _check("point", (ref["batch_id"], 1, i, ref["stamps"][i], positions, sources,
                         identity, device, duplicate, ambiguous),
               (point.batch_id, point.policy_version, point.index, point.stamp,
                tuple(_values(p, Position) for p in _typed(point.positions, tuple)), point.sources,
                point.identity, point.device_known, point.possible_duplicate, point.order_ambiguous))
        snap = logs["snapshots"][i]
        _check("snapshot", (i, point.stamp, status, count),
               (snap["snapshot"], snap["capture_utc"], snap["status"], snap["entry_count"]))
        for key, test in (("at_capacity", int.__eq__), ("above_capacity", int.__gt__),
                          ("at_or_above_capacity", int.__ge__)):
            if count is None and key in snap:
                raise Mismatch("unavailable capacity")
            if count is not None:
                _check("capacity", test(count, ref["capacity"]), snap[key])
    local = health["source_intervals"]
    _check("sources", tuple((a["day"], a["role"], a["bytes"], a["sha256"]) for a in ref["inventory"]),
           tuple(_values(key, SourceKey) for key in local))
    for (indexes, pairs), rolling, domain in zip(ref["domains"], ref["rolling"],
                                                [health["global_intervals"], *local.values()], strict=True):
        actual = tuple((p.left.index, p.right.index, p.seconds, p.continuity, p.reasons,
                        getattr(p, "interior", None)) for p in domain["pairs"])
        _check("continuity", pairs, actual)
        _check("projection", indexes, tuple(p.index for p in domain.get("points", obs["points"])))
        eligible = sum(not p[4] for p in pairs)
        reasons = Counter(r for p in pairs for r in p[4])
        _check("boundaries", (len(pairs), eligible, len(pairs) - eligible, dict(reasons)),
               (domain["candidates"], domain["eligible"], domain["suppressed"], domain["suppression_reasons"]))
        log = domain["rolling_log"]
        for expected, got in zip(rolling, log["pairs"], strict=True):
            _check("rolling pair", expected, {k: got[k] for k in expected})
        for name in ("zero_overlap_populated", "possible_saturation", "content_changed", "order_only"):
            _check("rolling totals", sum(row.get(name, False) for row in rolling), log[name])
        _check("valid comparisons", sum(row["valid"] for row in rolling), log["coverage"]["valid"])
    _check("overlap", ref["overlap"], health["pair_overlap"])


def _compare_family(index, expected, family, times, result, stamps):
    _typed(family, engine.Family)
    _typed(times, temporal.FamilyTime)
    _check("family reference", (index, index), (family.reference, times.reference))
    _check("classification", expected["classification"], _classification(family.classification))
    _check("unresolved", expected["unresolved"], _members(family.unresolved))
    _check("supports", len(expected["supports"]), len(_typed(family.supports, tuple)))
    for (signature, members, maximum), actual in zip(expected["supports"], family.supports):
        _typed(actual, engine.Support)
        _check("signature", signature, _values(actual.signature, engine.Signature))
        _check("membership", members, _members(actual.members))
        _check("support maximum", maximum, actual.maximum)
    for key in ("observed_maximum", "unresolved_maximum", "disposition", "candidates",
                "unique_permissible_assignment", "unique_minimum_assignment"):
        _check(key, expected[key], getattr(family, key))
    _check("earliest content", expected["first"], times.earliest_content_capture_utc)
    if expected["levels"] is None:
        _check("unavailable thresholds", None, times.thresholds)
        return
    _check("levels", len(expected["levels"]), len(_typed(times.thresholds, tuple)))
    for k, (when, count) in enumerate(expected["levels"], 1):
        _check("threshold", (when, count), _values(times.thresholds[k-1], temporal.Threshold))
        points = tuple(i for i, ordinals, _, _ in expected["supports"][0][1]
                       if len(ordinals) >= k and stamps[i] == when)
        _check("witnesses", points, result.witnesses(index, k))


def _compare(ref, ordinary, integrated):
    health, private = _typed(integrated, tuple)
    _check("health", ordinary, health)
    _compare_health(ref, health)
    _typed(private, batch_health.BatchOccurrences)
    result = _typed(private.temporal, temporal.TemporalEvidence)
    recon = _typed(private.reconciliation, engine.Reconciliation)
    _check("state", ref["state"], private.evidence_state)
    _check("context", (ref["batch_id"], 1, 1, 1, ref["zone"], ref["capacity"], ref["stamps"]),
           (recon.batch_id, recon.observation_policy, recon.occurrence_policy, result.attribution_policy,
            recon.timezone, recon.assumed_capacity, result._capture_utc))
    _check("coverage", ref["coverage"], [_values(c, engine.Coverage) for c in _typed(recon.observations, tuple)])
    groups = ref["groups"]
    _check("exclusions", groups["exclusions"], tuple(
        (_typed(e, engine.Exclusion).disposition, _classification(e.classification),
         _values(e.member, engine.Membership)) for e in _typed(recon.exclusions, tuple)))
    size = len(groups["families"])
    _check("families", (size, size), (len(_typed(recon.families, tuple)), len(_typed(result.families, tuple))))
    for i, expected in enumerate(groups["families"]):
        _compare_family(i, expected, recon.families[i], result.families[i], result, ref["stamps"])
    for key in ("sightings", "candidates_by_type"):
        _check(key, groups[key], dict(_typed(getattr(recon, key), MappingProxyType)))
    for key in ("resolved_candidates", "ambiguous_candidates", "candidates"):
        _check(key, groups[key], getattr(recon, key))


def verify(ref, ordinary, integrated):
    """Fail closed on malformed shapes. Do not format arbitrary underlying exceptions."""
    try:
        _compare(ref, ordinary, integrated)
        return
    except Mismatch:
        raise
    except Exception as exc:
        failure = _masked_failure("invalid result", exc)
    raise failure


def control_projection(health, slot_evidence):
    """Fixed v1 control inventory. Project ordinary health only, in memory."""
    scope = dict(observations=True, global_intervals=True, source_local=True,
                 source_indexes=list(range(len(health["source_intervals"]))))
    return batch_summary.summary(health, "0"*32, scope, slot_evidence)


def _historical_rf_check(prior, current):
    """Check only the authenticated 2.2 projection. Never alter either operand."""
    label = "v1 control"
    # At each fixed level, compare every sibling exactly before descending.
    for key in ("observations", "rf", "distributions"):
        if type(prior) is not dict or type(current) is not dict:
            raise Mismatch(label)
        old, new = prior.copy(), current.copy()
        if key not in old or key not in new:
            raise Mismatch(label)
        prior, current = old.pop(key), new.pop(key)
        _check(label, old, new)
    if type(prior) is not list or type(current) is not list or len(prior) != len(current):
        raise Mismatch(label)
    counts = {"power_std": 0, "snr_std": 0}
    for left, right in zip(prior, current):
        if type(left) is not dict or type(right) is not dict:
            raise Mismatch(label)
        old, new = left.copy(), right.copy()
        for field in counts:
            if field not in old or field not in new:
                raise Mismatch(label)
            a, b = old.pop(field), new.pop(field)
            if same(a, b):
                continue
            # Both signs of zero, nonfinite values and non-floats stay bit/type exact.
            if not (type(a) is type(b) is float and math.isfinite(a) and math.isfinite(b)
                    and a > 0 and b > 0 and math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-12)):
                raise Mismatch(label)
            counts[field] += 1
        _check(label, old, new)
    return counts


def compare_control(health, prior, binding, slot_evidence, *, frozen_plan=None):
    """Check a separately authenticated control. The binding must be fixed before comparison."""
    reviewed = False
    if frozen_plan is not None:
        # Load the authenticated bytes here. Never accept a caller-supplied
        # replacement summary alongside an approved historical binding.
        from tests_analysis.multi_3d import _control
        if prior is not None or binding is not None:
            raise Mismatch("conflicting control")
        prior, binding = _control(frozen_plan)
        reviewed = "review_nonce" in frozen_plan["control"]
    current = control_projection(health, slot_evidence)
    try:
        previous = _typed(prior, dict)
        provenance = previous["provenance"]
        _check("control binding", binding, (previous["run_id"], provenance["git_revision"],
               tuple((p["device"], p["inode"], p["mtime_ns"], p["ctime_ns"])
                     for a in provenance["archives"] for p in a["physical_inputs"])))
        _check("control clean", (reviewed, False),
               (provenance["analysis_worktree_dirty"], current["provenance"]["analysis_worktree_dirty"]))
        # Only the detached comparison projection takes the prior value.
        current["provenance"]["analysis_worktree_dirty"] = reviewed
        # Replace only pre-bound run metadata in the detached projection.
        current["run_id"] = previous["run_id"]
        current["provenance"]["git_revision"] = provenance["git_revision"]
        for old, new in zip(provenance["archives"], current["provenance"]["archives"], strict=True):
            for a, b in zip(old["physical_inputs"], new["physical_inputs"], strict=True):
                for key in ("device", "inode", "mtime_ns", "ctime_ns"):
                    b[key] = a[key]
        if reviewed:
            return _historical_rf_check(previous, current)
        _check("v1 control", previous, current)
        return {"power_std": 0, "snr_std": 0}
    except Mismatch as exc:
        if frozen_plan is not None and exc.args == ("v1 control",):
            # Explain only an already rejected comparison. Never alter its verdict.
            from tests_analysis.multi_3d import _projection_detail
            exc.projection_detail = _projection_detail(previous, current, same)
        raise
    except Exception as exc:
        failure = _masked_failure("invalid control", exc)
    raise failure


def _instrumented(paths, options, integrated, ref):
    """Count calls without retaining mock arguments, documents or comparison keys."""
    calls = Counter()
    spools = []
    samples = []
    original_verify = archive_replay.ReplaySnapshot.verify

    def inspect(snapshot):
        original_verify(snapshot)
        stat = os.fstat(snapshot._spool.fileno())
        samples.append((stat.st_size, stat.st_blocks * 512))

    def count(operation, label):
        def wrapped(*args, **kwargs):
            calls[label] += 1
            value = operation(*args, **kwargs)
            if label == "spools":
                spools.append(value)
            return value
        return wrapped

    run = batch_health.analyze_batch_with_occurrences if integrated else batch_health.analyze_batch
    with ExitStack() as stack:
        for module, name, label in (
            (batch_health, "prepare_archives", "preparations"), (archive_replay, "TemporaryFile", "spools"),
            (batch_health, "reconcile", "plans"), (batch_health, "BatchView", "views"),
            (archive_replay, "parse_record", "validation"), (observation_replay, "parse_record", "replay"),
            (observation_replay.Observation, "envelope", "documents"),
            (docsis_log_coverage, "measure", "measurements"), (docsis_log_coverage, "resolve_timestamp", "resolutions"),
            (docsis_occurrences, "_measure_snapshot", "snapshots"), (engine, "reconcile_snapshots", "engines"),
            (engine, "resolve_timestamp", "rechecks"), (temporal, "summarize_temporal", "summaries"),
        ):
            obj = getattr(module, name)
            wrapper = property(count(obj.fget, label)) if isinstance(obj, property) else count(obj, label)
            stack.enter_context(patch.object(module, name, wrapper))
        stack.enter_context(patch.object(archive_replay.ReplaySnapshot, "verify", inspect))
        result = run(paths, **options)
    n = len(ref["points"])
    _check("lifecycle", (1, 1, 1, 1, n, n * integrated, int(integrated), int(integrated)),
           tuple(calls[k] for k in ("preparations", "spools", "plans", "views", "measurements",
                                     "snapshots", "engines", "summaries")))
    size = sum(item["bytes"] for item in ref["inventory"])
    _check("spool", ([size, size], True), ([s for s, _ in samples], spools[0].closed))
    labels = ("validation", "replay", "documents", "measurements", "resolutions")
    return result, (tuple(calls[k] for k in labels), calls["rechecks"], size, max(b for _, b in samples))


def _identity(path, original):
    stat = path.lstat()
    if path.is_symlink() or not path.is_file() or stat.st_nlink != 1 or stat.st_size != len(original):
        raise Mismatch("input identity")
    with path.open("rb") as stream:
        data = stream.read(len(original)+1)
    if data != original:
        raise Mismatch("input digest")
    return stat.st_dev, stat.st_ino, stat.st_mtime_ns, stat.st_ctime_ns, sha256(data).hexdigest()


def compare_synthetic(files, *, zone="UTC", capacity=20):
    """Synthetic entry point. Never open an external input here."""
    return _compare_bytes(files, zone=zone, capacity=capacity)


def _compare_bytes(files, *, zone, capacity, multi=None):
    """Run the accepted comparison on bounded byte fixtures or an admitted frozen selection."""
    timings = []

    def phase(operation, *args, **kwargs):
        start, cpu = monotonic_ns(), process_time_ns()
        value = operation(*args, **kwargs)
        timings.extend((monotonic_ns() - start, process_time_ns() - cpu))
        return value

    files = dict(files)
    if multi:
        multi.stage = "reference"
    ref = phase(reference, files, zone=zone, capacity=capacity, **({"multi": True} if multi else {}))
    if multi:
        multi.stage = "inventory"
        multi.check_inventory(ref)
        multi.stage = "scratch"
    with TemporaryDirectory() as directory:
        root = Path(directory)
        paths = [root / name for name in reversed(files)]
        for path in paths:
            with path.open("xb") as stream:
                stream.write(files[path.name])
            path.chmod(0o400)
        original = [_identity(p, files[p.name]) for p in paths]
        options = dict(zone=zone, capacity=capacity, temp_dir=root, source_local=True, reference=[387])
        if multi:
            options.update(multi.options)
            multi.stage = "ordinary"
        health, ordinary = phase(_instrumented, paths, options, False, ref)
        if multi:
            multi.stage = "integrated"
        pair, integrated = phase(_instrumented, paths, options, True, ref)
        if multi:
            multi.stage = "reconcile"
        _check("decode and measurement counts", ordinary[0], integrated[0])
        _check("ordinary resolver rechecks", 0, ordinary[1])
        phase(verify, ref, health, pair)
        if multi:
            # The detached integrated result is no longer needed during projection.
            pair = None
            multi.stage = "control_identity"
            phase(multi.check_control, health, original)
            multi.stage = "postflight"
        _check("postflight", original, [_identity(p, files[p.name]) for p in paths])
        if set(root.iterdir()) != set(paths):
            raise Mismatch("unexpected scratch")
    return ref, health, pair, dict(timings=timings, calls=list(ordinary[0]), rechecks=integrated[1],
                                  spool=ordinary[2], allocated=[ordinary[3], integrated[3]])
