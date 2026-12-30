"""Synthetic entry point and internal helpers shared with bounded 3D jobs.

The worker generates its own input. No incoming archive paths, raw input stream,
arbitrary commands or historical execution switch.
"""

from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import resource
import shutil
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event, Thread
import time

from tests_analysis.supervision_3d import SAMPLE, _confirm_exit, _stop


MIB = 1024**2
INVENTORY_BYTES = 4096 - 3  # Existing pipe buffer bound including F prefix and LF.
SCHEMA = "synthetic-3d-1"


class Incomplete(RuntimeError):
    pass


class WorkerFailure(Incomplete):
    """Untrusted failure frame. Only the multi-archive caller may decode it."""


@dataclass(frozen=True)
class Limits:
    spool_reserve = 8 * MIB
    wall_ms: int = 30_000
    rss: int = 512 * MIB
    scratch: int = 32 * MIB
    floor: int = 64 * MIB

    def admit(self, parent):
        for value, high in ((self.wall_ms, 30_000), (self.rss, 512*MIB),
                            (self.scratch, 32*MIB), (self.floor, 2**63 - 1)):
            if type(value) is not int or not 0 < value <= high:
                raise Incomplete("invalid limit")
        if self.scratch < 9*MIB or self.floor < 64*MIB or shutil.disk_usage(parent).free < self.floor + self.scratch:
            raise Incomplete("insufficient reserve")


def _encoded(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def _write(path, data):
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as stream:
        if stream.write(data) != len(data):
            raise Incomplete("short write")
        stream.flush()
        os.fsync(stream.fileno())
    _readback(path, data)


def _private_bytes(path):
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.geteuid()
            or info.st_mode & 0o077 or info.st_size > 16384):
        raise Incomplete("unsafe evidence")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb") as stream:
        if not os.path.samestat(info, os.fstat(stream.fileno())):
            raise Incomplete("changed evidence")
        data = stream.read(info.st_size+1)
    if len(data) != info.st_size:
        raise Incomplete("evidence size")
    return data


def _readback(path, data):
    if _private_bytes(path) != data:
        raise Incomplete("evidence integrity")


def _fixture():
    # Four T3 sightings, M=2, two earliest level-one witnesses.
    line = "01-01 00:00:00 T3 timeout PRIVATE_SYNTHETIC_3D"
    records = []
    for stamp, count in ((1, 1), (1, 1), (3, 2)):
        cap = dict(timestamp=1735689600 + stamp)
        doc = dict(time=cap["timestamp"], uptime=100, ev_log_docsis="\n".join([line]*count))
        records.append(_encoded(dict(capture=cap, header=dict(mac="02:00:00:00:00:01"), document=doc)))
    return b"\n".join(records) + b"\n"


FIXTURE_DIGEST = sha256(_fixture()).hexdigest()


def _measure_fixture():
    from tests_analysis.verify_3d import compare_synthetic
    raw = _fixture()
    ref, _, _, metrics = compare_synthetic({"inform-2025-01-01.jsonl": raw}, capacity=2)
    return raw, ref, metrics


def _worker(measure=_measure_fixture, *, file_limit=8*MIB):
    # A dedicated protocol descriptor prevents incidental imports or errors from becoming evidence.
    fd = os.dup(1)
    os.dup2(2, 1)
    done = Event()

    def heartbeat():
        while not done.is_set():
            rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            rss *= 1 if sys.platform == "darwin" else 1024
            os.write(fd, f"R {rss}\n".encode())
            done.wait(SAMPLE)

    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_FSIZE, (file_limit, file_limit))
    thread = Thread(target=heartbeat, daemon=True)
    thread.start()
    failure = None
    try:
        raw, ref, metrics = measure()
        groups = ref["groups"]
        population = [len(ref["points"]), len(ref["sightings"]), len(groups["families"]),
                      groups["candidates"], groups["witness_work"]]
        metrics.update(population=population, input_sha256=sha256(raw).hexdigest())
    except WorkerFailure as exc:
        failure = exc
    finally:
        done.set()
        thread.join()
    try:
        if failure is not None:
            os.write(fd, b"F " + failure.args[0] + b"\n")
            raise failure
        os.write(fd, b"D " + _encoded(metrics) + b"\n")
    finally:
        os.close(fd)


