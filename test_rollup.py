"""Independent Decimal implementation of the roll-up, including every prefix."""
from collections import defaultdict
import csv
from decimal import Decimal, ROUND_HALF_UP, localcontext
from fractions import Fraction
from io import StringIO
import json
from unittest import TestCase

import rollup


class RollupTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sample = json.loads(rollup.replication.DATA.read_bytes())
        cls.plan = json.loads(rollup.replication.PLAN.read_bytes())
        cls.data = rollup.groups(cls.sample, cls.plan)

    def test_half_cent_boundaries(self):
        for n, expected in (("0", 0), ("0.00499999999999999999", 0), ("0.005", 1),
                            ("0.015", 2), ("123.995", 12400)):
            self.assertEqual(rollup.cents(Fraction(n)), expected)
        for invalid in (Fraction(-1), 0.005):
            with self.assertRaises(ValueError):
                rollup.cents(invalid)

    def test_validate_reference(self):
        row = (1, "sig", 300000, Fraction(1), "0.995", Fraction("0.995"))
        self.assertEqual(rollup.prefixes([row])[0]["shown"], 100)
        for index, value in ((2, -1), (2, 300001), (4, "1"), (5, Fraction("0.996"))):
            bad = list(row)
            bad[index] = value
            with self.assertRaises(ValueError):
                rollup.prefixes([bad])

    def test_decimal_prefixes(self):
        expected = defaultdict(list)
        with localcontext() as ctx:
            ctx.prec = 80

            def cents(n):
                return int((n * 100).to_integral_value(rounding=ROUND_HALF_UP))

            for block in self.sample["blocks"]:
                price = Decimal(block["reference"]["usd"])
                for c in block["credits"]:
                    usd = Decimal(c["raw"]) * price / 1000000
                    expected[c["owner"]].append((c["signature"], usd))
            self.assertEqual(len(self.data), len(expected))
            for i, owner in enumerate(sorted(expected)):
                group = self.data[i]
                self.assertEqual((group["id"], group["owner"]), (i + 1, owner))
                self.assertEqual(len(group["rows"]), len(expected[owner]))
                acc = Decimal(0)
                displayed = 0
                for actual, (sig, usd) in zip(group["rows"], expected[owner]):
                    acc += usd
                    displayed += cents(usd)
                    self.assertEqual(actual["sig"], sig)
                    self.assertEqual(Decimal(actual["usd"]), usd)
                    self.assertEqual(Decimal(actual["subtotal"]), acc)
                    self.assertEqual(actual["shown"], cents(usd))
                    self.assertEqual(actual["printed"], displayed)
                    self.assertEqual(actual["once"], cents(acc))

    def test_sixteen_zeros(self):
        rows = self.data[356]["rows"]
        self.assertEqual(len(rows), 16)
        self.assertTrue(all(r["shown"] == 0 for r in rows))
        self.assertEqual([r["once"] for r in rows], [0,0,1,1,1,1,2,2,2,2,3,3,3,3,3,4])
        self.assertEqual(rows[-1]["subtotal"], "0.03738903044285775898")

    def test_csv_population(self):
        rows = list(csv.DictReader(StringIO(rollup.export(self.data))))
        self.assertEqual(len(rows), 962)
        self.assertEqual(sum(int(r["credits"]) for r in rows), 2608)
        self.assertEqual(sum(int(r["zero_cent_rows"]) for r in rows), 395)
        gaps = [int(r["once_minus_shown_cents"]) for r in rows]
        self.assertEqual((sum(gaps), sum(map(abs, gaps))), (21, 127))
        self.assertEqual((min(gaps), max(gaps)), (-13, 24))
        self.assertEqual(sum(int(r["sum_shown_cents"]) for r in rows), 30968698)
        self.assertEqual(sum(int(r["once_per_owner_cents"]) for r in rows), 30968719)

    def test_fail_if_sample_or_labels_change(self):
        with self.assertRaises(ValueError):
            rollup.render(self.data[:-1])
        swapped = self.data.copy()
        swapped[356], swapped[715] = swapped[715], swapped[356]
        with self.assertRaises(ValueError):
            rollup.render(swapped)

    def test_offline_artifacts(self):
        demo = rollup.ROOT / "demo"
        self.assertEqual((demo/"rollup.csv").read_bytes(), rollup.export(self.data).encode())
        self.assertEqual((demo/"rollup.html").read_bytes(), rollup.render(self.data).encode())
        self.assertIn('href="rollup.html"', (demo/"index.html").read_text(encoding="utf8"))
