"""Publish a private multi-archive health report from explicitly selected offline inputs."""

import argparse
from datetime import date
import hashlib
from io import BytesIO
import json
from pathlib import Path
import re
import stat
import sys
from tempfile import NamedTemporaryFile
from uuid import uuid4

from . import batch_figures, batch_markdown
from .archive_reader import _invalid_constant, _unique_object
from .archive_replay import _NAME
from .batch_health import analyze_batch, analyze_batch_with_occurrences
from .occurrence_summary import project_occurrences
from .batch_summary import SCHEMA, VERSION, OCCURRENCE_VERSION, DAILY_VERSION, summary, validate_occurrences
from .daily_summary import project_daily, validate_daily
from .health_report import json_bytes, write_status
from .source_projection import SourceKey


STATUS = "report-status.json"
BASE = ("health-summary.md", "health-summary.json", "rf-overview.png", "codewords-and-events.png")


def _load(path):
    return json.loads(path.read_bytes(), object_pairs_hook=_unique_object, parse_constant=_invalid_constant)


def _inventory(paths):
    # Declare the requested day/role pairs without reading any archive twice.
    sources = set()
    for path in paths:
        match = _NAME.fullmatch(Path(path).name)
        if not match:
            raise ValueError("Invalid selection")
        sources.add((match[1], "supplement" if match[2] == "late.jsonl" else "base"))
    return sorted(sources)


def _required(count):
    return [*BASE, *(f"source-{i:03d}-intervals.png" for i in range(count))]


def _slot_evidence(path, sources):
    if path is None:
        return {}
    evidence = _load(path)
    if not isinstance(evidence, dict) or not evidence:
        raise ValueError("Expected verified inventory")
    for entry in evidence.values():
        if (not isinstance(entry, dict)
                or set(entry) != {"slots", "evidence_source", "applies_to_selected_device", "utc_dates"}
                or not isinstance(entry["slots"], list)
                or not isinstance(entry["utc_dates"], list)
                or entry["applies_to_selected_device"] is not True
                or not re.fullmatch(r"[a-zA-Z0-9_.-]{1,80}", entry["evidence_source"])):
            raise ValueError("Incomplete slot evidence")
        first, last = entry["utc_dates"]
        if (date.fromisoformat(first) > date.fromisoformat(sources[0][0])
                or date.fromisoformat(last) < date.fromisoformat(sources[-1][0])):
            raise ValueError("Inventory does not cover selection")
    return evidence


def _check_scope(result, sources, enabled):
    archives = result["provenance"]["archives"]
    if [(a["day"], a["role"]) for a in archives] != sources:
        raise ValueError("Inconsistent archive selection")
    if enabled:
        keys = [SourceKey(a["day"], a["role"], a["bytes"], a["sha256"]) for a in archives]
        local = result["source_intervals"]
        if (list(local) != keys or result["pair_overlap"] is None
                or any(type(local[key]["source_index"]) is not int or local[key]["source_index"] != i
                       for i, key in enumerate(keys))):
            raise ValueError("Incomplete local results")
    elif "source_intervals" in result or "pair_overlap" in result:
        raise ValueError("Unexpected local results")


def _write(path, data):
    if not data:
        raise ValueError("Empty artifact")
    expected = dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
    with path.open("xb") as stream:
        if stream.write(data) != len(data):
            raise OSError("Short artifact write")
    return expected


def _png(figure):
    try:
        with BytesIO() as stream:
            figure.savefig(stream, format="png", dpi=130)
            return stream.getvalue()
    finally:
        figure.clear()


def _verify(output, required, inventory):
    """Sequential readback requires an unchanged directory throughout verification."""
    actual = {p.name for p in output.iterdir()}
    if (not isinstance(inventory, dict) or set(inventory) != set(required)
            or actual != {*required, STATUS}):
        raise ValueError("Unexpected artifact inventory")
    for name in required:
        path = output / name
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or not info.st_size or info.st_nlink != 1:
            raise ValueError("Invalid artifact")
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if inventory[name] != dict(bytes=info.st_size, sha256=digest):
            raise ValueError("Artifact mismatch")


