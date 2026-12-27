"""Independent finite time oracle. Enumerate simultaneous subsets within labeled exports."""

from collections import Counter
from itertools import combinations, product
import unittest

import pandas as pd

from tests_analysis.test_docsis_reconciliation import PACIFIC, calendar
from tests_analysis.test_docsis_temporal import FOLD_0, FOLD_1, ORDINARY, compute


TIMES = {10: pd.Timestamp("2025-01-01T00:00:10Z"), 20: pd.Timestamp("2025-01-01T00:00:20Z")}


def oracle(case):
    # Each subset of positions witnesses a level, but a point counts only once at that level.
    evidence = {}
    for label, (size, time) in enumerate(case):
        for k in (1, 2, 3):
            for _ in combinations(range(size), k):
                evidence.setdefault(k, {}).setdefault(time, set()).add(label)
    return {k: (TIMES[min(groups)], tuple(sorted(groups[min(groups)])))
            for k, groups in evidence.items()}


class TemporalOracleTests(unittest.TestCase):
    def check_population(self, kind, references):
        counts = {k: Counter() for k in (1, 2, 3)}
        cases = 0
        for case in product(product(range(4), TIMES), repeat=3):
            with self.subTest(kind=kind, case=case):
                expected = oracle(case)
                records = [calendar(time, reference, size)
                           for (size, time), reference in zip(case, references, strict=True)]
                output = compute(records, PACIFIC)
                cases += 1
                self.assertEqual(output.reconciliation.candidates, len(expected))
                if not expected:
                    self.assertEqual(output.families, ())
                    continue
                family, = output.families
                source, = output.reconciliation.families
                self.assertEqual(source.disposition, kind)
                self.assertEqual(family.earliest_content_capture_utc, expected[1][0])
                self.assertEqual(len(family.thresholds), len(expected))
                for k, level in enumerate(family.thresholds, 1):
                    time, labels = expected[k]
                    self.assertEqual(level.capture_utc, time)
                    self.assertEqual(level.witness_count, len(labels))
                    self.assertEqual(output.witnesses(family.reference, k), labels)
                    counts[k][level.witness_count] += 1

        self.assertEqual(cases, 512)
        self.assertEqual(counts, {
            1: {1: 261, 2: 189, 3: 54},
            2: {1: 312, 2: 120, 3: 16},
            3: {1: 255, 2: 39, 3: 2},
        })
        self.assertEqual([c.total() for c in counts.values()], [504, 448, 296])
        totals = sum(counts.values(), Counter())
        self.assertEqual(totals, {1: 828, 2: 348, 3: 72})
        self.assertEqual(totals.total(), 1248)

    def test_resolved(self):
        self.check_population("R", (ORDINARY,) * 3)

    def test_ambiguous_calendar(self):
        self.check_population("F", (FOLD_0, FOLD_1, FOLD_0))
