"""Project physical source chains while the reconciled precedence graph is available."""

from dataclasses import dataclass

from .archive_replay import ReplayError


@dataclass(frozen=True, slots=True)
class SourceKey:
    """LogicalArchive.identity(), independent of the selected representation."""

    day: str
    role: str
    bytes: int
    sha256: str


@dataclass(frozen=True, slots=True)
class Projection:
    source: SourceKey
    indexes: tuple[int, ...]  # Original batch indexes in physical line order.
    interiors: tuple[str, ...]  # One per neighboring pair.


class InteriorPlanner:
    """Two DAG passes per source, reusing linear scratch space across sources."""

    def __init__(self, real_count, edges, traversal):
        self.real_count = real_count
        self.edges = edges
        self.traversal = traversal
        self.before = [-1] * len(edges)
        self.after = [0] * len(edges)
        self.possible = [0] * real_count
        self.forced = [False] * real_count

    def classify(self, chain):
        """Return forced, possible or none for each gap in a physical chain."""
        size = len(chain)
        if size < 2:
            return ()
        before, after = self.before, self.after
        for node in self.traversal:
            before[node] = -1
            after[node] = size
        for i, node in enumerate(chain):
            before[node] = after[node] = i
            self.possible[i] = 0
            self.forced[i] = False

        # The latest chain predecessor propagates forward, the earliest
        # chain successor backward. Auxiliary vertices participate in both.
        for node in self.traversal:
            for child in self.edges[node]:
                if before[node] > before[child]:
                    before[child] = before[node]
        for node in reversed(self.traversal):
            for child in self.edges[node]:
                if after[child] < after[node]:
                    after[node] = after[child]

        for node in range(self.real_count):
            lo, hi = before[node], after[node]
            if lo == hi:  # On the chain itself.
                continue
            if hi == lo + 1 and 0 <= lo and hi < size:
                self.forced[lo] = True
            # This observation can lie in any gap i with lo <= i < hi.
            # Range additions avoid enumerating all such gaps for each node.
            self.possible[max(0, lo)] += 1
            self.possible[min(size - 1, hi)] -= 1

        active = 0
        result = []
        for i in range(size - 1):
            active += self.possible[i]
            result.append("forced" if self.forced[i] else "possible" if active else "none")
        return tuple(result)


def project_sources(archives, nodes, edges, traversal, order):
    """Use all positions, including copies whose primary source is elsewhere."""
    chains = [[] for _ in archives]
    lines = [0] * len(archives)
    indexes = {}
    # Physical edges constrain every topological walk to source line order.
    # Check that invariant for every line, even when copies collapse.
    for index, (node, _) in enumerate(order):
        indexes[node] = index
        for position in nodes[node].positions:
            source = position.source
            lines[source] += 1
            if lines[source] != position.line:
                raise ReplayError("Projection violates physical source order")
            chain = chains[source]
            if not chain or chain[-1] != node:
                chain.append(node)

    planner = InteriorPlanner(len(nodes), edges, traversal)
    projections = []
    for archive, chain, count in zip(archives, chains, lines, strict=True):
        if count != archive.record_count:
            raise ReplayError("Incomplete logical source projection")
        projections.append(Projection(SourceKey(**archive.identity()),
                                      tuple(indexes[node] for node in chain),
                                      planner.classify(chain)))
    return tuple(projections)
