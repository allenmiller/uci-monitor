"""Measurement validators for explicit candidate sequences, never time-sorted rows."""

from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal
from itertools import pairwise

from . import codeword_errors as cw
from . import docsis_log_coverage as logs
from .archive_replay import ReplayError
from .batch_channels import DOWNSTREAM, UPSTREAM, ratio


def coverage(potential, eligible, valid):
    return dict(candidates=potential, eligible=eligible, suppressed=potential - eligible,
                valid=valid, rejected=eligible - valid, eligible_share=ratio(eligible, potential),
                valid_of_eligible=ratio(valid, eligible), valid_of_all=ratio(valid, potential))


def changes(points, pairs, states):
    """A run includes only consecutive, comparable observations of the same state."""
    runs, transitions, rejected = [], [], Counter()
    valid = eligible = 0
    duration = Decimal(0)
    for i, (point, state) in enumerate(zip(points, states, strict=True)):
        extend = False
        if i:
            pair = pairs[i - 1]
            if pair.eligible:
                eligible += 1
                if pair.seconds > 60:
                    rejected["transition_gap"] += 1
                elif state is None or states[i - 1] is None:
                    rejected["unknown_endpoint"] += 1
                else:
                    valid += 1
                    duration += pair.seconds
                    extend = state == states[i - 1]
                    if not extend:
                        transitions.append((pair.left.index, pair.right.index))
        if state is None:
            continue
        if extend:
            run = runs[-1]
            run["last"] = point.index
            run["observations"] += 1
            run["span_seconds"] += pair.seconds
        else:
            runs.append(dict(first=point.index, last=point.index, state=state,
                             observations=1, span_seconds=Decimal(0)))
    return dict(runs=runs, changes=transitions, valid_seconds=duration,
                change_fraction=ratio(len(transitions), valid),
                coverage=coverage(len(pairs), eligible, valid), rejections=dict(rejected))


def transitions(points, pairs, radio):
    channels = {}
    for kind, freq in radio["availability"]:
        states = []
        for point in points:
            table = radio["tables"][kind][point.index]
            state = table.state(freq)
            if state == "unknown":
                states.append(None)
            else:
                states.append((state, table.slots.get(freq)))
        channels[kind, freq] = changes(points, pairs, states)

    # Slot changes break vector runs even if rounded power stays unchanged.
    vectors = []
    for point in points:
        table = radio["tables"][UPSTREAM][point.index]
        slots = tuple(table.slots.get(Decimal(str(f))) for f in radio["upstream_frequencies_mhz"])
        value = radio["upstream_vectors"][point.index]
        vectors.append((value, slots) if value is not None and None not in slots else None)
    return dict(channels=channels, upstream=changes(points, pairs, vectors))


def increments(delta, seconds):
    return {**dict.fromkeys(cw.RATIOS), **cw.measures(delta),
            "received_per_second": Decimal(delta[0]) / seconds,
            "correctable_per_second": Decimal(delta[1]) / seconds,
            "uncorrectable_per_second": Decimal(delta[2]) / seconds,
            "zero_received": delta[0] == 0,
            "errors_without_progress": not delta[0] and any(delta[1:])}


@dataclass
class CounterTotals:
    summary: cw.ChannelSummary = field(default_factory=cw.ChannelSummary)
    seconds: Decimal = Decimal(0)
    peak: dict | None = None
    errors_without_progress: int = 0

    def add(self, pair, delta):
        self.summary.add(delta)
        self.seconds += pair.seconds
        values = increments(delta, pair.seconds)
        self.errors_without_progress += values["errors_without_progress"]
        if self.peak is None or delta[2] > self.peak["uncorrectable_delta"]:
            self.peak = dict(left=pair.left.index, right=pair.right.index,
                             previous_utc=pair.left.stamp, current_utc=pair.right.stamp,
                             elapsed_seconds=pair.seconds, **values)
        return values

    def result(self, potential, eligible):
        s = self.summary
        totals = None
        if s.valid:
            totals = increments((s.received, s.correctable, s.uncorrectable), self.seconds)
        return dict(coverage=coverage(potential, eligible, s.valid), valid_seconds=self.seconds,
                    zero_received_pairs=s.valid - s.progress,
                    errors_without_progress=self.errors_without_progress,
                    totals=totals, largest_uncorrectable_burst=self.peak)


