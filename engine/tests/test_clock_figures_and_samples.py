"""Times typed as 0835, dates typed as 01/03, and several readings of each sample."""
import numpy as np
import pandas as pd
import pytest

from tally_engine import chooser, datasets, quality, transforms

RNG = np.random.default_rng(76)


def opened(files, tmp_path, rows, name="f.csv"):
    path = tmp_path / name
    if name.endswith(".csv"):
        path.write_text("\n".join(",".join(map(str, r)) for r in rows) + "\n")
    else:
        pd.DataFrame(rows[1:], columns=rows[0]).to_excel(path, index=False)
    df, known, more = datasets.read_upload(str(path), name)
    return files.adopt("f", df, known, {"kind": "upload", **more}, dates=True), more["notes"]


FLIGHTS = [["Flight", "Sched dep", "Actual dep"], *([f"BA{i}", f"{6 + i % 16:02}{5 * (i % 12):02}", f"{6 + i % 16:02}{5 * (i % 12) + (i % 4):02}"] for i in range(40))]


@pytest.mark.parametrize("name", ["f.csv", "f.xlsx"])
def test_a_timetable_in_figures_is_read_as_times(files, tmp_path, name):
    meta, notes = opened(files, tmp_path, FLIGHTS, name)
    assert any("times of day written as figures, so 0600 was read as 06:00" in n for n in notes) and not any("codes that start with 0" in n for n in notes)
    late = next(f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "start_and_finish")
    transforms.apply(files, meta["id"], late["fix"]["op"], late["fix"]["args"])
    made = files.read_frame(files.read_meta(meta["id"])).iloc[:, -1]
    assert sorted(set(made)) == [0, 1, 2, 3]


def test_a_nought_that_was_lost_and_a_length_of_time(files, tmp_path):
    """930 beside 1510 is half past nine. A time taken is no time of day, nor is a case number."""
    rows = [["time", "time taken", "Start ref", "End"]] + [[(h := 8 + i // 6) * 100 + 10 * (i % 6), 100 * (1 + i % 15) + i % 50, f"{i + 1:04}", i * 7] for i in range(60)]
    meta, notes = opened(files, tmp_path, rows)
    frame = files.read_frame(meta)
    assert frame["time"].tolist()[:2] == ["08:00", "08:10"] and frame["time_taken"].dtype.kind in "if" and frame["Start_ref"].tolist()[0] == "0001" and frame["End"].dtype.kind in "if"


def test_a_day_and_a_month_and_no_year(files):
    days = pd.date_range("2025-03-01", periods=60)
    d = pd.DataFrame({"Date": days.strftime("%d/%m"), "Seen": days.strftime("%m/%d"), "Mark": [f"{1 + i % 12}/12" for i in range(60)]})
    meta = files.adopt("diary", d, {}, {"kind": "upload"}, dates=True)
    found = next(f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "dates_no_year")
    assert [v["name"] for v in found["vars"]] == ["Date", "Seen"]                  # a mark out of 12 is no date
    transforms.apply(files, meta["id"], found["fix"]["op"], {**found["fix"]["args"], "year": 2025})
    read = files.read_frame(files.read_meta(meta["id"]))
    assert (read["Date"] == days).all() and (read["Seen"] == days).all()


def test_genes_come_before_readings_and_readings_before_the_test(files):
    rows = [(f"{t[0]}{r}", g, b + (2 if t == "Drug" else 0) + RNG.normal(0, .3), t) for t in ("Control", "Drug") for r in range(1, 5) for g, b in (("GAPDH", 18), ("IL6", 27), ("TNF", 30)) for _ in range(4)]
    meta = files.adopt("plate", pd.DataFrame(rows, columns=["Sample", "Target", "Ct", "Treatment"]), {}, {"kind": "upload"})
    ask = {"outcome": ["Ct"], "groups": ["Treatment"]}
    first = chooser.cautions(files, meta, "groups", ask)[0]
    assert first["kind"] == "several_kinds" and first["fills"] == {"allow": ["Target"]}
    second = chooser.cautions(files, meta, "groups", {**ask, **first["fills"]})[0]
    assert second["kind"] == "several_each" and "come from only 8" in second["text"] and "each group of Treatment and Target first" in second["text"]
    fix = dict(second["fix"])
    made = files.read_meta(transforms.apply(files, meta["id"], fix.pop("op"), fix)["new_file"]["id"])
    assert made["rows"] == 24
    assert "several_each" not in [c["kind"] for c in chooser.cautions(files, made, "groups", second["fills"])]
    best = chooser.suggest_tried(files, made, "groups", second["fills"])[0]
    assert best["procedure"] == "anova_factorial" and best["slots"]["blocks"] == ["Target"]


def test_what_is_over_and_short_is_an_amount(files):
    d = pd.DataFrame({"Variance": [0, 0, 1, -1, -3, 2, 0, 0] * 10, "Comments": ["", "", "late"] * 26 + ["", ""]})
    meta = files.adopt("stock", d, {}, {"kind": "upload"})
    assert meta["variables"][0]["measure"] == "scale"
    assert "mostly_missing" not in [f["id"] for f in quality.check(meta, files.read_frame(meta))["findings"]]


def test_the_mean_of_a_mean_is_said_once(files):
    from tally_engine.procedures import run

    d = pd.DataFrame({"m": RNG.normal(5, 1, 30), "g": ["a", "b", "c"] * 10})
    meta = files.adopt("means", d, {"m": {"label": "Mean of Weight"}}, {"kind": "upload"})
    out = str(run("anova_oneway", {"slots": {"vars": ["m"], "by": ["g"]}, "options": {}}, files, meta))
    assert "Mean of Weight" in out and "ean of Mean of" not in out and "On average, Weight" in out


def test_both_knees_of_each_patient(files):
    d = pd.DataFrame({"Pt": np.repeat(range(1, 23), 2), "Side": ["L", "R"] * 22, "Bend": RNG.normal(100, 9, 44)})
    said = chooser.cautions(files, files.adopt("knees", d, {}, {"kind": "upload"}), "groups", {"outcome": ["Bend"], "groups": ["Side"]})[0]
    assert said["kind"] == "same_people" and "By Pt" in said["text"]


@pytest.mark.parametrize("answers, first", [(["Dry 12°C", "Wet 8°C", "Dry -2°C", "Light rain 10°C"], ("Dry", 12)), (["12C, sunny", "8C, light rain", "-2C, snow", "9C, sunny"], ("Sunny", 12))])
def test_the_weather_and_how_warm_it_was(files, answers, first):
    meta = files.adopt("runs", pd.DataFrame({"Weather": answers * 5}), {}, {"kind": "upload"})
    found = next(f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "number_and_word")
    transforms.apply(files, meta["id"], found["fix"]["op"], found["fix"]["args"])
    made = files.read_meta(meta["id"])
    row = files.read_frame(made).iloc[0]
    assert (row["Weather_conditions"], row["Weather_temperature"]) == first
    assert next(v["label"] for v in made["variables"] if v["name"] == "Weather_temperature") == "Weather temperature (°C)"


def test_a_condition_with_a_number_is_no_weather(files):
    meta = files.adopt("clinic", pd.DataFrame({"Condition": ["Stage 1", "Stage 2", "Type 2", "Grade 3"] * 5}), {}, {"kind": "upload"})
    assert "number_and_word" not in [f["id"] for f in quality.check(meta, files.read_frame(meta))["findings"]]
