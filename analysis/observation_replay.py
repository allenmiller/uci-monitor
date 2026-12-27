"""Reconcile observations in a private, open archive snapshot. No analytical deltas."""

from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field, replace
import hashlib
import heapq
from itertools import pairwise
import re
from uuid import UUID

import pandas as pd

from .archive_reader import parse_record
from .archive_replay import ReplayError, ReplaySnapshot
from .source_projection import Projection, project_sources


POLICY_VERSION = 1


@dataclass(frozen=True, slots=True)
class Position:
    source: int
    line: int
    offset: int
    length: int

    def read(self, snapshot):
        return snapshot.record_bytes(self.source, self.offset, self.length)


@dataclass(frozen=True, slots=True, repr=False)
class Observation:
    """Compact metadata. Decode the private envelope only when requested."""
    _snapshot: ReplaySnapshot
    _digest: bytes
    positions: tuple[Position, ...]
    stamp: pd.Timestamp
    modem: str | None
    collector_id: str | None
    session_id: str | None
    session_sequence: int | None
    identity: str
    possible_duplicate: bool = False
    order_ambiguous: bool = False
    continuity: str = "initial"
    reasons: tuple[str, ...] = ()

    @property
    def raw(self):
        line = self.positions[0].read(self._snapshot)
        if hashlib.sha256(line).digest() != self._digest:
            raise ReplayError("Frozen observation digest changed")
        return line

    @property
    def envelope(self):
        return parse_record(self.raw, self.positions[0].line, strict=True)[1]


def _identify(snapshot, position, line):
    stamp, record = parse_record(line, position.line, strict=True)
    capture = record["capture"]
    header = record.get("header", {})
    modem = header.get("mac")
    if "mac" in header:
        if not isinstance(modem, str) or not re.fullmatch(r"(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}", modem):
            raise ReplayError("Invalid modem identity")
        modem = modem.lower()
    for name in ("collector_id", "session_id"):
        if name in capture:
            value = capture[name]
            try:
                if not isinstance(value, str):
                    raise ValueError
                identifier = UUID(value)
                if identifier.version != 4 or str(identifier) != value:
                    raise ValueError
            except ValueError:
                raise ReplayError(f"Invalid {name}") from None
    sequence = capture.get("session_sequence")
    if "session_sequence" in capture and (type(sequence) is not int or sequence < 1):
        raise ReplayError("Invalid session_sequence")
    collector, session = capture.get("collector_id"), capture.get("session_id")
    supplied = sum(value is not None for value in (collector, session, sequence))
    identity = "identified" if supplied == 3 else "partial" if supplied else "legacy"
    return Observation(snapshot, hashlib.sha256(line).digest(), (position,), stamp,
                       modem, collector, session, sequence, identity)


def _scan(snapshot):
    """Assign nodes in first source-position order, retaining every physical edge."""
    nodes, positions, edges = [], [], []
    known = None
    collectors, keys = {}, {}
    unkeyed = Counter()
    sessions = defaultdict(lambda: defaultdict(list))
    previous = None
    for source, number, offset, line in snapshot.source_records():
        position = Position(source, number, offset, len(line))
        item = _identify(snapshot, position, line)
        if item.modem is not None:
            if known is not None and known != item.modem:
                raise ReplayError("Conflicting known modem identities")
            known = item.modem
        session, sequence = item.session_id, item.session_sequence
        if session and item.collector_id:
            if collectors.setdefault(session, item.collector_id) != item.collector_id:
                raise ReplayError("Conflicting collector identities within a session")

        node = len(nodes)
        if item.modem and session and sequence is not None:
            node = keys.setdefault((item.modem, session, sequence), node)
        else:
            # An exact content match is a warning only, never an identity.
            unkeyed[item._digest] += 1
        if node == len(nodes):
            nodes.append(item)
            positions.append([])
            edges.append(set())
            if session and sequence is not None:
                sessions[session][sequence].append(node)
        elif nodes[node].raw != line:
            raise ReplayError("Conflicting records for an observation identity")
        positions[node].append(position)
        # Consecutive copies contract to one node. A ... B ... A retains both
        # edges and must fail cycle detection even if A is an exact duplicate.
        if number > 1 and previous != node:
            edges[previous].add(node)
        previous = node

    for i, item in enumerate(nodes):
        nodes[i] = replace(item, positions=tuple(positions[i]),
                           possible_duplicate=unkeyed[item._digest] > 1)
    for sequences in sessions.values():
        for left, right in pairwise(sorted(sequences)):
            before, after = sequences[left], sequences[right]
            # Unscoped observations can share a sequence. Do not order ties.
            # A single intermediate vertex avoids a dense product of two groups.
            if len(before) > 1 and len(after) > 1:
                edges.append(set(after))
                after = [len(edges) - 1]
            for node in before:
                edges[node].update(after)
    return nodes, edges


