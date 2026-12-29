# SPDX-License-Identifier: Apache-2.0
"""Tables laid out for people to read (layout.py): what is not a case is not
counted as one, and nothing that could be a case is lost."""

import csv
import datetime as dt
import io
import re
import zipfile

import numpy as np
import openpyxl
import pandas as pd
import pytest

from conftest import Study
from tally_engine import datasets, layout, quality, readers, textfiles, transforms
from tally_engine.datasets import Problem, maybe_dates, read_upload

HEAD = ["ID", "Region", "Age", "Score", "Visited"]
CASES = [[f"P{i:02d}", ["North", "South"][i % 2], 20 + i, 50.5 + i * 0.7, dt.date(2025, 3, 1 + i % 28)] for i in range(1, 31)]
SUM = ["Total", None, None, round(sum(r[3] for r in CASES), 1), None]


@pytest.fixture(params=["xlsx", "csv", "pasted"])
def opened(tmp_path, request):
    """A sheet saved as a workbook, as CSV, or copied, and read."""
    def read(rows, merged=()):
        kind = "xlsx" if merged else request.param
        if kind == "xlsx":
            book = openpyxl.Workbook()
            for r in rows:
                book.active.append(r)
            for m in merged:
                book.active.merge_cells(m)
            book.save(tmp_path / "a.xlsx")
            df, _, details = read_upload(str(tmp_path / "a.xlsx"), "a.xlsx")
            return maybe_dates(df), details.get("notes") or []
        said = [["" if c is None else c.isoformat() if isinstance(c, dt.date) else c for c in r] for r in rows]
        text = io.StringIO(newline="")
        csv.writer(text, delimiter="," if kind == "csv" else "\t").writerows(said)
        if kind == "pasted":
            df, _, notes = readers.read_pasted(text.getvalue())
            return maybe_dates(df), notes
        (tmp_path / "a.csv").write_text(text.getvalue(), encoding="utf-8", newline="")
        df, _, details = read_upload(str(tmp_path / "a.csv"), "a.csv")
        return maybe_dates(df), details.get("notes") or []
    return read


def test_a_total_and_a_note_at_the_foot_are_no_cases(opened):
    want, none = opened([HEAD, *CASES])
    got, notes = opened([HEAD, *CASES, SUM, [None] * 5, ["Note: scores are out of 100."] + [None] * 4, ["Collected by the clinic between March and May."] + [None] * 4])
    assert got.equals(want) and list(got.dtypes) == list(want.dtypes) and not none
    assert notes == ["Row 32 only sums up the rows above it, so it is not counted as a case.", "The 2 lines under the table are not counted as cases. The first says “Note: scores are out of 100.”"]


def test_a_title_above_and_an_average_below(opened):
    mean = ["Average", None, 35.5, round(sum(r[3] for r in CASES) / 30, 2), None]
    got, notes = opened([["Clinic audit"] + [None] * 4, [None] * 5, HEAD, *CASES, SUM, mean])
    assert len(got) == 30 and got["Age"].sum() == 1065
    assert "Rows 34 and 35 only sum up others, so they are not counted as cases." in notes


def test_a_total_under_each_group_and_one_for_all(opened):
    rows, over = [["Region", "Branch", "Sales"]], []
    for region, some in (("North", [5, 7, 9]), ("South", [4, 4]), ("East", [1, 2, 3, 4])):
        rows += [[region, f"{region} {i}", s] for i, s in enumerate(some)] + [[f"{region} total", None, sum(some)]]
        over += some
    got, notes = opened([*rows, ["Grand total", None, sum(over)]])
    assert got["Sales"].tolist() == over and notes == ["Rows 5, 8, 13 and 14 only sum up others, so they are not counted as cases."]


@pytest.mark.parametrize("row", [
    ["Total", None, None, 1234.5, None],                    # does not add up
    ["P31", "North", 30, None, None],                       # a case with little in it
    ["P31", "Total", 35, 60.0, dt.date(2025, 3, 2)],
    ["Average", "North", 35, 60.0, None],
])
def test_what_could_be_a_case_is_kept(opened, row):
    got, notes = opened([HEAD, *CASES, row])
    assert len(got) == 31 and not notes


