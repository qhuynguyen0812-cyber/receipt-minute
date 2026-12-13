"""Audit the $10 result from four saved samples with standard-library arithmetic."""
from fractions import Fraction
import json
from pathlib import Path

DATA = Path(__file__).resolve().parent / "demo"
WINDOWS = ("prior", "sample", "second", "holdout")
LIMITS = (5, 15, 30, 45, 50, 51, 52, 75)


def read_rows(directory=DATA):
    seen = set()
    for name in WINDOWS:
        sample = json.loads((directory / (name + ".json")).read_bytes())
        for block in sample["blocks"]:
            quote = block["reference"]
            age = block["time"] * 1000 - quote["at_ms"]
            price = Fraction(quote["usd"])
            if age < 0 or price <= 0:
                raise ValueError("Expected a positive historical observation")
            for item in block["credits"]:
                key = (item["signature"], item["owner"])
                if key in seen:
                    raise ValueError("Repeated owner credit")
                seen.add(key)
                if item["listed"] is False:
                    usd = int(item["raw"]) * price / 1_000_000
                    yield name, age, key, usd


def summarize(rows, minutes):
    included = [(key, usd) for _, age, key, usd in rows if age <= minutes * 60_000]
    # For positive amounts, 9.995 rounds half up to 10.00. Compare as a fraction.
    rounded = {key for key, usd in included if usd >= Fraction(9995, 1000)}
    exact = {key for key, usd in included if usd >= 10}
    return len(included), len(rounded), len(exact), rounded - exact


def report(rows):
    print("Max age (min) | Eligible | Deferred | Cents | Exact | Differences")
    for minutes in LIMITS:
        n, cents, exact, extra = summarize(rows, minutes)
        print(f"{minutes:13} | {n:8} | {len(rows)-n:8} | {cents:5} | {exact:5} | {len(extra):11}")
    print()
    for name in WINDOWS:
        sample = [row for row in rows if row[0] == name]
        n, _, _, _ = summarize(sample, 5)
        print(f"{name} at 5 minutes: {n}/{len(sample)} eligible")
    print()
    extra = summarize(rows, 75)[3]
    owners = {owner for _, owner in extra}
    print(f"Disagreements at 75 minutes: {len(extra)} credits for {len(owners)} owner(s)")
    for _, age, key, usd in sorted(rows, key=lambda row: row[1]):
        if key in extra:
            print(f"{key[0]}  age {age} ms  USD {usd}")
    rest = [row for row in rows if row[2][1] not in owners]
    n, cents, exact, _ = summarize(rest, 75)
    print(f"Removing every credit to those owners: {n} eligible, {cents} rounded, {exact} exact")


if __name__ == "__main__":
    report(list(read_rows()))
