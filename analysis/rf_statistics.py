#!/usr/bin/env python3

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import matplotlib.dates as mdates


if __package__:
    from .archive_reader import ArchiveSnapshot
else:
    from archive_reader import ArchiveSnapshot


TABLES = {
    "ds_table": "DS-SCQAM",
    "us_table": "US-SCQAM",
    "ofdm_table": "DS-OFDM",
    "ofdma_table": "US-OFDMA",
}

NUMERIC_FIELDS = (
    "freq",
    "pwr",
    "pwr_1_6",
    "snr",
    "correctable",
    "uncorrectable",
    "total_received",
)


def numeric(value):
    try:
        number = float(value)
        return number if np.isfinite(number) else np.nan
    except (ValueError, TypeError, OverflowError):
        return np.nan


def read_archive(archive):
    """Read RF data from a single path or an existing analysis snapshot."""
    if not isinstance(archive, ArchiveSnapshot):
        archive = ArchiveSnapshot(archive)
    rows = []
    snapshots = []
    for timestamp, doc in archive:
        snapshot_id = len(snapshots)

        snapshots.append({
            "snapshot": snapshot_id,
            "timestamp": timestamp,
            "uptime": numeric(doc.get("uptime")),
        })

        for table, channel_type in TABLES.items():
            for channel in doc.get(table) or []:
                row = {
                    "snapshot": snapshot_id,
                    "timestamp": timestamp,
                    "channel_type": channel_type,
                    "ch_id": channel.get("ch_id"),
                    "state": channel.get("state"),
                    "modulation": channel.get("modulation"),
                }

                for field in NUMERIC_FIELDS:
                    row[field] = numeric(channel.get(field))

                rows.append(row)

    rf = pd.DataFrame(rows, columns=[
        "snapshot", "timestamp", "channel_type", "ch_id", "state",
        "modulation", *NUMERIC_FIELDS,
    ])
    samples = pd.DataFrame(snapshots, columns=["snapshot", "timestamp", "uptime"])
    for column in NUMERIC_FIELDS:
        rf[column] = rf[column].astype(float)

    rf["active"] = (
        (rf["state"] == "Locked")
        & (rf["freq"] > 0)
    )

    rf["locked_zero_frequency"] = (
        (rf["state"] == "Locked")
        & (rf["freq"] == 0)
    )

    active = rf[rf.active]
    duplicates = active.duplicated(["snapshot", "channel_type", "freq"])
    print(f"Duplicate active channel observations: {duplicates.sum()}")
    return rf, samples


def save_plot(fig, output, filename):
    fig.tight_layout()
    fig.savefig(output / filename, dpi=160)
    plt.close(fig)


def set_time_limits(ax, start, end):
    if end - start < pd.Timedelta(milliseconds=1):
        padding = pd.Timedelta(seconds=30)
        start, end = start - padding, end + padding
    ax.set_xlim(start, end)


def format_time_axis(ax):
    locator = mdates.AutoDateLocator()
    ax.xaxis.set_major_locator(locator)
    ax.xaxis.set_major_formatter(
        mdates.ConciseDateFormatter(locator)
    )
    ax.set_xlabel("Capture time (UTC)")
    ax.grid(alpha=0.25)


def plot_timeseries(data, field, ylabel, title,
                    output, filename, archive):

    data = data.dropna(subset=[field])
    if data.empty:
        print(f"Skipped {title}: no measurements")
        return

    fig, ax = plt.subplots(figsize=(14, 6))

    for freq, group in data.groupby("freq"):
        group = group.sort_values("timestamp")

        ax.plot(
            group["timestamp"],
            group[field],
            label=f"{freq:g} MHz",
            linewidth=0.8,
            marker="." if len(group) == 1 else None,
        )

    ax.set_title(title)
    ax.set_ylabel(ylabel)
    format_time_axis(ax)
    set_time_limits(ax, archive.start, archive.end)

    ax.legend(
        bbox_to_anchor=(1.02, 1),
        loc="upper left",
        fontsize=8,
        ncol=2 if data["freq"].nunique() > 12 else 1,
    )

    save_plot(fig, output, filename)


