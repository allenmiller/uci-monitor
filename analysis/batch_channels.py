"""Observation-level channel evidence for one reconciled batch."""

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal

import pandas as pd

from . import codeword_errors as cw
from . import rf_statistics as rf
from .rf_transitions import US_FREQS, upstream_vectors


DOWNSTREAM = "DS-SCQAM"
UPSTREAM = "US-SCQAM"
TABLE_STATES = ("missing", "invalid", "incomplete", "complete")
VECTOR_FREQUENCIES = frozenset(Decimal(str(f)) for f in US_FREQS)


def ratio(numerator, denominator):
    return Decimal(numerator) / denominator if denominator else None


def measurement(value):
    """JSON booleans supply no RF measurement, even though float accepts them."""
    return rf.numeric(None if isinstance(value, bool) else value)


def frequencies(values):
    if values is None:
        return None
    if isinstance(values, (str, bytes)):
        raise ValueError("Expected a collection of reference frequencies")
    parsed = [cw.number(value) for value in values]
    if not parsed or not all(parsed) or len(set(parsed)) != len(parsed):
        raise ValueError("Expected distinct positive reference frequencies in MHz")
    return tuple(sorted(parsed))


def slot_plan(verified_slots):
    """Caller-supplied expected slot IDs per type, independent of measured frequencies."""
    if not isinstance(verified_slots, Mapping):
        raise ValueError("Expected a mapping of channel types to verified slot IDs")
    plan = {}
    for kind, values in verified_slots.items():
        slots = tuple(values)
        if (kind not in rf.TABLES.values() or not slots
                or any(type(slot) is not int or slot < 0 for slot in slots)
                or len(set(slots)) != len(slots)):
            raise ValueError("Expected distinct nonnegative slot IDs for a known channel type")
        plan[kind] = frozenset(slots)
    return plan


@dataclass
class Table:
    status: str
    states: dict
    slots: dict
    inspectable: bool

    def state(self, freq):
        return self.states.get(freq, "absent" if self.status == "complete" else "unknown")


def inspect_table(index, kind, rows, expected, measurements):
    """Retain positive evidence even if the inventory cannot prove absence."""
    if rows is None:
        return Table("missing", {}, {}, False)
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        return Table("invalid", {}, {}, False)
    states, slots = {}, {}
    claims = Counter()
    for row in rows:
        slot = cw.number(row.get("ch_id"))
        if slot is not None and slot == slot.to_integral_value():
            claims[slot] += 1
        else:
            slot = None
        freq = cw.number(row.get("freq"))
        if not freq:
            continue
        state = row.get("state")
        if state == "Locked":
            # Distribution populations count rows, including duplicate readings.
            measurements.append((index, kind, freq, measurement(row.get("pwr")),
                                 measurement(row.get("snr"))))
            status = "active"
        elif state == "Unlocked":
            status = "inactive"
        else:
            status = "unknown"
        if freq in states:
            slot = None
        states[freq] = status
        slots[freq] = slot

    trusted = {f: slot for f, slot in slots.items()
               if slot is not None and claims[slot] == 1 and states[f] != "unknown"}
    # Keep reported rows above, but only unique assignments establish a state.
    for freq in states:
        if freq not in trusted:
            states[freq] = "unknown"
    complete = (expected is not None and claims.keys() == expected
                and len(trusted) == len(rows))
    if not states:
        # Empty arrays and zero-frequency placeholders cannot prove absence.
        placeholder = any(cw.number(row.get("freq")) == 0 for row in rows)
        status = "incomplete" if not rows or placeholder else "invalid"
        return Table(status, {}, {}, False)
    return Table("complete" if complete else "incomplete", states, trusted, True)


def select_reference(tables, explicit):
    """Derive once, without any vote from an uncertain or missing inventory."""
    contributors = []
    excluded = Counter()
    common = None
    empty = False
    for i, table in enumerate(tables):
        if table.status != "complete":
            excluded[table.status] += 1
            continue
        contributors.append(i)
        active = {f for f, state in table.states.items() if state == "active"}
        empty |= not active
        common = active if common is None else common & active

    reason = None
    if explicit is None and not common:
        if common is None:
            reason = "no_complete_inventory"
        elif empty:
            reason = "no_active_channels"
        else:
            reason = "no_common_frequency"
    return dict(method="explicit" if explicit is not None else "derived",
                frequencies_mhz=explicit if explicit is not None else tuple(sorted(common or ())),
                contributing_indexes=contributors if explicit is None else [],
                complete_inventories=len(contributors), excluded_inventories=dict(excluded),
                empty_reason=reason)


def observe(view, plan, explicit):
    """Extract once per logical observation, without retaining raw documents."""
    tables = {kind: [] for kind in rf.TABLES.values()}
    rows = []
    for point, observation in view:
        doc = observation.envelope["document"]
        for field, kind in rf.TABLES.items():
            tables[kind].append(inspect_table(point.index, kind, doc.get(field),
                                              plan.get(kind), rows))
    reference = select_reference(tables[DOWNSTREAM], explicit)
    count = len(view.points)
    active = pd.DataFrame(rows, columns=["snapshot", "channel_type", "freq", "pwr", "snr"])
    distributions = []
    vectors = [None] * count
    if rows:
        frame = rf.summarize_channels(active, count, include_measurement_counts=True).reset_index()
        # The single-file percentage uses all samples. Report both denominators below.
        frame = frame.drop(columns="availability_pct")
        distributions = frame.astype(object).where(frame.notna(), None).to_dict("records")
        for group in distributions:
            group["duplicate_rows"] = group["channel_rows"] - group["observations"]
        # Test Decimal membership before conversion to the single-file pivot labels.
        upstream = active.loc[active.channel_type == UPSTREAM]
        upstream = upstream.loc[upstream.freq.map(lambda f: f in VECTOR_FREQUENCIES)].copy()
        if not upstream.empty:
            upstream["freq"] = upstream["freq"].astype(float)
            powers = upstream_vectors(upstream, range(count))
            for index, row in powers.dropna().iterrows():
                vectors[index] = tuple(row)

    reported = {(group["channel_type"], group["freq"]): group["observations"]
                for group in distributions}
    availability = {}
    populations = {}
    for kind, series in tables.items():
        counts = Counter(table.status for table in series)
        populations[kind] = {state: counts[state] for state in TABLE_STATES}
        observed = {freq for table in series for freq in table.states}
        if kind == DOWNSTREAM:
            observed.update(reference["frequencies_mhz"])
        for freq in sorted(observed):
            counts = Counter(table.state(freq) for table in series)
            known = count - counts["unknown"]
            # A contradictory row cannot cancel a reported reading or prove a state.
            present = reported.get((kind, freq), 0)
            availability[kind, freq] = dict(
                active=counts["active"], inactive=counts["inactive"], absent=counts["absent"],
                unknown=counts["unknown"], known=known, samples=count,
                reported_active=present, sample_presence=ratio(present, count),
                measured_availability=ratio(counts["active"], known))
    # Retain plot inputs without keeping documents or converting missing readings to zeros.
    readings = active.astype(object).where(active.notna(), None).to_dict("records")
    return dict(reference=reference, readings=readings, distributions=distributions,
                availability=availability,
                table_counts=populations, tables=tables, upstream_vectors=vectors,
                upstream_frequencies_mhz=tuple(US_FREQS))
