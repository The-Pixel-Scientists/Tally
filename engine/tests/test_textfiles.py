"""Typed tables with the awkward habits real ones have: each opens as it
was meant, or says what is wrong, and never opens neatly with wrong data."""

import csv
import datetime as dt

import numpy as np
import openpyxl
import pandas as pd
import pytest
from conftest import Study

from tally_engine import chooser, datasets, layout, quality, readers, textfiles, transforms
from tally_engine.datasets import Problem
from tally_engine.ratings import in_order


@pytest.fixture
def opened(files, tmp_path):
    """Opens text or bytes as a file, read whole and read in pieces, which
    must agree. Returns its values by variable, and its description."""
    def go(data, name="t.csv"):
        path = tmp_path / name
        if callable(data):
            data(str(path))
        else:
            path.write_bytes(data if isinstance(data, bytes) else data.encode())
        df, known, details = datasets.read_upload(str(path), name)
        meta = files.adopt("t", df, known, details, dates=True)
        got = files.read_frame(meta)
        pieces = datasets.read_in_pieces(str(path), name)
        if pieces is not None:
            other = files.adopt("t", pieces, pieces.known, pieces.details, batch=1, dates=True)
            assert other["variables"] == meta["variables"]
            assert sorted(other["source"].get("notes", [])) == sorted(meta["source"].get("notes", []))
            pd.testing.assert_frame_equal(files.read_frame(other), got)
        return {c: [None if pd.isna(v) else v for v in got[c]] for c in got}, meta
    return go


def days(values):
    return [v if v is None else v.date().isoformat() for v in values]


def notes(meta):
    return " ".join(meta["source"].get("notes", []))


# ---------------------------------------------------------------- dates

def test_american_dates_are_read_one_way_round(opened):
    got, meta = opened("id,d\n1,03/04/2026\n2,12/25/2026\n3,05/06/2026\n")
    assert days(got["d"]) == ["2026-03-04", "2026-12-25", "2026-05-06"]
    assert "month first" in notes(meta)


def test_dates_with_the_day_first_need_no_word(opened):
    got, meta = opened("id,d\n1,03/04/2026\n2,25/12/2026\n")
    assert days(got["d"]) == ["2026-04-03", "2026-12-25"]
    assert "notes" not in meta["source"]


def test_dates_written_both_ways_stay_text(opened):
    got, meta = opened("id,d\n1,25/12/2026\n2,12/25/2026\n3,03/04/2026\n")
    assert got["d"] == ["25/12/2026", "12/25/2026", "03/04/2026"]
    assert "could be either" in notes(meta)


def test_dates_nothing_settles_can_be_swapped(opened, files):
    got, meta = opened("id,d\n1,02/12/2026\n2,03/12/2026\n")
    assert days(got["d"]) == ["2026-12-02", "2026-12-03"]
    found = next(f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "dates_either_way" or f.get("kind") == "dates_either_way")
    assert found["vars"][0]["note"] == "read as 2 December 2026 to 3 December 2026"
    out = transforms.apply(files, meta["id"], found["fix"]["op"], found["fix"]["args"])
    after = files.read_meta(meta["id"])
    assert days(files.read_frame(after)["d"]) == ["2026-02-12", "2026-03-12"] and "swapped" in out["say"]
    assert not after["variables"][1].get("either_way")
    with pytest.raises(Problem, match="after the 12th"):
        got, meta = opened("id,d\n1,25/12/2026\n")
        transforms.apply(files, meta["id"], "swap_dates", {"vars": ["d"]})


def test_dates_nothing_settles_go_by_the_files_others(opened):
    got, meta = opened("start,born\n12/02/2026,03/25/1990\n12/03/2026,04/12/1981\n")
    assert days(got["start"]) == ["2026-12-02", "2026-12-03"] and days(got["born"]) == ["1990-03-25", "1981-04-12"]
    assert not any(v.get("either_way") for v in meta["variables"])


@pytest.mark.parametrize("typed, read", [
    ("25-Dec-2026", dt.datetime(2026, 12, 25)), ("3 April 2026", dt.datetime(2026, 4, 3)), ("2026-12-09 09:30", dt.datetime(2026, 12, 9, 9, 30)),
    ("2026-12-01T09:30:00Z", dt.datetime(2026, 12, 1, 9, 30)), ("12/25/2026 9:30 PM", dt.datetime(2026, 12, 25, 21, 30)), ("12/25/2026 12:05:10 AM", dt.datetime(2026, 12, 25, 0, 5, 10)),
    ("25.12.2026", dt.datetime(2026, 12, 25)),
])
def test_dates_in_other_shapes(opened, typed, read):
    assert opened(f"id,d\n1,{typed}\n2,\n")[0]["d"][0] == read


def test_a_date_there_never_was_is_missing_and_said(opened):
    got, meta = opened("id,d\n" + "".join(f"{i},{i % 27 + 1:02d}/05/2026\n" for i in range(40)) + "41,31/02/2026\n")
    assert got["d"][-1] is None and "“31/02/2026”" in notes(meta)


# ---------------------------------------------------------------- no answer

def test_none_is_an_answer_and_na_is_namibia(opened):
    got, _ = opened("country,uses,age\nNA,None,34\nZA,Phone,NA\nGB,None,N/A\n,,\n")
    assert got["country"] == ["NA", "ZA", "GB", None]
    assert got["uses"] == ["None", "Phone", "None", None]
    assert got["age"] == [34, None, None, None]


def test_na_is_no_answer_elsewhere(opened):
    got, _ = opened("g,d,x,sex\nNA,2026-01-02,3, \na,NA,NA,1\nb,None,None,2\n")
    assert got["g"] == [None, "a", "b"] and got["x"] == [3, None, None] and got["sex"] == [None, 1, 2]
    assert days(got["d"]) == ["2026-01-02", None, None]


def test_the_same_in_a_spreadsheet(opened):
    def book(path):
        w = openpyxl.Workbook()
        for row in [["uses", "country", "n"], ["None", "NA", 1], ["Phone", "ZA", "NA"], ["None", "GB", 3]]:
            w.active.append(row)
        w.save(path)
    got, _ = opened(book, "t.xlsx")
    assert got == {"uses": ["None", "Phone", "None"], "country": ["NA", "ZA", "GB"], "n": [1, None, 3]}


def test_yes_and_no_with_a_gap(opened):
    assert opened("id,v\n1,TRUE\n2,\n3,FALSE\n")[0]["v"] == [1, None, 0]


# ---------------------------------------------------------------- the shape of the file

def test_a_comma_at_the_end_of_each_row_moves_nothing(opened):
    got, _ = opened("id,a,b\n1,2,3,\n2,3,4,\n")
    assert got == {"id": [1, 2], "a": [2, 3], "b": [3, 4]}


def test_a_table_r_wrote_with_its_row_names(opened):
    got, _ = opened('"a" "b"\n"1" 5 3\n"2" 6 4\n', "t.txt")
    assert got == {"column_1": [1, 2], "a": [5, 6], "b": [3, 4]}


@pytest.mark.parametrize("title, line", [("", 3), ("Staff survey\n\nAll sites\n", 6)])
def test_a_row_too_long_is_refused_with_its_line(tmp_path, title, line):
    path = tmp_path / "t.csv"
    path.write_text(title + "id,a,b\n1,2,3\n2,3,4,5\n3,4,5\n")
    with pytest.raises(Problem, match=f"Line {line} of that file has 4 values where the others have 3"):
        datasets.read_upload(str(path), "t.csv")
    assert datasets.read_in_pieces(str(path), "t.csv") is None          # so it is read whole, and refused in the same words


def test_an_extra_value_in_the_first_row_is_kept_and_said(opened):
    got, meta = opened("id,c,v\n1,Good,3,7\n2,Bad,4\n3,Fine,5\n")
    assert got["id"] == [1, 2, 3] and got["column_4"] == [7, None, None] and "no heading" in notes(meta)
    got, meta = opened("id,c,v\n1,Good, thanks,3\n2,Bad,4\n3,Fine,5\n")
    assert got["c"] == ["Good, thanks", "Bad", "Fine"] and got["v"] == [3, 4, 5] and "put back together" in notes(meta)


