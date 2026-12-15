"""Trace all credits that display as $10.00 in the fixed 120-block follow-up."""
from fractions import Fraction
from html import escape
import json

from followup import exact
import replication


def displayed_ten(value):
    # For positive amounts rounded half up, the upper tie displays as $10.01.
    return Fraction(1999, 200) <= value < Fraction(2001, 200)


def collect():
    sample = json.loads(replication.DATA.read_bytes())
    events = replication.read_sample(sample, json.loads(replication.PLAN.read_bytes()))
    inputs = {(b["slot"], c["signature"], c["owner"]): (int(c["raw"]), b["reference"]["usd"])
              for b in sample["blocks"] for c in b["credits"]}
    eligible = [r for r in events if r[1] <= 300_000]
    chosen = []
    for slot, age, (sig, owner), usd, listed in eligible:
        if not displayed_ten(usd):
            continue
        raw, price = inputs[slot, sig, owner]
        tokens = Fraction(raw, 1_000_000)
        if tokens * Fraction(price) != usd or age % 1000:
            raise ValueError("Check the captured price and precision")
        chosen.append(dict(slot=slot, sig=sig, owner=owner, listed=listed, age=age // 1000,
                           usd=exact(usd), price=price, tokens=exact(tokens),
                           meets_usd=usd >= 10, meets_usdc=tokens >= 10))
    return len(eligible), sorted(chosen, key=lambda row: row["slot"])


def render():
    total, rows = collect()
    counts = (total, len(rows), sum(r["meets_usd"] for r in rows),
              sum(r["meets_usdc"] for r in rows), len({r["owner"] for r in rows}),
              sum(not r["listed"] for r in rows))
    if counts != (2608, 9, 1, 9, 7, 2):
        raise ValueError("Review the nine-credit headline before publishing")
    buttons, cases = [], []
    for i, r in enumerate(rows, 1):
        tag = f"credit-{i}"
        verdict = "Met" if r["meets_usd"] else "Below"
        kind = "over" if r["meets_usd"] else "under"
        seconds = r["age"]
        visibility = "present" if r["listed"] else "absent"
        checked = " checked" if i == 1 else ""
        buttons.append(f"""<input type="radio" name="credit" id="{tag}"{checked} aria-controls="trace-{i}">
<label for="{tag}" class="{kind}"><span>0{i}</span> {verdict}</label>""")
        cases.append(f"""<div class="trace" id="trace-{i}">
<div class="slip">
<div><span>Credit 0{i} · Token change</span><b>{r['tokens']} USDC</b></div>
<div><span>CoinGecko · {seconds // 60}m {seconds % 60:02d}s before</span><b>× ${r['price']}</b></div>
<div><span>Value before rounding</span><b>${r['usd']}</b></div>
</div>
<div class="source"><a href="https://explorer.solana.com/tx/{escape(r['sig'], quote=True)}">Slot {r['slot']:,} ↗</a>
<span>Owner {visibility} in transaction keys</span></div>
</div>""")
    return f"""<section id="nine" aria-labelledby="nine-title">
<div class="edition">13–14 Dec 2026 UTC &nbsp; / &nbsp; 120 sampled blocks</div>
<h1 id="nine-title">Nine credits showed $10.00.<br>Only one reached $10.</h1>
<p>Of 2,608 USDC balance increases, nine rounded to $10.00. All nine met a <b>10 USDC</b> minimum.
Only one met a <b>10 USD</b> minimum at the recorded <a href="https://www.coingecko.com/en/coins/usd-coin">CoinGecko</a> price.</p>
<fieldset><legend>Choose a credit to check the $10 rule</legend>
<div class="picker">{''.join(buttons)}<div class="proof" aria-live="polite">{''.join(cases)}</div></div>
</fieldset>
<p class="method">Seven owners, nine credits. Each credit is one owner’s net increase in one transaction.
Prices were at most five minutes old. The display rounds half up to cents. The test uses the full value.
This sample cannot establish a network-wide rate.</p>
<div class="next"><a class="primary" href="followup.html#all-10-5">Check all 2,608 credits →</a>
<a href="replication.json">Source data</a><a href="#original">Earlier study ↓</a></div>
</section>"""
