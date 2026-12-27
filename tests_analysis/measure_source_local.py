"""Reproducible synthetic source-local measurements, outside unittest discovery."""

from datetime import timedelta
import gzip
import multiprocessing
import os
from pathlib import Path
import pickle
import resource
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

from analysis import batch_health, observation_replay
from analysis.archive_replay import ReplaySnapshot
from tests_analysis.test_batch_health import DAY, MIDNIGHT, channel, sample


def generate(root, sources, length):
    """Two shared anchors and two tied groups per day, then independent legacy tails."""
    paths = []
    decoded = 0
    for day in range(sources // 2):
        session = f"aaaaaaaa-0000-4000-8000-{day + 1:012x}"

        def row(t, **identity):
            return sample(day * MIDNIGHT + t, [channel(100 + t, t // 20)], session=session,
                          ev_log_docsis=f"01-{day + 1:02d} 00:00:00 [warning] T3 timeout", **identity)

        shared = row(0, seq=1) + row(1, seq=2)
        for i, form in enumerate(("jsonl.gz", "late.jsonl")):
            tied = row(2 + i, seq=3, modem=None) + row(4 + i, seq=4, modem=None)
            tail = b"".join(row(6 + 2 * t + i) for t in range(length - 4))
            data = shared + tied + tail
            path = root / f"inform-{DAY + timedelta(days=day)}.{form}"
            path.write_bytes(data if i else gzip.compress(data, mtime=0))
            paths.append(path)
            decoded += len(data)
    return paths, decoded


def measure(series, paths, decoded, expected, enabled):
    scan, verify = observation_replay._scan, ReplaySnapshot.verify
    reconcile, observe = batch_health.reconcile, batch_health.batch_channels.observe
    stats = {}

    def graph(snapshot):
        nodes, edges = scan(snapshot)
        stats.update(vertices=len(edges), edges=sum(map(len, edges)))
        return nodes, edges

    def storage(snapshot):
        verify(snapshot)
        stat = os.fstat(snapshot._spool.fileno())
        if stat.st_size != decoded:
            raise AssertionError("Unexpected spool size")
        stats["allocated"] = max(stats.get("allocated", 0), stat.st_blocks * 512)

    def begin(*args, **kwargs):
        stats["start"] = perf_counter()
        return reconcile(*args, **kwargs)

    def end(*args, **kwargs):
        stats["plan"] = perf_counter() - stats["start"]
        return observe(*args, **kwargs)

    with patch.object(observation_replay, "_scan", graph), patch.object(ReplaySnapshot, "verify", storage), \
            patch.object(batch_health, "reconcile", begin), patch.object(batch_health.batch_channels, "observe", end):
        start = perf_counter()
        result = batch_health.analyze_batch(paths, temp_dir=paths[0].parent, zone="UTC",
                                            reference=[387], source_local=enabled)
        elapsed = perf_counter() - start
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    rss = peak / (2**20 if sys.platform == "darwin" else 2**10)
    count = len(result["observations"]["points"])
    if count != expected or stats["vertices"] != expected + len(paths) // 2:
        raise AssertionError("Unexpected real or auxiliary population")
    if len(result.get("source_intervals", {})) != (len(paths) if enabled else 0):
        raise AssertionError("Unexpected local scope")
    volume = len(pickle.dumps(result, protocol=5))  # In memory, after resource sampling.
    print(series, len(paths), int(enabled), count, stats["vertices"], stats["edges"],
          sum(p.stat().st_size for p in paths), decoded, stats["allocated"],
          round(stats["plan"] * 1000), round(elapsed * 1000), round(rss, 1), volume, flush=True)


if __name__ == "__main__":
    print("series sources local real vertices edges input_B spool_B allocated_B plan_ms total_ms rss_MiB result_B",
          flush=True)
    context = multiprocessing.get_context("spawn")
    for series in ("total", "per_source"):
        for sources in (2, 4, 8, 16, 32):
            # Each pair of chains contributes two shared nodes, removing one per source on average.
            length = 2048 // sources + 1 if series == "total" else 256
            with TemporaryDirectory() as directory:
                paths, decoded = generate(Path(directory), sources, length)
                for enabled in (False, True):
                    args = series, paths, decoded, (length - 1) * sources, enabled
                    child = context.Process(target=measure, args=args)
                    child.start()
                    child.join()
                    if child.exitcode:
                        raise SystemExit(f"Measurement failed for {series}, {sources} sources, local={enabled}")
