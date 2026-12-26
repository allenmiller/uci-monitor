"""Compose an offline connection-health summary from one frozen JSONL archive."""

import argparse
from collections import Counter
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import stat
import subprocess
import sys
from tempfile import NamedTemporaryFile
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .archive_reader import ArchiveSnapshot
from . import codeword_errors as codewords
from . import docsis_events, docsis_log_coverage, health_figures, rf_statistics


def json_bytes(value):
    def encode(item):
        if isinstance(item, Decimal):
            return str(item)
        raise TypeError(f"Unexpected report value: {type(item).__name__}")

    return (json.dumps(value, indent=2, sort_keys=True, default=encode,
                       allow_nan=False) + "\n").encode("utf-8")


def write_status(output, status):
    """Readers only see a complete status file, even during replacement."""
    stream = NamedTemporaryFile(dir=output, prefix=".report-status-", delete=False)
    temporary = Path(stream.name)
    try:
        with stream:
            stream.write(json_bytes(status))
        temporary.replace(output / "report-status.json")
    finally:
        temporary.unlink(missing_ok=True)


def source_revision():
    root = Path(__file__).resolve().parents[1]
    command = ["git", "--no-optional-locks", "-C", str(root)]
    try:
        revision = subprocess.check_output(
            command + ["rev-parse", "--verify", "HEAD"], stderr=subprocess.DEVNULL, text=True
        ).strip()
        changes = subprocess.check_output(
            command + ["status", "--porcelain", "--untracked-files=all", "--", "analysis"],
            stderr=subprocess.DEVNULL,
        )
    except (OSError, subprocess.CalledProcessError):
        return {"git_revision": None, "analysis_worktree_dirty": None}
    return {"git_revision": revision, "analysis_worktree_dirty": bool(changes)}


def table_records(frame):
    return frame.astype(object).where(frame.notna(), None).to_dict("records")


def summarize_codewords(archive, max_gap, configured_reference):
    _, reference = codewords.frequency_population(archive, configured_reference)
    frequencies = sorted(reference)
    counts = Counter()
    rejections = Counter()
    totals = codewords.ChannelSummary()
    gaps = {"over_threshold": 0, "equal_timestamps": 0, "clock_regressions": 0}
    valid_comparisons = without_progress = 0
    intervals = []
    peak = None
    for _, previous, current, elapsed, error in codewords.archive_intervals(archive, max_gap):
        gaps["over_threshold"] += elapsed > max_gap
        gaps["equal_timestamps"] += elapsed == 0
        gaps["clock_regressions"] += elapsed < 0
        eligible = []
        for frequency in frequencies:
            _, reason, change = codewords.compare(previous, current, frequency, error)
            if change is None:
                rejections[reason] += 1
            else:
                eligible.append(change)
        valid_comparisons += len(eligible)
        disposition = codewords.reference_status(len(eligible), len(reference))
        counts[disposition] += 1
        change = codewords.totals(eligible) if disposition == "complete" else None
        rate = Decimal(change[2]) / elapsed if change is not None else None
        intervals.append(health_figures.CodewordInterval(
            previous.stamp, current.stamp, elapsed > max_gap, rate
        ))
        if disposition != "complete":
            continue
        totals.add(change)
        without_progress += change[0] == 0 and any(change[1:])
        if peak is None or change[2] > peak["uncorrectable_delta"]:
            peak = {
                "previous_capture_utc": previous.stamp.isoformat(),
                "current_capture_utc": current.stamp.isoformat(),
                "elapsed_seconds": elapsed,
                "uncorrectable_delta": change[2],
                "uncorrectable_per_second": rate,
            }
    combined = (totals.received, totals.correctable, totals.uncorrectable)
    return intervals, gaps, {
        "adjacent_pairs": len(intervals),
        "reference_source": "derived" if configured_reference is None else "configured",
        "reference_frequencies_mhz": frequencies,
        "reference_status_counts": {state: counts[state] for state in codewords.STATES},
        "reference_channel_rejections": dict(rejections),
        "valid_reference_channel_comparisons": valid_comparisons,
        "possible_reference_channel_comparisons": len(intervals) * len(reference),
        "complete_pairs_with_errors_without_received": without_progress,
        "complete_pair_totals": ({
            **dict.fromkeys(codewords.RATIOS),
            **codewords.measures(combined),
        } if totals.valid else None),
        "largest_uncorrectable_burst": peak,
    }


def summarize_events(archive, zone):
    events, stats = docsis_events.extract_events(archive, zone)
    structured = events.loc[events["cm_status_code"].notna()]
    in_span = int(events["within_capture_period"].sum())
    before_span = int(events["event_time"].lt(archive.start).sum()) if not events.empty else 0
    return events, {
        "observed_occurrences": len(events),
        "event_time_in_span": in_span,
        "event_time_before_span": before_span,
        "event_time_after_span": len(events) - in_span - before_span,
        "initial_snapshot_occurrences": int(events["initial_snapshot"].sum()),
        "ambiguous_occurrences": int(events["ambiguous_local_time"].sum()),
        "parsing_counts": dict(stats),
        "by_type_and_severity": table_records(
            docsis_events.count_events(events, ["event_type", "severity"])
        ),
        "by_code_channel_and_profile": table_records(
            docsis_events.count_events(structured, docsis_events.STATUS_KEYS)
        ),
    }


