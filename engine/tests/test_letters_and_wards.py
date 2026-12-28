"""Three figures under three letters, scales told by a letter, dates with a
time and no year, and gaps that would make an empty group."""
import datetime as dt

import pandas as pd

from tally_engine import chooser, quality, textfiles, transforms
from tally_engine.ratings import grades


def _split(files, name, answers):
    meta = files.adopt("f", pd.DataFrame({name: answers}), {}, {"kind": "upload"}, dates=True)
    fix = next(f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "two_readings")
    transforms.apply(files, meta["id"], fix["fix"]["op"], fix["fix"]["args"])
    meta = files.read_meta(meta["id"])
    return fix, files.read_frame(meta), {v["name"]: v.get("label") for v in meta["variables"]}


def test_kills_deaths_and_assists(files):
    fix, df, labels = _split(files, "K/D/A", [f"{i % 9}/{i % 5}/{i % 13}" for i in range(40)])
    assert fix["title"].startswith("Several")
    assert [labels[c] for c in df.columns[1:]] == ["K", "D", "A"]
    assert df.iloc[7, 1:].tolist() == [7, 2, 7]


def test_a_date_is_not_three_figures():
    from tally_engine import amounts
    assert amounts.two_readings([f"{d}/3/26" for d in range(1, 20)], "D/M/Y") is None


def test_a_coma_score_has_its_total_first(files):
    said = [f"E{e}V{v}M{m}" for e in (2, 3, 4) for v in (3, 4, 5) for m in (4, 5, 6)]
    _, df, _ = _split(files, "GCS", said)
    assert df["GCS_total"].tolist() == [int(a[1]) + int(a[3]) + int(a[5]) for a in said]
    assert {"GCS_eyes", "GCS_verbal", "GCS_motor"} <= set(df.columns)


def test_scales_of_letters_are_in_their_order():
    assert grades(["A", "D", "F", "O", "R"], "DAFOR").steps == ("R", "O", "F", "A", "D")
    assert grades(["1", "+", "r", "2", "5"], "Braun-Blanquet").steps == ("r", "+", "1", "2", "5")
    assert grades(["P", "A", "U", "V"], "AVPU").steps == ("A", "V", "P", "U")
    assert grades(["P", "A", "U", "V"], "Team") is None


def test_a_day_and_a_time_with_no_year():
    s = pd.Series(["02/03 06:12", "02/03 10:05", "03/03 06:20", "04/03 14:08"], name="Time")
    read, year = textfiles.days_of_no_year(s, today=dt.date(2026, 12, 28))
    assert year == 2026
    assert read.tolist() == [pd.Timestamp(2026, 3, 2, 6, 12), pd.Timestamp(2026, 3, 2, 10, 5), pd.Timestamp(2026, 3, 3, 6, 20), pd.Timestamp(2026, 3, 4, 14, 8)]
    assert textfiles.days_of_no_year(pd.Series(["1/2 06:12", "round 2", "3/4 06:20"], name="Time")) is None


def test_a_date_with_points_and_the_year_first():
    s = pd.Series([f"2026.01.{d:02d}" for d in range(5, 25)], name="Date")
    assert textfiles.dates(s)[0].iloc[0] == pd.Timestamp(2026, 1, 5)
    assert textfiles.dates(pd.Series([f"2023.{a}.{b}" for a in range(1, 5) for b in range(1, 6)], name="Version"))[0] is None


def test_gaps_that_would_make_an_empty_group_are_left(files):
    breast = [True, False] * 40
    d = pd.DataFrame({"Side": [("L", "R")[i // 2 % 2] if b else None for i, b in enumerate(breast)], "Minutes": [i % 17 + 5.0 if b else None for i, b in enumerate(breast)], "Slept": [i % 23 + 30.0 for i in range(80)]})
    meta = files.adopt("baby", d, {}, {"kind": "upload"}, dates=True)
    kinds = lambda y: [c["kind"] for c in chooser.cautions(files, meta, "groups", {"outcome": [y], "groups": ["Side"]})]
    assert "gaps_beside" not in kinds("Minutes")
    assert "gaps_beside" in kinds("Slept")


def test_heart_rates_are_averaged_and_not_added_up():
    assert chooser._TO_AVERAGE.search("HR") and chooser._TO_AVERAGE.search("SpO2") and chooser._TO_AVERAGE.search("NEWS2")
    assert not chooser._TO_AVERAGE.search("Sales")
