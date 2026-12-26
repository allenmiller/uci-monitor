"""Offline downstream SC-QAM counter comparisons over one frozen JSONL prefix."""

import argparse
import itertools
import csv
import re
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Optional

import pandas as pd

if __package__:
    from .archive_reader import ArchiveSnapshot
    from .rf_statistics import format_time_axis, save_plot, set_time_limits
else:
    from archive_reader import ArchiveSnapshot
    from rf_statistics import format_time_axis, save_plot, set_time_limits

import matplotlib.pyplot as plt


COUNTERS = ("total_received", "correctable", "uncorrectable")
DELTAS = ("received_delta", "correctable_delta", "uncorrectable_delta")
RATIOS = ("correctable_to_received", "uncorrectable_to_received")
INTERVAL = ("previous_snapshot", "current_snapshot", "previous_utc", "current_utc",
            "interval_seconds")
COVERAGE = ("reference_count", "valid_reference_count", "coverage", "status")
STATES = ("complete", "partial", "unavailable")


def number(value):
    """Normalize nonnegative numeric metadata without accepting bool or NaN."""
    if isinstance(value, bool) or value is None or "_" in str(value):
        return None
    try:
        result = Decimal(str(value))
    except InvalidOperation:
        return None
    if not result.is_finite() or result < 0:
        return None
    if result == 0:
        return Decimal(0)
    # Remove insignificant fractional zeros without Decimal.normalize() rounding.
    text = str(result)
    if "." in text and "E" not in text:
        return Decimal(text.rstrip("0").rstrip("."))
    return result


def counter(value):
    if type(value) is int and value >= 0:
        return value
    if isinstance(value, str) and re.fullmatch(r"[0-9]+", value):
        try:
            return int(value)
        except ValueError:
            pass
    return None


@dataclass
class Channel:
    slot: Optional[Decimal]
    counts: tuple
    reason: str = ""


@dataclass
class Snapshot:
    stamp: pd.Timestamp
    uptime: Optional[Decimal]
    channels: dict
    inactive: dict
    slots: dict


def snapshot(stamp, doc):
    channels, inactive, slots = {}, {}, {}
    ambiguous = set()
    for row in doc.get("ds_table") or []:
        if not isinstance(row, dict):
            raise ValueError("Invalid downstream table entry")
        freq = number(row.get("freq"))
        slot = number(row.get("ch_id"))
        if slot is not None and slot != slot.to_integral_value():
            slot = None
        # Every row claims its slot, even a placeholder with unusable counters.
        # Duplicate active frequencies retain their more specific reason below.
        if slot is not None and slot in slots:
            ambiguous.add(slot)
        if not freq or row.get("state") != "Locked":
            if freq:
                inactive[freq] = slot
            if slot is not None:
                slots.setdefault(slot, "unlocked" if freq else "zero_or_invalid_frequency")
            continue

        if slot is not None:
            slots[slot] = freq
        if freq in channels:
            channels[freq] = Channel(None, (), "duplicate_frequency")
            continue
        counts = tuple(counter(row.get(key)) for key in COUNTERS)
        channels[freq] = Channel(slot, counts)

    for channel in channels.values():
        if channel.reason:
            continue
        if channel.slot in ambiguous:
            channel.reason = "ambiguous_slot"
        elif channel.slot is None:
            channel.reason = "invalid_slot"
        elif None in channel.counts:
            channel.reason = "invalid_counter"
    return Snapshot(stamp, number(doc.get("uptime")), channels, inactive, slots)


def interval_error(previous, current, seconds, max_gap):
    if seconds <= 0:
        return "nonpositive_interval"
    if seconds > max_gap:
        return "excessive_gap"
    if previous.uptime is None or current.uptime is None:
        return "invalid_uptime"
    if current.uptime < previous.uptime:
        return "uptime_decrease"
    return ""