def channel_delta(previous, current, frequency, tables):
    """Check structural evidence on both sides before membership and arithmetic."""
    for endpoint in (previous, current):
        channel = endpoint.channels.get(frequency)
        if channel and channel.reason in ("duplicate_frequency", "ambiguous_slot", "invalid_slot"):
            return channel.reason, None

    left, right = tables
    for table, endpoint, other in ((left, previous, right), (right, current, left)):
        if other.state(frequency) != "active":
            continue
        slot = other.slots[frequency]
        if table.state(frequency) == "active" and table.slots[frequency] != slot:
            return "assignment_change", None
        if frequency not in table.states:
            # A missing frequency can still have direct evidence at its former slot.
            assignment = endpoint.slots.get(slot)
            if assignment == "zero_or_invalid_frequency":
                return assignment, None
            if table.slots.get(assignment) == slot:
                return "assignment_change", None

    states = left.state(frequency), right.state(frequency)
    if "unknown" in states:
        return "unknown_membership", None
    for state in states:
        if state != "active":
            return ("unlocked" if state == "inactive" else "missing_channel"), None
    _, reason, delta = cw.compare(previous, current, frequency, "")
    return reason, delta


class Codewords:
    def __init__(self, reference):
        self.per_frequency = {f: CounterTotals() for f in reference}
        self.complete = CounterTotals()
        self.checked = 0
        self.valid = 0
        self.pair_rejections = Counter()
        self.channel_rejections = Counter()
        self.statuses = Counter()
        self.rows = []

    def compare(self, pair, left, right, tables, max_gap):
        error = cw.interval_error(left, right, pair.seconds, max_gap)
        if not error:
            for side, table in zip(("previous", "current"), tables):
                if not table.inspectable:
                    error = f"{side}_table_{table.status}"
                    break
        channels, valid = {}, []
        if not error:
            self.checked += 1
            if not self.per_frequency:
                error = "empty_reference"
        if error:
            self.pair_rejections[error] += 1
        else:
            for frequency, summary in self.per_frequency.items():
                reason, delta = channel_delta(left, right, frequency, tables)
                if reason:
                    self.channel_rejections[reason] += 1
                    channels[frequency] = dict(reason=reason)
                else:
                    valid.append(delta)
                    channels[frequency] = summary.add(pair, delta)
        self.valid += len(valid)
        status = cw.reference_status(len(valid), len(self.per_frequency))
        self.statuses[status] += 1
        values = self.complete.add(pair, cw.totals(valid)) if status == "complete" else None
        self.rows.append(dict(left=pair.left.index, right=pair.right.index, status=status,
                              pair_error=error or None, channels=channels, complete=values))

    def result(self, potential, eligible):
        r = len(self.per_frequency)
        checked = self.checked * r
        slots = dict(potential=potential * r, eligible=eligible * r, checked=checked,
                     valid=self.valid, suppressed=(potential - eligible) * r,
                     pair_rejected=eligible * r - checked, channel_rejected=checked - self.valid,
                     valid_of_all=ratio(self.valid, potential * r),
                     valid_of_eligible=ratio(self.valid, eligible * r),
                     valid_of_checked=ratio(self.valid, checked))
        per_frequency = {}
        for freq, summary in self.per_frequency.items():
            per_frequency[freq] = dict(**summary.result(potential, eligible),
                                       checked=self.checked,
                                       valid_of_checked=ratio(summary.summary.valid, self.checked))
        return dict(slots=slots, pairs=self.rows, checked_pairs=self.checked,
                    statuses={k: self.statuses[k] for k in cw.STATES},
                    pair_rejections=dict(self.pair_rejections),
                    channel_rejections=dict(self.channel_rejections),
                    complete=self.complete.result(potential, eligible),
                    per_frequency=per_frequency)


