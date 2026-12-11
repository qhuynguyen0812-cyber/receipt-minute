from copy import deepcopy
from decimal import Decimal
import unittest
from unittest.mock import patch

import receipt_minute as rm


def token(owner, raw, index=1, mint=rm.USDC):
    return {"owner": owner, "accountIndex": index, "mint": mint,
            "programId": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
            "uiTokenAmount": {"amount": str(raw), "decimals": 6}}


def tx(before, after):
    return {"slot": 9, "blockTime": 120,
            "transaction": {"signatures": ["sig"], "message": {"accountKeys": [
                {"pubkey": "payer", "signer": True}, {"pubkey": "ata1", "signer": False},
                {"pubkey": "ata2", "signer": False}]}},
            "meta": {"err": None, "fee": 5000, "preBalances": [8000, 0, 0], "postBalances": [3000, 0, 0],
                     "preTokenBalances": before, "postTokenBalances": after}}


class Ownership(unittest.TestCase):
    def test_multiple_accounts_created_closed_and_unrelated_mint(self):
        t = tx([token("alice", 90), token("bob", 40, 2, rm.USDT)], [token("alice", 75, 2)])
        r = rm.flow(t, "sig", "alice", rm.USDC)
        self.assertEqual((r["delta_raw"], r["delta"], len(r["accounts"])), ("-15", "-0.000015", 2))
        self.assertFalse(r["owner_in_account_keys"])
        self.assertFalse(r["owner_signed"])

    def test_changed_authority_and_native_fee_payer(self):
        t = tx([token("old", 100)], [token("new", 100)])
        self.assertEqual(rm.flow(t, "sig", "old", rm.USDC)["delta_raw"], "-100")
        self.assertEqual(rm.flow(t, "sig", "new", rm.USDC)["delta_raw"], "100")
        self.assertEqual(rm.flow(t, "sig", "payer", "SOL")["delta_raw"], "-5000")

    def test_fail_closed_if_metadata_incomplete_or_ambiguous(self):
        for before in (None, [token("", 8)], [token("alice", 8), token("alice", 8)]):
            with self.subTest(before=before), self.assertRaises(ValueError):
                rm.flow(tx(before, [token("alice", 8)]), "sig", "alice", rm.USDC)


class MarketData(unittest.TestCase):
    pool = "Czfq3xZZDmsdGdUyrNLtRhGc47cXcZtLG4crryfu44zE"

    def test_missing_http_reference_retains_source_and_separate_candle(self):
        from build_demo import pricing_block
        status = {"value": [{"confirmationStatus": "finalized", "slot": 9, "err": None}]}
        transfer = tx([token("alice", 0)], [token("alice", 1_000_000)])
        response = rm.requests.Response()
        response.status_code = 404
        response.url = rm.CG + "/coins/solana/contract/" + rm.USDC
        error = rm.requests.HTTPError(response=response)
        candle = {"low": "2", "high": "3", "name": "Test pool", "volume_usd": "10",
                  "source": rm.GT + "/test"}
        with patch.object(rm, "rpc", side_effect=[status, transfer]), \
             patch.object(rm, "reference_quote", side_effect=error), \
             patch.object(rm, "pool_candle", return_value=candle):
            report = rm.report(None, "sig", "alice", rm.USDC, None)
        pricing = report["pricing"]
        self.assertEqual(pricing["reference"], {"unavailable": "Source returned HTTP 404", "source": response.url})
        self.assertEqual((pricing["candle"]["net_usd_low"], pricing["candle"]["net_usd_high"]), ("2.000000", "3.000000"))
        html = pricing_block(pricing, Decimal("1"))
        self.assertIn(response.url, html)
        self.assertIn("This pool range alone", html)
        missing = pricing_block({"reference": pricing["reference"], "candle": {"unavailable": "No trades"}}, Decimal("1"))
        self.assertNotIn("range includes trades", missing)

    def test_quote_asset_is_base_of_returned_series(self):
        pair = {"data": {"attributes": {"address": self.pool, "name": "SOL / USDC"},
                         "relationships": {side + "_token": {"data": {"id": "solana_" + mint}}
                                           for side, mint in (("base", rm.WSOL), ("quote", rm.USDC))}}}
        series = {"meta": {"base": {"address": rm.USDC}, "quote": {"address": rm.WSOL}},
                  "data": {"attributes": {"ohlcv_list": [[120, 1, 2, 1, 1, 6]]}}}
        with patch.object(rm, "read_url", side_effect=[(pair, "p"), (series, "s")]) as fetch:
            r = rm.pool_candle(None, rm.USDC, 161, self.pool)
            self.assertEqual((r["low"], r["side"]), ("1", "quote"))
            self.assertEqual(fetch.call_args.args[2]["token"], rm.USDC)
        for field, bad in [("minute", 180), ("counter", rm.USDT), ("orientation", rm.WSOL), ("zero_volume", 0)]:
            broken = deepcopy(series)
            if field == "minute":
                broken["data"]["attributes"]["ohlcv_list"][0][0] = bad
            elif field == "zero_volume":
                broken["data"]["attributes"]["ohlcv_list"][0][5] = bad
            else:
                broken["meta"]["quote" if field == "counter" else "base"]["address"] = bad
            with self.subTest(field=field), patch.object(rm, "read_url", side_effect=[(pair, "p"), (broken, "s")]), self.assertRaises(ValueError):
                rm.pool_candle(None, rm.USDC, 161, self.pool)

    def test_reference_excludes_future_and_stale_prices(self):
        at = 10000
        with patch.object(rm, "read_url", return_value=({"prices": [[at*1000+1, 99], [at*1000-1, 2]]}, "s")):
            self.assertEqual(rm.reference_quote(None, rm.WSOL, at)["price"], "2")
        with patch.object(rm, "read_url", return_value=({"prices": [[0, 1]]}, "s")), self.assertRaises(ValueError):
            rm.reference_quote(None, rm.WSOL, at)

    def test_finality_and_missing_price(self):
        status = {"value": [{"confirmationStatus": "finalized", "slot": 9, "err": None}]}
        t = tx([token("alice", 3000000)], [token("alice", 1000000)])
        with patch.object(rm, "rpc", side_effect=[status, t]), patch.object(rm, "reference_quote", side_effect=ValueError("unlisted")), patch.object(rm, "pool_candle", return_value={"low": "2", "high": "3"}):
            r = rm.report(None, "sig", "alice", rm.USDC, None)
            self.assertEqual(r["pricing"]["reference"], {"unavailable": "unlisted"})
            c = r["pricing"]["candle"]
            self.assertEqual([Decimal(c[k]) for k in ("net_usd_low", "net_usd_high")], [-6, -4])
        status["value"][0]["confirmationStatus"] = "confirmed"
        with patch.object(rm, "rpc", return_value=status), self.assertRaises(ValueError):
            rm.report(None, "sig", "alice", rm.USDC, None)


if __name__ == "__main__":
    unittest.main()
