"""Generate only synthetic rollover inputs and a prior v1 control, outside test discovery."""

from datetime import timedelta
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from analysis.batch_health import analyze_batch
from tests_analysis import multi_3d as multi
from tests_analysis.test_batch_health import DAY, MIDNIGHT, channel, sample
from tests_analysis.verify_3d import control_projection


def fixture(count, padding=0):
    days = DAY, DAY + timedelta(days=1)
    split = count // 2

    def line(i):
        log = "\n".join(f"01-01 15:00:00 T3 timeout generated {j}" for j in range(i//10, i//10+20))
        channels = [channel(100+i, freq=f, slot=k) for k, f in enumerate(multi.FREQUENCIES, 1)]
        return sample(MIDNIGHT + (i-split)*10, channels, ev_log_docsis=log, pad="x"*padding)

    a, b = [f"inform-{day}.jsonl" for day in days]
    first = b"".join(line(i) for i in range(split))
    second = b"".join(line(i) for i in range(split, count)) + b"partial"
    files = {a+".gz": gzip.compress(first, mtime=0), a: first, b: second}
    with TemporaryDirectory() as folder:
        paths = [Path(folder)/name for name in files]
        for path in paths:
            path.write_bytes(files[path.name])
        health = analyze_batch(paths, expected_range=days, temp_dir=folder, **multi.SETTINGS)
        revision = health["provenance"]["git_revision"] or multi.EXPORT_REVISION
        prior = control_projection(health, {})
        prior["run_id"] = "b"*32
        provenance = prior["provenance"]
        provenance.update(git_revision="c"*40, analysis_worktree_dirty=False)
        physical = [[f[k] for k in multi.META] for src in provenance["archives"]
                    for f in src["physical_inputs"]]
    analysis = multi.job._execution()["analysis"]
    plan = dict(settings=multi.SETTINGS, revision=revision,
                analysis_sha256=sha256(multi.job._encoded(analysis)).hexdigest(),
                files=[dict(name=k, bytes=len(v), sha256=sha256(v).hexdigest()) for k, v in files.items()],
                logical=[dict(day=str(day), bytes=len(data), records=data.count(b"\n"),
                              tail=len(data)-data.rfind(b"\n")-1, sha256=sha256(data).hexdigest())
                         for day, data in zip(days, [first, second])],
                control=dict(run_id=prior["run_id"], revision="c"*40, physical=physical))
    return files, prior, plan


def emit(files, prior, plan, output):
    for data in files.values():
        output.write(data)
    digest, size = sha256(), 0
    for part in json.JSONEncoder(indent=2, sort_keys=True, allow_nan=False).iterencode(prior):
        block = part.encode()
        size += len(block)
        digest.update(block)
        output.write(block)
    output.flush()
    plan["control"].update(bytes=size, sha256=digest.hexdigest())


if __name__ == "__main__":
    files, prior, plan = fixture(6144, 13200)
    emit(files, prior, plan, sys.stdout.buffer)
    print(multi.job._encoded(plan).decode(), file=sys.stderr)