def _walk(edges, incoming, priority, *, traversal=None):
    """Kahn traversal. Consume bookkeeping vertices before measuring real choices."""
    degree = [len(group) for group in incoming]
    ready = [(priority.get(i, -1), i) for i, count in enumerate(degree) if not count]
    heapq.heapify(ready)
    visited = 0
    while ready:
        rank, node = heapq.heappop(ready)
        visited += 1
        if traversal is not None:
            traversal.append(node)  # Include auxiliary vertices for propagation only.
        if rank >= 0:
            yield node, bool(ready)
        for successor in edges[node]:
            degree[successor] -= 1
            if not degree[successor]:
                heapq.heappush(ready, (priority.get(successor, -1), successor))
    if visited != len(edges):
        raise ReplayError("Contradictory source and session ordering constraints")


def _order(count, edges, *, traversal=None):
    reverse = [set() for _ in edges]
    for node, successors in enumerate(edges):
        for successor in successors:
            reverse[successor].add(node)
    forward = list(_walk(edges, reverse, {i: i for i in range(count)}, traversal=traversal))
    # Force the same linear order backwards. A competing ready node in either
    # direction means the observation can move later or earlier respectively.
    priority = {node: rank for rank, (node, _) in enumerate(reversed(forward))}
    backward = dict(_walk(reverse, edges, priority))
    return [(node, later or backward[node]) for node, later in forward]


def endpoint_reasons(left, right, *, missing_day=False):
    """Shared identity and time checks. Each domain establishes its own adjacency."""
    reasons = []
    if left.modem is None or right.modem is None:
        reasons.append("device_unknown")
    elif left.modem != right.modem:
        raise ReplayError("Conflicting known modem identities")
    if missing_day:
        reasons.append("unselected_day")
    if right.stamp == left.stamp:
        reasons.append("equal_timestamp")
    elif right.stamp < left.stamp:
        reasons.append("clock_regression")
    if left.collector_id and right.collector_id and left.collector_id != right.collector_id:
        reasons.append("collector_change")
    if left.session_id and right.session_id and left.session_id != right.session_id:
        reasons.append("session_change")

    if left.identity == right.identity == "legacy":
        return reasons
    if not (left.session_id and right.session_id and left.session_sequence is not None
            and right.session_sequence is not None):
        reasons.append("incomplete_identity")
    elif left.session_id == right.session_id:
        if right.session_sequence == left.session_sequence:
            reasons.append("sequence_tie")
        elif right.session_sequence > left.session_sequence + 1:
            reasons.append("sequence_gap")
    return reasons


def _continuity(left, right, missing_day):
    reasons = endpoint_reasons(left, right, missing_day=missing_day)
    if left.order_ambiguous or right.order_ambiguous:
        reasons.insert(0, "order_ambiguous")
    legacy = left.identity == right.identity == "legacy"
    if legacy and left.positions[0].source != right.positions[0].source:
        reasons.append("legacy_cross_source")
    if reasons:
        return replace(right, continuity="suppressed", reasons=tuple(reasons))
    return replace(right, continuity="legacy_local" if legacy else "session")


