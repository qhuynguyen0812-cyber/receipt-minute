"""Build a self-contained comparison of token units, displayed cents and exact USD."""
from decimal import Decimal, ROUND_HALF_UP
import json

import holdout
import receipt_minute as rm
import study

LEVELS = (1, 10, 20, 100, 500, 1000)
CENT = Decimal("0.01")
SOURCES = (
    ("prior", study.PRIOR_SLOTS),
    ("sample", study.SLOTS),
    ("second", study.LATER_SLOTS),
    ("holdout", holdout.SLOTS),
)


def display(value):
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def rows_for(samples):
    """One row per owner and signature. Keep all four windows auditable."""
    rows, seen = [], set()
    previous_time = 0
    for name, slots in SOURCES:
        sample = samples[name]
        _, entries = study.metrics(sample, slots)
        blocks = sample["blocks"]
        if blocks[0]["time"] <= previous_time:
            raise ValueError("Time windows overlap")
        previous_time = blocks[-1]["time"]
        if any(b["reference"]["at_ms"] > b["time"] * 1000 for b in blocks):
            raise ValueError("A quote comes after the block")
        signatures = {row[3][0] for row in entries}
        if seen & signatures:
            raise ValueError("Transaction repeated across windows")
        seen.update(signatures)
        for usd, amount, listed, (sig, owner), block in entries:
            quote = block["reference"]
            rows.append((amount, display(usd), usd, dict(
                usdc=rm.fixed(amount), cents=rm.fixed(display(usd)), usd=rm.fixed(usd),
                price=quote["usd"], listed=listed, owner=owner, tx=sig, source=name,
                slot=block["slot"], time=rm.utc(block["time"]),
                at=rm.utc(quote["at_ms"] / 1000),
                age_ms=block["time"] * 1000 - quote["at_ms"],
            )))
    return rows


def summarize(rows, level, max_age_ms=None):
    """Keep every disagreement, including cases that offset each other in counts."""
    totals = [0, 0, 0]
    trace = []
    deferred = 0
    for amount, cents, usd, record in rows:
        if max_age_ms is not None and record["age_ms"] > max_age_ms:
            deferred += 1
            continue
        flags = [amount >= level, cents >= level, usd >= level]
        for n, passed in enumerate(flags):
            totals[n] += passed
        if not all(flags) and any(flags):
            trace.append(dict(record, passes=flags))
    trace.sort(key=lambda item: (item["slot"], item["tx"], item["owner"]))
    return dict(count=len(rows) - deferred, deferred=deferred, totals=totals, trace=trace)


def datasets():
    holdout.load()  # Match the fixed sampling plan used by the separate follow-up.
    samples = {n: json.loads(study.DATA.with_name(n + ".json").read_bytes()) for n, _ in SOURCES}
    rows = rows_for(samples)
    groups = {"missed": [r for r in rows if not r[3]["listed"]], "all": rows}
    return {
        f"{name}-{minutes}": {
            str(n): summarize(group, n, minutes * 60_000) for n in LEVELS
        }
        for name, group in groups.items()
        for minutes in (75, 5)
    }


def render():
    raw = json.dumps(datasets(), ensure_ascii=True, separators=(",", ":")).replace("<", r"\u003c")
    template = (study.ROOT / "cutoffs.html").read_text(encoding="utf-8")
    if template.count("__CUTS__") != 1:
        raise ValueError("Missing or repeated dataset marker")
    return template.replace("__CUTS__", raw)


if __name__ == "__main__":
    study.DATA.with_name("cutoffs.html").write_text(render(), encoding="utf-8", newline="\n")
