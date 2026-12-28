"""Issue #86: on a file with a survey weight, every chart counts its cases
unweighted in the footer, and every interval it draws is one the analysis's
own tables give, which with a weight are the design-based ones."""

import json
import re
from pathlib import Path

import numpy as np
from conftest import data
from test_compare import KNOWN

from tally_engine.procedures import load_all

CASES = json.loads((Path(__file__).parents[2] / "app/e2e/cases.json").read_text())


def drawn_intervals(chart: dict) -> list[float]:
    """The ends of the intervals a chart of summaries draws."""
    kind = chart["kind"]
    if kind == "bar":
        return [x for s in chart.get("errors") or [] for pair in s for x in pair if x is not None]
    if kind == "dots":
        return [x for r in chart["rows"] for x in (r.get("lo"), r.get("hi")) if x is not None]
    if kind == "forest":
        # "age, 18 more" is the table's figure for one more, 18 times over.
        more = [re.search(r", ([\d,.]+) more$", r["label"]) if chart["title"].startswith("How much higher") else None for r in chart["rows"]]
        return [x / (float(m[1].replace(",", "")) if m else 1) for r, m in zip(chart["rows"], more) for x in (r["lo"], r["hi"])]
    if kind == "estimation":
        return [x for g in chart["groups"] for x in (g.get("lo"), g.get("hi")) if x is not None] + [chart["difference"]["lo"], chart["difference"]["hi"]]
    return []


def table_figures(out) -> np.ndarray:
    return np.array([v for t in out.tables() for row in t["rows"] for v in row.values() if isinstance(v, float)])


def test_every_chart_on_a_weighted_file_counts_cases_and_draws_design_based_intervals(study):
    procs = load_all()
    df = data("study")
    s = study(df, known=KNOWN, weight="wt")
    weighted_n = round(float(df["wt"].sum()))
    seen, checked = set(), 0
    for case in CASES:
        name = case["procedure"]
        if case["file"] != "study.csv" or procs[name].weights != "survey" or name in seen:
            continue
        seen.add(name)
        options = dict(case["options"])
        for o in procs[name].options:             # every chart the analysis can draw; ratings are no ranking, and are refused as one (places)
            if o.type == "check" and o.id not in ("save", "places") and not o.id.startswith("robust"):
                options.setdefault(o.id, True)
        out = s.run(name, options, **case["slots"])
        figures = table_figures(out)
        for chart in out.charts():
            n = (chart.get("footer") or {}).get("n")
            if n is not None:
                assert float(n).is_integer() and 0 < n <= len(df) and n != weighted_n, f"{name}: {chart['title']} counts {n} cases"
            for end in drawn_intervals(chart):
                assert np.isclose(figures, end, rtol=1e-9, atol=1e-12).any(), f"{name}: {chart['title']} draws {end}, which no table gives"
                checked += 1
    assert len(seen) >= 15 and checked > 20
