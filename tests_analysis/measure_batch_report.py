"""Generate a reusable example or measure bounded reports on temporary synthetic inputs."""

import argparse
from collections import Counter
from contextlib import ExitStack
import gzip
import json
import math
import multiprocessing
from pathlib import Path
import resource
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

from analysis import batch_report as report
from tests_analysis.measure_source_local import generate
from tests_analysis.test_batch_health import DAY, channel, sample, upstream


def example(root):
    root.mkdir(mode=0o700)
    rows, log = [], []
    for i in range(48):
        seconds = i * 10 + (80 if i >= 36 else 0)
        if i in (6, 18, 19, 28, 37, 42):
            minute, second = divmod(seconds - 3, 60)
            log.append(f"01-01 00:{minute:02d}:{second:02d} [warning] T3 timeout")
        offset = 2.7 if 18 <= i <= 21 else 0
        channels = [channel(1000 + 100 * i, (72 if i >= 19 else 0) + i // 7,
                            pwr=round(math.sin(i / 4) - offset, 2),
                            snr=round(37.5 + .3 * math.cos(i / 4) - offset, 2)),
                    channel(None if i == 26 else 1500 + 120 * i, i // 12, freq=393, slot=2,
                            pwr=round(.5 + math.sin(i / 4) - offset, 2), snr=38 - offset)]
        rows.append(sample(seconds, channels, seq=i + 1 + int(i >= 13),
                           us_table=upstream(42 + offset / 2), ev_log_docsis="\n".join(log[-3:])))
    (root / f"inform-{DAY}.jsonl.gz").write_bytes(gzip.compress(b"".join(rows[:30]), mtime=0))
    (root / f"inform-{DAY}.late.jsonl").write_bytes(b"".join(rows[28:]))
    evidence = {"DS-SCQAM": dict(slots=[1, 2], evidence_source="synthetic-example",
                                applies_to_selected_device=True, utc_dates=[str(DAY), str(DAY)])}
    (root / "slots.json").write_text(json.dumps(evidence))


def timed(fn, times, key):
    def wrapper(*args, **kwargs):
        start = perf_counter()
        result = fn(*args, **kwargs)
        times[key] += perf_counter() - start
        return result
    return wrapper


def measure(paths, decoded, enabled):
    output = paths[0].parent / ("local" if enabled else "global")
    times = Counter()
    with ExitStack() as stack:
        for module, name, key in (
            (report, "analyze_batch", "compute"), (report, "summary", "serialize"),
            (report, "json_bytes", "serialize"), (report.batch_markdown, "render", "serialize"),
            (report.batch_figures, "rf_overview", "figures"), (report.batch_figures, "timeline", "figures"),
            (report, "_png", "figures"), (report, "_verify", "verify"),
        ):
            stack.enter_context(patch.object(module, name, timed(getattr(module, name), times, key)))
        start = perf_counter()
        code = report.generate_report(paths, output, temp_dir=output.parent, zone="UTC",
                                      source_local=enabled, reference=[387])
        total = perf_counter() - start
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if code:
        raise RuntimeError("Synthetic report failed")
    status = json.loads((output / report.STATUS).read_bytes())
    if not report.verify_report(output, status["run_id"]):
        raise RuntimeError("Synthetic verification failed")
    data = json.loads((output / "health-summary.json").read_bytes())
    print(len(paths), len(data["observations"]["points"]), int(enabled),
          sum(p.stat().st_size for p in paths), decoded,
          *(round(1000 * times[k], 2) for k in ("compute", "serialize", "figures", "verify")),
          round(total * 1000, 2), round(peak / (2**20 if sys.platform == "darwin" else 2**10), 1),
          sum(p.stat().st_size for p in output.iterdir()), flush=True)


def benchmark():
    print("sources observations local input_B decoded_B compute_ms serialize_ms figures_ms verify_ms total_ms RSS_MiB output_B",
          flush=True)
    context = multiprocessing.get_context("spawn")
    for sources, length in ((2, 32), (4, 64)):
        with TemporaryDirectory() as tmp:
            paths, decoded = generate(Path(tmp), sources, length)
            for enabled in (False, True):
                child = context.Process(target=measure, args=(paths, decoded, enabled))
                child.start()
                child.join()
                if child.exitcode:
                    raise SystemExit("Synthetic resource measurement failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--example-dir", type=Path)
    mode.add_argument("--benchmark", action="store_true")
    args = parser.parse_args()
    if args.example_dir:
        example(args.example_dir)
    else:
        benchmark()
