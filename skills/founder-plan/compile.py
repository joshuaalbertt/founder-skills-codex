#!/usr/bin/env python3
"""Compile an explicitly selected business workspace and optional panel run.

A financial projection is not validation. No network, external dependencies,
or execution of text from project documents. Python 3.10+.
"""
import argparse
import importlib.util
import json
import math
from pathlib import Path
import sys

SECTIONS = [
    ("summary.md", "Summary"), ("board.md", "Board review"),
    ("competitors.md", "Competition"), ("pricing.md", "Pricing"),
    ("offer.md", "Offer"), ("cfo.md", "Financial assumptions and results"),
    ("marketing.md", "Marketing"), ("brand.md", "Brand"),
    ("ops.md", "Operations"), ("launch.md", "Launch"),
    ("market-evidence.md", "Real-world evidence (user-provided; not independently verified)"),
]


def _finance():
    path = Path(__file__).resolve().parent.parent / "founder-cfo" / "unit_economics.py"
    spec = importlib.util.spec_from_file_location("founder_unit_economics", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def read(path):
    return path.read_text(encoding="utf-8").strip() if path.is_file() else None


def verdict(directory, panel_dir=None):
    d = Path(directory)
    raw = read(d / "numbers.json")
    checks, numbers, panel = [], None, None
    if raw:
        numbers = _finance().analyse(json.loads(raw))
        a = numbers
        checks.extend([
            (a["contribution"] > 0, "Positive contribution per billable unit"),
            (a["year1_profit"] > 0, "Positive first-year operating profit"),
        ])
        cap = a["capacity_per_day"]
        if cap is not None:
            checks.append((a["breakeven_per_day"] <= cap, "Break-even within daily capacity"))
            checks.append((a["peak_per_day"] <= cap, "Planned and ramp volumes within capacity"))
    if panel_dir is not None:
        pd = Path(panel_dir)
        raw_panel = read(pd / "results.json")
        if not raw_panel:
            raise ValueError("selected panel run has no results.json")
        panel = json.loads(raw_panel)
        if panel.get("source_type") != "simulated" or not panel.get("run_id"):
            raise ValueError("selected results are not a versioned simulation")
        if numbers and panel.get("currency") != numbers["currency"]:
            raise ValueError("panel and financial currencies do not match")
        if not (type(panel.get("answered")) is int and type(panel.get("buys")) is int and
                type(panel.get("dealt")) is int and 0 <= panel["buys"] <= panel["answered"] <= panel["dealt"] and panel["answered"] > 0):
            raise ValueError("invalid panel counts")
    status = "Incomplete" if numbers is None else ("Projection passes checks" if all(ok for ok, _ in checks) else "Projection needs review")
    return status, checks, numbers, panel


def compile_plan(directory, panel_dir=None):
    d = Path(directory)
    status, checks, a, panel = verdict(d, panel_dir)
    lines = ["# Business plan", "", "**Financial status: %s**" % status,
             "**Market validation: not established by this compiler.**",
             "Financial projections depend on supplied assumptions; simulated responses do not establish demand.", ""]
    for ok, label in checks:
        lines.append("- %s: %s" % ("PASS" if ok else "REVIEW", label))
    if a:
        be = a["breakeven_per_day"]
        margin = a["margin_at_plan"]
        lines += ["", "Currency: " + a["currency"], "", "| Key number | Projection |", "| --- | ---: |",
                  "| Contribution per unit | %.2f |" % a["contribution"],
                  "| Margin at planned volume | %s |" % ("n/a" if margin is None else "%.1f%%" % (100 * margin)),
                  "| Break-even units/day (average) | %s |" % ("not reached" if math.isinf(be) else "%.2f" % be),
                  "| Break-even units/month (rounded up) | %s |" % ("not reached" if math.isinf(be) else math.ceil(be * a["days_per_month"])),
                  "| Year 1 operating profit | {:,.0f} |".format(a["year1_profit"]),
                  "| Startup costs | {:,.0f} |".format(a["startup"]),
                  "| Year 1 after startup costs | {:,.0f} |".format(a["year1_after_startup"]),
                  "| Estimated cash needed | {:,.0f} |".format(a["cash_needed"]),
                  "| Startup payback month | %s |" % (a["payback_month"] if a["payback_month"] is not None else "not in year 1")]
    if panel:
        lines += ["", "## Selected simulated panel", "", "Run: " + panel["run_id"],
                  "%d of %d respondents buy (%d originally dealt). This is not a conversion forecast." % (panel["buys"], panel["answered"], panel["dealt"])]
        report = read(Path(panel_dir) / "results.md")
        if report:
            lines += ["", report]
    else:
        lines += ["", "No panel run selected. No simulated demand evidence is assumed."]
    missing = []
    for fname, heading in [("idea.md", "Business idea")] + SECTIONS:
        section = read(d / fname)
        if fname == "cfo.md" and section:
            raw_numbers = read(d / "numbers.json")
            expected = _finance().input_sha256(json.loads(raw_numbers)) if raw_numbers else None
            if not expected or ("Input SHA256: " + expected) not in section.splitlines():
                lines += ["", "WARNING: cfo.md does not match current numbers.json or lacks a verified input fingerprint. Omitted; re-run the CFO calculator."]
                section = None
        if section:
            lines += ["", "## " + heading, "", section]
        else:
            missing.append(fname)
    if missing:
        lines += ["", "## Missing inputs", ""] + ["- " + x for x in missing]
    lines += ["", "Before spending, verify the assumptions, actual buyer behavior, quotes, taxes and regulatory obligations. No investment, legal or tax advice.", ""]
    return status, "\n".join(lines)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dir", required=True, help="chosen business workspace's founder directory")
    p.add_argument("--panel-dir", help="explicit run directory, never auto-select old data")
    p.add_argument("--check", action="store_true")
    p.add_argument("--out", help="default: <dir>/business-plan.md")
    a = p.parse_args(argv)
    try:
        d = Path(a.dir)
        if not d.is_dir():
            raise ValueError("business workspace does not exist")
        status, markdown = compile_plan(d, a.panel_dir)
        if a.check:
            print(status)
            return 0 if status == "Projection passes checks" else 1
        out = Path(a.out) if a.out else d / "business-plan.md"
        out.write_text(markdown, encoding="utf-8")
        print("%s. Wrote %s" % (status, out))
        return 0
    except (ValueError, OSError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        print("error: " + str(exc), file=sys.stderr)
        return 2
    except Exception as exc:
        # Finance module has its own validation exception.
        if exc.__class__.__name__ != "NumbersError":
            raise
        print("error: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
