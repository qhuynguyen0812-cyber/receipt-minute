"""Test the $1 review rule on a later 24-block sample, keeping the original windows fixed."""
from __future__ import annotations

import argparse
from collections import Counter
from decimal import Decimal
import json

import study

SLOTS = range(480800000, 480869001, 3000)
DATA = study.DATA.with_name("holdout.json")
PLAN = study.DATA.with_name("holdout-plan.json")


def cohort(rows, omit, floor):
    """Remove entire owners ranked by missed value before applying the cutoff."""
    amounts = Counter()
    missed = [r for r in rows if not r[2]]
    for value, _, _, (_, owner), _ in missed:
        amounts[owner] += value
    skip = set(sorted(amounts, key=lambda owner: (-amounts[owner], owner))[:omit])
    values = [r[0] for r in missed if r[3][1] not in skip]
    kept = [v for v in values if v >= floor]
    total = sum(values, Decimal(0))
    if not total:
        raise ValueError("No remaining missed value")
    retained = sum(kept, Decimal(0))
    return dict(size=len(values), count=len(kept), total=total, retained=retained,
                share=100 * retained / total, outside=total - retained,
                meets_rule=(100 * retained > 99 * total and 6 * len(kept) < len(values)))


def load():
    sample = json.loads(DATA.read_bytes())
    plan = json.loads(PLAN.read_bytes())
    if plan["slots"] != list(SLOTS):
        raise ValueError("Slot schedule differs from the recorded plan")
    _, rows = study.metrics(sample, SLOTS)
    earlier = json.loads(study.DATA.with_name("second.json").read_bytes())
    if sample["blocks"][0]["time"] <= earlier["blocks"][-1]["time"]:
        raise ValueError("Window overlaps the earlier study")
    if any(study.rm.utc(b["time"])[:10] != "2026-12-13" for b in sample["blocks"]):
        raise ValueError("Unexpected date for the December 13 sample")
    for b in sample["blocks"]:
        if b["reference"]["at_ms"] > b["time"] * 1000:
            raise ValueError("Price recorded after the block")
    return sample, rows


def panel():
    sample, rows = load()
    groups = [(0, "All owners"), (1, "Remove top 1"), (3, "Remove top 3")]
    views = []
    for floor in (1, 100):
        bars = []
        stats = []
        for n, label in groups:
            result = cohort(rows, n, floor)
            stats.append(result)
            bars.append(f"""<div class="measure"><div><span><b>{label}</b> · {result['count']} of {result['size']} credits</span>
            <strong>{result['share']:.2f}%</strong></div>
            <div class="line" aria-hidden="true"><i style="width:{result['share']:.5f}%"></i></div>
            <small>${result['retained']:,.2f} of ${result['total']:,.2f} in review · ${result['outside']:,.2f} outside</small></div>""")
        all_owners, _, reduced = stats
        if all_owners["outside"] != reduced["outside"]:
            raise ValueError("Check the dollar comparison after dropping large owners")
        if floor == 1:
            note = (f"At $1, removing the top three owners takes coverage from {all_owners['share']:.2f}% "
                    f"to {reduced['share']:.2f}%. The same ${reduced['outside']:.2f} stays outside review.")
        else:
            if reduced["count"] or all_owners["count"] != 3:
                raise ValueError("Check which credits reach $100")
            note = (f"At $100, three credits account for {all_owners['share']:.2f}% of missed value. "
                    f"Remove their owners and all ${reduced['outside']:.2f} left in the sample falls below the cutoff.")
        views.append(f'<div class="floor-{floor}">{"".join(bars)}<p class="reading">{note}</p></div>')
    base = cohort(rows, 0, 1)
    trim = cohort(rows, 3, 1)
    if not base["meets_rule"] or trim["share"] >= 99 or trim["outside"] != base["outside"]:
        raise ValueError("Revisit the concentration conclusion for these data")
    big = max((r for r in rows if not r[2]), key=lambda row: row[0])
    slot = big[4]["slot"]
    tx = big[3][0]
    first = study.rm.utc(sample["blocks"][0]["time"])[11:16]
    last = study.rm.utc(sample["blocks"][-1]["time"])[11:16]
    return f"""<div id="concentration">
    <div class="eyebrow">New sample · 13 Dec 2026 · {first}–{last} UTC</div>
    <h2>Do a few owners skew the result?</h2>
    <p>In 24 more blocks, an owner-key search missed {base['size']} of {len(rows)} USDC increases.
    One missed credit was worth <a href="https://explorer.solana.com/tx/{tx}">${big[0]:,.2f} ↗</a>.
    Compare the share of missed value kept for review with and without the largest owners.</p>
    <fieldset><legend>Minimum value per credit</legend>
    <input type="radio" name="minimum" id="min-1" checked><label for="min-1">$1</label>
    <input type="radio" name="minimum" id="min-100"><label for="min-100">$100</label>
    {''.join(views)}</fieldset>
    <p>Report both the percentage and the dollars left out. Keep the full ledger for reconciliation.</p>
    <details><summary>Check the sample and calculation</summary>
    <p>We fixed the 24 slots before reading the blocks. The $1 rule had to capture over 99% of missed value
    with fewer than one in six misses. It did in this sample. The original 72 blocks are separate.</p>
    <p>Rank owners by total missed USD in these 24 blocks. Remove every missed credit belonging to the largest
    one or three, then apply the selected minimum to what remains. Prices use the last available
    <a href="https://www.coingecko.com/en/coins/usd-coin">CoinGecko</a> observation at or before each block.
    We round only for display. The largest missed credit appears in slot {slot:,}.</p>
    <a href="holdout-plan.json">Sampling plan</a><a href="holdout.json">24 blocks and prices</a></details></div>"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-blocks", action="store_true", help="Fetch the blocks again from Solana")
    parser.add_argument("--verify-chain", action="store_true", help="Fetch the blocks and historical prices again")
    args = parser.parse_args()
    sample, rows = load()
    for minimum in (1, 100):
        for count in (0, 1, 3):
            print(f"Floor ${minimum} · omit {count}", cohort(rows, count, minimum))
    if args.verify_chain or args.verify_blocks:
        study.verify(sample, blocks_only=not args.verify_chain)