def test_answers_in_words_like_these_are_kept(opened):
    rows = [[i, ["Average", "Good", "Total rubbish", "Overall fine", "Mean"][i % 5], 1 + i % 5, 1 + (i * 3) % 5] for i in range(1, 41)]
    got, notes = opened([["No", "Service", "Q1", "Q2"], *rows])
    assert len(got) == 40 and not notes
    # and the third row of a numbered list, where one and two make three
    got, notes = opened([["No", "Word", "Q1"], [1, "Bill", 4], [2, "Sum", 4], [3, "Total", 5], [4, "Tax", 1]])
    assert len(got) == 4 and not notes


def test_a_cell_merged_down_the_sheet_speaks_for_every_row_it_covers(opened):
    rows = [["Region", "Branch", "Sales"], ["North", "A", 5], [None, "B", 7], [None, "C", 9], ["North total", None, 21], ["South", "D", 4], [None, "E", None], [3, "F", 1], [None, "G", 2]]
    got, notes = opened(rows, merged=["A2:A4", "A6:A7", "A8:A9"])
    assert got["Region"].tolist() == ["North"] * 3 + ["South"] * 2 + [3, 3] and got["Sales"].tolist()[:4] == [5, 7, 9, 4]
    assert notes == ["Row 5 only sums up the rows above it, so it is not counted as a case.", "Cells merged down the sheet, in Region, are given in every row they cover."]


def test_formulas_with_no_answer_saved_are_said_and_gaps_are_no_variables(opened):
    rows = [["Donor", None, "Gift", "Aid"], *([f"D{i}", None, 10 + i, f"=C{i + 2}*0.25"] for i in range(12)), ["Total", None, "=SUM(C2:C13)", None]]
    got, notes = opened(rows, merged=["F1:F2"])
    assert list(got.columns) == ["Donor", "Gift", "Aid"] and len(got) == 12 and got["Aid"].isna().all()
    assert notes[-1].startswith("12 formulas have no answer saved in the file")


def test_a_formula_that_answers_with_nothing_is_no_gap():
    cell = lambda t, v: f'<c r="B{t}"{" t=" + chr(34) + "str" + chr(34) if v is None else ""}><f>IF(A{t}="","",A{t})</f><v></v></c>'
    said = lambda *cells: layout.looks_in_sheet(io.BytesIO("".join(cells).encode()))[1]
    assert said(cell(2, None), '<c t="str" r="B3" s="1"><f>A3</f><v/></c>') == [] and said(cell(2, None), cell(4, 0)) == [4]


def test_a_row_with_a_value_too_many_is_said_by_its_own_line():
    text = "Audit\n\nid,a,b\n" + "".join(f"P{i},{i},2\n" for i in range(1, 9)) + "P9,1,2,3\nTotal,36,16\n"
    with pytest.raises(textfiles.ReadError, match="Line 12 of that file"):
        textfiles.look_at_text(text).read()


def test_a_column_with_a_heading_or_an_answer_is_kept(opened):
    got, _ = opened([["A", None, None, "B"], [1, None, None, 2], [3, None, 7, 4], [5, None, None, 6]])
    assert got.shape == (3, 3) and got.iloc[1, 1] == 7


def test_an_opendocument_sheet_is_read_the_same_way(tmp_path):
    import pandas as pd

    rows = [HEAD[:4], *[r[:4] for r in CASES], SUM[:4], [None] * 4, ["Source: the clinic's own records."] + [None] * 3]
    table = "".join("<table:table-row>" + "".join("<table:table-cell/>" if c is None else f'<table:table-cell office:value-type="float" office:value="{c}"/>' if isinstance(c, (int, float)) else f'<table:table-cell office:value-type="string"><text:p>{c}</text:p></table:table-cell>' for c in r) + "</table:table-row>" for r in rows)
    import zipfile
    with zipfile.ZipFile(tmp_path / "a.ods", "w") as z:
        z.writestr("mimetype", "application/vnd.oasis.opendocument.spreadsheet")
        z.writestr("content.xml", '<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"><office:body><office:spreadsheet><table:table table:name="S">' + table + "</table:table></office:spreadsheet></office:body></office:document-content>")
        z.writestr("META-INF/manifest.xml", '<manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0"/>')
    df, _, details = read_upload(str(tmp_path / "a.ods"), "a.ods")
    assert len(df) == 30 and pd.api.types.is_numeric_dtype(df["Score"]) and len(details["notes"]) == 2