def summarize_log_coverage(archive, zone, capacity, max_gap):
    snapshots, transitions, changes = docsis_log_coverage.analyze(
        archive, zone, capacity, max_gap
    )
    counts = Counter(row["status"] for row in snapshots)
    return {
        "log_status_counts": {
            kind: counts[kind] for kind in ("missing", "invalid", "empty", "populated")
        },
        "valid_adjacent_pairs": sum(row["valid"] for row in transitions),
        "invalid_adjacent_pairs": sum(not row["valid"] for row in transitions),
        "observed_log_changes": len(changes),
        "possible_saturation_changes": sum(row["possible_saturation"] for row in changes),
    }


def markdown_summary(summary):
    observations = summary["observations"]
    gaps = observations["gaps"]
    counters = summary["codewords"]
    dispositions = counters["reference_status_counts"]
    events = summary["events"]
    logs = summary["log_coverage"]
    settings = summary["provenance"]
    totals = counters["complete_pair_totals"]
    peak = counters["largest_uncorrectable_burst"]
    if peak is None:
        burst = "Unavailable (no complete reference comparisons)"
    elif peak["uncorrectable_delta"] == 0:
        burst = "0 (no uncorrectable increments observed in complete reference comparisons)"
    else:
        burst = str(peak["uncorrectable_delta"])
    availability = "unavailable" if not observations["count"] else "observed window only"

    def display(value):
        return "Unavailable" if value is None else str(value)

    def display_rf(value):
        return "Unavailable" if value is None else f"{value:.2f}"

    lines = [
        "# Frozen-window connection health",
        "",
        f"Measurement scope: {availability}.",
        "",
        f"- Observations: {observations['count']}",
        f"- Observed UTC span: {display(observations['earliest_capture_utc'])} to "
        f"{display(observations['latest_capture_utc'])}",
        f"- Adjacent gaps over {settings['max_gap_seconds']} s: {gaps['over_threshold']}",
        f"- Equal timestamps: {gaps['equal_timestamps']}. Clock regressions: "
        f"{gaps['clock_regressions']}.",
        f"- Ignored unterminated bytes: {observations['ignored_tail_bytes']}",
        "",
        "## Downstream SC-QAM counters",
        "",
        f"- {counters['reference_source'].capitalize()} reference frequencies: "
        f"{len(counters['reference_frequencies_mhz'])}",
        f"- Adjacent pairs: {counters['adjacent_pairs']} "
        f"({dispositions['complete']} complete, {dispositions['partial']} partial, "
        f"{dispositions['unavailable']} unavailable)",
        f"- Complete-pair corrected increments: {display(totals and totals['correctable_delta'])}",
        f"- Complete-pair uncorrectable increments: {display(totals and totals['uncorrectable_delta'])}",
        f"- Largest complete-pair uncorrectable burst: {burst}",
        "",
        "Counter fractions use received increments. They do not measure IP packet loss.",
        "",
        "## RF observations",
        "",
        f"- Active channel rows: {summary['rf']['active_channel_rows']}",
        f"- Channel type/frequency groups: {len(summary['rf']['channels'])}",
    ]
    if summary["rf"]["channels"]:
        lines.extend([
            "",
            "| Type | Frequency (MHz) | Observations | Channel rows | Valid power | "
            "Median power (dBmV) | Valid SNR | Median SNR (dB) |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ])
        for channel in summary["rf"]["channels"]:
            lines.append(
                f"| {channel['channel_type']} | {channel['freq']:g} | {channel['observations']} | "
                f"{channel['channel_rows']} | {channel['valid_power_count']} | "
                f"{display_rf(channel['power_median'])} | {channel['valid_snr_count']} | "
                f"{display_rf(channel['snr_median'])} |"
            )
    lines.extend([
        "",
        "## DOCSIS observations and coverage",
        "",
        f"- Deduplicated occurrences: {events['observed_occurrences']} "
        f"({events['event_time_in_span']} reconstructed in span; "
        f"{events['initial_snapshot_occurrences']} first seen in the initial snapshot)",
        f"- Ambiguous occurrences: {events['ambiguous_occurrences']}. Unresolved timestamp "
        f"lines: {events['parsing_counts'].get('unresolved_timestamps', 0)}.",
        "- Exported log snapshots: " + ", ".join(
            f"{count} {kind}" for kind, count in logs["log_status_counts"].items()
        ),
        f"- Valid adjacent log pairs: {logs['valid_adjacent_pairs']}. Possible saturation "
        f"changes: {logs['possible_saturation_changes']} of {logs['observed_log_changes']} "
        f"at an assumed {settings['log_capacity_assumption']}-entry limit.",
        "",
        "Observed event counts do not establish event completeness or connection availability.",
        "",
        "See health-summary.json for grouped statistics and input provenance. Use the report "
        "only when report-status.json is complete and its inventory matches the summaries and figures.",
    ])
    return "\n".join(lines) + "\n"


def generate_report(input_path, output, zone, max_gap, capacity, reference):
    """Return a CLI disposition without disclosing source data in diagnostics."""
    try:
        output.mkdir(mode=0o700)
    except OSError:
        print("Connection-health report failed: could not create a new output directory.",
              file=sys.stderr)
        return 1

    stage = "initializing status"
    provenance = None
    try:
        write_status(output, {"disposition": "in_progress"})
        stage = "opening the archive"
        archive = ArchiveSnapshot(input_path)
        if not stat.S_ISREG(archive.original.st_mode):
            raise ValueError("Expected a regular input file")
        source_digest = archive.prefix_sha256()
        provenance = {
            "input_sha256": source_digest,
            "input_bytes": archive.size,
            "event_timezone": zone.key,
            "max_gap_seconds": max_gap,
            "log_capacity_assumption": capacity,
            **source_revision(),
        }
        stage = "RF statistics"
        rf, snapshots = rf_statistics.read_archive(archive)
        active = rf.loc[rf["active"]]
        channels = rf_statistics.summarize_channels(
            active, len(snapshots), include_measurement_counts=True
        ).reset_index()

        stage = "codeword counters"
        intervals, gaps, counter_summary = summarize_codewords(archive, max_gap, reference)
        stage = "DOCSIS events"
        events, event_summary = summarize_events(archive, zone)
        stage = "rolling-log coverage"
        log_summary = summarize_log_coverage(archive, zone, capacity, max_gap)

        stage = "writing summary artifacts"
        summary = {
            "schema_version": 1,
            "provenance": provenance,
            "observations": {
                "count": len(snapshots),
                "ignored_tail_bytes": archive.ignored_tail_bytes,
                "gaps": gaps,
                **{
                    f"{label}_capture_utc": stamp.isoformat() if stamp is not None else None
                    for label, stamp in zip(("first", "last", "earliest", "latest"),
                                            (archive.first, archive.last, archive.start, archive.end))
                },
            },
            "rf": {"active_channel_rows": len(active), "channels": table_records(channels)},
            "codewords": counter_summary,
            "events": event_summary,
            "log_coverage": log_summary,
        }
        artifacts = {
            "health-summary.md": markdown_summary(summary).encode("utf-8"),
            "health-summary.json": json_bytes(summary),
        }
        for name, content in artifacts.items():
            with (output / name).open("xb") as stream:
                stream.write(content)
        stage = "rendering the RF figure"
        figure = health_figures.rf_overview(active, intervals, archive.start, archive.end)
        with (output / "rf-overview.png").open("xb") as stream:
            figure.savefig(stream, format="png", dpi=160)
        stage = "rendering the combined timeline"
        figure = health_figures.codewords_and_events(
            intervals, events, event_summary["parsing_counts"], archive.start, archive.end
        )
        with (output / "codewords-and-events.png").open("xb") as stream:
            figure.savefig(stream, format="png", dpi=160)

        stage = "verifying report artifacts"
        inventory = {}
        for name in (*artifacts, "rf-overview.png", "codewords-and-events.png"):
            artifact = output / name
            with artifact.open("rb") as stream:
                inventory[name] = {"bytes": artifact.stat().st_size,
                                   "sha256": hashlib.file_digest(stream, "sha256").hexdigest()}
        stage = "verifying the input prefix"
        if archive.prefix_sha256() != source_digest:
            raise ValueError("Input prefix changed during analysis")
        stage = "publishing completion status"
        write_status(output, {
            "disposition": "complete",
            "provenance": provenance,
            "artifacts": inventory,
        })
    except Exception:
        try:
            write_status(output, {"disposition": "failed", "stage": stage, "provenance": provenance})
        except (OSError, ValueError):
            # An absent or still in-progress status is already incomplete.
            pass
        print(f"Connection-health report failed while {stage}.", file=sys.stderr)
        return 1
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True,
                        help="New private directory under an existing trusted parent")
    parser.add_argument("--timezone", default="America/Los_Angeles", help="Modem event timezone")
    parser.add_argument("--max-gap-seconds", type=codewords.number, default=Decimal(60))
    parser.add_argument("--capacity", type=int, default=20, help="Assumed exported log capacity")
    parser.add_argument("--reference-frequencies", type=codewords.frequencies_arg,
                        help="Fixed downstream SC-QAM frequencies in MHz")
    args = parser.parse_args(argv)
    if not args.max_gap_seconds or args.capacity <= 0:
        parser.error("maximum gap and log capacity must be positive")
    try:
        zone = ZoneInfo(args.timezone)
    except (ValueError, ZoneInfoNotFoundError):
        parser.error("expected a valid modem event timezone")
    try:
        return generate_report(args.archive, args.output_dir, zone, args.max_gap_seconds,
                               args.capacity, args.reference_frequencies)
    except KeyboardInterrupt:
        print("Connection-health report interrupted.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