def _validate_header(data, run_id):
    if (data["schema"] != SCHEMA or type(data["schema_version"]) is not int
            or data["schema_version"] not in (VERSION, OCCURRENCE_VERSION, DAILY_VERSION) or data["run_id"] != run_id
            or not re.fullmatch("[0-9a-f]{32}", run_id)):
        raise ValueError("Invalid report identity")
    keys = {"observations", "global_intervals", "source_local", "source_indexes"}
    extended = data["schema_version"] >= OCCURRENCE_VERSION
    daily = data["schema_version"] == DAILY_VERSION
    if daily:
        keys.add("daily")
    if extended:
        keys.add("occurrences")
    for scope in (data["requested_scope"], data["completed_scope"]):
        indexes = scope["source_indexes"]
        if (set(scope) != keys or (extended and scope["occurrences"] is not True)
                or (daily and scope["daily"] is not True)
                or scope["observations"] is not True or scope["global_intervals"] is not True
                or type(indexes) is not list or scope["source_local"] is not bool(indexes)
                or any(type(index) is not int or index != i for i, index in enumerate(indexes))):
            raise ValueError("Invalid scope")
    if data["requested_scope"] != data["completed_scope"]:
        raise ValueError("Incomplete scope")


def _validate_completion(status, run_id):
    if (set(status) != {"schema", "schema_version", "run_id", "disposition", "requested_scope",
                        "completed_scope", "required", "artifacts"}
            or status["disposition"] != "complete"):
        raise ValueError("Invalid completion manifest")
    _validate_header(status, run_id)
    required = _required(len(status["requested_scope"]["source_indexes"]))
    inventory = status["artifacts"]
    if (status["required"] != required or not isinstance(inventory, dict)
            or set(inventory) != set(required)):
        raise ValueError("Invalid completion inventory")
    for entry in inventory.values():
        if (not isinstance(entry, dict) or set(entry) != {"bytes", "sha256"}
                or type(entry["bytes"]) is not int or entry["bytes"] <= 0
                or not re.fullmatch("[0-9a-f]{64}", entry["sha256"])):
            raise ValueError("Invalid artifact metadata")


def _validate_summary(report, run_id, scope):
    _validate_header(report, run_id)
    if report["requested_scope"] != scope:
        raise ValueError("Unexpected summary scope")
    if scope.get("occurrences"):
        validate_occurrences(report)
    elif "occurrences" in report:
        raise ValueError("Unexpected occurrence results")
    if scope.get("daily"):
        validate_daily(report)
    elif "daily" in report:
        raise ValueError("Unexpected daily results")
    local = report["source_intervals"]
    archives = report["provenance"]["archives"]
    if scope["source_local"]:
        if (len(scope["source_indexes"]) != len(archives) or not isinstance(local, list)
                or not isinstance(report["pair_overlap"], dict)):
            raise ValueError("Missing source results")
        for i, (row, archive) in enumerate(zip(local, archives, strict=True)):
            identity = {k: archive[k] for k in ("day", "role", "bytes", "sha256")}
            if (type(row["source_index"]) is not int or row["source_index"] != i
                    or type(row["source"]["bytes"]) is not int or row["source"] != identity):
                raise ValueError("Invalid source identity")
    elif local is not None or report["pair_overlap"] is not None:
        raise ValueError("Unexpected local scope")


def verify_report(output, expected_run_id):
    """Independently verify a retained, unchanged directory against the recorded run ID."""
    try:
        path = output / STATUS
        if not stat.S_ISREG(path.lstat().st_mode):
            return False
        status = _load(path)
        _validate_completion(status, expected_run_id)
        _verify(output, status["required"], status["artifacts"])
        _validate_summary(_load(output / BASE[1]), expected_run_id, status["requested_scope"])
        final = _load(path)
        _validate_completion(final, expected_run_id)
        return final == status
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, RecursionError, ArithmeticError):
        return False


