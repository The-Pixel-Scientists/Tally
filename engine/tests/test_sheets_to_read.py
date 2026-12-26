"""Sheets set out to be read: titles, headings in two rows, and months that are dates to Excel."""
import datetime as dt

import openpyxl
import pytest

from tally_engine.datasets import read_upload


@pytest.fixture()
def read(tmp_path):
    def one(rows):
        book = openpyxl.Workbook()
        for r in rows:
            book.active.append(r)
        book.save(path := tmp_path / "sheet.xlsx")
        df, known, details = read_upload(str(path), "sheet.xlsx")
        return df, known, " ".join(details["notes"])
    return one


def test_two_rows_of_headings_under_a_title(read):
    df, known, notes = read([["Annual staff survey"], ["Team", 2024, None, None, 2025, None, None], [None, "n", "Agree %", "Disagree %"] + ["n", "Agree %", "Disagree %"]] + [[f"Team {c}", 10 + i, 0.5, 0.25, 12 + i, 0.75, 0.125] for i, c in enumerate("ABCDEF")])
    assert len(df) == 6 and known[df.columns[1]]["label"] == "2024: n" and known[df.columns[6]]["label"] == "2025: Disagree %"
    assert "The headings are in row 2" in notes and "two rows of headings" in notes and all(df.iloc[:, j].dtype.kind in "if" for j in range(1, 7))


@pytest.mark.parametrize("title", [[], [["Budget 2025"]]])
def test_months_that_are_dates_to_excel(read, title):
    df, _, _ = read([*title, ["Item", *(dt.date(2025, m, 1) for m in (1, 2, 3))]] + [[x, 1.5, 2.5, 3.5] for x in ("Rent", "Food", "Fuel", "Fun")])
    assert list(df.columns) == ["Item", "Jan 2025", "Feb 2025", "Mar 2025"] and len(df) == 4


def test_days_that_are_dates_to_excel(read):
    df, _, _ = read([["Name", *(dt.date(2025, 1, d) for d in (6, 13, 20))]] + [[x, 1, 2, 3] for x in ("Ann", "Bo", "Cy", "Di")])
    assert list(df.columns) == ["Name", "2025-01-06", "2025-01-13", "2025-01-20"]


def test_months_over_what_was_measured_in_each(read):
    df, known, _ = read([["Site", dt.date(2025, 1, 1), None, dt.date(2025, 2, 1), None, dt.date(2025, 3, 1), None], [None, *["In", "Out"] * 3]] + [[x, 5, 4, 7, 6, 9, 8] for x in ("Hall", "Gym", "Pool", "Park")])
    assert [known[c]["label"] for c in df.columns[1:3]] == ["Jan 2025: In", "Jan 2025: Out"] and len(df) == 4
