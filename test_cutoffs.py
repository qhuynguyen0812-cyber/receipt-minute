"""Rounding cannot decide which amounts cross a full-precision threshold."""
from decimal import Decimal
from fractions import Fraction
import json
import unittest

import cutoffs
import study


def samples():
    return {n: json.loads(study.DATA.with_name(n + ".json").read_bytes()) for n, _ in cutoffs.SOURCES}


class Cutoffs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.views = cutoffs.datasets()

    def test_trace_has_two_transactions_but_one_owner(self):
        report = self.views["missed-75"]["10"]
        self.assertEqual(report["totals"], [42, 42, 40])
        self.assertEqual(report["count"], 423)
        self.assertEqual([r["slot"] for r in report["trace"]], [480125000, 480175000])
        self.assertEqual(len({r["tx"] for r in report["trace"]}), 2)
        self.assertEqual(len({r["owner"] for r in report["trace"]}), 1)
        for row in report["trace"]:
            self.assertEqual(row["passes"], [True, True, False])
            self.assertEqual(row["cents"], "10.00")
            self.assertGreater(row["age_ms"], 50 * 60_000)
            self.assertFalse(row["listed"])

    def test_price_age_changes_denominator(self):
        report = self.views["missed-5"]["10"]
        self.assertEqual((report["count"], report["deferred"]), (332, 91))
        self.assertEqual(report["totals"], [30, 30, 30])
        self.assertEqual(report["trace"], [])

    def test_exact_age_boundary(self):
        xs = [(10, 10, 10, {"age_ms": age}) for age in (299999, 300000, 300001)]
        result = cutoffs.summarize(xs, 10, 300000)
        self.assertEqual(result["totals"], [2, 2, 2])
        self.assertEqual(result["deferred"], 1)

    def test_half_cent_and_near_tie(self):
        self.assertEqual(cutoffs.display(Decimal("9.995")), Decimal("10.00"))
        self.assertEqual(cutoffs.display(Decimal("9.994999999999999999")), Decimal("9.99"))

    def test_cancelling_differences_still_have_evidence(self):
        rows = [(9, 10, 10, dict(slot=1, tx="a", owner="x")),
                (10, 9, 9, dict(slot=2, tx="b", owner="x"))]
        report = cutoffs.summarize(rows, 10)
        self.assertEqual(report["totals"], [1, 1, 1])
        self.assertEqual(len(report["trace"]), 2)

    def test_collision_across_samples(self):
        data = samples()
        first = data["prior"]["blocks"][0]["credits"][0]
        data["second"]["blocks"][0]["credits"][0]["signature"] = first["signature"]
        with self.assertRaisesRegex(ValueError, "repeated across"):
            cutoffs.rows_for(data)

    def test_later_quote_rejected(self):
        data = samples()
        b = data["prior"]["blocks"][0]
        b["reference"]["at_ms"] = 1000 * b["time"] + 1
        with self.assertRaises(ValueError):
            cutoffs.rows_for(data)

    def test_counts_match_independent_rational_arithmetic(self):
        raw = []
        for sample in samples().values():
            for block in sample["blocks"]:
                ref = block["reference"]
                age = block["time"] * 1000 - ref["at_ms"]
                for credit in block["credits"]:
                    unit = Fraction(int(credit["raw"]), 10**6)
                    usd = unit * Fraction(ref["usd"])
                    cents = Fraction((200 * usd + 1) // 2, 100)
                    raw.append((credit["listed"], age, (unit, cents, usd)))
        self.assertEqual(len(raw), 1941)
        for scope, views in self.views.items():
            group, mins = scope.split("-")
            rows = [r for listed, age, r in raw
                    if age <= int(mins) * 60000 and (group == "all" or not listed)]
            for level, view in views.items():
                counts = [sum(r[i] >= int(level) for r in rows) for i in range(3)]
                self.assertEqual(view["totals"], counts)
                self.assertEqual(view["count"], len(rows))
                self.assertEqual(len(view["trace"]), sum(min(r) < int(level) <= max(r) for r in rows))

    def test_build_reproduces_page_and_entry_point(self):
        self.assertEqual(cutoffs.render(), study.DATA.with_name("cutoffs.html").read_text("utf8"))
        page = study.DATA.with_name("index.html").read_text("utf8")
        self.assertIn('href="cutoffs.html#missed-10-75"', page)

