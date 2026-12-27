#!/usr/bin/env python3
"""Van Westendorp price sensitivity (standard library only).
Read a selected run's results.json or an observed-survey CSV.
The four columns are too_cheap, cheap, expensive, too_expensive.
CSV prices and --price use decimal dots and optional comma grouping by default.
Use --decimal comma for decimal commas and optional dot grouping. Quote CSV
fields containing commas. JSON numbers always use standard JSON syntax.
Requires explicit currency and source type on the CLI. At least five complete,
positive, ordered observations are required for computation, not validation.
Uses original intersection convention (PMC = too cheap / not cheap,
PME = not expensive / too expensive, OPP = too cheap / too expensive,
IPP = cheap / expensive). Results are interpolated approximations.
"""

import argparse
import csv
import math
import re
import statistics
import json
import os
import sys

KEYS = ("too_cheap", "cheap", "expensive", "too_expensive")


class PricingError(Exception):
    pass


# Match the whole value before removing grouping separators.
_EXPONENT = r"(?:[eE][+-]?[0-9]+)?"
_NUMBER = {
    "dot": re.compile(
        r"\+?(?:(?:[0-9]+|[1-9][0-9]{0,2}(?:,[0-9]{3})+)(?:\.[0-9]*)?|\.[0-9]+)" + _EXPONENT
    ),
    "comma": re.compile(
        r"\+?(?:[0-9]+|[1-9][0-9]{0,2}(?:\.[0-9]{3})+)(?:,[0-9]+)?" + _EXPONENT
    ),
}


def _f(value, decimal="dot"):
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if isinstance(value, (float, int)) and not isinstance(value, bool):
        number = value
    else:
        text = str(value).strip().removeprefix("$").strip()
        if not _NUMBER[decimal].fullmatch(text):
            raise PricingError(f"invalid price for decimal {decimal} format. Check grouping and --decimal")
        if decimal == "comma":
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
        number = float(text)
    if not 0 < number <= 1e15:
        raise PricingError("price must be finite, positive, and at most 1e15")
    return float(number)


def _prices(values, decimal, location):
    prices = []
    for key, value in zip(KEYS, values):
        try:
            prices.append(_f(value, decimal))
        except PricingError as exc:
            raise PricingError(f"{location}, {key}: {exc}") from exc
    return tuple(prices)


def read(path, decimal="dot"):
    """Read a selected panel or a survey using one declared number format."""
    raw = []
    if path.endswith(".json"):
        with open(path, encoding="utf-8") as fh:
            a = json.load(fh)
        if not isinstance(a, dict) or a.get("source_type") != "simulated" or not a.get("run_id"):
            raise PricingError("select a panel run's results.json")
        for index, row in enumerate(a["price_rows"], 1):
            if not isinstance(row, list) or len(row) != 4:
                raw.append(None)
                continue
            raw.append(_prices(row, "dot", f"panel row {index}"))
    elif path.endswith(".csv"):
        with open(path, newline="", encoding="utf-8-sig") as fh:
            reader = csv.DictReader(fh, strict=True)
            fields = reader.fieldnames or []
            if not set(KEYS).issubset(fields):
                raise PricingError("CSV needs " + ", ".join(KEYS))
            if len(fields) != len(set(fields)):
                raise PricingError("CSV has duplicate column names")
            for row in reader:
                location = f"CSV line {reader.line_num}"
                if None in row:
                    raise PricingError(f"{location}: extra columns. Quote prices containing commas")
                raw.append(_prices((row.get(key) for key in KEYS), decimal, location))
    else:
        raise PricingError("give a selected run results.json or a survey CSV")
    rows, dropped = [], 0
    for r in raw:
        if r is None or any(v is None for v in r) or not (r[0] <= r[1] <= r[2] <= r[3]):
            dropped += 1
            continue
        rows.append(r)
    return rows, dropped


def curves(rows, grid):
    n = float(len(rows))
    tc = [sum(1 for r in rows if r[0] >= p) / n for p in grid]          # too cheap at p (falls)
    ch = [sum(1 for r in rows if r[1] >= p) / n for p in grid]          # a bargain at p (falls)
    ex = [sum(1 for r in rows if r[2] <= p) / n for p in grid]          # expensive at p (rises)
    te = [sum(1 for r in rows if r[3] <= p) / n for p in grid]          # too expensive at p (rises)
    return tc, ch, ex, te


def cross(grid, falling, rising):
    """First price where the rising curve meets the falling one (linear interpolation)."""
    for i in range(1, len(grid)):
        d0 = rising[i - 1] - falling[i - 1]
        d1 = rising[i] - falling[i]
        if d0 <= 0 <= d1 and d1 != d0:
            t = -d0 / (d1 - d0)
            return grid[i - 1] + t * (grid[i] - grid[i - 1])
        if d0 == 0:
            return grid[i - 1]
    return None