def compare(previous, current, freq, error):
    """Return endpoint slots, one rejection reason, and optional exact increments."""
    left, right = previous.channels.get(freq), current.channels.get(freq)
    slots = (left.slot if left else previous.inactive.get(freq),
             right.slot if right else current.inactive.get(freq))
    if error:
        return slots, error, None
    for endpoint, channel, other in ((previous, left, right), (current, right, left)):
        if channel is None:
            if freq in endpoint.inactive:
                return slots, "unlocked", None
            assignment = endpoint.slots.get(other.slot) if other else None
            if isinstance(assignment, Decimal):
                return slots, "assignment_change", None
            return slots, assignment or "missing_channel", None
        if channel.reason:
            return slots, channel.reason, None
    if left.slot != right.slot:
        return slots, "assignment_change", None
    deltas = tuple(b - a for a, b in zip(left.counts, right.counts))
    decreased = [key for key, change in zip(COUNTERS, deltas) if change < 0]
    if decreased:
        return slots, "decrease:" + "+".join(decreased), None
    return slots, "", deltas


def measures(values):
    """Blank fields represent no valid observations, never a synthetic zero."""
    if values is None:
        return {}
    received, corrected, uncorrected = values
    result = dict(zip(DELTAS, values))
    if received:
        result.update(zip(RATIOS, (Decimal(n) / received for n in (corrected, uncorrected))))
    return result


def totals(values):
    return tuple(map(sum, zip(*values))) if values else None


def coverage(valid, possible):
    return Decimal(valid) / possible if possible else None


@dataclass
class ChannelSummary:
    valid: int = 0
    progress: int = 0
    received: int = 0
    correctable: int = 0
    uncorrectable: int = 0
    max_correctable: int = 0
    max_uncorrectable: int = 0

    def add(self, change):
        received, corrected, uncorrected = change
        self.valid += 1
        self.progress += received > 0
        self.received += received
        self.correctable += corrected
        self.uncorrectable += uncorrected
        self.max_correctable = max(self.max_correctable, corrected)
        self.max_uncorrectable = max(self.max_uncorrectable, uncorrected)

    def row(self, freq, intervals, is_reference):
        values = (self.received, self.correctable, self.uncorrectable)
        return dict(frequency_mhz=freq, reference=is_reference, valid_comparisons=self.valid,
                    rejected_comparisons=intervals - self.valid, received_progress=self.progress,
                    max_correctable=self.max_correctable if self.valid else None,
                    max_uncorrectable=self.max_uncorrectable if self.valid else None,
                    **measures(values if self.valid else None))


def window_summary(window, rows, reference_count):
    name, start, end = window
    selected = [r for r in rows if start <= r["previous_utc"] < end
                and start <= r["current_utc"] < end]
    counts = Counter(r["status"] for r in selected)
    valid = [tuple(r[k] for k in DELTAS) for r in selected if r["status"] == "complete"]
    return dict(window=name, start_utc=start, end_utc=end, intervals=len(selected),
                aggregate_available=bool(valid),
                **{state: counts[state] for state in STATES},
                reference_count=reference_count,
                complete_fraction=coverage(len(valid), len(selected)),
                measurement_coverage=coverage(sum(r["valid_reference_count"] for r in selected),
                                              len(selected) * reference_count),
                max_uncorrectable=max((v[2] for v in valid), default=None),
                **measures(totals(valid)))


def write_csv(path, fields, rows):
    with path.open("x", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: v.isoformat() if isinstance(v, pd.Timestamp) else v
                             for k, v in row.items()})


def frequency_population(archive, reference):
    """Return observed frequencies and the configured or derived reference set."""
    observed = set()
    derived = reference is None
    for stamp, doc in archive:
        item = snapshot(stamp, doc)
        observed.update(item.channels)
        observed.update(item.inactive)
        if derived:
            if reference is None:
                reference = set(item.channels)
            else:
                reference.intersection_update(item.channels)
    return observed, reference or set()


def archive_intervals(archive, max_gap):
    """Yield adjacent snapshots and the shared interval eligibility result."""
    snapshots = (snapshot(stamp, doc) for stamp, doc in archive)
    for i, (left, right) in enumerate(itertools.pairwise(snapshots)):
        seconds = Decimal(right.stamp.value - left.stamp.value) / 1_000_000_000
        yield i, left, right, seconds, interval_error(left, right, seconds, max_gap)


def reference_status(valid, expected):
    if not valid:
        return "unavailable"
    return "complete" if valid == expected else "partial"


