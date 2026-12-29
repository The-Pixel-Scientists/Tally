"""What a report's downloads look like to the person who opens them: found by
hand in Word and Excel on Windows, and in the PDF (issues #388, #394, #395)."""

from __future__ import annotations

import io
import zipfile

import numpy as np
import pandas as pd
import pytest
from docx import Document
from docx.enum.section import WD_ORIENT
from docx.oxml.ns import qn
from openpyxl import load_workbook
from PIL import Image
from pptx import Presentation

from tally_engine import export

ANSWERS = ["Strongly disagree", "Disagree", "Neither", "Agree", "Strongly agree"]
META = {"name": "Neighbours"}
THEME = {"name": "Neighbours", "light": {"ink": "#14213d", "muted": "#4a5568", "grid": "#e2e8f0", "paper": "#ffffff", "accent": "#0b5d1e"}, "type": {"body": "Georgia", "headings": "Trebuchet MS"}}


def answers(n=400) -> pd.DataFrame:
    rng = np.random.default_rng(4)
    region = rng.choice(["Northern Ireland", "South West", "Wales"], n)
    d = pd.DataFrame({f"q{i}": rng.integers(1, 6, n) for i in range(1, 7)})
    return d.assign(region=region, works=np.where(rng.random(n) < np.where(region == "Wales", 0.85, 0.4), "Employed", "Unemployed"))


@pytest.fixture()
def results(study) -> dict:
    labels = {str(i): {"label": f"The staff at the centre help me, part {i}", "labels": {str(k): w for k, w in enumerate(ANSWERS, 1)}, "measure": "ordinal"} for i in range(1, 7)}
    s = study(answers(), known={f"q{i}": labels[str(i)] for i in range(1, 7)})
    out = {"grid": s.run("question_grid", vars=[f"q{i}" for i in range(1, 7)], by=["region"]), "crosstab": s.run("crosstabs", rows=["works"], cols=["region"])}
    return {k: {**v.result, "id": k} for k, v in out.items()}


def chart_at(result: dict) -> tuple[str, dict]:
    i, block = next((i, b) for i, b in enumerate(result["blocks"]) if b["type"] == "chart")
    return f"{result['id']}/{i}", block


def picture(across: int, down: int) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (across, down), (90, 120, 160)).save(out, "PNG")
    return out.getvalue()


def word(items, images=None, charts=None, theme=None):
    return Document(io.BytesIO(export.to_docx(items, META, images or {}, charts or {}, theme=theme)))


# ---------------------------------------------------------------- order, and the same figures once

def test_what_was_found_comes_before_the_first_table_and_charts_keep_their_numbers(results):
    grid = results["grid"]
    kinds = [b["type"] for b in grid["blocks"] if not b.get("plain")]
    assert kinds.index("table") < kinds.index("sentence"), "the engine writes this one's table first"
    order = export.in_reading_order(grid)
    assert order[0][1]["type"] == "sentence" and sorted(i for i, _ in order) == [i for i, b in enumerate(grid["blocks"]) if not b.get("plain")]
    assert all(grid["blocks"][i] is b for i, b in order), "each keeps the number its picture goes by"
    parts = {"blocks": [{"type": t, "text": n} for n, t in enumerate(["heading", "table", "sentence", "sentence", "heading", "sentence", "table", "sentence", "heading", "chart", "notice", "sentence"])]}
    assert [i for i, _ in export.in_reading_order(parts)] == [0, 2, 1, 3, 4, 5, 6, 7, 8, 11, 9, 10], "under each heading, and only the first"
    key, _ = chart_at(grid)
    blocks = export.to_blocks([grid], META, {}, {key: {"light": "<svg/>"}})["blocks"]
    assert next(b for b in blocks if b["kind"] == "chart")["svg"] == "<svg/>"
    assert [b["kind"] for b in blocks if b["kind"] in ("paragraph", "table")][0] == "paragraph"
    body = [p.text for p in word([grid]).paragraphs]
    assert next(t for t in body if t.startswith("Of the 6 questions")) in body[:5]


