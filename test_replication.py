"""Independently evaluate the follow-up with Decimal rather than rational cutoffs."""
from copy import deepcopy
from decimal import Decimal, ROUND_HALF_UP, localcontext
from fractions import Fraction
import json
import unittest

import replication as r


class Replication(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(r.DATA.read_bytes())
        cls.plan = json.loads(r.PLAN.read_bytes())
        cls.events = r.read_sample(cls.data, cls.plan)

    def test_matches_decimal_row_by_row(self):
        with localcontext() as context:
            context.prec = 60
            for missed_only, drop in [(True, ()), (True, r.earlier_owners()), (False, ())]:
                for floor in (10, 1, 100):
                    exact, cents, deferred, eligible = 0, 0, 0, 0
                    changes = set()
                    for b in self.data["blocks"]:
                        q = b["reference"]
                        for tx in b["credits"]:
                            if (missed_only and tx["listed"]) or tx["owner"] in drop:
                                continue
                            if q["at_ms"] < (b["time"] - 300) * 1000:
                                deferred += 1
                                continue
                            eligible += 1
                            usd = Decimal(tx["raw"]).scaleb(-6) * Decimal(q["usd"])
                            shown = usd.quantize(Decimal(".01"), rounding=ROUND_HALF_UP)
                            exact += usd >= floor
                            cents += shown >= floor
                            if (usd >= floor) != (shown >= floor):
                                changes.add((tx["signature"], tx["owner"]))
                    x = r.compare(self.events, floor, missed_only=missed_only, exclude=drop)
                    self.assertEqual([exact, cents, deferred, eligible],
                                     [x[k] for k in ("exact", "rounded", "deferred", "eligible")])
                    self.assertEqual({row[2] for row in x["differences"]}, changes)
                    self.assertEqual(x["distinct_owners_affected"], len({key[1] for key in changes}))

    def test_half_cent_and_five_minutes_are_inclusive(self):
        events = [(1, 300000, ("a", "x"), Fraction("9.995"), False),
                  (2, 300001, ("b", "x"), Fraction("9.995"), False),
                  (3, 0, ("c", "x"), Fraction("9.9949999999999999999"), False),
                  (4, 0, ("d", "x"), Fraction(10), False),
                  (5, 100, ("e", "y"), Fraction("9.995"), True)]
        x = r.compare(events, 10)
        self.assertEqual((x["eligible"], x["deferred"], x["rounded"], x["exact"]), (3, 1, 2, 1))
        self.assertEqual(x["differences"], [events[0]])
        self.assertEqual(r.compare(events, 10, missed_only=False, exclude={"x"})["differences"],
                         [events[4]])

    def test_schedule_has_no_replacements(self):
        plan = deepcopy(self.plan)
        plan["slots"][0] += 1
        with self.assertRaises(ValueError):
            r.read_sample(self.data, plan)
        sample = deepcopy(self.data)
        sample["blocks"].pop()
        with self.assertRaises(ValueError):
            r.read_sample(sample, self.plan)

    def test_future_quote_refused(self):
        sample = deepcopy(self.data)
        b = sample["blocks"][0]
        b["reference"]["at_ms"] = b["time"] * 1000 + 1
        with self.assertRaises(ValueError):
            r.read_sample(sample, self.plan)

    def test_earlier_credit_and_duplicate_are_refused(self):
        old = json.loads((r.DATA.parent / "prior.json").read_bytes())
        credit = next(c for b in old["blocks"] for c in b["credits"])
        sample = deepcopy(self.data)
        block = next(b for b in sample["blocks"] if b["credits"])
        block["credits"].append(credit)
        with self.assertRaisesRegex(ValueError, "reused"):
            r.read_sample(sample, self.plan)
        block["credits"][-1] = block["credits"][0]
        with self.assertRaisesRegex(ValueError, "Invalid credit"):
            r.read_sample(sample, self.plan)
