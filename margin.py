"""The exact USDC cutoff for each recorded price, in whole base units."""
import csv
from fractions import Fraction
from io import StringIO
from math import ceil

from followup import exact

SCALE = 1_000_000
PUBLIC = "https://qhuynguyen0812-cyber.github.io/receipt-minute/demo/"


def boundary(tokens, price):
    """Return signed distance from cutoff and first qualifying unit."""
    rate, amount = Fraction(price), Fraction(tokens) * SCALE
    if amount.denominator != 1 or amount < 0 or rate <= 0:
        raise ValueError("Check the six-place USDC amount and USD price")
    floor = ceil(10 * SCALE / rate)
    return int(amount) - floor, floor


def units(n):
    return f"{abs(n) // SCALE}.{abs(n) % SCALE:06d}"


def explanation(r):
    margin, floor = boundary(r["tokens"], r["price"])
    rate = Fraction(r["price"])
    direction = "above" if margin > 0 else "below"
    result = f"{units(margin)} USDC {direction} the cutoff" if margin else "Exactly at the cutoff"
    pair = []
    for n, verdict in ((floor - 1, "Below"), (floor, "Met")):
        value = exact(n * rate / SCALE)
        pair.append(f'<div><b>{units(n)} USDC</b><span>${value}</span><b>{verdict}</b></div>')
    return f"""<details class="edge">
<summary>{result}</summary>
<p>Hold the recorded price fixed and change the amount by the smallest USDC unit.
Both examples display $10.00. Only the second reaches $10 before rounding.</p>
<div class="pair">{''.join(pair)}</div>
<p>These are calculated amounts. The actual credit is shown above.</p>
</details>"""


def export(rows):
    stream = StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(["credit", "solana_slot", "usdc_base_units", "coingecko_usd_per_usdc",
                     "price_age_seconds", "exact_usd", "cutoff_base_units",
                     "margin_base_units", "meets_10_usd", "evidence", "solana_explorer"])
    for i, r in enumerate(rows, 1):
        margin, floor = boundary(r["tokens"], r["price"])
        writer.writerow([i, r["slot"], floor + margin, r["price"], r["age"], r["usd"],
                         floor, margin, int(margin >= 0), f"{PUBLIC}#case-{i}",
                         "https://explorer.solana.com/tx/" + r["sig"]])
    return stream.getvalue()


def chart(rows):
    """Self-contained graphic, with no addresses or external assets."""
    offsets = [boundary(r["tokens"], r["price"])[0] for r in rows]
    if (len(offsets) != 9 or max(map(abs, offsets)) > 4500
            or [i for i, n in enumerate(offsets) if n >= 0] != [7]):
        raise ValueError("Review the scale and annotation for the new sample")
    bars = []
    for i, margin in enumerate(offsets, 1):
        y = 190 + 38 * (i - 1)
        w = 0.066 * abs(margin)
        x = 739 if margin >= 0 else 739 - w
        color = "#136450" if margin >= 0 else "#a23f1b"
        label = ("+" if margin >= 0 else "−") + units(margin)
        bars.append(f"""<g transform="translate(0 {y})">
<text x="439" y="7" fill="#274642">{i:02}</text>
<rect x="{x:.3f}" y="-9" width="{w:.3f}" height="18" fill="{color}" rx="3"/>
<text x="1150" y="7" fill="{color}" text-anchor="end" font-weight="700">{label}</text></g>""")
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 630" width="1200" height="630" role="img" aria-labelledby="title desc">
<title id="title">Nine credits showed $10.00. Only one reached $10.</title>
<desc id="desc">USDC above or below the smallest six-decimal amount worth $10 at each CoinGecko price. Credit 08 alone qualified. Based on 120 sampled Solana blocks.</desc>
<rect width="1200" height="630" fill="#fffcf6"/>
<path fill="#143f3d" d="M0 0h384v630H0z"/>
<g font-family="Arial, sans-serif" fill="#fffcf6">
<text x="40" y="56" font-size="19" font-weight="bold" letter-spacing="2">RECEIPT MINUTE</text>
<g font-size="43" font-weight="bold" font-family="Georgia, serif">
<text x="40" y="145">Nine credits</text><text x="40" y="197">showed $10.00.</text>
<text x="40" y="271" fill="#ffe1a1">Only one</text><text x="40" y="323" fill="#ffe1a1">reached $10.</text>
</g>
<g font-size="22"><text x="40" y="400">All nine credits were at</text><text x="40" y="432">least 10 USDC. The dollar</text><text x="40" y="464">test uses the full price</text><text x="40" y="496">before rounding to cents.</text></g>
<text x="40" y="582" font-size="18" fill="#bde7d8">SOLANA  /  13–14 DEC 2026 UTC</text>
<g fill="#173e3d">
<text x="432" y="58" font-size="32" font-weight="bold">How far from the $10 cutoff?</text>
<text x="432" y="95" font-size="20">Each bar compares USDC received with the smallest amount</text>
<text x="432" y="122" font-size="20">worth $10 at that credit’s recorded CoinGecko price.</text>
<g font-size="16" font-weight="bold" letter-spacing="1"><text x="432" y="160">ID</text>
<text x="714" y="160" text-anchor="end" fill="#923a1a">BELOW</text><text x="764" y="160" fill="#136450">ABOVE</text>
<text x="1150" y="160" text-anchor="end">USDC</text></g>
<path stroke="#66827c" stroke-width="2" d="M739 171v341"/>
<g font-size="20" font-variant-numeric="tabular-nums">{''.join(bars)}</g>
<path stroke="#c8d5ce" d="M432 523h718"/>
<g font-size="17"><text x="432" y="551">9 of 2,608 net increases in 120 sampled blocks · Price age ≤ 5 min</text>
<text x="432" y="576">Solana mainnet and CoinGecko · Applies to this sample only</text>
<text x="432" y="605" font-weight="bold">{PUBLIC[8:]}#nine</text></g></g></g>
</svg>"""
