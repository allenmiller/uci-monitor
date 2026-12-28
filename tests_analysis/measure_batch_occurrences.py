"""Bounded synthetic 3C.3 assessment. Run as a module, outside test discovery."""

from collections import Counter
from contextlib import ExitStack
from dataclasses import dataclass, fields, is_dataclass
import gc
import multiprocessing
import os
from pathlib import Path
import resource
import sys
from tempfile import TemporaryDirectory
from time import perf_counter, process_time
from types import MappingProxyType
from unittest.mock import patch

from analysis import archive_replay, batch_health as batch, observation_replay
from analysis import docsis_log_coverage as logs, docsis_occurrences as extraction
from analysis import docsis_reconciliation as engine, docsis_temporal as temporal
from tests_analysis.test_batch_health import DAY, EPOCH, channel, sample


@dataclass(frozen=True)
class Case:
    name: str
    points: int = 256
    lines: int = 20
    families: int = 64
    multiplicity: int = 2
    width: int = 64
    tied: bool = False

    @property
    def groups(self):
        return self.lines // self.multiplicity


CASES = (
    Case("base"), Case("short", points=32), Case("long", points=1024),
    Case("sparse", lines=4), Case("dense", lines=64),
    Case("few", families=20), Case("many", families=1024),
    Case("single", multiplicity=1), Case("repeat", multiplicity=20),
    Case("wide", width=512), Case("distinct", multiplicity=1, families=5120),
    Case("tied", multiplicity=20, tied=True),
)


def generate(path, case):
    """Cycle whole groups, keeping each family in at most one group per point."""
    if (case.lines % case.multiplicity or
            not case.groups <= case.families <= case.groups * case.points):
        raise ValueError("Unrealizable synthetic population")
    with path.open("xb") as stream:
        for i in range(case.points):
            entries = []
            for j in range(case.groups):
                label = (i * case.groups + j) % case.families
                message = f"T3 timeout family-{label:05d}".ljust(case.width, "x")
                if len(message.encode("ascii")) != case.width:
                    raise ValueError("Unexpected message width")
                entries.extend(["01-01 00:00:00 " + message] * case.multiplicity)
            stream.write(sample(0 if case.tied else i, [channel(100 + i)], seq=i + 1,
                                time=EPOCH, ev_log_docsis="\n".join(entries)))


def result_bytes(root):
    """Approximate reachable Python bytes, counting each object once, without serialization."""
    seen = set()

    def size(obj):
        if id(obj) in seen:
            return 0
        seen.add(id(obj))
        total = sys.getsizeof(obj)
        if isinstance(obj, MappingProxyType):
            backing, = gc.get_referents(obj)
            total += size(backing)
        elif isinstance(obj, dict):
            total += sum(size(k) + size(v) for k, v in obj.items())
        elif isinstance(obj, (tuple, list, set, frozenset)):
            total += sum(size(v) for v in obj)
        elif is_dataclass(obj):
            if hasattr(obj, "__dict__"):
                total += size(vars(obj))
            total += sum(size(getattr(obj, f.name)) for f in fields(obj))
        return total

    return size(root)


def require(condition, label):
    if not condition:
        raise AssertionError("Synthetic mismatch: " + label)


