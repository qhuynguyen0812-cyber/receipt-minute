"""Offline checks for the December 13 cutoffs and owner concentration."""
from decimal import Decimal
import unittest

import holdout


class OwnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sample, cls.rows = holdout.load()

    def test_fixed_later_blocks(self):
        self.assertEqual([x["slot"] for x in self.sample["blocks"]], list(range(480800000, 480869001, 3000)))
        self.assertEqual(sum(b["transactions"] for b in self.sample["blocks"]), 6832)
        self.assertEqual(len(self.rows), 405)
        self.assertEqual(len({v[3][1] for v in self.rows if not v[2]}), 36)

    def test_full_then_remove_largest_owners(self):
        expected = [
            (1, 0, 88, 7, "99.89", "9.08"), (1, 1, 87, 6, "98.60", "9.08"),
            (1, 3, 85, 4, "88.05", "9.08"), (100, 0, 88, 3, "99.06", "76.03"),
            (100, 1, 87, 2, "88.29", "76.03"), (100, 3, 85, 0, "0.00", "76.03"),
        ]
        for floor, n, size, count, share, loss in expected:
            with self.subTest(floor=floor, omitted=n):
                row = holdout.cohort(self.rows, n, floor)
                self.assertEqual((row["size"], row["count"]), (size, count))
                self.assertEqual((f"{row['share']:.2f}", f"{row['outside']:.2f}"), (share, loss))

    @staticmethod
    def values(*args):
        return [(Decimal(v), None, False, (str(i), key), None) for i, (key, v) in enumerate(args)]

    def test_rank_missed_totals_only_and_remove_the_whole_owner(self):
        rows = self.values(("a", "3"), ("a", "3"), ("b", "5"), ("c", "0.99999"), ("d", "1"))
        rows.append((Decimal(900), None, True, ("listed", "b"), None))
        kept = holdout.cohort(rows, 1, 1)
        self.assertEqual((kept["size"], kept["count"], kept["retained"]), (3, 2, 6))
        self.assertEqual(kept["outside"], Decimal("0.99999"))

    def test_deterministic_tie_before_filter(self):
        rows = self.values(("z", "1"), ("a", ".5"), ("a", ".5"))
        for order in (rows, rows[::-1]):
            self.assertEqual(holdout.cohort(order, 1, 1)["retained"], 1)

    def test_strict_thresholds(self):
        tiny = [("x", ".01")] * 5
        self.assertFalse(holdout.cohort(self.values(("a", "100"), *tiny), 0, 1)["meets_rule"])
        self.assertFalse(holdout.cohort(self.values(("a", "99"), *[("x", ".1")] * 10), 0, 1)["meets_rule"])
        self.assertTrue(holdout.cohort(self.rows, 0, 1)["meets_rule"])

    def test_empty_denominator(self):
        with self.assertRaisesRegex(ValueError, "No remaining"):
            holdout.cohort(self.values(("x", "1")), 1, 1)

    def test_explanation_matches_each_cutoff(self):
        html = holdout.panel()
        low, high = html.split('<div class="floor-100">')
        self.assertIn("At $1, removing", low)
        self.assertIn("same $9.08", low)
        self.assertIn("At $100, three credits", high)
        self.assertIn("all $76.03", high)
        self.assertNotIn("same $9.08", high)
        self.assertIn("00:04–04:11 UTC", html)

    def test_page_matches_ledger(self):
        html = holdout.panel()
        self.assertIn(html, holdout.DATA.with_name("index.html").read_text("utf8"))
        self.assertIn("480,848,000", html)
        self.assertIn("7,457.94", html)
        self.assertIn("88.05%", html)