def test_a_long_file_is_read_as_it_stands(monkeypatch):
    monkeypatch.setattr(layout, "MOST", 25)
    text = "\n".join(["a,b", *(f"x{i},{i}" for i in range(30)), f"Total,{sum(range(30))}"])
    assert len(textfiles.look_at_text(text).read()) == 31


def test_a_file_that_cannot_be_read_to_its_end_is_not_written_out_again():
    text = "a,b,c\n" + "".join(f"x{i},{i},1\n" for i in range(9)) + "Total,36,9\n\"never closed,1,2\n" + "y,1,2\n" * 40000
    assert textfiles.look_at_text(text).notes == []


def outline():
    """Sales by region, branch and month, with each name on its first row only."""
    return pd.DataFrame([(r if i + j == 0 else None, f"{r} {b}" if j == 0 else None, m, 100.0 * i + j) for r in ("North", "South", "East") for i, b in enumerate("AB") for j, m in enumerate(("Jan", "Feb", "Mar"))],
                        columns=["Region", "Branch", "Month", "Sales"])


def test_a_group_named_on_its_first_row_is_filled_down(files):
    """As a pivot table writes it. Two in three rows belonged to no region, and every comparison left them out."""
    s = Study(files, outline())
    found = {f["id"]: f for f in quality.check(s.meta, files.read_frame(s.meta))["findings"]}
    assert [v["name"] for v in found["named_once"]["vars"]] == ["Region", "Branch"] and "mostly_missing" not in found
    assert found["named_once"]["vars"][0]["note"] == "15 blanks under 3 names, such as “North”"
    fix = found["named_once"]["fix"]
    done = transforms.apply(files, s.meta["id"], fix["op"], fix["args"])
    assert done["say"] == "27 blanks filled with the value above, in 2 variables."
    got = files.read_frame(done["meta"])
    assert got["Region"].value_counts().to_dict() == {"North": 6, "South": 6, "East": 6} and got["Branch"].iloc[4] == "North B" and got["Sales"].equals(outline()["Sales"])
    assert "named_once" not in {f["id"] for f in quality.check(done["meta"], got)["findings"]}
    with pytest.raises(Problem, match="no blank with a value above"):
        transforms.apply(files, s.meta["id"], "fill_down", {"vars": ["Region"]})


def test_an_answer_few_people_gave_is_not_a_group_named_once():
    rng = np.random.default_rng(14)
    for seed in range(300):
        n = int(rng.integers(20, 400))
        few = pd.Series(np.where(rng.random(n) < rng.uniform(0.05, 0.5), rng.choice(["Dr", "Prof", "Sir", "Dame", "Rev"], n), None))
        few.iloc[0] = "Dr"
        assert layout.written_once({"title": few}.get, ["title", "age"], n) == [] or few.notna().sum() <= 4, seed
    once = outline()
    assert layout.written_once(once.get, ["Month", "Region", "Sales"], len(once)) == [], "a group comes before what is in it"
    assert layout.written_once({"x": pd.Series([2682.7, None, None, 2690.1, None, None]), "y": None}.get, ["x", "y"], 6) == [], "a measurement names nothing"


def test_rows_a_filter_hides_are_said_to_be_here(tmp_path):
    """A person who filtered a sheet to the North sees 10 rows and gets 30."""
    book = openpyxl.Workbook()
    sheet = book.active
    for r in [["Region", "Score"], *([["North", "South", "East"][i % 3], i] for i in range(30))]:
        sheet.append(r)
    sheet.auto_filter.ref = "A1:B31"
    for i in range(30):
        sheet.row_dimensions[i + 2].hidden = i % 3 > 0
    book.save(tmp_path / "f.xlsx")
    df, _, details = read_upload(str(tmp_path / "f.xlsx"), "f.xlsx")
    assert len(df) == 30 and any(n.startswith("20 rows are hidden in the workbook") for n in details["notes"])


