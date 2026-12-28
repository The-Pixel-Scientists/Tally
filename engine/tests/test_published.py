"""Published statistics opened as their makers hand them out."""
import numpy as np
import pandas as pd
import pytest

from tally_engine import chooser, published, quality, textfiles, transforms
from tally_engine.datasets import Files, Problem, read_upload
from tally_engine.procedures import run
from tally_engine.storage import LocalStore


@pytest.fixture()
def opened(tmp_path):
    files = Files(LocalStore(str(tmp_path / "kept")))

    def one(text: str, name: str):
        path = tmp_path / name
        path.write_text(text, encoding="utf-8")
        df, known, details = read_upload(str(path), name)
        meta = files.adopt(name, df, known, {"kind": "upload", **details}, dates=True)
        return files, meta, files.read_frame(meta)
    return one


def notes(meta) -> str:
    return " ".join(meta["source"].get("notes") or [])


WORLD_BANK = '"Data Source","World Development Indicators",\n\n"Last Updated Date","2025-10-07",\n\n"Country Name","Country Code","Indicator Name","2005","2006","2007","2008","2009","2010",\n' + "".join(
    f'"{n}","{c}","Life expectancy at birth (years)",{",".join("" if y == 5 else str(at + y * step) for y in range(6))},\n' for n, c, at, step in (("Aruba", "ABW", 54.5, 1.5), ("Chad", "TCD", 50.25, 0.25), ("Chile", "CHL", 70.5, 1.0), ("Peru", "PER", 66.5, 0.5)))


def test_a_column_for_each_year_under_a_title(opened):
    files, meta, df = opened(WORLD_BANK, "API_SP.csv")
    assert [v["label"] for v in meta["variables"]][:4] == ["Country Name", "Country Code", "Indicator Name", "2005"] and len(df) == 4 and df["v2008"].tolist() == [59.0, 51.0, 73.5, 68.0]
    found = next(f for f in quality.check(meta, df)["findings"] if f["title"] == "A column for each year")
    made = transforms.apply(files, meta["id"], found["fix"]["op"], found["fix"]["args"])
    long = files.read_meta(made["new_file"]["id"])
    d = files.read_frame(long)
    assert len(d) == 20 and d["Year"].unique().tolist() == [2005, 2006, 2007, 2008, 2009], "2010 has no figures yet"
    assert next(v for v in long["variables"] if v["name"] == "Value")["label"] == "Life expectancy at birth (years)"
    # and then a line for each country, before anything else
    first = chooser.suggest_tried(files, long, "describe", {"vars": ["Value"], "by": ["Year"]})[0]
    assert first["procedure"] == "chart" and first["slots"]["colour"] == ["Country_Name"] and "refused" not in first
    c = chooser.cautions(files, meta, "series", {"series": ["v2005"]})
    assert [x["kind"] for x in c] == ["over_time"] and c[0]["fix"]["op"] == "restructure"


def test_several_measures_each_get_a_column(opened):
    rows = [(c, code, m, mc, *[k + y for y in range(3)]) for k, (c, code) in enumerate((("Aruba", "ABW"), ("Chad", "TCD"))) for m, mc in (("Population, total", "SP.POP"), ("GDP (US$)", "NY.GDP"))]
    files, meta, df = opened(pd.DataFrame(rows, columns=["Country Name", "Country Code", "Series Name", "Series Code", *(f"{y} [YR{y}]" for y in (2021, 2022, 2023))]).to_csv(index=False), "databank.csv")
    fix = next(f for f in quality.check(meta, df)["findings"] if f["title"] == "A column for each year")["fix"]
    d = files.read_frame(files.read_meta(transforms.apply(files, meta["id"], fix["op"], fix["args"])["new_file"]["id"]))
    assert list(d.columns) == ["Country_Name", "Country_Code", "Year", "Population_total", "GDP_US"] and len(d) == 6 and d["Year"].tolist()[:3] == [2021, 2022, 2023]


@pytest.mark.parametrize("columns,kind", [(["Jan 2024", "Feb 2024", "Mar 2024"], "Month"), (["Q1 2024", "Q2 2024", "Q3 2024"], "Quarter"), (["2021-22", "2022-23", "2023-24"], "Year"), (["Leeds", "York", "Hull"], None), (["2023", "2024"], None)])
def test_what_the_columns_are(columns, kind):
    found = published.periods([{"name": f"c{i}", "label": c, "type": "number"} for i, c in enumerate(columns)])
    assert (found and found[0]) == kind


