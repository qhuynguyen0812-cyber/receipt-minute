"""Render the offline study with the frozen observations and exact decimal totals."""
from html import escape
from urllib.parse import urlparse
import json
from decimal import Decimal
from study import DATA, ROOT, metrics, selections
from receipt_minute import utc


def spread(blocks, rows):
    """Recompute the omission rate with each sampled block left out once."""
    data = []
    total = len(rows)
    absent = sum(not row[2] for row in rows)
    for block in blocks:
        subset = [row for row in rows if row[-1]["slot"] == block["slot"]]
        lost = [row for row in subset if not row[2]]
        kept = total - len(subset)
        without = (Decimal(100) * (absent - len(lost)) / kept) if kept else None
        data.append(dict(slot=block["slot"], time=utc(block["time"])[11:19], n=len(subset),
                         lost=len(lost), without=without,
                         example=lost[0] if lost else None))
    return data


def block_chart(blocks, rows):
    data = spread(blocks, rows)
    worst = max(1, max(d["n"] for d in data))
    affected = sum(bool(d["lost"]) for d in data)
    rates = [d["without"] for d in data if d["without"] is not None]
    bounds = (f"Leave out any one block and the overall miss rate ranges from "
              f"<b>{min(rates):.2f}% to {max(rates):.2f}%</b>." if len(rates) == len(data) else "")
    bars = []
    for i, d in enumerate(data):
        label = f"Block {i+1}, slot {d['slot']:,}. Missed {d['lost']} of {d['n']} credits."
        attrs = f'data-time="{d["time"]}" data-slot="{d["slot"]:,}" data-n="{d["n"]}" data-missed="{d["lost"]}"'
        if d["example"]:
            _, amount, _, (sig, _), _ = d["example"]
            attrs += f' data-tx="{escape(sig)}" data-amount="{amount:,f}"'
        bars.append(f"""<button type="button" aria-label="{label}" title="{label}" {attrs}>
        <span class="stack"><i style="height:{100*(d['n']-d['lost'])/worst:.2f}%"></i>
        <i style="height:{100*d['lost']/worst:.2f}%"></i></span>{i+1}</button>""")
    return f"""<div class="spread"><h3>Did one block drive the result?</h3>
    <p>The key lookup missed credits in <b>{affected} of {len(data)} sampled blocks</b>. {bounds}</p>
    <details><summary>Inspect all {len(data)} blocks</summary>
    <p class="legend">Credits per block · 0 to {worst} <b>Owner listed</b> <em>Owner absent</em></p>
    <div class="columns">{''.join(bars)}</div>
    <div class="readout" aria-live="polite">Choose a block for its exact count.</div></details></div>"""


def render(sample):
    for key in ("chart", "mapping"):
        url = urlparse(sample["sources"][key])
        if url.scheme != "https" or url.netloc != "api.coingecko.com":
            raise ValueError("Unexpected market data link")
    groups, rows = metrics(sample)
    blocks = sample["blocks"]
    groups["par"], par_rows = at_par(sample)
    views = selections(rows)
    views["par"] = selections(par_rows)["hundred"]
    missing = next(x for x in rows if not x[2])
    border = next(x for x in rows if x[1] >= 100 > x[0])
    nsmall = groups["all"]["missing"] - groups["dollar"]["missing"]
    operators = len(set(x[3][1] for x in rows if not x[2]))
    notes = {
        "all": f"{nsmall} of the {groups['all']['missing']} omissions were under $1. Count and dollar exposure tell different stories.",
        "dollar": "The small entries disappear, yet almost all of the missing dollar value remains.",
        "hundred": "The price at the last observation puts one 100 USDC credit just below the $100 cutoff.",
        "par": "Treating every USDC as exactly $1 admits one more credit. This is a hypothetical comparison.",
        "trim": f"The biggest credit ({rows[0][1]:,.0f} USDC) had its owner listed. Removing it changes only the denominator."
    }
    labels = [("all", "All credits"), ("dollar", "≥ $1"), ("hundred", "≥ $100"),
              ("par", "≥ $100 at par"), ("trim", "Exclude largest")]
    radios = ''.join(f'<label><input type="radio" name="view" value="{k}"{" checked" if k=="all" else ""}><span>{label}</span></label>'
                     for k, label in labels)
    def bar(title, pct, detail):
        return f"""<div class="measure"><div><b>{title}</b><strong>{pct}</strong></div>
        <div class="track"><div style="width:{pct}"></div></div><p>{detail}</p></div>"""
    panels = []
    for key, label in labels:
        g = groups[key]
        head = bar("Credits missed", g["count_pct"], f"{g['missing']} of {g['n']} positive changes")
        money = bar("Value missed", g["value_pct"], f"${g['absent']} of ${g['value']}")
        panels.append(f"""<div id="{key}" class="panel"{"" if key=="all" else " hidden"}>{head}{money}
        <p class="note">{notes[key]}</p>{block_chart(blocks, views[key])}</div>""")
    def trace(row):
        sig, owner = row[3]
        return f"""<a href="https://explorer.solana.com/tx/{sig}">Slot {row[-1]['slot']:,} ↗</a>
        <details><summary>Check owner and price</summary><code>{owner}</code>
        <p>{utc(row[-1]['time'])[11:19]} UTC · CoinGecko ${row[-1]['reference']['usd']}
        at {utc(row[-1]['reference']['at_ms']/1000)[11:19]} UTC</p></details>"""
    def count(field):
        return sum(b[field] for b in blocks)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>What a wallet lookup misses · Receipt Minute</title><link rel="icon" href="data:,">