def analyse(rows, step=None):
    if len(rows) < 5:
        raise PricingError("need at least 5 complete answers (got %d)" % len(rows))
    if not all(len(r) == 4 and all(isinstance(v, (int,float)) and not isinstance(v, bool) and math.isfinite(v) and 0 < v <= 1e15 for v in r) and list(r) == sorted(r) for r in rows):
        raise PricingError("all price rows must be finite, positive, ordered")
    lo = min(r[0] for r in rows)
    hi = max(r[3] for r in rows)
    if hi == lo:
        raise PricingError("all thresholds identical; no informative price range")
    if step is not None and (not math.isfinite(step) or step <= 0):
        raise PricingError("step must be positive and finite")
    steps = min(2000, max(2, math.ceil((hi - lo) / step))) if step and step >= (hi - lo)/2000 else 400
    grid = [lo + (hi - lo) * i / steps for i in range(steps + 1)]
    tc, ch, ex, te = curves(rows, grid)
    not_cheap = [1 - v for v in ch]
    not_exp = [1 - v for v in ex]
    pts = {
        "PMC": cross(grid, tc, not_cheap),
        "PME": cross(grid, not_exp, te),
        "OPP": cross(grid, tc, te),
        "IPP": cross(grid, ch, ex),
    }
    return {"n": len(rows), "points": pts, "range": [pts["PMC"], pts["PME"]],
            "median": {k: statistics.median(r[i] for r in rows) for i, k in enumerate(KEYS)}}


def report(res, dropped, price=None, currency="USD", source="simulated"):
    m = lambda v: "n/a" if v is None else ("%s %.2f" % (currency, v))
    p = res["points"]
    L = ["# Price sensitivity", "",
         "%d complete answers%s. Source: %s. Use the range to choose prices to test; it does not predict demand." % (
             res["n"], (", %d dropped (incomplete or out of order)" % dropped) if dropped else "", source), "",
         "| point | price | what it means |", "| --- | ---: | --- |",
         "| PMC | %s | below this, too many think it is too cheap to be good |" % m(p["PMC"]),
         "| OPP | %s | as many say too cheap as too expensive: the least resistance |" % m(p["OPP"]),
         "| IPP | %s | as many call it a bargain as call it expensive |" % m(p["IPP"]),
         "| PME | %s | above this, too many say it is too expensive to buy |" % m(p["PME"]), "",
         "**Acceptable range: %s to %s.**" % (m(p["PMC"]), m(p["PME"])), ""]
    md = res["median"]
    L.append("Median answers: too cheap %s, a bargain %s, getting expensive %s, too expensive %s." % (
        m(md["too_cheap"]), m(md["cheap"]), m(md["expensive"]), m(md["too_expensive"])))
    if price is not None and p["PMC"] is not None and p["PME"] is not None:
        where = "inside" if p["PMC"] <= price <= p["PME"] else ("below" if price < p["PMC"] else "above")
        L += ["", "Your current price, %s, is **%s** the acceptable range." % (m(price), where)]
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("source", help="selected run results.json or survey CSV")
    ap.add_argument("--decimal", choices=["dot", "comma"], default="dot",
                    help="decimal separator for survey CSV and --price (default: dot)")
    ap.add_argument("--price", help="your current price, to place it on the range")
    ap.add_argument("--out", help="write the report here (markdown)")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--currency", required=True, help="three-letter currency code used in all inputs")
    ap.add_argument("--source-type", choices=["simulated", "survey"], required=True)
    a = ap.parse_args(argv)
    try:
        if not re.fullmatch(r"[A-Z]{3}", a.currency):
            raise PricingError("currency must be three uppercase letters")
        if a.price is not None:
            a.price = _f(a.price, a.decimal)
            if a.price is None:
                raise PricingError("current price is empty")
        if a.source.endswith(".json"):
            with open(a.source, encoding="utf-8") as fh:
                meta = json.load(fh)
            if a.source_type != "simulated" or meta.get("currency") != a.currency:
                raise PricingError("run source or currency mismatch")
        elif a.source_type != "survey":
            raise PricingError("CSV requires source-type survey")
        rows, dropped = read(a.source, a.decimal)
        res = analyse(rows)
    except (PricingError, csv.Error, OSError, ValueError, TypeError, KeyError, AttributeError) as e:
        print("error: %s" % e, file=sys.stderr)
        return 2
    if a.json:
        print(json.dumps(dict(res, dropped=dropped, currency=a.currency, source_type=a.source_type), indent=1))
        return 0
    text = report(res, dropped, a.price, a.currency, a.source_type)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as fh:
            fh.write(text)
        print("wrote %s" % a.out)
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
