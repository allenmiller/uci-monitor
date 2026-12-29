"""Compare the mask implementation against the set algorithms from 5879b3a."""

from collections import Counter
from datetime import datetime
from itertools import pairwise
from random import Random
from types import SimpleNamespace
import unittest

from tests_analysis.reference_replay_3d import _boundary, _order, intervals, require


def baseline_order(nodes, chains):
    # A bounded transitive closure instead of production's two priority walks.
    before = [set() for _ in nodes]
    for chain in chains:
        for a, b in pairwise(chain):
            before[b].add(a)
    for i, node in enumerate(nodes):
        if node.session and node.sequence:
            before[i].update(j for j, other in enumerate(nodes)
                             if other.session == node.session and other.sequence
                             and other.sequence < node.sequence)
    order = []
    remaining = set(range(len(nodes)))
    while remaining:
        ready = [i for i in remaining if not before[i] & remaining]
        require(ready)
        i = min(ready)
        for j in tuple(before[i]):
            before[i].update(before[j])
        remaining.remove(i)
        order.append(i)
    for i, node in enumerate(nodes):
        latest = len(nodes) - 1 - sum(i in earlier for earlier in before)
        node.ambiguous = len(before[i]) != latest
    rank = {node: i for i, node in enumerate(order)}
    return ([nodes[i] for i in order], [[rank[i] for i in chain] for chain in chains],
            [{rank[j] for j in before[i]} for i in order])


def baseline_intervals(nodes, chains, before):
    def interior(a, b):
        if any(a in before[k] for k in before[b]):
            return "forced"
        if any(k not in (a, b) and k not in before[a] and b not in before[k]
               for k in range(len(nodes))):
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


class Stamp(datetime):
    @property
    def value(self):
        return self.second * 10**9


def solve(config, chains, *, baseline):
    nodes = [SimpleNamespace(tag=i, stamp=Stamp(2025, 1, 1, 0, 0, i % 60),
                             session=s, sequence=q, collector="a", device="b",
                             positions=[(j,) for j, c in enumerate(chains) if i in c],
                             identity="legacy" if not s else "identified")
             for i, (s, q) in enumerate(config)]
    try:
        ordered, cc, closure = (baseline_order if baseline else _order)(nodes, chains)
    except ValueError:
        return None
    n = len(ordered)
    if baseline:
        preds = closure
        result = baseline_intervals(ordered, cc, closure)
    else:
        preds = [{j for j in range(n) if mask & (1 << j)} for mask in closure[0]]
        if not all(bool(closure[1][j] & (1 << i)) == (j in preds[i])
                   for i in range(n) for j in range(n)):
            raise AssertionError("Inconsistent successor mask")
        result = intervals(ordered, cc, closure)
    return [(node.tag, node.ambiguous) for node in ordered], cc, preds, result


class GraphDifferential(unittest.TestCase):
    def test_set_and_mask_equivalence(self):
        rng = Random(98147)
        counts = Counter()
        for case in range(1200):
            n = rng.randint(2, 16) if case < 1180 else rng.choice((63, 64, 65, 127, 128, 129))
            ids = list(range(n))
            rng.shuffle(ids)
            chains = [[], []]
            for i in ids:
                k = rng.randrange(2)
                chains[k].append(i)
                if rng.random() < .15:
                    chains[1-k].append(i)
            config = [(rng.choice([None, "a", "b"]), rng.choice([None, 1, 1, 2, 3]) if case % 2 else j+1)
                      for j in range(n)]
            if case % 2 == 0:
                config = [config[ids.index(i)] for i in range(n)]
            if case % 7 == 0:
                rng.shuffle(chains[1])
            old = solve(config, chains, baseline=True)
            self.assertEqual(old, solve(config, chains, baseline=False), case)
            counts["cycles" if old is None else "ordered"] += 1
        self.assertEqual(counts, {"ordered": 834, "cycles": 366})