def check_population(case, local, health, result):
    n, lines = case.points, case.points * case.lines
    rows = health["observations"]["docsis"]
    require(len(rows["snapshots"]) == n and len(rows["sightings"]) == lines
            and rows["parsing"]["resolved"] == lines, "health")
    domains = health.get("source_intervals", {})
    require(len(domains) == int(local), "local scope")
    for domain in (health["global_intervals"], *domains.values()):
        require(domain["eligible"] == (0 if case.tied else n - 1), "intervals")
    if result is None:
        return 0, 0, 0, 0

    r = result.reconciliation
    m = case.multiplicity
    require(len(r.families) == case.families and r.sightings["R"] == lines
            and r.candidates == r.resolved_candidates == m * case.families
            and r.candidates_by_type == {"T3 timeout": r.candidates}, "families")
    memberships = thresholds = ties = 0
    for label, (family, times) in enumerate(zip(r.families, result.temporal.families, strict=True)):
        # Invert the generator's cycle, independently of the parser and resolver.
        positions = range(label, n * case.groups, case.families)
        support, = family.supports
        for member, position in zip(support.members, positions, strict=True):
            i, j = divmod(position, case.groups)
            require(member.observation == i and member.ordinals == tuple(range(j*m, (j+1)*m)),
                    "membership")
            memberships += 1
        when = (EPOCH + (0 if case.tied else label // case.groups)) * 1_000_000_000
        require(times.earliest_content_capture_utc.value == when and len(times.thresholds) == m,
                "content or multiplicity")
        for threshold in times.thresholds:
            require(threshold.capture_utc.value == when and
                    threshold.witness_count == (len(positions) if case.tied else 1), "witnesses")
            thresholds += 1
            ties += threshold.witness_count
    require(memberships == n * case.groups and thresholds == r.candidates, "totals")
    return len(r.families), memberships, thresholds, ties


def measure(path, case, local, integrated):
    # Plain wrappers avoid Mock call histories retaining arguments or decoded documents.
    calls = Counter()
    storage = []
    verify = archive_replay.ReplaySnapshot.verify

    def check_spool(snapshot):
        verify(snapshot)
        stat = os.fstat(snapshot._spool.fileno())
        storage.append((stat.st_size, stat.st_blocks * 512))

    def count(fn, label):
        def wrapped(*args, **kwargs):
            calls[label] += 1
            return fn(*args, **kwargs)
        return wrapped

    analyze = batch.analyze_batch_with_occurrences if integrated else batch.analyze_batch
    with ExitStack() as stack:
        for module, name, label in (
                (batch, "prepare_archives", "prepare"),
                (archive_replay, "TemporaryFile", "spool"),
                (batch, "reconcile", "plan"), (batch, "BatchView", "view"),
                (archive_replay, "parse_record", "validation"),
                (observation_replay, "parse_record", "replay"),
                (observation_replay.Observation, "envelope", "document"),
                (logs, "measure", "measure"), (logs, "resolve_timestamp", "resolve"),
                (extraction, "_measure_snapshot", "snapshot"),
                (engine, "reconcile_snapshots", "engine"),
                (engine, "resolve_timestamp", "recheck"),
                (temporal, "summarize_temporal", "temporal")):
            fn = getattr(module, name)
            wrapper = property(count(fn.fget, label)) if isinstance(fn, property) else count(fn, label)
            stack.enter_context(patch.object(module, name, wrapper))
        stack.enter_context(patch.object(archive_replay.ReplaySnapshot, "verify", check_spool))
        start, cpu = perf_counter(), process_time()
        output = analyze([path], zone="UTC", temp_dir=path.parent, source_local=local, reference=[387])
        elapsed, used = perf_counter() - start, process_time() - cpu
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss

    n, lines = case.points, case.points * case.lines
    documents = n * (2 if case.tied else 3 + int(local))
    require(calls == Counter(prepare=1, spool=1, plan=1, view=1, validation=n, replay=n+documents,
                             document=documents, measure=n, resolve=lines, snapshot=n*integrated,
                             engine=int(integrated), recheck=lines*integrated, temporal=int(integrated)),
            "invocation counts")
    require(len(storage) == 2 and all(s == path.stat().st_size for s, _ in storage), "spool")
    health, result = output if integrated else (output, None)
    require(integrated == (result is not None), "opt-in")
    population = check_population(case, local, health, result)
    print(case.name, int(local), int(integrated), n, lines, *population,
          calls["validation"] + calls["replay"], calls["document"], calls["measure"],
          calls["resolve"], calls["recheck"], calls["spool"], storage[0][0],
          max(a for _, a in storage), round(elapsed * 1000, 2), round(used * 1000, 2),
          peak if sys.platform == "darwin" else peak * 1024, result_bytes(output), flush=True)


def main():
    print("case local opt points lines families members thresholds witnesses parses docs logs "
          "resolve recheck spools logical_B allocated_B wall_ms cpu_ms rss_B retained_B", flush=True)
    context = multiprocessing.get_context("spawn")
    for case in CASES:
        with TemporaryDirectory() as directory:
            path = Path(directory) / f"inform-{DAY}.jsonl"
            generate(path, case)
            for local in (False, True):
                for integrated in (False, True):
                    child = context.Process(target=measure, args=(path, case, local, integrated))
                    child.start()
                    child.join()
                    if child.exitcode:
                        raise SystemExit(f"Failed {case.name}, local={local}, integrated={integrated}")


if __name__ == "__main__":
    main()
