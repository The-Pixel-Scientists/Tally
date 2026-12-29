"""A chart made directly: the kind that suits, and figures that are those of
Means, Crosstabs and Frequencies."""

import numpy as np
import pandas as pd
import pytest
from conftest import data, run_shown
from test_compare import KNOWN

from tally_engine import transforms
from tally_engine.datasets import Problem


@pytest.fixture(params=[None, "wt"])
def s(study, request):
    return study(data("study"), known={**KNOWN, "q1": {"values": {"1": "Never", "5": "Always"}, "measure": "ordinal"}}, weight=request.param)


def only(out) -> dict:
    (c,) = out.charts()
    return c


@pytest.mark.parametrize("slots, kind", [
    ({"show": ["score1"]}, "hist"),
    ({"show": ["score1"], "colour": ["gender"]}, "box"),
    ({"show": ["score1"], "along": ["age"]}, "scatter"),
    ({"show": ["score1"], "along": ["age"], "colour": ["gender"]}, "scatter"),
    ({"show": ["score1"], "along": ["region"]}, "bar"),
    ({"show": ["q1"]}, "bar"),
    ({"show": ["q1"], "along": ["region"]}, "bar"),
])
def test_the_kind_that_suits_is_picked(s, slots, kind):
    c = only(s.run("chart", **slots))
    assert c["kind"] == kind and c["headline"] and c["description"]


def test_averages_are_those_of_means(s):
    c = only(s.run("chart", {"ci": True}, show=["score1"], along=["region"]))
    m = next(c for c in s.run("means", vars=["score1"], by=["region"]).charts())
    assert c["categories"] == m["categories"]
    assert c["series"][0]["values"] == pytest.approx(m["series"][0]["values"]) and np.allclose(c["errors"], m["errors"])
    two = only(s.run("chart", show=["score1"], along=["region"], colour=["gender"]))
    assert [x["name"] for x in two["series"]] == ["Women", "Men"] and len(two["series"][0]["values"]) == 4


def test_percentages_are_those_of_a_crosstab(s):
    out = s.run("crosstabs", {"ci": True}, rows=["q1"], cols=["region"])
    c = only(s.run("chart", {"ci": True}, show=["q1"], along=["region"]))
    shares = np.array([x["values"] for x in c["series"]])
    assert shares.sum(axis=0) == pytest.approx([100] * 4)                      # each region's answers make a whole
    one = only(s.run("chart", {"ci": True, "answer": "always"}, show=["q1"], along=["region"]))
    assert one["series"][0]["values"] == pytest.approx(shares[-1]) and np.allclose(one["errors"][0], c["errors"][-1])
    said = [v for t in out.tables() for r in t["rows"] for v in r.values() if isinstance(v, float)]
    for v in [*shares[-1], *np.array(c["errors"][-1]).ravel()]:
        assert np.min(np.abs(np.array(said) - v)) < 1e-9
    # the same turned round: the regions in colour, and the answers along the bottom
    turned = only(s.run("chart", show=["q1"], colour=["region"]))
    assert np.array([x["values"] for x in turned["series"]]) == pytest.approx(shares.T)


def test_intervals_follow_the_sample_design(study):
    s = study(data("study"), known=KNOWN, weight="wt")
    s.meta = transforms.apply(s.files, s.meta["id"], "weight", {"var": "wt", "strata": "region", "cluster": "clinic"})["meta"]
    out = s.run("chart", {"ci": True, "figure": "percent"}, show=["q1"], colour=["gender"])
    assert any("follow the sampling design" in n for n in out.notices()) and not any("sampling design" in n for n in s.run("chart", show=["q1"]).notices())
    c = only(out)
    rows = s.run("crosstabs", {"ci": True}, rows=["q1"], cols=["gender"]).tables()
    said = np.array([v for t in rows for r in t["rows"] for v in r.values() if isinstance(v, float)])
    assert max(np.min(np.abs(said - v)) for v in np.array(c["errors"]).ravel()) < 1e-9


def test_one_question_is_as_frequencies_has_it(s):
    c = only(s.run("chart", {"ci": True}, show=["q1"]))
    f = only(s.run("frequencies", {"ci": True}, vars=["q1"]))
    assert c["categories"] == f["categories"] and c["series"][0]["values"] == pytest.approx(f["series"][0]["values"]) and np.allclose(c["errors"], f["errors"])
    counts = only(s.run("chart", {"figure": "count"}, show=["q1"]))
    assert sum(counts["series"][0]["values"]) == pytest.approx(s.files.read_frame(s.meta)["wt"].sum() if s.meta["weight"] else 600)