@pytest.mark.parametrize("text, expect", [
    ("Comment\nIt was good, really\nBad\nNot sure; maybe\n", {"Comment": ["It was good, really", "Bad", "Not sure; maybe"]}),
    ('id,c\n1,"Hello, I said ""no"" and\nleft"\n2,Fine\n', {"id": [1, 2], "c": ['Hello, I said "no" and\nleft', "Fine"]}),
    ("sep=;\nid;a\n1;2\n2;3\n", {"id": [1, 2], "a": [2, 3]}),
    ("id;c\n1;yes, it was, really\n2;no\n", {"id": [1, 2], "c": ["yes, it was, really", "no"]}),
    ("\n\nid,a\n1,2\n", {"id": [1], "a": [2]}),
])
def test_what_stands_between_the_values(opened, text, expect):
    assert opened(text)[0] == expect


@pytest.mark.parametrize("written", ["utf-8", "utf-8-sig", "utf-16", "utf-16-le", "cp1252", "mac_roman"])
def test_accents_however_they_are_written(opened, written):
    got, meta = opened("id;ville\n1;Orléans\n2;Nîmes\n3;Besançon\n".encode(written))
    assert got["ville"] == ["Orléans", "Nîmes", "Besançon"]
    assert ("accented" in notes(meta)) == (written == "mac_roman")


def test_a_qualtrics_export(opened):
    text = ('StartDate,Q1,Q2\nStart Date,"How satisfied are you,\noverall? - Selected Choice",Q2\n"{""ImportId"":""startDate""}","{""ImportId"":""QID1""}","{""ImportId"":""QID2""}"\n'
            "2026-12-01 09:00:00,5,34\n2026-12-01 10:00:00,4,51\n")
    got, meta = opened(text)
    assert got["Q1"] == [5, 4] and meta["rows"] == 2 and "Qualtrics" in notes(meta)
    assert [v["label"] for v in meta["variables"]] == ["Start Date", "How satisfied are you, overall?", ""]

    def book(path):
        w = openpyxl.Workbook()
        for row in [["Q1", "Q2"], ["How old? - Selected Choice", "Why?"], ['{"ImportId":"QID1"}', '{"ImportId":"QID2"}'], [34, "x"], [51, "y"]]:
            w.active.append(row)
        w.save(path)
    got, meta = opened(book, "q.xlsx")
    assert got == {"Q1": [34, 51], "Q2": ["x", "y"]} and meta["variables"][0]["label"] == "How old?"


# ---------------------------------------------------------------- numbers

@pytest.mark.parametrize("ids", [["12345678901234567", "12345678901234568", ""], ["12345678901234567890", "12345678901234567891", "5"], ["123456789012345678901234", "123456789012345678901235", "NA"]])
def test_long_ids_stay_apart(opened, ids):
    got, meta = opened("id,v\n" + "".join(f"{i},1\n" for i in ids))
    assert got["id"] == [None if i in ("", "NA") else i for i in ids] and "too long" in notes(meta)


def test_a_large_measure_is_still_a_number(opened):
    assert opened("v\n1.5e20\n3e19\n")[0]["v"] == [1.5e20, 3e19]


def test_infinity_is_missing(opened):
    got, meta = opened("id,v\n1,inf\n2,3\n")
    assert got["v"] == [None, 3] and "infinity in 1 case" in notes(meta)


def test_one_word_in_a_long_file_does_not_split_an_answer(opened):
    # pandas reads a long file in pieces: here one of whole numbers, one with a gap and so 4.0, and one of words
    n = 400_000
    text = "id,v\n" + "".join(f"{i},{'' if i == 5 else i % 5}\n" for i in range(n)) + f"{n},DK\n"
    got, _ = opened(text)
    assert set(got["v"]) == {"0", "1", "2", "3", "4", "DK", None}


@pytest.mark.parametrize("typed, read", [
    (["3,5", "4,25", "2,125"], [3.5, 4.25, 2.125]), (["1.234,50", "999,99"], [1234.5, 999.99]), (["12,500", "9,000"], [12500, 9000]),
    (["12,500", "9,000", "1,25"], [12500, 9000, 1.25]), (["1,250.5", "2,000"], [1250.5, 2000]), (["(300)", "\u22123", "£40", "35%"], [-300, -3, 40, 35]),
])
def test_text_read_as_numbers_goes_by_the_whole_column(typed, read):
    assert quality.to_numbers(pd.Series(typed)).tolist() == read


# ---------------------------------------------------------------- pasted, and what the check says

def test_a_pasted_table_is_read_the_same_way():
    df, _, _ = readers.read_pasted("id\tuses\n1\tNone\n2\tPhone, tablet\n")
    assert df["uses"].tolist() == ["None", "Phone, tablet"]


def test_the_check_keeps_what_was_said_and_leaves_none_to_the_person(opened, files):
    _, meta = opened("d,town,uses\n03/04/2026,None,None\n12/25/2026,Hull,Phone\n")
    found = {f["title"]: f for f in quality.check(meta, files.read_frame(meta))["findings"]}
    assert "month first" in found["What Tally did when it opened this file"]["detail"]
    placeholders = found["Placeholders for “no answer” counted as answers"]
    assert "leave it" in placeholders["detail"] and [v["name"] for v in placeholders["vars"]] == ["town"], "a person can use none, and has a town"


def test_a_column_that_only_starts_like_dates_is_left_alone():
    assert textfiles.dates(pd.Series(["01/02/2026"] + ["see note"] * 9))[0] is None


def test_a_sheet_of_real_dates_with_no_answer_in_words(opened):
    """A cell that says NA must not turn the dates round it into text."""
    def book(path):
        w = openpyxl.Workbook()
        for row in [["d", "n"], [dt.datetime(2026, 1, 2), 1], ["NA", "DK"], [" ", "NA"], [dt.datetime(2026, 1, 25), 2]]:
            w.active.append(row)
        w.save(path)
    got, _ = opened(book, "d.xlsx")
    assert days(got["d"]) == ["2026-01-02", None, None, "2026-01-25"]
    assert got["n"][1] == "DK" and got["n"][2] is None


@pytest.mark.parametrize("sure", ["2026-05-04", "4 May 2026"])
def test_a_date_that_was_never_in_doubt_is_not_swapped(opened, sure):
    """Not with the others in its column when the rest of the file is
    American, and not from Data check."""
    got, meta = opened(f"d,e\n03/04/2026,12/25/2026\n{sure},01/02/2026\n05/06/2026,01/03/2026\n")
    assert days(got["d"]) == ["2026-04-03", "2026-05-04", "2026-06-05"] and days(got["e"])[0] == "2026-12-25"
    assert not meta["variables"][0].get("either_way") and "Some dates in “d” do not say" in notes(meta)


# ---------------------------------------------------------------- a title above the headings

TABLE = [["id", "site", "score"], [1, "North", 4], [2, "South", 5], [3, "North", 3]]
READ = {"id": [1, 2, 3], "site": ["North", "South", "North"], "score": [4, 5, 3]}


@pytest.mark.parametrize("text, above", [
    ("Staff survey 2025\nSource: HR, all sites\n\n", 3), ("Staff survey 2025,,\n,,\n", 2), ("Staff survey 2025\n", 1), ('"A title, with a comma",,\n', 1), ("", 0),
])
def test_a_title_above_the_headings_is_left_out_and_said(opened, text, above):
    got, meta = opened(text + "\n".join(",".join(map(str, r)) for r in TABLE) + "\n")
    assert got == READ
    assert (f"The headings are in row {above + 1}" in notes(meta)) if above else not notes(meta)


def test_a_title_above_the_headings_of_a_sheet(opened):
    def book(path):
        w = openpyxl.Workbook()
        for row in [["Staff survey 2025"], [], ["Source: HR"], [], *TABLE]:
            w.active.append(row)
        w.save(path)
    got, meta = opened(book, "t.xlsx")
    assert got == READ and "The headings are in row 5, so the 4 rows above, which look like a title, were left out." in notes(meta)


