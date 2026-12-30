"""One pinned two-day rollover packet. No discovery, extraction or report generation."""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
import errno
import fcntl
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import shutil
import stat
import struct
import sys

from tests_analysis import synthetic_job_3d as job
from tests_analysis.pilot_3d import _identity, _publish, _require, check_evidence
from tests_analysis.reference_replay_3d import (
    MULTI_BYTES, MULTI_LINES, MULTI_RECORDS, _record, _streams, _unique,
)


SCHEMA = "multi-3d-2"
# From git show of each analysis/*.py at the clean public baseline.
EXPORT_REVISION = "5879b3ada6749398933e71ff3e7052e5e298cce8"
EXPORT_SHA256 = "6af704878e5f9e6c14cf836fd6d69fb500473ef78c66ac5573e36c125948de35"
FREQUENCIES = list(range(387, 496, 6))
SETTINGS = dict(zone="America/Los_Angeles", capacity=20, reference=FREQUENCIES,
                max_gap=60, source_local=True, verified_slots={})
CONTROL_BYTES = 272 * job.MIB
# SHA-256(private 32-byte nonce || verified original summary SHA-256).
# Only the accepted 2.2 export can use this exception. Keep its identity private.
REVIEWED_CONTROL = "688e1ab22ffa68f56599a7ff9d3acc5f6e7e044522b03db4699cc18e08313f60"
META = ("device", "inode", "mtime_ns", "ctime_ns")


# Never serialize exception text, values or paths. The parent independently
# recognizes complete worker messages, even though the pipe is private.
_STAGES = ("input", "reference", "inventory", "scratch", "ordinary", "integrated",
           "reconcile", "control_identity", "control", "postflight")
_DIFFERENCES = {
    "memory exhausted": "resource memory",
    "storage exhausted": "resource storage",
    "file size": "resource file_size",
    "health": "numerical integrated_health",
    "sightings": "numerical sightings",
    "population": "numerical population",
    "rolling totals": "numerical rolling_totals",
    "candidates": "numerical candidates",
    "threshold": "numerical threshold",
    "witnesses": "numerical witnesses",
    "control binding": "control binding",
    "control clean": "control provenance",
    "v1 control": "control projection_difference",
    "invalid control": "unexpected control_comparison",
    "invalid result": "unexpected result_comparison",
    "structure": "validation structure",
    "lifecycle": "validation lifecycle",
    "spool": "validation spool",
    "input identity": "validation identity",
    "input digest": "validation digest",
    "postflight": "validation identity",
    "unexpected scratch": "validation scratch",
    "decode and measurement counts": "validation call_counts",
    "ordinary resolver rechecks": "validation resolver",
    "batch": "validation batch",
    "archives": "validation inventory",
    "sources": "validation sources",
    "context": "validation context",
}
_LIMITS = {
    "free space": "resource storage", "scratch threshold": "resource scratch",
    "rss threshold": "resource memory", "wall threshold": "resource deadline",
    "late exit": "resource deadline", "missing heartbeat": "supervision heartbeat",
    "worker failed": "supervision worker_exit",
}
_WORKER_CODES = {
    f"{stage} {code}".encode(): (stage, code)
    for stage in _STAGES
    for code in (*_DIFFERENCES.values(), "numerical exact_comparison", "validation rejected",
                 "control incompatible", "unexpected exception")
}


# Fixed v1 field names only. Array positions and data-dependent map keys
# must never enter the worker frame, even when a key resembles a field.
_FIELDS = frozenset("""
schema schema_version policies requested_scope completed_scope parameters reference
provenance archives physical_inputs observations batch_id version range_supplied
inventory_range unselected_dates selected gzip_verified original_equivalence_verified
name bytes sha256 day role records ignored_tail_bytes logical_records prepared_records
capture points stamp positions sources continuity identity presentation_indexes
rf availability readings distributions table_counts tables upstream_vectors DS-SCQAM US-SCQAM
upstream_frequencies_mhz frequencies_mhz frequency_mhz channel_type freq pwr snr
power_min power_median power_max power_std power_range snr_min snr_median snr_max
snr_std valid_power_count valid_snr_count channel_rows duplicate_rows states slots
docsis snapshots sightings statuses by_type parsing status event_type event_utc
capture_utc oldest_event_utc newest_event_utc newest_age_seconds span_seconds
since_previous_change_seconds separation_seconds within_capture_span cm_status_code docsis_channel_id profile_id severity
global_intervals source_intervals pair_overlap eligible candidates suppressed
eligible_seconds eligible_share transitions upstream changes runs state
rolling_log codewords per_frequency complete totals coverage pairs channels
left right seconds valid valid_seconds interval_seconds previous_utc current_utc
received_delta correctable_delta uncorrectable_delta received_per_second
correctable_per_second uncorrectable_per_second correctable_to_received
uncorrectable_to_received value reason source source_index
""".split())
_TYPES = {dict: "object", list: "array", bool: "bool", int: "int", float: "float",
          str: "string", type(None): "null"}
