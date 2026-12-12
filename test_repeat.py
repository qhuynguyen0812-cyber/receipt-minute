"""Checks for the later observation window and the two sample comparison."""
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

    def test_render_reproducible(self):
        expected = study.DATA.with_name("repeat.html").read_text(encoding="utf8")
        self.assertEqual(expected, repeat.render(self.a, self.b))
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
