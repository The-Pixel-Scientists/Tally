# SPDX-License-Identifier: Apache-2.0
"""Dates by the month, week or year they fall in (transforms.date_groups),
and what is said where a date is chosen and groups are wanted."""

import json

import numpy as np
import pandas as pd
import pytest

from tally_engine.chooser import cautions, suggest
from tally_engine.datasets import Problem
from tally_engine.procedures import run
from tally_engine.transforms import apply


@pytest.fixture
def made(study):
    rng = np.random.default_rng(5)
    when = pd.Timestamp("2024-12-28 08:30") + pd.to_timedelta(rng.integers(0, 24 * 90, 200), "h")
    s = study(pd.DataFrame({"when": pd.Series(when).where(rng.random(200) > 0.1), "amount": rng.gamma(2, 20, 200), "region": rng.choice(["N", "S"], 200)}))
    return s.meta


@pytest.mark.parametrize("by, code, word", [
    ("year", lambda d: d.year, None),
    ("quarter", lambda d: d.year * 10 + d.quarter, lambda d: f"{['Jan to Mar', 'Apr to Jun', 'Jul to Sep', 'Oct to Dec'][d.quarter - 1]} {d.year}"),
    ("month", lambda d: d.year * 100 + d.month, lambda d: d.strftime("%b %Y")),
    ("week", lambda d: int((d - pd.Timedelta(days=d.weekday())).strftime("%Y%m%d")), lambda d: f"Week of {(d - pd.Timedelta(days=d.weekday())).day} " + (d - pd.Timedelta(days=d.weekday())).strftime("%b %Y")),
    ("month_of_year", lambda d: d.month, lambda d: d.strftime("%B")),
    ("weekday", lambda d: d.weekday() + 1, lambda d: d.strftime("%A")),
    ("hour", lambda d: d.hour, lambda d: d.strftime("%H:00 to %H:59")),
])
def test_every_date_goes_where_it_belongs(files, made, by, code, word):
    done = apply(files, made["id"], "date_groups", {"var": "when", "by": by, "into": "g"})
    df = files.read_frame(done["meta"])
    v = next(v for v in done["meta"]["variables"] if v["name"] == "g")
    assert v["measure"] == ("ordinal" if by == "year" else "nominal") and df["g"].isna().equals(df["when"].isna())
    for d, g in df[["when", "g"]].dropna().itertuples(index=False):
        assert g == code(d) and (word is None or v["values"][str(int(g))] == word(d))
    if word:
        assert list(v["values"]) == [str(k) for k in sorted(int(k) for k in v["values"])], "in order"


def test_a_model_takes_each_quarter_as_a_group_and_not_as_an_amount(files, made):
    """20244 and 20251 are neighbours, and not seven apart."""
    meta = apply(files, made["id"], "date_groups", {"var": "when", "by": "quarter", "into": "q"})["meta"]
    first = suggest(meta, "predict", {"outcome": ["amount"], "predictors": ["q"]})[0]
    assert first["slots"]["factors"] == ["q"] and not first["slots"].get("covariates")


def test_a_month_with_nobody_in_it_is_on_the_list(files, study):
    s = study(pd.DataFrame({"d": pd.to_datetime(["2025-01-31", "2025-04-01", None])}))
    done = apply(files, s.meta["id"], "date_groups", {"var": "d"})
    v = done["meta"]["variables"][-1]
    assert v["name"] == "d_month" and list(v["values"].values()) == ["Jan 2025", "Feb 2025", "Mar 2025", "Apr 2025"]
    assert done["say"] == "d_month made: d by month, in 2 groups."


def test_centuries_of_weeks_label_only_those_there(files, study):
    s = study(pd.DataFrame({"d": pd.to_datetime(["1750-01-31", "2025-04-01"])}))
    v = apply(files, s.meta["id"], "date_groups", {"var": "d", "by": "week"})["meta"]["variables"][-1]
    assert list(v["values"].values()) == ["Week of 26 Jan 1750", "Week of 31 Mar 2025"]