def log_results(rows, potential, eligible):
    valid = [row for row in rows if row["valid"]]
    reasons = Counter(reason for row in rows if not row["valid"]
                      for reason in row["reason"].split("|"))
    populated = sum(bool(row["previous_count"] and row["current_count"]) for row in valid)
    counts = {field: sum(row[field] for row in valid) for field in
              ("content_changed", "order_only", "zero_overlap_populated", "possible_saturation")}
    replacements = counts["zero_overlap_populated"]
    return dict(pairs=rows, coverage=coverage(potential, eligible, len(valid)),
                valid_seconds=sum((row["interval_seconds"] for row in valid), Decimal(0)),
                rejections=dict(reasons), populated_pairs=populated, **counts,
                changes_of_valid=ratio(counts["content_changed"], len(valid)),
                order_only_of_valid=ratio(counts["order_only"], len(valid)),
                replacements_of_populated=ratio(replacements, populated),
                saturation_of_replacements=ratio(counts["possible_saturation"], replacements))


def validate_pairs(points, pairs, *, source=None):
    """Require the full directed sequence, including every suppressed boundary."""
    domain = "global" if source is None else "source_local"
    if len(pairs) != max(0, len(points) - 1):
        raise ReplayError("Candidate count does not match observation sequence")
    for (left, right), pair in zip(pairwise(points), pairs, strict=True):
        if (pair.left != left or pair.right != right or pair.domain != domain
                or getattr(pair, "source", None) != source
                or pair.seconds != Decimal(right.stamp.value - left.stamp.value) / 1_000_000_000):
            raise ReplayError("Candidate does not match directed observation boundary")


def measure_intervals(points, pairs, document, radio, snapshots, max_gap, *, source=None):
    """Validate one ordered domain. Keep raw log lines only for adjacent endpoints."""
    validate_pairs(points, pairs, source=source)
    downstream = radio["tables"][DOWNSTREAM]

    def endpoint(point):
        doc = document(point.index)
        table = downstream[point.index]
        counters = cw.snapshot(point.stamp, doc if table.inspectable else {"uptime": doc.get("uptime")})
        log = doc.get("ev_log_docsis")
        lines = [line for line in log.splitlines() if line.strip()] if isinstance(log, str) else None
        return counters, (snapshots[point.index], lines, logs.uptime(doc))

    counters = Codewords(radio["reference"]["frequencies_mhz"])
    log_pairs, gaps = [], []
    previous_index = last_change = None
    elapsed = Decimal(0)
    for pair in pairs:
        if not pair.eligible:
            previous_index = last_change = None
            continue
        elapsed += pair.seconds
        if pair.seconds > max_gap:
            gaps.append((pair.left.index, pair.right.index))
        if previous_index != pair.left.index:
            left = endpoint(pair.left)
            last_change = None
        right = endpoint(pair.right)
        tables = downstream[pair.left.index], downstream[pair.right.index]
        counters.compare(pair, left[0], right[0], tables, max_gap)
        log_pair = logs.compare(left[1], right[1], max_gap, interval_seconds=pair.seconds)
        if not log_pair["valid"]:
            last_change = None
        elif log_pair["content_changed"]:
            log_pair["since_previous_change_seconds"] = (
                logs.seconds(pair.right.stamp, last_change) if last_change is not None else None)
            last_change = pair.right.stamp
        log_pairs.append(log_pair)
        previous_index, left = pair.right.index, right

    p, e = len(pairs), len(log_pairs)
    shared = sum(not set(pair.left.sources).isdisjoint(pair.right.sources) for pair in pairs)
    return dict(pairs=pairs, candidates=p, eligible=e, suppressed=p - e, eligible_share=ratio(e, p),
                shared_source=shared, disjoint_sources=p - shared,
                dispositions=dict(Counter(pair.continuity for pair in pairs)),
                suppression_reasons=dict(Counter(reason for pair in pairs for reason in pair.reasons)),
                eligible_seconds=elapsed, long_separations=gaps, long_share=ratio(len(gaps), e),
                transitions=transitions(points, pairs, radio),
                codewords=counters.result(p, e), rolling_log=log_results(log_pairs, p, e))
