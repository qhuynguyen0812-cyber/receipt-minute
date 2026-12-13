"""Cross-check the independent audit against the interactive comparison."""
from fractions import Fraction
import unittest

import cutoffs
import freshness


class Freshness(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = list(freshness.read_rows())

    def test_agrees_with_interactive_counts_and_rows(self):
        data = cutoffs.datasets()
        for minutes in (5, 75):
            view = data[f"missed-{minutes}"]["10"]
            n, cents, exact, changes = freshness.summarize(self.rows, minutes)
            self.assertEqual((n, cents, exact), (view["count"], *view["totals"][1:]))
            self.assertEqual(changes, {(r["tx"], r["owner"]) for r in view["trace"]})

    def test_deferred_sample_and_owner_concentration(self):
        deferred = [name for name, age, *_ in self.rows if age > 300_000]
        self.assertEqual(deferred, ["prior"] * 91)
        owners = {owner for _, owner in freshness.summarize(self.rows, 75)[3]}
        self.assertEqual(len(owners), 1)
        others = [row for row in self.rows if row[2][1] not in owners]
        self.assertEqual(freshness.summarize(others, 75), (420, 39, 39, set()))

    def test_each_observation_enters_at_its_actual_age(self):
        for seconds, count in ((3033, 0), (3034, 1), (3116, 1), (3117, 2)):
            self.assertEqual(len(freshness.summarize(self.rows, Fraction(seconds, 60))[3]), count)

    def test_exact_half_cent_and_age_ties(self):
        tie = Fraction("9.995")
        rows = [("x", 300_000, ("a", "p"), tie),
                ("x", 300_000, ("a", "q"), tie - Fraction(1, 10**19)),
                ("x", 300_001, ("b", "p"), Fraction(10))]
        self.assertEqual(freshness.summarize(rows, 5), (2, 1, 0, {("a", "p")}))
