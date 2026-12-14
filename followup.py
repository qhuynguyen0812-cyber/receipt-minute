"""Generate a standalone review of the fixed 120-block replication."""
from decimal import Decimal, localcontext
import json
from fractions import Fraction
from pathlib import Path

import replication as study

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "demo" / "followup.html"


def exact(value):
    with localcontext() as ctx:
        ctx.prec = 80
        d = Decimal(value.numerator) / value.denominator
        if d.as_integer_ratio() != (value.numerator, value.denominator):
            raise ValueError("The decimal cannot be shown exactly")
        return format(d, "f")


def build():
    sample = json.loads(study.DATA.read_bytes())
    rows = study.read_sample(sample, json.loads(study.PLAN.read_bytes()))
    old = study.earlier_owners()
    if len(old) != 1:
        raise ValueError("Revisit the original-owner comparison")
    lookup = {(b["slot"], c["signature"], c["owner"]): (c["raw"], b["reference"]["usd"])
              for b in sample["blocks"] for c in b["credits"]}
    cases, views = {}, {}
    for key, missed, excluded in [("missed", True, ()), ("other", True, old), ("all", False, ())]:
        for floor in (1, 10, 100):
            for minutes in (3, 4, 5):
                fresh = [r for r in rows if r[1] <= minutes * 60_000]
                total = sum(1 for _, _, (_, who), _, listed in rows
                            if who not in excluded and not (listed and missed))
                result = study.compare(fresh, floor, missed_only=missed, exclude=excluded)
                result["deferred"] = total - result["eligible"]
                ids = []
                for slot, age, (sig, owner), amount, listed in result.pop("differences"):
                    raw, price = lookup[slot, sig, owner]
                    uid = f"{slot}/{sig}/{owner}"
                    if uid not in cases:
                        cases[uid] = dict(id=len(cases), slot=slot, sig=sig, owner=owner,
                                          price=price, usd=exact(amount), age=age, listed=listed,
                                          original=owner in old, tokens=exact(Fraction(int(raw), 10**6)))
                    ids.append(cases[uid]["id"])
                views[f"{key}-{floor}-{minutes}"] = dict(**result, ids=ids)
    return {"views": views, "cases": list(cases.values())}


def render():
    template = (ROOT / "followup.html").read_text(encoding="utf-8")
    data = build()
    default = data["views"]["missed-10-5"]
    if (default["eligible"], default["rounded"], default["exact"],
            default["distinct_owners_affected"]) != (683, 101, 99, 2):
        raise ValueError("Revise the introduction before changing the sample")
    if any(item["age"] % 1000 for item in data["cases"]):
        raise ValueError("Show fractional seconds for this sample")
    payload = json.dumps(data, separators=(",", ":"), allow_nan=False).replace("<", r"\u003c")
    return template.replace("@@DATA@@", payload)


if __name__ == "__main__":
    OUT.write_text(render(), encoding="utf-8", newline="\n")
