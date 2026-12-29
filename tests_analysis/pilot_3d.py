"""One approved, frozen 128-line plain prefix. Never discover or freeze archives."""

from datetime import date
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
import sys
from tempfile import TemporaryDirectory

from tests_analysis import synthetic_job_3d as job


SCHEMA = "pilot-3d-1"
MAX_BYTES = 8 * job.MIB
RECORDS = 128
# Retain the qualified inner monitor's stricter limits inside the systemd unit.
LIMITS = job.Limits()


def _require(ok):
    if not ok:
        raise job.Incomplete("pilot check failed")


def _identity(info):
    return dict(device=info.st_dev, inode=info.st_ino, bytes=info.st_size,
                mtime_ns=info.st_mtime_ns, ctime_ns=info.st_ctime_ns)


def _plan(path):
    # Only a separately approved, private manifest. Never derive expectations
    # from the candidate at execution time.
    _require(path.is_absolute() and path.resolve(strict=True) == path)
    raw = job._private_bytes(path)
    plan = json.loads(raw)
    _require(type(plan) is dict and job._encoded(plan) == raw)
    numbers = {"device", "inode", "bytes", "mtime_ns", "ctime_ns", "capacity", "start", "records"}
    _require(plan.keys() == numbers | {"parent_sha256", "sha256", "name", "zone"})
    _require(all(type(plan[k]) is int and plan[k] >= 0 for k in numbers))
    _require(plan["start"] == 0 and plan["records"] == RECORDS and 0 < plan["bytes"] <= MAX_BYTES)
    _require(0 < plan["capacity"] <= 128 and plan["zone"] in ("UTC", "America/Los_Angeles"))
    for k in ("parent_sha256", "sha256"):
        _require(re.fullmatch("[0-9a-f]{64}", plan[k]))
    _require(re.fullmatch(r"inform-[0-9]{4}-[0-9]{2}-[0-9]{2}\.jsonl", plan["name"]))
    date.fromisoformat(plan["name"][7:-6])
    return plan


def _read(plan, fd=0):
    """The operator opens a private regular file, never a stream or a writable FD."""
    info = os.fstat(fd)
    _require(0 < info.st_size <= MAX_BYTES)
    _require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and stat.S_IMODE(info.st_mode) == 0o400)
    _require(fcntl.fcntl(fd, fcntl.F_GETFL) & os.O_ACCMODE == os.O_RDONLY)
    _require(info.st_uid in (0, os.geteuid()))
    _require(all(plan[k] == v for k, v in _identity(info).items()))
    raw = os.pread(fd, plan["bytes"] + 1, 0)
    _require(_identity(os.fstat(fd)) == _identity(info))
    _require(len(raw) == plan["bytes"] and sha256(raw).hexdigest() == plan["sha256"])
    _require(raw.endswith(b"\n") and raw.count(b"\n") == RECORDS)
    _require(all(line.strip() and len(line) + 1 <= 4 * job.MIB for line in raw[:-1].split(b"\n")))
    return raw


def _preflight(plan):
    # Structural checks only. No production calls, reconciliation or outcome selection.
    from tests_analysis.reference_replay_3d import _record

    day = date.fromisoformat(plan["name"][7:-6])
    total = 0
    for line in _read(plan)[:-1].split(b"\n"):
        log = _record(line, day).document.get("ev_log_docsis")
        if isinstance(log, str):
            _require(len(log.encode()) <= 128 * 1024)
            count = sum(bool(item.strip()) for item in log.splitlines())
            total += count
            _require(count <= 128 and total <= 8192)


def _measure(plan):
    from tests_analysis.verify_3d import _compare_bytes

    raw = _read(plan)
    ref, _, _, metrics = _compare_bytes({plan["name"]: raw}, zone=plan["zone"], capacity=plan["capacity"])
    _require(ref["counts"]["prepared_records"] == RECORDS)
    return raw, ref, metrics


def _validate(metrics, plan):
    job._validate_shape(metrics, plan["sha256"])
    points, sightings, families, candidates, work = metrics["population"]
    _require(1 <= points <= RECORDS and families <= sightings <= 8192)
    _require(candidates <= sightings and work <= 1_000_000)
    _require(metrics["spool"] == plan["bytes"] and metrics["calls"][0] == RECORDS)
    _require(metrics["calls"][3] == points)


def _run(path, plan):
    def validate(metrics):
        _validate(metrics, plan)

    def identity():
        _require(_plan(path) == plan)
        _read(plan)
        result = job._execution()
        result["tools"]["pilot_3d"] = sha256(Path(__file__).read_bytes()).hexdigest()
        result["plan_sha256"] = sha256(job._encoded(plan)).hexdigest()
        result["settings"] = dict(source_local=True, reference_mhz=[387], gap_seconds=60,
                                  capacity=plan["capacity"], zone=plan["zone"], records=RECORDS)
        return result

    def supervise(root, limits):
        # Give the worker the same approved parameters, never a second selection.
        copy = root / "plan"
        job._write(copy, job._encoded(plan))
        return job._supervised(root, limits, pilot_plan=copy, validate=validate)

    return _publish(LIMITS, SCHEMA, identity, supervise, validate)


def _publish(limits, schema, identity, supervise, validate, *, limit_type=job.Limits):
    with TemporaryDirectory() as root:
        directory = Path(root).resolve(strict=True) / "job"
        digest = job._run(directory, limits, schema, identity, supervise, validate,
                          limit_type=limit_type)
        job._verify_files(directory, digest, pending=False, schema=schema)
        status = job._private_bytes(directory / "status.json")
        metrics = job._private_bytes(directory / "measurements.json")
        _require(sha256(status).hexdigest() == digest)
        _require(sha256(metrics).hexdigest() == json.loads(status)["sha256"])
    # Only after successful cleanup. The receipt must be held separately.
    return status + b"\n" + metrics + b"\n", digest


def check_evidence(packet, receipt, plan, *, schema=SCHEMA, validate=_validate):
    """Read the two exported canonical files using the externally returned receipt."""
    status, data, tail = packet.split(b"\n")
    _require(not tail and sha256(status).hexdigest() == receipt)
    header = json.loads(status)
    _require(header["schema"] == schema and header["complete"] is True)
    _require(header["execution"]["plan_sha256"] == sha256(job._encoded(plan)).hexdigest())
    _require(header["bytes"] == len(data) and header["sha256"] == sha256(data).hexdigest())
    metrics = json.loads(data)
    for k in ("elapsed_ms", "worker_rss", "reserved_and_visible"):
        value = metrics.pop(k)
        _require(type(value) is int and value >= 0)
    validate(metrics, plan)


def main(args):
    os.umask(0o077)
    try:
        mode, filename, *extra = args
        path = Path(filename)
        plan = _plan(path)
        if mode == "check":
            result, receipt = map(Path, extra)
            returned = job._private_bytes(receipt)
            _require(re.fullmatch(rb"[0-9a-f]{64}\n", returned))
            check_evidence(job._private_bytes(result), returned[:-1].decode(), plan)
        elif not extra and mode == "preflight":
            _preflight(plan)
        elif not extra and mode == "_worker":
            _require(stat.S_ISFIFO(os.fstat(1).st_mode))
            job._worker(lambda: _measure(plan))
        elif not extra and mode == "run":
            _require(not os.isatty(1) and not os.isatty(2))
            packet, digest = _run(path, plan)
            _require(sys.stdout.buffer.write(packet) == len(packet))
            sys.stdout.buffer.flush()
            print(digest, file=sys.stderr, flush=True)
        else:
            return 2
    except Exception:
        print("Pilot incomplete", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
