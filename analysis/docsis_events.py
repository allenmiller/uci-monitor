#!/usr/bin/env python3

import argparse
import re

from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

if __package__:
    from .archive_reader import ArchiveSnapshot
    from .rf_statistics import format_time_axis, read_archive, save_plot, set_time_limits
else:
    from archive_reader import ArchiveSnapshot
    from rf_statistics import format_time_axis, read_archive, save_plot, set_time_limits

import matplotlib.pyplot as plt


EVENT_RE = re.compile(
    r"^\s*(\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2})\s+(.*)$"
)

STATUS_RE = re.compile(
    r"Event Type Code:\s*(\d+)",
    re.IGNORECASE,
)

TRANSITIONS = [
    "2026-12-16T06:03:37Z",
    "2026-12-16T06:15:05Z",
    "2026-12-16T11:35:36Z",
]

WINDOWS = {
    "Temporary RF transitions": (
        "2026-12-16T05:50:00Z",
        "2026-12-16T06:35:00Z",
    ),
    "477 MHz SNR anomaly": (
        "2026-12-16T08:35:00Z",
        "2026-12-16T10:00:00Z",
    ),
    "Sustained RF transition": (
        "2026-12-16T11:15:00Z",
        "2026-12-16T12:00:00Z",
    ),
    "OFDM observation recovery": (
        "2026-12-16T13:15:00Z",
        "2026-12-16T13:45:00Z",
    ),
}


def classify_event(message):
    text = message.lower()

    if "t3 time" in text:
        return "T3 timeout"

    if "t4 time" in text:
        return "T4 timeout"

    if "cm-status" in text:
        match = STATUS_RE.search(message)

        if match:
            return f"CM-STATUS {match.group(1)}"

        return "CM-STATUS unknown"

    if "partial service" in text:
        return "Partial service"

    if "ranging" in text:
        return "Other ranging"

    if "sync" in text:
        return "Synchronization"

    return "Other"


def resolve_timestamp(text, device_time, zone):
    reference = datetime.fromtimestamp(
        device_time, tz=timezone.utc
    )

    local_reference = reference.astimezone(zone)

    # Choose the nearest calendar year before testing DST validity. A
    # nonexistent spring-forward time must not fall back to a different year.
    dates = []
    for year in range(local_reference.year - 1, local_reference.year + 2):
        try:
            dates.append(datetime.strptime(f"{year}-{text}", "%Y-%m-%d %H:%M:%S"))
        except ValueError:
            continue
    if not dates:
        raise ValueError("Invalid local date")
    wall = local_reference.replace(tzinfo=None)
    local = min(dates, key=lambda date: abs(wall - date))
    candidates = set()
    for fold in (0, 1):
        candidate = local.replace(tzinfo=zone, fold=fold).astimezone(timezone.utc)
        if candidate.astimezone(zone).replace(tzinfo=None) == local:
            candidates.add(candidate)

    plausible = [t for t in candidates if t <= reference + timedelta(seconds=60)]
    if not plausible:
        raise ValueError("No plausible event timestamp")
    chosen = min(plausible, key=lambda t: (abs(reference - t), t))
    return chosen, len(candidates) > 1