<style>{(ROOT/'report.css').read_text(encoding="utf8")}
{(ROOT/'study.css').read_text(encoding="utf8")}</style></head>
<body><main><header><b>Receipt Minute</b><a href="index.html">Sample receipts ↗</a></header>
<article><div class="intro"><div class="kicker">Field study &nbsp; / &nbsp; Solana USDC &nbsp; · &nbsp; 12 Dec 2026</div>
<h1>What a wallet lookup misses</h1>
<p>Searching only the account keys in {len(blocks)} sampled blocks misses {groups['all']['missing']} of {len(rows)} USDC credits ({groups['all']['count_pct']}). For credits worth at least $1 it misses {groups['dollar']['missing']} of {groups['dollar']['n']} ({groups['dollar']['count_pct']}). These rates describe this sample only.</p></div>
<section><h2>How much slips past an owner filter?</h2>
<p>Compare counts with dollar values. Each filter has its own link in the address bar.</p>
<fieldset><legend>Choose a sample</legend>{radios}</fieldset>
<div aria-live="polite">{''.join(panels)}</div>
<p class="source">Observed prices from <a href="{escape(sample['sources']['chart'])}">CoinGecko</a> · Horizontal bars show percentages from 0 to 100% · Orange marks omissions. The at-par filter uses $1 per USDC</p>
<noscript>Enable JavaScript to change filters or inspect individual blocks.</noscript></section>
<section class="examples"><div><h2>Owner absent</h2><strong>+{missing[1]} USDC</strong>
<p>Check the token balances in this transaction. The owner appears in balance metadata and is absent from the account keys. The increase was worth about ${missing[0]:,.2f}.</p>{trace(missing)}</div>
<div><h2>Owner present, value below $100</h2><strong>{border[1]:.0f} USDC ≈ ${border[0]:.4f}</strong>
<p>A ledger using a $1 peg counts this credit at a $100 threshold. The observed market price puts it just below. Apply the cutoff before rounding.</p>{trace(border)}</div></section>
<section><h2>How to check a receipt</h2>
<p>Use the signature to look up the transaction. Sum the owner’s USDC across token accounts before and after, then price the net change. For a history search, include token accounts and allow for closed accounts.</p>
<details><summary>Sampling method and limitations</summary>
<p>We selected one finalized block every 5,000 slots from {blocks[0]['slot']:,} through {blocks[-1]['slot']:,} on 12 Dec 2026, {utc(blocks[0]['time'])[11:19]}–{utc(blocks[-1]['time'])[11:19]} UTC. Of {count('transactions'):,} transactions, {count('success'):,} succeeded and {count('with_usdc'):,} successful transactions included USDC balance rows.</p>
<p>Each positive change for one owner in one transaction counts once. {len(set(x[3][1] for x in rows))} distinct owners had credits. {operators} had at least one omission. Owners can be protocol authorities and can appear repeatedly. A credit alone cannot establish income, a payment or a distinct person. This sample does not estimate a network-wide miss rate.</p>
<p>CoinGecko observations were at most {max(b['time']-b['reference']['at_ms']//1000 for b in blocks)} seconds old. These are reference values. The at-par scenario assumes exactly $1 per USDC for selection and valuation. Dollar totals round once after aggregation.</p>
</details></section>
<footer><a href="sample.json">Download evidence JSON</a> · <a href="https://github.com/qhuynguyen0812-cyber/receipt-minute#what-a-wallet-lookup-misses">Reproduce the study</a>
<p>Market data provided by <a href="{escape(sample['sources']['mapping'])}">CoinGecko</a>. Balance data from Solana mainnet.</p></footer></article></main>
<script>
const choices = Array.from(document.querySelectorAll('fieldset input'));
function showBlock(button) {{
  const area = button.closest('.spread');
  for (const item of area.querySelectorAll('button')) item.setAttribute('aria-pressed', String(item === button));
  const {{slot,time,missed,n,tx,amount}} = button.dataset;
  const out = area.querySelector('.readout');
  const result = n === '0' ? 'No qualifying credits.' : missed + ' of ' + n + ' credits missed.';
  out.textContent = 'Slot ' + slot + ' · ' + time + ' UTC · ' + result;
  if (tx) {{
    const link = document.createElement('a');
    link.href = 'https://explorer.solana.com/tx/' + tx;
    link.textContent = 'View the largest missed credit in this block (+' + amount + ' USDC) ↗';
    out.append(link);
  }}
}}
for (const area of document.querySelectorAll('.spread')) {{
  for (const button of area.querySelectorAll('button')) button.addEventListener('click', () => showBlock(button));
  showBlock(area.querySelector('button[data-tx]') || area.querySelector('button'));
}}
function refresh() {{
  const target = choices.find(radio => '#view-' + radio.value === location.hash) || choices[0];
  const previous = document.querySelector('.panel:not([hidden]) .spread details');
  target.checked = true;
  document.querySelectorAll('.panel').forEach(panel => {{ panel.hidden = panel.id !== target.value }});
  if (previous) document.getElementById(target.value).querySelector('.spread details').open = previous.open;
}}
for (const radio of choices) radio.addEventListener('change', () => {{
  location.hash = 'view-' + radio.value;
  refresh();
}});
window.addEventListener('hashchange', refresh);
window.addEventListener('pageshow', refresh);
refresh();
</script></body></html>"""


def at_par(sample):
    blocks = [dict(b, reference=dict(b["reference"], usd="1")) for b in sample["blocks"]]
    groups, rows = metrics(dict(sample, blocks=blocks))
    return groups["hundred"], rows


if __name__ == "__main__":
    with DATA.with_name("study.html").open("w", encoding="utf8", newline="\n") as out:
        out.write(render(json.loads(DATA.read_bytes())) + "\n")
