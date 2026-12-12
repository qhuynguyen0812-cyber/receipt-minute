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


    def test_sample_omissions_survive_removing_one_block(self):
        groups, rows = study.metrics(self.data)
        blocks = html.spread(self.data["blocks"], rows)
        self.assertEqual(sum(bool(b["lost"]) for b in blocks), 22)
        rates = [b["without"] for b in blocks]
        self.assertEqual((f"{min(rates):.2f}", f"{max(rates):.2f}"), ("22.95", "24.65"))
        self.assertEqual(max(b["example"][1] for b in blocks if b["example"]), next(r[1] for r in rows if not r[2]))

    def test_bar_counts_match_every_filter(self):
        groups, rows = study.metrics(self.data)
        views = study.selections(rows)
        groups["par"], at_par = html.at_par(self.data)
        views["par"] = study.selections(at_par)["hundred"]
        for key, subset in views.items():
            with self.subTest(key=key):
                blocks = html.spread(self.data["blocks"], subset)
                self.assertEqual(sum(b["n"] for b in blocks), groups[key]["n"])
                self.assertEqual(sum(b["lost"] for b in blocks), groups[key]["missing"])
                for b in blocks:
                    found = [row for row in subset if row[-1]["slot"] == b["slot"] and not row[2]]
                    self.assertEqual(len(found), b["lost"])
                    self.assertEqual(max(found, key=lambda row: row[0], default=None), b["example"])

    def test_empty_cutoff_has_no_rate_or_example(self):
        for b in html.spread(self.data["blocks"], []):
            self.assertIsNone(b["example"])
            self.assertIsNone(b["without"])

    def test_home_page_matches_both_populations(self):
        groups, _ = study.metrics(self.data)
        home = study.DATA.with_name("index.html").read_text(encoding="utf8")
        for k in ("all", "dollar"):
            self.assertIn(f"{groups[k]['missing']} of {groups[k]['n']}", home)
        self.assertIn('href="study.html"', home)

    def records(self):
        groups, rows = study.metrics(self.data)
        groups["par"], par_rows = html.at_par(self.data)
        views = study.selections(rows)
        views["par"] = study.selections(par_rows)["hundred"]
        return groups, rows, html.evidence(self.data["blocks"], rows, views)

    def test_detail_ledger_preserves_every_credit_and_identifier(self):
        groups, rows, records = self.records()
        pairs = [(c["signature"], c["owner"]) for b in records.values() for c in b["credits"]]
        self.assertCountEqual(pairs, [r[3] for r in rows])
        for slot, block in records.items():
            expected = [row for row in rows if str(row[-1]["slot"]) == slot]
            self.assertEqual(len(expected), len(block["credits"]))
            for row, entry in zip(expected, block["credits"]):
                self.assertEqual(entry["usdc"], f"{row[1]:,.6f}")
                self.assertEqual(entry["listed"], row[2])

    def test_detail_counts_match_aggregates_without_double_counting(self):
        groups, _, records = self.records()
        for key, group in groups.items():
            kept = [c for b in records.values() for c in b["credits"] if key in c["views"]]
            self.assertEqual(len(kept), group["n"])
            self.assertEqual(sum(not c["listed"] for c in kept), group["missing"])

    def test_visible_cutoff_explains_exactly_one_difference(self):
        _, _, records = self.records()
        crossed = [(k, c) for k, b in records.items() for c in b["credits"]
                   if ("par" in c["views"]) != ("hundred" in c["views"])]
        self.assertEqual(len(crossed), 1)
        slot, credit = crossed[0]
        self.assertEqual((slot, credit["usdc"], credit["usd"]), ("480580000", "100.000000", "99.988862"))
        self.assertNotIn("hundred", credit["views"])
        self.assertIn("par", credit["views"])

    def test_html_matches_evidence(self):
        self.assertEqual(study.DATA.with_name("study.html").read_text(encoding="utf8"),
                         html.render(self.data) + "\n")


if __name__ == "__main__":
    unittest.main()
