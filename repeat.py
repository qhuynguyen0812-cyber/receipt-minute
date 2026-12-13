"""Compare omissions across two December 12 samples and an earlier-day check."""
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


def compare(first, second, prior=None):
    samples = [first, second]
    windows = [study.metrics(first)[1], study.metrics(second, study.LATER_SLOTS)[1]]
    if first["blocks"][-1]["time"] >= second["blocks"][0]["time"]:
        raise ValueError("Overlapping time periods")
    if {x[3][0] for x in windows[0]} & {x[3][0] for x in windows[1]}:
        raise ValueError("Repeated transaction across periods")
    if prior is not None:
        earlier = study.metrics(prior, study.PRIOR_SLOTS)[1]
        if prior["blocks"][-1]["time"] >= first["blocks"][0]["time"]:
            raise ValueError("Overlapping time periods")
        seen = {r[3][0] for rows in windows for r in rows}
        if any(r[3][0] in seen for r in earlier):
            raise ValueError("Repeated transaction across periods")
        samples.append(prior)
        windows.append(earlier)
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
        # Rows are already sorted by descending unrounded dollar value.
        rest = baseline[1:]
        residual = ratio(sum(x[0] for x in rest if x[0] >= 1), sum(x[0] for x in rest))
        age = max(1000 * b["time"] - b["reference"]["at_ms"] for b in blocks)
        boundary = []
        for usd, amount, listed, (sig, owner), block in rows:
            for cutoff in (1, 100):
                if (amount >= cutoff) != (usd >= cutoff):
                    boundary.append(dict(amount=rm.fixed(amount), cutoff=cutoff, usd=rm.fixed(usd),
                                         sig=sig, owner=owner, listed=listed, slot=block["slot"],
                                         price=block["reference"]["usd"], at=rm.utc(block["reference"]["at_ms"]/1000)))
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
        output.append(dict(max_age=(age + 999) // 1000, residual=residual, boundary=boundary,
                           date=rm.utc(blocks[0]["time"])[:10], start=rm.utc(blocks[0]["time"])[11:19], end=rm.utc(blocks[-1]["time"])[11:19],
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
    label = ("First sample", "Later sample", "Prior-day check")[i]
    evidence = ("sample", "second", "prior")[i]
    day = win["date"][8:10]
    return f"""<section class="window"><div class="stamp">{label} · {day} Dec</div>
    <h2>{win['start'][:5]}–{win['end'][:5]} UTC</h2>
    <p class="source">{win['tx']:,} transactions · misses in {win['affected']} blocks</p>
    {''.join(panels)}
    <details class="proof"><summary>Inspect missed credits</summary><div class="entries"></div></details>
    <p class="source">Slots {win['first']:,}–{win['last']:,}<br>
    Oldest price: {win['max_age']:,} s before block<br>
    <a href="{evidence}.json">Evidence JSON</a> ·
    <a href="{escape(win['source'])}">CoinGecko prices</a></p></section>"""


def sample_windows():
    return tuple(json.loads(study.DATA.with_name(name + ".json").read_bytes())
                 for name in ("sample", "second", "prior"))


def finding(windows):
    parts = []
    for win in windows:
        all_credits, dollar = win["stats"]["all"], win["stats"]["dollar"]
        parts.append(f"""<div><b>{dollar['value_share']}</b>
        <span>{dollar['count']} of {all_credits['count']} misses</span>
        <span>{win['date'][8:10]} Dec · {win['start'][:5]} UTC</span></div>""")
    first = windows[0]["stats"]
    total = sum(w["stats"]["all"]["population"] for w in windows)
    size = sum(w["stats"]["all"]["count"] for w in windows)
    kept = sum(w["stats"]["dollar"]["count"] for w in windows)
    return f"""<aside class="finding" aria-label="Solana USDC study">
    <div class="eyebrow">Solana USDC · {len(windows) * 24} sampled blocks · December 2026</div>
    <h2>Which credits would a wallet search miss?</h2>
    <p>Checking transaction keys alone missed {size} of {total:,} owner balance increases. Review the {kept} worth at least $1 first.
    Here’s how much of the missed value that covers in each sample.</p>
    <div class="figures">{''.join(parts)}</div>
    <a href="repeat.html">Compare samples and inspect transactions →</a>
    <a href="study.html">Explore the first 24 blocks →</a>
    <details><summary>What counts as a miss?</summary>
    <p>A credit is a net USDC increase for an owner in one successful transaction.
    We flag it when the owner is absent from the transaction keys. The funds still arrived.
    In the first sample, the lookup missed {first['all']['count']} of {first['all']['population']} increases overall
    and {first['dollar']['count']} of {first['dollar']['population']} worth at least $1.
    Keep every entry for reconciliation. Dollar values use <a href="https://www.coingecko.com/en/coins/usd-coin">CoinGecko</a> prices.</p></details></aside>"""


def cutoffs(windows):
    entries = []
    for win in windows:
        for e in win["boundary"]:
            link = f"https://explorer.solana.com/tx/{e['sig']}"
            entries.append(f"""<li><a href="{link}">Slot {e['slot']:,} ↗</a>
            · {e['amount']} USDC at ${e['price']} <br>
            Recorded value ${e['usd']} · cutoff ${e['cutoff']}<br>
            CoinGecko observation {e['at']} · owner {'listed' if e['listed'] else 'absent'}
            <code>{e['owner']}</code></li>""")
    return f"""<details id="par"><summary>What if 1 USDC always equaled $1?</summary>
    <p>Across all credits, {len(entries)} decisions change at the $1 or $100 cutoffs.
    Each record compares its unrounded market value with the token amount at parity.
    Inclusion in the transaction keys is a separate check.</p><ol>{''.join(entries)}</ol></details>"""


def queue_totals(windows):
    """Pool credits, never percentages or rounded dollars, across the sampled blocks."""
    records = [row for win in windows for row in win["records"]]
    total = sum((Decimal(row["value"]) for row in records), Decimal(0))
    result = {}
    for key in VIEWS:
        kept = [Decimal(row["value"]) for row in records if key in row["views"]]
        value = sum(kept, Decimal(0))
        result[key] = {
            "count": len(kept), "size": len(records), "share": ratio(value, total),
            "outside": f"${total - value:,.2f}",
        }
    return result


def queue_panel(windows):
    tiles = []
    for key, stats in queue_totals(windows).items():
        tiles.append(f"""<div class="totals" data-queue="{key}"{'' if key == 'dollar' else ' hidden'}>
        <div><strong>{stats['count']} of {stats['size']}</strong>misses kept</div>
        <div><strong>{stats['share']}</strong>of missed value kept</div>
        <div><strong>{stats['outside']}</strong>outside this queue</div></div>""")
    return "".join(tiles)


def render(first, second, prior):
    pair, windows = compare(first, second, prior)
    stats = [w["stats"] for w in windows]
    def diff(key):
        return ", ".join(str(w["all"]["count"] - w[key]["count"]) for w in stats)
    buttons = "".join(
        f'<label><input type="radio" name="view" value="{k}"{" checked" if k == "dollar" else ""}><span>{v}</span></label>'
        for k, v in VIEWS.items())
    template = (study.ROOT / "repeat.html").read_text("utf8")
    prior_age = windows[-1]["max_age"]
    if any(6 * w["dollar"]["count"] >= w["all"]["count"] or
           Decimal(w["dollar"]["value_share"].rstrip("%")) <= 99 for w in stats):
        raise ValueError("The sample no longer supports the headline")
    middle = [Decimal(e["value"]) for win in windows for e in win["records"]
              if "dollar" in e["views"] and "hundred" not in e["views"]]
    params = dict(style="\n".join((study.ROOT / f"{n}.css").read_text("utf8") for n in ("report", "study")),
                  boundary=cutoffs(windows), age=f"{prior_age:,}", residual=", ".join(w["residual"] for w in windows),
                  controls=buttons, queue=queue_panel(windows), cards="".join(card(w, i) for i, w in enumerate(windows)),
                  pair="".join(f"<code>{x}</code>" for x in pair), repeats=diff("omit"),
                  difference=f"${sum(middle):,.2f}", fewer=str(len(middle)),
                  remaining=", ".join(w["omit"]["value_share"] for w in stats),
                  data=json.dumps([w["records"] for w in windows], separators=(",", ":")).replace("<", r"\u003c"))
    for key, value in params.items():
        template = template.replace("{{" + key + "}}", value)
    return template


if __name__ == "__main__":
    path = study.DATA
    page = render(*sample_windows())
    path.with_name("repeat.html").write_bytes(page.encode("utf8"))