def test_the_numbers_behind_a_chart_are_not_printed_twice(results):
    tab = results["crosstab"]
    key, _ = chart_at(tab)
    table = next(b for b in tab["blocks"] if b["type"] == "table")
    # as the page sends it: a row for each answer and region, percentages to one place
    long = [["Employed", c["label"], export.cell_text(next(r for r in table["rows"] if "%" in str(r.get("stat", r))), c)] for c in table["columns"][2:-1]]
    data = {"caption": "Data", "columns": ["works", "region", "Share"], "rows": long, "note": ""}
    assert export.told_in(data, tab) == table["title"]
    whole = {**data, "rows": [[a, b, f"{float(c[:-1]):.0f}%"] for a, b, c in long]}
    assert export.told_in(whole, tab) == table["title"], "to fewer places it is still the same figure"
    other = {**data, "rows": [*long[:-1], ["Employed", "Wales", "12.3%"]]}
    assert export.told_in(other, tab) is None, "one figure that is nowhere else, and it is all printed"
    assert export.told_in({**data, "rows": [["Employed", "Mars", long[0][2]]]}, tab) is None
    said = {key: {"description": "Bars.", "table": data}}
    where = f"The numbers behind this chart are in the table “{table['title']}”."
    blocks = export.to_blocks([tab], META, said)["blocks"]
    assert any(b.get("text") == where for b in blocks) and not any(b.get("caption") == "Data" for b in blocks)
    assert where in [p.text for p in word([tab], charts=said).paragraphs]
    assert any(b.get("caption") == "Data" for b in export.to_blocks([tab], META, {key: {"description": "Bars.", "table": other}})["blocks"])
    book = load_workbook(io.BytesIO(export.to_xlsx([tab], META, said)))
    assert "Data" in [c.value for row in book.worksheets[0].iter_rows() for c in row], "Excel keeps them, to make a chart from"


def test_the_question_over_a_crosstabs_columns_is_in_every_download(results):
    tab = results["crosstab"]
    made = word([tab], theme=THEME).tables[0]
    assert made.rows[0].cells[-1].text == made.rows[0].cells[2].text == "region" and made.rows[1].cells[0].text == "works"
    assert [r._tr.trPr.find(qn("w:tblHeader")) is not None for r in made.rows[:3]] == [True, True, False], "both rows are headings, and are repeated on each page"
    table = next(b for b in export.to_blocks([tab], META, {})["blocks"] if b["kind"] == "table")
    assert table["over"] == [{"text": "region", "from": 2, "to": 6}]
    page = export.to_html([tab], META, {})
    assert '<tr class="over"><td colspan="2"></td><th scope="colgroup" colspan="4">region</th></tr>' in page
    sheet = load_workbook(io.BytesIO(export.to_xlsx([tab], META))).worksheets[0]
    at = next(c for row in sheet.iter_rows() for c in row if c.value == "region")
    assert str(next(iter(sheet.merged_cells.ranges))) == f"C{at.row}:F{at.row}" and sheet.cell(at.row + 1, 1).value == "works"
    for theme in (None, THEME):
        deck = Presentation(io.BytesIO(export.to_pptx([tab], META, {}, {}, theme=theme)))
        grid = next(shape.table for slide in deck.slides for shape in slide.shapes if shape.has_table)
        assert grid.cell(0, 2).text == "region" and grid.cell(0, 2).span_width == 4 and grid.cell(1, 0).text == "works"


# ---------------------------------------------------------------- Word