@pytest.mark.parametrize("name", ["f.xlsx", "f.ods"])
def test_hidden_rows_are_said_in_a_long_sheet_too(tmp_path, monkeypatch, name):
    if name == "f.ods":
        from test_readers import cell, ods, row
        rows = [row(cell("Region"), cell("Score")), *(row(cell("North"), cell(i, "float")) for i in range(10)), row(cell("South"), cell(1, "float"), repeat=20).replace("<table:table-row", '<table:table-row table:visibility="filter"')]
        ods(tmp_path / name, {"S": rows})
    else:
        book = openpyxl.Workbook()
        for r in [["Region", "Score"], *([["North", "South", "East"][i % 3], i] for i in range(30))]:
            book.active.append(r)
        for i in range(30):
            book.active.row_dimensions[i + 2].hidden = i % 3 > 0
        book.save(tmp_path / name)
    monkeypatch.setattr(layout, "MOST", 20)
    monkeypatch.setattr("tally_engine.datasets.LONG_BOOK", 1)
    df, _, details = read_upload(str(tmp_path / name), name)
    assert len(df) == 30 and any(n.startswith("20 rows are hidden in the workbook") for n in details["notes"])


def test_hidden_rows_that_say_to_be_repeated_are_not_written_out():
    import xml.etree.ElementTree as ET

    from tally_engine import readers
    table = ET.Element(f"{{{readers.T}}}table")
    for _ in range(10_000):
        ET.SubElement(table, f"{{{readers.T}}}table-row", {f"{{{readers.T}}}visibility": "filter", f"{{{readers.T}}}number-rows-repeated": "99999"})
    (_, hidden), = readers.ods_looks([table]).values()
    assert len(hidden) == 10_000


@pytest.mark.parametrize("part, was, now", [
    ("docProps/core.xml", rb"(<dcterms:created[^>]*>)[^<]*", rb"\1yesterday"),
    ("xl/styles.xml", rb"<fill>.*?</fill>", rb"<fill></fill>"),
])
def test_a_workbook_one_reader_refuses_is_read_by_the_other(tmp_path, part, was, now):
    """Programs that export workbooks write styles and dates of their own that stop openpyxl reading any of it."""
    book = openpyxl.Workbook()
    for r in (["Region", "Score"], ["North", 1], ["South", 2]):
        book.active.append(r)
    book.save(tmp_path / "good.xlsx")
    with zipfile.ZipFile(tmp_path / "good.xlsx") as good, zipfile.ZipFile(tmp_path / "bad.xlsx", "w") as bad:
        for name in good.namelist():
            bad.writestr(name, re.sub(was, now, good.read(name), flags=re.S) if name == part else good.read(name))
    with pytest.raises(Exception):
        openpyxl.load_workbook(tmp_path / "bad.xlsx")
    assert read_upload(str(tmp_path / "bad.xlsx"), "bad.xlsx")[0]["Score"].tolist() == [1, 2]


def test_a_long_sheet_is_the_same_by_the_quick_reader(tmp_path, monkeypatch):
    book = openpyxl.Workbook()
    book.active.append(["n", "When", "Took", "Word", "Gap", "Yes"])
    for i in range(60):
        book.active.append([i / 4, dt.datetime(2025, 1, 1) + dt.timedelta(days=i), dt.timedelta(minutes=50 * i), f"w{i}", None if i % 3 else i, i % 2 == 0])
    book.save(tmp_path / "long.xlsx")
    slow = read_upload(str(tmp_path / "long.xlsx"), "long.xlsx")
    monkeypatch.setattr(datasets, "LONG_BOOK", 10)
    monkeypatch.setattr(layout, "MOST", 20)
    monkeypatch.setattr(datasets, "_laid_out", lambda book, how, above, df, known: (datasets._settled(df), [book.engine]))
    quick = read_upload(str(tmp_path / "long.xlsx"), "long.xlsx")
    assert quick[2]["notes"] == ["calamine"]
    pd.testing.assert_frame_equal(quick[0], slow[0])


