"""One report for each group (bygroup.py): the finished Report run again on
the cases of one group at a time, held for its download."""

import io
import zipfile

import numpy as np
import pandas as pd
import pytest

from conftest import data, same_figures
from test_engine import client, upload  # noqa: F401  (client is a fixture)

from tally_engine.datasets import Problem


def report_on(client, *changes):
    f = upload(client, data("study"), "Clinic survey.csv")
    url = f"/files/{f['id']}"
    for change in ({"op": "variable", "name": "region", "label": "Region", "values": {"1": "North", "2": "South", "3": "East", "4": "West"}},
                   {"op": "variable", "name": "gender", "label": "Gender", "values": {"1": "Women", "2": "Men"}, "missing": [9]}, *changes):
        r = client.post(f"{url}/transform", json=change)
        assert r.status_code == 200, r.text
    return url


def ran(client, url, procedure, options=None, **slots):
    r = client.post(f"{url}/run", json={"procedure": procedure, "spec": {"slots": slots, "options": options or {}}})
    assert r.status_code == 200, r.text
    return r.json()["result"]


def tables(result):
    return [b for b in result["blocks"] if b["type"] == "table"]


def test_the_groups_a_report_can_be_made_for(client):
    url = report_on(client, {"op": "select", "expr": "age >= 30"})
    got = client.post(f"{url}/groups", json={"var": "region"}).json()
    d = data("study")
    assert got["title"] == "Region" and [(g["at"], g["label"]) for g in got["groups"]] == [("1", "North"), ("2", "South"), ("3", "East"), ("4", "West")]
    assert [g["n"] for g in got["groups"]] == [int(((d.region == r) & (d.age >= 30)).sum()) for r in (1, 2, 3, 4)], "of the cases selected"
    refused = client.post(f"{url}/groups", json={"var": "score1"})
    assert refused.status_code == 400 and "Cut it into bands" in refused.json()["error"]
    assert client.post(f"{url}/groups", json={"var": "nothing"}).status_code == 400


def test_a_report_for_one_group_has_that_groups_figures(client):
    """The same figures as a file filtered to the group, whatever each
    analysis does with the weight, the strata and the clusters."""
    design = {"op": "weight", "var": "wt", "kind": "survey", "strata": "region", "cluster": "clinic"}
    url = report_on(client, design, {"op": "select", "expr": "age >= 30"})
    asked = [("descriptives", {}, {"vars": ["score1"]}), ("crosstabs", {"letters": "plain"}, {"rows": ["satisfied"], "cols": ["gender"]}),
             ("regression_linear", {}, {"dependent": ["score1"], "covariates": ["age"], "factors": ["gender"]})]
    for procedure, options, slots in asked:
        ran(client, url, procedure, options, **slots)
    before = client.get(url).json()["file"], client.get(f"{url}/output").json()["results"]
    south = client.post(f"{url}/output/group", json={"var": "region", "at": "2"}).json()
    assert south["title"] == "Region: South" and south["skipped"] == [] and len(south["results"]) == 3
    assert (client.get(url).json()["file"], client.get(f"{url}/output").json()["results"]) == before, "the file is as it was"

    filtered = report_on(client, design, {"op": "select", "expr": "age >= 30 and region = 2"})
    for (procedure, options, slots), mine in zip(asked, south["results"]):
        theirs = ran(client, filtered, procedure, options, **slots)
        assert same_figures([t["rows"] for t in tables(mine)], [t["rows"] for t in tables(theirs)], procedure) is None
        assert mine["context"]["within"] == "Region: South"
    assert "== 2]  # one group: Region: South" in south["results"][0]["code"]


def test_a_split_file_is_split_within_each_group(client):
    url = report_on(client, {"op": "split", "vars": ["gender"]})
    ran(client, url, "descriptives", vars=["score1"])
    west = client.post(f"{url}/output/group", json={"var": "region", "at": "4"}).json()["results"][0]
    d = data("study")
    assert len(tables(west)) == 2
    for t, g in zip(tables(west), (1, 2)):
        part = d[(d.region == 4) & (d.gender == g)].score1.dropna()
        assert t["rows"][0]["n"] == len(part) and abs(t["rows"][0]["mean"] - part.mean()) < 1e-9


