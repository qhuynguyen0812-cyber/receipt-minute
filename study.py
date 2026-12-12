"""Reproduce the USDC samples. Only the explicit verification modes access the network."""
import argparse
from decimal import Decimal
import json
from pathlib import Path
from time import sleep
import requests
import receipt_minute as rm

ROOT = Path(__file__).resolve().parent
SLOTS = range(480475000, 480590001, 5000)
LATER_SLOTS = range(480640000, 480755001, 5000)
PRIOR_SLOTS = range(480070000, 480185001, 5000)
GENESIS = "5eykt4UsFv8P8NJdTREpY1vzqKqZKvdpKuc147dw2N9d"
OPTIONS = {"transactionDetails": "accounts", "maxSupportedTransactionVersion": 1,
           "commitment": "finalized", "rewards": False, "encoding": "jsonParsed"}
DATA = ROOT / "demo" / "sample.json"


def usdc_changes(tx):
    meta = tx["meta"]
    if not meta or meta["err"] is not None:
        raise ValueError("Only successful transactions can be analyzed")
    signature = rm.address(tx["transaction"]["signatures"][0], 64)
    owners = set()
    keys = tx["transaction"]["accountKeys"]
    for field in ("preTokenBalances", "postTokenBalances"):
        seen = set()
        for item in meta[field]:
            if item["mint"] != rm.USDC:
                continue
            i = item["accountIndex"]
            if i in seen or not 0 <= i < len(keys):
                raise ValueError("Invalid account index")
            seen.add(i)
            ui = item["uiTokenAmount"]
            if (ui["decimals"] != 6 or not ui["amount"].isascii() or not ui["amount"].isdigit()
                    or item["programId"] != "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"):
                raise ValueError("Unexpected USDC metadata")
            owners.add(rm.address(item["owner"], 32))
    parsed = {"meta": meta, "transaction": {"signatures": [signature], "message": {"accountKeys": keys}}}
    credits = []
    for owner in sorted(owners):
        change = rm.flow(parsed, signature, owner, rm.USDC)
        if int(change["delta_raw"]) > 0:
            credits.append({"signature": signature, "owner": owner, "raw": change["delta_raw"],
                            "listed": change["owner_in_account_keys"]})
    return bool(owners), credits


def summarize(slot, block):
    stats = {"slot": slot, "blockhash": block["blockhash"], "time": block["blockTime"],
             "transactions": len(block["transactions"]), "success": 0, "with_usdc": 0, "credits": []}
    seen = set()
    for tx in block["transactions"]:
        sig = tx["transaction"]["signatures"][0]
        if sig in seen or tx["meta"] is None:
            raise ValueError("Duplicate transaction or missing status")
        seen.add(sig)
        if tx["meta"]["err"] is not None:
            continue
        stats["success"] += 1
        has_usdc, found = usdc_changes(tx)
        stats["with_usdc"] += int(has_usdc)
        stats["credits"].extend(found)
    return stats


def observation(prices, at):
    before = [(t, Decimal(p)) for t, p in prices if t <= 1000 * at]
    if not before:
        raise ValueError("No earlier price")
    stamp = max(t for t, _ in before)
    values = {p for t, p in before if t == stamp}
    if len(values) != 1 or at * 1000 - stamp > 4500000:
        raise ValueError("Ambiguous or stale reference")
    price = values.pop()
    if not price.is_finite() or price <= 0:
        raise ValueError("Invalid USD price")
    return {"at_ms": stamp, "usd": rm.fixed(price)}


def metrics(sample, slots=SLOTS):
    if ([b["slot"] for b in sample["blocks"]] != list(slots)
            or sample["mint"] != rm.USDC or sample["network"] != "Solana mainnet-beta"
            or sample["commitment"] != "finalized" or sample["coin"] != "usd-coin"):
        raise ValueError("Unexpected sample")
    times = [b["time"] for b in sample["blocks"]]
    if times != sorted(set(times)):
        raise ValueError("Unexpected sample")
    rows = []
    seen = set()
    for block in sample["blocks"]:
        quote = block["reference"]
        observation([(quote["at_ms"], quote["usd"])], block["time"])
        for c in block["credits"]:
            key = (rm.address(c["signature"], 64), rm.address(c["owner"], 32))
            if key in seen or type(c["listed"]) is not bool or not c["raw"].isdigit() or int(c["raw"]) <= 0:
                raise ValueError("Invalid credit")
            seen.add(key)
            amount = Decimal(c["raw"]).scaleb(-6)
            rows.append((amount * Decimal(quote["usd"]), amount, c["listed"], key, block))
    rows.sort(key=lambda item: item[0], reverse=True)
    def totals(items):
        kept = [x for x in items if not x[2]]
        total = sum((x[0] for x in items), Decimal(0))
        missed = sum((x[0] for x in kept), Decimal(0))
        def pct(n, d):
            return f"{100 * Decimal(n) / d:.1f}%" if d else "n/a"
        return dict(n=len(items), missing=len(kept), count_pct=pct(len(kept), len(items)),
                    value=f"{total:,.2f}", absent=f"{missed:,.2f}", value_pct=pct(missed, total))
    return {key: totals(items) for key, items in selections(rows).items()}, rows


def selections(rows):
    return {"all": rows, "dollar": [r for r in rows if r[0] >= 1],
            "hundred": [r for r in rows if r[0] >= 100], "trim": rows[1:]}


def verify(sample, *, blocks_only=False):
    with requests.Session() as s:
        if rm.rpc(s, "getGenesisHash", []) != GENESIS:
            raise ValueError("Different chain")
        blocks = sample["blocks"]
        if not blocks_only:
            mint, _ = rm.read_url(s, rm.CG + "/coins/solana/contract/" + rm.USDC)
            if mint["id"] != "usd-coin" or mint["platforms"]["solana"] != rm.USDC:
                raise ValueError("Different asset")
            prices, _ = rm.read_url(s, rm.CG + "/coins/usd-coin/market_chart/range",
                                    {"vs_currency": "usd", "from": blocks[0]["time"]-4500,
                                     "to": blocks[-1]["time"]+1})
        for rec in blocks:
            slot = rec["slot"]
            result = summarize(slot, rm.rpc(s, "getBlock", [slot, OPTIONS]))
            if result != {k: v for k, v in rec.items() if k != "reference"}:
                raise ValueError(f"Solana block or balance data differs at slot {slot}")
            if not blocks_only and observation(prices["prices"], result["time"]) != rec["reference"]:
                raise ValueError(f"CoinGecko price or timestamp differs at slot {slot}. "
                                 "Use --verify-blocks to check the ledger separately.")
            print(slot, "block matched" if blocks_only else "block and price matched", flush=True)
            sleep(3)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--verify-chain", action="store_true", help="Re-query Solana and CoinGecko")
    modes.add_argument("--verify-blocks", action="store_true", help="Re-query only Solana. Prices stay unverified.")
    parser.add_argument("--window", choices=["first", "second", "both", "prior", "all"], default="first")
    args = parser.parse_args()
    for name, path, slots in [("first", DATA, SLOTS), ("second", DATA.with_name("second.json"), LATER_SLOTS),
                              ("prior", DATA.with_name("prior.json"), PRIOR_SLOTS)]:
        if args.window in (name, "all") or (args.window == "both" and name != "prior"):
            sample = json.loads(path.read_bytes())
            print(name, json.dumps(metrics(sample, slots)[0], indent=2))
            if args.verify_blocks:
                print("Checking Solana only. CoinGecko observations are from the saved file.")
            if args.verify_chain or args.verify_blocks:
                verify(sample, blocks_only=args.verify_blocks)
