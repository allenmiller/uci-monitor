"""Render connection-health figures from analytical results already in memory."""

from dataclasses import dataclass
from datetime import timezone
from decimal import Decimal

import matplotlib.dates as mdates
from matplotlib.collections import PolyCollection
from matplotlib.figure import Figure
import pandas as pd


@dataclass(frozen=True)
class CodewordInterval:
    previous: pd.Timestamp
    current: pd.Timestamp
    capture_gap: bool
    uncorrectable_per_second: Decimal | None


def utc_date(stamp):
    return mdates.date2num(stamp.to_datetime64())


def finish_time_axis(axes, start, end):
    for axis in axes:
        axis.grid(alpha=0.25)
    axis = axes[-1]
    axis.set_xlabel("Time (UTC)")
    if start is None:
        axis.set_xticks([])
        return
    left, right = utc_date(start), utc_date(end)
    if right - left < 0.001 / 86400:
        padding = 30 / 86400
    else:
        padding = (right - left) * 0.015
    axis.set_xlim(left - padding, right + padding)
    locator = mdates.AutoDateLocator(tz=timezone.utc, minticks=3, maxticks=8)
    axis.xaxis.set_major_locator(locator)
    axis.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator, tz=timezone.utc))


def mark_spans(axis, spans, label, color):
    if spans:
        rectangles = [
            [(left, 0), (right, 0), (right, 1), (left, 1)]
            for left, right in spans
        ]
        regions = PolyCollection(rectangles, facecolors=color, edgecolors="none",
                                 alpha=0.35, label=label, transform=axis.get_xaxis_transform(),
                                 zorder=0.5)
        axis.add_collection(regions, autolim=False)


def capture_gaps(intervals):
    return [(utc_date(pair.previous), utc_date(pair.current))
            for pair in intervals if pair.capture_gap]


def no_measurements(axis, label):
    axis.text(0.5, 0.5, label, transform=axis.transAxes, ha="center", va="center")


def rf_overview(active, intervals, start, end):
    figure = Figure(figsize=(12, 7), layout="constrained")
    axes = figure.subplots(3, 1, sharex=True)
    gaps = capture_gaps(intervals)
    colors = {"DS-SCQAM": "#1d4e89", "DS-OFDM": "#a34e19",
              "US-SCQAM": "#1d4e89", "US-OFDMA": "#a34e19"}
    for axis, types, field, label in (
        (axes[0], ("DS-SCQAM", "DS-OFDM"), "pwr", "Downstream power (dBmV)"),
        (axes[1], ("DS-SCQAM", "DS-OFDM"), "snr", "Downstream reported SNR (dB)"),
        (axes[2], ("US-SCQAM", "US-OFDMA"), "pwr", "Upstream power (dBmV)"),
    ):
        mark_spans(axis, gaps, "Capture gap", "#a0a8b2")
        observed = active.loc[active["channel_type"].isin(types)].dropna(subset=[field])
        for kind, group in observed.groupby("channel_type"):
            axis.scatter(group["timestamp"].map(utc_date), group[field], s=9, alpha=0.55,
                         color=colors[kind], label=kind)
        axis.set_ylabel(label)
        if observed.empty:
            no_measurements(axis, "No valid measurements")
            axis.set_yticks([])
        if not observed.empty or gaps:
            axis.legend(loc="upper right")
    figure.suptitle("RF overview · measured samples only")
    finish_time_axis(axes, start, end)
    return figure


def codewords_and_events(intervals, events, stats, start, end):
    figure = Figure(figsize=(13, 6), layout="constrained")
    counters, timeline = axes = figure.subplots(2, 1, sharex=True, height_ratios=[2, 1])
    gaps = capture_gaps(intervals)
    mark_spans(counters, gaps, "Capture gap", "#a0a8b2")
    mark_spans(timeline, gaps, "Capture gap", "#a0a8b2")
    incomplete = [(utc_date(pair.previous), utc_date(pair.current))
                  for pair in intervals if pair.uncorrectable_per_second is None
                  and not pair.capture_gap and pair.previous < pair.current]
    mark_spans(counters, incomplete, "Incomplete reference", "#e7ba75")
    discontinuities = [utc_date(pair.current) for pair in intervals if pair.current <= pair.previous]
    if discontinuities:
        counters.vlines(discontinuities, 0, 1, transform=counters.get_xaxis_transform(),
                        color="#656b74", linestyles=":", label="Nonpositive interval")
    complete = [pair for pair in intervals if pair.uncorrectable_per_second is not None]
    counter_label = "Uncorrectable / s"
    if complete:
        rates = [float(pair.uncorrectable_per_second) for pair in complete]
        counters.scatter([utc_date(pair.current) for pair in complete],
                         rates, s=14, color="#1d4e89", label="Complete reference\n(interval end)",
                         clip_on=False)
        if max(rates) > 1:
            counters.set_yscale("symlog", linthresh=1)
            counter_label += "\n(symmetric log scale)"
        counters.set_ylim(bottom=0)
    else:
        no_measurements(counters, "No complete reference comparisons")
        counters.set_yticks([])
    counters.set_ylabel(counter_label)
    if intervals:
        counters.legend(loc="upper left", bbox_to_anchor=(1.01, 1))

    in_span = events.loc[events["within_capture_period"].astype(bool)]
    reconstructed = in_span.loc[~in_span["ambiguous_local_time"].astype(bool)]
    ambiguous = in_span.loc[in_span["ambiguous_local_time"].astype(bool)]
    for records, field, level, marker, color, label in (
        (reconstructed, "event_time", 1, "o", "#1d4e89", "Reconstructed event time"),
        (ambiguous, "event_time", 1, "^", "#a34e19", "Ambiguous reconstructed time"),
        (events, "first_seen", 0, "|", "#2b695c", "First observation time"),
    ):
        if not records.empty:
            timeline.scatter(records[field].map(utc_date), [level] * len(records),
                             marker=marker, s=36, color=color, label=label)
    if events.empty:
        no_measurements(timeline, "No deduplicated events with usable timestamps")
    if not events.empty or gaps:
        timeline.legend(loc="upper left", bbox_to_anchor=(1.01, 1))
    timeline.set_ylim(-0.4, 1.4)
    timeline.set_yticks([0, 1], ["First observed", "Event time"])
    outside = len(events) - len(in_span)
    unresolved = stats.get("unresolved_timestamps", 0)
    timeline.set_title(
        f"Event time outside capture span: {outside} occurrence{'s' if outside != 1 else ''} · "
        f"Unresolved timestamps: {unresolved} log line{'s' if unresolved != 1 else ''}",
        loc="left", fontsize=10,
    )
    figure.suptitle("Downstream SC-QAM codeword rates and DOCSIS event timing")
    finish_time_axis(axes, start, end)
    return figure