def test_ticks_for_the_years_somebody_came_are_answers(opened):
    _, meta, df = opened("Name,2021,2022,2023\n" + "".join(f"P{i},{i % 2},{i % 3 % 2},1\n" for i in range(12)), "came.csv")
    assert not any(f["title"].startswith("A column for each") for f in quality.check(meta, df)["findings"])


def test_nomis_with_a_title_marks_and_notes(opened):
    text = ('"annual population survey"\n"ONS Crown Copyright Reserved"\n\n"date","Jan 2024-Dec 2024"\n"units","Percent"\n\n"local authority","employment rate","conf","unemployment rate","conf"\n'
            + "".join(f'"{a}",{70 + i}.1,3.{i},{u},1.{i}\n' for i, (a, u) in enumerate((("Leeds", "4.1"), ("York", "!"), ("Hull", "6.2"), ("Selby", "*"), ("Craven", "3.9"), ("Kirklees", "5.0"))))
            + '\n"!   Estimate is not available."\n"*   Estimate based on a small sample."\n')
    _, meta, df = opened(text, "nomis.csv")
    assert len(df) == 6 and df["unemployment_rate"].tolist()[0] == 4.1 and df["unemployment_rate"].isna().sum() == 2
    assert "count as missing" in notes(meta)


def test_eurostat_with_what_the_rows_are_in_one_cell(opened):
    text = "freq,sex,geo\\TIME_PERIOD\t2021 \t2022 \t2023 \n" + "A,F,AT\t9.1 b\t: \t7.6 \nA,M,AT\t8.0 \t8.4 e\t5.2 \nA,F,BE\t: \t7.9 \t6.1 d\nA,M,BE\t6.6 \t: c\t7.0 \n"
    _, meta, df = opened(text, "une.tsv")
    assert list(df.columns) == ["freq", "sex", "geo", "v2021", "v2022", "v2023"] and df["geo"].tolist() == ["AT", "AT", "BE", "BE"]
    assert df["v2021"].tolist()[:2] == [9.1, 8.0] and df["v2022"].isna().sum() == 2 and "9.1 b" in notes(meta)


OXFORD = """Oxford
Location: 450900E 207200N, Lat 51.761 Lon -1.262, 63 metres amsl
Estimated data is marked with a * after the value.
Missing data is marked by  ---.
   yyyy  mm   tmax    tmin      af    rain     sun
              degC    degC    days      mm   hours
   2005   1    8.9     3.8       3    28.5    58.7
   2005   2    7.2     1.9       7    31.0*   69.7
   2005   3   10.9     3.9       5    40.8     ---
   2005   4   13.6     5.7       2    48.7   147.4#
   2005   5   17.1     7.8       0    35.4   210.2
   2005   6   21.4    11.8       0    41.0   200.0  Provisional
"""


def test_columns_lined_up_with_spaces(opened):
    _, meta, df = opened(OXFORD, "oxforddata.txt")
    assert list(df.columns)[:7] == ["yyyy", "mm", "tmax", "tmin", "af", "rain", "sun"] and len(df) == 6 and df["Note"].dropna().tolist() == ["Provisional"]
    assert df["rain"].tolist() == [28.5, 31.0, 40.8, 48.7, 35.4, 41.0] and df["sun"].isna().sum() == 1 and df["sun"].iloc[3] == 147.4
    assert next(v for v in meta["variables"] if v["name"] == "tmax")["label"] == "tmax (degC)"


@pytest.mark.parametrize("named", [True, False])
def test_a_table_as_r_prints_it(opened, named):
    cars = pd.DataFrame({"mpg": [21.0, 21.0, 22.8, 21.4, 18.7, 18.1], "cyl": [6, 6, 4, 6, 8, 6], "disp": [160, 160.5, 108, 258, 360, 225]}, index=["Mazda RX4", "Mazda RX4 Wag", "Datsun 710", "Hornet 4 Drive", "Hornet Sportabout", "Valiant"])
    text = cars.to_string(justify="right") if named else cars.to_string(index=False)
    _, _, df = opened(text, "cars.txt")
    assert df["mpg"].tolist() == cars["mpg"].tolist() and df["disp"].tolist() == cars["disp"].tolist()
    assert not named or df.iloc[:, 0].tolist() == list(cars.index)


