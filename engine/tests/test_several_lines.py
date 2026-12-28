"""Several measures on one chart: a line, a bar or a box for each."""

import pytest
from conftest import Study, run_shown
from tally_engine import chooser
from tally_engine.datasets import Problem
from tally_engine.procedures import run

pd = pytest.importorskip("pandas")


@pytest.fixture
def weeks():
    n = 60
    return pd.DataFrame({"Week": [str(d)[:10] for d in pd.date_range("2025-01-06", periods=n, freq="7D")], "Year": [2025 if i < 51 else 2026 for i in range(n)],
                         "Leeds": [40 + i / 2 + i % 3 for i in range(n)], "York": [55 - i / 4 + i % 2 for i in range(n)], "Hull": [None if i % 10 == 9 else 30 + i % 7 for i in range(n)],
                         "Rent": [90_000 + 50 * i for i in range(n)], "Open": ["Yes" if i % 3 else "No" for i in range(n)], "Late": [i % 2 for i in range(n)], "Lost": [int(i % 5 == 0) for i in range(n)]})


def drawn(files, frame, options=None, **slots):
    meta = files.adopt("weeks", frame.copy(), {}, {"kind": "upload"}, dates=True)
    out = run("chart", {"slots": slots, "options": options or {}}, files, meta)
    return out, [b["chart"] for b in out["blocks"] if b["type"] == "chart"], " ".join(b["text"] for b in out["blocks"] if "text" in b)


def test_a_line_for_each_over_time(files, weeks):
    out, (c,), said = drawn(files, weeks, show=["Leeds", "York", "Hull"], along=["Week"])
    assert (c["headline"], c["title"]) == ("Leeds, York and Hull by Week", "A line for each")
    assert c["kind"] == "line" and [s["name"] for s in c["series"]] == ["Leeds", "York", "Hull"] and len(c["x"]) == 60
    assert c["series"][0]["values"] == weeks.Leeds.tolist() and c["series"][2]["values"][9] is None, "a gap in one leaves the others as they are"
    assert "went up most for “Leeds”, which rose from 40.00 on 6 January 2025" in said and "down most for “York”" in said
    figures = run_shown(out["code"], weeks)["figures"]
    assert figures["York"].tolist() == weeks.York.tolist() and list(figures.columns) == ["Leeds", "York", "Hull"]


def test_averages_by_the_year_with_a_table(files, weeks):
    out, (c,), _ = drawn(files, weeks, {"table": True, "ci": True}, show=["Leeds", "York"], along=["Year"])
    want = weeks.groupby("Year")[["Leeds", "York"]].mean()
    assert c["series"][0]["values"] == pytest.approx(want.Leeds.tolist()) and c["series"][1]["lo"][0] < want.York.iloc[0] < c["series"][1]["hi"][0]
    rows = next(b for b in out["blocks"] if b["type"] == "table")["rows"]
    assert [(r["in"], r["n"]) for r in rows] == [("Leeds", 51), ("Leeds", 9), ("York", 51), ("York", 9)]


def test_boxes_bars_and_one_answer_with_nothing_along(files, weeks):
    _, (c,), _ = drawn(files, weeks, show=["Leeds", "Hull"])
    assert c["kind"] == "box" and [b["name"] for b in c["groups"]] == ["Leeds", "Hull"] and c["groups"][1]["n"] == 54
    _, (c,), _ = drawn(files, weeks, {"kind": "bar"}, show=["Leeds", "Hull"])
    assert c["series"][0]["values"] == pytest.approx([weeks.Leeds.mean(), weeks.Hull.mean()])
    out, (c,), _ = drawn(files, weeks, {"answer": "1"}, show=["Late", "Lost"], along=["Open"])
    assert c["suffix"] == "%" and c["series"][1]["values"] == pytest.approx((100 * weeks.groupby("Open").Lost.mean()).tolist())
    assert run_shown(out["code"], weeks.copy())["figures"]["Lost"].tolist() == pytest.approx((100 * weeks.groupby("Open").Lost.mean()).tolist())


def test_the_weight_is_used(files, weeks):
    weeks["wt"] = [1 + i % 4 for i in range(len(weeks))]
    out = Study(files, weeks.copy(), weight="wt").run("chart", show=["Leeds", "Hull"], along=["Year"], colour=[]).result
    chart = next(b["chart"] for b in out["blocks"] if b["type"] == "chart")
    held = weeks[(weeks.Year == 2025) & weeks.Hull.notna()]
    assert chart["series"][1]["values"][0] == pytest.approx((held.Hull * held.wt).sum() / held.wt.sum())
    assert run_shown(out["code"], weeks.copy())["figures"]["Hull"].iloc[0] == pytest.approx(chart["series"][1]["values"][0])


def test_one_far_larger_than_another_is_said(files, weeks):
    assert "Rent is so much larger than Leeds" in drawn(files, weeks, show=["Leeds", "Rent"], along=["Week"])[2]


@pytest.mark.parametrize("slots, options, said", [
    ({"show": ["Leeds", "York"], "colour": ["Open"]}, {}, "each has a colour of its own"),
    ({"show": ["Leeds", "Open"], "along": ["Week"]}, {}, "needs a number"),
    ({"show": ["Leeds", "York"], "along": ["York"]}, {}, "in two places"),
    ({"show": ["Leeds", "York"], "along": ["Week"]}, {"kind": "scatter"}, "Points take one measure"),
    ({"show": ["Leeds", "York"], "along": ["Week"]}, {"figure": "count"}, "Question grid"),
    ({"show": ["Leeds", "York"]}, {"kind": "line"}, "at least two places"),
])
def test_what_it_will_not_draw_and_why(files, weeks, slots, options, said):
    with pytest.raises(Problem, match=said):
        drawn(files, weeks, options, **slots)


def test_the_guide_draws_them_together(files, weeks):
    meta = files.adopt("weeks", weeks, {}, {"kind": "upload"}, dates=True)
    (one,) = chooser.suggest_tried(files, meta, "series", {"series": ["Leeds", "York"], "time": ["Week"]})
    assert one["procedure"] == "chart" and one["slots"]["show"] == ["Leeds", "York"] and "refused" not in one
    assert chooser.suggest_tried(files, meta, "series", {"series": ["Leeds"], "time": ["Week"]})[0]["procedure"] == "smoothing"