@pytest.mark.parametrize("text, columns, rows", [
    ("comment\nGood, nice\nbad, slow\nok\n", ["comment"], 3),               # one column of remarks that have commas in them
    ("name,,\nanna,red,big\nbob,blue,small\n", ["name", "column_2", "column_3"], 2),      # headings somebody did not finish, above plain rows
    ("a,b\n1,2\n3,4\n", ["a", "b"], 2), ("q1,,\n1,2,3\n4,5,6\n", ["q1", "column_2", "column_3"], 2),
])
def test_what_only_looks_like_a_title_is_kept(opened, text, columns, rows):
    got, meta = opened(text)
    assert list(got) == columns and len(got[columns[0]]) == rows and "headings are in row" not in notes(meta)


# ---------------------------------------------------------------- portable SPSS files

def test_a_portable_spss_file_opens_and_says_what_it_lost(opened):
    import pyreadstat

    def portable(path):
        pyreadstat.write_por(pd.DataFrame({"VOTE": [1.0, 2, 1, None], "NAME": ["a", "b", "c", "d"]}), path, column_labels=["How they voted", "Who"])
    got, meta = opened(portable, "t.por")
    assert got == {"VOTE": [1, 2, 1, None], "NAME": ["a", "b", "c", "d"]}
    assert meta["variables"][0]["label"] == "How they voted" and "missing codes as blanks" in notes(meta)


def sheet(tmp_path, cells, heading="Date seen", name="s.xlsx"):
    from openpyxl import Workbook

    book = Workbook()
    book.active.append(["Name", heading])
    for i, v in enumerate(cells):
        book.active.append([f"p{i}", v])
    book.save(tmp_path / name)
    df = datasets.read_upload(str(tmp_path / name), name)[0]
    told: dict = {}
    return datasets.maybe_dates(df, told).iloc[:, 1], textfiles.date_notes(told)


DAYS = [dt.datetime(2025, 1, 1) + dt.timedelta(days=(i * 47) % 360) for i in range(40)]


def test_a_sheet_that_mixes_dates_with_dates_typed_as_text_keeps_both(tmp_path):
    """The cells that were real dates came in as missing, and nothing said so."""
    got, notes = sheet(tmp_path, [d if i % 2 else f"{d.day}/{d.month}/{d.year}" for i, d in enumerate(DAYS)])
    assert got.tolist() == DAYS and notes == []
    got, notes = sheet(tmp_path, [(d - dt.datetime(1899, 12, 30)).days if i % 3 else d for i, d in enumerate(DAYS)])
    assert got.tolist() == DAYS, "Excel's own number for a day"
    got, notes = sheet(tmp_path, [d if i % 10 else "TBC" for i, d in enumerate(DAYS)])
    assert got.isna().sum() == 4 and notes == ["“TBC” in “Date seen” is not a date, so it counts as missing."]
    got, _ = sheet(tmp_path, [d if i % 2 else "not yet" for i, d in enumerate(DAYS)])
    assert not pd.api.types.is_datetime64_any_dtype(got), "half words is no column of dates"


def test_dates_excel_took_the_wrong_way_round_are_turned_back(tmp_path):
    british = [dt.datetime(d.year, d.day, d.month) if d.day <= 12 else d.strftime("%d/%m/%Y") for d in DAYS]
    got, (note,) = sheet(tmp_path, british)
    assert got.tolist() == DAYS and "turned back" in note
    american = [dt.datetime(d.year, d.day, d.month) if d.day <= 12 else d.strftime("%m/%d/%Y") for d in DAYS]
    assert sheet(tmp_path, american)[0].tolist() == DAYS
    firsts = [dt.datetime(2025, m, 1) for m in range(1, 13)] + ["31/12/2025", "28/02/2025"]
    assert sheet(tmp_path, firsts)[0].tolist()[:12] == firsts[:12], "the first of each month is no sign of it"


@pytest.mark.parametrize("heading, values, first", [
    ("Date", [45800, 45803, 45900], "2025-05-23"), ("Interview_date", [20250523, 20250601, 20250602], "2025-05-23"),
    ("When", [20250500 + i for i in range(1, 25)], "2025-05-01"), ("DOB", [18000, 25000, 31000], "1949-04-12"),
    ("Raised to date", [45800, 45803, 45900], None), ("Income", [45800, 45803, 45900], None), ("ID", [20250523 + i for i in range(30)], None), ("Dates", [3, 4, 5], None),
])
def test_dates_held_as_numbers(heading, values, first):
    got = textfiles.numbered_dates(heading, pd.Series(values))
    assert (got is None) if first is None else got.iloc[0] == pd.Timestamp(first)


def test_bands_excel_took_for_dates_are_put_back(tmp_path):
    bands = ["1-5", "6-10", "11-20", "21+"]
    british = {"1-5": dt.datetime(2025, 5, 1), "6-10": dt.datetime(2025, 10, 6)}
    american = {"1-5": dt.datetime(2025, 1, 5), "6-10": dt.datetime(2025, 6, 10), "11-20": dt.datetime(2025, 11, 20)}
    for took in (british, american):
        got, (note,) = sheet(tmp_path, [took.get(b, b) for b in bands * 6], "Staff")
        assert got.tolist() == bands * 6 and "“1-5”, “6-10”" in note and "put back" in note
    saved = pd.DataFrame({"Staff": ["01-May", "Oct-06", "11-20", "21+"] * 3, "Born": ["01-May", "06-Oct", "3-Jun", "unknown"] * 3})
    got = datasets.maybe_dates(saved)
    assert got["Staff"].tolist() == bands * 3 and got["Born"].tolist() == saved["Born"].tolist(), "birthdays are days"


@pytest.mark.parametrize("bands, took", [
    (["1-5", "6-10", "11-50", "51-200", "201+"], {"1-5": dt.datetime(2025, 5, 1), "6-10": dt.datetime(2025, 10, 6), "11-50": dt.datetime(1950, 11, 1)}),
    (["1-5", "6-10", "11-20", "21+"], {"1-5": dt.datetime(2025, 5, 1), "6-10": dt.datetime(2025, 10, 6), "11-20": dt.datetime(2020, 11, 1)}),
    (["1-5", "6-10", "11-50", "51-200", "201+"], {"1-5": "01-May", "6-10": "06-Oct", "11-50": "Nov-50"}),
    (["0-9", "10-49", "50-249", "250+"], {"10-49": dt.datetime(1949, 10, 1)}),
])
def test_a_band_that_became_a_month_and_year_is_put_back(tmp_path, bands, took):
    got, (note,) = sheet(tmp_path, [took.get(b, b) for b in bands * 6], "Staff")
    assert got.tolist() == bands * 6 and "put back" in note


def test_dates_that_fit_no_set_of_bands_are_left(tmp_path):
    got, _ = sheet(tmp_path, [dt.datetime(2025, 5, 1), dt.datetime(2019, 10, 6), "11-20", "21+"] * 6, "Staff")
    assert "6-10" not in got.tolist()


def test_none_is_nobody_under_how_many(tmp_path):
    text = "How many children do you have?,Score\nNone,None\n1,1\n2,2\n3,3\nNA,4\n"
    (tmp_path / "c.csv").write_text(text, encoding="utf-8")
    df = datasets.read_upload(str(tmp_path / "c.csv"), "c.csv")
    assert df[0].iloc[:, 0].fillna(-1).tolist() == [0, 1, 2, 3, -1] and df[0]["Score"].fillna(-1).tolist() == [-1, 1, 2, 3, 4]
    assert any("read as 0" in n for n in df[2]["notes"])
    assert sheet(tmp_path, ["None", 1, 2, 3] * 5, "Number of pets")[0].tolist() == [0, 1, 2, 3] * 5
    assert any("read as 0" in n for n in datasets.read_upload(str(tmp_path / "s.xlsx"), "s.xlsx")[2]["notes"])


def test_a_date_kept_as_text_is_given_no_time(tmp_path):
    got, _ = sheet(tmp_path, [dt.datetime(2025, 3, 4), "Hull", dt.datetime(2025, 3, 4, 9, 30), "Leeds"] * 5)
    assert got.astype(str).tolist()[:4] == ["2025-03-04", "Hull", "2025-03-04 09:30:00", "Leeds"]


