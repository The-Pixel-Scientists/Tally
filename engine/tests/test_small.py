"""Hiding small numbers (procedures/small.py, #383). What matters is what a
reader can work out from the finished table, so that is what is tested: each
table is given to a solver that knows only what is printed."""

import re

import numpy as np
import pandas as pd
import pytest
from conftest import data
from test_compare import KNOWN

from tally_engine.datasets import Problem
from tally_engine.procedures.small import STAR, hidden_in, to_hide, two_way, worked_out


def known_from(whole: np.ndarray, shown: np.ndarray) -> list[tuple[int, int]]:
    """The hidden numbers a reader can find by taking the rest of a line
    from its total, again and again, and by solving the sums together."""
    R, C = whole.shape
    unknown = [(i, j) for i in range(R) for j in range(C) if not shown[i, j]]
    if not unknown:
        return []
    A = []
    for i in range(R):
        A.append([(1 if j < C - 1 else -1) if a == i else 0 for a, j in unknown])
    for j in range(C):
        A.append([(1 if a < R - 1 else -1) if b == j else 0 for a, b in unknown])
    A = np.array(A, dtype="float64")
    rank = np.linalg.matrix_rank(A)
    return [cell for k, cell in enumerate(unknown) if np.linalg.matrix_rank(np.vstack([A, np.eye(len(unknown))[k]])) == rank]


@pytest.mark.parametrize("seed", range(40))
def test_no_hidden_number_can_be_worked_out(seed):
    rng = np.random.default_rng(seed)
    counts = rng.poisson(rng.gamma(1.2, 9, (rng.integers(2, 9), rng.integers(2, 7)))).astype("float64")
    whole = two_way(counts)[0]
    hide = hidden_in(counts, 5)
    assert hide[(whole > 0) & (whole < 5)].all()
    assert not hide[-1, -1]
    assert known_from(whole, ~hide) == []


def test_only_what_is_needed_is_hidden():
    # 3 is small; 20 is the least of the others in its row and 40 in its column, and 50 closes the square
    hide = hidden_in(np.array([[3, 20, 30], [40, 50, 60], [70, 80, 90]]), 5)
    assert hide.astype(int).tolist() == [[1, 1, 0, 0], [1, 1, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]]
    assert not hidden_in(np.array([[5, 20], [0, 60]]), 5).any()                # nobody is not a small number
    assert to_hide([2, 1, 40, 60, 103], [range(5)], 5).tolist() == [True, True, True, False, False]        # 2 and 1 add up to 3
    assert worked_out([np.arange(4)], np.array([True, False, False, False])).tolist() == [True, False, False, False]


def grid(table, stat):
    """A crosstab's or a table's lines for one statistic, as numbers with NaN for the hidden."""
    keys = [c["key"] for c in table["columns"] if c["key"] not in ("row", "stat", "base_n", "base_eff")]
    lines = [[r[k] for k in keys] for r in table["rows"] if r["stat"] == stat and r["row"] != "Base"]
    return np.array([[np.nan if v == STAR else v for v in line] for line in lines], dtype="float64")


def sparse():
    d = data("study")
    d["place"] = np.select([d.index < 3, d.index < 14, d.index < 200], [1, 2, 3], 4).astype("float64")
    return d