@pytest.mark.parametrize("kind", ["xlsx", "ods", "long"])
def test_codes_typed_as_text_in_a_sheet_keep_their_noughts(tmp_path, monkeypatch, kind):
    """A phone number typed as text lost its first figure: pandas makes a number of any cell of text it can."""
    df = pd.DataFrame({"phone": ["07700900123", "0208555123", None, "NA", "447700900456"], "id": ["000123", "000124", "014555", "200001", "200002"], "age": ["34", "41", "09", "57", "62"], "score": [1.5, 2, 3, 4, 5], "case": ["0001", "0002", "0003", "0004", "0060"], "place": ["1001", "1002", "1003", "1004", "1005"]})
    path = tmp_path / f"f.{'ods' if kind == 'ods' else 'xlsx'}"
    if kind == "ods":
        from test_readers import cell, ods, row
        ods(path, {"S": [row(*(cell(c) for c in df)), *(row(*(cell("" if v is None else v, "float" if isinstance(v, (int, float)) else "string") for v in r)) for r in df.itertuples(index=False))]})
    else:
        df.to_excel(path, index=False)
    if kind == "long":
        monkeypatch.setattr("tally_engine.datasets.LONG_BOOK", 1)
        monkeypatch.setattr(layout, "MOST", 2)
    out, _, details = read_upload(str(path), path.name)
    assert out["phone"].dropna().tolist() == ["07700900123", "0208555123", "447700900456"] and out["id"].tolist() == df["id"].tolist() and out["case"].tolist() == df["case"].tolist()
    assert out["age"].tolist() == [34, 41, 9, 57, 62] and out["place"].tolist() == [1001, 1002, 1003, 1004, 1005]
    assert details["notes"] == ["“phone”, “id” and “case” hold codes that start with 0, such as 07700900123, so they were kept as text and no 0 was lost."]


# ---------------------------------------------------------------- headings among the rows

BUDGET = [["Item", "Budget", "Spent"], ["Staff"], ["Wages", 900, 850], ["Training", 60, 75], ["Premises"], ["Rent", 400, 400], ["Heating", 90, 130], ["Repairs", 50, 20], ["Travel"], ["Trains", 80, 60], ["Fuel", 40, 45]]


def test_headings_among_the_rows_become_a_variable(study):
    s = study(pd.DataFrame([[*r, *[None] * (3 - len(r))] for r in BUDGET[1:]], columns=BUDGET[0]))
    found = {f["id"]: f for f in quality.check(s.meta, s.files.read_frame(s.meta))["findings"]}
    assert found["sections"]["cases"] == 3 and "“Staff” and “Premises”" in found["sections"]["detail"] and "numbers_as_text" not in found
    fix = found["sections"]["fix"]
    done = transforms.apply(s.files, s.meta["id"], fix["op"], fix["args"])
    df = s.files.read_frame(done["meta"])
    assert list(df.columns) == ["Section", "Item", "Budget", "Spent"] and df["Section"].tolist() == ["Staff"] * 2 + ["Premises"] * 3 + ["Travel"] * 2
    assert df["Item"].tolist() == ["Wages", "Training", "Rent", "Heating", "Repairs", "Trains", "Fuel"] and df["Spent"].notna().all()
    assert done["say"] == "3 headings taken out of the cases and put in Section, a new variable."
    assert "sections" not in {f["id"] for f in quality.check(done["meta"], df)["findings"]}
    with pytest.raises(Problem, match="No row of Item"):
        transforms.apply(s.files, s.meta["id"], "section_names", {"var": "Item"})


@pytest.mark.parametrize("rows", [
    [["Ann", 3, 4], ["Bob", None, None], ["Cat", 3, 1], ["Dan", None, None], ["Eve", 4, 4], ["Flo", 3, 3], ["Gus", 1, 2], ["Hal", 1, 2]],                   # two who sent nothing back
    [["Ann", None, None], ["Bob", None, None], ["Cat", 3, 1], ["Dan", 3, 3], ["Eve", 4, 4], ["Flo", 3, 3], ["Gus", 1, 2], ["Hal", 1, 2]],
    [["Ann", None, None], ["Bob", 3, None], ["Cat", None, None], ["Dan", 3, 3], ["Eve", None, None], ["Flo", 3, 3], ["Gus", None, None], ["Hal", 1, 2]],
    [["Item", None, None], ["Bob", 3, 3], ["Cat", 3, 1], ["Item", None, None], ["Eve", 1, 2], ["Flo", 3, 3], ["Gus", 2, 2], ["Hal", 1, 2]],
])
def test_people_who_said_nothing_are_no_headings(study, rows):
    s = study(pd.DataFrame(rows, columns=["who", "a", "b"]))
    assert "sections" not in {f["id"] for f in quality.check(s.meta, s.files.read_frame(s.meta))["findings"]}