def test_true_and_false_are_the_same_with_na_beside_them_as_with_a_blank(tmp_path):
    """R writes NA in every gap, and only the columns with a gap came in as words."""
    path = tmp_path / "r.csv"
    path.write_text("whole,blank,gap\n" + "\n".join(["TRUE,,NA", "FALSE,TRUE,TRUE", "TRUE,FALSE,FALSE"] * 4) + "\n")
    df, _, _ = datasets.read_upload(str(path), "r.csv")
    df = datasets.tidy_frame(df)
    assert df["whole"].tolist()[:3] == [1, 0, 1]
    assert df["gap"].equals(df["blank"]) and df["gap"].tolist()[1:3] == [1, 0]


FIGURES = pd.DataFrame({
    "Month": ["Jan 2024", "Feb 2024", "Mar 2024", "Apr 2024"], "Donations": ["£1,341.03", "-£20", "(£5.00)", "£0"], "share_who_agree": ["24%", "7.5%", "N/A", "0%"],
    "People": ["12,500", "900", "1,250.0", "7"], "Cost (£)": ["£5", "£6", "£7", "£8"], "either": ["1,234", "2,345", "3,456", "4,567"], "mixed": ["£5", "$6", "£7", "£8"],
    "Change": ["+2.1%", "-3%", "0%", "+10%"], "Profit": ["1,250.50", "(12,000)", "(9)", "+300"],
    "euros": ["€5,500", "€6,250", "€7,125", "€8,000"], "points": ["€1.500", "€2.300", "€950", "€12.000"], "phone": ["01234", "01235", "01236", "01237"], "about": ["£5", "about £6", "£7", "£8"]})


@pytest.mark.parametrize("how", ["csv", "xlsx", "pasted", "pieces"])
def test_a_column_of_money_or_percentages_opens_as_numbers(tmp_path, how):
    """£1,341.03 opened as words, so a sheet of donations had no average until the data check was found."""
    path = tmp_path / f"f.{'xlsx' if how == 'xlsx' else 'csv'}"
    FIGURES.to_excel(path, index=False) if how == "xlsx" else FIGURES.to_csv(path, index=False)
    if how == "pasted":
        df, known, notes = readers.read_pasted(FIGURES.to_csv(index=False, sep="\t"))
    elif how == "pieces":
        pieces = datasets.read_in_pieces(str(path), path.name)
        df = pd.concat([pieces.take([c]) for c in pieces.columns], axis=1)
        known, notes = pieces.known, pieces.notes
    else:
        df, known, details = datasets.read_upload(str(path), path.name)
        notes = details["notes"]
    assert df["Donations"].tolist() == [1341.03, -20, -5, 0] and df["People"].tolist() == [12500, 900, 1250, 7] and df["Cost (£)"].tolist() == [5, 6, 7, 8]
    assert df["Change"].tolist() == [2.1, -3, 0, 10] and df["Profit"].tolist() == [1250.5, -12000, -9, 300]
    assert df["share_who_agree"].tolist()[:2] == [24, 7.5] and df["share_who_agree"].isna().tolist() == [False, False, True, False]
    # A comma that could be a decimal one, two currencies and words are left for the data check to ask about.
    assert all(isinstance(df[c].iloc[0], str) for c in ("Month", "either", "mixed", "euros", "points", "about"))
    assert quality.to_numbers(df["points"]).tolist() == [1500, 2300, 950, 12000]          # no price has three figures after its point
    assert (known["Donations"]["label"], known["share_who_agree"]["label"], known["Cost (£)"]["label"]) == ("Donations (£)", "share who agree (%)", "Cost (£)")
    assert " ".join(notes).count("read as numbers") == (4 if how == "pieces" else 2)


def test_reading_as_numbers_what_already_opened_so_changes_nothing(study):
    """The steps of a project made before columns of money opened as numbers, run on the file as it opens now."""
    s = study(pd.DataFrame({"paid": [5.0, 6.0, 7.0], "when": pd.to_datetime(["2024-01-01"] * 3)}))
    df = s.files.read_frame(s.meta)
    assert transforms.as_numbers(s.meta, df, {"vars": ["paid"]})["df"]["paid"].tolist() == [5, 6, 7]
    with pytest.raises(Problem, match="Choose the text variables"):
        transforms.as_numbers(s.meta, df, {"vars": ["when"]})


def test_a_date_with_its_day_of_the_week_is_a_date():
    for typed in (["Sun 05 Jul 2026", "Monday 6 July 2026", "Tues, 7 Jul 2026"], ["Sun 05/07/2026", "Mon 13/07/2026", "Tue 14/07/2026"], ["Friday, July 3, 2026", "Sat. July 4, 2026", "Sun July 5, 2026 09:30"], ["9 July 2026 at 10:05", "10 July 2026 at 4:30 pm", "11 July 2026, 16:30"]):
        made, _, lost = textfiles.dates(pd.Series(typed))
        assert made is not None and not lost and made.dt.month.eq(7).all() and made.dt.year.eq(2026).all(), typed
    assert textfiles.dates(pd.Series(["Sunny 5 Jul 2026", "Monday", "Friday"] * 3))[0] is None


def test_seconds_since_1970_are_dates_where_the_heading_says_when():
    at = 1767225600
    for name, unit in (("timestamp", 1), ("created_at", 1000), ("Time", 1_000_000)):
        made = textfiles.numbered_dates(name, pd.Series([at * unit, (at + 600) * unit, None, (at + 86400) * unit]))
        assert made.tolist()[:2] == [pd.Timestamp("2026-01-01 00:00"), pd.Timestamp("2026-01-01 00:10")] and pd.isna(made[2]) and made[3] == pd.Timestamp("2026-01-02"), name
    assert textfiles.numbered_dates("account", pd.Series([at, at + 600, at + 900.0])) is None and textfiles.numbered_dates("time", pd.Series([at, 5e12, 1e10])) is None


def test_a_comma_in_a_file_parted_by_commas_is_between_thousands(tmp_path):
    sent = [f"{x:,}" for x in range(1234, 60000, 5011)]
    path = tmp_path / "a.csv"
    pd.DataFrame({"sent": sent, "few": ["1,234", "2,345", "3,456"] * 4}).to_csv(path, index=False)
    df, _, _ = datasets.read_upload(str(path), "a.csv")
    assert df["sent"].tolist() == list(range(1234, 60000, 5011)) and isinstance(df["few"].iloc[0], str)
    path.write_text("sent;n\n" + "\n".join(f"{x};1" for x in sent))
    assert isinstance(datasets.read_upload(str(path), "a.csv")[0]["sent"].iloc[0], str)


# ---------------------------------------------------------------- headings on two rows, and no headings

def _both_kinds(tmp_path, rows):
    width = max(map(len, rows))
    with open(tmp_path / "t.csv", "w", newline="") as f:
        csv.writer(f).writerows([["" if v is None else v for v in [*r, *[None] * (width - len(r))]] for r in rows])
    book = openpyxl.Workbook()
    for r in rows:
        book.active.append(r)
    book.save(tmp_path / "t.xlsx")
    for name in ("t.csv", "t.xlsx"):
        yield datasets.read_upload(str(tmp_path / name), name)


GROUPED = [[None, 2024, None, None, 2025], ["Region", "Men", "Women", "All", "Men", "Women", "All"],
           *[[s, i, i + 1, 2 * i + 1, i + 3, i + 5, 2 * i + 8] for i, s in enumerate(["North", "South", "East", "West", "Wales"], 11)]]


@pytest.mark.parametrize("above", [[], [["Table 4: Injuries by region and sex"], []]])
def test_years_over_men_and_women_are_put_together(tmp_path, above):
    for df, known, details in _both_kinds(tmp_path, [*above, *GROUPED]):
        assert list(df.columns) == ["Region", "Men 2024", "Women 2024", "All 2024", "Men 2025", "Women 2025", "All 2025"]
        assert len(df) == 5 and all(pd.api.types.is_numeric_dtype(df[c]) for c in df.columns[1:]) and df["Women 2025"].tolist() == [16, 17, 18, 19, 20]
        assert known["Men 2025"]["label"] == "2025: Men" and "Region" not in known
        assert textfiles.TWO_ROWS in details["notes"] and len(details["notes"]) == 1 + bool(above)


