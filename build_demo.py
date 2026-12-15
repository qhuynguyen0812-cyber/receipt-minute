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
.finding { background:#fffcf6; border-left:4px solid #ad4724; padding:18px 24px; margin-bottom:18px; }
.finding .eyebrow { color:#745031; font-size:12px; letter-spacing:.065em; font-weight:650; text-transform:uppercase; }
.finding #original { font:bold clamp(24px,3.2vw,34px)/1.1 Georgia,serif; margin:7px 0; }
.finding p { max-width:79ch; }
.figures { display:grid; grid-template-columns:repeat(3,1fr); gap:12px; margin:14px 0 9px; }
.figures div { border-block:1px solid #c7d1c4; padding:9px 0; }
.figures b,.figures span { display:block; font-variant-numeric:tabular-nums; }
.figures b { font-size:28px; color:#164c47; }
.figures span:last-child,.finding details { color:#465d56; font-size:14px; }
.finding a { display:inline-block; font-weight:650; padding:7px 18px 7px 0; }
#receipts { margin:24px 0 0; scroll-margin-top:12px; }
.finding summary { padding:8px 0; font-weight:600; }
.finding .byline { color:#465d56; font-size:14px; }
.byline a { padding:0; }
#concentration{border-bottom:1px solid #ccd2c8;padding:20px 0 12px;scroll-margin-top:12px}
#concentration h2{margin:6px 0;font:700 clamp(22px,3vw,28px)/1.17 Georgia,serif}
#concentration p a{padding:0}
#concentration fieldset{min-inline-size:0;max-width:46rem;border:none;padding:0;margin:14px 0}
#concentration legend{padding:0;font-weight:650;margin-bottom:8px;font-size:14px}
#concentration input{position:absolute;width:1px;height:1px;opacity:0}
#concentration label{display:inline-block;border:1px solid #376866;color:#124645;background:white;min-width:84px;padding:8px 14px;border-radius:4px;text-align:center;font-weight:600;cursor:pointer}
#concentration input:checked+label{background:#154a46;color:white}
#concentration input:focus-visible+label{outline:3px solid #b44925;outline-offset:2px}
#min-1:checked~.floor-100,#min-100:checked~.floor-1{display:none}
.measure{margin-top:15px;font-size:15px;font-variant-numeric:tabular-nums}
.measure>div:first-child{display:flex;gap:3px 5px;flex-wrap:wrap;align-items:baseline}
.measure strong{margin-left:auto;color:#17494a}
.measure small{font-size:14px;color:#405852}
.measure .line{height:10px;margin:6px 0 3px;background:#f0d3c2;clear:both}
.measure i{display:block;background:#16605b;height:100%}
.reading{border-left:3px solid #ad4724;background:#f5eee1;padding:10px 12px}
@media(max-width:405px){.measure{font-size:14px}.measure small{font-size:13px}.measure strong{font-size:16px}}
.case { margin-top:14px; border-block:1px solid #ccd2c8; padding:10px 0; scroll-margin-top:12px; }
.case h2 { margin:0; font-size:18px; }
.case .steps { display:flex; flex-wrap:wrap; gap:10px 24px; margin:12px 0; }
.case .steps div { flex:1 1 140px; border-left:3px solid #abc1ba; padding-left:10px; }
.case .steps div:last-child { border-color:#ad4724; }
.case b { font-variant-numeric:tabular-nums; display:block; font-size:19px; color:#164c47; }
.case .steps span { font-size:14px; }
.case code { display:block; }
@media(max-width:680px) {
.finding { padding:13px; }
.figures { display:block; }
.figures div { display:grid; grid-template-columns:5.2em 1fr; column-gap:9px; align-items:center; border-bottom:none; }
.figures b { font-size:21px; grid-row:1/3; }
.figures span { font-size:14px; }
.finding a { padding-right:0; }
}
"""
    if 'id="nine"' in nav:
        sheet += (ROOT / "ten.css").read_text(encoding="utf-8")
    heading = "h2" if 'class="finding"' in nav else "h1"
    title = "Nine credits showed $10.00. Only one reached $10." if heading == "h2" else escape(symbol) + " balance change"
    preview = ""
    if heading == "h2":
        from margin import PUBLIC
        preview = f"""
<meta property="og:type" content="website">
<meta property="og:title" content="{title}">
<meta property="og:description" content="Check nine USDC credits in 120 Solana blocks with recorded CoinGecko prices.">
<meta property="og:image" content="{PUBLIC}nine.png">
<meta property="og:image:alt" content="Of nine USDC credits displaying $10.00, only credit 08 met the $10 minimum.">
<meta name="twitter:card" content="summary_large_image">"""
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · Receipt Minute</title>{preview}<link rel="icon" href="data:,"><style>{sheet}</style></head>
<body><main><header><b>Receipt Minute</b><span>Solana mainnet</span></header>{nav}
<article><div class="hero"><div><{heading}>Owner balance change</{heading}>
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
        if opts.output.resolve() == (ROOT / "demo").resolve() and filename != "index.html":
            links[0] = links[0].replace('href="index.html"', 'href="index.html#receipts"')
            links.append('<a href="index.html"><b>Nine credits →</b></a>')
            links.append('<a href="index.html#original"><b>72-block study →</b></a>')
        src = ROOT / "examples" / (slug + ".json")
        evidence_name = slug + ".json"
        (opts.output / evidence_name).write_bytes(src.read_bytes())
        nav = '<nav aria-label="Sample receipts">' + "".join(links) + "</nav>"
        if filename == "index.html" and opts.output.resolve() == (ROOT / "demo").resolve():
            from repeat import compare, finding, sample_windows
            from ten import collect, render as ten_panel
            from margin import chart, export
            rows = collect()[1]
            (opts.output / 'nine.csv').write_bytes(export(rows).encode('utf8'))
            (opts.output / 'nine.svg').write_bytes(chart(rows).encode('utf8'))
            nav = ten_panel() + finding(compare(*sample_windows())[1]) + '<h2 id="receipts">Individual receipts · 10 Dec 2026</h2>' + nav
        html = page(json.loads(src.read_bytes()), nav, evidence_name)
        (opts.output / filename).write_text(html, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