_COUNTS = ("missing", "extra", "length", "type", "value", "nonfinite", "float_bits")
_KINDS = set(_COUNTS)
# Numeric leaves of v1, including arrays of upstream powers. Unrecognized
# paths share a single bucket. Never allocate a bucket from input text.
_METRICS = frozenset("""
power_min power_median power_max power_std power_range snr_min snr_median snr_max snr_std
pwr snr upstream_vectors upstream_frequencies_mhz state span_seconds newest_age_seconds
since_previous_change_seconds separation_seconds interval_seconds eligible
""".split())


def _rank(value):
    # Monotone binary64 rank across zero. Both zeros occupy the same rank.
    bits = struct.unpack(">Q", struct.pack(">d", value))[0]
    return -(bits - (1 << 63)) if bits >> 63 else bits


def _magnitude(value):
    return format(value, ".5e") if value else "0"


def _projection_detail(prior, current, same):
    """One failure-only JSON walk. Keep the first safe path and bounded aggregates."""
    absent = object()
    first = None
    counts = dict.fromkeys(_COUNTS, 0)
    rows = {}

    def tag(value):
        return "absent" if value is absent else _TYPES.get(type(value), "other")

    def record(kind, a, b, path):
        nonlocal first
        counts[kind] += 1
        if first is not None and kind != "float_bits":
            return
        safe = []
        for key in path:
            if (key not in _FIELDS and key != "[]") or (safe and safe[-1] == "by_type"):
                safe.append("*")
                break
            safe.append(key)
        if first is None:
            display = safe if len(".".join(safe)) <= 64 else [safe[0], "*", safe[-1]]
            first = f"P {kind} {tag(a)} {tag(b)} {'.'.join(display) or '*'}"
        if kind != "float_bits":
            return
        leaf = next((k for k in reversed(safe) if k != "[]"), "*")
        field = leaf if leaf in _METRICS else "other"
        # Count, undefined relative errors, signed zeros, max absolute,
        # max relative to the prior, max representable steps.
        row = rows.setdefault(field, [0, 0, 0, Decimal(0), Decimal(0), 0])
        row[0] += 1
        # Subtract in decimal to avoid overflow for opposite binary64 extremes.
        old = Decimal.from_float(a)
        delta = abs(old - Decimal.from_float(b))
        row[3] = max(row[3], delta)
        if old:
            row[4] = max(row[4], delta / abs(old))
        else:
            row[1] += 1
            row[2] += int(b == 0)
        row[5] = max(row[5], abs(_rank(a) - _rank(b)))

    def walk(a, b, path):
        if a is absent or b is absent:
            record("extra" if a is absent else "missing", a, b, path)
        elif type(a) is not type(b):
            record("type", a, b, path)
        elif type(a) is dict:
            for key, value in a.items():
                walk(value, b.get(key, absent), path + (key,))
            for key in b:
                if key not in a:
                    record("extra", absent, b[key], path + (key,))
        elif type(a) is list:
            if len(a) != len(b):
                record("length", a, b, path)
            child = path + ("[]",)
            for left, right in zip(a, b):
                walk(left, right, child)
            # Count each unpaired subtree once without descending into it.
            for i in range(len(b), len(a)):
                record("missing", a[i], absent, child)
            for i in range(len(a), len(b)):
                record("extra", absent, b[i], child)
        elif not same(a, b):
            if type(a) is float:
                finite = math.isfinite(a) and math.isfinite(b)
                record("float_bits" if finite else "nonfinite", a, b, path)
            else:
                record("value", a, b, path)

    walk(prior, current, ())
    if first is None:
        return None
    for row in rows.values():
        row[3] = _magnitude(row[3])
        row[4] = _magnitude(row[4]) if row[0] > row[1] else None
    frame = b"A " + job._encoded([first, list(counts.values()), rows])
    _require(len(frame) <= job.INVENTORY_BYTES)
    return frame


