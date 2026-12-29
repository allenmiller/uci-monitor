"""Bounded byte populations. No production imports or filesystem reader."""

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from fractions import Fraction
import gzip
from hashlib import sha256
from io import BytesIO
from itertools import pairwise
import json
import re
from uuid import UUID

import pandas as pd


MAX_BYTES = 8 * 1024 * 1024
MAX_RECORDS = 128
# Deliberately narrower byte admission than the 2 GiB planning ceiling.
MULTI_BYTES = 128 * 1024**2
MULTI_RECORDS = 8192
MULTI_LINES = 262144


def require(condition):
    if not condition:
        raise ValueError("Synthetic reference input rejected")


def _unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs))
    return result


@dataclass(repr=False)
class Node:
    stamp: pd.Timestamp
    document: dict
    device: str | None
    session: str | None
    collector: str | None
    sequence: int | None
    positions: list = field(default_factory=list)
    duplicate: bool = False
    ambiguous: bool = False

    @property
    def identity(self):
        supplied = sum(x is not None for x in (self.collector, self.session, self.sequence))
        return ("legacy", "partial", "partial", "identified")[supplied]


def _record(raw, day):
    record = json.loads(raw.decode("utf-8"), parse_float=Decimal,
                        parse_constant=lambda _: require(False), object_pairs_hook=_unique)
    cap = record["capture"]
    doc = record["document"]
    require(type(doc) is dict and type(cap) is dict)
    epoch = Decimal(str(cap["timestamp"]))
    require(epoch.is_finite() and -62135596800 <= epoch < 253402300800)
    require(abs(epoch.as_tuple().exponent) <= 100 and len(epoch.as_tuple().digits) <= 100)
    ns = Fraction(epoch) * 10**9
    stamp = pd.Timestamp(ns.numerator // ns.denominator, unit="ns", tz="UTC")
    require(stamp.date() == day)
    header = record.get("header", {})
    require(type(header) is dict)
    device = None
    if "mac" in header:
        device = header["mac"].lower()
        require(re.fullmatch(r"(?:[0-9a-f]{2}:){5}[0-9a-f]{2}", device))
    for name in ("session_id", "collector_id"):
        if name in cap:
            uid = UUID(cap[name])
            require(str(uid) == cap[name] and uid.version == 4)
    seq = cap.get("session_sequence")
    if "session_sequence" in cap:
        require(type(seq) is int and seq > 0)
    return Node(stamp, doc, device, cap.get("session_id"), cap.get("collector_id"), seq)


def _streams(files, ceiling=MAX_BYTES):
    require(0 < len(files) <= 4 and sum(map(len, files.values())) <= ceiling)
    bases, late = {}, {}
    for name, data in files.items():
        match = re.fullmatch(r"inform-(\d{4}-\d\d-\d\d)\.(jsonl|jsonl\.gz|late\.jsonl)", name)
        require(match and type(data) is bytes)
        day = date.fromisoformat(match[1])
        if match[2] == "late.jsonl":
            late[day] = data
        else:
            bases.setdefault(day, {})[match[2]] = data
    require(late.keys() <= bases.keys() and len(bases) + len(late) <= 2)
    remaining = ceiling
    for day, forms in sorted(bases.items()):
        if "jsonl.gz" in forms:
            require(forms["jsonl.gz"])
            with gzip.GzipFile(fileobj=BytesIO(forms["jsonl.gz"])) as stream:
                data = stream.read(remaining + 1)
            require(not data or data.endswith(b"\n"))
            require(forms.get("jsonl", data) == data)
        else:
            require(day not in late)
            data = forms["jsonl"]
        remaining -= len(data) + len(late.get(day, b""))
        require(remaining >= 0)
        yield day, "base", data, len(forms)
        if day in late:
            yield day, "supplement", late[day], 1


def _order(nodes, chains):
    # Exact transitive closure. Integer masks keep the dense two-chain
    # case bounded without materializing millions of Python set entries.
    n = len(nodes)
    edges = [0] * n
    for chain in chains:
        for a, b in pairwise(chain):
            edges[b] |= 1 << a
    sessions = defaultdict(list)
    for i, node in enumerate(nodes):
        if node.session and node.sequence:
            sessions[node.session].append((node.sequence, i))
    for entries in sessions.values():
        previous = current = 0
        seq = None
        for value, i in sorted(entries):
            if seq != value:
                previous |= current
                current, seq = 0, value
            edges[i] |= previous
            current |= 1 << i

    order = []
    remaining = (1 << n) - 1
    while remaining:
        candidates = remaining
        while candidates:
            bit = candidates & -candidates
            i = bit.bit_length() - 1
            if not edges[i] & remaining:
                break
            candidates ^= bit
        require(candidates)
        order.append(i)
        remaining ^= bit

    rank = {node: i for i, node in enumerate(order)}
    before, after = [0] * n, [0] * n
    for i, node in enumerate(order):
        parents = edges[node]
        while parents:
            bit = parents & -parents
            j = rank[bit.bit_length() - 1]
            before[i] |= (1 << j) | before[j]
            parents ^= bit
    for i in reversed(range(n)):
        parents = edges[order[i]]
        while parents:
            bit = parents & -parents
            j = rank[bit.bit_length() - 1]
            after[j] |= (1 << i) | after[i]
            parents ^= bit
        nodes[order[i]].ambiguous = before[i].bit_count() + after[i].bit_count() != n - 1
    return ([nodes[i] for i in order], [[rank[i] for i in chain] for chain in chains],
            (before, after))


def replay(files, *, multi=False):
    """Read fixture bytes once. Positions bind every later comparison to the same records."""
    nodes, chains, sources, inventory = [], [], [], []
    devices, collectors, keyed, unkeyed = set(), {}, {}, defaultdict(list)
    prepared = physical = lines = 0
    for source, (day, role, data, copies) in enumerate(_streams(files, MULTI_BYTES if multi else MAX_BYTES)):
        identity = dict(day=str(day), role=role, bytes=len(data), sha256=sha256(data).hexdigest())
        sources.append(identity)
        chains.append([])
        offset = count = 0
        while (end := data.find(b"\n", offset)) >= 0:
            prepared += 1
            physical += copies
            count += 1
            require(prepared <= (MULTI_RECORDS if multi else MAX_RECORDS) and end + 1 - offset <= 4 * 1024**2)
            raw = data[offset:end + 1]
            node = _record(raw, day)
            log = node.document.get("ev_log_docsis")
            if isinstance(log, str):
                require(len(log.encode()) <= 128 * 1024)
                width = sum(bool(line.strip()) for line in log.splitlines())
                lines += width
                require(width <= 128 and lines <= (MULTI_LINES if multi else 8192))
            if node.device:
                devices.add(node.device)
                require(len(devices) == 1)
            if node.session and node.collector:
                require(collectors.setdefault(node.session, node.collector) == node.collector)
            i = len(nodes)
            key = node.device, node.session, node.sequence
            if all(key):
                known, i = keyed.setdefault(key, (raw, i))
                require(known == raw)
            else:
                unkeyed[raw].append(i)
            if i == len(nodes):
                nodes.append(node)
            nodes[i].positions.append((source, count, offset, len(raw)))
            if not chains[-1] or chains[-1][-1] != i:
                chains[-1].append(i)
            offset = end + 1
        require(len(data) - offset <= 4 * 1024**2)
        inventory.append(dict(**identity, records=count, ignored_tail_bytes=len(data) - offset,
                              gzip_verified=role == "base" and f"inform-{day}.jsonl.gz" in files,
                              original_equivalence_verified=copies == 2))
    for group in unkeyed.values():
        for i in group:
            nodes[i].duplicate = len(group) > 1
    ordered, chains, before = _order(nodes, chains)
    payload = json.dumps(dict(version=1, archives=sources), separators=(",", ":"), sort_keys=True)
    counts = dict(physical_records=physical, prepared_records=prepared, logical_records=len(nodes),
                  duplicate_records=prepared - len(nodes), redundant_representation_records=physical - prepared)
    return ordered, chains, before, inventory, counts, sha256(payload.encode()).hexdigest()


def _boundary(nodes, a, b, local, interior):
    x, y = nodes[a], nodes[b]
    elapsed = Decimal(y.stamp.value - x.stamp.value) / 10**9
    reasons = []
    legacy = x.identity == y.identity == "legacy"
    if not local and (x.ambiguous or y.ambiguous):
        reasons.append("order_ambiguous")
    if not (x.device and y.device):
        reasons.append("device_unknown")
    if abs(y.stamp.date() - x.stamp.date()) > timedelta(days=1):  # At most two sources.
        reasons.append("unselected_day")
    if elapsed <= 0:
        reasons.append("equal_timestamp" if not elapsed else "clock_regression")
    if x.collector and y.collector and x.collector != y.collector:
        reasons.append("collector_change")
    if x.session and y.session and x.session != y.session:
        reasons.append("session_change")
    if legacy:
        if not local and x.positions[0][0] != y.positions[0][0]:
            reasons.append("legacy_cross_source")
    elif not all((x.session, y.session, x.sequence, y.sequence)):
        reasons.append("incomplete_identity")
    elif x.session == y.session and y.sequence != x.sequence + 1:
        reasons.append("sequence_tie" if y.sequence == x.sequence else "sequence_gap")
    if interior == "forced":
        reasons.append("forced_interior")
    kind = ("source_legacy" if local else "legacy_local") if legacy else ("source_session" if local else "session")
    return (a, b, elapsed, "suppressed" if reasons else kind, tuple(reasons), interior)


def intervals(nodes, chains, closure):
    before, after = closure
    universe = (1 << len(nodes)) - 1

    def interior(a, b):
        if after[a] & before[b]:
            return "forced"
        if universe & ~(before[a] | after[b] | (1 << a) | (1 << b)):
            return "possible"
        return "none"

    domains = []
    for i, indexes in enumerate([list(range(len(nodes))), *chains]):
        pairs = tuple(_boundary(nodes, a, b, i != 0, interior(a, b) if i else None)
                      for a, b in pairwise(indexes))
        eligible = {(a, b) for a, b, _, _, reasons, _ in pairs if not reasons}
        domains.append((tuple(indexes), pairs, eligible))
    shared = Counter(pair for _, _, pairs in domains[1:] for pair in pairs)
    global_pairs = domains[0][2]
    overlap = dict(global_eligible=len(global_pairs), local_eligible_memberships=sum(shared.values()),
                   distinct_local_eligible=len(shared), eligible_in_multiple_sources=sum(v > 1 for v in shared.values()),
                   global_only=len(global_pairs - shared.keys()), shared=len(global_pairs & shared.keys()),
                   local_only=len(shared.keys() - global_pairs))
    return [d[:2] for d in domains], overlap
