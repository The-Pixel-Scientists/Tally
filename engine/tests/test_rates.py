"""Rates (tally_engine/procedures/rate.py): held to R in test_rsketch.py,
and here to figures anyone can work out."""

import pandas as pd
import pytest

from conftest import data
from test_compare import KNOWN
from tally_engine import chooser, datasets
from tally_engine.datasets import Problem
from tally_engine.procedures.rate import counts_of, out_of

SMOKING = pd.DataFrame({"Smoking": ["Current smoker", "Ex-smoker", "Never smoked"], "Cases": [112, 61, 45], "Person-years": [41870, 54310, 98200]})
DEATHS = pd.DataFrame({"Region": ["North", "South", "East"] * 2, "Year": [2021] * 3 + [2022] * 3, "Deaths": [900, 120, 60, 910, 118, 63], "Population": [900000, 60000, 58000, 905000, 61000, 57000]})
PAGES = pd.DataFrame({"Version": ["A", "B"], "Visitors": [10234, 10190], "Conversions": [512, 587]})


def names(s):
    return {(v.get("label") or v["name"]): v["name"] for v in s.meta["variables"]}


def first(s, goal, **slots):
    got = chooser.suggest_tried(s.files, s.meta, goal, slots)
    return got[0]["procedure"], got[0]["slots"]


def test_cases_for_the_time_at_risk(study):
    s = study(SMOKING)
    out = s.run("rates", events=["Cases"], base=["Person_years"], by=["Smoking"])
    rows = {r["group"]: r for r in out.table("Rates")["rows"]}
    assert rows["Current smoker"]["rate"] == pytest.approx(10000 * 112 / 41870) and rows["All of them"]["events"] == 218
    assert (rows["Never smoked"]["lo"], rows["Never smoked"]["hi"]) == pytest.approx((3.342496, 6.131725), abs=1e-6)       # poisson.test
    against = {r["group"]: r.get("ratio") for r in out.table("against Never smoked")["rows"]}           # not against the first in the file
    assert against["Never smoked"] == 1 and against["Current smoker"] == pytest.approx(5.837, abs=1e-3)
    assert out.plain()[0].startswith("Current smoker had the highest rate of Cases, 26.7 per 10,000 person-years")


def test_the_rows_of_a_group_are_added_up_and_the_most_is_not_the_highest(study):
    out = study(DEATHS).run("rates", events=["Deaths"], base=["Population"], by=["Region"])
    assert [r["events"] for r in out.table("Rates")["rows"]] == [123, 1810, 238, 2171]
    assert "North had the most in number (1,810)" in out.plain()[0] and "South had the highest rate" in out.plain()[0]
    assert not out.notices()


def test_a_share_of_things_that_count_once_is_a_percentage(study):
    out = study(PAGES).run("rates", events=["Conversions"], base=["Visitors"], by=["Version"])
    assert "“B” had the higher rate of Conversions, 5.8% against 5.0% in “A”" in out.plain()[0]
    assert out.table("Do the rates differ?")["rows"][0]["p"] == pytest.approx(0.01693427, abs=1e-7)                       # fisher.test
    assert (out.table("Rates")["rows"][0]["lo"], out.table("Rates")["rows"][0]["hi"]) == pytest.approx((4.597187, 5.442443), abs=1e-5)     # prop.test


def test_rows_far_apart_widen_the_intervals(study):
    uneven = DEATHS.assign(Deaths=[100, 120, 60, 1500, 20, 200])
    out = study(uneven).run("rates", events=["Deaths"], base=["Population"], by=["Region"])
    assert any("differ more than chance" in n for n in out.notices()) and out.table("Do the rates differ?")["rows"][0]["p"] > 0.05


def test_visits_for_the_years_people_have_lived(study):
    out = study(data("study"), known=KNOWN).run("rates", events=["visits"], base=["age"], by=["region"])
    d = data("study")[["visits", "age", "region"]].dropna()
    assert out.table("Rates")["rows"][-1]["rate"] == pytest.approx(100 * d["visits"].sum() / d["age"].sum())