def _decode_projection(frame):
    # Treat even the private worker pipe as untrusted. No free text fallback.
    parts = frame.decode("ascii", errors="replace").split(" ")
    if len(parts) != 5 or len(frame) > 94:
        return None
    _, kind, prior, current, path = parts
    tags = {*_TYPES.values(), "absent", "other"}
    keys = path.split(".")
    if (kind not in _KINDS or prior not in tags or current not in tags or len(path) > 64
            or any(k not in _FIELDS and k not in ("*", "[]") for k in keys)
            or ("by_type" in keys[:-1] and keys[keys.index("by_type") + 1:] != ["*"])):
        return None
    return ("control", f"control projection_difference path={path} prior={prior} current={current} mismatch={kind}")


def _inventory(frame):
    """Validate and reconstruct a closed vocabulary before emitting any diagnostics."""
    def count(n):
        return type(n) is int and 0 <= n < 10**10

    def magnitude(x):
        return type(x) is str and re.fullmatch(r"0|[1-9]\.[0-9]{5}e[+-][0-9]{1,3}", x)

    try:
        _require(len(frame) <= job.INVENTORY_BYTES)
        first, counts, rows = json.loads(frame[2:])
        _require(job._encoded([first, counts, rows]) == frame[2:])
        _require(type(first) is str and first.startswith("P "))
        _, detail = _decode_projection(first.encode("ascii"))
        _require(type(counts) is list and len(counts) == len(_COUNTS) and all(map(count, counts)))
        totals = dict(zip(_COUNTS, counts))
        _require(totals[first.split()[1]] > 0)
        _require(type(rows) is dict and rows.keys() <= _METRICS | {"other"})
        metrics = {}
        for field, row in rows.items():
            _require(type(row) is list)
            n, undefined, zeros, absolute, relative, ulp = row
            _require(all(map(count, (n, undefined, zeros))) and n > 0 and zeros <= undefined <= n)
            _require(magnitude(absolute) and (relative is None if undefined == n else magnitude(relative)))
            _require(type(ulp) is int and 0 <= ulp < 2**64)
            metrics[field] = dict(count=n, zero_prior=undefined, signed_zero=zeros,
                                  max_abs=absolute, max_rel=relative, max_ulp=ulp)
        _require(sum(m["count"] for m in metrics.values()) == totals["float_bits"])
        inventory = dict(total=sum(counts), counts=totals, finite=metrics)
        return "control", detail + " inventory=" + job._encoded(inventory).decode("ascii")
    except (ValueError, TypeError, KeyError, RecursionError, job.Incomplete):
        return "supervisor", "supervision protocol"


def _diagnostic(stage, exc, mismatch=()):
    if isinstance(exc, job.WorkerFailure):
        frame = exc.args[0]
        if frame.startswith(b"A "):
            return _inventory(frame)
        if frame.startswith(b"P "):
            return _decode_projection(frame) or ("supervisor", "supervision protocol")
        return _WORKER_CODES.get(frame, ("supervisor", "supervision protocol"))
    if isinstance(exc, MemoryError) or (isinstance(exc, OSError) and exc.errno == errno.ENOMEM):
        return stage, "resource memory"
    if isinstance(exc, OSError) and exc.errno in (errno.ENOSPC, errno.EDQUOT, errno.EFBIG):
        return stage, "resource file_size" if exc.errno == errno.EFBIG else "resource storage"
    label = exc.args[0] if exc.args and type(exc.args[0]) is str else None
    if isinstance(exc, mismatch):
        return stage, _DIFFERENCES.get(label, "numerical exact_comparison")
    if isinstance(exc, job.Incomplete):
        if label in _LIMITS:
            return "supervisor", _LIMITS[label]
        if label == "control rejected":
            return "control", "control incompatible"
        return stage, "validation rejected"
    return stage, "unexpected exception"


@dataclass(frozen=True)
class MultiLimits:
    wall_ms: int = 2_640_000
    rss: int = 2560 * job.MIB
    scratch: int = 384 * job.MIB
    floor: int = 64 * job.MIB
    spool_reserve: int = MULTI_BYTES

    def admit(self, parent):
        _require(self == LIMITS)
        if shutil.disk_usage(parent).free < self.scratch + self.floor:
            raise job.Incomplete("free space")


