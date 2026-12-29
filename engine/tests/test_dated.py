"""A date kept in parts: year, month and day in columns of their own."""
import numpy as np
import pandas as pd
import pytest

from tally_engine import chooser, dated, quality, transforms
from tally_engine.datasets import Files, Problem
from tally_engine.storage import LocalStore


@pytest.fixture()
def kept(tmp_path):
    files = Files(LocalStore(str(tmp_path)))

    def one(d: pd.DataFrame):
        meta = files.adopt("d", d, {}, {"kind": "upload"}, dates=True)
        return files, meta
    return one


def weather() -> pd.DataFrame:
    return pd.DataFrame([(y, m, 14 - 8 * np.cos((m - 1) / 6 * np.pi) + (y - 2020) * 0.1) for y in range(2020, 2024) for m in range(1, 13)], columns=["yyyy", "mm", "tmax"])


def test_year_and_month_become_one_date(kept):
    files, meta = kept(weather())
    found = next(f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["title"] == "A date in parts")
    said = transforms.apply(files, meta["id"], found["fix"]["op"], found["fix"]["args"])["say"]
    meta = files.read_meta(meta["id"])
    assert [v["name"] for v in meta["variables"]] == ["yyyy", "mm", "Month", "tmax"] and said == "Month made from yyyy and mm, as the first of each month."
    assert files.read_frame(meta)["Month"].tolist()[:2] == [pd.Timestamp("2020-01-01"), pd.Timestamp("2020-02-01")]
    assert not any(f["title"] == "A date in parts" for f in quality.check(meta, files.read_frame(meta))["findings"]), "and it is not said again"


def test_the_guide_offers_it_for_a_series(kept):
    files, meta = kept(weather())
    c = next(c for c in chooser.cautions(files, meta, "series", {"series": ["tmax"]}) if c["kind"] == "date_in_parts")
    transforms.apply(files, meta["id"], c["fix"]["op"], {k: v for k, v in c["fix"].items() if k != "op"})
    meta = files.read_meta(meta["id"])
    first = chooser.suggest_tried(files, meta, "series", {"series": ["tmax"], "time": [c["fills"]["time"]]})[0]
    assert "refused" not in first


def test_with_a_day_and_a_month_in_words(kept):
    files, meta = kept(pd.DataFrame({"Year": [2024.0] * 9 + [None], "Month": ["Jan", "Feb", "March", "Apr.", "may", "June", "Jul", "Sept", "Dec", "Dec"], "Day": [31, 29, 1, 2, 30, 31, 8, 9, 25, 26]}))
    out = transforms.apply(files, meta["id"], "one_date", {"year": "Year", "month": "Month", "day": "Day"})
    made = files.read_frame(files.read_meta(meta["id"]))["Date"]
    assert made.iloc[1] == pd.Timestamp("2024-02-29") and made.isna().tolist() == [False] * 5 + [True] + [False] * 3 + [True] and "1 case had no such day in the calendar" in out["say"]


@pytest.mark.parametrize("d", [
    {"Year": [2020, 2021, 2022] * 4, "Month of service": list(range(1, 13))}, {"Year": list(range(12)), "Month": list(range(1, 13))}, {"Year": [2020] * 12, "Month": list(range(13, 25))},
    {"Year": [2020] * 12, "Month": list(range(1, 13)), "Seen": pd.date_range("2024-01-05", periods=12)}, {"Year": [2020] * 12, "Year.": [2021] * 12, "Month": list(range(1, 13))},
])
def test_what_is_no_date_in_parts(kept, d):
    files, meta = kept(pd.DataFrame(d))
    df = files.read_frame(meta)
    assert dated.parts(meta["variables"], lambda n: df[n]) is None


def test_a_day_of_the_week_is_no_day_of_the_month(kept):
    files, meta = kept(pd.DataFrame({"year": [2020] * 14, "month": [1, 2] * 7, "day": list(range(1, 8)) * 2}))
    df = files.read_frame(meta)
    assert dated.parts(meta["variables"], lambda n: df[n]) == {"year": "year", "month": "month"}


def test_what_cannot_be_put_together(kept):
    files, meta = kept(weather())
    for o, said in (({"year": "yyyy"}, "the one that holds the month"), ({"year": "yyyy", "month": "yyyy"}, "in two places"), ({"year": "mm", "month": "tmax"}, "do not make a date")):
        with pytest.raises(Problem, match=said):
            transforms.apply(files, meta["id"], "one_date", o)


