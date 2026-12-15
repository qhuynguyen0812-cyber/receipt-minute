"""Check the cutoff, export and chart against the observed amounts."""
import csv
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP, localcontext
from io import StringIO
from pathlib import Path
from unittest import TestCase
from xml.etree import ElementTree as ET

import margin
import ten

DEMO = Path(__file__).resolve().parent / "demo"


class MarginTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = ten.collect()[1]

    def test_equality_and_one_unit(self):
        self.assertEqual(margin.boundary("10", "1"), (0, 10000000))
        self.assertEqual(margin.boundary("9.999999", "1"), (-1, 10000000))
        self.assertEqual(margin.boundary("10.000001", "1"), (1, 10000000))
        self.assertEqual(margin.boundary("10", "0.999999999999999999"), (-1, 10000001))
        self.assertEqual(margin.boundary("9", "1.25"), (1000000, 8000000))

    def test_impossible_token_units(self):
        for amount, price in (("0.0000001", "1"), ("-1", "1"), ("1", "0"), ("1", "-1")):
            with self.assertRaises(ValueError):
                margin.boundary(amount, price)

    def test_independent_decimal_replay_of_every_boundary(self):
        with localcontext() as ctx:
            ctx.prec = 80
            for r in self.rows:
                price = Decimal(r["price"])
                delta, cutoff = margin.boundary(r["tokens"], r["price"])
                expected = (10**7 / price).to_integral_value(rounding=ROUND_CEILING)
                self.assertEqual(cutoff, expected)
                self.assertEqual(delta, Decimal(r["tokens"]) * 10**6 - expected)
                self.assertEqual(delta >= 0, r["meets_usd"])
                for n in [cutoff - 1, cutoff]:
                    value = price * n / 10**6
                    self.assertEqual(value >= 10, n == cutoff)
                    self.assertEqual(value.quantize(Decimal(".01"), rounding=ROUND_HALF_UP), 10)
                    self.assertIn("$" + format(value, "f"), margin.explanation(r))

    def test_export_matches_source(self):
        saved = (DEMO / "nine.csv").read_text(encoding="utf8")
        self.assertEqual(saved, margin.export(self.rows))
        data = list(csv.DictReader(StringIO(saved)))
        self.assertEqual(len(data), 9)
        for i, (row, r) in enumerate(zip(data, self.rows), 1):
            self.assertEqual(row["credit"], str(i))
            self.assertEqual(row["solana_slot"], str(r["slot"]))
            self.assertEqual(row["price_age_seconds"], str(r["age"]))
            self.assertEqual(row["coingecko_usd_per_usdc"], r["price"])
            self.assertEqual(row["exact_usd"], r["usd"])
            self.assertEqual(int(row["meets_10_usd"]), r["meets_usd"])
            self.assertEqual(row["evidence"], f"{margin.PUBLIC}#case-{i}")
            self.assertTrue(row["solana_explorer"].endswith("/" + r["sig"]))
            self.assertEqual(int(row["usdc_base_units"]), int(row["cutoff_base_units"]) +
                             int(row["margin_base_units"]))
            self.assertEqual(int(row["usdc_base_units"]), Decimal(r["tokens"]) * 10**6)

    def test_chart_labels_and_lengths(self):
        source = (DEMO / "nine.svg").read_text("utf8")
        self.assertEqual(source, margin.chart(self.rows))
        bars = ET.fromstring(source).findall(".//{*}g[@transform]")
        self.assertEqual(len(bars), 9)
        for bar, record in zip(bars, self.rows):
            self.assertNotIn(record["owner"], source)
            self.assertNotIn(record["sig"], source)
            delta = margin.boundary(record["tokens"], record["price"])[0]
            self.assertEqual(bar[-1].text, ("−" if delta < 0 else "+") + margin.units(delta))
            width = Decimal(bar[1].get("width"))
            self.assertEqual(width, abs(delta)*Decimal(".066"))
            self.assertEqual(Decimal(bar[1].get("x")) + (width if delta < 0 else 0), 739)

    def test_a_changed_sample_requires_review(self):
        for new in (self.rows[1:], list(reversed(self.rows))):
            with self.assertRaises(ValueError):
                margin.chart(new)
