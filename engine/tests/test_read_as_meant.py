# SPDX-License-Identifier: Apache-2.0
"""Figures and dates whose truth is known, written every way that people and
programs write them. What becomes a number or a date is the right one, and
what Tally cannot be sure of is left as text."""
from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd
import pytest

from tally_engine import chooser, datasets, quality, textfiles, transforms

R = np.random.default_rng(130)
N = 60
WHEN = pd.Series(pd.Timestamp("2023-01-05") + pd.to_timedelta(R.integers(0, 900 * 86_400, N), unit="s"))
MUCH = R.gamma(2, 4000, N)


def opened(files, tmp_path, said, name="Date", sep=",", beside=None):
    path = tmp_path / "file.csv"
    pd.DataFrame({"Case": [f"c{i}" for i in range(len(said))], name: list(said), **(beside or {})}).to_csv(path, index=False, sep=sep)
    df, known, details = datasets.read_upload(str(path), "file.csv")
    meta = files.adopt("file.csv", df, known, {"kind": "upload", **details}, dates=True)
    v = next(v for v in meta["variables"] if v["name"] == name or v.get("label") == name)
    return files.read_frame(meta)[v["name"]], v, meta, " ".join(details["notes"])


@pytest.mark.parametrize("way", ["%d%b%Y", "%d%b%y", "%d%b%Y:%H:%M:%S", "%d. %B %Y", "%d. %b. %Y", "%a %b %d %H:%M:%S %Y", "%a %b %d %H:%M:%S +0000 %Y", "%a %b %d %Y %H:%M:%S GMT+0000 (Greenwich Mean Time)",
                                 "%d%m%Y", "%m%d%Y", "%y%m%d", "%d%m%y", "%m%d%y", "%y-%m-%d", "%y/%m/%d", "%y-%m-%d %H:%M"])
@pytest.mark.parametrize("upper", [False, True])
def test_a_date_is_the_day_it_was(files, tmp_path, way, upper):
    said = WHEN.dt.strftime(way)
    read, v, _, _ = opened(files, tmp_path, said.str.upper() if upper else said)
    assert v["type"] == "date"
    cut = "s" if "%S" in way else "min" if "%M" in way else "D"
    assert (read == WHEN.dt.floor(cut)).all()


def test_births_are_in_the_past(files, tmp_path):
    born = pd.Series(pd.Timestamp("1931-02-03") + pd.to_timedelta(R.integers(0, 27_000, N), unit="D"))
    read, _, _, _ = opened(files, tmp_path, born.dt.strftime("%d%m%y"), "DOB")
    assert (read == born).all() and read.max() < pd.Timestamp(dt.date.today())


@pytest.mark.parametrize("name, said", [("Ref", ["040925", "041022", "110324"] * 5), ("Date", ["010203", "020304", "030405"] * 5), ("Date", ["01-02-03", "02-03-04", "03-04-05"] * 5), ("Date", ["25-12-19", "25-12-20", "25-12-21"] * 5), ("Date", ["251219", "251220", "251221"] * 5), ("Date", ["170423", "180423", "190423"] * 5), ("Date", ["05042025", "06042025", "07042025"] * 5), ("Kit", ["1.2.10", "1.2.11", "2.4.09"] * 5)])
def test_no_date_is_made_where_two_ways_would_do(files, tmp_path, name, said):
    assert opened(files, tmp_path, said, name)[1]["type"] != "date"


@pytest.mark.parametrize("name, said, why", [
    ("Sample", ["72E4", "93E10", "5E3", "10E1"], "an exponent"), ("SIC", ["01.11", "01.12", "10.10"], "lose the 0"),
    ("Section", ["3.1", "3.2", "3.10", "3.11"], "3.10, which is not 3.1"), ("Version", ["1.9", "1.10", "2.0"], "1.10, which is not 1.1"), ("Room", ["2.1", "2.10", "3.4"], "2.10"), ("Mobile", ["+447700900123", "+447700900456", "+4915123456789"], "phone numbers"),
])
def test_a_code_that_could_be_a_number_is_kept(files, tmp_path, name, said, why):
    read, v, meta, notes = opened(files, tmp_path, said * 5, name)
    assert v["type"] == "text" and read.tolist() == said * 5 and why in notes
    assert "numbers_as_text" not in [f["id"] for f in quality.check(meta, files.read_frame(meta))["findings"]], "and is not offered back as numbers"


@pytest.mark.parametrize("name, said", [("Cells", ["1e5", "3e6", "2e5"]), ("Cells", ["1.5e5", "3.0e6", "2.25e5"]), ("Price", ["3.1", "3.10", "4.25"]), ("Section area", ["3.10", "3.15", "2.20"]), ("Share", ["0.10", "0.25", "0.7"]), ("Section", ["3.10", "3.15", "2.20"]), ("Change", ["+120000000", "+450000000", "-20000000"])])
def test_a_figure_is_still_a_figure(files, tmp_path, name, said):
    read, v, _, _ = opened(files, tmp_path, said * 5, name)
    assert v["type"] == "number" and read.tolist() == [float(x) for x in said * 5]


@pytest.mark.parametrize("sep", [";", "\t"])
@pytest.mark.parametrize("unit", ["%", " %", " €", ""])
def test_two_columns_are_parted_where_the_headings_are(files, tmp_path, sep, unit):
    """Every row had one semicolon and one comma, and the comma was taken for the one that parts them."""
    said = [f"{x:,.1f}".replace(",", "_").replace(".", ",").replace("_", ".") + unit for x in MUCH]
    read, v, meta, _ = opened(files, tmp_path, said, "Share", sep)
    assert [x["name"] for x in meta["variables"]] == ["Case", "Share"]
    if v["type"] == "number":
        assert np.allclose(read, MUCH.round(1))
    else:
        assert read.iloc[0] == said[0]


