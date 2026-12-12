"""Build a second-window check of the owner-key finding from two saved files."""
from collections import Counter
from decimal import Decimal
from html import escape
import json
from urllib.parse import urlsplit

import receipt_minute as rm
import study

VIEWS = {"dollar": "At least $1", "all": "All credits", "hundred": "At least $100", "omit": "Without two repeat owners"}


def leading_owners(rows):
    counts = Counter(row[3][1] for row in rows if not row[2])
    return sorted(counts, key=lambda k: (-counts[k], k))[:2]


def ratio(n, total):
    return f"{100 * Decimal(n) / total:.2f}%" if total else "No baseline"


def compare(first, second):
    samples = [first, second]
    windows = [study.metrics(first)[1], study.metrics(second, study.LATER_SLOTS)[1]]
    if first["blocks"][-1]["time"] >= second["blocks"][0]["time"]:
        raise ValueError("Overlapping time periods")
    if {x[3][0] for x in windows[0]} & {x[3][0] for x in windows[1]}:
        raise ValueError("Repeated transaction across periods")
    pair = leading_owners(windows[0])
    output = []
    for sample, rows in zip(samples, windows):
        blocks = sample["blocks"]
        source = sample["sources"]["chart"]
        url = urlsplit(source)
        if (url.scheme, url.netloc, url.path) != ("https", "api.coingecko.com", "/api/v3/coins/usd-coin/market_chart/range"):
            raise ValueError("Unexpected source")
        baseline = [x for x in rows if not x[2]]
        total = sum(x[0] for x in baseline)
        views = study.selections(rows)
        views["omit"] = [x for x in rows if x[3][1] not in pair]
        stats = {}
        for view in VIEWS:
            chosen = views[view]
            missed = [x for x in chosen if not x[2]]
            value = sum((x[0] for x in missed), Decimal(0))
            stats[view] = dict(count=len(missed), population=len(chosen),
                               dollars=f"{value:,.2f}", count_share=ratio(len(missed), len(baseline)),
                               value_share=ratio(value, total), incidence=ratio(len(missed), len(chosen)))
        records = []
        for usd, amount, _, (signature, owner), block in baseline:
            ref = block["reference"]
            records.append(dict(sig=signature, owner=owner, slot=block["slot"], usdc=f"{amount:,.6f}",
                                value=rm.fixed(usd), price=ref["usd"], time=rm.utc(block["time"])[11:19],
                                priced=rm.utc(ref["at_ms"] / 1000)[11:19],
                                views=[k for k in VIEWS if k == "all" or
                                       (k == "dollar" and usd >= 1) or (k == "hundred" and usd >= 100)
                                       or (k == "omit" and owner not in pair)]))
        output.append(dict(start=rm.utc(blocks[0]["time"])[11:19], end=rm.utc(blocks[-1]["time"])[11:19],
                           first=blocks[0]["slot"], last=blocks[-1]["slot"], source=source,
                           tx=sum(b["transactions"] for b in blocks), stats=stats, records=records,
                           affected=len({x[4]["slot"] for x in baseline})))
    return pair, output


def card(win, i):
    def bar(label, amount, share, color):
        return f"""<div class="measure"><div><span>{label}</span><b>{share}</b></div>
        <div class="track"><div style="width:{share};background:{color}"></div></div><p>{amount}</p></div>"""
    whole = win["stats"]["all"]
    panels = []
    for k, stats in win["stats"].items():
        count = f'{stats["count"]} of {whole["count"]} missed credits'
        value = f'${stats["dollars"]} of ${whole["dollars"]} missed'
        panels.append(f"""<div data-view="{k}"{'' if k == 'dollar' else ' hidden'}>
        {bar('Count kept', count, stats['count_share'], '#bc4e22')}
        {bar('USD value kept', value, stats['value_share'], '#21625b')}
        <p class="relative">Among all {stats['population']} qualifying credits, the key lookup missed
        <b>{stats['count']} ({stats['incidence']})</b>.</p></div>""")
    return f"""<section class="window"><div class="stamp">Window {i+1} &nbsp; / &nbsp; 24 blocks</div>
    <h2>{win['start'][:5]}–{win['end'][:5]} UTC</h2>
    <p class="source">{win['tx']:,} transactions · misses in {win['affected']} blocks</p>
    {''.join(panels)}
    <details class="proof"><summary>Inspect missed credits</summary><div class="entries"></div></details>
    <p class="source">Slots {win['first']:,}–{win['last']:,}<br>
    <a href="{'sample' if i == 0 else 'second'}.json">Evidence JSON</a> ·
    <a href="{escape(win['source'])}">CoinGecko prices</a></p></section>"""


def render(first, second):
    pair, windows = compare(first, second)
    both = [w["stats"] for w in windows]
    def diff(key):
        return " and ".join(str(w["all"]["count"] - w[key]["count"]) for w in both)
    buttons = "".join(
        f'<label><input type="radio" name="view" value="{k}"{" checked" if k == "dollar" else ""}><span>{v}</span></label>'
        for k, v in VIEWS.items())
    template = (study.ROOT / "repeat.html").read_text("utf8")
    params = dict(style="\n".join((study.ROOT / f"{n}.css").read_text("utf8") for n in ("report", "study")),
                  controls=buttons, cards="".join(card(w, i) for i, w in enumerate(windows)),
                  pair="".join(f"<code>{x}</code>" for x in pair), repeats=diff("omit"),
                  shares=" and ".join(w["dollar"]["value_share"] for w in both),
                  remaining=" and ".join(w["omit"]["value_share"] for w in both),
                  counts=" and ".join(w["dollar"]["count_share"] for w in both),
                  data=json.dumps([w["records"] for w in windows], separators=(",", ":")).replace("<", r"\u003c"))
    for key, value in params.items():
        template = template.replace("{{" + key + "}}", value)
    return template


if __name__ == "__main__":
    path = study.DATA
    page = render(json.loads(path.read_bytes()), json.loads(path.with_name("second.json").read_bytes()))
    path.with_name("repeat.html").write_bytes(page.encode("utf8"))
