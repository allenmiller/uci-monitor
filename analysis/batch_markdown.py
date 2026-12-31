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


def _occurrences(lines, data, logs, version):
    s, span = data["sightings"], data["resolved_span"]
    initial, q = data["initial"], data["qualifications"]
    states = dict(no_points="No observations", no_available_logs="No usable logs",
                  empty_logs_only="Only empty logs available", no_eligible_family="No eligible family",
                  qualified="Eligible evidence available")
    lines.extend([
        f"## DOCSIS candidate occurrences · version {version}", "",
        f"**{states[data['evidence_state']]}** · {logs['nonblank_lines']} sightings, "
        f"**{data['candidates']} candidates** ({data['resolved']} resolved, {data['ambiguous']} ambiguous).",
        "", "Each eligible family contributes its largest simultaneous count in one export. "
        "Repeats may conceal new events. These counts cannot establish individual identity or completeness. "
        "Timeline markers still show sightings.", "",
        f"Resolved sightings {s['R']}, ambiguous sightings {s['F']}. "
        f"Excluded {data['excluded_sightings']} (unknown device {s['D']}, unparsed {s['P']}, "
        f"unresolved or inadmissible clock {s['U']}, conflicting interpretations {s['Q']}).",
    ])
    if logs["by_type"]:
        _table(lines, ["Classified type", "Sightings", "Resolved candidates", "Ambiguous candidates"],
               ([name, count, data["by_type"].get(name, 0) - data["ambiguous_by_type"].get(name, 0),
                 data["ambiguous_by_type"].get(name, 0)] for name, count in sorted(logs["by_type"].items())))
    lines.extend(["", f"### Reconstructed event days · {data['timezone']}", "",
                  f"Carry-in before the earliest capture {span['carry_in']}, "
                  f"inside the inclusive capture span {span['in_span']}, "
                  f"after the latest capture {span['after_span']}. Clock accuracy is unverified. "
                  "All three groups use the reconstructed local date. Ambiguous DST folds have no "
                  "resolved day or span assignment."])
    if data["resolved_days"]:
        _table(lines, ["Event day", "Resolved candidates", "By type"],
               ([day, row["total"], _counts(row["by_type"])] for day, row in sorted(data["resolved_days"].items())))
    else:
        lines.extend(["", "No resolved event days.", ""])
    membership = initial["eligible"]
    detail = (f"{membership['R']} resolved, {membership['F']} ambiguous" if membership is not None
              else "unavailable (" + initial["state"].replace("_", " ") + ")")
    lines.extend([f"Initial eligible membership — {detail}. This uses the fixed first replay position "
                  "independently of carry-in and capture clock order.", "",
                  f"Families with simultaneous multiplicity above one {q['multiplicity_above_one_families']}, "
                  f"multiple possible assignments {q['nonunique_assignment_families']}, "
                  f"multiple minimum assignments {q['nonunique_minimum_families']}. "
                  f"Tied earliest capture thresholds {q['tied_thresholds']}. "
                  "Thresholds show when captures supported a count, without establishing onset or delay.", "",
                  f"### Observation coverage · {data['timezone']}", "",
                  "Local capture dates can differ from event days. Absent dates have no observations. "
                  "Even populated days may be partial. Empty logs and zero candidates cannot prove absence of events. "
                  "Qualification counts overlap."])
    if data["observation_days"]:
        days = sorted(data["observation_days"].items())
        _table(lines, ["Capture day", "Earliest UTC", "Latest UTC", "Points", "Populated", "Empty", "Missing", "Invalid"],
               ([day, row["earliest_utc"], row["latest_utc"], row["points"], row["populated"],
                 row["empty"], row["missing"], row["invalid"]] for day, row in days))
        _table(lines, ["Capture day", "At/over capacity", "Order uncertain", "Possible copy",
                       "Unknown device", "Missing clock", "Invalid clock"],
               ([day, row["at_or_above_capacity"], row["order_ambiguous"], row["possible_duplicate"],
                 row["unknown_device"], row["missing_clock"], row["invalid_clock"]] for day, row in days))
    else:
        lines.extend(["", "No observed days.", ""])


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
    if report["schema_version"] >= 2:
        _occurrences(lines, report["occurrences"], obs["docsis"], report["schema_version"])
    if report["schema_version"] == 3:
        _daily(lines, report["daily"])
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