def test_a_crosstab_gives_nothing_away(study):
    d = sparse()
    every = {"percentages": ["row", "col", "total"], "expected": True, "residuals": True, "ci": True, "compare": True, "mosaic": True, "measures": ["nominal", "ordinal", "risk"], "letters": "none"}
    for weight in (None, "wt"):
        s = study(d, known=KNOWN, weight=weight)
        plain = s.run("crosstabs", every, rows=["worry"], cols=["place"])
        out = s.run("crosstabs", {**every, "hide": 5}, rows=["worry"], cols=["place"])
        table, before = out.tables()[0], plain.tables()[0]
        counts = pd.crosstab(d.worry, d.place, margins=True).to_numpy(dtype="float64")
        gone = np.isnan(grid(table, "Count"))
        assert gone[(counts > 0) & (counts < 5)].all() and known_from(counts, ~gone) == []
        for stat in ("Count", "Expected count", "% of total", "Adjusted residual"):
            was, now = grid(before, stat), grid(table, stat)
            shown = ~gone if stat in ("Count", "% of total") else ~(gone | gone[-1:, :] | gone[:, -1:])
            assert np.isnan(now[gone]).all() and np.array_equal(now[shown], was[shown], equal_nan=True), stat
        assert given_by_percentages(table) == []
        assert not any("chi-square" in t["title"] or "strength" in t["title"] for t in out.tables()) and not re.search(r"χ²|Cramér|F\(", " ".join([*out.sentences(), *out.plain()]))
        assert re.search(r"p < \.05|p of \.05 or more", " ".join(out.sentences()))
        for r, b in zip(table["rows"], before["rows"]):                 # every line of a hidden count is hidden with it
            assert all(r[k] in (STAR, b[k]) or r[k] != r[k] for k in r)
        assert "* Hidden: a count of fewer than 5 cases" in " ".join(table["footnotes"])
        assert not any("groups compared" in t["title"] or "risk" in t["title"] for t in out.tables())
        assert "Left out, because they would give hidden numbers away" in " ".join(out.notices())
        bars = next(c for c in out.charts() if c["kind"] == "bar")
        assert sum(v is None for s_ in bars["series"] for v in s_["values"]) == gone[:-1, :-1].sum()
        assert all(c["kind"] != "mosaic" for c in out.charts())
        for text in [*out.sentences(), *out.plain(), bars["description"]]:
            assert "nan" not in text and "Women" not in text


def test_a_two_by_two_table_with_a_small_number_keeps_its_test_back(study):
    d = pd.DataFrame({"a": [1.0] * 30 + [2.0] * 40, "b": [1.0] * 3 + [2.0] * 27 + [1.0] * 20 + [2.0] * 20})
    s = study(d, known={"a": {"measure": "nominal"}, "b": {"measure": "nominal"}})
    out = s.run("crosstabs", {"hide": 5}, rows=["a"], cols=["b"])
    assert "nothing is left" in " ".join(out.notices()) and not out.tables()
    assert len(s.run("crosstabs", {"hide": 3}, rows=["a"], cols=["b"]).tables()) > 1


def test_frequencies_hide_the_count_and_what_gives_it_away(study):
    d = sparse()
    out = study(d, known=KNOWN).run("frequencies", {"hide": 5, "ci": True, "statistics": True}, vars=["place"])
    rows = {r["value"]: r for r in out.tables()[0]["rows"]}
    assert rows["1"]["count"] == rows["2"]["count"] == STAR and rows["3"]["count"] == 186
    assert all(rows["1"][k] == STAR for k in ("pct", "valid_pct", "lo", "hi"))
    assert "cum_pct" not in [c["key"] for c in out.tables()[0]["columns"]]
    assert out.charts()[0]["series"][0]["values"][:2] == [None, None] and "Small numbers are hidden" in out.charts()[0]["description"]
    assert len(out.tables()) == 1 and "The statistics of" in " ".join(out.notices())          # the mean would give the two away
    untouched = study(data("study"), known={**KNOWN, "q1": {"measure": "ordinal"}}).run("frequencies", {"hide": 5}, vars=["q1"])
    assert "cum_pct" in [c["key"] for c in untouched.tables()[0]["columns"]] and STAR not in str(untouched.tables())


def test_a_few_missing_are_not_counted_out_loud(study):
    d = data("study")
    d["region"] = d["region"].where(d.index > 2)
    out = study(d, known=KNOWN).run("frequencies", {"hide": 5}, vars=["region"])
    assert not re.search(r"\b3\b", " ".join([*out.sentences(), *out.tables()[0]["footnotes"]])) and "Fewer than 5 cases have no answer" in " ".join(out.tables()[0]["footnotes"])
    assert "Missing" not in [r["value"] for r in out.tables()[0]["rows"]]