@pytest.mark.parametrize("rows", [
    [["", "2024", ""], ["Ann", "3", "4"], ["Bob", "5", "6"], ["Cat", "5", "7"]],                                # one group, over nothing with a name
    [["", "Age", ""], ["a", "Town", "Hull"], ["b", "40", "York"]],
    [["", "Age", "Town", "", "Score"], ["1", "41", "Hull", "x", "3"], ["2", "40", "York", "y", "4"]],           # row numbers as R writes them, and a column with no name
    [["", "A", "", "B", ""], ["x", "1", "2", "3", "4"], ["y", "1", "2", "3", "4"]],                             # numbers are answers
])
def test_one_row_of_headings_with_gaps_stays_one(rows):
    assert textfiles.two_rows(rows) is None


PEOPLE = [[f"P{i:03d}", ["Male", "Female"][i % 2], 18 + i * 7 % 50, f"{1 + i % 28:02d}/03/2025", 1 + i * 3 % 5] for i in range(30)]


def test_a_file_with_no_headings_keeps_its_first_case(tmp_path):
    for df, _, details in _both_kinds(tmp_path, PEOPLE):
        assert len(df) == 30 and df.iloc[0, 0] == "P000" and df.iloc[:, 2].tolist() == [r[2] for r in PEOPLE]
        assert list(df.columns) == [f"Unnamed: {j}" for j in range(5)], "which open as column_1 to column_5"
        assert details["notes"][0] == textfiles.NO_HEADINGS
    for df, _, details in _both_kinds(tmp_path, [*PEOPLE, ["Total", None, sum(r[2] for r in PEOPLE)]]):
        assert len(df) == 30 and df.iloc[-1, 0] == "P029" and "Row 31 only sums up the rows above it" in details["notes"][1]


def test_a_long_file_with_no_headings_is_read_the_same(tmp_path):
    (tmp_path / "t.csv").write_text("sep=;\n" + "".join(f"P{i};{i * 7 % 50 + 18};0{i % 9}\n" for i in range(1, 30_000)))
    df, _, details = datasets.read_upload(str(tmp_path / "t.csv"), "t.csv")
    assert len(df) == 29_999 and df.iloc[0].tolist() == ["P1", 25, 1] and textfiles.NO_HEADINGS in details["notes"]


@pytest.mark.parametrize("top, under", [
    (["Town", "2023", "2024"], ["Hull", "210", "340"]),             # years
    (["Town", "2024"], ["Hull", "2300"]),
    (["Name", "1", "2", "3"], ["Ann", "3", "2", "3"]),              # questions, in order
    (["Dose", "0", "5", "10"], ["Ann", "3", "2", "3"]),
    (["Name", "101", "340", "205"], ["Ann", "3", "2", "3"]),        # nothing like the answers
    (["", "14", "11", "12"], ["Ann", "13", "12", "13"]),            # nothing over the first column: it names the rows
    (["Name", "Age"], ["Ann", "13"]),
    (["Town", "03/01/2025", "04/01/2025"], ["Hull", "3", "5"]),     # days along the top
])
def test_numbers_and_dates_can_be_headings(top, under):
    rows = [top, *[[under[0] + str(i), *[str(int(u) + i % 3) for u in under[1:]]] for i in range(12)]]
    assert not textfiles.no_headings(rows)


@pytest.mark.parametrize("first", [["Ann", "34"], ["Ann", "-2"], ["Ann", "2.125"], ["Ann", "4", "5", "4"], ["Ann", "NA", "3", "2", "4"], ["Ann", "1987"]])
def test_a_first_row_of_answers_is_a_case(first):
    rows = [first, *[[f"B{i}", *["NA" if c == "NA" and i % 4 else str(float(c if c != "NA" else 3) + (i % 5) - 2).removesuffix(".0") for c in first[1:]]] for i in range(12)]]
    assert textfiles.no_headings(rows)


# ---------------------------------------------------------------- where a guess would cost more than it gives

def test_a_comma_is_between_thousands_only_where_commas_part_the_columns(opened):
    weights = [f"{2 + i // 10},{(i * 37) % 900 + 100}" for i in range(60)]
    df, meta = opened("id;weight\n" + "".join(f"b{i};{w}\n" for i, w in enumerate(weights)))
    assert meta["variables"][1]["type"] == "text" and df["weight"][0] == weights[0], "3,250 kg may be three and a quarter"
    df, meta = opened("id,members\n" + "".join(f'b{i},"{w}"\n' for i, w in enumerate(weights)))
    assert df["members"][0] == float(weights[0].replace(",", ""))
    assert any(f"so {weights[0]} is {weights[0].replace(',', '')}." in n and "divide by 1,000" in n for n in meta["source"]["notes"])
    _, meta = opened("id,members\n" + "".join(f'b{i},"1,{w}"\n' for i, w in enumerate(weights)))
    assert not meta["source"].get("notes"), "1,002,100 can only be one thing"


@pytest.mark.parametrize("rows", [
    [["", "A", "", "B", ""], ["x", "0", "2", "3", "4"], ["y", "1", "2", "3", "4"]],
    [["", "A", "", "B", ""], ["x", "1", "2", "1", "4"], ["y", "1", "2", "3", "4"]],
    [["", "A", "", "B", ""], ["0", "m", "f", "m", "f"], ["1", "1", "2", "3", "4"]],
])
def test_a_first_case_with_a_nought_or_a_repeat_is_no_heading(rows):
    assert textfiles.two_rows(rows) is None


def test_the_same_numbers_under_each_group_are_headings():
    rows = [["", "Men", "", "Women", ""], ["Town", "2023", "2024", "2023", "2024"], ["Hull", "4", "5", "6", "7"]]
    assert [n for n, _ in textfiles.two_rows(rows)] == ["Town", "Men 2023", "Men 2024", "Women 2023", "Women 2024"]


@pytest.mark.parametrize("heading, is_count", [
    ("Nights", True), ("nights_booked", True), ("Children under 5", True), ("Number of children", True), ("How many visits did you make?", True), ("Calls (weekly)", True),
    ("Appointments are easy to get", False), ("People listen to me", False), ("Sessions were useful", False), ("Children band", False),
])
def test_a_count_is_told_from_a_statement(opened, heading, is_count):
    _, meta = opened(f"id,{heading}\n" + "".join(f"p{i},{1 + i % 5}\n" for i in range(30)))
    assert meta["variables"][1]["measure"] == ("scale" if is_count else "ordinal")


def test_a_total_adds_up_only_when_it_is_money():
    assert textfiles.amounts_to_add("total Total (£)") and textfiles.amounts_to_add("Total cost") and textfiles.amounts_to_add("total_raised")
    assert all(map(textfiles.amounts_to_add, ("Net\nNet (£)", "VAT ($)", "Invoice value", "order_total", "Net amount")))
    assert not any(map(textfiles.amounts_to_add, ("Net promoter score", "Value", "Net weight", "Average order value", "Time from Invoice date to Date paid (days)")))
    assert not textfiles.amounts_to_add("Total cholesterol") and not textfiles.amounts_to_add("total_bilirubin")


# ---------------------------------------------------------------- headings that are not at the top

TOWNS = ["Hull", "Leeds", "York", "Goole", "Selby"]


def test_units_under_the_headings_go_into_the_labels(tmp_path):
    rows = [["Site", "Weight", "Length (cm)", "Town"], [None, "(kg)", "cm"], *[[f"S{i}", 60.5 + i, 100 + i, t] for i, t in enumerate(TOWNS)]]
    for above in ([], [["Table 1: Sizes"], []]):
        for df, known, details in _both_kinds(tmp_path, [*above, *rows]):
            assert len(df) == 5 and df["Weight"].tolist() == [60.5, 61.5, 62.5, 63.5, 64.5]
            assert known["Weight"]["label"] == "Weight (kg)" and known["Length (cm)"]["label"] == "Length (cm)" and "Town" not in known
            assert details["notes"][-1] == f"Row {len(above) + 2} gives the units, so it is not counted as a case. They are in the labels."