def test_a_remark_written_across_the_foot_is_no_case():
    rows = [["Ann", "actor", 69, 1.5], ["Bo", "singer", 60, 2.5], ["Cy", "actor", 71, 3.5], ["Di", "poet", 64, 4.5]]
    foot = [["Some", None, None, None], [None, "like to write", None, None], [None, None, "at the", "bottom,"], [None, None, None, "too!"]]
    totals, under, said = layout.not_cases(rows + foot)
    assert (totals, under, said) == ([], [4, 5, 6, 7], ["Some like to write at the bottom, too!"])
    assert layout.not_cases(rows + [["Dan", None, "absent", None]])[1] == [], "a case"
    assert layout.not_cases(rows + [["Dan", None, None, None]])[1] == [], "somebody who said nothing"


def test_the_base_of_a_table_of_percentages_is_no_case():
    rows = [["Bus", "45%", "43%"], ["Train", "30%", "33%"], ["Car", "70%", "69%"]]
    base = ["Base", "1020", "1,011"]
    for given, said in (([*rows, base], "Row 5 says how many people the percentages are of (1,020, 1,011)"), ([["Unweighted base", "1020", "1011"], ["Weighted base", "998", "1003"], *rows], "Rows 2 and 3 say how many")):
        gone, notes, _ = layout.left_out(["Uses", "2023", "2024"], given, 2)
        assert notes[0].startswith(said) and len(given) - len(gone) == 3
    assert layout.bases([["Bus", 45, 43], ["Train", 30, 33], ["Base", 1020, 1011]]) == [2]
    assert layout.bases([["Bus", 450, 430], ["Train", 300, 330], ["Base", 1020, 1011]]) == [], "counts beside their base"
    assert layout.bases([["Lead", 45, 43], ["Treble", 30, 33], ["Bass", 1020, 1011]]) == []


def test_tables_with_the_same_headings_and_titles_of_their_own_are_opened_together(opened):
    towns = ["Leeds", "York", "Hull", "Bath", "Derby"]
    part = lambda title, up: [[title, None, None], ["Town", "Sales", "Staff"], *[[t, 50 + up + i * 7, 3 + i] for i, t in enumerate(towns)], ["Total", sum(50 + up + i * 7 for i in range(5)), 25], [None] * 3]
    got, notes = opened([*part("Table 1: Sales 2023", 0), *part("Table 2: Sales 2024", 9), *part("Table 3: Sales 2025", 20)[:-1]])
    assert list(got.columns) == ["Town", "Sales", "Staff", "Table"] and len(got) == 15 and got["Sales"].tolist()[:6] == [50, 57, 64, 71, 78, 59]
    assert got["Table"].tolist() == ["Table 1: Sales 2023"] * 5 + ["Table 2: Sales 2024"] * 5 + ["Table 3: Sales 2025"] * 5
    assert any("3 tables with the same headings" in n for n in notes)


def test_the_first_of_two_such_tables_may_have_no_title(opened):
    rows = [["Town", "Sales"], *[[t, i] for i, t in enumerate("ABCDE")], [None] * 2, ["Last year", None], ["Town", "Sales"], *[[t, i + 9] for i, t in enumerate("ABCDE")]]
    got, _ = opened(rows)
    assert got["Table"].tolist() == ["First table"] * 5 + ["Last year"] * 5