def test_no_word_of_a_word_table_is_cut_in_two(results):
    """Georgia in bold is wider than the average letter allowed for, and a
    table too wide for the page had every column squeezed alike."""
    grid = results["grid"]
    places = {"type": "table", "title": "Where", "columns": [{"key": "q", "label": "Question", "format": "text"}, *({"key": f"c{i}", "label": f"Constituency {i}", "format": "pct"} for i in range(9))],
              "rows": [{"q": "Parking", **{f"c{i}": 20.9 for i in range(9)}}], "footnotes": ["Of the cases with an answer."]}
    wide = {**grid, "blocks": [grid["blocks"][1], places, *grid["blocks"]]}
    made = word([results["crosstab"], wide], theme=THEME)
    turned = [s.orientation == WD_ORIENT.LANDSCAPE for s in made.sections]
    assert turned == [False, True, False], "the wide table has a page on its side, and what follows an upright one"
    assert made.sections[1].page_width > made.sections[1].page_height and made.sections[2].page_width < made.sections[2].page_height
    assert all(p.text.strip() or p._p.xpath(".//pic:pic") for p in made.paragraphs), "and no empty paragraph marks the turn"
    assert not any(s.orientation == WD_ORIENT.LANDSCAPE for s in word([grid]).sections), "the question grid fits upright"
    for face, doc in (("Georgia", word([grid], theme=THEME)), ("Georgia", made), ("Calibri", word([grid]))):
        for table in doc.tables:
            size = next(r.font.size.pt for c in table.rows[-1].cells for p in c.paragraphs for r in p.runs)
            widths = [w.w / 12700 for w in table._tbl.tblGrid.gridCol_lst]
            for row in table.rows[1:]:
                for width, cell in zip(widths, row.cells):
                    longest = max((export.word_width(w, face) for w in cell.text.split()), default=0)
                    assert width + 0.1 >= longest * size + export.CELL_MARGINS or len(set(row.cells)) < len(widths), cell.text
    # As measured in DejaVu Serif Bold and Carlito Bold (Calibri's widths), in thousandths of the type's size.
    wide = {"Strongly": (4765, 3430), "Parameters": (6430, 4723), "100.0%": (4081, 3023), "Entropy": (4425, 3247), "Log-likelihood": (8093, 5812), "Measure": (4844, 3654)}
    assert all(export.word_width(w, "Georgia") * 1000 >= a and export.word_width(w) * 1000 >= b for w, (a, b) in wide.items())


def test_a_tall_chart_leaves_room_for_its_heading_and_its_description(results):
    tab = results["crosstab"]
    key, _ = chart_at(tab)
    said = {key: {"description": "A grid of thirty rows.", "table": None}}
    made = word([tab], {key: picture(1440, 2400)}, said)
    shape = made.inline_shapes[0]
    assert shape.height.cm <= export.CHART_HIGH + 0.01 and abs(shape.height / shape.width - 2400 / 1440) < 0.01
    at = next(i for i, p in enumerate(made.paragraphs) if p._p.xpath(".//pic:pic"))
    assert made.paragraphs[at].paragraph_format.keep_with_next and made.paragraphs[at + 1].text == "A grid of thirty rows."
    assert made.paragraphs[at - 1].paragraph_format.keep_with_next
    assert word([tab], {key: picture(1440, 760)}, said).inline_shapes[0].width.cm == pytest.approx(15, abs=0.01), "an ordinary one is as it was"
    assert (round(made.sections[0].page_width.cm, 1), round(made.sections[0].page_height.cm, 1)) == (21.0, 29.7)


def test_a_wide_first_result_shares_its_page_with_the_title(results):
    """Page 1 held only the title and "2 results, made with Tally." (#509)."""
    wide = {"id": "w", "title": "Places", "blocks": [{"type": "notice", "level": "warn", "text": "Few cases."}, {"type": "table", "title": "Where", "rows": [{"q": "Parking", **{f"c{i}": 20.9 for i in range(16)}}],
            "columns": [{"key": "q", "label": "Question", "format": "text"}, *({"key": f"c{i}", "label": f"Constituency {i}", "format": "pct"} for i in range(16))]}]}
    mine = [{"kind": "heading", "id": "h", "text": "By place"}, {"kind": "note", "id": "n", "text": "As it stood in May."}]
    for items, turned in (([wide], [True]), ([wide, results["crosstab"]], [True, False]), ([*mine, wide], [True]), ([results["crosstab"], *mine, wide], [False, True]), ([*mine, results["crosstab"]], [False])):
        made = word(items)
        assert [s.orientation == WD_ORIENT.LANDSCAPE for s in made.sections] == turned
        assert all((s.page_width > s.page_height) == on for s, on in zip(made.sections, turned))


