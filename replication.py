"""Repeat the rounding check on a fixed later window. Network access is opt-in."""
import argparse
from fractions import Fraction
import json
import re

import freshness
import study

SLOTS = list(range(481140000, 481259001, 1000))
DATA = study.DATA.with_name("replication.json")
PLAN = study.DATA.with_name("replication-plan.json")


def read_sample(sample, plan):
    if plan["slots"] != SLOTS:
        raise ValueError("The sampling schedule has changed")
    _, rows = study.metrics(sample, SLOTS)
    if sample["blocks"][0]["time"] <= json.loads(
        study.DATA.with_name("holdout.json").read_bytes()
    )["blocks"][-1]["time"]:
        raise ValueError("The sample must follow the previous study")
    previous = set()
    for source in freshness.WINDOWS:
        saved = json.loads(study.DATA.with_name(source + ".json").read_bytes())
        previous.update(c["signature"] for b in saved["blocks"] for c in b["credits"])
    if any(key[0] in previous for _, _, _, key, _ in rows):
        raise ValueError("Transaction reused from earlier study")

    events = []
    for block in sample["blocks"]:
        q = block["reference"]
        age = 1000 * block["time"] - q["at_ms"]
        if type(age) is not int or age < 0 or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", q["usd"]):
            raise ValueError("Invalid price observation")
        for credit in block["credits"]:
            usd = Fraction(q["usd"]) * int(credit["raw"]) / 1_000_000
            key = credit["signature"], credit["owner"]
            events.append((block["slot"], age, key, usd, credit["listed"]))
    return events


def compare(events, threshold, *, missed_only=True, exclude=()):
    """Half-up on positive dollar amounts, using rational comparisons throughout."""
    considered = [row for row in events if row[2][1] not in exclude and
                  (not missed_only or not row[4])]
    eligible = [row for row in considered if row[1] <= 300_000]
    rounded_floor = Fraction(threshold) - Fraction(1, 200)
    flips = [row for row in eligible if rounded_floor <= row[3] < threshold]
    exact = sum(row[3] >= threshold for row in eligible)
    return {
        "eligible": len(eligible), "deferred": len(considered) - len(eligible),
        "exact": exact, "rounded": exact + len(flips),
        "distinct_owners_affected": len({row[2][1] for row in flips}),
        "differences": flips,
    }


def earlier_owners():
    original = freshness.summarize(list(freshness.read_rows()), 75)[3]
    return {owner for _, owner in original}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-blocks", action="store_true",
                        help="Recheck each finalized Solana block. Uses saved historical prices.")
    args = parser.parse_args()
    sample = json.loads(DATA.read_bytes())
    events = read_sample(sample, json.loads(PLAN.read_bytes()))
    previous = earlier_owners()
    print("Subset | Minimum USD | Eligible | Deferred | Cents | Exact | Affected owners")
    for name, missed, exclude in [("Missed", True, ()), ("Missed, other owners", True, previous),
                                  ("All", False, ())]:
        for floor in (10, 1, 100):
            result = compare(events, floor, missed_only=missed, exclude=exclude)
            print(name, floor, result["eligible"], result["deferred"], result["rounded"],
                  result["exact"], result["distinct_owners_affected"], sep=" | ")
            if name == "Missed":
                for slot, age, (signature, _), usd, _ in result["differences"]:
                    print(f"  {slot}  {signature}  age {age} ms  USD {usd}")
    if args.verify_blocks:
        study.verify(sample, blocks_only=True)


if __name__ == "__main__":
    main()
