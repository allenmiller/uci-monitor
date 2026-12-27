"""UTC scatter panels for one detached batch. Never infer edges from display order."""

from collections import Counter, defaultdict

import matplotlib.dates as dates
from matplotlib.figure import Figure

from .health_figures import finish_time_axis, no_measurements, utc_date


BLUE = "#18588b"
TEAL = "#087964"
ORANGE = "#b64d15"
SLATE = "#465870"


def _finish(axes, points):
    stamps = [p.stamp for p in points]
    finish_time_axis(axes, min(stamps, default=None), max(stamps, default=None))
    if stamps:
        locator = axes[-1].xaxis.get_major_locator()
        locator.intervald[dates.MINUTELY] = [1, 2, 5, 10, 15, 30]
    for axis in axes:
        axis.spines[["top", "right"]].set_visible(False)
        axis.set_axisbelow(True)
        if axis.get_legend_handles_labels()[0]:
            axis.legend(loc="upper left", bbox_to_anchor=(1.01, 1), frameon=False, fontsize=9)


def rf_overview(result):
    obs = result["observations"]
    points = obs["points"]
    figure = Figure(figsize=(13, 8), layout="constrained")
    axes = figure.subplots(3, 1, sharex=True)
    for axis, direction, field, label in (
        (axes[0], "DS", "pwr", "Downstream power (dBmV)"),
        (axes[1], "DS", "snr", "Downstream reported SNR (dB)"),
        (axes[2], "US", "pwr", "Upstream power (dBmV)"),
    ):
        groups = defaultdict(list)
        for row in obs["rf"]["readings"]:
            kind = row["channel_type"]
            if kind.startswith(direction) and row[field] is not None:
                groups[kind].append((utc_date(points[row["snapshot"]].stamp), row[field]))
        for kind, readings in sorted(groups.items()):
            times, values = zip(*readings)
            axis.scatter(times, values, s=14, alpha=.65, label=kind,
                         color=BLUE if kind.endswith("SCQAM") else ORANGE)
        axis.set_title(label, loc="left", color=SLATE, fontsize=11)
        if not groups:
            no_measurements(axis, "No valid measurements")
            axis.set_yticks([])
    figure.suptitle(f"Batch RF measurements   ·   {len(points):,} observations   ·   measured samples only")
    _finish(axes, points)
    return figure


def _rates(axis, domain, points):
    cw = domain["codewords"]
    complete = [row for row in cw["pairs"] if row["status"] == "complete"]
    label = "Uncorrectable / s"
    if complete:
        values = [float(row["complete"]["uncorrectable_per_second"]) for row in complete]
        axis.scatter([utc_date(points[r["right"]].stamp) for r in complete], values,
                     label="Complete reference", color=BLUE, s=24, clip_on=False)
        peak = cw["complete"]["largest_uncorrectable_burst"]
        rate = float(peak["uncorrectable_per_second"])
        axis.scatter([utc_date(peak["current_utc"])], [rate],
                     facecolors="none", edgecolors=ORANGE, linewidths=1.8, s=112,
                     label=f"Largest increment\n{peak['uncorrectable_delta']:,} ({rate:.4g}/s)",
                     zorder=4, clip_on=False)
        if max(values) > 1:
            axis.set_yscale("symlog", linthresh=1)
            label += "\n(symmetric log scale)"
        axis.set_ylim(bottom=0, top=max(values) * 1.25 or 1)
    else:
        axis.set_yticks([])
        no_measurements(axis, "No complete reference comparisons")
    axis.set_ylabel(label)