def _validate_shape(metrics, expected, *, phases=4):
    """Exact bounded output vocabulary. Reject diagnostic text or unknown fields."""
    shapes = {"population": 5, "calls": 5, "timings": 2*phases, "allocated": 2}
    if type(metrics) is not dict or set(metrics) != set(shapes) | {"rechecks", "spool", "input_sha256"}:
        raise Incomplete("worker fields")
    values = [metrics["rechecks"], metrics["spool"]]
    for key, n in shapes.items():
        if type(metrics[key]) is not list or len(metrics[key]) != n:
            raise Incomplete("worker shape")
        values.extend(metrics[key])
    if any(type(v) is not int or not 0 <= v < 2**63 for v in values):
        raise Incomplete("worker value")
    digest = metrics["input_sha256"]
    if type(digest) is not str or digest != expected:
        raise Incomplete("worker digest")


def _validate(metrics):
    _validate_shape(metrics, FIXTURE_DIGEST)
    if (metrics["population"] != [3, 4, 1, 2, 6] or metrics["calls"] != [3, 13, 10, 3, 4]
            or metrics["rechecks"] != 4 or metrics["spool"] != 597):
        raise Incomplete("worker population")


def _monitor(process, root, limits, start, validate=_validate, multi=False):
    last = start
    pending = b""
    metrics = failure = None
    peak = scratch = 0
    while True:
        now = time.monotonic()
        if (now - start)*1000 >= limits.wall_ms:
            raise Incomplete("wall threshold")
        if now - last > 3:
            raise Incomplete("missing heartbeat")
        if shutil.disk_usage(root).free < limits.floor:
            raise Incomplete("free space")
        # Reserve the maximum unnamed spool separately from visible scratch files.
        visible = 0
        for path in root.rglob("*"):
            try:
                visible += path.lstat().st_blocks * 512
            except FileNotFoundError:
                continue  # Scratch may have been released between enumeration and sampling.
        scratch = max(scratch, visible + limits.spool_reserve)
        if scratch > limits.scratch:
            raise Incomplete("scratch threshold")
        block = process.stdout.read(8192)
        if block == b"":
            status = process.wait(timeout=1)
            if status == 1 and failure is not None and not pending:
                raise WorkerFailure(failure)
            if status or not peak or metrics is None or pending:
                raise Incomplete("worker failed")
            validate(metrics)
            metrics.update(worker_rss=peak, reserved_and_visible=scratch)
            return metrics
        if block:
            *lines, pending = (pending + block).split(b"\n")
            if len(pending) > 4096:
                raise Incomplete("oversized message")
            for line in lines:
                if metrics is not None or failure is not None:
                    raise Incomplete("trailing message")
                if line.startswith(b"R ") and line[2:].isdigit():
                    last = now
                    peak = max(peak, int(line[2:]))
                    if peak > limits.rss:
                        raise Incomplete("rss threshold")
                elif multi and line.startswith(b"F A ") and len(line) <= INVENTORY_BYTES + 2:
                    failure = line[2:]
                elif multi and line.startswith(b"F ") and len(line) <= 96:
                    failure = line[2:]
                elif line.startswith(b"D "):
                    metrics = json.loads(line[2:])
                else:
                    raise Incomplete("worker protocol")
        time.sleep(SAMPLE)