def summarize_channels(active, snapshot_count, *, include_measurement_counts=False):
    """Summarize measurements and availability by active channel type and frequency."""
    measurement_counts = ({
        "valid_power_count": ("pwr", "count"),
        "valid_snr_count": ("snr", "count"),
    } if include_measurement_counts else {})
    summary = (
        active
        .groupby(["channel_type", "freq"])
        .agg(
            observations=("snapshot", "nunique"),
            channel_rows=("snapshot", "size"),
            power_min=("pwr", "min"),
            power_median=("pwr", "median"),
            power_max=("pwr", "max"),
            power_std=("pwr", "std"),
            snr_min=("snr", "min"),
            snr_median=("snr", "median"),
            snr_max=("snr", "max"),
            snr_std=("snr", "std"),
            **measurement_counts,
        )
    )

    summary["power_range"] = (
        summary["power_max"] - summary["power_min"]
    )

    summary["availability_pct"] = (
        100 * summary["observations"] / snapshot_count
    )

    return summary


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("archive", type=Path)

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("data/analysis/rf"),
    )

    args = parser.parse_args()

    output = args.output_dir
    output.mkdir(parents=True, exist_ok=True)

    archive = ArchiveSnapshot(args.archive)
    rf, samples = read_archive(archive)
    archive.report()
    if samples.empty:
        print("No complete snapshots")
        return
    active = rf[rf["active"]].copy()

    ds = active[active["channel_type"] == "DS-SCQAM"]
    us = active[active["channel_type"] == "US-SCQAM"]

    print(f"Snapshots: {len(samples):,}")
    print(f"RF table entries: {len(rf):,}")
    print(f"Active channel observations: {len(active):,}")

    summary = summarize_channels(active, len(samples))
    summary.to_csv(output / "channel_summary.csv")

    print("\nPer-frequency statistics:")
    print(summary.round(3).to_string())

    # Active channel counts.

    counts = (
        active.groupby(["snapshot", "channel_type"])["freq"]
        .nunique()
        .unstack(fill_value=0)
        .reindex(
            index=samples["snapshot"],
            columns=list(TABLES.values()),
            fill_value=0,
        )
    )

    print("\nActive channel count distributions:")

    for column in counts.columns:
        print(f"\n{column}")
        print(counts[column].value_counts()
              .sort_index().to_string())

    counts["timestamp"] = samples["timestamp"]
    counts.to_csv(output / "channel_counts.csv", index=False)

    # Suspicious locked entries with zero frequency.

    suspicious = rf[rf["locked_zero_frequency"]]

    print("\nLocked zero-frequency entries by slot:")

    print(
        suspicious
        .groupby(["channel_type", "ch_id"])
        .size()
        .to_string()
    )

    # Downstream power versus frequency.

    if ds.pwr.notna().any():
        stats = summary.loc["DS-SCQAM"].sort_index()

        fig, ax = plt.subplots(figsize=(12, 6))

        ax.fill_between(
            stats.index,
            stats["power_min"],
            stats["power_max"],
            alpha=0.2,
            label="Observed min–max",
        )

        ax.plot(
            stats.index,
            stats["power_median"],
            marker="o",
            label="Median",
        )

        ax.set_title("Downstream SC-QAM power vs frequency")
        ax.set_xlabel("Frequency (MHz)")
        ax.set_ylabel("Power (dBmV)")
        ax.grid(alpha=0.25)
        ax.legend()

        save_plot(fig, output, "01_downstream_power_frequency.png")
    else:
        print("Skipped downstream frequency plot without power measurements")

    # Downstream power over time.

    plot_timeseries(
        ds,
        "pwr",
        "Power (dBmV)",
        "Downstream SC-QAM power over time",
        output,
        "02_downstream_power_time.png",
        archive,
    )

    # Downstream SNR heatmap.

    if ds.snr.notna().any():
        snr = (
            ds.pivot_table(
                index="freq",
                columns="snapshot",
                values="snr",
                aggfunc="median",
            )
            .reindex(columns=samples["snapshot"])
            .sort_index()
        )

        fig, ax = plt.subplots(figsize=(14, 8))

        cmap = plt.get_cmap("viridis").copy()
        cmap.set_bad("lightgray")

        image = ax.imshow(
            snr.to_numpy(),
            aspect="auto",
            interpolation="nearest",
            origin="lower",
            cmap=cmap,
        )

        ax.set_yticks(range(len(snr.index)))
        ax.set_yticklabels(
            [f"{f:g}" for f in snr.index]
        )

        ticks = np.linspace(
            0, len(snr.columns) - 1, min(9, len(snr.columns)), dtype=int
        )

        ax.set_xticks(
            ticks, labels=[samples.timestamp.iloc[i].strftime("%H:%M") for i in ticks]
        )

        ax.set_xlabel("Capture time (UTC; observation spacing)")
        ax.set_ylabel("Frequency (MHz)")
        ax.set_title("Downstream SNR — raw reported values")

        fig.colorbar(image, ax=ax, label="Raw SNR")

        save_plot(fig, output, "03_downstream_snr_heatmap.png")
    else:
        print("Skipped SNR heatmap without SNR measurements")

    # Upstream transmit power.

    plot_timeseries(
        us,
        "pwr",
        "Transmit power (dBmV)",
        "Upstream SC-QAM transmit power",
        output,
        "04_upstream_power_time.png",
        archive,
    )

    # Channel availability.

    if not ds.empty:
        availability = (
            ds.assign(present=1)
            .pivot_table(
                index="freq",
                columns="snapshot",
                values="present",
                aggfunc="max",
            )
            .reindex(columns=samples["snapshot"])
            .fillna(0)
            .sort_index()
        )

        fig, ax = plt.subplots(figsize=(14, 8))

        ax.imshow(
            availability.to_numpy(),
            aspect="auto",
            interpolation="nearest",
            origin="lower",
            cmap="RdYlGn",
            vmin=0,
            vmax=1,
        )

        ax.set_yticks(range(len(availability.index)))
        ax.set_yticklabels(
            [f"{f:g}" for f in availability.index]
        )

        ax.set_xlabel("Observation number")
        ax.set_ylabel("Frequency (MHz)")
        ax.set_title(
            "Downstream channel availability "
            "(green = observed, red = absent)"
        )

        save_plot(fig, output, "05_channel_availability.png")
    else:
        print("Skipped channel availability without downstream SC-QAM")

    # Modem uptime.

    if samples.uptime.notna().any():
        fig, ax = plt.subplots(figsize=(14, 5))

        ax.plot(
            samples["timestamp"],
            samples["uptime"] / 3600,
        )

        ax.set_title("Modem uptime")
        ax.set_ylabel("Uptime (hours)")
        format_time_axis(ax)
        set_time_limits(ax, archive.start, archive.end)

        save_plot(fig, output, "06_modem_uptime.png")

        print("\nUptime decreases:")
        print(int((samples["uptime"].diff() < 0).sum()))
    else:
        print("Skipped uptime plot without uptime observations")

    print(f"\nResults saved to {output}")


if __name__ == "__main__":
    main()
