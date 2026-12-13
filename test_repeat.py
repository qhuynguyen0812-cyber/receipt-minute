"""Checks for the follow-up windows and three-sample comparison."""
from copy import deepcopy
from decimal import Decimal
import json
import unittest
from unittest.mock import patch

import repeat
import study


class Repeat(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a = json.loads(study.DATA.read_bytes())
        cls.b = json.loads(study.DATA.with_name("second.json").read_bytes())
        cls.pair, cls.windows = repeat.compare(cls.a, cls.b)

    def test_later_population_and_separate_window(self):
        blocks = self.b["blocks"]
        self.assertEqual([b["slot"] for b in blocks], list(range(480640000, 480755001, 5000)))
        self.assertEqual([sum(b[key] for b in blocks) for key in ("transactions", "success", "with_usdc")],
                         [12317, 7630, 894])
        self.assertEqual([w["affected"] for w in self.windows], [22, 24])
        with self.assertRaises(ValueError):
            study.metrics(self.b)

    def test_count_and_dollar_denominators(self):
        for w, expected in zip(self.windows, [(12, 134, "13.33%", "99.62%", "8.96%"),
                                               (20, 275, "13.70%", "99.66%", "7.27%")]):
            data = w["stats"]["dollar"]
            self.assertEqual(tuple(data[k] for k in ("count", "population", "count_share",
                                                      "value_share", "incidence")), expected)

    def test_same_pair_excluded_twice(self):
        self.assertEqual([w["stats"]["omit"]["population"] for w in self.windows], [337, 584])
        for w, expected in zip(self.windows, [(49, "99.71%"), (70, "99.70%")]):
            counts = w["stats"]["omit"]
            self.assertEqual((counts["count"], counts["value_share"]), expected)
            for row in w["records"]:
                self.assertEqual("omit" in row["views"], row["owner"] not in self.pair)

    def test_evidence_matches_every_filter(self):
        for win, sample in zip(self.windows, [self.a, self.b]):
            ledger = {(c["signature"], c["owner"]): (int(c["raw"]), b["reference"]["usd"])
                      for b in sample["blocks"] for c in b["credits"] if not c["listed"]}
            self.assertEqual(len(ledger), len(win["records"]))
            for item in win["records"]:
                raw, price = ledger.pop((item["sig"], item["owner"]))
                self.assertEqual(Decimal(item["value"]), Decimal(raw) * Decimal(price) / 1000000)
            self.assertFalse(ledger)
            for key, stats in win["stats"].items():
                selected = [Decimal(row["value"]) for row in win["records"] if key in row["views"]]
                self.assertEqual(len(selected), stats["count"])
                self.assertEqual(f"{sum(selected):,.2f}", stats["dollars"])

    def test_second_window_must_be_distinct(self):
        altered = deepcopy(self.b)
        altered["blocks"][0]["credits"][0]["signature"] = self.a["blocks"][0]["credits"][0]["signature"]
        with self.assertRaisesRegex(ValueError, "Repeated transaction"):
            repeat.compare(self.a, altered)
        with self.assertRaisesRegex(ValueError, "Overlapping"):
            repeat.compare(self.a, self.b | {"blocks": [self.b["blocks"][0] | {"time": self.a["blocks"][-1]["time"],
                "reference": self.a["blocks"][-1]["reference"]}] + self.b["blocks"][1:]})

    def test_provenance(self):
        for key in ("network", "commitment", "mint", "coin"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                repeat.compare(self.a, self.b | {key: "other"})
        with self.assertRaisesRegex(ValueError, "Unexpected source"):
            repeat.compare(self.a, self.b | {"sources": {"chart": "https://example.org/"}})

    def test_prior_day(self):
        prior = repeat.sample_windows()[-1]
        blocks = prior["blocks"]
        self.assertEqual([b["slot"] for b in blocks], list(range(480070000, 480185001, 5000)))
        self.assertEqual([sum(b[key] for b in blocks) for key in ("transactions", "success", "with_usdc")],
                         [8424, 5948, 532])
        pair, windows = repeat.compare(self.a, self.b, prior)
        self.assertEqual(self.pair, pair)
        w = windows[2]
        self.assertEqual((w["date"], w["max_age"], w["affected"]), ("2026-12-11", 3500, 23))
        for name, expected in (("all", (99, 489, "100.00%")), ("dollar", (16, 241, "99.75%")),
                               ("hundred", (4, 70, "91.79%")), ("omit", (46, 433, "99.77%"))):
            v = w["stats"][name]
            self.assertEqual((v["count"], v["population"], v["value_share"]), expected)
            self.assertEqual(sum(name in e["views"] for e in w["records"]), v["count"])

    def test_prior_signatures_cannot_recur(self):
        for other in [self.a, self.b]:
            prior = repeat.sample_windows()[-1]
            prior["blocks"][0]["credits"][0]["signature"] = other["blocks"][0]["credits"][0]["signature"]
            with self.assertRaisesRegex(ValueError, "Repeated transaction"):
                repeat.compare(self.a, self.b, prior)

    def test_parity_filter_changes_only_listed_cases_in_samples(self):
        windows = repeat.compare(*repeat.sample_windows())[1]
        changes = [e for w in windows for e in w["boundary"]]
        self.assertEqual(sorted(e["cutoff"] for e in changes), [1, 1, 100, 100, 100])
        for e in changes:
            self.assertTrue(e["listed"])
            self.assertEqual(Decimal(e["amount"]), e["cutoff"])
            self.assertLess(Decimal(e["usd"]), e["cutoff"])
            self.assertEqual(Decimal(e["price"]) * Decimal(e["amount"]), Decimal(e["usd"]))

    def test_sensitivity_removes_largest_from_both_sums(self):
        windows = repeat.compare(*repeat.sample_windows())[1]
        self.assertEqual([w["residual"] for w in windows], ["99.50%", "99.54%", "99.14%"])
        for win in windows:
            values = [Decimal(e["value"]) for e in win["records"]]
            values.remove(max(values))
            self.assertEqual(win["residual"], repeat.ratio(sum(v for v in values if v >= 1), sum(values)))

    def test_pooled_queue_reconciles_to_raw_ledger(self):
        samples = repeat.sample_windows()
        pair, windows = repeat.compare(*samples)
        totals = repeat.queue_totals(windows)
        rows = [(c["owner"], Decimal(c["raw"]) * Decimal(b["reference"]["usd"]) / 10**6)
                for sample in samples for b in sample["blocks"] for c in b["credits"] if not c["listed"]]
        for key, stats in totals.items():
            keep = [v for owner, v in rows if (owner not in pair if key == "omit" else
                    v >= {"dollar": 1, "hundred": 100, "all": 0}[key])]
            gross = sum(v for _, v in rows)
            self.assertEqual(stats, dict(count=len(keep), size=len(rows),
                             share=f"{100 * sum(keep) / gross:.2f}%", outside=f"${gross - sum(keep):,.2f}"))
        self.assertIn("30 more entries worth $740.54", repeat.render(*samples))
        self.assertEqual([t["outside"] for t in totals.values()], ["$34.27", "$0.00", "$774.81", "$29.33"])

    def test_pool_uses_exact_values_before_rounding(self):
        sample = {"records": [{"value": "0.0049", "views": ["all"]},
                              {"value": "100", "views": ["all", "hundred", "dollar"]}]}
        stats = repeat.queue_totals([sample] * 3)
        self.assertEqual(stats["dollar"]["outside"], "$0.01")
        self.assertEqual(stats["all"]["share"], "100.00%")

    def test_home_page_denominators(self):
        windows = repeat.compare(*repeat.sample_windows())[1]
        home = study.DATA.with_name("index.html").read_text(encoding="utf8")
        self.assertIn(repeat.finding(windows), home)
        self.assertIn("335 of 1,536", home)
        self.assertIn("48 worth at least $1", home)
        for w in windows:
            self.assertIn(w["stats"]["dollar"]["value_share"], home)

    def test_case_is_the_largest_omission_removed_at_100(self):
        windows = repeat.compare(*repeat.sample_windows())[1]
        tx = json.loads(study.DATA.with_name("case.json").read_bytes())
        row, win, account = repeat.case_file(windows, tx)
        skipped = [r for w in windows for r in w["records"]
                   if "dollar" in r["views"] and "hundred" not in r["views"]]
        self.assertEqual(len(skipped), 30)
        self.assertEqual(row, max(skipped, key=lambda r: Decimal(r["value"])))
        self.assertEqual((win["date"], row["time"], row["priced"]), ("2026-12-12", "17:31:11", "17:30:00"))
        self.assertEqual((account["index"], account["before_raw"], account["after_raw"]),
                         (2, 24512755, 122552755))
        self.assertEqual(Decimal(row["value"]), Decimal("98.04") * Decimal("0.9998553860617024"))
        self.assertIn("$98.03", repeat.case_panel(windows))

    def test_case_rejects_inconsistent_receipts(self):
        windows = repeat.compare(*repeat.sample_windows())[1]
        tx = json.loads(study.DATA.with_name("case.json").read_bytes())
        for path, value in [
            (("slot",), tx["slot"] + 1),
            (("blockTime",), tx["blockTime"] + 1),
            (("transaction", "signatures", 0), "unrelated"),
            (("transaction", "message", "accountKeys", 0, "pubkey"), tx["meta"]["postTokenBalances"][1]["owner"]),
            (("meta", "postTokenBalances", 1, "uiTokenAmount", "amount"), "122552756"),
            (("meta", "preTokenBalances", 1, "uiTokenAmount", "decimals"), 5),
            (("meta", "postTokenBalances", 1, "owner"), tx["meta"]["preTokenBalances"][0]["owner"]),
            (("meta", "err"), "failed"),
        ]:
            with self.subTest(path=path), self.assertRaises(ValueError):
                edited = deepcopy(tx)
                cursor = edited
                for key in path[:-1]:
                    cursor = cursor[key]
                cursor[path[-1]] = value
                repeat.case_file(windows, edited)

    def test_study_precedes_separate_receipt_navigation(self):
        home = study.DATA.with_name("index.html").read_text(encoding="utf8")
        self.assertLess(home.index('id="case"'), home.index('id="receipts"'))
        self.assertLess(home.index('id="receipts"'), home.index('<nav'))
        for name in ("jup-flat", "usdc-credit", "missing-reference"):
            page = study.DATA.with_name(name + ".html").read_text(encoding="utf8")
            self.assertIn('href="index.html#receipts"', page)
            self.assertIn('href="index.html"', page)
            self.assertNotIn('id="case"', page)

    def test_headline_cannot_silently_drift(self):
        a, b, prior = repeat.sample_windows()
        for block in prior["blocks"]:
            for entry in block["credits"]:
                entry["raw"] = "1200000"
        with self.assertRaisesRegex(ValueError, "headline"):
            repeat.render(a, b, prior)

    def test_shared_views_match_pooled_results(self):
        page = repeat.render(*repeat.sample_windows())
        self.assertEqual(page.count('<input type="radio" name="view"'), len(repeat.VIEWS))
        for key in repeat.VIEWS:
            self.assertEqual(page.count(f'value="{key}"'), 1)
            self.assertEqual(page.count(f'data-queue="{key}"'), 1)
        self.assertIn("11–12 Dec 2026 · 72 blocks", page)

    def test_render_reproducible(self):
        expected = study.DATA.with_name("repeat.html").read_text(encoding="utf8")
        self.assertEqual(expected, repeat.render(*repeat.sample_windows()))
        self.assertNotIn("{{", expected)
        for name in ("index.html", "study.html"):
            self.assertIn('href="repeat.html"', study.DATA.with_name(name).read_text(encoding="utf8"))

    @patch("study.sleep")
    @patch("study.rm.read_url", side_effect=AssertionError("Unexpected market query"))
    @patch("study.rm.rpc", side_effect=[study.GENESIS, {}, study.GENESIS, {}])
    def test_block_only_never_queries_prices_or_ignores_mismatch(self, rpc, read, sleep):
        block = self.b["blocks"][0]
        expected = {k: v for k, v in block.items() if k != "reference"}
        with patch("study.summarize", side_effect=[expected, expected | {"success": -1}]):
            study.verify({"blocks": [block]}, blocks_only=True)
            with self.assertRaisesRegex(ValueError, "Solana block"):
                study.verify({"blocks": [block]}, blocks_only=True)
        read.assert_not_called()
        sleep.assert_called_once()

    def test_strict_replay_rejects_market_revisions(self):
        b = self.b["blocks"][0]
        mapping = {"id": "usd-coin", "platforms": {"solana": study.rm.USDC}}
        revised = {"prices": [[b["reference"]["at_ms"], "1.5"]]}
        with (patch("study.rm.rpc", side_effect=[study.GENESIS, {}]),
              patch("study.rm.read_url", side_effect=[(mapping, ""), (revised, "")]),
              patch("study.summarize", return_value={k: v for k, v in b.items() if k != "reference"}),
              self.assertRaisesRegex(ValueError, "CoinGecko")):
            study.verify({"blocks": [b]})


if __name__ == "__main__":
    unittest.main()