def test_headings_on_every_page_are_no_cases(tmp_path):
    page = [["Name", "Score"], *[[t, i] for i, t in enumerate(TOWNS)]]
    for df, _, details in _both_kinds(tmp_path, [*page, [], *page, *page]):
        assert df["Score"].tolist() == [0, 1, 2, 3, 4] * 3
        assert details["notes"] == ["Rows 8 and 14 say the headings again, so they are not counted as cases."]


@pytest.mark.parametrize("title", [[], [["Who worked there"]]])
def test_a_second_table_lower_down_is_offered_too(tmp_path, title):
    rows = [["Site", "Visits"], *[[t, 10 + i] for i, t in enumerate(TOWNS)], ["Total", 60], [], *title, ["Staff", "Hours", "Role"], ["Ann", 30, "Nurse"], ["Bob", 20, "Clerk"], ["Cat", 25, "Nurse"]]
    pd.DataFrame(rows).to_csv(tmp_path / "t.csv", index=False, header=False)
    pd.DataFrame(rows).to_excel(tmp_path / "t.xlsx", index=False, header=False)
    for name in ("t.csv", "t.xlsx"):
        with pytest.raises(datasets.Problem) as asked:
            datasets.read_upload(str(tmp_path / name), name)
        towns, staff = asked.value.extra["choose_table"]["tables"]
        assert staff["name"].endswith("Who worked there" if title else "Table 2") and staff["rows"] == 3
        df, _, details = datasets.read_upload(str(tmp_path / name), name, table=towns["name"])
        assert df.iloc[:, 0].tolist() == TOWNS and df["Visits"].tolist() == [10, 11, 12, 13, 14]
        assert any("Staff, Hours, Role" in n for n in details["notes"])
        df, _, _ = datasets.read_upload(str(tmp_path / name), name, table=staff["name"])
        assert df["Staff"].tolist() == ["Ann", "Bob", "Cat"] and df["Hours"].tolist() == [30, 20, 25]


@pytest.mark.parametrize("rows", [
    [["Name", "Score", "Town"], ["Ann", "absent", "Hull"], ["Bob", "3", "York"], ["Cat", "4", "Hull"], ["Dan", "5", "Hull"]],                                   # a first case with a word
    [["Name", "Score", "Town"], ["", "absent", "Hull"], ["Bob", "3", "York"], ["Cat", "4", "Hull"], ["Dan", "5", "Hull"]],
    [["Name", "Score"], ["Ann", "3"], ["Bob", "4"], ["Cat", "2"], ["", ""], ["Dan", "absent"], ["Eve", "3"], ["Flo", "4"], ["Guy", "3"]],                        # after a gap
    [["Name", "First", "Second"], ["Ann", "3", "1"], ["Bob", "4", "2"], ["Cat", "2", "2"], ["", "", ""], ["Dan", "absent", "ill"], ["Eve", "3", "4"], ["Flo", "4", ""], ["Guy", "3", ""]],
    [["Name", "First", "Second"], ["Ann", "3", "1"], ["Bob", "4", "2"], ["Cat", "2", "2"], ["", "", ""], ["Dan", "absent", "ill"], ["Eve", "absent", "4"], ["Flo", "4", "3"], ["Guy", "3", "2"]],
    [["Name", "First", "Second"], ["", "absent", "absent"], ["Bob", "4", "2"], ["Cat", "2", "2"], ["Dan", "3", "1"]],                                             # somebody with no name
    [["Name", "Town"], ["Ann", "Hull"], ["Bob", "York"], ["Cat", "Hull"], ["", ""], ["Dan", "Hull"], ["Eve", "York"], ["Flo", "York"], ["Guy", "Hull"]],
])
def test_cases_are_not_taken_for_headings_lower_down(rows):
    assert layout.left_out(rows[0], rows[1:], 2) == (set(), [], {})


def test_a_long_column_of_amounts_is_read_as_a_short_one_is():
    rng = np.random.default_rng(4)
    for form in (lambda x: f"£{x:,.2f}", lambda x: f" $ {x:.0f}", lambda x: f"{x / 90:.1f}%", lambda x: f"£{x:.2f}" if x > 20 else f"-£{x:.2f}", lambda x: f"£{x:.2f}" if x > 20 else "none given", lambda x: f"£{x:.2f}" if x > 20 else f"{x:.2f}"):
        s = pd.Series([form(x) if i % 7 else None for i, x in enumerate(rng.uniform(1, 9_000, 6_000))], index=range(5, 6_005), name="paid", dtype="str")
        long, parts = textfiles._figures(s), [textfiles._figures(s.iloc[i:i + 3_000]) for i in (0, 3_000)]
        if long is None:
            assert None in parts
            continue
        assert long[1] == parts[0][1] and long[0].dtype == "float64"
        pd.testing.assert_series_equal(long[0], pd.concat([p[0] for p in parts]))


def test_row_names_and_an_answer_with_a_comma_open_together(opened):
    rows, meta = opened('"","name","place"\n' + "".join(f'"{i}",{i * 3},c(35.{i}, 31.{i})\n' for i in range(1, 9)))
    assert rows["name"] == [i * 3 for i in range(1, 9)], "each value stays under its heading"
    assert "more values than there are headings" in notes(meta)


@pytest.mark.parametrize("how", ["csv", "xlsx"])
def test_a_dash_in_a_gap_does_not_make_words_of_numbers_or_dates(tmp_path, how):
    d = pd.DataFrame({"score": ["5", "4", "-", "3", "1", "2"] * 3, "closed": ["2025-01-06", "-", "2025-01-08", "2025-02-01", "2025-02-02", "--"] * 3,
                      "result": ["+", "-", "+", "+", "-", "-"] * 3, "word": ["Yes", "-", "No", "Yes", "No", "No"] * 3, "paid": [" £-   ", " £1,250.50 ", " £3,000.00 ", " £-   ", " £4.00 ", "£5"] * 3})
    if how == "xlsx":
        d["score"] = [v if v == "-" else int(v) for v in d["score"]]
    path = tmp_path / f"d.{how}"
    d.to_excel(path, index=False) if how == "xlsx" else d.to_csv(path, index=False)
    df, _, _ = datasets.read_upload(str(path), path.name)
    assert df["score"].isna().sum() == 3 and df["score"].sum() == 45
    assert df["result"].tolist() == d["result"].tolist() and df["word"].tolist() == d["word"].tolist()
    assert df["closed"].isna().sum() == 6 and df["paid"].tolist()[:6] == [0, 1250.5, 3000, 0, 4, 5]          # as Excel's accounting format has them


def test_a_decade_keeps_its_apostrophe(tmp_path):
    for years in (("'90s", "'80s", "'70s"), ("'98", "'99", "'01"), ("'98-99", "'99-00", "'00-01")):
        (tmp_path / "y.csv").write_text("when,n\n" + "\n".join(f"{y},{i}" for i, y in enumerate(years)))
        df, _, details = datasets.read_upload(str(tmp_path / "y.csv"), "y.csv")
        assert df["when"].tolist() == list(years) and not details["notes"]


@pytest.mark.parametrize("write,way", [(lambda d: f"{d.month:02d}/{d.day:02d}/{d.year} {d.hour}:{d.minute:02d}", "month"), (lambda d: f"{d.day:02d}/{d.month:02d}/{d.year} {d.hour:02d}:{d.minute:02d}", "day")])
def test_readings_through_the_day_say_which_way_round_their_dates_are(write, way):
    """The 3rd to the 8th of November, or the 11th of six months in turn: only one of them is what a sensor writes."""
    when = pd.Series(pd.date_range("2025-11-03", periods=120, freq="h"))
    read, said, lost = textfiles.dates(when.map(write))
    assert said == way and list(read) == list(when) and not lost
    assert textfiles.dates(pd.Series([write(d).split()[0] for d in when]))[1] == "either", "days with no time may be the 11th of each month"


