"""Trace all credits that display as $10.00 in the fixed 120-block follow-up."""
from fractions import Fraction
from html import escape
import json

from followup import exact
import replication
import margin
import reconcile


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


def balance_panel(i, item, result):
    """Show the transaction side of the calculation, by account index."""
    rows = []
    for row, delta in zip(item["accounts"], result["changes"]):
        role = "This owner" if row["selected"] else "Decrease" if delta < 0 else "Other account"
        sign = "−" if delta < 0 else "+" if delta > 0 else ""
        style = ' class="selected-account"' if row["selected"] else ""
        rows.append(f"""<div{style}>
<b>#{row['index']} · {role}</b>
<span>{int(row['before']):,} → {int(row['after']):,}</span>
<b>{sign}{margin.units(delta)}</b></div>""")
    label = "Trace the balance change"
    context = "The decrease matches this owner’s increase."
    if result["other"]:
        label = "Where did the " + margin.units(result["debit"]) + " USDC go?"
        effect = ("Using that decrease would incorrectly clear $10." if result["flips"] else
                  "Both values clear $10, but the decrease overstates this credit.")
        context = (f"Another account gained {margin.units(result['other'])} USDC. "
                   f"The full decrease was worth ${result['gross_usd']}. {effect}")
    return f"""<details class="edge movement" id="flow-{i}">
<summary>{label}</summary>
<p>{context}</p>
<div class="moves">
<div class="head"><b>USDC account</b><span>Before → after · base units</span><b>Change · USDC</b></div>
{''.join(rows)}
</div>
<p>Account numbers follow the transaction’s key list, starting at zero.
One USDC equals 1,000,000 base units. Balances alone cannot establish why the amounts changed.</p>
<a href="balances.json">Saved balances</a> · <a href="https://github.com/qhuynguyen0812-cyber/receipt-minute#which-side-of-the-transaction-counts">Check against Solana</a>
</details>"""


def render():
    total, rows = collect()
    counts = (total, len(rows), sum(r["meets_usd"] for r in rows),
              sum(r["meets_usdc"] for r in rows), len({r["owner"] for r in rows}),
              sum(not r["listed"] for r in rows))
    if counts != (2608, 9, 1, 9, 7, 2):
        raise ValueError("Review the nine-credit headline before publishing")
    evidence = json.loads(reconcile.FILE.read_bytes())
    results = reconcile.audit(evidence, rows)
    buttons, cases = [], []
    for i, r in enumerate(rows, 1):
        tag = f"credit-{i}"
        verdict = "Met" if r["meets_usd"] else "Below"
        kind = "over" if r["meets_usd"] else "under"
        seconds = r["age"]
        visibility = "present" if r["listed"] else "absent"
        checked = " checked" if i == 1 else ""
        buttons.append(f"""<input type="radio" name="credit" id="{tag}"{checked} aria-controls="trace-{i}">
<label for="{tag}" class="{kind}" id="case-{i}"><span>0{i}</span> {verdict}</label>""")
        cases.append(f"""<div class="trace" id="trace-{i}">
<div class="slip">
<div><span>Credit 0{i} · Token change</span><b>{r['tokens']} USDC</b></div>
<div><span>CoinGecko · {seconds // 60}m {seconds % 60:02d}s before</span><b>× ${r['price']}</b></div>
<div><span>Value before rounding</span><b>${r['usd']}</b></div>
</div>
{balance_panel(i, evidence[i-1], results[i-1])}
{margin.explanation(r)}
<div class="source"><a href="https://explorer.solana.com/tx/{escape(r['sig'], quote=True)}">Slot {r['slot']:,} ↗</a>
<span>Owner {visibility} in transaction keys</span>
<a class="case-link" href="#case-{i}" aria-label="Link to credit 0{i}">Link to 0{i}</a></div>
</div>""")
    return f"""<section id="nine" aria-labelledby="nine-title">
<div class="edition">13–14 Dec 2026 UTC &nbsp; / &nbsp; 120 sampled blocks</div>
<h1 id="nine-title">Nine credits showed $10.00.<br>Only one reached $10.</h1>
<p>Of 2,608 USDC balance increases, nine rounded to $10.00. All nine met a <b>10 USDC</b> minimum.
Only one met a <b>10 USD</b> minimum at the recorded <a href="https://www.coingecko.com/en/coins/usd-coin">CoinGecko</a> price.</p>
<fieldset><legend>Choose a credit to check the $10 rule</legend>
<noscript>For #case-6 choose 06 below. For #flow-7 choose 07 and expand the first line. JavaScript selects linked credits automatically.</noscript>
<div class="picker">{''.join(buttons)}<div class="proof" aria-live="polite">{''.join(cases)}</div></div>
</fieldset>
<p class="split-link"><a href="#flow-7">Trace 07</a> · One account fell by 10.045 USDC. Why did this owner gain only 10?
<a href="#flow-8">Compare 08</a></p>
<p class="method">Seven owners, nine credits. Each credit is one owner’s net increase in one transaction.
Prices were at most five minutes old. The display rounds half up to cents. The test uses the full value.
This sample cannot establish a network-wide rate.</p>
<div class="next"><a class="primary" href="followup.html#all-10-5">Check all 2,608 credits →</a>
<a href="rollup.html">16 credits show $0.00. Why do they total $0.04?</a>
<a href="nine.svg">View chart</a><a download href="nine.png">Save PNG</a>
<a download href="nine.csv">Nine rows (CSV)</a><a href="replication.json">Source data</a><a href="#original">Earlier study ↓</a></div>
</section>
<script>
(() => {{
  const panel = document.getElementById('nine');
  const radios = [...panel.querySelectorAll('input[type=radio]')];
  function showCase() {{
    const match = /^#(case|flow)-([1-9])$/.exec(location.hash);
    if (!match) return;
    radios[Number(match[2]) - 1].checked = true;
    if (match[1] === 'flow') {{
      const detail = document.getElementById('flow-' + match[2]);
      detail.open = true;
      detail.querySelector('summary').focus({{preventScroll:true}});
    }}
    panel.querySelector('fieldset').scrollIntoView({{block:'start'}});
  }}
  panel.querySelectorAll('.case-link').forEach(link => {{
    link.addEventListener('click', async event => {{
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      const detail = link.closest('.trace').querySelector('.movement');
      const target = detail.open ? '#' + detail.id : link.hash;
      if (/^https?:$/.test(location.protocol)) history.replaceState(null, '', target);
      const url = '{margin.PUBLIC}' + target;
      try {{
        await navigator.clipboard.writeText(url);
        link.textContent = 'Copied link to 0' + target.slice(-1);
        setTimeout(() => {{link.textContent = 'Copy link to 0' + target.slice(-1);}}, 2400);
      }} catch {{
        window.prompt('Copy this public link', url);
      }}
    }});
    link.href = '{margin.PUBLIC}' + link.hash;
    link.textContent = 'Copy link to 0' + link.hash.slice(-1);
    link.removeAttribute('aria-label');
  }});
  radios.forEach((radio, i) => radio.addEventListener('change', () => {{
    if (/^https?:$/.test(location.protocol)) history.replaceState(null, '', '#case-' + (i+1));
  }}));
  panel.querySelectorAll('.split-link a').forEach(link => {{
    link.addEventListener('click', event => {{
      if (link.hash !== location.hash || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      showCase();
    }});
  }});
  window.addEventListener('hashchange', showCase);
  if (document.readyState === 'complete') showCase();
  else window.addEventListener('load', showCase, {{once:true}});
}})();
</script>"""