def extract_events(archive, zone):
    ambiguous_times = {}
    maximum_counts = Counter()
    events = []

    stats = Counter()
    previous_snapshot = None

    for capture, doc in archive:
        stats["snapshots"] += 1
        log = doc.get("ev_log_docsis")

        if not isinstance(log, str):
            stats["missing_logs"] += 1
            continue

        snapshot = Counter()

        for line in log.splitlines():
            if not line.strip():
                continue

            stats["raw_lines"] += 1

            match = EVENT_RE.match(line)

            if not match:
                stats["unparsed_lines"] += 1
                continue

            try:
                timestamp, ambiguous = resolve_timestamp(
                    match.group(1),
                    float(doc["time"]),
                    zone,
                )
            except (ValueError, KeyError, TypeError, OSError, OverflowError):
                stats["unresolved_timestamps"] += 1
                continue

            message = match.group(2).strip()

            if ambiguous:
                stats["ambiguous_timestamp_lines"] += 1
                local = timestamp.astimezone(zone).replace(tzinfo=None)
                # Use one provisional fold per wall time and exact message.
                timestamp = ambiguous_times.setdefault((local, message), timestamp)

            # Raw message is retained in memory only.
            key = (timestamp, message, ambiguous)

            snapshot[key] += 1

        if previous_snapshot is not None:
            if snapshot != previous_snapshot:
                stats["changed_log_snapshots"] += 1

                if not (snapshot & previous_snapshot):
                    stats["changed_without_overlap"] += 1

        previous_snapshot = snapshot

        for key, count in snapshot.items():
            old_count = maximum_counts[key]

            if count <= old_count:
                continue

            timestamp, message, ambiguous = key

            for occurrence in range(
                old_count + 1, count + 1
            ):
                events.append({
                    "event_time": timestamp,
                    "event_type": classify_event(message),
                    "ambiguous_local_time": ambiguous,
                    "occurrence": occurrence,
                    "first_seen": capture,
                    "initial_snapshot": (
                        stats["snapshots"] == 1
                    ),
                })

            maximum_counts[key] = count

    columns = [
        "event_time",
        "event_type",
        "ambiguous_local_time",
        "occurrence",
        "first_seen",
        "initial_snapshot",
        "observation_delay_seconds",
        "within_capture_period",
    ]

    df = pd.DataFrame(events, columns=columns)

    if not df.empty:
        df = df.sort_values(
            ["event_time", "first_seen", "occurrence"]
        )

        df["event_time"] = pd.to_datetime(
            df.event_time, utc=True
        )

        df["observation_delay_seconds"] = (
            df.first_seen - df.event_time
        ).dt.total_seconds()

        df["within_capture_period"] = (
            df.event_time.ge(archive.start)
            & df.event_time.le(archive.end)
        )

    return df, stats


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("archive", type=Path)

    parser.add_argument(
        "--timezone",
        default="America/Los_Angeles",
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("data/analysis/events"),
    )

    args = parser.parse_args()

    zone = ZoneInfo(args.timezone)

    output = args.output_dir
    output.mkdir(parents=True, exist_ok=True)

    archive = ArchiveSnapshot(args.archive)
    events, stats = extract_events(archive, zone)
    start, end = archive.start, archive.end

    print("=== Event extraction ===")
    print(f"Assumed event timezone: {zone}")
    archive.report()

    for name, value in sorted(stats.items()):
        print(f"{name:30s} {value:,}")

    print(f"Deduplicated events: {len(events):,}")

    if events.empty:
        print("No events parsed; check event format.")
        return

    events.to_csv(
        output / "docsis_events.csv",
        index=False,
    )

    print("\n=== All observed events ===")
    print(events.event_type.value_counts().to_string())

    current = events[
        events.within_capture_period
    ].copy()

    print("\n=== Events within capture period ===")
    print(current.event_type.value_counts().to_string())

    print("\n=== Event observation delay ===")
    print(
        current.observation_delay_seconds
        .describe()
        .round(2)
        .to_string()
    )

    hours = (end - start) / pd.Timedelta(hours=1)

    if hours > 0:
        rates = current.event_type.value_counts() / hours
        print("\n=== Observed events per hour ===")
        print(rates.round(3).to_string())
    else:
        print("Event rate unavailable for zero capture span")

    # Include zero-event hours.

    hourly_index = pd.date_range(
        start.floor("h"),
        end.floor("h"),
        freq="h",
    )

    if current.empty:
        hourly = pd.DataFrame(index=hourly_index)
    else:
        hourly = pd.crosstab(
            current.event_time.dt.floor("h"),
            current.event_type,
        ).reindex(hourly_index, fill_value=0)

    hourly.to_csv(output / "hourly_events.csv")

    print("\n=== Hourly event counts (UTC) ===")
    print(hourly.to_string())

    # Diagnostic windows.

    for name, (begin, finish) in WINDOWS.items():
        begin = pd.Timestamp(begin)
        finish = pd.Timestamp(finish)

        subset = events[
            events.event_time.ge(begin)
            & events.event_time.lt(finish)
        ]

        print(f"\n=== {name} ===")
        print(f"{begin} to {finish}")
        print(f"Events: {len(subset)}")

        if not subset.empty:
            print(
                subset.event_type
                .value_counts()
                .to_string()
            )

            print(
                subset[
                    ["event_time", "event_type"]
                ].to_string(index=False)
            )

    # Hourly event plot.

    if not hourly.empty and len(hourly.columns):
        fig, ax = plt.subplots(figsize=(15, 6))

        # Use one numeric bar position per hour, including zero-event hours.
        hourly.reset_index(drop=True).plot(
            kind="bar",
            stacked=True,
            ax=ax,
            width=0.85,
        )

        ax.set_xticks(
            range(len(hourly)),
            labels=hourly.index.strftime("%H:%M"),
            rotation=45,
            ha="right",
        )

        ax.set_title("Observed DOCSIS events per UTC hour")
        ax.set_ylabel("Deduplicated event count")
        ax.set_xlabel("UTC hour")
        ax.legend(loc="best")

        save_plot(
            fig,
            output,
            "01_hourly_docsis_events.png",
        )

    # Reuse the exact event-pass prefix, including acquisition order.
    rf, samples = read_archive(archive)
    active = rf[rf.active]

    us = active[
        active.channel_type == "US-SCQAM"
    ]

    ofdm = active[
        active.channel_type == "DS-OFDM"
    ]

    fig, axes = plt.subplots(
        4, 1,
        figsize=(16, 10),
        sharex=True,
        gridspec_kw={
            "height_ratios": [3, 2, 2, 1]
        },
    )

    us = us.dropna(subset=["pwr"])
    for freq, group in us.groupby("freq"):
        axes[0].plot(
            group.timestamp,
            group.pwr,
            label=f"{freq:g} MHz",
        )

    axes[0].set_title("Upstream SC-QAM power")
    axes[0].set_ylabel("dBmV")
    if not us.empty:
        axes[0].legend(ncol=4)

    t3 = current[
        current.event_type == "T3 timeout"
    ]

    t3_counts = (
        t3.set_index("event_time")
        .resample("5min")
        .size()
        .reindex(
            pd.date_range(
                start.floor("5min"),
                end.floor("5min"),
                freq="5min",
            ),
            fill_value=0,
        )
    )

    axes[1].bar(
        t3_counts.index,
        t3_counts,
        width=4.5 / 1440,
        align="edge",
    )

    axes[1].set_title("Observed T3 timeouts")
    axes[1].set_ylabel("Events / 5 min")

    status = current[
        current.event_type.str.startswith("CM-STATUS")
    ]

    codes = sorted(status.event_type.unique())

    for i, code in enumerate(codes):
        subset = status[status.event_type == code]

        axes[2].scatter(
            subset.event_time,
            [i] * len(subset),
            s=9,
        )

    axes[2].set_yticks(range(len(codes)))
    axes[2].set_yticklabels(codes)
    axes[2].set_title("Observed CM-STATUS events")

    present = samples.snapshot.isin(ofdm.snapshot)

    axes[3].scatter(
        samples.timestamp,
        present.astype(int),
        s=3,
    )

    axes[3].set_yticks([0, 1])
    axes[3].set_yticklabels(["Absent", "Present"])
    axes[3].set_title("Downstream OFDM observations")

    for ax in axes:
        for timestamp in TRANSITIONS:
            ax.axvline(
                pd.Timestamp(timestamp),
                linestyle="--",
                color="gray",
                alpha=0.6,
            )

        format_time_axis(ax)

    for ax in axes[:-1]:
        ax.set_xlabel("")

    set_time_limits(axes[-1], start, end)

    save_plot(
        fig,
        output,
        "02_rf_docsis_timeline.png",
    )

    print(f"\nResults saved to {output}")


if __name__ == "__main__":
    main()
