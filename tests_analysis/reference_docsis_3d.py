"""Independent small-sample oracle. Only the caller compares with production."""

from collections import Counter
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from itertools import groupby
import math
import re
from zoneinfo import ZoneInfo
import zlib

import pandas as pd

from tests_analysis.reference_replay_3d import intervals, replay, require


_MEANINGS = {
    1: "MDD timeout", 2: "QAM/FEC lock failure", 4: "MDD recovery", 5: "QAM/FEC lock recovery",
    16: "Downstream OFDM profile failure", 20: "NCP profile failure", 21: "PLC failure",
    22: "NCP profile recovery", 23: "PLC recovery", 24: "Downstream OFDM profile recovery",
}
_LEVELS = "emergency emerg alert critical crit error err warning warn notice informational info debug".split()


def _classification(text):
    kind = "Other"
    for phrase, label in (("t3 time", "T3 timeout"), ("t4 time", "T4 timeout"),
                          ("cm-status", "CM-STATUS"), ("partial service", "Partial service"),
                          ("ranging", "Other ranging"), ("sync", "Synchronization")):
        if phrase in text.lower():
            kind = label
            break
    if kind == "CM-STATUS":
        code = re.search(r"Event Type Code:\s*(\d+)", text, re.I)
        kind += " " + (code[1] if code else "unknown")
    flags = re.I | re.ASCII
    tag = re.match(r"\s*:?\s*\[\s*([a-z]+)\s*\]", text, flags)
    severity = tag[1] if tag and tag[1].lower() in _LEVELS else None
    body = re.sub(r"^\s*:?\s*(?:\[[^]]*\]\s*)?", "", text, count=1, flags=flags)
    header = re.match(r"CM-STATUS(?=$|[\s:,.;])(?:\s+message\s+sent\b)?\s*[:.,;]?", body, flags)
    labels = (r"Event\s+Type\s+Code", r"Chan\s+ID", r"OFDM\s*/\s*OFDMA\s+Profile\s+ID")
    values = [set() for _ in labels]
    if header:
        separator = r";|,(?=\s*(?:" + "|".join(labels) + r")\s*:)|\.(?=\s+(?:CM-)?MAC\s*=)"
        for item in re.split(separator, body[header.end():], flags=flags):
            key, colon, raw = item.partition(":")
            for label, found in zip(labels, values):
                if colon and re.fullmatch(label, key.strip(), flags):
                    number = re.fullmatch(r"([0-9]{1,19})\s*\.?", raw.strip(), flags)
                    found.add(int(number[1]) if number and int(number[1]) < 2**63 else None)
    code, channel, profile = (next(iter(v)) if len(v) == 1 else None for v in values)
    return dict(event_type=kind, severity=severity, cm_status_code=code, docsis_channel_id=channel,
                profile_id=profile, cm_status_description=_MEANINGS.get(code))


def _clock(doc):
    if "time" not in doc:
        return "missing", None
    value = doc["time"]
    try:
        seconds = float(value)
    except (TypeError, ValueError, OverflowError):
        return "invalid", None
    if not math.isfinite(seconds):
        return "invalid", None
    return ("invalid" if type(value) is bool else "finite"), seconds


def _resolve(day, time, zone, seconds):
    if seconds is None:
        return None, None
    try:
        ref = datetime.fromtimestamp(seconds, timezone.utc)
        local = ref.astimezone(zone).replace(tzinfo=None)
        md = list(map(int, day.split("-")))
        hms = list(map(int, time.split(":")))
        choices = []
        for delta in (0, -1, 1):
            try:
                wall = datetime(local.year + delta, *md, *hms)
                choices.append((abs(wall - local), wall))
            except ValueError:
                continue
        wall = min(choices)[1]
        instants = {}
        for variant in (1, 0):
            instant = wall.replace(tzinfo=zone, fold=variant).astimezone(timezone.utc)
            restored = instant.astimezone(zone)
            if restored.replace(tzinfo=None) == wall:
                instants[instant] = restored.fold
        ranked = sorted((abs(t - ref), t) for t in instants if t - ref <= timedelta(minutes=1))
        if ranked:
            chosen = ranked[0][1]
            return pd.Timestamp(chosen), instants[chosen] if len(instants) == 2 else None
    except (ValueError, OverflowError, OSError):
        pass
    return None, None