def test_a_note_under_a_table_of_two_columns(opened):
    rows = [["Town", "Rate"], *[[t, i + 0.5] for i, t in enumerate(["Leeds", "York", "Hull", "Bath", "Derby", "Key West"])]]
    want, _ = opened(rows)
    got, notes = opened([*rows, [None] * 2, ["Source: ONS", None], ["[c] = confidential", None]])
    assert got.equals(want) and "2 lines under the table" in notes[-1]
    assert len(opened([*rows, ["Key Largo", None]])[0]) == 7, "a town with no rate"
    assert len(opened([*rows, [None] * 2, ["Key Largo", None]])[0].dropna(how="all")) == 7


@pytest.mark.parametrize("foot, words", [([["Total members", 14, None]], "Total members 14"), ([[None] * 3, ["Total members", 14, None]], "Total members 14"), ([["Count: 14", None, None]], "Count: 14")])
def test_how_many_there_are_said_at_the_foot_is_no_case(foot, words):
    rows = [[f"M {i}", f"Town {i % 5}", 30 + i] for i in range(14)]
    totals, under, said = layout.not_cases(rows + foot)
    assert (totals, under, said) == ([], list(range(14, 14 + len(foot))), [words])
    assert layout.not_cases(rows + [["Total members", 15, None]])[1] == [], "it is not how many there are"
    assert layout.not_cases(rows + [["Number Six", 14, 40]])[1] == [], "somebody"


def test_what_percentage_of_the_whole_each_total_is_is_no_case(opened):
    rows = [["Contact", "Current", "Older", "Total"], ["Acme", 100, 0, 100], ["Bell", 50, 50, 100], ["Cole", 0, 200, 200], ["Dent", 150, 50, 200], ["Total", 300, 300, 600]]
    got, notes = opened([*rows, ["Percentage of total", "50.00%", "50.00%", "100.00%"]])
    assert list(got["Contact"]) == ["Acme", "Bell", "Cole", "Dent"] and got["Total"].sum() == 600
    assert layout.not_cases([*rows[1:], ["Percentage of total", 0.5, 0.5, 1]])[0] == [4, 5], "a share of one"
    assert layout.not_cases([*rows[1:], ["Percentage of total", 20, 30, 50]])[0] != [4, 5], "not those totals' shares"
    assert layout.not_cases([*rows[1:], ["Percy", 50, 50, 100]])[0] != [4, 5], "somebody"


def test_a_workbook_saved_by_excel_with_a_gap_an_error_and_notes(tmp_path):
    """#509: the empty row over the total was a case, #DIV/0! was a gap nobody was told of, and so was the other sheet."""
    book = openpyxl.Workbook()
    data = book.active
    data.title = "Data"
    for row in (["Clinic takings, 2026"], [], ["Day", "Site", "Takings", "Rate"], *([i + 1, "North" if i % 3 else "South", 400 + i * 1.5, 0.25] for i in range(40)), [], ["Total", None, sum(400 + i * 1.5 for i in range(40)), None]):
        data.append(row)
    for row in (7, 11):
        data.cell(row, 4).value = "#DIV/0!"
        data.cell(row, 4).data_type = "e"
    notes = book.create_sheet("Notes")
    notes["A1"], notes["A2"] = "Takings are net of refunds.", "Site codes changed in March 2026."
    book.save(tmp_path / "takings.xlsx")
    df, _, details = read_upload(str(tmp_path / "takings.xlsx"), "takings.xlsx")          # and there is nothing to choose
    said = " ".join(details["notes"])
    assert len(df) == 40 and df["Rate"].isna().sum() == 2
    assert "2 cells hold an error from the spreadsheet (#DIV/0!), so they are empty here." in said
    assert "This is the sheet “Data”. The workbook also has “Notes”, with no table of data in it." in said


def test_a_sheet_of_names_beside_a_table_is_still_offered(tmp_path):
    book = openpyxl.Workbook()
    for row in (["Site", "Takings"], ["North", 4], ["South", 5], ["East", 7]):
        book.active.append(row)
    names = book.create_sheet("Sites")
    for name in ("Site", "North", "South", "East"):
        names.append([name])
    book.save(tmp_path / "two.xlsx")
    with pytest.raises(Problem, match="more than one table"):
        read_upload(str(tmp_path / "two.xlsx"), "two.xlsx")