def given_by_percentages(table) -> list:
    """Columns and rows whose hidden total a count shown beside its percentage gives back."""
    out, lines = [], [r for r in table["rows"] if r["row"] != "Base"]
    keys = [c["key"] for c in table["columns"] if c["key"] not in ("row", "stat", "base_n", "base_eff")]
    counts, totals = [r for r in lines if r["stat"] in ("Count", "Expected count")], next(r for r in lines if r["row"] == "Total" and r["stat"] == "Count")
    by_row = {r["row"]: r for r in lines if r["stat"] == "Count"}
    kinds = [s for s in dict.fromkeys(r["stat"] for r in lines) if s.startswith(("% within", "Column %", "Row %"))]
    for n, stat in enumerate(kinds):
        within_rows = stat == "Row %" or stat.startswith("% within") and n == 0
        for r in (r for r in lines if r["stat"] == stat and r["row"] != "Total"):
            for k in keys:
                total = by_row[r["row"]]["total"] if within_rows else totals[k]
                if r.get(k) not in (STAR, None, 0) and total == STAR:
                    out.append((r["row"], stat, k))
    return out + [(r["row"], k) for r in counts if r["stat"] == "Expected count" and r["row"] != "Total" for k in keys if r[k] != STAR and STAR in (totals[k], by_row[r["row"]]["total"])]


def test_a_percentage_does_not_give_back_a_hidden_total(study):
    """A is 4 people, so its total goes, and so does B's. But 30 people who are 34.5% of B make B 87, and A the 4 that are left."""
    counts = np.array([[4, 10, 40], [0, 12, 40], [0, 30, 20], [0, 35, 25]])
    at = np.array([(i + 1.0, j + 1.0) for i, j in np.ndindex(counts.shape) for _ in range(counts[i, j])])
    s = study(pd.DataFrame(at, columns=["said", "group"]), known={k: {"measure": "nominal"} for k in ("said", "group")})
    for rows, cols in (("said", "group"), ("group", "said")):
        out = s.run("crosstabs", {"hide": 5, "percentages": ["row", "col"], "expected": True, "ci": True}, rows=[rows], cols=[cols])
        table = out.tables()[0]
        assert STAR in str([r for r in table["rows"] if r["stat"] == "Count"]) and given_by_percentages(table) == []
        both = s.run("tables", {"hide": 5, "stats": ["count", "colpct", "rowpct"], "total": True}, rows=[rows], cols=[cols]).tables()[0]
        assert given_by_percentages(both) == []


@pytest.mark.parametrize("seed", range(6))
def test_a_report_table_gives_nothing_away(study, seed):
    rng = np.random.default_rng(seed)
    d = pd.DataFrame({"a": rng.choice(5, 160, p=[0.5, 0.3, 0.12, 0.05, 0.03]) + 1.0, "b": rng.choice(3, 160) + 1.0, "c": rng.choice(4, 160, p=[0.6, 0.3, 0.07, 0.03]) + 1.0, "x": rng.normal(size=160).round(2)})
    s = study(d, known={k: {"measure": "nominal"} for k in "abc"})
    out = s.run("tables", {"hide": 5, "stats": ["count", "colpct", "rowpct", "mean", "min", "validn"], "chart": True}, rows=["a", "b"], cols=["c"], summary=["x"])
    table = out.tables()[0]
    assert "Minimum" not in {r.get("stat") for r in table["rows"]} and "can be one person's" in " ".join(out.notices())
    got, at = grid(table, "Count"), 0
    for name in "ab":
        counts = pd.crosstab(d[name], d.c, margins=True).to_numpy(dtype="float64")
        gone = np.isnan(got[at: at + len(counts)])
        assert gone[(counts > 0) & (counts < 5)].all() and known_from(counts, ~gone) == []
        assert np.isnan(grid(table, "Mean")[at: at + len(counts)][gone]).all()
        at += len(counts)
    totals = [r for r in table["rows"] if r["row"] == "Total" and r["stat"] == "Count"]
    assert [v == STAR for v in list(totals[0].values())] == [v == STAR for v in list(totals[1].values())]
    one = s.run("tables", {"hide": 5, "stats": ["count"]}, rows=["a"]).tables()[0]
    assert sum(r["c0"] == STAR for r in one["rows"] if "c0" in r) == (0 if (d.a.value_counts() >= 5).all() else 2)
    with pytest.raises(Problem, match="fewer than 100 cases"):
        study(d[:50], known={"a": {"measure": "nominal"}}).run("tables", {"hide": 100}, rows=["a"])
