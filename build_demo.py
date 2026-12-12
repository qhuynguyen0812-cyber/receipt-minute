"""Build shareable, offline HTML reports from saved Receipt Minute JSON."""
import argparse
import json
from datetime import datetime
from decimal import Decimal
from html import escape
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
SAMPLES = [
    ("jup-credit", "JUP credit"),
    ("jup-flat", "JUP zero change"),
    ("usdc-credit", "USDC credit"),
    ("missing-reference", "Missing reference price"),
]
SYMBOLS = {"JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN": "JUP",
           "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v": "USDC", "SOL": "SOL"}


def link(url, text):
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ValueError("Expected a public HTTPS source")
    return f'<a href="{escape(url, quote=True)}">{escape(text)}</a>'


def dollars(value):
    n = Decimal(value)
    if n == 0:
        return "$0"
    return f"${n:,.{max(2, 3 - abs(n).adjusted())}f}"


def pricing_block(pricing, delta):
    if not delta:
        return "<h2>Net value</h2><strong>$0</strong><p>The matched accounts ended with the same total they started with. No market price is needed.</p>"
    ref, candle = pricing["reference"], pricing["candle"]
    blocks = []
    for title, data in (("Reference before receipt", ref), ("Pool range in receipt minute", candle)):
        if "unavailable" in data:
            content = "<p>Unavailable. " + escape(data["unavailable"]) + "</p>"
            if data.get("source"):
                content += link(data["source"], "Inspect source request")
        elif data is ref:
            content = (f'<strong>{dollars(ref["net_usd"])}</strong>'
                       f'<p>Observed {ref["age_seconds"]} seconds before the receipt. '
                       + link(ref["source"], "CoinGecko observation") + "</p>")
        else:
            content = (f'<strong>{dollars(candle["net_usd_low"])} – {dollars(candle["net_usd_high"])}</strong>'
                       f'<p>{escape(candle["name"])} · volume {dollars(candle["volume_usd"])}. '
                       + link(candle["source"], "GeckoTerminal candle") + "</p>")
        blocks.append(f"<div><h2>{title}</h2>{content}</div>")
    note = ""
    if "unavailable" not in candle:
        note = "The range includes trades throughout the UTC minute, including trades after this receipt."
        if "unavailable" in ref:
            note += " The token balance change is confirmed. This pool range alone cannot establish its USD value at the instant of the transaction."
    return '<div class="prices">' + "".join(blocks) + '</div>' + (f'<p class="note">{note}</p>' if note else "")