def _daily(lines, daily):
    reference = daily["reference"]
    frequencies = ", ".join(reference["frequencies_mhz"]) or "none"
    lines.extend([f"## Daily summaries · {daily['timezone']}", "",
                  f"Batch `{daily['batch_id']}`. Late data requires full replay and can revise earlier days. "
                  "Compare only matching reference populations, settings and coverage.", "",
                  f"Complete downstream reference ({reference['method']}) in MHz — {frequencies}. "
                  "Only valid global comparisons across this entire reference contribute. "
                  "Intervals crossing local dates are counted separately, without splitting increments.", "",
                  "RF and coverage use capture dates. Resolved candidates use event dates. "
                  "See the occurrence section for excluded sightings and ambiguous candidates. "
                  "Absent days and partial coverage cannot establish zero activity.", ""])
    if not daily["days"]:
        lines.extend(["No capture or resolved event days.", ""])
    rows, gaps, peaks, channels = [], [], [], []

    def intervals(label, part):
        cw = part["codewords"]
        c = cw["coverage"]
        t = cw["totals"] or {}
        rows.append([label, c["candidates"], c["suppressed"], c["rejected"], c["valid"],
                     cw["valid_seconds"], t.get("received_delta"), t.get("correctable_delta"),
                     t.get("uncorrectable_delta"), len(part["long_separations"])])
        for gap in part["long_separations"]:
            gaps.append([label, gap["start"], gap["end"], gap["seconds"]])
        peak = cw["largest_uncorrectable_burst"]
        if peak and peak["uncorrectable_delta"]:
            peaks.append([label, peak["previous_utc"], peak["current_utc"], peak["uncorrectable_delta"]])

    for day, item in daily["days"].items():
        coverage = item["coverage"]
        resolved = item["resolved"]
        lines.extend([f"### {day}", "",
                      f"Resolved candidates {resolved['total']} ({_counts(resolved['by_type'])}).", ""])
        if coverage is None:
            lines.extend(["Event evidence only. No observations on this date.", ""])
            continue
        lines.extend([f"{coverage['points']} observations from {coverage['earliest_utc']} to "
                      f"{coverage['latest_utc']}. Missing logs {coverage['missing']}, "
                      f"invalid {coverage['invalid']}, empty {coverage['empty']}.", ""])
        intervals(day, item["intervals"])
        for stat in item["rf"]:
            def distribution(field):
                return " / ".join(_show(stat[field + "_" + k]) for k in ("min", "median", "max"))
            channels.append([day, stat["channel_type"], stat["freq"], stat["observations"],
                             stat["duplicate_rows"], stat["valid_power_count"], distribution("power"),
                             stat["valid_snr_count"], distribution("snr")])
    intervals("Cross-day", daily["cross_day"])
    lines.extend(["### Codeword increments", "",
                  f"Gaps are eligible separations over {daily['max_gap_seconds']} s. "
                  "Suppressed boundaries can conceal gaps. Valid seconds cover complete comparisons only."])
    _table(lines, ["Dates", "Pairs", "Suppressed", "Rejected", "Valid", "Valid s", "Received",
                   "Correctable", "Uncorrectable", "Gaps"], rows)
    if gaps:
        _table(lines, ["Dates", "Gap start UTC", "Gap end UTC", "Seconds"], gaps)
    if peaks:
        _table(lines, ["Dates", "Start UTC", "End UTC", "Largest nonzero uncorrectable increment"], peaks)
    lines.extend(["### Daily locked RF readings", "",
                  "Triples show minimum / median / maximum. Missing frequencies cannot prove absence."])
    if channels:
        _table(lines, ["Day", "Channel", "MHz", "Observations", "Duplicate rows", "Valid power",
                       "Power (dBmV)", "Valid SNR", "SNR (dB)"], channels)
    else:
        lines.extend(["", "No locked RF readings.", ""])