def _scan(nodes, zone, capacity):
    coverage, rows, entries = [], [], []
    stamps = [n.stamp for n in nodes]
    bounds = min(stamps, default=None), max(stamps, default=None)
    for i, node in enumerate(nodes):
        log = node.document.get("ev_log_docsis")
        clock, seconds = _clock(node.document)
        if isinstance(log, str):
            lines = [x for x in log.splitlines() if x.strip()]
            count = len(lines)
            status = "populated" if lines else "empty"
        else:
            status = "invalid" if "ev_log_docsis" in node.document else "missing"
            lines, count = [], None
        coverage.append((i, status, count, node.device is not None, clock, node.duplicate, node.ambiguous))
        for j, line in enumerate(lines):
            row = dict(snapshot=i, capture_utc=node.stamp, ordinal=j, status="unparsed",
                       event_utc=None, within_capture_span=None)
            key, metadata, fold, signature = ("", "", line), None, None, None
            match = re.fullmatch(r"\s*(\d\d-\d\d)\s+(\d\d:\d\d:\d\d)\s+(.*)", line)
            if match:
                day, time, message = match.groups()
                key = day, time, message.strip()
                metadata = _classification(key[2])
                moment, fold = _resolve(day, time, zone, seconds)
                row.update(metadata, status="unresolved")
                if moment is not None:
                    row.update(status="resolved" if fold is None else "ambiguous", event_utc=moment,
                               within_capture_span=bounds[0] <= moment <= bounds[1])
                    year = moment.tz_convert(zone).year
                    if clock == "finite":
                        signature = ("R", year, moment) if fold is None else ("F", year, None)
            exclusion = "D" if not node.device else "P" if not match else ""
            # Exclusions never coalesce across observations.
            entries.append(((exclusion, i if exclusion else -1, key), i, j, row["status"],
                            fold, metadata, signature))
            rows.append(row)
    return coverage, rows, sorted(entries, key=lambda entry: entry[:3])


def _group(entries, stamps, *, multi=False):
    counts = dict.fromkeys("DPUQRF", 0)
    exclusions, families = [], []
    weights = Counter()
    totals = Counter()
    work = 0
    for (excluded, _, _), run in groupby(entries, key=lambda x: x[0]):
        groups = {}
        for point, lines in groupby(run, key=lambda x: x[1]):
            records = list(lines)
            _, _, _, parsing, fold, classification, signature = records[0]
            require(all(line[3:] == records[0][3:] for line in records))
            member = (point, tuple(x[2] for x in records), parsing, fold)
            if excluded:
                exclusions.append((excluded, classification, member))
                counts[excluded] += len(records)
            else:
                groups.setdefault(signature, []).append(member)
        if excluded:
            continue

        all_members = sorted(m for members in groups.values() for m in members)
        first = min(stamps[m[0]] for m in all_members)
        unresolved = tuple(groups.pop(None, []))
        counts["U"] += sum(len(m[1]) for m in unresolved)
        flag = "U" if not groups else "Q" if len(groups) > 1 else next(iter(groups))[0]
        supports = []
        for signature, members in groups.items():
            counts[flag] += sum(len(m[1]) for m in members)
            supports.append((signature, tuple(members), max(len(m[1]) for m in members)))
        maximum = unique = minimum = levels = None
        if flag in ("R", "F"):
            _, members, maximum = supports[0]
            work += maximum * len(members)
            require(work <= (20_000_000 if multi else 1_000_000))
            unique = len(members) == 1
            minimum = unique or maximum == 1
            weights[classification["event_type"]] += maximum
            totals[flag] += maximum
            # Direct definition for each k, independent of the production suffix sweep.
            levels = []
            for k in range(1, maximum + 1):
                points = [m[0] for m in members if len(m[1]) >= k]
                when = min(stamps[i] for i in points)
                levels.append((when, sum(stamps[i] == when for i in points)))
        families.append((all_members[0], dict(classification=classification, disposition=flag,
                         observed_maximum=max(len(m[1]) for m in all_members),
                         unresolved=unresolved, unresolved_maximum=max((len(m[1]) for m in unresolved), default=0),
                         supports=tuple(supports), candidates=maximum, unique_permissible_assignment=unique,
                         unique_minimum_assignment=minimum, first=first, levels=levels)))
    return dict(exclusions=tuple(sorted(exclusions, key=lambda e: e[2])),
                families=[family for _, family in sorted(families)], sightings=counts,
                resolved_candidates=totals["R"], ambiguous_candidates=totals["F"],
                candidates_by_type=dict(weights), candidates=sum(weights.values()), witness_work=work)