@pytest.mark.parametrize("hours", [[f"{h:02d}:00:00" for h in range(1, 25)], [f"{(h - 1) % 12 + 1}.15 {'am' if h < 12 else 'pm'}" for h in range(24)], list(range(24))])
def test_a_date_and_the_time_beside_it(kept, hours):
    files, meta = kept(pd.DataFrame([(pd.Timestamp(2025, 2, d), h, d + i % 7 + 0.5) for d in range(1, 11) for i, h in enumerate(hours)], columns=["Date", "Hour" if isinstance(hours[0], int) else "Time", "NO2"]))
    found = next(f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["title"] == "A date and its time apart")
    for slots in ({"series": ["NO2"]}, {"series": ["NO2"], "time": ["Date"]}):
        (c,) = [c for c in chooser.cautions(files, meta, "series", slots) if c["kind"] == "date_in_parts"]
        assert c["fills"] == {"time": "When"}
    transforms.apply(files, meta["id"], found["fix"]["op"], found["fix"]["args"])
    meta = files.read_meta(meta["id"])
    when = files.read_frame(meta)["When"]
    assert when.is_monotonic_increasing and when.is_unique and when.iloc[23] == (pd.Timestamp("2025-02-02") if hours[0] == "01:00:00" else when.iloc[23])
    assert not any(f["title"] == "A date and its time apart" for f in quality.check(meta, files.read_frame(meta))["findings"])
    assert chooser.suggest_tried(files, meta, "series", {"series": ["NO2"], "time": ["When"]})[0]["options"].get("period") == 24


def test_a_start_and_an_end_are_left_apart(kept):
    files, meta = kept(pd.DataFrame({"Date": pd.date_range("2025-01-01", periods=12).repeat(2), "Start time": ["09:00", "10:30", "13:15"] * 8, "End time": ["10:00", "12:30", "15:15"] * 8}))
    df = files.read_frame(meta)
    assert dated.moment(meta["variables"], lambda n: df[n]) is None
    with pytest.raises(Problem, match="does not hold dates"):
        transforms.apply(files, meta["id"], "one_date", {"date": "Start_time", "time": "End_time"})


def by_quarter(year=lambda y: f"{y}/{str(y + 1)[2:]}", quarter=lambda q: f"Q{q}"):
    rows = [(town, year(y), quarter(q), 100 + 3 * i + 9 * (q == 4) + (i * 7) % 5) for t, town in enumerate(("Ashby", "Borley")) for i, (y, q) in enumerate((y, q) for y in range(2019, 2026) for q in (1, 2, 3, 4))]
    return pd.DataFrame(rows, columns=["Council", "Financial year", "Quarter", "Waste"])


@pytest.mark.parametrize("year, quarter, first", [(lambda y: f"{y}/{str(y + 1)[2:]}", lambda q: f"Q{q}", "2019/20 Q1"), (int, int, "2019 Q1"), (lambda y: f"FY{y}", lambda q: f"Quarter {q}", "2019 Q1")])
def test_a_year_and_a_quarter_are_put_together(kept, year, quarter, first):
    files, meta = kept(by_quarter(year, quarter)[:28])
    found = next(f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["title"] == "A date in parts")
    assert found["fix"]["args"] == {"year": "Financial_year", "quarter": "Quarter"}
    (c,) = [c for c in chooser.cautions(files, meta, "series", {"series": ["Waste"], "time": ["Financial_year"]}) if c["kind"] == "date_in_parts"]
    transforms.apply(files, meta["id"], c["fix"].pop("op"), c["fix"])
    meta = files.read_meta(meta["id"])
    when = c["fills"]["time"]
    assert when == "Year_and_quarter" and files.read_frame(meta)[when].tolist()[0] == first and not any(f["title"] == "A date in parts" for f in quality.check(meta, files.read_frame(meta))["findings"])
    assert not chooser.cautions(files, meta, "series", {"series": ["Waste"], "time": [when]})
    best = chooser.suggest_tried(files, meta, "series", {"series": ["Waste"], "time": [when]})[0]
    assert best["procedure"] == "smoothing" and best["options"]["period"] == 4


def test_questions_called_q_are_no_quarters(kept):
    files, meta = kept(pd.DataFrame({"Year": [2024, 2025] * 6, "Q1": [1, 2, 3, 4] * 3, "Q2": [4, 3, 2, 1] * 3}))
    df = files.read_frame(meta)
    assert dated.parts(meta["variables"], lambda n: df[n]) is None
    files, meta = kept(pd.DataFrame({"Year": [2024, 2025] * 6, "Quarter": ["Old Town", "Docks", "Market"] * 4}))
    df = files.read_frame(meta)
    assert dated.parts(meta["variables"], lambda n: df[n]) is None


def test_percentages_of_a_period_are_averaged_and_never_added_up(kept):
    files, meta = kept(by_quarter().rename(columns={"Waste": "Recycling rate (%)"}).assign(**{"Recycling rate (%)": lambda d: d["Recycling rate (%)"] / 5}))
    rate = meta["variables"][3]["name"]
    c = next(c for c in chooser.cautions(files, meta, "series", {"series": [rate], "time": ["Quarter"]}))
    assert c["kind"] == "date_in_parts"
    transforms.apply(files, meta["id"], c["fix"].pop("op"), c["fix"])
    meta = files.read_meta(meta["id"])
    (c,) = chooser.cautions(files, meta, "series", {"series": [rate], "time": [c["fills"]["time"]]})
    assert c["kind"] == "several_a_period"
    assert c["fix_label"].startswith("Average") and "or" not in c and "Add" not in c["text"]