LIMITS = MultiLimits()


def _hex(value, length=64):
    _require(type(value) is str and re.fullmatch("[0-9a-f]{%d}" % length, value))


def _check_review(ctl):
    _hex(ctl["review_nonce"])
    _hex(ctl["sha256"])
    _require(sha256(bytes.fromhex(ctl["review_nonce"] + ctl["sha256"])).hexdigest() == REVIEWED_CONTROL)


def _plan(path):
    _require(path.is_absolute() and path.resolve(strict=True) == path)
    raw = job._private_bytes(path)
    p = json.loads(raw)
    _require(job._encoded(p) == raw and set(p) == {
        "packet", "files", "logical", "control", "settings", "revision", "analysis_sha256"})
    _hex(p["revision"], 40)
    _require(p["analysis_sha256"] == EXPORT_SHA256)
    _require(job._encoded(p["settings"]) == job._encoded(SETTINGS))
    packet = p["packet"]
    _require(set(packet) == {*META, "bytes"})
    _require(all(type(x) is int and x >= 0 for x in packet.values()))
    files, logical, ctl = p["files"], p["logical"], p["control"]
    _require(type(files) is list and len(files) == 3 and type(logical) is list and len(logical) == 2)
    keys = {"bytes", "sha256", "run_id", "revision", "physical"}
    _require(set(ctl) in (keys, keys | {"review_nonce"}))
    if "review_nonce" in ctl:
        _check_review(ctl)
    _hex(ctl["run_id"], 32)
    _hex(ctl["revision"], 40)
    _require(len(ctl["physical"]) == 3 and all(
        type(row) is list and len(row) == 4 and all(type(x) is int and x >= 0 for x in row)
        for row in ctl["physical"]))
    for item in [*files, *logical, ctl]:
        _hex(item["sha256"])
        _require(type(item["bytes"]) is int and item["bytes"] > 0)
    _require(all(set(f) == {"name", "bytes", "sha256"} for f in files))
    for item in logical:
        _require(set(item) == {"day", "bytes", "sha256", "records", "tail"})
        _require(date.fromisoformat(item["day"]).isoformat() == item["day"])
        _require(type(item["records"]) is int and item["records"] > 0)
        _require(type(item["tail"]) is int and 0 <= item["tail"] <= 4*job.MIB)
    first, second = logical
    _require(date.fromisoformat(first["day"]) + timedelta(days=1) == date.fromisoformat(second["day"]))
    a, b = ["inform-" + x["day"] + ".jsonl" for x in logical]
    _require([x["name"] for x in files] == [a + ".gz", a, b] and first["tail"] == 0)
    for f, item in zip(files[1:], logical):
        _require((f["bytes"], f["sha256"]) == (item["bytes"], item["sha256"]))
    physical = sum(f["bytes"] for f in files)
    _require(physical <= MULTI_BYTES and ctl["bytes"] <= CONTROL_BYTES)
    _require(packet["bytes"] == physical + ctl["bytes"])
    _require(sum(x["records"] for x in logical) <= MULTI_RECORDS)
    return p


def _inspect(p):
    t = os.fstat(0)
    _require(stat.S_ISREG(t.st_mode) and t.st_nlink == 1 and stat.S_IMODE(t.st_mode) == 0o400)
    _require(t.st_uid in (0, os.geteuid()) and _identity(t) == p["packet"])
    _require(fcntl.fcntl(0, fcntl.F_GETFL) & os.O_ACCMODE == os.O_RDONLY)


def _section(item, offset, *, load):
    digest = sha256()
    buf = bytearray()
    left = item["bytes"]
    while left:
        block = os.pread(0, min(left, job.MIB), offset)
        _require(block)
        digest.update(block)
        if load:
            buf.extend(block)
        left -= len(block)
        offset += len(block)
    _require(digest.hexdigest() == item["sha256"])
    return bytes(buf)


def _inputs(p, *, load):
    _inspect(p)
    offset = 0
    files = {}
    for item in p["files"]:
        files[item["name"]] = _section(item, offset, load=load)
        offset += item["bytes"]
    _section(p["control"], offset, load=False)
    _inspect(p)
    return files


def _reject(_):
    raise job.Incomplete("invalid control")