@pytest.mark.parametrize("text", ["Comments\nIt was  fine\nToo loud, too late\nI came  in 2019\n", "To do\n  milk  2\n  eggs\n"])
def test_words_with_two_spaces_are_no_table(opened, text):
    assert opened(text, "words.txt")[2].shape[1] == 1


@pytest.mark.parametrize("cells,want", [
    (["1.5", "2.5 [e]", "[c]", "3.5"], [1.5, 2.5, None, 3.5]), (["10", "12", "(D)", "15"], [10, 12, None, 15]), (["12", "14 b", "16", "18"], None), (["3", "Leeds", "4", "[c]"], None),
    ([str(i) for i in range(12)] + ["c", "z", "low"], [*range(12), None, None, None]), (["1", "2", "3", "x"], None),
    (["007", "[c]", "012"], None), (["1,234", "[c]", "2,345,678"], [1234, None, 2345678]), (["1,234", "[c]", "2,345"], None), (["3*", "4*", "5"], None),
    (["18.5", "36.0", "57.5#", "165.1#", "57.9#"], [18.5, 36, 57.5, 165.1, 57.9]),          # hours of sun, most of them by a newer instrument
])
def test_marks_among_figures(cells, want):
    got = published.marked(pd.Series(cells, dtype=object), "Rate")
    if want is None:
        assert got is None
    else:
        assert np.allclose(got[0], [np.nan if w is None else w for w in want], equal_nan=True)


def test_a_line_for_each_place_over_the_years(tmp_path):
    files = Files(LocalStore(str(tmp_path)))
    d = pd.DataFrame([(p, y, a + s * (y - 2010)) for p, a, s in (("Leeds", 50.0, 1.0), ("York", 60.0, -0.5)) for y in range(2010, 2020)], columns=["Town", "Year", "Score"])
    meta = files.adopt("s", d, {}, {"kind": "upload"})
    first = chooser.suggest_tried(files, meta, "describe", {"vars": ["Score"], "by": ["Year"]})[0]
    assert first["procedure"] == "chart" and first["slots"]["colour"] == ["Town"] and first["why"].startswith("A line for each Town")
    assert not any(c["kind"] == "needs_bands" for c in chooser.cautions(files, meta, "describe", {"vars": ["Score"], "by": ["Year"]}))
    out = run("chart", {"slots": first["slots"], "options": first["options"]}, files, meta)
    said = " ".join(b["text"] for b in out["blocks"] if b.get("plain"))
    assert "went up most for “Leeds”, which rose from 50.00 in 2010 to 59.00 in 2019. It went down most for “York”, which fell from 60.00 in 2010 to 55.50 in 2019." in said
    c = next(b["chart"] for b in out["blocks"] if b["type"] == "chart")
    assert c["kind"] == "line" and c["y_label"] == "Score" and [s["name"] for s in c["series"]] == ["Leeds", "York"], "one figure a year is no average"


def test_a_sheet_with_years_for_headings_under_its_title(tmp_path):
    path = tmp_path / "table.xlsx"
    rows = [["Table 3: Rate by area", None, None, None, None], ["Source: a survey", None, None, None, None], [None] * 5, ["Area", 2021, 2022, 2023, 2024], ["North", 9.5, "[c]", 8.25, 8.5], ["South", 7.5, 7.25, "7.1 [p]", 6.75], ["East", 6.5, 6.0, 6.25, "[x]"], ["West", 5.5, 5.25, 5.5, 5.0]]
    pd.DataFrame(rows).to_excel(path, header=False, index=False)
    df, _, details = read_upload(str(path), "table.xlsx")
    assert [str(c) for c in df.columns] == ["Area", "2021", "2022", "2023", "2024"] and len(df) == 4
    assert df.iloc[1, 3] == 7.1 and int(df.isna().sum().sum()) == 2 and "[c]" in " ".join(details["notes"])


