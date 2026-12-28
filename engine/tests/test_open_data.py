"""Tables as the World Bank, Eurostat and the air quality network hand them out."""

import pytest
from tally_engine import chooser, published, quality, transforms
from tally_engine.datasets import read_upload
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


def opened(tmp_path, text, name="file.csv"):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return read_upload(path, name)


GAUGE = """# ---------------------------------- WARNING ----------------------------------------
# Some of the data that you have obtained may be provisional.
#
# Data provided for site 01646500
#            TS   parameter     statistic     Description
#        68478       00060     00003     Discharge, cubic feet per second (Mean)
#
"""


def test_a_river_gauges_remarks_and_widths_are_no_cases(tmp_path):
    rows = "".join(f"USGS\t01646500\t2025-01-{d:02d}\t{9000 + d * 37}\tA\n" for d in range(1, 29))
    df, known, details = opened(tmp_path, GAUGE + "agency_cd\tsite_no\tdatetime\t68478_00060_00003\t68478_00060_00003_cd\n5s\t15s\t20d\t14n\t10s\n" + rows, "gauge.txt")
    assert len(df) == 28 and str(df.iloc[0]["site_no"]) == "01646500" and "7 lines that begin with #" in " ".join(details["notes"])
    labels = {v["label"] for v in known.values() if "label" in v}
    assert labels == {"Discharge, cubic feet per second (Mean)", "Discharge, cubic feet per second (Mean), how good the reading is"}


def test_the_last_remark_can_be_the_headings(tmp_path):
    df, _, _ = opened(tmp_path, "# Global mean temperature\n# Source: a met office\n# Year,Anomaly,Error\n" + "".join(f"{y},{(y - 1950) / 90:.2f},0.05\n" for y in range(1900, 1960)))
    assert list(df.columns) == ["Year", "Anomaly", "Error"] and len(df) == 60
    df, _, _ = opened(tmp_path, "#,Name,Score\n" + "".join(f"{i},Pupil {i},{40 + i}\n" for i in range(1, 30)))
    assert list(df.columns)[1:] == ["Name", "Score"] and len(df) == 29, "one line that begins with # is headings"
    df, _, _ = opened(tmp_path, "Tag,Uses\n" + "".join(f"#tag{i},{40 + i}\n" for i in range(1, 30)))
    assert len(df) == 29


def test_a_total_over_the_cases_and_a_footer_are_no_cases(tmp_path):
    views = [120 + 7 * i for i in range(30)]
    df, _, _ = opened(tmp_path, "Content,Title,Views,Average view duration\n" + f"Total,,{sum(views)},0:03:12\n" + "".join(f"v{i},How to {i},{v},0:0{i % 5}:1{i % 10}\n" for i, v in enumerate(views)))
    assert len(df) == 30
    footer = '""\n"Deals by owner"\n"Copyright (c) 2000-2026 salesforce.com, inc. All rights reserved."\n"Generated By: Ann Lee 28/12/2026 10:15"\n'
    df, _, details = opened(tmp_path, '"Owner","Account","Stage","Amount"\n' + "".join(f'"Bo","Account {i}","Won","{100 + i * 13}"\n' for i in range(30)) + footer)
    assert len(df) == 30 and "The 3 lines under the table are not counted as cases" in " ".join(details["notes"])


def test_followers_lost_are_not_a_code_for_no_answer(files):
    gained = pd.DataFrame({"Video": [f"v{i}" for i in range(60)], "Subscribers": [-2, -1, -1, *[i % 14 for i in range(57)]]})
    meta = files.adopt("videos", gained, {}, {"kind": "upload"})
    assert "no_answer_codes" not in [f["id"] for f in quality.check(meta, files.read_frame(meta))["findings"]]


def test_what_a_value_is_can_be_told_in_another_column(files):
    what = "Smoking prevalence in adults (18+)"
    d = pd.DataFrame({"Indicator ID": 92443, "Indicator Name": what, "Unit": "%", "Area": [f"Town {i}" for i in range(30)], "Value": [12 + i / 10 for i in range(30)], "Count": range(200, 230), "Denominator": range(1500, 1530)})

    def found(d):
        m = files.adopt("other", d.copy(), {}, {"kind": "upload"})
        return next((f for f in quality.check(m, files.read_frame(m))["findings"] if f["id"] == "said_beside"), None)

    assert found(d.assign(**{"Indicator Name": [what, "Obesity"] * 15})) is None and found(d.rename(columns={"Value": "Smokers"})) is None
    meta = files.adopt("table", d, {}, {"kind": "upload"})
    said = next(f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "said_beside")
    assert said["vars"] == [{"name": "Value", "note": f"to be labelled “{what} (%)”"}]
    meta = transforms.apply(files, meta["id"], said["fix"]["op"], said["fix"]["args"])["meta"]
    plain = next(b["text"] for b in run("descriptives", {"slots": {"vars": ["Value"]}, "options": {}}, files, meta)["blocks"] if b["type"] == "sentence" and b["plain"])
    assert plain.startswith(f"On average, {what}") and "said_beside" not in [f["id"] for f in quality.check(meta, files.read_frame(meta))["findings"]]
    rate = run("rates", {"slots": {"events": ["Count"], "base": ["Denominator"]}, "options": {}}, files, meta)
    assert next(b["text"] for b in rate["blocks"] if b["type"] == "sentence" and b["plain"]).startswith("The rate: ")
