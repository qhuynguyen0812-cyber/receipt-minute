"""Independent checks of the nine $10.00 displays and their evidence."""
from decimal import Decimal, ROUND_HALF_UP, localcontext
from fractions import Fraction
import json
from unittest import TestCase
from unittest.mock import patch

import replication
import ten


class TenTests(TestCase):
    def test_rounding_interval_is_half_open(self):
        for value, expected in [("9.994999999999999999", False), ("9.995", True),
                                ("10", True), ("10.004999999999999999", True),
                                ("10.005", False)]:
            self.assertEqual(ten.displayed_ten(Fraction(value)), expected)

    def test_independent_decimal_replay(self):
        total, found = ten.collect()
        records = json.loads(replication.DATA.read_bytes())
        expected = []
        count = 0
        with localcontext() as ctx:
            ctx.prec = 80
            for block in records["blocks"]:
                price = Decimal(block["reference"]["usd"])
                age = 1000 * block["time"] - block["reference"]["at_ms"]
                if not 0 <= age <= 300000:
                    continue
                for credit in block["credits"]:
                    count += 1
                    amount = Decimal(credit["raw"]) / 10**6
                    value = amount * price
                    if value.quantize(Decimal(".01"), rounding=ROUND_HALF_UP) == 10:
                        expected.append((block["slot"], credit["signature"], credit["owner"],
                                         credit["listed"], age, price, amount, value,
                                         value >= 10, amount >= 10))
        self.assertEqual(count, total)
        self.assertEqual(total, 2608)
        self.assertEqual(len(expected), 9)
        self.assertEqual(expected, [(r["slot"], r["sig"], r["owner"], r["listed"],
                                     1000*r["age"], Decimal(r["price"]), Decimal(r["tokens"]),
                                     Decimal(r["usd"]), r["meets_usd"], r["meets_usdc"]) for r in found])
        self.assertEqual([r["slot"] for r in found if r["meets_usd"]], [481220000])
        self.assertEqual([r["slot"] for r in found if not r["listed"]], [481198000, 481209000])

    def test_stale_prices_must_not_enter_the_display_group(self):
        rows = replication.read_sample(json.loads(replication.DATA.read_bytes()),
                                       json.loads(replication.PLAN.read_bytes()))
        example = next(r for r in rows if ten.displayed_ten(r[3]))
        with patch.object(replication, "read_sample", return_value=[
                (example[0], age, *example[2:]) for age in (300000, 300001)]):
            count, results = ten.collect()
        self.assertEqual((count, len(results), results[0]["age"]), (1, 1, 300))

    def test_changed_population_stops_the_headline(self):
        _, records = ten.collect()
        with patch.object(ten, "collect", return_value=(2607, records)):
            with self.assertRaises(ValueError):
                ten.render()

    def test_offline_demo_matches_evidence(self):
        home = replication.DATA.with_name("index.html").read_text(encoding="utf8")
        self.assertIn(ten.render(), home)
        self.assertEqual(home.count("<h1"), 1)
        self.assertEqual(home.count('name="credit"'), 9)
        for i, entry in enumerate(ten.collect()[1], 1):
            self.assertIn(f'#credit-{i}:checked ~ .proof #trace-{i}', home)
            self.assertIn(f'id="trace-{i}"', home)
            self.assertIn("https://explorer.solana.com/tx/" + entry["sig"], home)
            self.assertIn("$" + entry["usd"], home)