def test_a_note_never_quotes_another_group_of_a_split_file(client):
    # Nobody in the West is a woman, so the men's table is the first there.
    url = report_on(client, {"op": "select", "expr": "not (region = 4 and gender = 1)"}, {"op": "split", "vars": ["gender"]})
    result = ran(client, url, "descriptives", vars=["score1"])
    women, men = (i for i, b in enumerate(result["blocks"]) if b["type"] == "table")
    client.patch(f"{url}/output/{result['id']}", json={"note": f"Women: {{{{figure:{result['id']}/{women}/0/n}}}}. Men: {{{{figure:{result['id']}/{men}/0/n}}}}."})
    d = data("study")
    counts = {(r, g): int(d[(d.region == r) & (d.gender == g)].score1.notna().sum()) for r in (3, 4) for g in (1, 2)}
    for at, said in (("3", f"Women: {counts[3, 1]}. Men: {counts[3, 2]}."), ("4", f"Women: [figure no longer in the output]. Men: {counts[4, 2]}.")):
        made = client.post(f"{url}/output/group", json={"var": "region", "at": at}).json()["made"]
        assert said in client.post(f"{url}/output/export", json={"format": "html", "made": made}).text


def test_words_figures_and_charts_come_along_only_where_they_are_true(client):
    # Nobody in the North drives, so the rows after the car move up there.
    url = report_on(client, {"op": "select", "expr": "not (region = 1 and transport = 'Car')"})
    result = ran(client, url, "frequencies", vars=["transport"])
    t = next(i for i, b in enumerate(result["blocks"]) if b["type"] == "table" and any(r.get("value") == "Walk" for r in b["rows"]))
    chart = next(i for i, b in enumerate(result["blocks"]) if b["type"] == "chart")
    at = {r["value"]: i for i, r in enumerate(result["blocks"][t]["rows"])}
    client.patch(f"{url}/output/{result['id']}", json={"chart": chart, "edits": {"headline": "Most drive", "x_label": "Way to work", "notes": [{"at": "Car", "text": "the most"}]}})
    client.patch(f"{url}/output/{result['id']}", json={"note": f"On foot: {{{{figure:{result['id']}/{t}/{at['Walk']}/count}}}}. By car: {{{{figure:{result['id']}/{t}/{at['Car']}/count}}}}."})
    client.post(f"{url}/output", json={"kind": "heading", "text": "Travel"})

    out = client.post(f"{url}/output/group", json={"var": "region", "at": "1"}).json()
    assert out["results"][0]["chart_edits"] == {str(chart): {"x_label": "Way to work"}}, "what a person said of everyone is not said of the group"
    assert out["results"][1]["text"] == "Travel"
    d = data("study")
    page = client.post(f"{url}/output/export", json={"format": "html", "made": out["made"]}).text
    assert "<h1>Region: North</h1>" in page and "Clinic survey" in page and "Most drive" not in page
    assert f"On foot: {int(((d.region == 1) & (d.transport == 'Walk')).sum())}. By car: [figure no longer in the output]." in page

    made = client.post(f"{url}/output/export", json={"format": "docx", "made": out["made"]})
    with zipfile.ZipFile(io.BytesIO(made.content)) as z:
        assert "Region: North" in z.read("word/document.xml").decode() and "Region: North" in z.read("docProps/core.xml").decode()
    assert client.post(f"{url}/output/export", json={"format": "blocks", "made": out["made"]}).json()["title"] == "Region: North"
    assert "<h1>" in client.post(f"{url}/output/export", json={"format": "html"}).text, "the file's own report is as before"