@dataclass(frozen=True)
class ObservationReplay:
    _snapshot: ReplaySnapshot = field(repr=False)
    _items: tuple[Observation, ...] = field(repr=False)
    projections: tuple[Projection, ...] | None = field(default=None, repr=False)

    def __iter__(self):
        self._snapshot.require_open()
        for item in self._items:
            self._snapshot.require_open()
            yield item

    def presentation_order(self):
        """Replay indexes sorted for UTC display only. Preserve replay order on ties."""
        self._snapshot.require_open()
        return sorted(range(len(self._items)), key=lambda i: self._items[i].stamp)

    def manifest(self):
        """Private batch inventory. Observation indexes always refer to replay order."""
        self._snapshot.require_open()
        result = self._snapshot.manifest()
        items = self._items
        known = sum(item.modem is not None for item in items)
        kinds = Counter(item.identity for item in items)
        pairs = Counter(item.continuity for item in items)
        sessions = Counter(item.session_id for item in items)
        collectors = Counter(item.collector_id for item in items)
        no_session = sessions.pop(None, 0)
        no_collector = collectors.pop(None, 0)
        sources = self._snapshot.archives
        physical = sum(a.record_count * len(a.inputs) for a in sources)
        prepared = sum(a.record_count for a in sources)
        groups = {i: [asdict(p) for p in item.positions]
                  for i, item in enumerate(items) if len(item.positions) > 1}
        removed = sum(len(group) - 1 for group in groups.values())
        if prepared != len(items) + removed:
            raise ReplayError("Observation population mismatch")
        result["observations"] = dict(
            policy_version=POLICY_VERSION, physical_records=physical,
            redundant_representation_records=physical - prepared,
            prepared_records=prepared, duplicate_records=removed, logical_records=len(items),
            duplicate_groups=[dict(index=i, positions=positions) for i, positions in groups.items()],
            possible_duplicates=[i for i, item in enumerate(items) if item.possible_duplicate],
            identity_counts={k: kinds[k] for k in ("identified", "partial", "legacy")},
            device_known=known, device_unknown=len(items) - known,
            device_fully_identified=bool(items) and known == len(items),
            distinct_sessions=len(sessions), session_sizes=list(sessions.values()),
            missing_session=no_session, distinct_collectors=len(collectors),
            collector_sizes=list(collectors.values()), missing_collector=no_collector,
            ambiguous_order=[i for i, item in enumerate(items) if item.order_ambiguous],
            continuity_counts={k: pairs[k] for k in ("session", "legacy_local", "suppressed")},
            discontinuities=[dict(index=i, reasons=list(item.reasons))
                             for i, item in enumerate(items) if item.reasons],
        )
        return result


def reconcile(snapshot: ReplaySnapshot, *, source_local=False):
    """Plan one replay within prepare_archives(). No device or clock inference."""
    nodes, edges = _scan(snapshot)
    # Adjacent inventory dates share a segment. A gap splits it in either direction.
    segments = []
    previous = None
    segment = 0
    for archive in snapshot.archives:
        if previous and (archive.day - previous).days > 1:
            segment += 1
        segments.append(segment)
        previous = archive.day

    items = []
    traversal = [] if source_local else None
    order = _order(len(nodes), edges, traversal=traversal)
    for node, ambiguous in order:
        item = replace(nodes[node], order_ambiguous=ambiguous)
        if items:
            left = items[-1]
            gap = segments[left.positions[0].source] != segments[item.positions[0].source]
            item = _continuity(left, item, gap)
        items.append(item)
    projections = None
    if source_local:
        projections = project_sources(snapshot.archives, nodes, edges, traversal, order)
    return ObservationReplay(snapshot, tuple(items), projections)
