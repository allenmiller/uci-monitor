"""Offline coverage of the exported DOCSIS log. Raw lines never leave the comparison pass."""

import argparse
import csv
import math
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path
from zoneinfo import ZoneInfo

import matplotlib.pyplot as plt
import pandas as pd

if __package__:
    from .archive_reader import ArchiveSnapshot
    from .docsis_events import (EVENT_RE, classify_event, extract_events,
                                parse_event_metadata, resolve_timestamp)
    from .rf_statistics import format_time_axis, save_plot, set_time_limits
else:
    from archive_reader import ArchiveSnapshot
    from docsis_events import (EVENT_RE, classify_event, extract_events,
                               parse_event_metadata, resolve_timestamp)
    from rf_statistics import format_time_axis, save_plot, set_time_limits


HISTORY = ("oldest_event_utc", "newest_event_utc", "span_seconds",
           "newest_age_seconds", "timestamps_usable")
CAPACITY = ("at_capacity", "above_capacity", "at_or_above_capacity")
SNAPSHOTS = ("snapshot", "capture_utc", "status", "entry_count", "timestamped_count",
             "malformed_count", "ambiguous_count", *HISTORY, *CAPACITY)
BOUNDS = ("previous_snapshot", "current_snapshot", "previous_utc", "current_utc")
OVERLAP = ("common", "added", "removed", "zero_overlap_populated",
           "partial_overlap", "possible_saturation", "separation_seconds")
TRANSITIONS = (*BOUNDS, "interval_seconds", "previous_count", "current_count",
               "valid", "reason", "uptime_decrease", "empty_transition",
               "content_changed", "order_only", *OVERLAP, *CAPACITY)
CHANGES = (*BOUNDS, "window_seconds", "since_previous_change_seconds",
           *OVERLAP, *CAPACITY, "malformed_count", "ambiguous_count", *HISTORY)


def seconds(end, start):
    return (end.value - start.value) / 1_000_000_000


def uptime(doc):
    try:
        value = Decimal(str(doc.get("uptime")))
    except InvalidOperation:
        return None
    return value if value.is_finite() and value >= 0 else None


def measure(index, capture, doc, zone, capacity, folds, *, sightings=None):
    log = doc.get("ev_log_docsis")
    row = dict(snapshot=index, capture_utc=capture)
    if not isinstance(log, str):
        row["status"] = "missing" if "ev_log_docsis" not in doc else "invalid"
        row["entry_count"] = None
        return row, None

    lines = [line for line in log.splitlines() if line.strip()]
    count = len(lines)
    times = []
    uncertain = 0
    for ordinal, line in enumerate(lines):
        match = EVENT_RE.match(line)
        if sightings is not None:
            # Preserve every nonblank line's position, never its raw contents.
            sighting = dict(snapshot=index, capture_utc=capture, ordinal=ordinal,
                            status="unparsed", event_utc=None)
            sightings.append(sighting)
            if match:
                message = match[2].strip()
                sighting.update(status="unresolved", event_type=classify_event(message),
                                **parse_event_metadata(message))
        if not match:
            continue
        try:
            stamp, ambiguous = resolve_timestamp(match[1], float(doc["time"]), zone)
        except (ValueError, KeyError, TypeError, OSError, OverflowError):
            continue
        if ambiguous:
            uncertain += 1
            # Same first provisional interpretation as extract_events.
            local = stamp.astimezone(zone).replace(tzinfo=None)
            stamp = folds.setdefault((local, match[2].strip()), stamp)
        times.append(pd.Timestamp(stamp))
        if sightings is not None:
            sighting.update(status="ambiguous" if ambiguous else "resolved",
                            event_utc=times[-1])

    row.update(status="populated" if lines else "empty", entry_count=count,
               timestamped_count=len(times), malformed_count=count - len(times),
               ambiguous_count=uncertain, timestamps_usable=bool(times) and
               len(times) == count and not uncertain, at_capacity=count == capacity,
               above_capacity=count > capacity, at_or_above_capacity=count >= capacity)
    if times:
        oldest, newest = min(times), max(times)
        row.update(oldest_event_utc=oldest, newest_event_utc=newest,
                   span_seconds=seconds(newest, oldest),
                   newest_age_seconds=seconds(capture, newest))
    return row, lines


