"""Compare two rounding policies on the frozen Solana replication. Offline only."""
import argparse
import csv
from fractions import Fraction
from io import StringIO
import json
from pathlib import Path

from followup import exact
import replication

ROOT = Path(__file__).resolve().parent


def cents(amount):
    """Round a nonnegative, exact USD amount half up to cents."""
    if not isinstance(amount, Fraction) or amount < 0:
        raise ValueError("Expected an exact nonnegative dollar value")
    return (amount * 100 + Fraction(1, 2)) // 1


def prefixes(records):
    total, printed, steps = Fraction(0), 0, []
    for slot, sig, age_ms, tokens, price, amount in records:
        if not 0 <= age_ms <= 300000 or amount <= 0 or tokens * Fraction(price) != amount:
            raise ValueError("Cannot reproduce the credit from a fresh price")
        printed += cents(amount)
        total += amount
        steps.append(dict(slot=slot, sig=sig, age=age_ms, tokens=exact(tokens),
                          price=price, usd=exact(amount), shown=cents(amount),
                          subtotal=exact(total), printed=printed, once=cents(total)))
    return steps


def groups(sample, plan):
    events = replication.read_sample(sample, plan)
    lookup = {(b["slot"], c["signature"], c["owner"]):
              (Fraction(int(c["raw"]), 1000000), b["reference"]["usd"])
              for b in sample["blocks"] for c in b["credits"]}
    by_owner = {}
    for slot, age, (sig, owner), amount, _ in events:
        tokens, price = lookup[slot, sig, owner]
        by_owner.setdefault(owner, []).append((slot, sig, age, tokens, price, amount))
    # The saved within-block order is for replay only, not a claim of execution order.
    return [dict(id=i, owner=key, rows=prefixes(by_owner[key]))
            for i, key in enumerate(sorted(by_owner), start=1)]


def difference(group):
    end = group["rows"][-1]
    return end["once"] - end["printed"]


def population(data):
    repeated = [g for g in data if len(g["rows"]) > 1]
    gaps = [difference(g) for g in repeated]
    return (sum(len(g["rows"]) for g in data), len(data), len(repeated),
            sum(v > 0 for v in gaps), sum(v < 0 for v in gaps),
            sum(max(0, v) for v in gaps), sum(min(0, v) for v in gaps),
            sum(g["rows"][-1]["printed"] == 0 and difference(g) > 0 for g in repeated))


def export(data):
    out = StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["owner_id", "credits", "sum_shown_cents", "once_per_owner_cents",
                     "once_minus_shown_cents", "zero_cent_rows"])
    for group in data:
        rows = group["rows"]
        writer.writerow([group["id"], len(rows), rows[-1]["printed"], rows[-1]["once"],
                         difference(group), sum(r["shown"] == 0 for r in rows)])
    return out.getvalue()


def render(data):
    if population(data) != (2608, 962, 212, 42, 32, 74, -53, 4):
        raise ValueError("Recheck the published population and direction counts")
    for i, count, shown, once in ((357, 16, 0, 4), (911, 206, 1622, 1646), (716, 168, 1111, 1098)):
        g = data[i-1]
        end = g["rows"][-1]
        if (g["id"], len(g["rows"]), end["printed"], end["once"]) != (i, count, shown, once):
            raise ValueError("Recheck the example links and captions")
    cases = [g for g in data if len(g["rows"]) > 1]
    encoded = json.dumps(cases, separators=(",", ":")).replace("<", r"\u003c")
    template = (ROOT / "rollup.html").read_text(encoding="utf8")
    if template.count("<!--DATA-->") != 1:
        raise ValueError("Missing unique data slot")
    return template.replace("<!--DATA-->", encoded)


def verify_example(sample, group):
    """Recheck only the four sampled blocks for the sixteen-credit example."""
    from time import sleep
    import study
    import requests
    slots = {r["slot"] for r in group["rows"]}
    blocks = [b for b in sample["blocks"] if b["slot"] in slots]
    if len(blocks) != 4 or len(group["rows"]) != 16:
        raise ValueError("Unexpected example")
    with requests.Session() as session:
        if study.rm.rpc(session, "getGenesisHash", []) != study.GENESIS:
            raise ValueError("Expected Solana mainnet")
        for block in blocks:
            slot = block["slot"]
            sleep(1)
            raw = study.rm.rpc(session, "getBlock", [slot, study.OPTIONS])
            if study.summarize(slot, raw) != {k: v for k, v in block.items() if k != "reference"}:
                raise ValueError(f"Saved credit data differs at slot {slot}")
            print(f"Matched finalized slot {slot}")
    print("Historical prices come from the saved CoinGecko observations.")


def build(verify=False):
    sample = json.loads(replication.DATA.read_bytes())
    data = groups(sample, json.loads(replication.PLAN.read_bytes()))
    page = render(data)
    if verify:
        verify_example(sample, data[356])
    (ROOT / "demo/rollup.csv").write_bytes(export(data).encode("utf8"))
    (ROOT / "demo/rollup.html").write_bytes(page.encode("utf8"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-example", action="store_true", help="Re-read four finalized Solana blocks")
    build(parser.parse_args().verify_example)