def test_a_themes_logo_does_not_touch_the_first_line(results):
    page = word([results["crosstab"]], theme={**THEME, "logo": {"png": picture(300, 100), "alt": "The centre"}}).sections[0]
    assert page.top_margin.cm - page.header_distance.cm >= 1.2 + 0.5
    assert word([results["crosstab"]], theme=THEME).sections[0].top_margin.cm == pytest.approx(2, abs=0.01)


def many_questions(each: int, questions: int) -> dict:
    rows = [{"q": f"Question {q}" if a == 0 else "", "a": f"Answer {a}", "n": a} for q in range(questions) for a in range(each)]
    return {"id": "m", "title": "Answers", "blocks": [{"type": "table", "title": "Answers", "rows": rows, "columns": [
        {"key": "q", "label": "Question", "format": "text"}, {"key": "a", "label": "Answer", "format": "text"}, {"key": "n", "label": "Count", "format": "int"}]}]}


def test_the_rows_of_one_question_stay_on_one_page(results):
    """A table that ran on in the middle of a question did not say on the new page which it was (#509)."""
    table = word([many_questions(5, 8)]).tables[0]
    keeps = [all(p.paragraph_format.keep_with_next for p in row.cells[0].paragraphs) for row in table.rows]
    assert keeps[1:] == [True, True, True, True, False] * 8 and keeps[0]
    assert export.rows_together([["Total", "1"], ["a", "2"], ["", "3"], ["b", "4"]]) == [(1, 3)]
    assert export.rows_together([["Q1", "", ""], ["x", "1", "2"], ["y", "1", "2"], ["Q2", "", ""], ["x", "1", "2"]], [0, 3]) == [(0, 3), (3, 5)]


def test_a_slide_that_starts_within_a_question_says_which(results):
    deck = Presentation(io.BytesIO(export.to_pptx([many_questions(16, 2)], META, {}, {})))
    grids = [s.table for slide in deck.slides for s in slide.shapes if s.has_table]
    assert [grids[0].cell(1, 0).text, grids[1].cell(1, 0).text] == ["Question 0", "Question 0 (continued)"]


def test_a_chart_sent_in_parts_has_a_slide_for_each(results):
    """Thirty rows of a heat map on one slide could not be read (#509)."""
    tab = results["crosstab"]
    key, block = chart_at(tab)
    said = {key: {"description": "A grid of thirty rows.", "table": None}}

    def slides(parts: int):
        deck = Presentation(io.BytesIO(export.to_pptx([tab], META, {key: picture(720, 480), **{f"{key}#{n}": picture(720, 480) for n in range(2, parts + 1)}}, said)))
        return [s for s in deck.slides if any(x.name == "Chart" for x in s.shapes)]
    three = slides(3)
    assert [s.shapes.title.text.endswith("(continued)") for s in three] == [False, True, True]
    assert "thirty rows" in three[0].notes_slide.notes_text_frame.text
    many = slides(9)
    assert len(many) == export.SLIDE_CHART_SLIDES and any("The first 4 of 9 parts of this chart" in x.text_frame.text for x in many[-1].shapes if x.has_text_frame)


def test_word_takes_the_themes_heading_font(results):
    made = word([results["crosstab"]], theme=THEME)
    for name, font in (("Title", "Trebuchet MS"), ("Heading 1", "Trebuchet MS"), ("Heading 2", "Trebuchet MS"), ("Normal", "Georgia")):
        style = made.styles[name]
        assert style.font.name == font
        assert not [a for a in style.element.rPr.rFonts.attrib if a.lower().endswith("theme")], "Word goes by the template's own font while it is named there"