def test_a_count_with_few_answers_and_not_known_is_numbers():
    for said in ("Qty on hand", "Stock", "Units ordered"):
        assert textfiles.a_count(said), said
    for said in ("Orchid count", "Fall_count", "Sightings", "No. absences", "Errors made", "Accidents last year", "Falls in the last 12 months"):
        assert textfiles.a_count(said), said
    assert not textfiles.a_count("Errors are punished here") and not textfiles.a_count("Discount")
    assert not textfiles.a_count("Stock code") and not textfiles.amounts_to_add("Unit cost") and textfiles.amounts_to_add("Votes")


def test_dates_with_no_year_are_settled_by_their_days_of_the_week():
    s = lambda *said: pd.Series(list(said))
    today = dt.date(2025, 12, 25)
    read, year = textfiles.dates_with_no_year(s("Tue 02 Sep 07:00", "Wed 3rd Sept 18:30", None, "Thursday, September 4 5:15 pm"), today)
    assert year == "2025" and list(read.dropna()) == [pd.Timestamp("2025-09-02 07:00"), pd.Timestamp("2025-09-03 18:30"), pd.Timestamp("2025-09-04 17:15")] and read.isna().tolist() == [False, False, True, False]
    over, years = textfiles.dates_with_no_year(s("Tue 30 Dec", "Wed 31 Dec", "Thu 1 Jan"), today)
    assert years == "2025 and 2026" and list(over) == list(pd.date_range("2025-12-30", periods=3))
    for said in (("Tue 02 Sep", "Tue 03 Sep", "Thu 04 Sep"), ("02 Sep", "03 Sep", "04 Sep"), ("Tue 02 Sep", "Tue 02 Sep"), ("Sun 30 Feb", "Mon 1 Mar", "Tue 2 Mar"), ("Mon 1", "Tue 2", "Wed 3")):
        assert textfiles.dates_with_no_year(s(*said), today) is None, said


def test_a_booking_list_with_no_year_opens_as_dates_and_says_so(tmp_path):
    path = tmp_path / "b.csv"
    path.write_text("When,Class\nTue 02 Sep 07:00,Yoga\nWed 03 Sep 18:00,Spin\nThu 04 Sep 07:00,Yoga\n")
    df = datasets.read_upload(str(path), "b.csv")[0]
    told = {}
    assert datasets.maybe_dates(df, told)["When"].dt.month.tolist() == [9, 9, 9]
    assert "have no year" in textfiles.date_notes(told)[0]


def test_decimal_commas_in_a_file_parted_by_semicolons(tmp_path):
    path = tmp_path / "poids.csv"
    path.write_text("ID;Poids;Prix;Code;Milliers\n" + "".join(f"{i};{50 + i},{i};1.23{i},50 €;ok, {i};1,23{i}\n" for i in range(6)), encoding="utf-8")
    df, known, details = datasets.read_upload(str(path), "poids.csv")
    assert df["Poids"].tolist() == [50.0, 51.1, 52.2, 53.3, 54.4, 55.5] and df["Prix"].iloc[1] == 1231.5 and known["Prix"]["label"] == "Prix (€)"
    assert any("“Poids”" in n and "50,0 is 50" in n for n in details["notes"]) and not pd.api.types.is_numeric_dtype(df["Milliers"]), "1,234 may be a thousand"


def test_what_a_program_wrapped_for_excel(tmp_path):
    path = tmp_path / "orders.csv"
    path.write_text("Order,Post,Said\n" + "".join(f'"=""0{i}5-17""",\'{i}\',\'so be it\'\n' for i in range(5)))
    df, _, details = datasets.read_upload(str(path), "orders.csv")
    assert df["Order"].iloc[2] == "025-17" and df["Post"].astype(str).tolist() == list("01234") and df["Said"].iloc[0] == "'so be it'" and any("Excel" in n for n in details["notes"])


def test_a_heading_that_is_there_twice(tmp_path):
    """As Strava writes its files: Distance in kilometres, and again in metres."""
    text = "Name,Distance,Time,Q1,Q1.1,Distance,Time\n" + "".join(f"Run {i},{i}.5,{i * 7},{i % 3},{i % 2},{i}500,{i * 7}\n" for i in range(1, 9))
    (tmp_path / "runs.csv").write_text(text)
    df, known, details = datasets.read_upload(str(tmp_path / "runs.csv"), "runs.csv")
    assert [(known.get(c) or {}).get("label") for c in df.columns] == [None, None, None, None, None, "Distance (2)", "Time (2)"], "Q1.1 is a question of its own"
    said = " ".join(details["notes"])
    assert "“Distance (2)” is the same in another unit, 1,000 times as large" in said and "“Time (2)” holds the same, so use either" in said
    pd.DataFrame([r.split(",") for r in text.splitlines()]).to_excel(tmp_path / "runs.xlsx", index=False, header=False)
    df, known, _ = datasets.read_upload(str(tmp_path / "runs.xlsx"), "runs.xlsx")
    assert known["Distance.1"]["label"] == "Distance (2)" and "Q1.1" not in known


@pytest.mark.parametrize("typed, read, such", [
    (["0.00", "3.25-", "6.50-", "9.75"], [0, -3.25, -6.5, 9.75], "so 3.25- is -3.25"),
    (["1,054.00 CR", "45.20 DR", "£12.00 CR"], [1054, -45.2, 12], "so 45.20 DR is -45.2"),
    (["£20.00", "£35.10 CR", "£7.00"], [20, -35.1, 7], "so £35.10 CR is -35.1"),                 # a credit card, where what is paid in is marked
    (["10 CR", "12 CR", "9 CR"], [10, 12, 9], "with the CR left off")])
def test_the_sign_after_a_figure(typed, read, such):
    df, known = pd.DataFrame({"Balance": pd.Series(typed, dtype="str")}), {}
    (said,) = textfiles.read_figures(df, known, ",")
    assert df["Balance"].tolist() == read and said.endswith(f"{such}.")
    assert (known.get("Balance") or {}).get("label", "Balance") == ("Balance (£)" if any("£" in a for a in typed) else "Balance")


@pytest.mark.parametrize("typed", [["5-", "10-15", "20"], ["12", "13", "14"], ["1 cr", "2-", "3"], ["A-", "B", "C-"]])
def test_what_has_no_sign_after_it(typed):
    assert textfiles._sign_after(pd.Series(typed, dtype="str")) is None


@pytest.mark.parametrize("typed, starts, ends", [
    (["Jan 22 - Feb 22", "Feb 22 - Mar 22", "Dec 22 - Jan 23"], ["2022-01-01", "2022-02-01", "2022-12-01"], ["2022-02-01", "2022-03-01", "2023-01-01"]),
    (["01/03/2024 to 31/03/2024", "01/04/2024 to 30/04/2024", "01/05/2024 to 31/05/2024"], ["2024-03-01", "2024-04-01", "2024-05-01"], ["2024-03-31", "2024-04-30", "2024-05-31"]),
    (["3-9 March 2025", "31 Mar - 6 Apr 2025", "29 Dec - 4 Jan 2026"], ["2025-03-03", "2025-03-31", "2025-12-29"], ["2025-03-09", "2025-04-06", "2026-01-04"]),
    (["Jan - Mar 2024", "Apr - Jun 2024", "Jul - Sep 2024"], ["2024-01-01", "2024-04-01", "2024-07-01"], ["2024-03-01", "2024-06-01", "2024-09-01"])])
def test_periods_from_one_date_to_another(typed, starts, ends):
    read = textfiles.two_dates(typed)
    assert [f"{read[a][0]:%Y-%m-%d}" for a in typed] == starts and [f"{read[a][1]:%Y-%m-%d}" for a in typed] == ends
    assert in_order(tuple(reversed(typed))).steps == tuple(typed)


@pytest.mark.parametrize("typed", [["Leeds - York", "York - Hull", "Hull - Leeds"], ["9 - 5", "1 - 2", "3 - 4"], ["2024-01-02", "2024-02-03", "2024-03-04"], ["Mar 22 - Feb 22", "Feb 22 - Mar 22", "Apr 22 - May 22"]])
def test_what_is_no_period_from_one_date_to_another(typed):
    assert textfiles.two_dates(typed) is None


