# SPDX-License-Identifier: Apache-2.0
"""£, %, kg and the noughts in front of a code, which Excel shows and its cells do not hold."""
from __future__ import annotations

import datetime as dt
import zipfile

import numpy as np
import openpyxl
import pytest

from tally_engine import datasets, shown
from tally_engine.sheets import TOGETHER

R = np.random.default_rng(131)
N = 40
W = [int(x) for x in R.integers(1, 900, N)]


def opened(tmp_path, columns: dict, sheets=("Sheet1",), over=(), name="file.xlsx"):
    """columns: heading to (cells, format, or a format for each cell)."""
    book = openpyxl.Workbook()
    book.remove(book.active)
    for sheet in sheets:
        ws = book.create_sheet(sheet)
        for row in over:
            ws.append(row)
        held = columns[sheet] if sheet in columns else columns
        ws.append(["Case", *held])
        top = ws.max_row
        for i in range(N):
            ws.append([f"{sheet}{i}", *[cells[i] for cells, _ in held.values()]])
            for j, (_, form) in enumerate(held.values()):
                ws.cell(top + 1 + i, j + 2).number_format = form if isinstance(form, str) else form[i]
    book.save(path := tmp_path / name)
    df, known, details = datasets.read_upload(str(path), name, table=TOGETHER if len(sheets) > 1 else None)
    return df, {c: (known.get(c) or {}).get("label") or c for c in df.columns}, " ".join(details["notes"])


@pytest.mark.parametrize("code, says", [
    ('"£"#,##0.00', ("unit", "£")), ("[$£-809]#,##0.00;[Red]-[$£-809]#,##0.00", ("unit", "£")), ('#,##0.00\\ "€"', ("unit", "€")), ("[$€-2]\\ #,##0", ("unit", "€")), ("$#,##0", ("unit", "$")),
    ("[$SEK] #,##0", ("unit", "SEK")), ("[$USD] #,##0.00", ("unit", "$")), ('#,##0\\ "kr"', ("unit", "kr")), ('_-"£"* #,##0.00_-;\\-"£"* #,##0.00_-;_-"£"* "-"??_-;_-@_-', ("unit", "£")),
    ('0.0" kg"', ("unit", "kg")), ('General" mins"', ("unit", "mins")), ('0"°C"', ("unit", "°C")), ('0.0"%"', ("unit", "%")), ("0.0%", ("share", "%")), ("0%;[Red]-0%", ("share", "%")), ("00000", ("code", 5)),
    ("General", None), ("0.00", None), ("#,##0", None), ("0.00E+00", None), ("dd/mm/yyyy", None), ("[h]:mm", None), ("@", None), ("# ?/?", None), ('"Q"0', None), ('0" (e)"', None), ("000-00-0000", None), ("[$-409]d-mmm-yy", None), ("#,##0,", None),
])
def test_what_a_format_shows(code, says):
    assert shown.what_it_shows(code) == says


def test_units_go_in_the_heading_and_shares_are_out_of_100(tmp_path):
    share = [round(float(x), 3) for x in R.uniform(0, 1, N)]
    df, labels, notes = opened(tmp_path, {"Price": ([w / 4 for w in W], '"£"#,##0.00'), "Weight (kg)": (W, '0" kg"'), "Attended": (share, "0.0%"), "Points": (W, "0")})
    assert labels == {"Case": "Case", "Price": "Price (£)", "Weight (kg)": "Weight (kg)", "Attended": "Attended (%)", "Points": "Points"}
    assert df["Price"].tolist() == [w / 4 for w in W] and np.allclose(df["Attended"], np.array(share) * 100, atol=1e-9)
    assert "“Attended” is a percentage, and read as the workbook shows it: 25% is 25 and not 0.25." in notes


def test_a_share_is_left_where_some_cells_show_none(tmp_path):
    share = [w / 1000 for w in W]
    df, labels, _ = opened(tmp_path, {"Attended": (share, ["0.0%"] * (N - 1) + ["0.0"])})
    assert labels["Attended"] == "Attended" and df["Attended"].tolist() == share