def page(receipt, nav="", json_path=None):
    c = receipt["balance_change"]
    delta = Decimal(c["delta"])
    mint = c["asset"]
    symbol = SYMBOLS.get(mint, mint[:5] + "…" + mint[-5:])
    instant = datetime.fromisoformat(receipt["block_time"])
    when = escape(instant.strftime("%d %b %Y · %H:%M:%S %Z"))
    signed = f"{delta:+,f}" if delta else "0"
    scale = Decimal(1).scaleb(-c["decimals"])
    def amount(raw):
        return f"{Decimal(raw) * scale:,f}"
    rows = "".join(
        f'<tr><td class="address">{escape(row["address"])}</td>'
        f'<td>{amount(row["before_raw"])}</td><td>{amount(row["after_raw"])}</td></tr>'
        for row in c["accounts"])
    explorer = link(receipt["explorer"], "Open transaction ↗")
    evidence = f' · <a href="{escape(json_path, quote=True)}">Evidence JSON</a>' if json_path else ""
    sheet = (ROOT / "report.css").read_text(encoding="utf-8")
    if 'class="finding"' in nav:
        sheet += """
.finding { display:grid; grid-template-columns: 1fr auto; align-items:center; gap:20px; background:#fffcf6; border-left:4px solid #bd4b23; padding:15px 22px; margin-bottom:16px; }
.finding b { font: bold 22px/1.2 Georgia,serif; }
.finding p { max-width:66ch; margin:5px 0 0; }
.finding a { font-weight:650; display:block; padding:4px 0; }
@media(max-width:760px) { .finding { grid-template-columns:1fr; gap:9px; padding:14px; } }
"""
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(symbol)} balance change · Receipt Minute</title><link rel="icon" href="data:,"><style>{sheet}</style></head>
<body><main><header><b>Receipt Minute</b><span>Solana mainnet</span></header>{nav}
<article><div class="hero"><div><h1>Owner balance change</h1>
<div class="amount">{signed} <small>{escape(symbol)}</small></div>
<p>{when}</p></div><div class="slot">Finalized slot <br><b>{receipt["slot"]:,}</b></div></div>
<section>{pricing_block(receipt["pricing"], delta)}</section>
<section><h2>Where the balance changed</h2>
<p class="owner">Owner <code>{escape(c["owner"])}</code></p>
<p>The owner {'appears' if c['owner_in_account_keys'] else 'is absent'} in the transaction account list.
The owner {'signed this transaction' if c['owner_signed'] else 'did not sign'}.</p>
<div class="scroll"><table><thead><tr><th>Account</th><th>Before ({escape(symbol)})</th><th>After ({escape(symbol)})</th></tr></thead>
<tbody>{rows}</tbody></table></div><details><summary>Mint and fee payer</summary><p>Asset <code>{escape(mint)}</code><br>
Network fee {c["network_fee_lamports"]:,} lamports. Fee payer <code>{escape(c["fee_payer"])}</code>.</p></details>
</section><footer>{explorer}{evidence}<p>Price data by {link("https://www.coingecko.com/en/api","CoinGecko")}.
On-chain market data provided by {link("https://www.geckoterminal.com/","GeckoTerminal")}.</p></footer></article>
</main></body></html>"""


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--input", type=Path, help="Build a single report from evidence JSON")
    args.add_argument("--output", type=Path, default=ROOT / "demo", help="Destination directory")
    opts = args.parse_args()
    opts.output.mkdir(exist_ok=True, parents=True)
    if opts.input:
        evidence = opts.input.read_bytes()
        evidence_name = "receipt.json"
        html = page(json.loads(evidence), json_path=evidence_name)
        evidence_path = opts.output / evidence_name
        if evidence_path.resolve() != opts.input.resolve():
            evidence_path.write_bytes(evidence)
        (opts.output / "index.html").write_text(html, encoding="utf-8")
        return
    names = ["index.html", *[slug + ".html" for slug, _ in SAMPLES[1:]]]
    for (slug, _), filename in zip(SAMPLES, names):
        links = []
        for (_, label), href in zip(SAMPLES, names):
            current = ' aria-current="page"' if href == filename else ""
            links.append(f'<a{current} href="{href}">{label}</a>')
        if opts.output.resolve() == (ROOT / "demo").resolve():
            if filename != "index.html":
                links.append('<a href="study.html"><b>24-block study →</b></a>')
        src = ROOT / "examples" / (slug + ".json")
        evidence_name = slug + ".json"
        (opts.output / evidence_name).write_bytes(src.read_bytes())
        nav = '<nav aria-label="Sample receipts">' + "".join(links) + "</nav>"
        if filename == "index.html" and opts.output.resolve() == (ROOT / "demo").resolve():
            from study import DATA, metrics
            groups, _ = metrics(json.loads(DATA.read_bytes()))
            all_rows, dollar = groups["all"], groups["dollar"]
            nav += f"""<aside class="finding">
            <div><b>What a wallet lookup misses</b>
            <p>Checking only transaction account keys missed {all_rows['missing']} of {all_rows['n']} USDC credits in 24 sampled blocks.
            At $1 or more, it missed {dollar['missing']} of {dollar['n']}.</p></div>
            <div><a href="study.html">Explore the first 24 blocks →</a>
            <a href="repeat.html">Compare 24 more blocks →</a></div></aside>"""
        html = page(json.loads(src.read_bytes()), nav, evidence_name)
        (opts.output / filename).write_text(html, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