def test_dates_are_drawn_by_the_day_the_month_or_the_year(study):
    n = 400
    days = pd.date_range("2020-01-01", "2026-06-01", periods=n)
    df = pd.DataFrame({"x": np.arange(n, dtype=float), "ok": ["Yes" if i % 3 else "No" for i in range(n)], "seen": days, "week": pd.Timestamp("2026-01-05") + pd.to_timedelta(np.arange(n) % 7, unit="D")})
    s = study(df)
    c = only(s.run("chart", show=["x"], along=["seen"]))
    assert c["kind"] == "line" and c["x"] == [str(y) for y in range(2020, 2027)] and c["x_label"] == "seen (year)"
    assert c["series"][0]["values"][0] == pytest.approx(df.x[days.year == 2020].mean())
    c = only(s.run("chart", {"answer": "Yes"}, show=["ok"], along=["week"]))
    assert c["x"] == [f"2026-01-{d:02d}" for d in range(5, 12)] and c["y_label"] == "% who answered “Yes”"


@pytest.mark.parametrize("slots, options, why", [
    ({"show": ["score1"], "along": ["score1"]}, {}, "in two places"),
    ({"show": ["q1"], "along": ["region"], "colour": ["gender"]}, {}, "room for one answer"),
    ({"show": ["q1"], "along": ["age"]}, {}, "different values"),
    ({"show": ["score1"]}, {"kind": "scatter"}, "two measures"),
    ({"show": ["q1"]}, {"answer": "Sometimes"}, "Its answers are “Never”, “2”, “3”, “4”, “Always”."),
    ({"show": ["score1"]}, {"kind": "line"}, "two places"),
    ({"show": ["score1"], "along": ["age"]}, {"kind": "box"}, "Choose Points"),
])
def test_what_cannot_be_drawn_is_said(study, slots, options, why):
    s = study(data("study"), known={**KNOWN, "q1": {"values": {"1": "Never", "5": "Always"}, "measure": "ordinal"}})
    with pytest.raises(Problem, match=why):
        s.run("chart", options, **slots)


@pytest.mark.parametrize("slots, options", [
    ({"show": ["score1"], "along": ["region"], "colour": ["gender"]}, {}), ({"show": ["q1"], "along": ["region"]}, {}), ({"show": ["q1"]}, {}), ({"show": ["q1"]}, {"figure": "count"}),
    ({"show": ["q1"], "along": ["region"], "colour": ["gender"]}, {"answer": "Always"}),
])
def test_the_lines_shown_give_the_same_figures(s, slots, options):
    out = s.run("chart", options, **slots)
    figures = run_shown(out.result["code"], s.files.read_frame(s.meta))["figures"]
    drawn = [v for x in only(out)["series"] for v in x["values"]]
    assert sorted(figures.to_numpy()) == pytest.approx(sorted(drawn))


def test_points_go_along_a_date(study):
    rng = np.random.default_rng(8)
    days = pd.Timestamp("2024-03-01") + pd.to_timedelta(rng.integers(0, 90, 60), unit="D")
    s = study(pd.DataFrame({"on": days, "reading": rng.normal(120, 9, 60)}))
    out = s.run("chart", {"kind": "scatter"}, show=["reading"], along=["on"])
    c = only(out)
    assert c["x_days"] and [pd.Timestamp(0) + pd.Timedelta(days=x) for x, _ in c["points"]] == list(days)
    assert "x_days" not in only(study(pd.DataFrame({"a": range(20), "b": rng.normal(0, 1, 20)})).run("chart", {"kind": "scatter"}, show=["b"], along=["a"]))
    run_shown(out.result["code"], s.files.read_frame(s.meta))
    with pytest.raises(Problem, match="is a date"):
        s.run("chart", {"kind": "scatter"}, show=["on"], along=["reading"])


def test_a_table_of_the_figures_is_there_for_the_asking(study):
    s = study(data("study"), known=KNOWN, weight="wt")
    out = s.run("chart", {"ci": True, "table": True}, show=["score1"], along=["region"], colour=["gender"])
    rows = out.table("average")["rows"]
    assert [r["v"] for r in rows] == [v for x in only(out)["series"] for v in x["values"]] and len(rows) == 8
    assert not s.run("chart", show=["score1"]).tables()


