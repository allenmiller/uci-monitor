"""Independent bounded permutation oracle for local gaps in a precedence DAG."""

from collections import Counter
from itertools import combinations, pairwise, permutations, product
import unittest

from analysis.observation_replay import _order
from analysis.source_projection import InteriorPlanner


def enumerate_orders(count, arcs):
    return {p for p in permutations(range(count))
            if all(p.index(a) < p.index(b) for a, b in arcs)}


def oracle(valid, chain):
    """Consider every order compatible with adding this physical source."""
    orders = {p for p in valid if tuple(v for v in p if v in chain) == chain}
    gaps = []
    for a, c in pairwise(chain):
        interiors = [set(p[p.index(a) + 1:p.index(c)]) for p in orders]
        if set.intersection(*interiors):
            gaps.append("forced")
        elif set.union(*interiors):
            gaps.append("possible")
        else:
            gaps.append("none")
    return orders, tuple(gaps)


class ProjectionOracleTests(unittest.TestCase):
    def check_chains(self, n, vertices, arcs, valid, counts):
        counts["graphs"] += 1
        counts["orders"] += len(valid)
        # All ordered subsequences, including the empty and singleton projections.
        chains = {chain for p in valid for k in range(n + 1) for chain in combinations(p, k)}
        for chain in chains:
            orders, expected = oracle(valid, chain)
            counts["chains"] += 1
            counts["compatible_orders"] += len(orders)
            counts.update(expected)
            moving = {v: len({p.index(v) for p in orders}) > 1 for v in range(n)}
            for labels in (tuple(range(n)), tuple(reversed(range(n)))):
                # Relabel real nodes to change Kahn priorities. Leave auxiliaries last.
                ids = labels + tuple(range(n, vertices))
                edges = [set() for _ in ids]
                for a, b in arcs | set(pairwise(chain)):
                    edges[ids[a]].add(ids[b])
                traversal = []
                ordered = _order(n, edges, traversal=traversal)
                self.assertEqual(ordered, _order(n, edges))
                first = min(orders, key=lambda p: tuple(ids[v] for v in p))
                self.assertEqual(ordered, [(ids[v], moving[v]) for v in first])
                planner = InteriorPlanner(n, edges, traversal)
                actual = planner.classify(tuple(ids[v] for v in chain))
                self.assertEqual(actual, expected, (arcs, chain, labels))

    def test_every_four_vertex_dag_and_compatible_source_chain(self):
        arcs = tuple(permutations(range(4), 2))
        counts = Counter()
        for mask in range(1 << len(arcs)):
            graph = {arc for i, arc in enumerate(arcs) if mask & (1 << i)}
            valid = enumerate_orders(4, graph)
            if valid:
                self.check_chains(4, 4, graph, valid, counts)
        self.assertEqual(counts, dict(graphs=543, orders=1536, chains=12123,
                                      compatible_orders=24576, forced=1704, possible=4056, none=10560))

    def test_tied_groups_with_auxiliary_and_independent_or_anchored_fifth_node(self):
        counts = Counter()
        expanded = 0
        for lower in combinations(range(5), 2):
            for upper in combinations(set(range(5)) - set(lower), 2):
                spare, = set(range(5)) - set(lower) - set(upper)
                choices = [set()] + [{(spare, v)} for v in lower] + [{(v, spare)} for v in upper]
                for extra in choices:
                    graph = extra | set(product(lower, [5])) | set(product([5], upper))
                    full = enumerate_orders(6, graph)
                    expanded += len(full)
                    projected = {tuple(v for v in p if v != 5) for p in full}
                    direct = enumerate_orders(5, extra | set(product(lower, upper)))
                    self.assertEqual(projected, direct)
                    self.check_chains(5, 6, graph, projected, counts)
        self.assertEqual(expanded, 1440)
        self.assertEqual(counts, dict(graphs=150, orders=1320, chains=10500,
                                      compatible_orders=42240, forced=960, possible=8520, none=13320))