def test_two_currencies_in_a_column_are_told(tmp_path):
    df, labels, notes = opened(tmp_path, {"Price": (W, ['"£"0', '"€"0'] * (N // 2))})
    assert labels["Price"] == "Price" and "holds amounts in £ and €" in notes and df["Price"].tolist() == W


@pytest.mark.parametrize("heading, form, kept", [("Student", "00000", True), ("Site", "000", True), ("Site code", "000", True), ("Minutes", "00", False), ("Date", "000000", False)])
def test_a_code_keeps_the_noughts_it_shows(tmp_path, heading, form, kept):
    df, _, notes = opened(tmp_path, {heading: (W, form)})
    assert df[heading].tolist() == ([f"{w:0{len(form)}d}" for w in W] if kept else W) and (heading in notes) is kept


def test_under_a_title_and_beside_dates_and_blanks(tmp_path):
    days = [dt.datetime(2025, 1, 1) + dt.timedelta(days=w) for w in W]
    cells = [None if i % 7 == 0 else w / 1000 for i, w in enumerate(W)]
    df, labels, notes = opened(tmp_path, {"Seen": (days, "dd/mm/yyyy"), "Gone": (["yes", "no"] * (N // 2), "General"), "Rate": (cells, "0.0%")}, over=(["Attendance, spring term"], []))
    assert labels["Rate"] == "Rate (%)" and df["Rate"].isna().sum() == sum(c is None for c in cells) and df["Rate"].max() == pytest.approx(max(c for c in cells if c) * 100)


def test_sheets_put_together_agree_on_what_a_share_is(tmp_path):
    share = [w / 1000 for w in W]
    both = {"January": {"Attended": (share, "0.0%")}, "February": {"Attended": (share, "0.0%")}}
    df, labels, _ = opened(tmp_path, both, ("January", "February"), name="both.xlsx")
    assert labels["Attended"] == "Attended (%)" and np.allclose(df["Attended"], np.array(share * 2) * 100)
    both["February"] = {"Attended": (share, "0.000")}
    df, labels, _ = opened(tmp_path, both, ("January", "February"), name="one.xlsx")
    assert len(df) == 2 * N and labels["Attended"] == "Attended" and np.allclose(df["Attended"], share * 2)


def test_sections_typed_as_text_in_a_sheet_stay_apart(tmp_path):
    said = [f"3.{1 + i % 12}" for i in range(N)]
    df, _, _ = opened(tmp_path, {"Section": (said, "@"), "Score": ([f"{w / 10}" for w in W], "@")})
    assert df["Section"].tolist() == said and df["Score"].tolist() == [w / 10 for w in W]


def test_an_opendocument_sheet_says_it_in_the_cell(tmp_path):
    ns = " ".join(f'xmlns:{p}="urn:oasis:names:tc:opendocument:xmlns:{u}:1.0"' for p, u in (("office", "office"), ("table", "table"), ("text", "text")))
    cell = lambda kind, value, text: f'<table:table-cell office:value-type="{kind}" office:value="{value}"><text:p>{text}</text:p></table:table-cell>'
    word = lambda text: f'<table:table-cell office:value-type="string"><text:p>{text}</text:p></table:table-cell>'
    rows = [[word(w) for w in ("Case", "Price", "Attended", "Student", "Weight", "Score")]]
    rows += [[word(f"c{i}"), cell("currency", w / 4, f"\u00a3{w / 4:,.2f}"), cell("percentage", w / 1000, f"{w / 10:.1f}%"), cell("float", w, f"{w:05d}"), cell("float", w, f"{w} kg"), cell("float", w, w)] for i, w in enumerate(W)]
    body = "".join(f"<table:table-row>{''.join(r)}</table:table-row>" for r in rows)
    with zipfile.ZipFile(path := tmp_path / "a.ods", "w") as z:
        z.writestr("mimetype", "application/vnd.oasis.opendocument.spreadsheet")
        z.writestr("META-INF/manifest.xml", '<?xml version="1.0"?><manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0"/>')
        z.writestr("content.xml", f'<office:document-content {ns}><office:body><office:spreadsheet><table:table table:name="S">{body}</table:table></office:spreadsheet></office:body></office:document-content>')
    df, known, details = datasets.read_upload(str(path), "a.ods")
    assert {c: v["label"] for c, v in known.items()} == {"Price": "Price (£)", "Attended": "Attended (%)", "Weight": "Weight (kg)"}
    assert df["Student"].tolist() == [f"{w:05d}" for w in W] and df["Score"].tolist() == W and np.allclose(df["Attended"], np.array(W) / 10)
    assert "as the workbook shows it" in " ".join(details["notes"])


def test_headings_that_are_dates_and_a_total_are_no_cells_of_the_column(tmp_path):
    book = openpyxl.Workbook()
    ws = book.active
    ws.append(["Shop", *[dt.datetime(2025, m, 1) for m in range(1, 7)]])
    for i in range(6):
        ws.append([f"S{i}", *[round(0.1 * m + i / 100, 3) for m in range(1, 7)]])
    ws.append(["Total", *["=SUM(B2:B7)"] * 6])
    for row in ws.iter_rows(min_row=2, max_row=7, min_col=2):
        for c in row:
            c.number_format = "0.0%"
    for c in ws[1][1:]:
        c.number_format = "mmm yy"
    book.save(path := tmp_path / "a.xlsx")
    df, known, _ = datasets.read_upload(str(path), "a.xlsx")
    assert df["Jan 2025"].tolist()[:6] == [10, 11, 12, 13, 14, 15] and known["Jan 2025"]["label"] == "Jan 2025 (%)"
