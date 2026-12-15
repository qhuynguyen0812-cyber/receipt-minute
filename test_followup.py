"""Cross-check all screen states directly from token changes and price observations."""
from decimal import Decimal, localcontext, ROUND_HALF_UP
from fractions import Fraction
import json
import unittest

import followup
import replication


class FollowUp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = followup.build()
        cls.blocks = json.loads(replication.DATA.read_bytes())["blocks"]
        cls.previous = replication.earlier_owners()

    def test_independent_decimal_decisions(self):
        cases = self.data["cases"]
        self.assertEqual(len(self.data["views"]), 27)
        with localcontext() as ctx:
            ctx.prec = 70
            for key, view in self.data["views"].items():
                group, floor, minutes = key.split("-")
                eligible = deferred = passed = displayed = 0
                changed = []
                for block in self.blocks:
                    quote = block["reference"]
                    age = block["time"] * 1000 - quote["at_ms"]
                    for credit in block["credits"]:
                        if group != "all" and credit["listed"]:
                            continue
                        if group == "other" and credit["owner"] in self.previous:
                            continue
                        if age > int(minutes) * 60000:
                            deferred += 1
                            continue
                        eligible += 1
                        value = Decimal(credit["raw"]) * Decimal(quote["usd"]) / 1000000
                        first = value >= Decimal(floor)
                        second = value.quantize(Decimal(".01"), rounding=ROUND_HALF_UP) >= Decimal(floor)
                        passed += first
                        displayed += second
                        if first != second:
                            changed.append((block["slot"], credit["signature"], credit["owner"],
                                            value, age, credit["listed"]))
                actual = [cases[i] for i in view["ids"]]
                self.assertEqual([(c["slot"], c["sig"], c["owner"], Decimal(c["usd"]), c["age"],
                                   c["listed"]) for c in actual], changed, key)
                self.assertEqual(view["exact"], passed)
                self.assertEqual(view["rounded"], displayed)
                self.assertEqual(view["eligible"], eligible)
                self.assertEqual(view["deferred"], deferred)
                self.assertEqual(view["distinct_owners_affected"], len({c[2] for c in changed}))

    def test_age_tradeoff(self):
        self.assertEqual([(v["deferred"], len(v["ids"])) for v in
                          [self.data["views"][f"missed-10-{m}"] for m in (3, 4, 5)]],
                         [(265, 0), (150, 1), (0, 2)])

    def test_age_comparisons_preserve_the_cohort(self):
        for name in ("missed", "other", "all"):
            for floor in (1, 10, 100):
                rows = [self.data["views"][f"{name}-{floor}-{age}"] for age in (3, 4, 5)]
                self.assertEqual(rows[-1]["deferred"], 0)
                for row in rows:
                    self.assertEqual(row["eligible"] + row["deferred"], rows[-1]["eligible"])
                    self.assertEqual(row["rounded"] - row["exact"], len(row["ids"]))
                for left, right in zip(rows, rows[1:]):
                    self.assertLessEqual(left["eligible"], right["eligible"])
                    self.assertTrue(set(left["ids"]).issubset(right["ids"]))

    def test_chart_examples(self):
        views = self.data["views"]
        for age, deferred, changed in [(3, 265, 0), (4, 150, 1), (5, 0, 2)]:
            row = views[f"missed-10-{age}"]
            self.assertEqual((row["deferred"], len(row["ids"])), (deferred, changed))
        row = views["all-10-3"]
        self.assertEqual((row["eligible"], len(row["ids"])), (1615, 3))

    def test_no_inexact_output(self):
        self.assertEqual(followup.exact(Fraction(1, 8)), "0.125")
        with self.assertRaises(ValueError):
            followup.exact(Fraction(1, 3))

    def test_products_and_original_flag(self):
        for item in self.data["cases"]:
            self.assertEqual(Fraction(item["price"]) * Fraction(item["tokens"]), Fraction(item["usd"]))
            self.assertEqual(item["original"], item["owner"] in self.previous)

    def test_rebuild_and_links(self):
        text = followup.render()
        self.assertEqual(followup.OUT.read_text(encoding="utf8"), text)
        self.assertNotIn("@@DATA@@", text)
        self.assertIn('href="followup.html"', (followup.OUT.parent / "index.html").read_text(encoding="utf8"))
        self.assertIn("https://www.coingecko.com/en/coins/usd-coin", text)
        self.assertNotIn("fetch(", text)