def _rolling(nodes, pairs, coverage, capacity):
    """Independent valid-pair and multiset controls for the fixed 60 s fixture gap."""
    def uptime(doc):
        try:
            value = Decimal(str(doc.get("uptime")))
        except InvalidOperation:
            return None
        return value if value.is_finite() and value >= 0 else None

    rows = []
    for a, b, seconds, _, suppressed, _ in pairs:
        if suppressed:
            continue
        reasons = [side + "_" + coverage[i][1] for i, side in ((a, "previous"), (b, "current"))
                   if coverage[i][2] is None]
        if seconds > 60:
            reasons.append("excessive_gap")
        old, new = uptime(nodes[a].document), uptime(nodes[b].document)
        if old is not None and new is not None and old > new:
            reasons.append("uptime_decrease")
        row = dict(previous_snapshot=a, current_snapshot=b, valid=not reasons, reason="|".join(reasons))
        if not reasons:
            left, right = ([x for x in nodes[i].document["ev_log_docsis"].splitlines() if x.strip()]
                           for i in (a, b))
            common = sum((Counter(left) & Counter(right)).values())
            replaced = bool(left and right and not common)
            row.update(common=common, added=len(right)-common, removed=len(left)-common,
                       zero_overlap_populated=replaced, possible_saturation=replaced and len(right) >= capacity,
                       order_only=left != right and sorted(left) == sorted(right),
                       content_changed=sorted(left) != sorted(right))
        rows.append(row)
    return rows


def _reference(files, zone, capacity, multi=False):
    require(type(capacity) is int and capacity > 0)
    nodes, chains, before, inventory, counts, batch_id = replay(files, multi=multi)
    coverage, rows, entries = _scan(nodes, ZoneInfo(zone), capacity)
    stamps = tuple(n.stamp for n in nodes)
    groups = _group(entries, stamps, multi=multi)
    require(sum(groups["sightings"].values()) == len(rows))
    require(groups["candidates"] == groups["resolved_candidates"] + groups["ambiguous_candidates"])
    domains, overlap = intervals(nodes, chains, before)
    rolling = [_rolling(nodes, pairs, coverage, capacity) for _, pairs in domains]
    available = [c[2] for c in coverage if c[2] is not None]
    state = ("no_points" if not nodes else "no_available_logs" if not available else
             "empty_logs_only" if not rows else "no_eligible_family" if not groups["candidates"]
             else "qualified")
    return dict(batch_id=batch_id, inventory=inventory, counts=counts, stamps=stamps, coverage=coverage,
                points=[(tuple(n.positions), n.identity) for n in nodes], sightings=rows, state=state,
                groups=groups, domains=domains, rolling=rolling, overlap=overlap, zone=zone, capacity=capacity)


def reference(files, *, zone="UTC", capacity=20, multi=False):
    """Compute detached expectations before any production calls. Never echo parser errors."""
    try:
        return _reference(files, zone, capacity, multi)
    except (ValueError, TypeError, AttributeError, KeyError, OverflowError, ArithmeticError,
            OSError, EOFError, RecursionError, zlib.error):
        pass
    raise ValueError("Synthetic reference input rejected")