def compare(previous, current, max_gap, *, interval_seconds=None):
    old, before, old_up = previous
    new, after, new_up = current
    interval = (seconds(new["capture_utc"], old["capture_utc"])
                if interval_seconds is None else interval_seconds)
    decrease = None if None in (old_up, new_up) else new_up < old_up
    reasons = []
    for side, row in (("previous", old), ("current", new)):
        if row["entry_count"] is None:
            reasons.append(side + "_" + row["status"])
    if interval < 0:
        reasons.append("clock_regression")
    elif interval == 0:
        reasons.append("equal_timestamp")
    elif interval > max_gap:
        reasons.append("excessive_gap")
    if decrease:
        reasons.append("uptime_decrease")

    pair = dict(previous_snapshot=old["snapshot"], current_snapshot=new["snapshot"],
                previous_utc=old["capture_utc"], current_utc=new["capture_utc"],
                interval_seconds=interval, previous_count=old["entry_count"],
                current_count=new["entry_count"], valid=not reasons,
                reason="|".join(reasons), uptime_decrease=decrease)
    pair.update({k: new.get(k) for k in CAPACITY})
    if reasons:
        return pair

    left, right = Counter(before), Counter(after)
    common = sum((left & right).values())
    removed, added = sum((left - right).values()), sum((right - left).values())
    if common + removed != len(before) or common + added != len(after):
        raise ValueError("Log multiplicities did not reconcile")
    replacement = bool(before and after and not common)
    pair.update(common=common, removed=removed, added=added,
                content_changed=left != right, order_only=left == right and before != after,
                zero_overlap_populated=replacement, partial_overlap=bool(common and left != right),
                possible_saturation=replacement and new["at_or_above_capacity"])
    if bool(before) != bool(after):
        pair["empty_transition"] = "to_empty" if before else "from_empty"
    if old["timestamps_usable"] and new["timestamps_usable"]:
        gap = seconds(new["oldest_event_utc"], old["newest_event_utc"])
        if gap > 0:
            pair["separation_seconds"] = gap
    return pair


def analyze(archive, zone, capacity, max_gap):
    snapshots, transitions, changes = [], [], []
    previous = last_change = None
    folds = {}
    for index, (capture, doc) in enumerate(archive):
        row, lines = measure(index, capture, doc, zone, capacity, folds)
        snapshots.append(row)
        current = row, lines, uptime(doc)
        if previous is not None:
            pair = compare(previous, current, max_gap)
            transitions.append(pair)
            if not pair["valid"]:
                last_change = None
            elif pair["content_changed"]:
                change = {key: pair.get(key, row.get(key)) for key in CHANGES}
                change["window_seconds"] = pair["interval_seconds"]
                if last_change is not None:
                    change["since_previous_change_seconds"] = seconds(capture, last_change)
                changes.append(change)
                last_change = capture
        previous = current
    return snapshots, transitions, changes


def describe(label, values):
    series = pd.Series(values, dtype=float)
    if series.empty:
        print(f"{label}: n=0 unavailable")
        return
    stats = series.describe(percentiles=[.5, .9, .95, .99])
    print(f"{label} (seconds): n={len(series)}", " ".join(
        f"{'median' if k == '50%' else k}={stats[k]:.6f}"
        for k in ("min", "50%", "mean", "90%", "95%", "99%", "max")))


def delays(events):
    if events.empty:
        print("Delay population: no events")
        return []
    delay = events.observation_delay_seconds
    finite = delay.map(math.isfinite)
    initial = events.initial_snapshot
    ambiguous = events.ambiguous_local_time
    outside = ~events.within_capture_period
    negative = finite & delay.lt(0)
    print(f"Delay population: n={len(events)} initial={initial.sum()} subsequent={(~initial).sum()} "
          f"ambiguous={ambiguous.sum()} negative={negative.sum()} invalid={(~finite).sum()} "
          f"outside={outside.sum()}")
    return delay[finite & ~(initial | ambiguous | outside | negative)].tolist()


def summarize(snapshots, transitions, changes, valid_delays):
    available = [r for r in snapshots if r["entry_count"] is not None]
    valid = [r for r in transitions if r["valid"]]
    print("Log status:", dict(Counter(r["status"] for r in snapshots)))
    print("Entry distribution:", dict(sorted(Counter(r["entry_count"] for r in available).items())))
    print(f"Transitions: n={len(transitions)} valid={len(valid)} changes={len(changes)} "
          f"order_only={sum(p['order_only'] for p in valid)}")
    print("Discontinuities:", dict(Counter(reason for p in transitions if not p["valid"]
                                           for reason in p["reason"].split("|"))))
    for label, rows in (("Available", available), ("Changed", changes)):
        for key in CAPACITY:
            count = sum(r[key] for r in rows)
            fraction = f"{count / len(rows):.3%}" if rows else "unavailable"
            print(f"{label} {key}: {count}/{len(rows)} ({fraction})")
    for key in ("zero_overlap_populated", "partial_overlap", "possible_saturation"):
        print(f"{key}: {sum(c[key] for c in changes)}/{len(changes)}")
    print("Zero overlap populated at exact capacity:",
          sum(c["zero_overlap_populated"] and c["at_capacity"] for c in changes))
    print("Empty boundaries:", dict(Counter(p["empty_transition"] for p in valid
                                             if p.get("empty_transition"))))
    usable = [r for r in available if r["timestamps_usable"]]
    print("Snapshots with malformed lines:", sum(r["malformed_count"] > 0 for r in available))
    print("Snapshots with ambiguous times:", sum(r["ambiguous_count"] > 0 for r in available))
    print("Negative newest ages:", sum(r.get("newest_age_seconds", 0) < 0 for r in available))
    describe("Newest age", [r["newest_age_seconds"] for r in usable if r["newest_age_seconds"] >= 0])
    for label, rows in (("observation-weighted", available), ("at valid changes", changes)):
        describe(f"Full log span, {label}", [
            r["span_seconds"] for r in rows if r["at_or_above_capacity"] and r["timestamps_usable"]
        ])

    # Keep measured gaps in the CSVs, but exclude future-relative endpoints here.
    candidates = [r for r in changes if r["separation_seconds"] is not None]
    separations = [
        r["separation_seconds"] for r in candidates
        if snapshots[r["previous_snapshot"]]["newest_age_seconds"] >= 0
        and r["newest_age_seconds"] >= 0
    ]
    print("Positive separations excluded for negative age:", len(candidates) - len(separations))
    describe("Positive separation", separations)
    describe("Change cadence", [r["since_previous_change_seconds"] for r in changes
                                if r["since_previous_change_seconds"] is not None])
    describe("First observation delay", valid_delays)


