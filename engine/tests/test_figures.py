"""The figures a document takes from a Report (figures.py, #407): what they
are called, that they say what the Report shows and no more, and that they
are saved with every project."""

import hashlib
import json
import zipfile

import pytest

from conftest import data
from test_engine import client, upload  # noqa: F401  (client is a fixture)

from tally_engine import figures, replay

CROSSTAB = {"procedure": "crosstabs", "spec": {"slots": {"rows": ["region"], "cols": ["gender"]}}}
SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"/>'


@pytest.fixture()
def survey(client):
    f = upload(client, data("study"), "Clinic survey.csv")
    url = f"/files/{f['id']}"
    for change in ({"op": "variable", "name": "region", "label": "Region", "values": {"1": "North", "2": "South", "3": "East", "4": "West"}},
                   {"op": "variable", "name": "gender", "label": "Gender", "values": {"1": "Women", "2": "Men"}}):
        assert client.post(f"{url}/transform", json=change).status_code == 200
    return url


def run(client, url, asked=CROSSTAB) -> dict:
    r = client.post(f"{url}/run", json=asked)
    assert r.status_code == 200, r.text
    return r.json()["result"]


def downloaded(client, url, **more) -> dict:
    r = client.post(f"{url}/output/export", json={"format": "figures", **more})
    assert r.status_code == 200, r.text
    return r.json()


def test_every_figure_is_named_in_words_and_reads_as_the_report_has_it(client, survey):
    result = run(client, survey)
    got = downloaded(client, survey)
    assert (got["format"], got["version"], got["name"]) == ("tally-figures", 1, "Clinic survey")
    shown = got["results"][result["id"]]
    table = shown["tables"]["Region by Gender"]
    assert table["cells"]["North, % within Gender"]["Women"].endswith("%")
    assert table["cells"]["Total, Count"]["Total"] == "600"
    # the printed table and the names go together, place by place
    for name, line in zip(table["rows"], table["print"][1:]):
        for column, text in zip(table["columns"], line):
            if name and column and text:
                assert table["cells"][name][column] == text
    assert len(set(table["print"][0])) == len(table["print"][0]), "a document finds a column by its heading"
    assert shown["sentences"]["Finding"] == next(b["text"] for b in result["blocks"] if b["type"] == "sentence" and not b.get("plain"))


def test_a_new_answer_never_puts_another_number_in_an_old_ones_place(client, survey):
    """Names, not places: with a region gone, the ones after it keep their own figures."""
    first = run(client, survey)
    before = downloaded(client, survey)["results"][first["id"]]
    assert client.post(f"{survey}/transform", json={"op": "select", "expr": "region != 1"}).status_code == 200
    assert client.post(f"{survey}/output/again", json={"ids": [first["id"]]}).status_code == 200
    after = downloaded(client, survey)["results"][first["id"]]
    was, now = before["tables"]["Region by Gender"]["cells"], after["tables"]["Region by Gender"]["cells"]
    assert "North, Count" in was and "North, Count" not in now
    assert now["South, Count"] == was["South, Count"]
    assert before["mark"] != after["mark"]
    assert after["made"]["in_words"] == "cases selected: region != 1"


def test_a_result_the_file_has_moved_on_from_says_so(client, survey):
    result = run(client, survey)
    assert downloaded(client, survey)["results"][result["id"]]["out_of_date"] is None
    client.post(f"{survey}/transform", json={"op": "select", "expr": "age >= 40"})
    assert "the filter is now" in downloaded(client, survey)["results"][result["id"]]["out_of_date"]


def test_hidden_numbers_and_the_data_stay_in_tally(client, survey):
    asked = {"procedure": "crosstabs", "spec": {"slots": {"rows": ["region"], "cols": ["transport"]}, "options": {"hide": 20}}}
    result = run(client, survey, asked)
    got = downloaded(client, survey)
    cells = next(iter(got["results"][result["id"]]["tables"].values()))["cells"]
    stars = [r for r, line in cells.items() if "*" in line.values()]
    assert stars, "something is hidden on this file"
    said = json.dumps(got)
    assert '"seen"' not in said and '"marks"' not in said, "a mark of one variable's values gives a hidden count away"
    assert not any(isinstance(v, (int, float)) and not isinstance(v, bool) for t in got["results"][result["id"]]["tables"].values() for line in t["cells"].values() for v in line.values()), "no unrounded number beside a shown one"


def test_what_is_left_out_of_the_report_is_not_for_a_document(client, survey):
    kept, left = run(client, survey), run(client, survey)
    assert client.patch(f"{survey}/output/{left['id']}", json={"left_out": True}).status_code == 200
    client.post(f"{survey}/output", json={"kind": "heading", "text": "Mine"})
    assert list(downloaded(client, survey)["results"]) == [kept["id"]]