def _supervised(root, limits, *, pilot_plan=None, validate=_validate, multi=False):
    env = dict(os.environ, TMPDIR=str(root), MPLCONFIGDIR=str(root/"mpl"), MPLBACKEND="Agg")
    start = time.monotonic()
    module = (["tests_analysis.synthetic_job_3d"] if pilot_plan is None else
              ["tests_analysis.multi_3d" if multi else "tests_analysis.pilot_3d",
               "_worker", str(pilot_plan)])
    proc = subprocess.Popen([sys.executable, "-B", "-W", "error::UserWarning", "-m",
                             *module], env=env, stdin=subprocess.DEVNULL if pilot_plan is None else 0,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True)
    try:
        os.set_blocking(proc.stdout.fileno(), False)
        result = _monitor(proc, root, limits, start, validate, multi)
    finally:
        try:
            if proc.returncode is None:
                _stop(proc)
            else:
                _confirm_exit(proc.pid)
        finally:
            proc.stdout.close()
    elapsed = int((time.monotonic() - start)*1000)
    if elapsed >= limits.wall_ms:
        raise Incomplete("late exit")
    result["elapsed_ms"] = elapsed
    return result


def _execution():
    folder = Path(__file__).resolve().parent
    names = ("reference_docsis_3d", "reference_replay_3d", "verify_3d", "supervision_3d", "synthetic_job_3d")
    production = folder.parent / "analysis"
    return dict(python=sys.version.split()[0], platform=sys.platform,
                analysis={p.name: sha256(p.read_bytes()).hexdigest() for p in production.glob("*.py")},
                tools={name: sha256((folder / (name + ".py")).read_bytes()).hexdigest() for name in names})


def _verify_files(directory, digest, *, pending, schema=SCHEMA):
    status = directory / ("pending" if pending else "status.json")
    info = directory.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_mode & 0o077 or info.st_uid != os.geteuid():
        raise Incomplete("unsafe output directory")
    raw = _private_bytes(status)
    if sha256(raw).hexdigest() != digest:
        raise Incomplete("manifest digest")
    manifest = json.loads(raw)
    if manifest.get("complete") is not True or manifest.get("schema") != schema:
        raise Incomplete("incomplete evidence")
    path = directory / "measurements.json"
    inventory = {path, status}
    if pending:
        initial = directory / "status.json"
        _readback(initial, _encoded(dict(schema=schema, complete=False)))
        inventory.add(initial)
    if set(directory.iterdir()) != inventory:
        raise Incomplete("unexpected evidence")
    data = _private_bytes(path)
    if len(data) != manifest["bytes"] or sha256(data).hexdigest() != manifest["sha256"]:
        raise Incomplete("measurement digest")


def check_evidence(directory, digest):
    """Require the digest returned by a successful writer, held outside this directory."""
    _verify_files(directory, digest, pending=False)


def run_synthetic(destination, limits=Limits()):
    """One attempt, fresh private directory. Consumers require the returned manifest digest."""
    return _run(destination, limits, SCHEMA, _execution, _supervised, _validate)


def _run(destination, limits, schema, identity, supervise, validate, *, limit_type=Limits):
    directory = Path(destination).absolute()
    if type(limits) is not limit_type:
        raise Incomplete("invalid configuration")
    limits.admit(directory.parent)
    execution = identity()
    directory.mkdir(mode=0o700)
    status = directory / "status.json"
    _write(status, _encoded(dict(schema=schema, complete=False)))
    with TemporaryDirectory(dir=directory) as scratch:
        metrics = supervise(Path(scratch), limits)
    if set(directory.iterdir()) != {status} or execution != identity():
        raise Incomplete("unexpected scratch or changed execution")
    required = {"worker_rss", "reserved_and_visible", "elapsed_ms"}
    if any(type(metrics.get(k)) is not int or metrics[k] < 0 for k in required):
        raise Incomplete("invalid observation")
    validate({k: v for k, v in metrics.items() if k not in required})
    evidence = _encoded(metrics)
    _write(directory/"measurements.json", evidence)
    manifest = _encoded(dict(schema=schema, complete=True, execution=execution, limits=vars(limits), bytes=len(evidence),
                             sha256=sha256(evidence).hexdigest()))
    _write(directory/"pending", manifest)
    digest = sha256(manifest).hexdigest()
    _verify_files(directory, digest, pending=True, schema=schema)
    # Terminal publication. Only an observed return hands the digest to a
    # consumer, who must independently check the published files before use.
    os.replace(directory/"pending", status)
    return digest


if __name__ == "__main__":
    _worker()