# ---------------------------------------------------------------- Excel

def test_excel_shows_the_figures_the_page_shows_and_can_add_them_up(results):
    tab = results["crosstab"]
    key, _ = chart_at(tab)
    data = {"caption": "Behind it", "columns": ["Group", "Share", "Mean", "Cases", "Code"],
            "rows": [["Wales", "35.8%", "0.06", "1,336", "007"], ["=England", "−4.25%", ".5", "2", "about 3"]], "note": ""}
    sheet = load_workbook(io.BytesIO(export.to_xlsx([tab], META, {key: {"description": "Bars.", "table": data}}))).worksheets[0]
    cells = {c.coordinate: c for row in sheet.iter_rows() for c in row if c.value is not None}
    counts = [c for c in cells.values() if isinstance(c.value, int) and c.column > 2 and c.value > 10]
    assert counts and all(c.number_format == "#,##0" for c in counts if sheet.cell(c.row, 2).value == "Count"), "38 and not 38."
    head = next(c for c in cells.values() if c.value == "df")
    df = sheet.cell(head.row + 1, head.column)
    assert df.value == 2 and df.alignment.horizontal == "right" == head.alignment.horizontal
    p = sheet.cell(head.row + 1, head.column + 1)
    assert 0 < p.value < 0.001 and p.number_format == '[<0.001]"<.001";0.000'
    at = next(c for c in cells.values() if c.value == "Behind it").row + 2
    assert [sheet.cell(at, j).value for j in range(1, 6)] == ["Wales", 35.8, 0.06, 1336, "007"]
    assert [sheet.cell(at, j).number_format for j in range(2, 5)] == ['0.0"%"', "0.00", "#,##0"]
    assert [sheet.cell(at + 1, j).value for j in range(1, 6)] == ["=England", -4.25, 0.5, 2, "about 3"] and sheet.cell(at + 1, 1).data_type == "s"
    data = {"caption": "By year", "columns": ["Year", "Cases"], "rows": [["2019", "1,336"], ["2020", "998"]], "note": ""}
    sheet = load_workbook(io.BytesIO(export.to_xlsx([tab], META, {key: {"description": "Bars.", "table": data}}))).worksheets[0]
    at = next(c for row in sheet.iter_rows() for c in row if c.value == "By year").row + 2
    assert [(sheet.cell(at, j).value, sheet.cell(at, j).number_format) for j in (1, 2)] == [(2019, "0"), (1336, "#,##0")], "a year is 2019 and not 2,019"
    half = {"id": "w", "title": "T", "blocks": [{"type": "table", "title": "T", "columns": [{"key": "a", "label": "", "format": "text"}, {"key": "n", "label": "N", "format": "n"}],
                                                "rows": [{"a": "x", "n": 38.0}, {"a": "y", "n": 38.4}, {"a": "z", "n": 12345.6}]}]}
    sheet = load_workbook(io.BytesIO(export.to_xlsx([half], META))).worksheets[0]
    assert [c.number_format for c in sheet["B"] if isinstance(c.value, (int, float))] == ["#,##0", "#,##0.0", "#,##0"]


# ---------------------------------------------------------------- made in Basic

def test_a_report_made_in_basic_reads_as_basics_page_does(study):
    d = pd.DataFrame({"g": ["A", "B", "C"] * 30, "x": np.tile(np.arange(1.0, 7.0), 15)})
    result = {**study(d).run("kruskal_wallis", vars=["x"], by=["g"]).result, "id": "k", "at": "2026-12-24T23:30:00Z"}
    everyday = next(b["text"] for b in result["blocks"] if b.get("plain"))
    formal = next(b["text"] for b in result["blocks"] if b["type"] == "sentence" and not b.get("plain"))
    for expert, made in ((True, [result]), (False, export.for_basic([result]))):
        said = [b["text"].replace("\u00a0", " ") for b in export.to_blocks(made, META, {})["blocks"] if b["kind"] == "paragraph"]
        assert (everyday not in said) == expert and formal in said
        kinds = [b["kind"] for b in export.to_blocks(made, META, {})["blocks"]]
        assert (kinds.index("table") < kinds.index("chart")) == expert
        paragraphs = [p.text.replace("\u00a0", " ") for p in word(made).paragraphs]
        assert (everyday in paragraphs) != expert
    note = {"id": "n", "kind": "note", "text": "Mine"}
    assert export.for_basic([note]) == [note]


