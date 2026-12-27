"""Human-readable projection of the same schema written to health-summary.json."""

from decimal import Decimal


def _show(value):
    if value is None:
        return "—"
    return f"{value:.4g}" if isinstance(value, float) else str(value)


def _counts(mapping):
    return ", ".join(f"{name} {count}" for name, count in sorted(mapping.items())) or "none"


def _table(lines, headers, rows):
    lines.extend(["", "| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)])
    lines.extend("| " + " | ".join(map(_show, row)) + " |" for row in rows)
    lines.append("")


def _observations(lines, obs):
    radio, logs = obs["rf"], obs["docsis"]
    groups = {(d["channel_type"], Decimal(d["freq"])): d for d in radio["distributions"]}
    lines.extend(["## Batch observations", "",
                  "RF statistics use locked rows. Triples show minimum / median / maximum. "
                  "Reported SNR retains the device reading. Presence uses all samples. "
                  "Availability uses known states only."])
    rows = []
    for channel in radio["availability"]:
        kind, freq = channel["channel_type"], channel["frequency_mhz"]
        stat = groups.get((kind, Decimal(freq)), {})
        states = channel["value"]
        power = " / ".join(_show(stat.get("power_" + k)) for k in ("min", "median", "max"))
        snr = " / ".join(_show(stat.get("snr_" + k)) for k in ("min", "median", "max"))
        rows.append([kind, freq, stat.get("channel_rows", 0), stat.get("duplicate_rows", 0),
                     stat.get("valid_power_count", 0), power, stat.get("valid_snr_count", 0), snr,
                     f"{states['reported_active']}/{states['samples']}",
                     f"{states['active']}/{states['known']}", states["inactive"],
                     states["absent"], states["unknown"]])
    if rows:
        _table(lines, ["Channel", "MHz", "Rows", "Duplicate rows", "Valid power", "Power (dBmV)",
                       "Valid SNR", "SNR (dB)", "Presence", "Availability", "Inactive", "Absent", "Unknown"], rows)
    else:
        lines.extend(["", "No observed RF channels or selected frequencies.", ""])
    lines.extend([
        "### DOCSIS sightings", "",
        f"- Log snapshots by status — {_counts(logs['statuses'])}. "
        f"At or above assumed capacity in {logs['at_or_above_capacity']}/{logs['valid_logs']} usable logs.",
        f"- {logs['nonblank_lines']} nonblank lines including repeats. {_counts(logs['parsing'])}. "
        f"Reconstructed outside the batch capture span — {logs['outside_span']}.",
        f"- Sightings by classification — {_counts(logs['by_type'])}.",
        "- Capture UTC and reconstructed event UTC are separate. Ambiguous local times are provisional. "
        "Repeated lines can refer to the same event. Distinct occurrences and event rates remain unknown.",
        "", "![Batch RF measurements](rf-overview.png)", "",
    ])


def _intervals(lines, domain, figure):
    cw, log = domain["codewords"], domain["rolling_log"]
    slots, complete = cw["slots"], cw["complete"]
    valid = complete["coverage"]["valid"]
    p, e = domain["candidates"], domain["eligible"]
    lines.extend([
        f"- Candidates {p}, eligible {e}, suppressed {domain['suppressed']}. "
        f"Suppression reasons — {_counts(domain['suppression_reasons'])}.",
        f"- Shared endpoint source in {domain['shared_source']}/{p} candidates. "
        f"Long separations in {len(domain['long_separations'])}/{e} eligible pairs. "
        f"Eligible duration {domain['eligible_seconds']} s.",
        f"- Reference comparisons — {_counts(cw['statuses'])}. "
        f"Complete for {valid}/{p} candidates and {valid}/{e} eligible pairs.",
        f"- Pairs reaching channel validation — {cw['checked_pairs']}/{e} eligible.",
        f"- Frequency slots — {slots['potential']} potential, {slots['eligible']} eligible, "
        f"{slots['checked']} checked, {slots['valid']} valid.",
        f"- Pair exclusions — {_counts(cw['pair_rejections'])}. "
        f"Channel exclusions — {_counts(cw['channel_rejections'])}.",
    ])
    totals, peak = complete["totals"], complete["largest_uncorrectable_burst"]
    if totals is None:
        lines.append(f"- Complete-reference totals and peak unavailable ({cw['unavailable_reason']}).")
    else:
        lines.append(f"- Largest uncorrectable increment **{peak['uncorrectable_delta']}** on "
                     f"{peak['left']} → {peak['right']} from {peak['previous_utc']} to {peak['current_utc']} "
                     f"over {peak['elapsed_seconds']} s ({peak['uncorrectable_per_second']}/s).")
    rows = []
    for label, result in [("Complete", complete)] + [
            (f"{r['frequency_mhz']} MHz", r["value"]) for r in cw["per_frequency"]]:
        values = result["totals"] or {}
        def rounded(key):
            value = values.get(key)
            return None if value is None else f"{Decimal(value):.6g}"

        rows.append([label, result["coverage"]["valid"], result["valid_seconds"],
                     *(values.get(k + "_delta") for k in ("received", "correctable", "uncorrectable")),
                     *(rounded(k + "_per_second") for k in ("received", "correctable", "uncorrectable")),
                     rounded("correctable_to_received"), rounded("uncorrectable_to_received"),
                     result["errors_without_progress"]])
    _table(lines, ["Reference", "Valid", "Seconds", "Received", "Corrected", "Uncorrectable",
                   "Received/s", "Corrected/s", "Uncorrectable/s", "Corrected fraction",
                   "Uncorrectable fraction", "Errors without progress"], rows)
    lines.append("Per-frequency rows include valid partial comparisons. Only complete pairs enter the first row.")
    count = log["coverage"]["valid"]
    lines.extend(["", f"Rolling log comparisons — {count}/{e} eligible and {count}/{p} candidates valid. "
                  f"Content changes {log['content_changed']}/{count}, order-only changes {log['order_only']}/{count}, "
                  f"replacements {log['zero_overlap_populated']}/{log['populated_pairs']} populated pairs, "
                  f"possible saturation {log['possible_saturation']}/{log['zero_overlap_populated']} replacements. "
                  f"Exclusions — {_counts(log['rejections'])}."])
    tr = domain["transitions"]
    rows = []
    for label, series in [("Upstream vector", tr["upstream"])] + [
            (f"{c['channel_type']} {c['frequency_mhz']} MHz", c["value"]) for c in tr["channels"]]:
        runs = series["runs"]
        valid = series["coverage"]["valid"]
        rows.append([label, f"{valid}/{e}", f"{len(series['changes'])}/{valid}", len(runs),
                     max((run["span_seconds"] for run in runs), key=Decimal, default=None)])
    _table(lines, ["Transition series", "Valid / eligible", "Changes / valid", "Runs", "Longest observed span (s)"], rows)
    lines.extend([f"![Interval coverage and sightings]({figure})", ""])


def render(report):
    provenance, params = report["provenance"], report["parameters"]
    counts, obs = provenance["observations"], report["observations"]
    capture, ref = obs["capture"], obs["rf"]["reference"]
    dates = provenance["inventory_range"]
    frequencies = ", ".join(ref["frequencies_mhz"]) or "unavailable"
    lines = [
        "# Multi-archive connection health", "",
        f"Private report `{report['run_id']}`. Use only with a matching verified complete manifest.", "",
        f"- UTC inventory {dates[0]} through {dates[1]}. Unselected dates — "
        f"{', '.join(provenance['unselected_dates']) or 'none'}.",
        f"- Observed UTC bounds {_show(capture['earliest_utc'])} to {_show(capture['latest_utc'])}. "
        f"Replay endpoints {_show(capture['first_replay_utc'])} to {_show(capture['last_replay_utc'])}.",
        f"- Physical records {counts['physical_records']}, redundant representation records "
        f"{counts['redundant_representation_records']}, prepared records {counts['prepared_records']}, "
        f"extra reliable copies {counts['duplicate_records']}, logical observations {counts['logical_records']}.",
        f"- {capture['ambiguous']} variable positions, {counts['device_unknown']} observations without device identity, "
        f"{len(counts['possible_duplicates'])} possible duplicates. {_counts(counts['identity_counts'])}.",
        f"- Event zone {params['event_timezone']}, assumed capacity {params['log_capacity']} lines, "
        f"comparison limit {params['max_gap_seconds']} s and transition limit {params['transition_gap_seconds']} s.",
        f"- Fixed downstream SC-QAM reference ({ref['method']}) in MHz — {frequencies}. "
        f"Contributing tables {len(ref['contributing_indexes'])}. Excluded — {_counts(ref['excluded_inventories'])}.",
    ]
    if ref["empty_reason"]:
        lines.append(f"- Reference unavailable ({ref['empty_reason']}).")
    if params["slot_evidence"]:
        lines.append("- Complete slot inventories are caller assertions. See the JSON for their applicability.")
    _table(lines, ["Source", "UTC date", "Role", "Prepared", "Ignored tail bytes", "Representation"],
           ([i, a["day"], a["role"], a["records"], a["ignored_tail_bytes"],
             "verified twins" if a["original_equivalence_verified"] else
             "gzip only" if a["gzip_verified"] else "plain"]
            for i, a in enumerate(provenance["archives"])))
    lines.extend(["Only complete records in selected prefixes were analyzed. A gzip alone cannot prove "
                  "equivalence to an original. Dates and sampled durations cannot establish continuous "
                  "coverage, service availability or outages. Counter fractions do not measure packet loss. "
                  "A dash or a zero denominator means unavailable. Observed zero is shown as 0. "
                  "Tables round RF statistics to four significant digits and rates and fractions to six. "
                  "The JSON retains full computational precision.", ""])
    _observations(lines, obs)
    lines.extend(["## Global intervals", ""])
    _intervals(lines, report["global_intervals"], "codewords-and-events.png")
    lines.extend(["## Source-local intervals", ""])
    if report["source_intervals"] is None:
        lines.append("Disabled by request. Comparison overlap was not computed.")
    else:
        overlap = report["pair_overlap"]
        lines.extend([
            "Each local comparison describes only its source. Other sources may have sampled inside it. "
            "Never sum or splice these measurements across sources or into global totals.", "",
            f"Eligible comparisons — {overlap['local_eligible_memberships']} local memberships, "
            f"{overlap['distinct_local_eligible']} distinct local pairs, "
            f"{overlap['eligible_in_multiple_sources']} in multiple sources. "
            f"Global only {overlap['global_only']}, shared {overlap['shared']}, local only {overlap['local_only']}.", "",
            "Shared endpoint source counts any common membership, even for suppressed pairs. "
            "The JSON lists actual directed neighbors in `local_sources`. The `pair_overlap` counts "
            "describe opportunities before measurement checks and imply no additional duration or errors.", "",
        ])
        for local in report["source_intervals"]:
            i, source = local["source_index"], local["source"]
            lines.extend([f"### Source {i:03d} · {source['day']} UTC · {source['role']}", "",
                          f"{local['records']} prepared records, {local['collapsed_copies']} collapsed copies, "
                          f"{local['observations']} projected observations.", ""])
            _intervals(lines, local, f"source-{i:03d}-intervals.png")
    return "\n".join(lines) + "\n"