def analyze(archive, output, max_gap, reference, top, windows):
    derived = reference is None
    observed, reference = frequency_population(archive, reference)
    archive.report()
    population = ",".join(map(str, sorted(reference)))
    source = "Derived" if derived else "Configured"
    print(f"{source} reference frequencies (MHz):", population or "unavailable")
    frequencies = sorted(observed | reference)
    by_freq = {freq: ChannelSummary() for freq in frequencies}
    intervals, references = [], []
    rejections = Counter()

    def comparisons():
        for i, left, right, seconds, error in archive_intervals(archive, max_gap):
            base = dict(zip(INTERVAL, (i, i + 1, left.stamp, right.stamp, seconds)))
            valid, fixed = [], []
            for freq in frequencies:
                slots, reason, change = compare(left, right, freq, error)
                if change is not None:
                    valid.append(change)
                    by_freq[freq].add(change)
                    if freq in reference:
                        fixed.append(change)
                else:
                    rejections[reason] += 1
                yield dict(**base, frequency_mhz=freq, previous_slot=slots[0],
                           current_slot=slots[1], valid=change is not None, reason=reason,
                           zero_received=change[0] == 0 if change else None,
                           errors_without_received=(change[0] == 0 and any(change[1:]))
                           if change else None, **measures(change))

            status = reference_status(len(fixed), len(reference))
            info = dict(reference_count=len(reference), valid_reference_count=len(fixed),
                        coverage=coverage(len(fixed), len(reference)), status=status)
            references.append(dict(**base, **info, **measures(
                totals(fixed) if status == "complete" else None)))
            intervals.append(dict(**base, **info, interval_error=error,
                                  archive_frequencies=len(observed), valid_channels=len(valid),
                                  variable_coverage=coverage(len(valid), len(observed)),
                                  **{"variable_" + k: v for k, v in zip(DELTAS, totals(valid) or ())}))

    write_csv(output / "channel_deltas.csv", (*INTERVAL, "frequency_mhz", "previous_slot",
              "current_slot", "valid", "reason", "zero_received", "errors_without_received",
              *DELTAS, *RATIOS), comparisons())
    summaries = [summary.row(f, len(intervals), f in reference)
                 for f, summary in by_freq.items()]
    write_csv(output / "channel_summary.csv", ("frequency_mhz", "reference", "valid_comparisons",
              "rejected_comparisons", "received_progress", "max_correctable",
              "max_uncorrectable", *DELTAS, *RATIOS), summaries)
    write_csv(output / "interval_summary.csv", (*INTERVAL, *COVERAGE, "interval_error",
              "archive_frequencies", "valid_channels", "variable_coverage", *("variable_" + k for k in DELTAS)),
              intervals)
    fields = (*INTERVAL, *COVERAGE, *DELTAS, *RATIOS)
    write_csv(output / "reference_summary.csv", fields, references)
    bursts = sorted((r for r in references if r.get("uncorrectable_delta", 0) > 0),
                    key=lambda r: -r["uncorrectable_delta"])
    write_csv(output / "largest_bursts.csv", fields, bursts[:top])
    write_csv(output / "window_summary.csv", ("window", "start_utc", "end_utc",
              "intervals", "aggregate_available", *STATES, "reference_count", "complete_fraction",
              "measurement_coverage", "max_uncorrectable", *DELTAS, *RATIOS),
              (window_summary(w, references, len(reference)) for w in windows))
    print("Reference intervals:", dict(Counter(r["status"] for r in references)))
    print("Rejected channel comparisons:", dict(rejections))
    complete = [tuple(r[k] for k in DELTAS) for r in references if r["status"] == "complete"]
    print("Complete reference totals:", measures(totals(complete)) or "unavailable")
    plots(output, archive, references, summaries)