def test_what_cannot_be_grouped_is_said(files, study):
    s = study(pd.DataFrame({"d": pd.to_datetime(["2025-01-31", "2025-04-01"]), "none": pd.to_datetime([None, None]), "n": [1.0, 2.0]}))
    for o, words in (({"var": "n"}, "Choose a date"), ({"var": "d", "by": "moon"}, "Dates go by"), ({"var": "none"}, "no dates in it"), ({"var": "d", "by": "hour"}, "no time of day"), ({"var": "d", "into": "n"}, "already a variable")):
        with pytest.raises(Problem, match=words):
            apply(files, s.meta["id"], "date_groups", o)


def test_a_date_where_groups_are_wanted_can_be_grouped_in_one_press(files, made):
    meta = made
    for goal, role, more, name in (("describe", "vars", {}, "when_month"), ("groups", "groups", {"outcome": ["amount"]}, "when_month2")):
        (c,) = [c for c in cautions(files, meta, goal, {role: ["when"], **more}) if c["kind"] == "dates_apart"]
        assert c["fix"]["by"] == "month" and c["becomes"] == name and "over 91 days" in c["text"] and c["or"]["fix"]["by"] == "hour"
        meta = apply(files, meta["id"], c["fix"]["op"], json.loads(json.dumps({k: v for k, v in c["fix"].items() if k != "op"})))["meta"]
        assert meta["variables"][-1]["name"] == name
        assert not [c for c in cautions(files, meta, goal, {role: [name], **more}) if c["kind"] == "dates_apart"]


def test_an_analysis_that_takes_no_date_says_what_to_do(files, made):
    with pytest.raises(Problem, match="Group its dates first"):
        run("crosstabs", {"slots": {"rows": ["when"], "cols": ["region"]}, "options": {}}, files, made)


def test_a_day_is_written_without_the_midnight_it_began_at(files, study):
    s = study(pd.DataFrame({"d": pd.to_datetime(["2025-01-31", "2025-01-31", "2025-04-01"])}))
    said = json.dumps(run("frequencies", {"slots": {"vars": ["d"]}, "options": {}}, files, s.meta))
    assert "2025-01-31" in said and "00:00" not in said


def test_a_date_that_is_to_predict_is_put_into_few_groups():
    """Each group is a predictor of its own, so thirty months would be thirty of them."""
    from tally_engine.chooser import ungrouped

    when = lambda last: {"d": {"name": "d", "type": "date", "stats": {"min": "2023-01-03", "max": last, "distinct": 300}}}
    for last, groups, predictors in (("2023-02-10", "week", "week"), ("2023-11-02", "month", "month"), ("2024-06-01", "month", "quarter"), ("2025-06-20", "month", "year"), ("2030-01-01", "year", "year")):
        assert ungrouped(when(last), "d")["fix"]["by"] == groups
        assert ungrouped(when(last), "d", few=True)["fix"]["by"] == predictors


def test_a_number_held_as_text_is_said_to_be_one_and_not_a_name(files):
    rng = np.random.default_rng(3)
    df = pd.DataFrame({"left": rng.choice(["Yes", "No"], 80), "spend": [f"£{x:,.2f}" for x in rng.gamma(2, 900, 80)], "who": [f"Person {i}" for i in range(80)], "code": [f"{i:04d}" for i in range(80)]})
    meta = files.adopt("customers", df)
    said = {c["variable"]: c for c in cautions(files, meta, "predict", {"outcome": ["left"], "predictors": ["spend", "who", "code"]}) if c.get("variable")}
    assert said["spend"]["kind"] == "numbers_as_text" and "stored as text" in said["spend"]["text"]
    assert said["who"]["kind"] == said["code"]["kind"] == "case_number"
    fix = dict(said["spend"]["fix"])
    apply(files, meta["id"], fix.pop("op"), fix)
    meta = files.read_meta(meta["id"])
    assert next(v for v in meta["variables"] if v["name"] == "spend")["type"] == "number"
    assert not [c for c in cautions(files, meta, "predict", {"outcome": ["left"], "predictors": ["spend"]}) if c["kind"] in ("numbers_as_text", "case_number")]