def ways_of(files, meta):
    found = [f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "dates_two_ways"]
    return found[0] if found else None


@pytest.mark.parametrize("said, name, truth, first", [
    (["25/12/19", "25/12/20", "25/12/21"], "Date", ["2019-12-25", "2020-12-25", "2021-12-25"], "day"),
    (["25/12/19", "25/12/20", "25/12/21"], "Date", ["2025-12-19", "2025-12-20", "2025-12-21"], "year"),
    (["251219", "251220", "251221"], "Date seen", ["2025-12-19", "2025-12-20", "2025-12-21"], "year"),
    (["010524", "020524", "030624"], "When", ["2024-01-05", "2024-02-05", "2024-03-06"], "month"),
    (["05042025", "06042025", "07042025"], "Date", ["2025-04-05", "2025-04-06", "2025-04-07"], "day"),
])
def test_the_person_says_which_part_comes_first(files, tmp_path, said, name, truth, first):
    _, v, meta, _ = opened(files, tmp_path, [*said * 5, None], name)
    found = ways_of(files, meta)
    assert "fix" not in found and found["vars"][0]["note"].startswith(f"“{said[0]}” may be ")
    way = next(w for w in found["ways"] if w["args"]["first"] == first)
    assert str(pd.Timestamp(truth[0]).year) in way["label"]
    made = transforms.apply(files, meta["id"], way["op"], way["args"])["meta"]
    new = next(x for x in made["variables"] if x["name"] == v["name"])
    read = files.read_frame(made)[v["name"]]
    assert new["type"] == "date" and new["measure"] == "scale" and read.dropna().dt.strftime("%Y-%m-%d").tolist() == truth * 5 and read.isna().sum() == 1
    assert ways_of(files, made) is None


@pytest.mark.parametrize("name, said", [("Kit", ["11-06-04", "12-05-03", "10-05-03"]), ("Date", ["1,250", "1,310", "2,480"]), ("Day", ["1", "2", "3"]), ("Date", ["Mon", "Tue", "Wed"]), ("When", ["99-99-99", "88-88-88", "77-77-77"]), ("Birth weight", ["251219", "261220", "271221"])])
def test_nothing_is_asked_of_what_is_no_date(files, tmp_path, name, said):
    assert ways_of(files, opened(files, tmp_path, said * 5, name)[2]) is None


def test_the_guide_says_that_such_dates_are_in_no_order(files, tmp_path):
    _, v, meta, _ = opened(files, tmp_path, ["25/12/19", "25/12/20", "25/12/21"] * 5, beside={"Sales": range(15), "Town": ["Hull", "York", "Leeds"] * 5})
    slots = {"series": ["Sales"], "time": [v["name"]]}
    (one,) = chooser.cautions(files, meta, "series", slots)
    assert one["kind"] == "dates_two_ways" and "with the day or the year first" in one["text"]
    made = transforms.apply(files, meta["id"], "as_dates", ways_of(files, meta)["ways"][0]["args"])["meta"]
    assert "dates_two_ways" not in [c["kind"] for c in chooser.cautions(files, made, "series", slots) + chooser.cautions(files, meta, "groups", {"outcome": ["Sales"], "groups": ["Town"]})]


def test_the_same_question_is_asked_once_of_dates_alike(files, tmp_path):
    _, _, meta, _ = opened(files, tmp_path, ["25/12/19", "25/12/20", "25/12/21"] * 5, "Date in", beside={"Date out": ["26/12/19", "26/12/20", "26/12/21"] * 5})
    found = ways_of(files, meta)
    assert [v["name"] for v in found["vars"]] == found["ways"][0]["args"]["vars"] and len(found["vars"]) == 2


def test_one_that_can_be_read_other_ways_is_asked_about_next(files, tmp_path):
    _, _, meta, _ = opened(files, tmp_path, ["25/12/19", "25/12/20", "25/12/21"] * 5, "Date in", beside={"Date out": ["010524", "030624", "020724"] * 5})
    found = ways_of(files, meta)
    assert len(found["vars"]) == 1 and "Date_out can be read in other ways, and is asked about next." in found["detail"]
    made = transforms.apply(files, meta["id"], "as_dates", found["ways"][0]["args"])["meta"]
    assert [v["name"] for v in ways_of(files, made)["vars"]] == ["Date_out"]


def test_births_read_with_the_day_first_are_in_the_past(files, tmp_path):
    read = textfiles.dates_in_order(pd.Series(["01/02/34", "03/04/12"]), "day", "Date of birth")
    assert read.dt.year.tolist() == [1934, 2012]


def test_an_order_that_does_not_fit_is_refused(files, tmp_path):
    _, v, meta, _ = opened(files, tmp_path, ["25/12/19", "25/12/20", "25/12/21"] * 5)
    for first in ("month", "week"):
        with pytest.raises(datasets.Problem):
            transforms.apply(files, meta["id"], "as_dates", {"vars": [v["name"]], "first": first})


def test_a_title_over_a_table_is_still_no_heading():
    table = textfiles.look_at_text("Sales, all shops\nShop;Sales\n" + "".join(f"S{i};{i * 7}\n" for i in range(9)))
    assert table.columns == ["Shop", "Sales"]
