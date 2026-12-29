"""Tables with several questions across the top (#400): each question has
its own cases, percentages and letters, beside one column for everyone."""

import io
import zipfile

import numpy as np
import pandas as pd
import pytest
from conftest import data
from docx import Document
from docx.enum.section import WD_ORIENT
from docx.oxml.ns import qn
from openpyxl import load_workbook
from pptx import Presentation
from test_compare import KNOWN
from test_small import known_from

from tally_engine import export
from tally_engine.datasets import Problem
from tally_engine.latex import to_latex
from tally_engine.notes import same_cell
from tally_engine.procedures.small import STAR
from tally_engine.results import column_names

NOMINAL = {"measure": "nominal"}


def lines(table, stat, block=0):
    """One statistic's lines in one block of a table, by the row's name."""
    at, out = -1, {}
    for r in table["rows"]:
        if r.get("_section"):
            at += 1
        elif at == block and r["stat"] == stat:
            out[r["row"]] = r
    return out


@pytest.fixture
def gaps():
    """The study with people who did not say which region or gender."""
    d = data("study")
    d["region"] = d.region.where(d.index % 7 != 0)
    d["gender"] = d.gender.where(d.index % 11 != 0)
    return d


@pytest.mark.parametrize("weight", [None, "wt"])
def test_a_banner_holds_the_tables_of_its_questions(study, gaps, weight):
    """Each part is the table of that question alone, and everyone comes first."""
    s = study(gaps, known=KNOWN, weight=weight)
    asked = {"stats": ["count", "colpct", "rowpct", "mean", "median", "sd", "validn"], "letters": "bonferroni"}
    out = s.run("tables", asked, rows=["worry"], cols=["region", "gender"], summary=["score1"])
    whole = out.tables()[0]
    assert [c["label"] for c in whole["columns"]][:3] == ["", "", "Total"]
    assert [x["text"] for x in whole["spans"]] == ["Region", "Gender"]
    assert whole["spans"][0]["from"] == 3 and whole["spans"][0]["to"] == whole["spans"][1]["from"] and whole["spans"][1]["to"] == len(whole["columns"])
    keys = [c["key"] for c in whole["columns"]]
    for q, part in zip(("region", "gender"), whole["spans"]):
        one = s.run("tables", asked, rows=["worry"], cols=[q], summary=["score1"]).tables()[0]
        mine = keys[part["from"]:part["to"]]
        assert [c["label"] for c in whole["columns"][part["from"]:part["to"]]] == [c["label"] for c in one["columns"] if c["key"][0] == "c"]
        for stat in ("Count", "Column %", "Row %", "Mean", "Median", "Std. deviation", "Valid N", "Higher than"):
            a, b = [[r[k] for k in mine] for r in lines(whole, stat).values()], [[r[f"c{j}"] for j in range(len(mine))] for r in lines(one, stat).values()]
            assert len(a) == len(b) > 0
            assert a == b if stat == "Higher than" else np.allclose(np.array(a, dtype=float), np.array(b, dtype=float), equal_nan=True), (q, stat)
    everyone = s.run("tables", asked, rows=["worry"], summary=["score1"]).tables()[0]
    for stat in ("Count", "Column %", "Mean", "Valid N"):
        assert np.allclose([r["total"] for r in lines(whole, stat).values()], [r["c0"] for r in lines(everyone, stat).values()])


def test_each_column_says_how_many_answered(study, gaps):
    d = gaps[gaps.worry.notna()]
    table = study(gaps, known=KNOWN).run("tables", rows=["worry"], cols=["region", "gender"]).tables()[0]
    base = lines(table, "Cases")["Base"]
    counts = [*d.region.value_counts().sort_index(), *d.gender.value_counts().sort_index()]
    assert [base[f"c{j}"] for j in range(len(counts))] == counts and base["total"] == len(d) > sum(d.region.notna())
    weighed = study(gaps, known=KNOWN, weight="wt").run("tables", rows=["worry"], cols=["region", "gender"]).tables()[0]
    assert lines(weighed, "Cases")["Base"]["total"] == len(d)
    assert lines(weighed, "Weighted")["Base"]["c0"] == pytest.approx(d.wt[d.region == d.region.min()].sum())


