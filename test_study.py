from copy import deepcopy
import json
import unittest
import build_study as html
import study as study
from test_receipts import token


class Prices(unittest.TestCase):
    def test_latest_prior_including_exact_millisecond(self):
        rows = [(9000, "9"), (10001, "42"), (10000, "1.008")]
        self.assertEqual(study.observation(rows, 10), {"at_ms": 10000, "usd": "1.008"})

    def test_no_lookahead_stale_or_conflicting_prices(self):
        for prices in [[(5000001, "1")], [(499999, "1")], [(5000000, "0")],
                       [(5000000, "NaN")], [(5000000, "1"), (5000000, "2")]]:
            with self.subTest(prices=prices), self.assertRaises(ValueError):
                study.observation(prices, 5000)


class Credits(unittest.TestCase):
    def setUp(self):
        self.owner = "1" * 32
        self.tx = {
            "transaction": {"signatures": ["1" * 64],
                            "accountKeys": [{"pubkey": str(i), "signer": i == 0} for i in range(3)]},
            "meta": {"err": None, "fee": 5000,
                     "preTokenBalances": [token(self.owner, 50)],
                     "postTokenBalances": [token(self.owner, 30), token(self.owner, 21, 2)]}
        }

    def test_owner_absent_and_two_accounts_netted_first(self):
        present, credits = study.usdc_changes(self.tx)
        self.assertTrue(present)
        self.assertEqual(len(credits), 1)
        self.assertEqual(credits[0]["raw"], "1")
        self.assertFalse(credits[0]["listed"])
        self.tx["transaction"]["accountKeys"][0]["pubkey"] = self.owner
        self.assertTrue(study.usdc_changes(self.tx)[1][0]["listed"])

    def test_zero_after_aggregating_is_excluded(self):
        self.tx["meta"]["preTokenBalances"][0] = token(self.owner, 51)
        self.assertEqual(study.usdc_changes(self.tx), (True, []))

    def test_bad_metadata_is_not_a_zero_balance(self):
        for field, val in [("accountIndex", -1), ("accountIndex", 3), ("owner", ""), ("programId", "other")]:
            bad = deepcopy(self.tx)
            bad["meta"]["preTokenBalances"][0][field] = val
            with self.subTest(key=field), self.assertRaises(ValueError):
                study.usdc_changes(bad)

    def test_ignore_failed_and_reject_duplicate_signatures(self):
        block = {"blockhash": "sample", "blockTime": 10, "transactions": [self.tx]}
        self.tx["meta"]["err"] = {"InstructionError": "fixture"}
        self.assertEqual(study.summarize(1, block)["credits"], [])
        block["transactions"].append(self.tx)
        with self.assertRaises(ValueError):
            study.summarize(1, block)


class PublishedSample(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(study.DATA.read_bytes())

    def test_population_and_sample_window(self):
        blocks = self.data["blocks"]
        self.assertEqual([sum(b[k] for b in blocks) for k in ("transactions", "success", "with_usdc")],
                         [7046, 5173, 548])
        groups, rows = study.metrics(self.data)
        self.assertEqual(len({r[3][1] for r in rows}), 198)
        self.assertEqual(len({r[3][1] for r in rows if not r[2]}), 37)
        self.assertEqual(groups["all"], dict(n=380, missing=90, count_pct="23.7%",
                         value="24,716.77", absent="2,554.98", value_pct="10.3%"))
        self.assertEqual(groups["trim"]["value_pct"], "22.2%")
        self.assertEqual(groups["dollar"]["missing"], 12)

    def test_cutoff_before_rounding_and_real_example(self):
        groups, rows = study.metrics(self.data)
        self.assertEqual(groups["hundred"]["n"], 24)
        self.assertEqual(html.at_par(self.data)[0]["n"], 25)
        changes = [x for x in rows if (x[0] >= 100) != (x[1] >= 100)]
        self.assertEqual(len(changes), 1)
        self.assertEqual(changes[0][4]["slot"], 480580000)
        self.assertEqual(str(changes[0][1]), "100.000000")
        self.assertEqual(f"{changes[0][0]:.4f}", "99.9889")
        largest = next(x for x in rows if not x[2])
        self.assertEqual((largest[4]["slot"], str(largest[1])), (480585000, "599.445661"))

    def test_incomplete_or_repeated_sample(self):
        b = self.data["blocks"][0]
        b["credits"].append(b["credits"][0])
        with self.assertRaises(ValueError):
            study.metrics(self.data)
        self.data["blocks"].pop(0)
        with self.assertRaises(ValueError):
            study.metrics(self.data)

    def test_html_matches_evidence(self):
        self.assertEqual(study.DATA.with_name("study.html").read_text(encoding="utf8"),
                         html.render(self.data) + "\n")


if __name__ == "__main__":
    unittest.main()
