"""Reconcile the nine display cases with a separate getTransaction read.

The saved excerpt identifies accounts by transaction index, not by their
addresses. It contains only paired, stable-owner USDC rows for these cases.
"""
import argparse
from fractions import Fraction
import json
from time import sleep

import requests
from followup import exact
import margin
import replication
from study import GENESIS, rm

FILE = replication.DATA.with_name("balances.json")
TOKEN = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def integer(value, maximum):
    return type(value) is int and 0 <= value <= maximum


def units(value):
    require(type(value) is str and 1 <= len(value) <= 20 and value.isascii() and
            value.isdigit() and str(int(value)) == value and int(value) < 2**64,
            "Expected an unsigned integer token amount")
    return int(value)


def excerpt(tx, record, timestamp):
    require(tx is not None and tx["slot"] == record["slot"] and tx["blockTime"] == timestamp,
            "Wrong slot or block time")
    meta = tx["meta"]
    require(meta and meta["err"] is None and
            tx["transaction"]["signatures"][0] == record["sig"], "Wrong or failed transaction")
    keys = [rm.address(k["pubkey"], 32) for k in tx["transaction"]["message"]["accountKeys"]]
    require(1 <= len(keys) <= 256 and len(set(keys)) == len(keys), "Unexpected account keys")
    listed = record["owner"] in keys
    require(listed is record["listed"], "Owner key mismatch")

    def read_side(rows):
        values = {}
        for r in rows:
            if r["mint"] != rm.USDC:
                continue
            i = r["accountIndex"]
            ui = r["uiTokenAmount"]
            require(integer(i, len(keys)-1) and i not in values, "Duplicate or bad USDC index")
            require(r["programId"] == TOKEN and ui["decimals"] == 6, "Unexpected token metadata")
            units(ui["amount"])
            values[i] = (rm.address(r["owner"], 32), ui["amount"])
        return values

    before = read_side(meta["preTokenBalances"])
    after = read_side(meta["postTokenBalances"])
    require(before.keys() == after.keys(), "Account created or closed, inspect separately")
    accounts = []
    for i, (owner, amount) in sorted(before.items()):
        require(owner == after[i][0], "Account authority changed, inspect separately")
        accounts.append(dict(index=i, selected=owner == record["owner"],
                             before=amount, after=after[i][1]))
    return dict(slot=record["slot"], signature=record["sig"], listed=listed,
                key_count=len(keys), accounts=accounts)


def reconcile(item, record):
    require(item["slot"] == record["slot"] and item["signature"] == record["sig"] and
            item["listed"] is record["listed"] and integer(item["key_count"], 256),
            "Evidence does not match this credit")
    seen = set()
    changes = []
    for row in item["accounts"]:
        i = row["index"]
        require(integer(i, item["key_count"]-1) and i not in seen and
                type(row["selected"]) is bool, "Invalid account row")
        seen.add(i)
        changes.append(units(row["after"]) - units(row["before"]))
    chosen = sum(d for d, r in zip(changes, item["accounts"]) if r["selected"])
    require(chosen > 0 and Fraction(record["tokens"]) == Fraction(chosen, margin.SCALE),
            "Owner change does not match the study")
    require(sum(changes) == 0, "USDC changes do not balance")
    # A comparison with the one negative account is specific to these nine.
    losses = [-v for v in changes if v < 0]
    require(len(losses) == 1 and not any(d < 0 and r["selected"]
            for d, r in zip(changes, item["accounts"])), "Review debit structure")
    rate = Fraction(record["price"])
    net = chosen * rate / margin.SCALE
    gross = losses[0] * rate / margin.SCALE
    require(rate > 0 and net == Fraction(record["usd"]) and
            (net >= 10) is record["meets_usd"], "Recorded value mismatch")
    return dict(changes=changes, chosen=chosen, debit=losses[0],
                other=losses[0]-chosen, gross_usd=exact(gross), flips=net < 10 <= gross)


def audit(data, records):
    require(len(data) == len(records) == 9, "Expected nine traces")
    results = [reconcile(item, rec) for item, rec in zip(data, records)]
    require([i for i, r in enumerate(results, 1) if r["other"]] == [7, 8] and
            [i for i, r in enumerate(results, 1) if r["flips"]] == [7],
            "Review the two split credits and the headline")
    return results


def check_live(records):
    blocks = json.loads(replication.DATA.read_bytes())["blocks"]
    times = {b["slot"]: b["time"] for b in blocks}
    data = []
    with requests.Session() as session:
        if rm.rpc(session, "getGenesisHash", []) != GENESIS:
            raise ValueError("Expected Solana mainnet")
        for r in records:
            sleep(0.75)
            tx = rm.rpc(session, "getTransaction", [r["sig"], {
                "encoding": "jsonParsed", "commitment": "finalized",
                "maxSupportedTransactionVersion": 1}])
            data.append(excerpt(tx, r, times[r["slot"]]))
    return data


def main():
    import ten
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="Read nine finalized transactions")
    args = parser.parse_args()
    records = ten.collect()[1]
    data = json.loads(FILE.read_bytes())
    results = audit(data, records)
    if args.verify:
        fresh = check_live(records)
        audit(fresh, records)
        require(data == fresh, "Live excerpt differs from saved balances")
        print("Matched nine finalized mainnet transactions. Prices are recorded observations.")
    for n, r in enumerate(results, 1):
        print(f"{n:02d}  {r['debit']} = {r['chosen']} + {r['other']} base units",
              "  Debit would change the $10 decision" if r["flips"] else "")


if __name__ == "__main__":
    main()
