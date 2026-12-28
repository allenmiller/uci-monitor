"""Bounded process-group supervision experiment. Only launches this synthetic fixture."""

from dataclasses import dataclass
import errno
import os
import resource
import signal
import subprocess
import sys
from tempfile import TemporaryFile
import time


SAMPLE = 0.050
GRACE = 0.200
STALE = 0.500
WALL = 0.150
FILE_LIMIT = 4096
_SCENARIOS = ("normal", "wall", "rss", "storage", "silent", "stubborn", "failed")


@dataclass(frozen=True)
class Observation:
    reason: str
    workers: int
    elapsed: float
    max_poll_gap: float
    wall_overshoot: float
    stop_seconds: float
    escalated: bool
    sampled_bytes: int
    over_bytes: int


def _command(scenario, depth):
    return [sys.executable, "-I", "-B", "-S", os.path.abspath(__file__), scenario, str(depth)]


def _fixture(scenario, depth):
    """Cooperative registered synthetic workers. No external command, file or data inputs."""
    if scenario not in _SCENARIOS or depth not in range(3):
        return 2
    stopping = False

    def stop(*_):
        nonlocal stopping
        stopping = True

    stubborn = scenario == "stubborn" and depth == 0
    signal.signal(signal.SIGTERM, signal.SIG_IGN if stubborn else stop)
    child = subprocess.Popen(_command(scenario, depth+1)) if depth < 2 else None
    try:
        # Test a per-file ceiling only, in the fixture process. Never set parent limits.
        resource.setrlimit(resource.RLIMIT_FSIZE, (FILE_LIMIT, FILE_LIMIT))
        signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
        with TemporaryFile(buffering=0) as scratch:
            if depth == 2:
                scratch.write(b"x" * FILE_LIMIT)
                try:
                    scratch.write(b"x")
                except OSError as error:
                    if error.errno != errno.EFBIG or scratch.tell() != FILE_LIMIT:
                        return 3
                else:
                    return 3
            started = time.monotonic()
            while not stopping:
                age = time.monotonic() - started
                if age > 6:
                    return 4
                if child and child.poll() is not None and not stubborn:
                    return child.returncode
                if depth == 2 and age > 0.25 and scenario in ("normal", "failed"):
                    return 0 if scenario == "normal" else 5
                if not (depth == 2 and scenario == "silent" and age > 0.1):
                    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
                    if sys.platform != "darwin":
                        rss *= 1024
                    # One short atomic pipe write. All three writers share the pipe.
                    line = f"{depth} {os.getpid()} {os.getpgrp()} {rss} {scratch.tell()}\n"
                    os.write(1, line.encode("ascii"))
                time.sleep(0.020)
        return 0
    finally:
        if child:
            child.wait(timeout=1)


def _present(group):
    try:
        os.killpg(group, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        # Darwin can report EPERM during exit. Only ESRCH proves absence.
        return True
    return True


def _stop(leader):
    """Stop an owned, new-session fixture. The caller must be its sole reaper."""
    started = time.monotonic()
    group = leader.pid
    escalated = False
    if group <= 1 or group == os.getpgrp() or leader.returncode is not None:
        raise RuntimeError("Unsafe synthetic group")
    # Never poll or wait during grace. The unreaped leader reserves the
    # group number even if it exits while a silent descendant survives.
    try:
        try:
            os.killpg(group, signal.SIGTERM)
        except ProcessLookupError:
            pass
        else:
            time.sleep(GRACE)
    finally:
        # Even a failed TERM or interrupted grace requires a final sweep.
        # A successful signal can include a zombie, so record the attempt
        # separately from confirmation that the group has disappeared.
        try:
            if leader.returncode is not None:
                raise RuntimeError("Lost synthetic group ownership")
            try:
                os.killpg(group, signal.SIGKILL)
                escalated = True
            except ProcessLookupError:
                pass
            except PermissionError:
                # Darwin also returns EPERM for a group with only a zombie.
                # Require positive evidence of exit without releasing the PID,
                # then require group disappearance after reaping below.
                if sys.platform != "darwin":
                    raise
                status = os.waitid(os.P_PID, group, os.WEXITED | os.WNOHANG | os.WNOWAIT)
                if not status or status.si_pid != group:
                    raise
        finally:
            leader.wait(timeout=2)
            _confirm_exit(group)
    return started, escalated


def _confirm_exit(group):
    deadline = time.monotonic() + 2
    while _present(group) and time.monotonic() < deadline:
        time.sleep(0.01)
    if _present(group):
        raise RuntimeError("Synthetic cleanup uncertain")


def exercise(scenario):
    """Measure only the fixture's reports. Never admit an archive workload."""
    if scenario not in _SCENARIOS:
        raise ValueError("Unknown synthetic exercise")
    start = previous = time.monotonic()
    leader = subprocess.Popen(_command(scenario, 0), start_new_session=True,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    reports = {}
    gap = latency = sampled = excess = overshoot = 0
    stopped = None
    escalated = False
    ready = None
    pending = b""
    reason = "startup"
    try:
        os.set_blocking(leader.stdout.fileno(), False)
        while True:
            now = time.monotonic()
            gap = max(gap, now - previous)
            previous = now
            if now - start > 4:
                reason = "timeout"
                break
            block = leader.stdout.read(16384)
            if block:
                *lines, pending = (pending + block).split(b"\n")
                for line in lines:
                    depth, pid, group, rss, size = map(int, line.split())
                    if (group != leader.pid or depth not in range(3) or (depth == 0 and pid != group)
                            or (depth in reports and reports[depth][0] != pid)):
                        raise RuntimeError("Invalid fixture membership")
                    reports[depth] = pid, now, rss, size
            if len(reports) == 3:
                if ready is None:
                    ready = now
                if len({r[0] for r in reports.values()}) != 3 or reports[2][3] != FILE_LIMIT:
                    raise RuntimeError("Invalid synthetic tree")
                sampled = max(sampled, sum(r[2] for r in reports.values()))
                if any(now - r[1] >= STALE for r in reports.values()):
                    reason = "lost sampling"
                    break
                if scenario in ("wall", "stubborn") and now - ready >= WALL:
                    overshoot = now - ready - WALL
                    reason = "wall"
                    break
                if scenario == "rss" and sampled > 1024:
                    reason, excess = "rss", sampled - 1024
                    break
                total = sum(r[3] for r in reports.values())
                if scenario == "storage" and total > FILE_LIMIT // 2:
                    reason, excess = "storage", total - FILE_LIMIT // 2
                    break
            if block == b"":
                code = leader.wait(timeout=1)
                reason = "complete" if code == 0 and ready and not pending else "worker failure"
                break
            time.sleep(SAMPLE)
    finally:
        try:
            if leader.returncode is None:
                stopped, escalated = _stop(leader)
            else:
                _confirm_exit(leader.pid)
        finally:
            leader.stdout.close()
        if stopped is not None:
            latency = time.monotonic() - stopped
    return Observation(reason, len(reports), time.monotonic() - start, gap, overshoot, latency,
                       escalated, sampled, excess)


if __name__ == "__main__":
    raise SystemExit(_fixture(sys.argv[1], int(sys.argv[2])))