def _control(p):
    try:
        return _read_control(p)
    except (job.Incomplete, ValueError, KeyError, TypeError):
        pass
    raise job.Incomplete("control rejected")


def _read_control(p):
    ctl = p["control"]
    raw = _section(ctl, p["packet"]["bytes"] - ctl["bytes"], load=True)
    prior = json.loads(raw, object_pairs_hook=_unique, parse_constant=_reject)
    # Recheck at the consumption boundary even for in-memory callers.
    if "review_nonce" in ctl:
        _check_review(ctl)
    _require(prior["provenance"]["analysis_worktree_dirty"] is ("review_nonce" in ctl))
    provenance = prior["provenance"]
    binding = (ctl["run_id"], ctl["revision"], tuple(map(tuple, ctl["physical"])))
    _require(prior["schema"] == "uci-monitor.batch-health" and type(prior["schema_version"]) is int
             and prior["schema_version"] == 1)
    params = dict(event_timezone=SETTINGS["zone"], max_gap_seconds="60", log_capacity=20,
                  transition_gap_seconds=60, verified_slots={}, slot_evidence={},
                  reference=list(map(str, FREQUENCIES)))
    _require(job._encoded(prior["parameters"]) == job._encoded(params))
    _require(provenance["range_supplied"] is True)
    _require(provenance["inventory_range"] == [x["day"] for x in p["logical"]])
    _require(prior["requested_scope"] == prior["completed_scope"] ==
             dict(observations=True, global_intervals=True, source_local=True, source_indexes=[0, 1]))
    for archive, item in zip(provenance["archives"], p["logical"], strict=True):
        _require(archive["role"] == "base" and archive["ignored_tail_bytes"] == item["tail"])
        _require(all(archive[k] == item[k] for k in ("day", "bytes", "sha256", "records")))
    rows = [f for a in provenance["archives"] for f in a["physical_inputs"]]
    actual = (prior["run_id"], provenance["git_revision"], [[r[k] for k in META] for r in rows])
    _require(job._encoded(actual) == job._encoded(binding))
    _require([{k: r[k] for k in ("name", "bytes", "sha256")} for r in rows] == p["files"])
    return prior, binding


def _preflight(p):
    files = _inputs(p, load=True)
    total = 0
    for (day, role, data, copies), item in zip(_streams(files, MULTI_BYTES), p["logical"], strict=True):
        _require(str(day) == item["day"] and role == "base" and len(data) == item["bytes"])
        _require(sha256(data).hexdigest() == item["sha256"])
        offset = 0
        for _ in range(item["records"]):
            end = data.find(b"\n", offset, offset + 4*job.MIB)
            _require(end >= 0)
            log = _record(data[offset:end], day).document.get("ev_log_docsis")
            if isinstance(log, str):
                _require(len(log.encode()) <= 128*1024)
                count = sum(bool(x.strip()) for x in log.splitlines())
                total += count
                _require(count <= 128 and total <= MULTI_LINES)
            offset = end + 1
        _require(len(data) - offset == item["tail"] and b"\n" not in data[offset:])
    _control(p)
    _inspect(p)


def _execution(p):
    e = job._execution()
    _require(sha256(job._encoded(e["analysis"])).hexdigest() == p["analysis_sha256"])
    for name in ("pilot_3d", "multi_3d"):
        e["tools"][name] = sha256(Path(__file__).with_name(name + ".py").read_bytes()).hexdigest()
    e.update(plan_sha256=sha256(job._encoded(p)).hexdigest(), settings=SETTINGS, revision=p["revision"])
    e["reviewed_dirty_control"] = "review_nonce" in p["control"]
    return e


class Comparison:
    def __init__(self, p):
        self.stage = "input"
        self.plan = p
        self.options = dict(SETTINGS, expected_range=tuple(date.fromisoformat(x["day"]) for x in p["logical"]))

    def check_inventory(self, ref):
        for a, expected in zip(ref["inventory"], self.plan["logical"], strict=True):
            _require((a["day"], a["bytes"], a["sha256"], a["records"], a["ignored_tail_bytes"]) ==
                     tuple(expected[k] for k in ("day", "bytes", "sha256", "records", "tail")))

    def check_control(self, health, original):
        from tests_analysis.verify_3d import compare_control

        prov = health["provenance"]
        rows = [f for a in prov["archives"] for f in a["physical_inputs"]]
        copies = dict(zip(reversed([f["name"] for f in self.plan["files"]]), original, strict=True))
        for row in rows:
            _require(tuple(row[k] for k in (*META, "sha256")) == copies[row["name"]])
        # A read-only guest export has no .git. Authenticate the entire
        # analysis inventory against the independently pinned clean checkout.
        _execution(self.plan)
        if prov["git_revision"] is None and prov["analysis_worktree_dirty"] is None:
            _require(self.plan["revision"] == EXPORT_REVISION)
            prov = dict(prov, git_revision=EXPORT_REVISION, analysis_worktree_dirty=False)
        _require(prov["git_revision"] == self.plan["revision"] and prov["analysis_worktree_dirty"] is False)
        self.stage = "control"
        self.control_rounding = compare_control(
            dict(health, provenance=prov), None, None, {}, frozen_plan=self.plan)