def test_a_series_from_the_ons_has_years_quarters_and_months(tmp_path):
    path = tmp_path / "series-171225.csv"
    at = [str(y) for y in range(2019, 2025)] + [f"{y} Q{q}" for y in range(2019, 2025) for q in range(1, 5)] + [f"{y} {m}" for y in range(2019, 2025) for m in "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()]
    head = [("Title", "CPIH INDEX: ALL ITEMS"), ("CDID", "L522"), ("Source dataset ID", "MM23"), ("PreUnit", ""), ("Unit", "Index"), ("Release date", "17-12-2025"), ("Next release", "21 January 2026"), ("Important notes", "")]
    path.write_text("".join(f'"{a}","{b}"\n' for a, b in [*head, *((a, 100 + i / 10) for i, a in enumerate(at))]))
    with pytest.raises(Problem) as asked:
        read_upload(str(path), path.name)
    assert [(t["name"], t["rows"]) for t in asked.value.extra["choose_table"]["tables"]] == [("Months", 72), ("Quarters", 24), ("Years", 6)]
    files = Files(LocalStore(str(tmp_path / "kept")))
    df, known, details = read_upload(str(path), path.name, table="Months")
    meta = files.adopt("cpih", df, known, {"kind": "upload", **details}, dates=True)
    assert [(v["name"], v["label"], v["type"]) for v in meta["variables"]] == [("Month", "Month", "date"), ("L522", "CPIH INDEX: ALL ITEMS", "number")] and "17-12-2025" in details["notes"][0]
    slots = {"vars": ["L522"], "by": ["Month"]}
    first = chooser.suggest_tried(files, meta, "describe", slots)[0]
    assert first["procedure"] == "chart" and chooser.cautions(files, meta, "describe", slots) == []
    out = run("chart", {"slots": first["slots"], "options": first["options"]}, files, meta)
    assert next(b["text"] for b in out["blocks"] if b.get("plain")) == "CPIH INDEX: ALL ITEMS rose from 103.00 in January 2019 to 110.10 in December 2024."
    c = next(b["chart"] for b in out["blocks"] if b["type"] == "chart")
    assert len(c["x"]) == 72 and c["x_label"] == "Month"
    assert read_upload(str(path), path.name, table="Years")[0]["Year"].tolist() == [2019, 2020, 2021, 2022, 2023, 2024]


def test_years_across_two_are_labelled_and_run_in_order(opened):
    files, meta, _ = opened("time_period,place,rate\n" + "".join(f"{y}{(y + 1) % 100:02d},{p},{b + (y - 2015) * step:.1f}\n" for y in range(2015, 2024) for p, b, step in (("Leeds", 5, 0.4), ("York", 4, 0.1))), "s.csv")
    assert list(meta["variables"][0]["values"].items())[0] == ("201516", "2015/16") and "run across two" in notes(meta)
    first = chooser.suggest_tried(files, meta, "describe", {"vars": ["rate"], "by": ["time_period"]})[0]
    assert (first["procedure"], first["options"]) == ("chart", {"kind": "line"})
    out = run("chart", {"slots": first["slots"], "options": first["options"]}, files, meta)
    assert "“Leeds”, which rose from 5.00 in 2015/16 to 8.20 in 2023/24" in " ".join(b["text"] for b in out["blocks"] if b.get("plain"))


@pytest.mark.parametrize("heading, held, read", [
    ("Month", [202111, 202112, 202201], True), ("yyyymm", [202001, 202002, 202103], True), ("Month", [202011, 202112, 201910], True),
    ("period", [201011, 201112, 201213], False), ("Month", [202213, 202112, 201910], False), ("Order", [202111, 202112, 202201], False),
])
def test_a_year_and_month_in_six_figures(heading, held, read):
    made = textfiles.numbered_dates(heading, pd.Series([*held * 2, None]))
    assert (made is not None) == read and (not read or made.iloc[0] == pd.Timestamp(held[0] // 100, held[0] % 100, 1) and made.isna().sum() == 1)


def laid_out(files, meta):
    found = next(f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["title"].startswith("A column for each"))
    made = files.read_meta(transforms.apply(files, meta["id"], found["fix"]["op"], found["fix"]["args"])["new_file"]["id"])
    return found, made, files.read_frame(made)


def test_a_rota_has_a_row_for_each_day(opened):
    files, meta, _ = opened("Name,Role,Mon 6 Jan,Tue 7 Jan,Wed 8 Jan,Thu 9 Jan\n" + "".join(f"N{i},{'Nurse' if i % 2 else 'HCA'},{','.join('ELNA'[(i + d) % 4] for d in range(4))}\n" for i in range(8)), "rota.csv")
    found, made, long = laid_out(files, meta)
    assert found["title"] == "A column for each day" and [(v["name"], v["type"]) for v in made["variables"]] == [("Name", "text"), ("Role", "text"), ("Date", "date"), ("Value", "text")]
    assert len(long) == 32 and [f"{d:%a %d %b}" for d in long["Date"][:4]] == ["Mon 06 Jan", "Tue 07 Jan", "Wed 08 Jan", "Thu 09 Jan"]


def test_a_register_of_ones_and_noughts(opened):
    files, meta, _ = opened("Pupil,06/01/2025,13/01/2025,20/01/2025\n" + "".join(f"P{i},{i % 2},1,{(i + 1) % 2}\n" for i in range(10)), "register.csv")
    _, made, long = laid_out(files, meta)
    assert long["Date"].iloc[:3].tolist() == [pd.Timestamp("2025-01-06"), pd.Timestamp("2025-01-13"), pd.Timestamp("2025-01-20")] and made["variables"][-1]["type"] == "number"


def test_a_smart_meters_half_hours(opened):
    heads = [f"{h:02d}:{m:02d}" for h in range(24) for m in (0, 30)]
    files, meta, _ = opened("Date," + ",".join(heads) + "\n" + "".join(f"{d:02d}/01/2025," + ",".join(f"{0.1 + 0.01 * ((d + i) % 30):.2f}" for i in range(48)) + "\n" for d in range(1, 21)), "meter.csv")
    found, made, long = laid_out(files, meta)
    assert found["title"] == "A column for each time of day" and [v["name"] for v in made["variables"]] == ["Date", "Time", "When", "Value"]
    assert len(long) == 960 and long["When"].iloc[1] == pd.Timestamp("2025-01-01 00:30") and long["When"].is_unique and made["variables"][1]["values"]["48"] == "23:30"


@pytest.mark.parametrize("text", [
    "Name,Q1 5,Q2 6,Q3 7\nA,1,2,3\nB,2,3,4\n", "Name,Start 09:00,End 10:00\nA,1,2\nB,2,3\n", "Name,1:1,2:1,3:2\nA,1,2,3\nB,2,3,4\n",
])
def test_headings_that_are_no_days(opened, text):
    _, meta, _ = opened(text, "t.csv")
    assert published.periods(meta["variables"]) is None


@pytest.mark.parametrize("corner", ["", "<>"])
def test_a_plate_with_figures_for_headings(opened, corner):
    _, meta, df = opened(f"Plate 1\n{corner}," + ",".join(map(str, range(1, 13))) + "\n" + "".join(f"{r}," + ",".join(f"{0.1 * i + 0.05:.3f}" for i in range(12)) + "\n" for r in "ABCDEFGH"), "plate.csv")
    assert df.shape == (8, 13) and [v["label"] for v in meta["variables"]][1:] == [str(i) for i in range(1, 13)] and "looks like a title" in notes(meta)


def test_readings_through_the_day_are_charted_and_run_in_order(opened):
    heads = [f"{h:02d}:{m:02d}" for h in range(24) for m in (0, 30)]
    files, meta, _ = opened("Date," + ",".join(heads) + "\n" + "".join(f"{d:02d}/01/2025," + ",".join(f"{0.5 + 0.4 * np.sin((i - 24) / 48 * 2 * np.pi) + 0.001 * d:.3f}" for i in range(48)) + "\n" for d in range(1, 21)), "meter.csv")
    _, made, _ = laid_out(files, meta)
    assert [c["fills"] for c in chooser.cautions(files, made, "series", {"series": ["Value"]}) if c["kind"] == "time_order"] == [{"time": "When"}], "and not the day, which has 48 readings"
    assert "long_ordered" not in [c["kind"] for c in chooser.cautions(files, made, "describe", {"vars": ["Value"], "by": ["Time"]})]
    first = chooser.suggest_tried(files, made, "describe", {"vars": ["Value"], "by": ["Time"]})[0]
    out = run("chart", {"slots": first["slots"], "options": first["options"]}, files, made)
    assert first["options"] == {"kind": "line"} and any("was highest at 18:00 (0.91) and lowest at 06:00 (0.11)" in (b.get("text") or "") for b in out["blocks"])


def test_a_column_for_each_day_of_the_week(opened):
    files, meta, _ = opened("Hour,Mon,Tue,Wed,Thu,Fri\n" + "\n".join(f"{h:02d}:00-{h + 1:02d}:00,{a},{a + 3},{a + 1},{2 * a},{a + 30}" for h, a in enumerate([21, 24, 24, 25, 32, 32, 38, 29], 8)), "parking.csv")
    assert {v["measure"] for v in meta["variables"][1:]} == {"scale"}                 # cars in each of eight hours, and no codes
    found = next(f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "over_time")
    assert found["title"] == "A column for each day of the week"
    done = transforms.apply(files, meta["id"], found["fix"]["op"], found["fix"]["args"])
    long = files.read_meta(done["new_file"]["id"])
    day, value = (next(v for v in long["variables"] if v["name"] == n) for n in ("Day", "Value"))
    assert list(day["values"].values()) == ["Mon", "Tue", "Wed", "Thu", "Fri"] and day["measure"] == "ordinal" and value["measure"] == "scale" and long["rows"] == 40


def test_a_rota_of_shifts_by_the_day_of_the_week(opened):
    files, meta, _ = opened("Name,Mon,Tue,Wed,Thu,Fri,Sat,Sun\n" + "".join(f"N{i},{','.join(('E', 'L', 'N', 'OFF', 'OFF')[(i + d) % 5] for d in range(7))}\n" for i in range(9)), "shifts.csv")
    kind, names = published.periods(meta["variables"])
    assert kind == "Weekday" and names == ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    ticked = [{"name": d, "label": d, "type": "text", "stats": {"distinct": 1}} for d in names]          # which days do you work?
    assert published.periods([{"name": "Name", "label": "", "type": "text"}, *ticked]) is None


@pytest.mark.parametrize("heading, first, tuesday", [("Week commencing", "06/01/2025", "2025-01-07"), ("Week ending", "12/01/2025", "2025-01-07"), ("w/c", "05/01/2025", "2025-01-07")])
def test_a_week_and_its_days_give_each_row_its_date(opened, heading, first, tuesday):
    start = pd.to_datetime(first, dayfirst=True)
    text = f"{heading},Mon,Tue,Wed,Thu,Fri,Sat,Sun\n" + "".join(f"{start + pd.Timedelta(days=7 * i):%d/%m/%Y},{','.join(str(40 + 3 * i + d * d) for d in range(7))}\n" for i in range(8))
    files, meta, _ = opened(text, "footfall.csv")
    found, made, long = laid_out(files, meta)
    assert "Each row has its own date in it too" in found["detail"] and f"{long['Date'].iloc[1]:%Y-%m-%d}" == tuesday
    assert long["Date"].is_unique and len(long) == 56 and [v["name"] for v in made["variables"]][1:] == ["Day", "Date", "Value"]


def test_dates_on_any_day_are_not_the_start_of_a_week(opened):
    files, meta, _ = opened("Seen,Mon,Tue,Wed,Thu,Fri\n" + "".join(f"{d:02d}/01/2025,{d + 40},{d * 2 + 40},{d + 53},{d + 61},{d + 70}\n" for d in range(1, 21)), "seen.csv")
    found, made, _ = laid_out(files, meta)
    assert "own date" not in found["detail"] and "Date" not in [v["name"] for v in made["variables"]]


def test_mornings_and_afternoons(opened):
    files, meta, _ = opened("Clinic,Tue pm,Mon am,Mon pm,Tue am\n" + "".join(f"C{i},{i + 20},{i + 31},{2 * i + 40},{i + 14}\n" for i in range(9)), "clinics.csv")
    found, made, _ = laid_out(files, meta)
    assert found["title"] == "A column for each session" and list(made["variables"][1]["values"].values()) == ["Mon am", "Mon pm", "Tue am", "Tue pm"]