def test_letters_stay_in_their_question(study):
    """The young all say yes and the old all say no; north and south are alike. Only the ages get a letter, and it is A or B again."""
    n = 200
    d = pd.DataFrame({"said": [1.0] * 90 + [2.0] * 10 + [1.0] * 10 + [2.0] * 90, "place": [1.0, 2.0] * 100, "age": [1.0] * 100 + [2.0] * 100})
    out = study(d, known={k: NOMINAL for k in d}).run("tables", {"letters": "plain"}, rows=["said"], cols=["place", "age"])
    table = out.tables()[0]
    assert [c["label"][-3:] for c in table["columns"][3:]] == ["(A)", "(B)", "(A)", "(B)"] and len(d) == n
    marks = lines(table, "Higher than")
    assert [[r[f"c{j}"] for j in range(4)] for r in marks.values()] == [["", "", "B", ""], ["", "", "", "A"]]
    assert "never groups of two different ones" in " ".join(table["footnotes"])


def test_a_whole_questionnaire_goes_down_the_side(study):
    rng = np.random.default_rng(4)
    d = pd.DataFrame({f"q{i}": rng.integers(1, 6, 400).astype(float) for i in range(40)} | {"a": rng.integers(1, 4, 400).astype(float), "b": rng.integers(1, 3, 400).astype(float)})
    out = study(d, known={k: NOMINAL for k in d}).run("tables", rows=[f"q{i}" for i in range(40)], cols=["a", "b"])
    table = out.tables()[0]
    assert sum(bool(r.get("_section")) for r in table["rows"]) == 40 and "40 questions" in table["title"]
    assert len(out.notices()) < 4


@pytest.mark.parametrize("seed", range(6))
def test_a_banner_gives_nothing_away(study, seed):
    """What a reader can work out from each part, with the shared total beside it and not knowing how many did not answer."""
    rng = np.random.default_rng(seed)
    d = pd.DataFrame({"a": rng.choice(4, 220, p=[0.5, 0.3, 0.15, 0.05]) + 1.0, "b": rng.choice(3, 220) + 1.0, "c": rng.choice(4, 220, p=[0.6, 0.3, 0.07, 0.03]) + 1.0, "e": rng.choice(3, 220, p=[0.7, 0.25, 0.05]) + 1.0})
    if seed % 2:
        d["c"], d["e"] = d.c.where(rng.random(220) > 0.08), d.e.where(rng.random(220) > 0.01)
    out = study(d, known={k: NOMINAL for k in d}).run("tables", {"hide": 5, "stats": ["count", "colpct", "rowpct"]}, rows=["a", "b"], cols=["c", "e"])
    table = out.tables()[0]
    assert not lines(table, "Row %") and "Row percentages are left out" in " ".join(out.notices())
    keys = [c["key"] for c in table["columns"]]
    for block, name in enumerate("ab"):
        got, base = lines(table, "Count", block), lines(table, "Cases", block)["Base"]
        assert [base[k] == STAR for k in keys[2:]] == [got["Total"][k] == STAR for k in keys[2:]]
        for part, q in zip(table["spans"], "ce"):
            mine = [*keys[part["from"]:part["to"]], "total"]
            counts = pd.crosstab(d[name], d[q].fillna(99), margins=True).to_numpy(dtype="float64")
            if d[q].notna().all():
                counts = np.insert(counts, -1, 0, axis=1)
            shown = np.array([[r[k] != STAR for k in mine] for r in got.values()])
            seen = np.insert(shown, -1, False, axis=1)
            small = (counts > 0) & (counts < 5)
            assert not seen[small].any()
            assert [c for c in known_from(counts, seen) if c[1] != counts.shape[1] - 2] == []
            share = np.array([[r[k] != STAR for k in mine] for r in lines(table, "Column %", block).values()])
            assert not (share & ~shown[-1]).any()               # a percentage of a hidden total gives it back


def test_what_a_banner_cannot_do_is_said(study):
    rng = np.random.default_rng(1)
    d = pd.DataFrame({k: rng.integers(1, 26, 600).astype(float) for k in "abc"} | {"y": rng.integers(1, 3, 600).astype(float)})
    s = study(d, known={k: NOMINAL for k in d})
    with pytest.raises(Problem, match="75 columns"):
        s.run("tables", rows=["y"], cols=["a", "b", "c"])
    out = s.run("tables", {"chart": True}, rows=["y"], cols=["a", "b"])
    assert not out.charts() and "Leave one question in Columns" in " ".join(out.notices())
    assert out.result["code"].count("pd.crosstab") == 2


# ---------------------------------------------------------------- on the page and in the downloads

@pytest.fixture
def banner(study):
    out = study(data("study"), known=KNOWN).run("tables", rows=["worry", "region"], cols=["region", "gender"])
    return {**out.result, "id": "b"}


META = {"name": "Neighbours"}


