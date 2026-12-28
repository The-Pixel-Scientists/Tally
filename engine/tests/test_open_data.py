"""Tables as the World Bank, Eurostat and the air quality network hand them out."""

import pytest
from tally_engine import chooser, published, quality, transforms
from tally_engine.procedures import run

pd = pytest.importorskip("pandas")

COUNTRIES = {"France": "FRA", "United Kingdom": "GBR", "Kenya": "KEN", "Japan": "JPN", "South Africa": "ZAF", "Aruba": "ABW"}
GROUPS = {"World": "WLD", "High income": "HIC", "Euro area": "EMU", "Sub-Saharan Africa (excluding high income)": "SSA", "Latin America & Caribbean": "LCN"}


def asked(files, df, **slots):
    meta = files.adopt("table", df, {}, {"kind": "upload"}, dates=True)
    goal = slots.pop("goal")
    return meta, next((c for c in chooser.cautions(files, meta, goal, slots) if c["kind"] == "for_everybody"), None)


def by_year():
    return pd.DataFrame([{"Country Name": n, "Country Code": c, "Year": y, "Life expectancy": 60 + 3 * i % 17 + (y - 1990) / 5}
                         for i, (n, c) in enumerate({**COUNTRIES, **GROUPS}.items()) for y in range(1990, 2025)])


def test_the_world_is_not_one_more_country(files):
    meta, said = asked(files, by_year(), goal="groups", outcome=["Life_expectancy"], groups=["Country_Name"])
    assert "“World” and 4 more are groups of the other countries, and no more countries to compare." in said["text"]
    found = next(f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "for_everybody")
    assert found["title"] == "Groups of countries among the countries" and [v["name"] for v in found["vars"]] == ["Country_Name"]
    transforms.apply(files, meta["id"], "select", {"expr": said["fix"]["expr"]})
    out = run("frequencies", {"slots": {"vars": ["Country_Name"]}, "options": {}}, files, files.read_meta(meta["id"]))
    assert out["blocks"][0]["text"].startswith(f"All {len(COUNTRIES)} answers for Country Name")


def test_a_line_over_the_years_is_the_worlds(files):
    _, said = asked(files, by_year(), goal="series", series=["Life_expectancy"], time=["Year"])
    assert said["fix"]["expr"] == 'Country_Name = "World"' and said["fix_label"] == "Keep only “World”"
    _, said = asked(files, by_year()[lambda d: d["Country Name"] != "World"], goal="series", series=["Life_expectancy"], time=["Year"])
    assert said["fix"]["expr"].startswith("Country_Name not in ("), "no other group is all of them"


def test_one_year_has_a_row_for_each(files):
    _, said = asked(files, by_year()[lambda d: d["Year"] == 2023], goal="describe", vars=["Life_expectancy"])
    assert said["fix_label"] == "Leave out the groups of countries" and "the same countries in it more than once" in said["text"]


@pytest.mark.parametrize("held, groups", [
    ({"FRA", "GBR", "KEN", "WLD", "HIC", "ABW"}, {"WLD", "HIC"}),
    ({"AT", "BE", "DE", "FR", "EL", "EU27_2020", "EA20"}, {"EU27_2020", "EA20"}),
    ({"France", "Germany", "Italy", "European Union - 27 countries (from 2020)", "Euro area – 20 countries (from 2023)"}, {"European Union - 27 countries (from 2020)", "Euro area – 20 countries (from 2023)"}),
    ({"France", "Kenya", "Japan", "Europe", "Low-income countries", "South Africa", "Central African Republic", "North Macedonia"}, {"Europe", "Low-income countries"}),
    ({"France", "Kenya", "Japan", "South Africa"}, set()),
    ({"Africa", "Asia", "Europe", "South America"}, set()),
    ({"North", "South", "East", "World"}, set()),
    (set("ABCDEFGHIJKLMNOPQRSTUVWXYZ"), set()),
    ({"F", "M", "_T"}, {"_T"}),
])
def test_which_are_groups_of_countries(held, groups):
    assert published.for_all_of(held) == groups


def test_eurostats_t_is_both_sexes(files):
    df = pd.DataFrame([{"sex": s, "geo": g, "Year": y, "Value": 4 + i + j + (y % 5) / 7 + k} for i, g in enumerate(("AT", "BE", "EL")) for j, y in enumerate(range(2012, 2025)) for k, s in enumerate("FMT")])
    _, said = asked(files, df.copy(), goal="groups", outcome=["Value"], groups=["sex"])
    assert said["fix"]["expr"] == 'sex <> "T"'
    answers = pd.DataFrame({"sex": list("FMTFM") * 40, "score": range(200)})
    assert asked(files, answers, goal="groups", outcome=["score"], groups=["sex"])[1] is None, "in a survey it is an answer"


def test_a_reading_on_every_hour_is_by_the_hour_already(files):
    df = pd.DataFrame({"Time": [f"{h:02d}:00" for h in range(24)] * 10, "NO2": [20 + h % 9 + d / 3 for d in range(10) for h in range(24)]})
    meta = files.adopt("air", df, {}, {"kind": "upload"}, dates=True)
    assert not [c for c in chooser.cautions(files, meta, "groups", {"outcome": ["NO2"], "groups": ["Time"]}) if c["kind"] == "times_apart"]