def test_each_group_of_a_split_file_keeps_its_answer_under_its_heading_in_basic():
    blocks = [{"type": "notice"}, {"type": "heading", "text": "A"}, {"type": "table"}, {"type": "sentence"}, {"type": "chart"}, {"type": "heading", "text": "B"}, {"type": "sentence", "plain": True}, {"type": "table"}, {"type": "sentence"}, {"type": "chart"}]
    order = export.in_reading_order({"blocks": blocks, "_basic": True})
    assert [i for i, _ in order] == [0, 1, 3, 4, 2, 5, 6, 9, 7, 8] and all(blocks[i] is b for i, b in order)


def test_a_result_is_dated_by_this_computers_clock(monkeypatch):
    import time
    if not hasattr(time, "tzset"):
        pytest.skip("Windows takes its time zone from its settings")
    monkeypatch.setenv("TZ", "Europe/London")
    time.tzset()
    try:
        assert export.when_words({"at": "2026-07-01T23:30:00Z"}) == "2 July 2026, 00:30"
    finally:
        monkeypatch.undo()
        time.tzset()
    assert export.when_words({}) == "" and export.when_words({"at": "?"}) == ""


def test_a_figure_stays_with_what_it_is_of():
    assert export.unbroken("H(3) = 3.57, p < .001 = yes") == "H(3)\u00a0=\u00a03.57, p\u00a0<\u00a0.001 = yes"


def test_a_cell_made_from_a_copy_is_the_one_word_would_get():
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt

    from tally_engine.export import cells_docx

    words = ["Leeds", "", " a space before", "two\nlines", "a\ttab", "Leeds", "", "5 < 6 & é"]
    ours, theirs = (Document().add_table(rows=len(words), cols=1) for _ in range(2))
    write = cells_docx(9)
    for i, text in enumerate(words):
        write(ours.rows[i].cells[0]._tc, text, i % 2 == 0, WD_ALIGN_PARAGRAPH.RIGHT)
        cell = theirs.rows[i].cells[0]
        cell.text = text
        for par in cell.paragraphs:
            par.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            for r in par.runs:
                r.bold, r.font.size = i % 2 == 0, Pt(9)
    assert ours._tbl.xml == theirs._tbl.xml


def test_a_mean_with_its_interval_is_told_in_the_table_of_means():
    """A chart's data gives 66.37 (49.15 to 83.58) in one cell where the
    result's own table has three columns: it is not printed twice."""
    from tally_engine import export

    result = {"blocks": [{"type": "table", "title": "Pay by Department",
                          "columns": [{"key": "g", "label": "Department"}, {"key": "m", "label": "Mean"}, {"key": "lo", "label": "95% CI from"}, {"key": "hi", "label": "to"}],
                          "rows": [{"g": "Finance", "m": "66.369", "lo": "49.155", "hi": "83.583"}, {"g": "IT", "m": "62.043", "lo": "40.565", "hi": "83.522"}]}]}
    data = {"columns": ["Category", "Mean"], "rows": [["Finance", "66.37 (49.15 to 83.58)"], ["IT", "62.04 (40.56 to 83.52)"]]}
    assert export.told_in(data, result) == "Pay by Department"
    data["rows"][1][1] = "62.04 (40.56 to 99.99)"
    assert export.told_in(data, result) is None, "an interval found nowhere else is printed"