def test_one_rate_for_everybody(study):
    out = study(DEATHS).run("rates", events=["Deaths"], base=["Population"])
    assert out.table("Rates")["rows"][0]["rate"] == pytest.approx(1000 * 2171 / 2041000) and len(out.charts()) == 1


@pytest.mark.parametrize("change, says", [({"Cases": [1.5, 2, 3]}, "whole numbers from 0 up"), ({"Person-years": [0, 54310, 98200]}, "0 or below"), ({"Cases": [0, 0, 0]}, "0 all the way down")])
def test_what_has_no_rate_is_refused(study, change, says):
    with pytest.raises(Problem, match=says):
        study(SMOKING.assign(**change)).run("rates", events=["Cases"], base=["Person_years"], by=["Smoking"])


def test_a_count_beside_what_it_is_out_of_is_offered_as_a_rate(study):
    s = study(SMOKING)
    want = {"events": ["Cases"], "base": ["Person_years"], "by": ["Smoking"]}
    assert first(s, "groups", outcome=["Cases"], groups=["Smoking"]) == ("rates", want)
    assert first(s, "describe", vars=["Cases", "Person_years"], by=["Smoking"]) == ("rates", want)
    assert first(s, "relate", vars=["Smoking", "Cases"]) == ("rates", want)
    assert chooser.cautions(s.files, s.meta, "groups", {"outcome": ["Cases"], "groups": ["Smoking"]}) == []
    assert first(study(PAGES), "groups", outcome=["Conversions"], groups=["Version"])[0] == "rates"


def test_what_is_no_count_is_not(study):
    s = study(DEATHS.assign(Income=[21000.5, 30000.5, 25000.5, 22000.5, 31000.5, 26000.5]))
    assert first(s, "groups", outcome=["Income"], groups=["Region"])[0] != "rates"
    assert first(study(DEATHS.drop(columns="Population")), "groups", outcome=["Deaths"], groups=["Region"])[0] != "rates"
    assert out_of("Person-years") and out_of("Population") and out_of("live births") and out_of("Bed days") and not out_of("Base") and not out_of("Age")
    assert counts_of("Deaths") and not any(counts_of(x) for x in ("Mean score", "Visit", "Row number", "GDP", "Population"))


TOWNS = pd.DataFrame([("Seaside", "0-39", 10, 8000), ("Seaside", "40-64", 40, 12000), ("Seaside", "65+", 700, 20000), ("Newtown", "0-39", 55, 40000), ("Newtown", "40-64", 80, 20000), ("Newtown", "65+", 160, 4000),
                      ("Midton", "0-39", 20, 20000), ("Midton", "40-64", 70, 20000), ("Midton", "65+", 360, 10000)], columns=["Town", "Age band", "Deaths", "Population"])


def test_an_older_town_is_put_on_the_same_mix_of_ages(study):
    s = study(TOWNS)
    out = s.run("rates", events=["Deaths"], base=["Population"], by=["Town"], within=["Age_band"])
    rows = {r["group"]: r for r in out.table("Rates")["rows"]}
    assert rows["Seaside"]["rate"] == pytest.approx(18.75)
    of = {"0-39": 68000 / 154000, "40-64": 52000 / 154000, "65+": 34000 / 154000}
    assert rows["Seaside"]["same"] == pytest.approx(1000 * (of["0-39"] * 10 / 8000 + of["40-64"] * 40 / 12000 + of["65+"] * 700 / 20000))
    assert out.plain()[0].startswith("On the same mix of Age band, Newtown had the highest rate") and "Seaside looked highest (18.8)" in out.plain()[0]
    assert out.table("Do the rates differ?")["rows"][0]["p"] > 0.05