def _measure(p):
    from tests_analysis.verify_3d import Mismatch, _compare_bytes

    comparison = Comparison(p)
    try:
        ref, _, _, metrics = _compare_bytes(_inputs(p, load=True), zone=SETTINGS["zone"],
                                           capacity=20, multi=comparison)
        metrics["control_rounding"] = comparison.control_rounding
        return job._encoded(p), ref, metrics
    except Exception as exc:
        if isinstance(exc, Mismatch) and exc.projection_detail is not None:
            frame = exc.projection_detail
        else:
            stage, code = _diagnostic(comparison.stage, exc, Mismatch)
            frame = f"{stage} {code}".encode()
    raise job.WorkerFailure(frame)


def _validate(metrics, p):
    _require(type(metrics) is dict)
    metrics = metrics.copy()
    counts = metrics.pop("control_rounding", None)
    _require(type(counts) is dict and set(counts) == {"power_std", "snr_std"})
    _require(all(type(n) is int and 0 <= n < 2**63 for n in counts.values()))
    _require("review_nonce" in p["control"] or not any(counts.values()))
    job._validate_shape(metrics, sha256(job._encoded(p)).hexdigest(), phases=5)
    points, sightings, families, candidates, work = metrics["population"]
    records = sum(x["records"] for x in p["logical"])
    _require(1 <= points <= records and families <= sightings <= MULTI_LINES)
    _require(candidates <= sightings and work <= 20_000_000)
    _require(metrics["spool"] == sum(x["bytes"] for x in p["logical"]))
    _require(metrics["calls"][0] == records and metrics["calls"][3] == points)


def _run(path, p):
    def identity():
        _require(_plan(path) == p)
        _inputs(p, load=False)
        return _execution(p)

    def validate(metrics):
        _validate(metrics, p)

    def supervise(root, limits):
        copy = root / "plan"
        job._write(copy, job._encoded(p))
        return job._supervised(root, limits, pilot_plan=copy, validate=validate, multi=True)

    return _publish(LIMITS, SCHEMA, identity, supervise, validate, limit_type=MultiLimits)


def main(args):
    os.umask(0o077)
    stage = "plan"
    try:
        mode, filename, *extra = args
        path = Path(filename)
        p = _plan(path)
        if mode == "_worker" and not extra:
            _require(stat.S_ISFIFO(os.fstat(1).st_mode))
            job._worker(lambda: _measure(p), file_limit=MULTI_BYTES)
            return 0
        pin, *rest = extra
        _require(_execution(p)["plan_sha256"] == pin)
        if mode == "check":
            stage = "evidence"
            packet, receipt = map(Path, rest)
            value = job._private_bytes(receipt)
            _require(re.fullmatch(rb"[0-9a-f]{64}\n", value))
            check_evidence(job._private_bytes(packet), value[:-1].decode(), p, schema=SCHEMA, validate=_validate)
        elif mode == "preflight" and not rest:
            stage = "preflight"
            LIMITS.admit(path.parent)
            _preflight(p)
        elif mode == "run" and not rest:
            _require(not os.isatty(1) and not os.isatty(2))
            stage = "supervisor"
            packet, digest = _run(path, p)
            stage = "publication"
            _require(sys.stdout.buffer.write(packet) == len(packet))
            sys.stdout.buffer.flush()
            print(digest, file=sys.stderr, flush=True)
        else:
            return 2
    except Exception as exc:
        stage, code = _diagnostic(stage, exc)
        category, reason = code.split(" ", 1)
        print(f"Multi-archive incomplete stage={stage} category={category} reason={reason}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