def test_what_a_group_cannot_run_is_said_and_the_rest_is_made(client):
    url = report_on(client)
    first = ran(client, url, "crosstabs", rows=["satisfied"], cols=["gender"])
    second = ran(client, url, "anova_oneway", vars=["score1"], by=["region"])
    out = client.post(f"{url}/output/group", json={"var": "region", "at": "3"}).json()
    assert [r["title"] for r in out["results"]] == ["Crosstabs"] and [k["title"] for k in out["skipped"]] == [second["title"]]
    # A result left out of the report stays out, but a note may quote it.
    client.patch(f"{url}/output/{second['id']}", json={"left_out": True})
    assert client.post(f"{url}/output/group", json={"var": "region", "at": "3"}).json()["skipped"] == []
    client.patch(f"{url}/output/{first['id']}", json={"left_out": True})
    refused = client.post(f"{url}/output/group", json={"var": "region", "at": "3"})
    assert refused.status_code == 400 and "no results in the report" in refused.json()["error"]
    shown = ran(client, url, "descriptives", vars=["score1"])
    block = next(i for i, b in enumerate(first["blocks"]) if b["type"] == "table")
    client.patch(f"{url}/output/{shown['id']}", json={"note": f"Of {{{{figure:{first['id']}/{block}/{len(first['blocks'][block]['rows']) - 2}/total}}}} people."})
    out = client.post(f"{url}/output/group", json={"var": "region", "at": "3"}).json()
    assert [r["title"] for r in out["results"]] == ["Descriptives"]
    page = client.post(f"{url}/output/export", json={"format": "html", "made": out["made"]}).text
    assert f"Of {int((data('study').region == 3).sum())} people." in page and "Crosstabs" not in page
    assert client.post(f"{url}/output/group", json={"var": "region", "at": "9"}).status_code == 404
    # What a note quotes is not a report by itself: with the one result shown not run, there is no file to make.
    anova = ran(client, url, "anova_oneway", vars=["score1"], by=["region"])
    client.patch(f"{url}/output/{anova['id']}", json={"note": f"{{{{figure:{first['id']}/{block}/0/total}}}}"})
    client.patch(f"{url}/output/{shown['id']}", json={"left_out": True})
    out = client.post(f"{url}/output/group", json={"var": "region", "at": "3"}).json()
    assert out["made"] is None and out["results"] == [] and [k["title"] for k in out["skipped"]] == [anova["title"]]


def test_only_the_newest_reports_for_a_group_are_held(client):
    url = report_on(client)
    ran(client, url, "descriptives", vars=["score1"])
    made = [client.post(f"{url}/output/group", json={"var": "region", "at": a}).json()["made"] for a in "123"]
    assert [client.post(f"{url}/output/export", json={"format": "html", "made": m}).status_code for m in made] == [404, 200, 200]
    other = report_on(client)
    assert client.post(f"{other}/output/export", json={"format": "html", "made": made[-1]}).status_code == 404, "another file's"


def test_results_with_nothing_to_compare_in_a_group_are_named_and_a_bare_name_is_no_title(client):
    # Everyone in the North has the same flag; elsewhere it differs.
    url = report_on(client, {"op": "compute", "target": "north", "expr": "if(region = 1, 1, if(score1 > 60, 1, 0))", "label": "In the North"}, {"op": "variable", "name": "north", "measure": "nominal"})
    ran(client, url, "crosstabs", rows=["satisfied"], cols=["region"])
    ran(client, url, "crosstabs", rows=["satisfied"], cols=["north"])
    ran(client, url, "crosstabs", rows=["satisfied"], cols=["gender"])
    ran(client, url, "frequencies", vars=["north"])
    north, south = (client.post(f"{url}/output/group", json={"var": "region", "at": at}).json() for at in ("1", "2"))
    assert north["alike"] == [{"title": "Crosstabs", "var": "Region"}, {"title": "Crosstabs", "var": "In the North"}], "frequencies compare nothing"
    assert south["alike"] == [{"title": "Crosstabs", "var": "Region"}]
    assert client.post(f"{url}/output/group", json={"var": "satisfied", "at": "1"}).json()["title"].startswith("Clinic survey: ")


def test_a_refusal_is_the_same_for_every_group_so_it_is_said_once(study):
    s = study(pd.DataFrame({"g": ["a", "b"] * 20, "x": np.arange(40.0)}))
    said = set()
    for only in ("a", "b"):
        s.meta["filter"] = {"expr": f'g == "{only}"'}
        s.files.write_meta(s.meta)
        with pytest.raises(Problem) as e:
            s.run("anova_oneway", vars=["x"], by=["g"])
        said.add(str(e.value))
    assert len(said) == 1