def test_the_guide_says_that_the_ages_differ(study):
    s = study(TOWNS)
    assert {v["name"]: v["measure"] for v in s.meta["variables"]}["Population"] == "scale"
    (one,) = chooser.cautions(s.files, s.meta, "groups", {"outcome": ["Deaths"], "groups": ["Town"]})
    assert one["kind"] == "mix_differs" and one["fills"]["allow"] == ["Age_band"] and "“65+” is 50% of Population in Seaside and 6% in Newtown" in one["text"]
    assert first(s, "groups", **one["fills"]) == ("rates", {"events": ["Deaths"], "base": ["Population"], "by": ["Town"], "within": ["Age_band"]})
    alike = TOWNS.assign(Population=[8000, 12000, 20000] * 3)
    s = study(alike)
    assert not [c for c in chooser.cautions(s.files, s.meta, "groups", {"outcome": ["Deaths"], "groups": ["Town"]}) if c["kind"] == "mix_differs"]


def test_a_town_with_nobody_of_an_age_cannot_be_put_on_the_mix(study):
    with pytest.raises(Problem, match="Newtown has no Population where Age band is “65\\+”"):
        study(TOWNS.drop(index=5)).run("rates", events=["Deaths"], base=["Population"], by=["Town"], within=["Age_band"])


def test_two_versions_of_a_page_as_they_are_exported(files, tmp_path):
    path = tmp_path / "ab.csv"
    path.write_text('variant,visitors,conversions,revenue\nA,"10,234",512,"£12,890"\nB,"10,198",587,"£14,020"\n', encoding="utf-8")
    df, known, _ = datasets.read_upload(str(path), "ab.csv")
    meta = files.create("ab.csv", df, known)
    assert [(v["type"], v["measure"]) for v in meta["variables"]] == [("text", "nominal")] + [("number", "scale")] * 3
    path.write_text('Step,Users\nVisited,"12,400"\nSigned up,"3,100"\nAdded card,"1,240"\nPaid,868\n', encoding="utf-8")
    assert datasets.read_upload(str(path), "ab.csv")[0]["Users"].tolist() == [12400, 3100, 1240, 868]
    top = chooser.suggest_tried(files, meta, "groups", {"outcome": ["conversions"], "groups": ["variant"]})[0]
    assert top["procedure"] == "rates" and top["slots"]["base"] == ["visitors"]


@pytest.mark.parametrize("said, is_one", [("Calls taken", True), ("Items_checked", True), ("Number of patients seen", True), ("Inspected", True), ("Parts produced", True), ("Tests failed", False), ("Patients readmitted", False), ("Orders late", False), ("Units", False)])
def test_things_gone_through_are_what_the_faulty_ones_are_out_of(said, is_one):
    assert out_of(said) is is_one


MISSED = pd.DataFrame([(r, m, n, k) for r, rows in {"North": [(43, 4), (212, 15), (120, 11)], "South": [(208, 31), (35, 3), (90, 14)], "East": [(150, 13), (61, 9), (244, 22)]}.items() for m, (n, k) in enumerate(rows, 1)],
                      columns=["Region", "Month", "Appointments", "Missed"])