def test_several_measures_are_read_one_after_another():
    """The same orders as answerFirst.test.ts has for the page."""
    from tally_engine import export

    of_each = [{"type": "table", "about": "Reason"}, {"type": "sentence", "about": "Reason"}, {"type": "chart", "about": "Reason"},
               {"type": "table", "about": "Grade"}, {"type": "notice"}, {"type": "sentence", "about": "Grade"}, {"type": "chart", "about": "Grade"}]
    assert [i for i, _ in export.answer_first(of_each)] == [1, 2, 0, 5, 4, 6, 3]
    of_all = [{"type": "sentence", "plain": True}, {"type": "table", "about": "Pay"}, {"type": "sentence", "about": "Pay"}, {"type": "table", "about": "Age"},
              {"type": "sentence", "about": "Age"}, {"type": "chart", "about": "Pay"}, {"type": "chart"}, {"type": "table"}]
    checked = [{"type": "sentence", "plain": True}, {"type": "table"}, {"type": "chart", "check": True}, {"type": "chart"}]
    assert [i for i, _ in export.answer_first(checked)] == [0, 3, 1, 2], "a chart that checks the analysis stays after the tables"
    assert [i for i, _ in export.answer_first(of_all)] == [0, 6, 5, 1, 2, 3, 4, 7]
    answers = [{"type": "sentence", "plain": True, "about": "Pay"}, {"type": "sentence", "plain": True, "about": "Age"}, {"type": "table", "about": "Pay"},
               {"type": "chart", "about": "Pay"}, {"type": "table", "about": "Age"}, {"type": "chart", "about": "Age"}]
    assert [i for i, _ in export.answer_first(answers)] == [0, 3, 2, 1, 5, 4]
    assert [i for i, _ in export.answer_first([*answers, {"type": "chart"}])] == [0, 6, 1, 3, 2, 5, 4]
    assert [i for i, _ in export.in_reading_order({"blocks": of_each})] == [1, 0, 2, 5, 3, 4, 6], "each sentence leads its own part in Expert too"


def test_word_keeps_together_what_is_read_together():
    """A line that opens the next measure goes with its chart, a table with
    its note, and nothing says where the numbers are when they come next."""
    import io

    from docx import Document

    from tally_engine import export

    def table(of, notes=()):
        return {"type": "table", "title": of, "about": of, "columns": [{"key": "a", "label": of}, {"key": "n", "label": "Count", "format": "n"}],
                "rows": [{"a": "Yes", "n": 6}, {"a": "No", "n": 4}], "footnotes": list(notes)}

    def chart(of):
        return {"type": "chart", "about": of, "chart": {"headline": f"Most said yes to {of}", "description": "Bars."}}

    blocks = [b for of in ("Pay", "Leave") for b in ({"type": "sentence", "text": f"Most said yes to {of}.", "about": of}, chart(of), table(of, ["Rounded."]))]
    drawn = {f"r/{i}": {"description": "Bars.", "table": {"caption": "", "columns": ["Category", "Count"], "rows": [["Yes", "6"], ["No", "4"]], "note": ""}} for i in (1, 4)}
    doc = Document(io.BytesIO(export.to_docx([{"id": "r", "title": "Counts", "blocks": blocks, "_basic": True}], {"name": "t"}, {}, drawn)))
    said = {p.text: p for p in doc.paragraphs}
    assert not any("behind this chart" in t for t in said)
    opens = said["Most said yes to Leave."].paragraph_format
    assert opens.keep_with_next and opens.space_before.pt == 18
    assert all(p.paragraph_format.keep_with_next for t in doc.tables for c in t.rows[-1].cells for p in c.paragraphs)


def test_a_chart_of_more_points_than_its_table_keeps_says_how_many_are_there():
    rows = [[str(i), str(i)] for i in range(200)]
    whole = {"caption": "Points", "columns": ["x", "y"], "rows": rows, "note": ""}
    assert export.printed_data(whole, {"blocks": []})[1] == "The data behind this chart, 200 rows, is in the Excel download and the web page."
    first = whole | {"note": "The first 200 of 593 points."}
    assert export.printed_data(first, {"blocks": []}) == (None, "The first 200 of 593 points behind this chart are in the Excel download and the web page.")


