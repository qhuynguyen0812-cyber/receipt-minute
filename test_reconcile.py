"""Offline balance excerpts and the independent mainnet adapter."""
from copy import deepcopy
from decimal import Decimal, localcontext
import json
from unittest import TestCase
from unittest.mock import patch

import reconcile as rc
import ten


class BalanceTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = ten.collect()[1]
        cls.data = json.loads(rc.FILE.read_bytes())

    def test_raw_balances_and_thresholds(self):
        checks = rc.audit(self.data, self.records)
        with localcontext() as ctx:
            ctx.prec = 70
            for item, record, result in zip(self.data, self.records, checks):
                rows = item["accounts"]
                differences = [(Decimal(a["after"]) - Decimal(a["before"])) / 10**6 for a in rows]
                self.assertEqual(sum(differences), 0)
                net = sum(d for a, d in zip(rows, differences) if a["selected"])
                self.assertEqual(net, Decimal(record["tokens"]))
                self.assertEqual(net * Decimal(record["price"]), Decimal(record["usd"]))
                self.assertEqual(-min(differences) * Decimal(record["price"]),
                                 Decimal(result["gross_usd"]))
        self.assertEqual([r["other"] for r in checks], [0]*6 + [45000, 10017, 0])
        self.assertEqual([i for i, r in enumerate(checks, 1) if r["flips"]], [7])

    def test_projection_tampering(self):
        for field, value in [("after", "9583295"), ("index", 4), ("index", -1),
                             ("index", True), ("index", 10), ("before", "00"),
                             ("before", "1e8"), ("after", str(2**64)), ("selected", 0)]:
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                d = deepcopy(self.data)
                d[6]["accounts"][0][field] = value
                rc.audit(d, self.records)

    def test_swaps_and_omissions(self):
        for d in [self.data[:-1], self.data[::-1], self.data[:1]*9]:
            with self.assertRaises(ValueError):
                rc.audit(d, self.records)
        for key, value in [("accounts", self.data[6]["accounts"][:2]),
                           ("signature", "other"), ("listed", True), ("slot", 1)]:
            with self.assertRaises(ValueError):
                rc.reconcile({**self.data[6], key:value}, self.records[6])

    def test_no_trust_in_rounded_amounts(self):
        r = self.records[6]
        for field, value in [("usd", "10.00"), ("price", "1"), ("tokens", "10.045"),
                             ("meets_usd", True)]:
            with self.assertRaises(ValueError):
                rc.reconcile(self.data[6], {**r, field:value})

    def example(self):
        r = self.records[6]
        keys = [{"pubkey": a["owner"]} for a in self.records[:2]]
        def row(i, owner, raw):
            return dict(mint=rc.rm.USDC, programId=rc.TOKEN, accountIndex=i, owner=owner,
                        uiTokenAmount=dict(decimals=6, amount=str(raw)))
        sender = keys[0]["pubkey"]
        before = [row(0, sender, 11000000), row(1, r["owner"], 2000)]
        after = [row(0, sender, 1000000), row(1, r["owner"], 10002000)]
        return dict(slot=r["slot"], blockTime=123, transaction=dict(signatures=[r["sig"]],
                    message=dict(accountKeys=keys)), meta=dict(err=None, preTokenBalances=before,
                    postTokenBalances=after[::-1]))

    def test_read_by_index_when_order_differs(self):
        r = self.records[6]
        item = rc.excerpt(self.example(), r, 123)
        self.assertFalse(item["listed"])
        self.assertEqual(rc.reconcile(item, r)["changes"], [-10000000, 10000000])

    def test_reject_unverifiable_transaction(self):
        for key, value in [("accountIndex", 1), ("accountIndex", -1), ("accountIndex", 2),
                           ("programId", "other"), ("mint", "other"),
                           ("owner", self.records[6]["owner"]),
                           ("uiTokenAmount", dict(decimals=5, amount="11000000"))]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                tx = self.example()
                tx["meta"]["preTokenBalances"][0][key] = value
                rc.excerpt(tx, self.records[6], 123)

    def test_wrong_identity_time_and_outcome(self):
        r = self.records[6]
        tx = self.example()
        for item in [None, {**tx, "slot":1}, {**tx, "blockTime":124},
                     {**tx, "meta":{"err":"failed"}}, {**tx, "transaction":{"signatures":["x"]}}]:
            with self.assertRaises(ValueError):
                rc.excerpt(item, r, 123)
        with self.assertRaises(ValueError):
            rc.excerpt(tx, {**r, "listed":True}, 123)

    def test_wrong_network(self):
        with patch.object(rc.rm, "rpc", return_value="test") as rpc, self.assertRaises(ValueError):
            rc.check_live(self.records)
        rpc.assert_called_once()

    def test_deep_links_in_generated_page(self):
        html = rc.FILE.with_name("index.html").read_text(encoding="utf8")
        for case in range(1, 10):
            self.assertEqual(html.count(f'id="flow-{case}"'), 1)
        self.assertEqual(html.count('class="selected-account"'), 9)
        self.assertIn("10.0419443077125899265", html)
        self.assertIn("10.0143095741636542231978", html)