def charts(archive, output, capacity, snapshots, changes, valid_delays):
    cadence = [r for r in changes if r["since_previous_change_seconds"] is not None]
    if cadence:
        fig, ax = plt.subplots(figsize=(14, 4))
        ax.scatter([r["current_utc"] for r in cadence],
                   [r["since_previous_change_seconds"] for r in cadence], s=15)
        ax.set_title("Intervals between observed content changes within continuous segments")
        ax.set_ylabel("Interval (s)")
        set_time_limits(ax, archive.start, archive.end)
        format_time_axis(ax)
        save_plot(fig, output, "01_log_refresh_cadence.png")
    else:
        print("Skipped cadence: no consecutive changes in a continuous segment")

    available = [r for r in snapshots if r["entry_count"] is not None]
    if available:
        fig, axes = plt.subplots(3, 1, figsize=(14, 8), sharex=True)
        axes[0].set_title("Exported log coverage and overlap")
        axes[0].axhline(capacity, ls="--", color="darkorange", label="Assumed capacity")
        axes[0].legend()
        for ax, rows, time, field, label in (
            (axes[0], available, "capture_utc", "entry_count", "Entries"),
            (axes[1], [r for r in available if r["timestamps_usable"]],
             "capture_utc", "span_seconds", "History (s)"),
            (axes[2], changes, "current_utc", "common", "Shared entries\nat changes"),
        ):
            if rows:
                ax.scatter([r[time] for r in rows], [r[field] for r in rows], s=9)
            else:
                ax.text(.5, .5, "Unavailable", transform=ax.transAxes, ha="center")
                ax.set_yticks([])
            format_time_axis(ax)
            if ax is not axes[-1]:
                ax.set_xlabel("")
            ax.set_ylabel(label)
        set_time_limits(axes[-1], archive.start, archive.end)
        save_plot(fig, output, "02_log_saturation.png")
    else:
        print("Skipped saturation: no available logs")

    if valid_delays:
        fig, ax = plt.subplots(figsize=(10, 5))
        ax.hist(valid_delays, bins="sturges")
        ax.set_title("First observation of noninitial, in-period events with usable delays")
        ax.set_xlabel("First capture minus reconstructed event time (s)")
        ax.set_ylabel("Occurrences")
        save_plot(fig, output, "03_event_observation_delay.png")
    else:
        print("Skipped delay: no eligible events")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--timezone", default="America/Los_Angeles")
    parser.add_argument("--capacity", type=int, default=20)
    parser.add_argument("--max-gap-seconds", type=float, default=60)
    args = parser.parse_args()
    if args.capacity <= 0 or not math.isfinite(args.max_gap_seconds) or args.max_gap_seconds <= 0:
        parser.error("Capacity and maximum gap must be finite and positive")
    zone = ZoneInfo(args.timezone)
    output = args.output_dir
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    archive = ArchiveSnapshot(args.archive)
    snapshots, transitions, changes = analyze(archive, zone, args.capacity, args.max_gap_seconds)
    events, _ = extract_events(archive, zone)
    valid_delays = delays(events)
    archive.report()
    print(f"Zone={zone} assumed capacity={args.capacity} max gap={args.max_gap_seconds}s")
    summarize(snapshots, transitions, changes, valid_delays)
    for name, columns, rows in (("snapshots", SNAPSHOTS, snapshots),
                                ("transitions", TRANSITIONS, transitions),
                                ("changes", CHANGES, changes)):
        with (output / f"docsis_log_{name}.csv").open("x", newline="") as target:
            writer = csv.DictWriter(target, fieldnames=columns)
            writer.writeheader()
            writer.writerows(rows)
    charts(archive, output, args.capacity, snapshots, changes, valid_delays)


if __name__ == "__main__":
    main()