def test_the_figures_behind_a_chart_are_set_as_the_other_tables_are():
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt

    data = {"caption": "Mean by Feed", "columns": ["Category", "Mean", "Said"], "rows": [["New", "16.17 (15.31 to 17.02)", "good"], ["Old", "\u22120.5", "bad"]], "note": None}
    doc = Document()
    export.chart_table_docx(doc, data, Pt, look="Light List Accent 1")
    (table,) = doc.tables
    assert table.style.name == "Light List Accent 1"
    assert [c.paragraphs[0].alignment for c in table.rows[2].cells] == [WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.RIGHT, WD_ALIGN_PARAGRAPH.LEFT]
    export.no_uprights(doc, "Light List Accent 1")
    (band,) = [p for p in table.style._element.iter(qn("w:tblStylePr")) if p.get(qn("w:type")) == "band1Horz"]
    assert {side.tag for side in band.find(".//" + qn("w:tcBorders"))} == {qn("w:top"), qn("w:bottom")}


def test_the_names_in_the_rows_have_room_before_the_headings_do():
    from tally_engine.export import column_widths, word_width

    heads = ["Donor", "N", "Adds up to", "Share of the whole", "Running share", "Mean", "Std. deviation", "Median", "Minimum", "Maximum"]
    wide = column_widths([heads, *[["Carla Nolan", "20", "550", "3.7%", "27.1%", "27.50", "27.60", "20.00", "5", "100"]] * 3], 468, 9)
    assert sum(wide) == pytest.approx(468) and wide[0] >= 9 * word_width("Carla Nolan")


def opens(fmt: str, out: bytes) -> None:
    """A download that its own program could open, with the picture sent for its chart in it."""
    if fmt == "html":
        assert b"data:image/png;base64," in out
        return
    with zipfile.ZipFile(io.BytesIO(out)) as z:
        assert z.testzip() is None
        assert fmt == "xlsx" or any(n.endswith(".png") for n in z.namelist()), f"no picture in the {fmt}"
    {"docx": Document, "pptx": Presentation, "xlsx": load_workbook}.get(fmt, lambda x: None)(io.BytesIO(out))


def test_a_report_with_a_picture_of_its_chart_downloads_as_everything(results):
    """As the page sends it, with every chart drawn. Word failed for all of
    them while the same report without its pictures was fine (#520)."""
    words = lambda text: {"type": "sentence", "text": text}
    mixed = {"id": "r1", "title": "Counts", "blocks": [words("Hello."), {"type": "chart", "chart": {"kind": "bar", "title": "T"}}, words("After."), {"type": "notice", "level": "info", "text": "Mind this."},
                                                       {"type": "heading", "text": "More"}, {"type": "chart", "chart": {"kind": "bar", "title": "U"}}, words("The end.")]}
    wide = {**mixed, "id": "r2", "blocks": [next(b for b in results["grid"]["blocks"] if b["type"] == "table"), *mixed["blocks"]]}
    own = [{"id": "h", "kind": "heading", "text": "Mine"}, {"id": "n", "kind": "note", "text": "A note."}]
    for items in ([mixed], [wide], [*results.values(), mixed], [mixed, *own, wide, *own]):
        images = {f"{r['id']}/{i}": picture(*size) for r in items for (i, b), size in zip(((i, b) for i, b in enumerate(r.get("blocks") or []) if b["type"] == "chart"), [(1440, 900), (500, 1400)] * 9)}
        assert images
        for fmt in ("docx", "pptx", "xlsx", "html", "tex"):
            opens(fmt, export.export(items, META, fmt, images, {}, theme=None)[0])
    body = [p.text for p in word([mixed], {"r1/1": picture(1440, 900)}).paragraphs]
    assert body.index("Hello.") < body.index("After.") < body.index("Mind this.") < body.index("The end.")
