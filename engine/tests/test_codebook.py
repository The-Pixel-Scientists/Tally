"""The codebook (codebook.py): every variable with its labels, missing codes
and counts, checked against counts made here from the same columns."""

import io

import pandas as pd
import pytest
from conftest import data
from test_engine import client, upload  # noqa: F401  (client is a fixture)

from tally_engine import codebook


def variable(name="x", type="number", measure="nominal", **about):
    return {"name": name, "label": "", "type": type, "measure": measure, "values": {}, "missing": [], **about}


def listed(entry, missing=False):
    return {r["value"]: (r["label"], r["n"]) for r in entry["rows"] if bool(r.get("missing")) == missing}


def test_a_coded_variable_has_every_label_and_every_missing_code():
    v = variable(values={"1": "Yes", "2": "No", "3": "Unsure", "8": "Refused", "9": "Not asked"}, missing=[8, 9])
    e = codebook.one(v, pd.Series([1, 1, 2, 4, 8, 8, None]))
    assert listed(e) == {"1": ("Yes", 2), "2": ("No", 1), "3": ("Unsure", 0), "4": ("", 1)}, "a label no one has, and a value with no label, both show"
    assert listed(e, missing=True) == {"8": ("Refused", 2), "9": ("Not asked", 0)}
    assert (e["valid"], e["marked"], e["blank"]) == (4, 2, 1)
    assert [r["pct"] for r in e["rows"]] == [50, 25, 0, 25, None, None], "of the cases with a value"


def test_a_range_of_missing_codes():
    v = variable(measure="scale", values={"97": "Refused", "98": "Not asked"}, missing=[-1], missing_range=[90, None])
    e = codebook.one(v, pd.Series([10.5, 20, 30, -1, 97, 97, 95]))
    assert listed(e) == {} and listed(e, missing=True) == {"-1": ("", 1), "95": ("", 1), "97": ("Refused", 2), "98": ("Not asked", 0)}
    assert e["said"] == "From 10.50 to 30.00, mean 20.17, standard deviation 9.75."
    assert codebook.missing_words(v) == "-1 and 90 and above"
    assert codebook.missing_words(variable(missing=[7, 8, 9.5])) == "7, 8 and 9.5"
    assert codebook.missing_words(variable(missing_range=[None, 0])) == "0 and below"
    assert codebook.missing_words(variable()) == ""


def test_a_scale_is_summarised_and_a_short_rating_with_labels_is_listed_too():
    e = codebook.one(variable(measure="scale"), pd.Series(range(1, 41)))
    assert e["rows"] == [] and e["said"] == "From 1 to 40, mean 20.50, standard deviation 11.69."
    rating = codebook.one(variable(measure="scale", values={"0": "Not at all", "10": "Completely"}), pd.Series([0, 5, 5, 10]))
    assert listed(rating) == {"0": ("Not at all", 1), "5": ("", 2), "10": ("Completely", 1)} and rating["said"].startswith("From 0 to 10, mean 5.00")


def test_what_people_typed_is_not_listed():
    text = variable(type="text", values={"n/a": "No comment"})
    e = codebook.one(text, pd.Series(["The nurse was kind", "Too long a wait", "n/a", "n/a", None]))
    assert listed(e) == {"n/a": ("No comment", 2)} and e["said"] == "3 different answers, not listed here."
    towns = codebook.one(variable(type="text"), pd.Series(["Leeds"] * 6 + ["York"] * 4))
    assert listed(towns) == {"Leeds": ("", 6), "York": ("", 4)} and towns["said"] == ""


def test_dates_and_empty_variables():
    e = codebook.one(variable(type="date", measure="scale"), pd.Series(pd.to_datetime(["2024-03-01", "2024-01-15", None])))
    assert e["said"] == "From 2024-01-15 to 2024-03-01." and e["rows"] == [] and e["blank"] == 1
    empty = codebook.one(variable(values={"1": "Yes"}), pd.Series([None, None], dtype=float))
    assert empty["said"] == "" and [(r["n"], r["pct"]) for r in empty["rows"]] == [(0, None)]


@pytest.fixture
def study(client):
    f = upload(client, data("study"), "Clinic survey.csv")
    url = f"/files/{f['id']}"
    for change in ({"op": "variable", "name": "region", "label": "Region", "values": {"1": "North", "2": "South", "3": "East", "4": "West"}, "missing": [4]},
                   {"op": "weight", "var": "wt"}, {"op": "select", "expr": "age >= 30"}):
        assert client.post(f"{url}/transform", json=change).status_code == 200
    return url


def test_the_workbook_has_a_sheet_of_variables_and_a_sheet_of_values(client, study):
    r = client.post(f"{study}/codebook", json={"format": "xlsx"})
    assert r.status_code == 200 and "Clinic survey codebook.xlsx" in r.headers["content-disposition"]
    from openpyxl import load_workbook
    book = load_workbook(io.BytesIO(r.content))
    cells = {s.title: [[c for c in row] for row in s.iter_rows(values_only=True)] for s in book}
    variables, values = (next(rows for name, rows in cells.items() if word in name) for word in ("Variables", "Values"))
    d = data("study")
    region = next(row for row in variables if row[0] == "region")
    assert region[:8] == ["region", "Region", "Number", "Ordinal", int((d.region != 4).sum()), int((d.region == 4).sum()), 0, "4"], "every case, with no weight or filter"
    west = next(row for row in values if row[0] == "region" and "West" in row)
    assert int((d.region == 4).sum()) in west and "Yes" in west
    assert {row[0] for row in variables} >= set(d.columns)


def test_word_the_web_page_and_the_blocks_of_a_pdf_say_the_same(client, study, tmp_path):
    page = client.post(f"{study}/codebook", json={"format": "html"}).text
    assert "<h1>Codebook</h1>" in page and "File: Clinic survey. 600 cases, 22 variables." in page and "region: Region" in page and "West (missing)" in page
    from docx import Document
    saved = tmp_path / "book.docx"
    assert client.post(f"{study}/codebook", json={"format": "docx", "path": str(saved)}).json()["saved"] == str(saved)
    doc = Document(str(saved))
    assert doc.paragraphs[0].text == "Codebook" and "region: Region" in [p.text for p in doc.paragraphs]
    blocks = client.post(f"{study}/codebook", json={"format": "blocks"}).json()
    assert blocks["title"] == "Codebook" and any(b.get("text") == "region: Region" for b in blocks["blocks"])
    assert client.get(f"{study}/output").json()["results"] == [], "the Report is left alone"
    refused = client.post(f"{study}/codebook", json={"format": "pptx"})
    assert refused.status_code == 400 and "Word" in refused.json()["error"]