def test_a_chart_comes_with_its_picture_and_its_words(client, survey):
    result = run(client, survey)
    i, block = next((i, b) for i, b in enumerate(result["blocks"]) if b["type"] == "chart")
    key = f"{result['id']}/{i}"
    sent = {"charts": {key: {"description": "Bars for each region.", "table": None}}, "drawings": {key: SVG, "nothing/0": SVG}}
    (chart,) = [c for c in downloaded(client, survey, **sent)["results"][result["id"]]["charts"].values() if c["title"] == block["chart"]["title"]]
    assert chart["svg"] == SVG and chart["description"] == "Bars for each region."
    for bad in ("<script>alert(1)</script>", 3, "x" * 10):
        shown = downloaded(client, survey, drawings={key: bad})["results"][result["id"]]["charts"]
        assert all(c["svg"] is None for c in shown.values())


def test_a_project_carries_its_figures_and_they_can_be_worked_out_again(client, survey, tmp_path):
    result = run(client, survey)
    saved = client.post(f"{survey}/save", json={"path": str(tmp_path / "Clinic.tally")})
    assert saved.status_code == 200, saved.text
    with zipfile.ZipFile(tmp_path / "Clinic.tally") as z:
        got = json.loads(z.read("figures.json"))
        raw = z.read("data.parquet")
        assert got["saved_at"] == json.loads(z.read("tally.json"))["saved_at"]
    shown = got["results"][result["id"]]
    made = shown["made"]
    assert made["data"] == hashlib.sha256(raw).hexdigest(), "which data the figures came from can be checked"
    (tmp_path / "data.parquet").write_bytes(raw)
    again = replay.replay(tmp_path / "data.parquet", made["reading"], made["analysis"], made["choices"]).result
    assert figures.build({}, [{**again, "id": "x"}])["results"]["x"]["mark"] == shown["mark"]
    # and Tally does not mind a project without them, as every one saved before was
    with zipfile.ZipFile(tmp_path / "Clinic.tally") as z, zipfile.ZipFile(tmp_path / "Older.tally", "w") as old:
        for name in z.namelist():
            if name != "figures.json":
                old.writestr(name, z.read(name))
    assert client.post("/files/open", json={"path": str(tmp_path / "Older.tally")}).status_code == 200


def test_figures_that_cannot_be_made_never_stop_a_save(client, survey, tmp_path, monkeypatch):
    run(client, survey)

    def fails(*a, **k):
        raise KeyError("columns")
    monkeypatch.setattr(figures, "_result", fails)
    assert client.post(f"{survey}/save", json={"path": str(tmp_path / "Clinic.tally")}).status_code == 200
    with zipfile.ZipFile(tmp_path / "Clinic.tally") as z:
        got = json.loads(z.read("figures.json"))
        assert json.loads(z.read("output.json")), "the results are in the project"
    assert got["results"] == {} and "could not write" in got["problem"]


def test_pictures_go_first_when_there_is_too_much(monkeypatch):
    chart = {"type": "chart", "chart": {"kind": "bar", "title": "Bars"}}
    item = {"id": "a", "title": "One", "blocks": [chart, {"type": "sentence", "text": "Found."}]}
    big = f"<svg>{'x' * 5000}</svg>"
    whole = figures.build({}, [item], pictures={"a/0": big})
    assert json.loads(figures.packed(whole))["results"]["a"]["charts"]["Bars"]["svg"] == big
    monkeypatch.setattr(figures, "MOST", 3000)
    kept = json.loads(figures.packed(whole))["results"]["a"]
    assert kept["charts"]["Bars"]["svg"] is None and kept["sentences"] == {"Finding": "Found."}


@pytest.mark.parametrize("block, rows", [
    # a table that begins with a figure: the figure changes, so it names nothing
    ({"columns": [{"key": "f", "label": "F", "format": "num"}, {"key": "p", "label": "p", "format": "p"}], "rows": [{"f": 2.1, "p": 0.2}]}, ["Row 1"]),
    # a name that runs down, left empty under itself, and one that has to be told apart
    ({"columns": [{"key": "a", "label": "", "format": "text"}, {"key": "b", "label": "", "format": "text"}, {"key": "n", "label": "N", "format": "int"}],
      "rows": [{"a": "Men", "b": "Yes", "n": 1}, {"a": "", "b": "No", "n": 2}]}, ["Men, Yes", "Men, No"]),
    # the parts of a table
    ({"columns": [{"key": "a", "label": "", "format": "text"}, {"key": "n", "label": "N", "format": "int"}],
      "rows": [{"a": "Age", "_section": True}, {"a": "Total", "n": 1}, {"a": "Sex", "_section": True}, {"a": "Total", "n": 2}]}, [None, "Age, Total", None, "Sex, Total"]),
    # the same in every way: the second says it is
    ({"columns": [{"key": "a", "label": "", "format": "text"}, {"key": "n", "label": "N", "format": "int"}], "rows": [{"a": "x", "n": 1}, {"a": "x", "n": 2}]}, ["x", "x (2)"]),
])
def test_what_rows_are_called(block, rows):
    assert figures._table({"title": "T", **block})["rows"] == rows