def plots(output, archive, rows, summaries):
    def time_axis(ax):
        format_time_axis(ax)
        if archive.start is not None:
            set_time_limits(ax, archive.start, archive.end)
        ax.set_xlabel("Current observation (UTC)")

    def unavailable(ax):
        ax.text(.5, .5, "No valid measurements", transform=ax.transAxes, ha="center")

    fig, axes = plt.subplots(2, 1, figsize=(13, 7))
    complete = [r for r in rows if r["status"] == "complete"]
    for ax, key in zip(axes, DELTAS[1:]):
        if complete:
            ax.scatter([r["current_utc"] for r in complete], [r[key] for r in complete], s=10)
        else:
            unavailable(ax)
        ax.set_yscale("symlog", linthresh=1)
        ax.set_ylabel(key.replace("_", " ").capitalize())
        time_axis(ax)
    axes[0].set_title("Complete reference intervals only")
    save_plot(fig, output, "01_codeword_timeline.png")

    fig, ax = plt.subplots(figsize=(13, 5))
    measured = [r for r in summaries if r["valid_comparisons"]]
    if measured:
        for key, marker in zip(DELTAS[1:], ("o", "x")):
            ax.scatter([str(r["frequency_mhz"]) for r in measured],
                       [r[key] for r in measured], marker=marker, label=key.split("_")[0])
        ax.tick_params(axis="x", labelrotation=60)
        ax.legend()
    else:
        unavailable(ax)
    ax.set_yscale("symlog", linthresh=1)
    ax.set_xlabel("Frequency (MHz)")
    ax.set_ylabel("Observed increments over valid intervals")
    ax.set_title("Channel totals (coverage varies by frequency)")
    save_plot(fig, output, "02_codeword_frequency.png")

    fig, ax = plt.subplots(figsize=(13, 4))
    for state, marker in zip(STATES, ("o", "^", "x")):
        selected = [r for r in rows if r["status"] == state]
        if selected:
            ax.scatter([r["current_utc"] for r in selected],
                       [r["valid_reference_count"] for r in selected], marker=marker, label=state)
    if rows:
        ax.legend()
        ax.set_title(f"Reference coverage ({rows[0]['reference_count']} frequencies)")
    else:
        unavailable(ax)
    ax.set_ylabel("Valid reference channels")
    time_axis(ax)
    save_plot(fig, output, "03_measurement_coverage.png")


def frequencies_arg(text):
    values = [number(t.strip()) for t in text.split(",")]
    if not all(values) or len(set(values)) != len(values):
        raise argparse.ArgumentTypeError("expected distinct positive frequencies in MHz")
    return set(values)


def window_arg(text):
    try:
        name, start, end = text.split(",")
        name = name.strip()
        iso = (r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2}(\.\d{1,9})?)?"
               r"(Z|[+-]\d{2}:?\d{2})")
        if not name or not all(re.fullmatch(iso, t) for t in (start, end)):
            raise ValueError
        start, end = pd.Timestamp(start), pd.Timestamp(end)
        if start.tzinfo is None or end.tzinfo is None or start >= end:
            raise ValueError
        return name, start.tz_convert("UTC"), end.tz_convert("UTC")
    except (ValueError, OverflowError):
        raise argparse.ArgumentTypeError("expected name,start,end with ordered ISO timestamps and zones") from None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--output-dir", type=Path, default=Path("data/analysis/codewords"),
                        help="New or private empty directory (default data/analysis/codewords)")
    parser.add_argument("--max-gap-seconds", type=number, default=Decimal(60),
                        help="Largest valid interval, inclusive (default 60)")
    parser.add_argument("--reference-frequencies", type=frequencies_arg, metavar="MHz,MHz,...",
                        help="Fixed set, otherwise intersect active frequencies across snapshots")
    parser.add_argument("--top", type=int, default=10, help="Burst ranking length (default 10)")
    parser.add_argument("--window", type=window_arg, action="append", default=[],
                        metavar="NAME,START,END", help="Repeatable half-open ISO window with zones")
    args = parser.parse_args(argv)
    if not args.max_gap_seconds or args.top < 1:
        parser.error("gap and top must be strictly positive")
    if len({w[0] for w in args.window}) != len(args.window):
        parser.error("window names must be unique")
    archive = ArchiveSnapshot(args.archive)
    output = args.output_dir
    output.mkdir(mode=0o700, parents=True, exist_ok=True)
    if output.stat().st_mode & 0o077:
        parser.error("output directory must deny all group and other-user access")
    if any(output.iterdir()):
        parser.error("choose a new or empty output directory")
    analyze(archive, output, args.max_gap_seconds, args.reference_frequencies, args.top, args.window)


if __name__ == "__main__":
    main()
