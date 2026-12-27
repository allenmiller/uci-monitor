#!/usr/bin/env python3

import argparse
from pathlib import Path

import pandas as pd

if __package__:
    from .archive_reader import ArchiveSnapshot
    from .rf_statistics import format_time_axis, read_archive, save_plot, set_time_limits
else:
    from archive_reader import ArchiveSnapshot
    from rf_statistics import format_time_axis, read_archive, save_plot, set_time_limits

import matplotlib.pyplot as plt


US_FREQS = [16.4, 22.8, 29.2, 35.6]


def upstream_vectors(us, index):
    """One rounded median power per required upstream frequency and observation."""
    return (
        us.pivot_table(
            aggfunc="median",
            index="snapshot",
            columns="freq",
            values="pwr",
        )
        .reindex(index=index, columns=US_FREQS)
        .round(2)
    )


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("archive", type=Path)

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("data/analysis/transitions"),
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

    samples = samples.set_index("snapshot")
    active = rf[rf["active"]].copy()

    ds = active[active.channel_type == "DS-SCQAM"]
    us = active[active.channel_type == "US-SCQAM"]
    ofdm = active[active.channel_type == "DS-OFDM"]
    ofdma = active[active.channel_type == "US-OFDMA"]

    print(f"Snapshots: {len(samples):,}")

    # --------------------------------------------------
    # 1. Upstream power vectors
    # --------------------------------------------------

    upstream = upstream_vectors(us, samples.index)

    valid = upstream.notna().all(axis=1)

    vectors = upstream.loc[valid].apply(
        lambda row: tuple(row),
        axis=1,
    )

    vector_counts = vectors.value_counts()

    vector_names = {
        vector: f"V{i + 1:02d}"
        for i, vector in enumerate(vector_counts.index)
    }

    samples["vector"] = vectors.map(vector_names)
    samples["vector"] = samples["vector"].fillna("Unknown")

    vector_rows = []

    for vector, count in vector_counts.items():
        vector_rows.append({
            "vector": vector_names[vector],
            **{
                f"{freq:g}_MHz": power
                for freq, power in zip(US_FREQS, vector)
            },
            "observations": count,
            "percentage": 100 * count / len(samples),
        })

    vector_summary = pd.DataFrame(vector_rows, columns=[
        "vector", *(f"{freq:g}_MHz" for freq in US_FREQS), "observations", "percentage",
    ])

    print("\n=== Upstream power vectors ===")
    print(vector_summary.round(3).to_string(index=False))

    print(f"\nDistinct vectors: {len(vector_counts)}")
    print(f"Incomplete vectors: {(~valid).sum()}")

    vector_summary.to_csv(
        output / "upstream_vectors.csv",
        index=False,
    )

    # --------------------------------------------------
    # 2. Contiguous runs and transition timestamps
    # --------------------------------------------------

    samples["interval_seconds"] = (
        samples.timestamp.diff().dt.total_seconds()
    )

    samples["run"] = (
        samples.vector.ne(samples.vector.shift())
        | samples.interval_seconds.gt(60)
        | samples.interval_seconds.le(0)
    ).cumsum()

    runs = (
        samples.groupby("run")
        .agg(
            vector=("vector", "first"),
            first_capture=("timestamp", "first"),
            last_capture=("timestamp", "last"),
            observations=("timestamp", "size"),
        )
    )

    runs["observed_span_seconds"] = (
        runs.last_capture - runs.first_capture
    ).dt.total_seconds()

    runs["previous_vector"] = runs.vector.shift()

    runs["previous_capture"] = runs.last_capture.shift()

    runs["transition_window_seconds"] = (
        runs.first_capture - runs.previous_capture
    ).dt.total_seconds()

    runs["first_capture_pst"] = (
        runs.first_capture.dt.tz_convert(
            "America/Los_Angeles"
        )
    )

    print("\n=== Upstream vector runs ===")

    print(
        runs[
            [
                "vector",
                "first_capture",
                "observations",
                "observed_span_seconds",
                "transition_window_seconds",
            ]
        ].to_string()
    )

    runs.to_csv(output / "upstream_runs.csv")

    # --------------------------------------------------
    # 3. Downstream channel-table integrity
    # --------------------------------------------------

    expected = sorted(ds.freq.unique())

    presence = (
        ds.assign(present=True)
        .pivot_table(
            index="snapshot",
            columns="freq",
            values="present",
            aggfunc="max",
            fill_value=False,
        )
        .reindex(
            index=samples.index,
            columns=expected,
            fill_value=False,
        )
        .astype(bool)
    )

    samples["ds_count"] = presence.sum(axis=1)

    samples["ds_missing"] = (
        len(expected) - samples.ds_count
    )

    def classify_presence(row):
        values = row.tolist()

        if not values:
            return "unknown"

        if all(values):
            return "complete"

        if not any(values):
            return "all_absent"

        first_missing = values.index(False)

        if not any(values[first_missing:]):
            return "suffix_missing"

        return "internal_hole"

    samples["frequency_pattern"] = presence.apply(
        classify_presence,
        axis=1,
    )

    # Also test actual channel-slot ordering.
    # Expected slots are those active at least once.

    expected_slots = sorted(ds.ch_id.dropna().unique())

    slot_presence = (
        ds.assign(present=True)
        .pivot_table(
            index="snapshot",
            columns="ch_id",
            values="present",
            aggfunc="max",
            fill_value=False,
        )
        .reindex(
            index=samples.index,
            columns=expected_slots,
            fill_value=False,
        )
        .astype(bool)
    )

    samples["slot_pattern"] = slot_presence.apply(
        classify_presence,
        axis=1,
    )

    print("\n=== Downstream table integrity ===")

    print(f"Expected frequencies: {expected}")
    print(f"Expected active slots: {expected_slots}")

    print("\nFrequency-order patterns:")
    print(samples.frequency_pattern.value_counts())

    print("\nSlot-order patterns:")
    print(samples.slot_pattern.value_counts())

    print("\nSlot-to-frequency assignments:")

    print(
        ds.groupby("ch_id").freq.unique().to_string()
    )

    anomalies = samples[
        samples.slot_pattern.isin(
            ["internal_hole", "all_absent"]
        )
    ]

    anomalies.to_csv(output / "channel_table_anomalies.csv")

    # --------------------------------------------------
    # 4. OFDM availability and SC-QAM completeness
    # --------------------------------------------------

    samples["ofdm_present"] = samples.index.isin(
        ofdm.snapshot
    )

    samples["ds_complete"] = samples.frequency_pattern.eq("complete").astype("boolean")
    if not expected:
        samples["ds_complete"] = pd.Series(pd.NA, index=samples.index, dtype="boolean")
        samples["ds_missing"] = float("nan")
        print("No active downstream SC-QAM reference population")

    print("\n=== OFDM versus SC-QAM completeness ===")

    if expected:
        contingency = pd.crosstab(
            samples.ds_complete,
            samples.ofdm_present,
            margins=True,
        )

        print(contingency.to_string())

        contingency.to_csv(
            output / "ofdm_contingency.csv"
        )

    ofdm_by_count = (
        samples.groupby("ds_count")
        .agg(
            observations=("ofdm_present", "size"),
            ofdm_observed=("ofdm_present", "sum"),
            ofdm_availability=("ofdm_present", "mean"),
        )
    )

    ofdm_by_count["ofdm_availability"] *= 100

    print("\nOFDM availability by SC-QAM channel count:")
    print(ofdm_by_count.round(3).to_string())

    ofdm_by_count.to_csv(
        output / "ofdm_by_channel_count.csv"
    )

    # --------------------------------------------------
    # 5. RF characteristics by upstream vector
    # --------------------------------------------------

    # Collapse duplicates before selecting a fixed, equally weighted population.
    reference = (
        ds.pivot_table(index="snapshot", columns="freq", values="pwr", aggfunc="median")
        .reindex(index=samples.index)
        .dropna(axis="columns")
    )
    if reference.empty:
        print("Downstream reference power unavailable: no frequency has power in every snapshot")
        samples["ds_reference_power"] = float("nan")
    else:
        frequencies = ", ".join(f"{freq:g}" for freq in reference.columns)
        print(f"Downstream reference frequencies (MHz): {frequencies}")
        samples["ds_reference_power"] = reference.median(axis="columns")

    samples["ofdma_power"] = (
        ofdma.groupby("snapshot").pwr.median()
    )

    samples["ofdma_power_1_6"] = (
        ofdma.groupby("snapshot").pwr_1_6.median()
    )

    regime_summary = (
        samples.groupby("vector")
        .agg(
            observations=("timestamp", "size"),
            ds_power_median=("ds_reference_power", "median"),
            ds_power_min=("ds_reference_power", "min"),
            ds_power_max=("ds_reference_power", "max"),
            ds_complete_pct=("ds_complete", "mean"),
            mean_missing_channels=("ds_missing", "mean"),
            ofdm_available_pct=("ofdm_present", "mean"),
            ofdma_power=("ofdma_power", "median"),
            ofdma_power_1_6=("ofdma_power_1_6", "median"),
        )
    )

    regime_summary["ds_complete_pct"] *= 100
    regime_summary["ofdm_available_pct"] *= 100

    print("\n=== RF characteristics by upstream vector ===")
    print(regime_summary.round(3).to_string())

    regime_summary.to_csv(
        output / "regime_summary.csv"
    )

    ds_with_vectors = ds.merge(
        samples[["vector"]],
        left_on="snapshot",
        right_index=True,
    )

    power_by_vector = ds_with_vectors.pivot_table(
        index="freq",
        columns="vector",
        values="pwr",
        aggfunc="median",
    )

    snr_by_vector = ds_with_vectors.pivot_table(
        index="freq",
        columns="vector",
        values="snr",
        aggfunc="median",
    )

    power_by_vector.to_csv(
        output / "downstream_power_by_vector.csv"
    )

    snr_by_vector.to_csv(
        output / "downstream_snr_by_vector.csv"
    )

    # Compare the two most frequently observed vectors.

    if len(vector_counts) >= 2:
        comparison = power_by_vector.reindex(columns=["V01", "V02"]).dropna()

        if comparison.empty:
            print("Skipped dominant comparison: no shared downstream power measurements")
        else:
            comparison["V02_minus_V01"] = (
                comparison.V02 - comparison.V01
            )

            print("\n=== Dominant vector downstream comparison ===")
            print(comparison.round(3).to_string())

            comparison.to_csv(
                output / "dominant_vector_comparison.csv"
            )

    # --------------------------------------------------
    # 6. Synchronized diagnostic timeline
    # --------------------------------------------------

    fig, axes = plt.subplots(
        5, 1,
        figsize=(16, 13),
        sharex=True,
    )

    for freq in US_FREQS:
        axes[0].plot(
            samples.timestamp,
            upstream[freq],
            label=f"{freq:g} MHz",
            linewidth=1,
        )

    axes[0].set_ylabel("Power (dBmV)")
    axes[0].set_title("Upstream SC-QAM transmit power")
    axes[0].legend(loc="best", ncol=4)

    axes[1].plot(
        samples.timestamp,
        samples.ds_reference_power,
        linewidth=1,
    )

    axes[1].set_title(
        "Median downstream power — fixed channel population"
    )
    axes[1].set_ylabel("Power (dBmV)")

    axes[2].plot(
        samples.timestamp,
        samples.ofdma_power,
        label="Reported power",
    )

    axes[2].plot(
        samples.timestamp,
        samples.ofdma_power_1_6,
        label="Normalized power (pwr_1_6)",
    )

    axes[2].set_title("Upstream OFDMA transmit power")
    axes[2].set_ylabel("Power (dBmV)")
    axes[2].legend(loc="best")

    axes[3].scatter(
        samples.timestamp,
        samples.ds_missing,
        s=3,
    )

    axes[3].set_title("Missing downstream SC-QAM observations")
    axes[3].set_ylabel("Channels")

    axes[4].scatter(
        samples.timestamp,
        samples.ofdm_present.astype(int),
        s=3,
    )

    axes[4].set_title("Downstream OFDM observation availability")
    axes[4].set_yticks([0, 1])
    axes[4].set_yticklabels(["Absent", "Present"])

    for ax in axes:
        format_time_axis(ax)

    for ax, available in zip(axes, (
        upstream.notna().any().any(), samples.ds_reference_power.notna().any(),
        samples[["ofdma_power", "ofdma_power_1_6"]].notna().any().any(),
        bool(expected),
    )):
        if not available:
            ax.text(0.5, 0.5, "No measurements", transform=ax.transAxes, ha="center")

    set_time_limits(axes[-1], archive.start, archive.end)

    # Mark every observed vector transition.

    transitions = samples[
        samples.vector.ne(samples.vector.shift())
    ].iloc[1:]

    for timestamp in transitions.timestamp:
        for ax in axes:
            ax.axvline(
                timestamp,
                linestyle="--",
                color="gray",
                alpha=0.3,
                linewidth=0.7,
            )

    for ax in axes[:-1]:
        ax.set_xlabel("")

    save_plot(
        fig,
        output,
        "01_rf_transition_timeline.png",
    )

    # --------------------------------------------------
    # 7. Channel availability in 15-minute windows
    # --------------------------------------------------

    availability = (
        samples.set_index("timestamp")
        .resample("15min")
        .agg(
            observations=("ds_complete", "size"),
            scqam_complete=("ds_complete", "mean"),
            ofdm_available=("ofdm_present", "mean"),
        )
    )

    availability["scqam_complete"] *= 100
    availability["ofdm_available"] *= 100

    availability.to_csv(
        output / "availability_15min.csv"
    )

    fig, ax = plt.subplots(figsize=(14, 6))

    ax.plot(
        availability.index,
        availability.scqam_complete,
        marker=".",
        label="Complete SC-QAM table",
    )

    ax.plot(
        availability.index,
        availability.ofdm_available,
        marker=".",
        label="OFDM observed",
    )

    set_time_limits(ax, availability.index.min(), availability.index.max())
    ax.set_ylim(0, 105)
    ax.set_ylabel("Observations (%)")
    ax.set_title("Downstream telemetry availability — 15-minute windows")
    ax.legend()
    format_time_axis(ax)

    save_plot(
        fig,
        output,
        "02_availability_time.png",
    )

    samples.to_csv(output / "snapshot_summary.csv")

    print(f"\nResults saved to {output}")


if __name__ == "__main__":
    main()