def test_each_question_is_over_its_own_columns_in_every_download(banner):
    table = next(b for b in banner["blocks"] if b["type"] == "table")
    assert table["spans"] == [{"text": "Region", "from": 3, "to": 7}, {"text": "Gender", "from": 7, "to": 9}] and "spanner" not in table
    assert column_names(table)[2:4] + column_names(table)[7:] == ["Total", "Region: North", "Gender: Women", "Gender: Men"]
    blocks = next(b for b in export.to_blocks([banner], META, {})["blocks"] if b["kind"] == "table")
    assert blocks["over"] == table["spans"] and [blocks["rows"][i][0] for i in blocks["sections"]] == ["worry", "Region"]

    word = Document(io.BytesIO(export.to_docx([banner], META, {}, {}))).tables[0]
    assert [c.text for c in word.rows[0].cells] == ["", "", ""] + ["Region"] * 4 + ["Gender"] * 2
    named = [r for r in word.rows if len({id(c._tc) for c in r.cells}) == 1]
    assert [r.cells[0].text for r in named] == ["worry", "Region"] and all(len(r.cells[0].paragraphs) == 1 for r in named)

    sheet = load_workbook(io.BytesIO(export.to_xlsx([banner], META))).worksheets[-1]
    heads = next(r for r in sheet.iter_rows() if any(c.value == "Gender" for c in r))
    assert [c.value for c in heads if c.value] == ["Region", "Gender"]
    assert {str(m)[0] for m in sheet.merged_cells.ranges} == {"D", "H"}

    page = export.to_html([banner], META, {})
    assert '<th scope="colgroup" colspan="4">Region</th><th scope="colgroup" colspan="2">Gender</th></tr>' in page
    assert '<th scope="colgroup" class="t part" colspan="9">Region</th>' in page

    with zipfile.ZipFile(io.BytesIO(to_latex(export.to_blocks([banner], META, {}), {}))) as z:
        tex = next(z.read(n).decode() for n in z.namelist() if n.endswith(".tex"))
    assert r"\cmidrule(lr){4-7}\cmidrule(l){8-9}" in tex and r"\multicolumn{9}{@{}l@{}}{\textbf{Region}} \\*" in tex

    slides = Presentation(io.BytesIO(export.to_pptx([banner], META, {}, {}))).slides
    grid = next(s.table for s in slides[1].shapes if s.has_table)
    assert [grid.cell(0, c).text for c in (3, 7)] == ["Region", "Gender"] and grid.cell(2, 0).span_width == 9


def test_a_wide_banner_takes_its_heading_with_it_to_a_page_on_its_side(study):
    """The heading was left alone on the page before, and an empty page came after the table."""
    rng = np.random.default_rng(2)
    d = pd.DataFrame({k: rng.integers(1, 7, 300).astype(float) for k in "abcd"} | {"y": rng.integers(1, 3, 300).astype(float)})
    out = study(d, known={k: NOMINAL for k in d}).run("tables", rows=["y"], cols=list("abcd"))
    first = {"id": "f", "title": "Before it", "blocks": [{"type": "sentence", "text": "Something was found."}]}
    doc = Document(io.BytesIO(export.to_docx([first, {**out.result, "id": "w"}], META, {}, {})))
    assert [s.orientation == WD_ORIENT.LANDSCAPE for s in doc.sections] == [False, True]
    turned = next(i for i, p in enumerate(doc.paragraphs) if p._p.find(f"{qn('w:pPr')}/{qn('w:sectPr')}") is not None)
    assert "Tables" in [p.text for p in doc.paragraphs[turned + 1:]] and "Tables" not in [p.text for p in doc.paragraphs[:turned + 1]]


def test_a_figure_is_found_again_under_its_own_question(study):
    """Two questions with the same answers: when one loses a group, a quoted figure stays with its question."""
    d = pd.DataFrame({"y": [1.0, 2.0] * 60, "a": [1.0, 2.0, 3.0] * 40, "b": [1.0, 1.0, 2.0, 2.0] * 30})
    known = {k: {**NOMINAL, "values": {"1": "Yes", "2": "No", "3": "Unsure"}} for k in "ab"}
    before, after = (study(x, known=known).run("tables", rows=["y"], cols=["a", "b"]).tables()[0] for x in (d, d[d.a != 1.0]))
    assert [c["label"] for c in after["columns"]][3:] == ["No", "Unsure", "Yes", "No"]
    assert same_cell(before, after, 2, "c3") == (2, "c2")         # Yes to b
    assert same_cell(before, after, 2, "c0") is None              # nobody said Yes to a