def _boundaries(axis, domain, points):
    # Pair outcomes use the original directed endpoints, including nonconsecutive
    # batch indexes in local views. Plot endpoint marks, never shaded intervals.
    groups = defaultdict(list)
    for pair in domain["pairs"]:
        if not pair.eligible:
            groups["Suppressed"].append(utc_date(pair.right.stamp))
    for row in domain["codewords"]["pairs"]:
        if row["status"] != "complete":
            groups["Incomplete reference"].append(utc_date(points[row["right"]].stamp))
    for _, right in domain["long_separations"]:
        groups["Over gap limit"].append(utc_date(points[right].stamp))
    if not groups:
        no_measurements(axis, "No candidate pairs" if not domain["pairs"]
                        else "No excluded codeword comparisons")
        axis.set_yticks([])
        return
    labels = ["Suppressed", "Incomplete reference", "Over gap limit"]
    for i, (label, color) in enumerate(zip(labels, (SLATE, ORANGE, "#853f78"))):
        if groups[label]:
            axis.scatter(groups[label], [i] * len(groups[label]), marker="|", s=96, color=color)
    axis.set_yticks(range(3), [f"{k} ({len(groups[k])})" for k in labels], fontsize=9)
    axis.set_ylim(-.6, 2.6)


def _sightings(axis, sightings, chain, snapshots):
    stamps = [p.stamp for p in chain]
    start, end = min(stamps, default=None), max(stamps, default=None)
    seen, untimed = Counter(), Counter()
    reconstructed, ambiguous = Counter(), Counter()
    outside = unresolved = 0
    for row in sightings:
        seen[row["capture_utc"]] += 1
        event = row["event_utc"]
        if event is None:
            untimed[row["capture_utc"]] += 1
            unresolved += 1
        elif start <= event <= end:
            (ambiguous if row["status"] == "ambiguous" else reconstructed)[event] += 1
        else:
            outside += 1
    for group, y, marker, label, color in (
        (seen, 0, "|", "Capture", TEAL),
        (untimed, 0, "x", "No event time", ORANGE),
        (reconstructed, 1, "o", "Reconstructed", BLUE),
        (ambiguous, 1, "^", "Provisional (DST)", ORANGE),
    ):
        if group:
            axis.scatter([utc_date(t) for t in group], [y] * len(group), marker=marker,
                         color=color, s=[32 + 10 * min(n - 1, 12) for n in group.values()], label=label)
    if seen:
        axis.set_yticks([0, 1], ["Capture UTC", "Event UTC"])
        axis.set_ylim(-.6, 1.6)
    else:
        axis.set_yticks([])
        states = Counter(snapshots[p.index]["status"] for p in chain)
        label = (f"Log snapshots · {states['empty']} observed empty · "
                 f"{states['missing']} missing · {states['invalid']} invalid")
        no_measurements(axis, label if states else "No log observations")
    axis.set_title(f"DOCSIS sightings including repeats   ·   {len(sightings)} log line"
                   f"{'' if len(sightings) == 1 else 's'}   ·   "
                   f"{outside} outside span   ·   {unresolved} without usable time",
                   fontsize=10, loc="left", color=SLATE)


def timeline(result, local=None):
    obs = result["observations"]
    points = obs["points"]
    sightings = obs["docsis"]["sightings"]
    if local is None:
        domain = result["global_intervals"]
        chain = points
        title = "Global intervals   ·   batch acquisition order"
    else:
        key, domain = local
        chain = domain["points"]
        indexes = {p.index for p in chain}
        sightings = [s for s in sightings if s["snapshot"] in indexes]
        title = f"Source-local intervals   ·   {domain['source_index']:03d}   ·   {key.day} UTC   ·   {key.role}"
    figure = Figure(figsize=(13, 7), layout="constrained")
    rate, exclusions, events = axes = figure.subplots(3, 1, sharex=True, height_ratios=[2, 1, 1.35])
    figure.suptitle(title)
    valid = domain["codewords"]["statuses"]["complete"]
    rate.set_title(f"Interval endpoints   ·   Candidates {domain['candidates']}   ·   "
                   f"Eligible {domain['eligible']}   ·   Complete {valid}",
                   loc="left", fontsize=11, color=SLATE)
    _rates(rate, domain, points)
    _boundaries(exclusions, domain, points)
    _sightings(events, sightings, chain, obs["docsis"]["snapshots"])
    _finish(axes, chain)
    return figure