def test_a_percentage_beside_its_two_counts_is_compared_by_them(study):
    """The average of several percentages takes 4 of 43 for as good as 15 of 212."""
    pct = 100 * MISSED.Missed / MISSED.Appointments
    want = {"events": ["Missed"], "base": ["Appointments"], "by": ["Region"]}
    for given in (pct.round(1), pct.round(), (pct / 100).round(2)):
        s = study(MISSED.assign(Share=given))
        assert first(s, "groups", outcome=["Share"], groups=["Region"]) == ("rates", want)
    assert chooser.suggest_tried(s.files, s.meta, "groups", {"outcome": ["Share"], "groups": ["Region"]})[0]["options"] == {"kind": "once"}
    assert first(s, "describe", vars=["Share"], by=["Region"]) == ("rates", want) and first(s, "describe", vars=["Share"], by=[])[0] != "rates"
    alone = chooser.suggest_tried(s.files, s.meta, "describe", {"vars": ["Share"]})[1]
    assert (alone["procedure"], alone["slots"]) == ("rates", {**want, "by": []}) and s.run("rates", alone["options"], **alone["slots"]).table("Rates")["rows"][0]["rate"] == pytest.approx(100 * MISSED.Missed.sum() / MISSED.Appointments.sum())
    towns = study(MISSED.assign(Share=pct.round(1), Town=[f"T{i}" for i in range(9)]).drop(columns=["Region", "Month"]))              # a row each, and nothing averaged
    alone = chooser.suggest_tried(towns.files, towns.meta, "describe", {"vars": ["Share"], "by": ["Town"]})[0]
    assert alone["procedure"] == "rates" and "average of several" not in alone["why"]
    for given in (pct.round(1) + 3, pct.round(1)[::-1].to_numpy()):         # a percentage of something else
        assert first(study(MISSED.assign(Share=given)), "groups", outcome=["Share"], groups=["Region"])[0] != "rates"


def test_so_is_one_along_time(study):
    t = pd.DataFrame({"Period": range(1, 13), "Referrals": [40, 180, 33, 90, 210, 61, 45, 150, 72, 38, 199, 84], "Seen": [30, 151, 28, 70, 180, 47, 40, 120, 61, 29, 170, 66]})
    s = study(t.assign(Share=(100 * t.Seen / t.Referrals).round(1)))
    top = chooser.suggest_tried(s.files, s.meta, "series", {"series": ["Share"], "time": ["Period"]})[0]
    assert (top["procedure"], top["slots"], top["options"]) == ("control_chart", {"series": ["Seen"], "time": ["Period"], "base": ["Referrals"]}, {"kind": "p"})
    assert "Share is Seen out of Referrals" in top["why"]


def test_a_rate_for_every_thousand_is_told_so(study):
    s = study(MISSED.assign(Rate=(1000 * MISSED.Missed / MISSED.Appointments).round(1)), known={"Rate": {"label": "Missed (per 1,000)"}})
    top = chooser.suggest_tried(s.files, s.meta, "groups", {"outcome": ["Rate"], "groups": ["Region"]})[0]
    assert (top["procedure"], top["slots"], top["options"]) == ("rates", {"events": ["Missed"], "base": ["Appointments"], "by": ["Region"]}, {"per": "1000"}) and "average of several rates" in top["why"]
    assert "per 1,000" in s.run("rates", top["options"], **top["slots"]).plain()[0]


def test_orders_are_out_of_the_sessions(study):
    """Orders can be what the late ones are out of, and beside sessions they are what some of those came to."""
    days = pd.DataFrame({"Date": pd.date_range("2025-10-01", periods=12).repeat(2), "Variant": ["Old", "New"] * 12, "Sessions": range(400, 640, 10), "Orders": [16 + i % 5 + 6 * (i % 2) for i in range(24)]})
    s = study(days)
    assert first(s, "groups", outcome=["Orders"], groups=["Variant"]) == ("rates", {"events": ["Orders"], "base": ["Sessions"], "by": ["Variant"]})
    assert first(s, "groups", outcome=["Sessions"], groups=["Variant"])[0] != "rates"
    late = study(pd.DataFrame({"Depot": ["A", "B", "C"], "Orders": [410, 380, 505], "Late": [12, 30, 14]}))
    assert first(late, "groups", outcome=["Late"], groups=["Depot"]) == ("rates", {"events": ["Late"], "base": ["Orders"], "by": ["Depot"]})
    # and along the days they are added up, not averaged
    (one,) = [c for c in chooser.cautions(s.files, s.meta, "series", {"series": ["Orders"], "time": ["Date"]}) if c["kind"] == "several_a_period"]
    assert one["fix"]["measures"] == [{"var": "Orders", "fn": "sum"}]