def _publish_completion(output, completed):
    """Validate the closed temporary file. Successful rename commits the report."""
    stream = NamedTemporaryFile(dir=output, prefix=".report-status-", delete=False)
    temporary = Path(stream.name)
    try:
        with stream:
            stream.write(json_bytes(completed))
        proposed = _load(temporary)
        _validate_completion(proposed, completed["run_id"])
        if proposed != completed:
            raise ValueError("Completion status mismatch")
        temporary.replace(output / STATUS)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def generate_report(paths, output, *, source_local=False, occurrences=False, daily=False, slot_inventory=None, **options):
    """Return zero only after atomic publication. Diagnostics contain fixed stages only."""
    try:
        output.mkdir(mode=0o700)
    except OSError:
        print("Batch report needs a fresh private output directory.", file=sys.stderr)
        return 1

    stage = "initializing"
    version = OCCURRENCE_VERSION if occurrences is True else VERSION
    if daily is True:
        version = DAILY_VERSION
    status = dict(schema=SCHEMA, schema_version=version, run_id=uuid4().hex)
    try:
        paths = tuple(paths)
        sources = _inventory(paths)
        scope = dict(observations=True, global_intervals=True, source_local=source_local,
                     source_indexes=list(range(len(sources))) if source_local else [])
        if type(occurrences) is not bool or type(daily) is not bool:
            raise ValueError("Invalid occurrence selection")
        if daily:
            scope["daily"] = True
            occurrences = True
        if occurrences:
            scope["occurrences"] = True
        required = _required(len(scope["source_indexes"]))
        status.update(requested_scope=scope, required=required, disposition="in_progress")
        write_status(output, status)
        stage = "validating inventory evidence"
        evidence = _slot_evidence(slot_inventory, sources)
        stage = "computing and verifying replay"
        slots = {k: v["slots"] for k, v in evidence.items()}
        projection = None
        if occurrences:
            result, private = analyze_batch_with_occurrences(
                paths, source_local=source_local, verified_slots=slots, **options)
            stage = "projecting occurrence evidence"
            projection = project_occurrences(result, private)
            del private
        else:
            result = analyze_batch(paths, source_local=source_local, verified_slots=slots, **options)
        _check_scope(result, sources, source_local)
        daily_data = None
        if daily:
            stage = "projecting daily summaries"
            daily_data = project_daily(result, projection)
        stage = "serializing summaries"
        data = summary(result, status["run_id"], scope, evidence, occurrences=projection, daily=daily_data)
        del daily_data, projection
        _validate_summary(data, status["run_id"], scope)
        inventory = {BASE[1]: _write(output / BASE[1], json_bytes(data)),
                     BASE[0]: _write(output / BASE[0], batch_markdown.render(data).encode("utf-8"))}
        del data  # Render from detached computation without retaining a second copy.
        stage = "rendering RF measurements"
        inventory[BASE[2]] = _write(output / BASE[2], _png(batch_figures.rf_overview(result)))
        stage = "rendering global intervals"
        inventory[BASE[3]] = _write(output / BASE[3], _png(batch_figures.timeline(result)))
        stage = "rendering source intervals"
        for name, local in zip(required[4:], result.get("source_intervals", {}).items(), strict=True):
            inventory[name] = _write(output / name, _png(batch_figures.timeline(result, local)))
        stage = "verifying artifacts"
        _verify(output, required, inventory)
        if occurrences:
            _validate_summary(_load(output / BASE[1]), status["run_id"], scope)
        if _load(output / STATUS) != status:
            raise ValueError("Unexpected status")
        stage = "publishing completion"
        completed = dict(status, disposition="complete", completed_scope=scope, artifacts=inventory)
        _publish_completion(output, completed)
    except (Exception, KeyboardInterrupt) as error:
        try:
            write_status(output, dict(status, disposition="failed", stage=stage))
        except Exception:
            pass
        print(f"Batch report failed while {stage}.", file=sys.stderr)
        return 130 if isinstance(error, KeyboardInterrupt) else 1
    return 0


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # argparse may echo private paths, literal argument values or an unknown option.
        super().error("invalid batch arguments")


def main(argv=None):
    parser = _Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("archives", nargs="+", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True, help="Fresh directory under a trusted parent")
    parser.add_argument("--temp-dir", type=Path, help="Existing private spool directory")
    parser.add_argument("--expected-range", nargs=2, type=date.fromisoformat, metavar=("FIRST", "LAST"))
    parser.add_argument("--timezone", default="America/Los_Angeles")
    parser.add_argument("--max-gap-seconds", default="60")
    parser.add_argument("--capacity", type=int, default=20)
    parser.add_argument("--reference-frequencies", help="Comma-separated downstream SC-QAM MHz")
    parser.add_argument("--slot-inventory", type=Path, help="Private verified slot evidence JSON")
    parser.add_argument("--source-local", action="store_true")
    parser.add_argument("--occurrences", action="store_true",
                        help="Include batch DOCSIS candidate counts and local coverage (schema v2)")
    parser.add_argument("--daily", action="store_true",
                        help="Include daily summaries and occurrences (schema v3)")
    args = parser.parse_args(argv)
    return generate_report(
        args.archives, args.output_dir, temp_dir=args.temp_dir, zone=args.timezone,
        expected_range=tuple(args.expected_range) if args.expected_range else None,
        max_gap=args.max_gap_seconds, capacity=args.capacity, source_local=args.source_local,
        reference=args.reference_frequencies.split(",") if args.reference_frequencies is not None else None,
        slot_inventory=args.slot_inventory, occurrences=args.occurrences, daily=args.daily)


if __name__ == "__main__":
    raise SystemExit(main())