def test_each_period_is_given_two_dates(study):
    s = study(pd.DataFrame({"Period": [f"{a} 24 - {b} 24" for a, b in (("Jan", "Feb"), ("Feb", "Mar"), ("Mar", "Apr"), ("Apr", "May"))], "Total": [4.5, 6.25, 5.75, 9.5]}))
    found = next(f for f in quality.check(s.meta, s.files.read_frame(s.meta))["findings"] if f["id"] == "period_dates")
    assert "from 1 January 2024 to 1 February 2024" in found["vars"][0]["note"]
    (said,) = chooser.cautions(s.files, s.meta, "series", {"series": ["Total"], "time": ["Period"]})
    assert said["kind"] == "period_dates" and said["becomes"] == "Period_from"
    meta = transforms.apply(s.files, s.meta["id"], found["fix"]["op"], found["fix"]["args"])["meta"]
    assert [(v["name"], v["type"]) for v in meta["variables"]][:3] == [("Period", "text"), ("Period_from", "date"), ("Period_to", "date")]


MEMBERS = "".join(f"P{i},{20 + i},Leeds,{'Yes' if i % 2 else 'No'},fine\n" for i in range(20))


@pytest.mark.parametrize("row, there", [
    ("Smith, John,40,Hull,Yes,good", ("Name", "Smith, John")),
    ("P21,40,Hull,Yes,good, but slow", ("Comment", "good, but slow")),
    ("P21,40,Hull,Yes,good,but slow,and dear", ("Comment", "good,but slow,and dear")),
    ("P21,40,Hull,Yes,,", ("City", "Hull"))])
def test_a_comma_with_no_quotation_marks_round_the_answer(row, there):
    """Everything else in the row fits only one way, wherever in the file it is."""
    for text in (f"{row}\n{MEMBERS}", f"{MEMBERS}{row}\n"):
        table = textfiles.look_at_text(f"Name,Age,City,Member,Comment\n{text}")
        df = table.read()
        assert len(df) == 21 and list(df.columns) == ["Name", "Age", "City", "Member", "Comment"] and there[1] in df[there[0]].tolist()
        assert "," not in there[1] or any(f"“{there[1]}” in “{there[0]}”" in n for n in table.notes)


def test_a_comma_among_the_thousands_with_no_quotation_marks():
    table = textfiles.look_at_text("Name,Spent,Visits\n" + "".join(f"P{i},{200 + i},{i}\n" for i in range(12)) + "P13,1,200,4\n")
    assert table.read()["Spent"].tolist()[-1] == 1200


def test_a_row_that_could_be_read_two_ways_is_refused():
    with pytest.raises(textfiles.ReadError, match="Line 14 of that file has 4 values where the others have 3"):
        textfiles.look_at_text("Name,Town,Note\n" + "".join(f"P{i},Town{i},n{i}\n" for i in range(12)) + "P13,a,b,c\n").read()


def test_short_codes_keep_their_noughts_where_the_heading_says_so():
    table = textfiles.look_at_text("Site code,age,FIPS,code\n01,07,001,1\n02,08,013,2\n10,12,055,10\n")
    df = table.read()
    assert df["Site code"].tolist() == ["01", "02", "10"] and df["FIPS"].tolist() == ["001", "013", "055"] and df["age"].tolist() == [7, 8, 12] and df["code"].tolist() == [1, 2, 10]


@pytest.mark.parametrize("said, dates", [
    (["3-Apr", "4-May", "5-Jun", "9-Apr", "11-Jul"], ["2025-04-03", "2025-05-04", "2025-06-05", "2025-04-09", "2025-07-11"]),          # not still to come
    (["5-Oct", "6 Nov", "3rd Mar", "20-Dec", "14-Jan"], ["2024-10-05", "2024-11-06", "2025-03-03", "2024-12-20", "2025-01-14"]),       # over the New Year
    (["23-Apr", "24-Apr", "25-May", "26-Jun", "27-Jun"], None),                # may be months of 2023 to 2027
    (["3-Apr", "31-Feb", "5-Jun", "9-Apr", "11-Jul"], None),
])
def test_a_day_and_a_month_with_no_year(said, dates):
    found = textfiles.days_of_no_year(pd.Series(said), today=dt.date(2026, 1, 20))
    assert (found and [f"{d:%Y-%m-%d}" for d in found[0]]) == dates


def test_the_check_reads_dates_with_no_year(files):
    df = pd.DataFrame({"Booked": [f"{d}-{m}" for m in ("Apr", "May") for d in range(1, 29)], "n": range(56)})
    meta = Study(files, df).meta
    (said,) = [f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "dates_no_year"]
    meta = transforms.apply(files, meta["id"], said["fix"]["op"], said["fix"]["args"])["meta"]
    when = files.read_frame(meta)["Booked"]
    assert when.dt.year.nunique() == 1 and when.max() <= pd.Timestamp.today() and when.is_monotonic_increasing


def test_a_time_with_a_full_stop():
    assert str(textfiles.dates(pd.Series(["01/05/2025 09.30", "22/05/2025 14.05"]))[0][1]) == "2025-05-22 14:05:00"


def test_years_however_they_are_typed():
    said = ["Sept 2019", "01/09/2019", "March 2021", "2022", "Spring 2022", "about 2018", "12/2020", "c. 1845", "1850/51", "03/04/19", "1907?", "1850s", "bef. 1846", "unknown"]
    found = textfiles.years_typed(said)
    assert [found.get(a) for a in said] == [2019, 2019, 2021, 2022, 2022, 2018, 2020, 1845, 1850, 2019, 1907, 1850, 1846, None]
    assert textfiles.years_typed(["2019", "2020", "2021"]) is None and textfiles.years_typed(["World Cup 2018", "Euro 2016", "2014", "Marathon 2012"]) is None


def test_the_check_makes_the_year_of_them(files):
    df = pd.DataFrame({"Joined": ["Sept 2019", "01/09/2019", "2022", "Spring 2021", "unknown"] * 6, "Born": ["c. 1845", "1850", "3 Mar 1851", "abt 1860", "1861"] * 6})
    meta = Study(files, df).meta
    (said,) = [f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "years_typed"]
    assert "unknown" in said["vars"][0]["note"]
    meta = transforms.apply(files, meta["id"], said["fix"]["op"], said["fix"]["args"])["meta"]
    made = files.read_frame(meta)
    assert made["Joined_year"].dropna().unique().tolist() == [2019, 2022, 2021] and made["Born_year"].min() == 1845
    assert [v["measure"] for v in meta["variables"] if v["name"].endswith("_year")] == ["scale"] * 2
    assert not [f for f in quality.check(meta, made)["findings"] if f["id"] == "years_typed"]


@pytest.mark.parametrize("line, headings", [
    ("Name,How was it? (1 = poor, 10 = good),Again?", ["Name", "How was it? (1 = poor, 10 = good)", "Again?"]),
    ("Name,Would you like tea, or coffee?,Again?", ["Name", "Would you like tea, or coffee?", "Again?"]),
    ("Name,Best (a, b, or c),Again?", ["Name", "Best (a, b, or c)", "Again?"]),
])
def test_a_heading_with_a_comma_and_no_quotation_marks(line, headings):
    table = textfiles.look_at_text(line + "\nAnn,3,Yes\nBo,7,No\nCy,9,Yes\n")
    df = table.read()
    assert table.header == headings and any("put back together" in n for n in table.notes)
    assert df.iloc[:, 1].astype(float).tolist() == [3, 7, 9] and df.iloc[:, 2].tolist() == ["Yes", "No", "Yes"]


@pytest.mark.parametrize("text", ["Name,Age, Comments\nAnn,34\nBo,56\nCy,28\n", "Name,Age,Town\nAnn,34\nBo,56\nCy,28\n", "Name,Tea, or coffee\nAnn,3,4\nBo,5,6\nCy,7,8\n"])
def test_headings_that_are_as_they_should_be(text):
    table = textfiles.look_at_text(text)
    assert len(table.header) == 3 and not any("put back together" in n for n in table.notes)