def test_a_chart_says_what_it_shows(study):
    df = pd.DataFrame({"day": pd.to_datetime(["2025-01-04", "2025-02-01", "2025-03-01"]).repeat(20), "outcome": (["Fixed"] * 12 + ["Not"] * 8) + (["Fixed"] * 15 + ["Not"] * 5) + (["Fixed"] * 11 + ["Not"] * 9),
                       "item": (["Lamp"] * 10 + ["Bike"] * 10) * 3, "mins": np.tile([10.0, 20.0], 30) + np.tile(np.repeat([0.0, 30.0], 10), 3) + np.arange(60) % 7})
    s = study(df)
    say = lambda options=None, **slots: s.run("chart", options or {}, **slots).plain()
    assert say(show=["outcome"]) == ["“Fixed” was the most common answer to outcome (63.3%), and then “Not” (36.7%)."]
    assert say(show=["outcome"], along=["day"]) == ["“Fixed” was the most common answer to outcome at all 3 times, with 55.0% to 75.0%."]
    assert say({"figure": "count"}, show=["outcome"], along=["day"]) == ["“Fixed” was the most common answer to outcome at all 3 times, with 11 to 15 cases."]
    assert say(show=["outcome"], along=["item"]) == ["The most common answer to outcome was “Not” for “Bike” and “Fixed” for “Lamp”."]
    assert say({"answer": "Fixed"}, show=["outcome"], along=["item"])[0].startswith("The share answering “Fixed” to outcome was highest for “Lamp” (100.0%)")
    assert say({"answer": "Fixed"}, show=["outcome"], along=["day"])[0].startswith("The share answering “Fixed” to outcome fell from 60.0% on 4 January 2025 to 55.0% on 1 March 2025. It was highest on 1 February 2025 (75.0%)")
    assert say(show=["mins"], along=["item"])[0].startswith("The average of mins was highest for “Bike” (")
    # an answer named and then left behind when the figure is changed to counts
    assert s.run("chart", {"figure": "count", "answer": "Fixed"}, show=["outcome"]).plain() == ["“Fixed” was the most common answer to outcome (38 cases), and then “Not” (22 cases)."]


# ---------------------------------------------------------------- what it adds up to

def gifts() -> pd.DataFrame:
    days = [d for d in pd.date_range("2025-01-01", "2025-11-12") if d.month != 6]          # none in June, and November stops short
    return pd.DataFrame({"Date": days, "Amount (£)": [5.0 + i % 40 for i in range(len(days))], "Ours": [["A", "B", "C"][i % 3] for i in range(len(days))], "Postage (£)": [1.5 + i % 3 for i in range(len(days))]})


def test_what_is_given_each_month_and_a_month_with_nothing(files):
    from conftest import Study

    d = gifts()
    r = Study(files, d).run("chart", {"figure": "total", "table": True}, show=["Amount"], along=["Date"])
    want = d.groupby(d["Date"].dt.strftime("%Y-%m"))["Amount (£)"].sum()
    c = r.charts()[0]
    assert c["kind"] == "line" and c["y_min"] == 0 and c["title"] == "Total: Amount (£)" and c["x"][5] == "2025-06" and c["series"][0]["values"][5] == 0
    assert dict(zip(c["x"], c["series"][0]["values"])) == pytest.approx({**want, "2025-06": 0})
    assert r.plain()[0].startswith(f"The total of Amount rose from £{want['2025-01']:,.0f} in January 2025 to £{want['2025-10']:,.0f} in October 2025.") and "lowest in June 2025 (£0)" in r.plain()[0]
    assert any("so “November 2025” is only part of a month. What it adds up to is less for that." in x for x in r.notices())
    assert [x["label"] for x in r.tables()[0]["columns"]] == ["Date (month)", "Total", "Cases"]


@pytest.mark.parametrize("slots", [{"show": ["Amount"], "along": ["Ours"]}, {"show": ["Amount"], "along": ["Date"], "colour": ["Ours"]}, {"show": ["Amount"]},
                                   {"show": ["Amount", "Postage"], "along": ["Ours"]}, {"show": ["Amount", "Postage"], "along": ["Date"]}, {"show": ["Amount", "Postage"]}])
@pytest.mark.parametrize("weight", [None, "Postage"])
def test_totals_of_groups_and_of_several(files, slots, weight):
    from conftest import Study

    if weight and "Postage" in slots["show"]:
        slots = {**slots, "show": ["Amount"]}
    d = gifts().rename(columns={"Amount (£)": "Amount", "Postage (£)": "Postage"})
    r = Study(files, d, weight=weight).run("chart", {"figure": "total"}, **slots)
    c, w = r.charts()[0], d["Postage"] if weight else 1
    got = [v for s in c["series"] for v in s["values"]]
    assert sum(got) == pytest.approx(sum(float((d[n] * w).sum()) for n in slots["show"]))
    assert "verage" not in f"{c['title']}{c['y_label']}{' '.join(r.plain())}"
    said = np.ravel(run_shown(r.result["code"], d.copy())["figures"])
    assert sorted(x for x in said if x) == pytest.approx(sorted(x for x in got if x))


def test_one_figure_for_each_is_no_total(files):
    from conftest import Study

    d = gifts().iloc[:20]
    r = Study(files, d).run("chart", {"figure": "total"}, show=["Amount"], along=["Date"])
    assert r.charts()[0]["title"] == "Amount (£)" and "total" not in " ".join(r.plain())


def test_the_guide_draws_gifts_by_what_they_add_up_to(files):
    from conftest import Study

    from tally_engine import chooser

    s = Study(files, gifts())
    first = chooser.suggest_tried(files, s.meta, "describe", {"vars": ["Amount"], "by": ["Date"]})[0]
    assert first["procedure"] == "chart" and first["options"] == {"kind": "line", "figure": "total"} and first["why"].startswith("A line of what it added up to shows how Amount (£) went")
