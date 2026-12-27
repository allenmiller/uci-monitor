"""Independent finite reference models. Production only supplies the actual result."""

from collections import Counter
from itertools import product
import unittest

from tests_analysis.test_batch_health import sample
from tests_analysis.test_docsis_reconciliation import PACIFIC, X, calendar, compute, memberships, row


def partitions(items):
    """Every unlabeled set partition once, including forbidden assignments."""
    if not items:
        yield ()
        return
    head, *tail = items
    for blocks in partitions(tail):
        yield ((head,),) + blocks
        for i, block in enumerate(blocks):
            yield blocks[:i] + ((head,) + block,) + blocks[i+1:]


def permissible(block):
    # An identity keeps one symbol and can appear only once per snapshot.
    return (len({symbol for _, _, symbol in block}) == 1
            and len({index for index, _, _ in block}) == len(block))


def assignment_oracle(exports):
    labels = [(i, j, symbol) for i, text in enumerate(exports) for j, symbol in enumerate(text)]
    examined = 0
    feasible = []
    for blocks in partitions(labels):
        examined += 1
        if all(permissible(block) for block in blocks):
            feasible.append(blocks)
    minimum = min(map(len, feasible))
    smallest = [p for p in feasible if len(p) == minimum]
    # Count blocks, never snapshot maxima. Verify every minimizer agrees.
    counts = {tuple(sum(b[0][2] == s for b in p) for s in "XY") for p in smallest}
    if len(counts) != 1:
        raise AssertionError("Inconsistent identity counts among minimum partitions")
    return examined, len(labels), counts.pop(), len(smallest), len(feasible)


# Symbolic reference table. Each entry gives the family outcome and candidate
# cardinality. All unlisted combinations of usable symbols are conflicts.
ADMISSION = {
    frozenset(): ("none", 0),
    frozenset(["R1"]): ("R1", 1),
    frozenset(["R2"]): ("R2", 2),
    frozenset(["F1"]): ("F", 1),
    frozenset(["F2"]): ("F", 2),
    frozenset(["F1", "F2"]): ("F", 2),
}
WIDTH = dict(E=0, M=0, I=0, P=1, D=1, U=2, R1=1, R2=2, F1=1, F2=2)


def temporal_oracle(sequence):
    active = frozenset(sequence) & {"R1", "R2", "F1", "F2"}
    outcome, count = ADMISSION.get(active, ("Q", 0))
    refs = {}
    for i, token in enumerate(sequence):
        for j in range(WIDTH[token]):
            refs[i, j] = token if token in ("P", "D", "U") else outcome[0]
    return outcome, count, refs


def temporal_records(i):
    # Real resolver inputs for the abstract alphabet. The two ordinary years
    # surround a year when this exact wall time occurs twice in the same zone.
    return dict(E=sample(i, ev_log_docsis=""), M=sample(i), I=sample(i, ev_log_docsis=None),
                P=sample(i, ev_log_docsis="unparsed"),
                D=sample(i, modem=None, time=1730536800, ev_log_docsis=X),
                U=calendar(i, None, 2),
                R1=calendar(i, "2024-11-02T08:40Z"),
                R2=calendar(i, "2026-11-02T09:40Z", 2),
                F1=calendar(i, "2025-11-02T08:40Z"),
                F2=calendar(i, "2025-11-02T09:40Z", 2))


class OracleTests(unittest.TestCase):
    def test_exhaustive_assignment_partitions(self):
        totals = Counter()
        exports = ("", "X", "Y", "XX", "XY", "YX", "YY")
        for case in product(exports, repeat=3):
            with self.subTest(case=case):
                examined, size, (x, y), minima, feasible = assignment_oracle(case)
                records = [row(i, text.replace("X", "A").replace("Y", "B")) for i, text in enumerate(case)]
                r = compute(records)
                expected = {k: n for k, n in (("T3 timeout", x), ("T4 timeout", y)) if n}
                self.assertEqual(r.candidates_by_type, expected)
                self.assertEqual((r.candidates, r.resolved_candidates), (x+y, x+y))
                self.assertEqual(memberships(r), {(i, j): "R" for i, text in enumerate(case)
                                                  for j in range(len(text))})
                for family in r.families:
                    symbol = {"T3 timeout": "X", "T4 timeout": "Y"}[family.classification.event_type]
                    observed = {(m.observation, j) for m in family.supports[0].members for j in m.ordinals}
                    self.assertEqual(observed, {(i, j) for i, text in enumerate(case)
                                                for j, s in enumerate(text) if s == symbol})
                self.assertEqual(all(g.unique_permissible_assignment for g in r.families), feasible == 1)
                self.assertEqual(all(g.unique_minimum_assignment for g in r.families), minima == 1)
                totals.update(cases=1, sightings=size, partitions=examined, X=x, Y=y, candidates=x+y,
                              only=feasible == 1, unique_minimum_only=feasible > 1 and minima == 1,
                              multiple_minima=minima > 1, multiple=feasible > 1)
        self.assertEqual(totals, dict(cases=343, sightings=1470, partitions=19759,
                                      X=443, Y=443, candidates=886, only=43,
                                      unique_minimum_only=112, multiple_minima=188, multiple=300))

    def test_exhaustive_temporal_dispositions(self):
        rows = [temporal_records(i) for i in range(3)]
        cases, sightings, candidates = Counter(), Counter(), Counter()
        for case in product(WIDTH, repeat=3):
            with self.subTest(case=case):
                outcome, count, refs = temporal_oracle(case)
                r = compute([record[token] for record, token in zip(rows, case, strict=True)], PACIFIC)
                self.assertEqual(memberships(r), refs)
                self.assertEqual(Counter(r.sightings), Counter(refs.values()))
                self.assertEqual(r.candidates, count)
                self.assertEqual(r.ambiguous_candidates, count if outcome == "F" else 0)
                self.assertEqual(r.candidates_by_type, {"T3 timeout": count} if count else {})
                if outcome == "none":
                    self.assertEqual(len(r.families), int("U" in case))
                    if r.families:
                        self.assertEqual(r.families[0].disposition, "U")
                else:
                    family, = r.families
                    self.assertEqual(family.disposition, outcome[0])
                    self.assertEqual(family.candidates, count or None)
                    # Each support must preserve precisely its own observations,
                    # including maxima that were withdrawn by family quarantine.
                    expected = {}
                    for i, token in enumerate(case):
                        if token in ("F1", "F2", "R1", "R2"):
                            key = {"F1": 2025, "F2": 2025, "R1": 2024, "R2": 2026}[token]
                            expected.setdefault(key, []).append((i, WIDTH[token]))
                    actual = {}
                    for support in family.supports:
                        year = support.signature.local_year
                        actual[year] = [(m.observation, len(m.ordinals)) for m in support.members]
                        self.assertEqual(support.maximum, 2 if any(n == 2 for _, n in expected[year]) else 1)
                        self.assertEqual(support.signature.event_utc is None, year == 2025)
                    self.assertEqual(len(family.supports), len(expected))
                    self.assertEqual(actual, expected)
                cases[outcome] += 1
                sightings.update(r.sightings)
                candidates.update(R=r.resolved_candidates, F=r.ambiguous_candidates)
        self.assertEqual(cases, dict(none=216, R1=127, R2=127, F=296, Q=234))
        self.assertEqual(sum(cases.values()), 1000)
        self.assertEqual(sightings, dict(D=300, P=300, U=600, Q=783, R=441, F=576))
        self.assertEqual(sum(sightings.values()), 3000)
        self.assertEqual(candidates, dict(R=381, F=465))
        self.assertEqual(sum(candidates.values()), 846)
