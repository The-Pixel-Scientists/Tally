"""The Python script a person can download with a result (tally_engine/replay.py).

conftest.py already runs every analysis the other tests use a second time
from the script's inputs and holds the two results to each other. These
tests are of the script itself, end to end, as a person meets it: it comes
with the result, it runs on its own with the data downloaded from the page,
it gives the page's figures, and nothing a person has named can break it."""

import ast
import json
import os
import runpy
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from conftest import same_figures, data
from tally_engine import replay
from test_engine import ME, client, upload  # noqa: F401  (client is a fixture)

ENGINE = str(Path(__file__).resolve().parent.parent)    # the folder that holds tally_engine

READ_AS = [
    {"op": "variable", "name": "gender", "label": "Gender", "measure": "nominal", "values": {"1": "Women", "2": "Men"}},
    {"op": "variable", "name": "worry", "label": "Worry about severe weather", "measure": "ordinal", "values": {"1": "Not worried", "2": "Somewhat worried", "3": "Very worried"}, "missing": [3]},
    {"op": "select", "expr": "age >= 30"},
    {"op": "weight", "var": "wt"},
]
RUNS = [
    ("frequencies", {"slots": {"vars": ["region", "worry"]}}),
    ("ttest_independent", {"slots": {"vars": ["score1"], "by": ["gender"]}}),
    ("crosstabs", {"slots": {"rows": ["worry"], "cols": ["gender"]}}),
    ("regression_linear", {"slots": {"dependent": ["score1"], "covariates": ["age", "income"], "factors": ["region"]}}),
    ("regression_logistic", {"slots": {"dependent": ["satisfied"], "covariates": ["age"], "factors": ["gender"]}}),
    ("kmeans", {"slots": {"vars": ["q1", "q2", "q3"]}, "options": {"k": 3, "seed": 7}}),
    ("mediation", {"slots": {"x": ["age"], "m": ["q1"], "y": ["score1"]}, "options": {"samples": 300, "seed": 4}}),
    ("kaplan_meier", {"slots": {"time": ["time"], "event": ["event"], "by": ["gender"]}}),
]


def prepared(client, changes=READ_AS):
    f = upload(client, data("study"), "Clinic survey 2026.csv")
    for change in changes:
        assert client.post(f"/files/{f['id']}/transform", json=change, headers=ME).status_code == 200, change
    return f["id"]


def keep_data(client, fid: str, folder: Path, fmt: str = "parquet") -> Path:
    got = client.get(f"/files/{fid}/download?format={fmt}", headers=ME)
    assert got.status_code == 200, got.text
    name = got.headers["content-disposition"].split('filename="')[1].rstrip('"')
    path = folder / name
    path.write_bytes(got.content)
    return path


def same(a, b) -> bool:
    return same_figures(a, b) is None


def test_every_result_comes_with_a_script_that_gives_its_figures(client, tmp_path, monkeypatch):
    fid = prepared(client)
    keep_data(client, fid, tmp_path)
    monkeypatch.setenv("TALLY_ENGINE", ENGINE)
    for procedure, spec in RUNS:
        r = client.post(f"/files/{fid}/run", json={"procedure": procedure, "spec": spec}, headers=ME)
        assert r.status_code == 200, (procedure, r.text)
        result = r.json()["result"]
        script = result["script"]
        assert 'Path(__file__).with_name("Clinic survey 2026.parquet")' in script and f"replay(DATA, READING, {procedure!r}" in script
        assert result["reading"]["weight"] == "wt" and result["reading"]["filter"] == "age >= 30"
        assert {"wt", "age"} <= set(result["reading"]["variables"]), "the weight and the filter's variable are part of how the file was read"
        path = tmp_path / f"{procedure}.py"
        path.write_text(script, encoding="utf-8")
        again = runpy.run_path(str(path))["result"]
        assert same(again.result["blocks"], result["blocks"]), f"{procedure}: the script's figures are not the page's"
        assert again.title == result["title"] and again.title in again.text()
    kept = client.get(f"/files/{fid}/output", headers=ME).json()["results"]
    assert [bool(x.get("script")) for x in kept] == [True] * len(RUNS), "the script is kept with the result"


def test_the_script_runs_on_its_own(client, tmp_path):
    """A fresh Python, started inside a copy of the repository, with the
    script and the data in a folder of the person's own."""
    fid = prepared(client)
    keep_data(client, fid, tmp_path)
    result = client.post(f"/files/{fid}/run", json={"procedure": "ttest_independent", "spec": {"slots": {"vars": ["score1"], "by": ["gender"]}}}, headers=ME).json()["result"]
    path = tmp_path / "t test.py"
    path.write_text(result["script"], encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k != "TALLY_ENGINE"}
    ran = subprocess.run([sys.executable, str(path)], capture_output=True, text=True, cwd=str(Path(ENGINE) / "tests"), env=env, timeout=300)
    assert ran.returncode == 0, ran.stderr[-2000:]
    sentence = [b["text"] for b in result["blocks"] if b["type"] == "sentence" and not b.get("plain")][0]
    assert " ".join(sentence.split()) in " ".join(ran.stdout.split()), "the finding is printed in the page's own words"
    assert "Design-based t-test" in ran.stdout and "Women" in ran.stdout
    # Away from the repository it says where the engine is to be found; without the data, where to get it.
    # (-S: no site-packages, so an installed tally_engine cannot be found either)
    lost = subprocess.run([sys.executable, "-S", str(path)], capture_output=True, text=True, cwd=str(tmp_path), env=env, timeout=120)
    assert lost.returncode != 0 and "engine was not found" in lost.stderr
    (tmp_path / "Clinic survey 2026.parquet").unlink()
    bare = subprocess.run([sys.executable, str(path)], capture_output=True, text=True, cwd=str(tmp_path), env={**env, "TALLY_ENGINE": ENGINE}, timeout=120)
    assert bare.returncode != 0 and "choose Download and then Parquet" in bare.stderr


def test_the_zip_runs_away_from_the_repository(client, tmp_path):
    """The script zipped with the engine it runs on: unpacked in a folder of
    the person's own, nowhere near the repository, with the data put beside
    it, a fresh Python prints the page's finding."""
    import io
    import zipfile

    fid = prepared(client)
    result = client.post(f"/files/{fid}/run", json={"procedure": "ttest_independent", "spec": {"slots": {"vars": ["score1"], "by": ["gender"]}}}, headers=ME).json()["result"]
    got = client.post(f"/files/{fid}/output/export", json={"format": "pyzip", "only": result["id"]}, headers=ME)
    assert got.status_code == 200 and got.headers["content-type"] == "application/zip", got.text[:300]
    assert got.headers["content-disposition"] == 'attachment; filename="Clinic survey 2026 Independent-samples t-test.zip"'
    z = zipfile.ZipFile(io.BytesIO(got.content))
    names, top = z.namelist(), "Clinic survey 2026 Independent-samples t-test"
    assert f"{top}/{top}.py" in names and f"{top}/README.txt" in names and f"{top}/tally_engine/replay.py" in names and f"{top}/tally_engine/procedures/compare.py" in names
    # The service's own parts stay behind, and so does anything that is not the engine's code.
    assert not [n for n in names if n.endswith(("app.py", "export.py", "quality.py", "transforms.py", "chooser.py", ".md", ".pyc"))]
    assert "Apache License" in z.read(f"{top}/tally_engine/LICENSE").decode(), "whoever is handed the engine is handed its licence"
    needs = z.read(f"{top}/requirements.txt").decode().split()
    assert [n.split("==")[0] for n in needs] == list(replay.NEEDS) and all("==" in n for n in needs), "each library at the version the service runs"
    assert not any(word in " ".join(needs) for word in ("fastapi", "uvicorn"))
    readme = z.read(f"{top}/README.txt").decode()
    assert "pip install -r requirements.txt" in readme and 'save it in' in readme and '"Clinic survey 2026.parquet"' in readme and "The data is not in this folder" in readme
    text = z.read(f"{top}/{top}.py").decode()
    assert 'beside the "tally_engine" folder it came with' in text and "pip install -r requirements.txt" in text and "pip install ." not in text
    ast.parse(text)
    for name in names:                  # nothing of the data but what the script already says: no value, no file of it
        assert not name.endswith((".parquet", ".csv", ".sav"))
    away = tmp_path / "somewhere else"
    z.extractall(away)
    keep_data(client, fid, away / top)
    env = {k: v for k, v in os.environ.items() if k not in ("TALLY_ENGINE", "PYTHONPATH")}
    ran = subprocess.run([sys.executable, f"{top}.py"], capture_output=True, text=True, cwd=str(away / top), env=env, timeout=300)
    assert ran.returncode == 0, ran.stderr[-2000:]
    sentence = [b["text"] for b in result["blocks"] if b["type"] == "sentence" and not b.get("plain")][0]
    assert " ".join(sentence.split()) in " ".join(ran.stdout.split()), "the finding is printed in the page's own words"
    # Every saved result in one zip, when none is named.
    client.post(f"/files/{fid}/run", json={"procedure": "frequencies", "spec": {"slots": {"vars": ["region"]}}}, headers=ME)
    both = client.post(f"/files/{fid}/output/export", json={"format": "pyzip"}, headers=ME)
    whole = zipfile.ZipFile(io.BytesIO(both.content))
    assert "result_2 = replay(" in whole.read("Clinic survey 2026 output/Clinic survey 2026 output.py").decode()


def test_a_split_file_and_a_changed_weight_are_part_of_the_script(client, tmp_path, monkeypatch):
    fid = prepared(client)
    monkeypatch.setenv("TALLY_ENGINE", ENGINE)
    url = f"/files/{fid}/run"
    one = client.post(url, json={"procedure": "descriptives", "spec": {"slots": {"vars": ["score1", "income"]}}}, headers=ME).json()["result"]
    client.post(f"/files/{fid}/transform", json={"op": "split", "vars": ["gender"]}, headers=ME)
    client.post(f"/files/{fid}/transform", json={"op": "weight", "var": None}, headers=ME)
    two = client.post(url, json={"procedure": "descriptives", "spec": {"slots": {"vars": ["score1", "income"]}}}, headers=ME).json()["result"]
    three = client.post(url, json={"procedure": "correlations", "spec": {"slots": {"vars": ["score1", "income"]}}}, headers=ME).json()["result"]
    four = client.post(url, json={"procedure": "correlations", "spec": {"slots": {"vars": ["q1", "q2", "q3"]}}}, headers=ME).json()["result"]
    assert two["reading"]["split"] == ["gender"] and two["reading"]["weight"] is None and not same(one["blocks"], two["blocks"])
    keep_data(client, fid, tmp_path)
    # All four as one download: each run again as the file was being read when it was first run.
    got = client.post(f"/files/{fid}/output/export", json={"format": "py"}, headers=ME)
    assert got.status_code == 200 and got.headers["content-type"].startswith("text/x-python") and 'filename="Clinic survey 2026 output.py"' in got.headers["content-disposition"]
    text = got.content.decode("utf-8")
    assert [text.count(f"READING_{i} = ") for i in (1, 2, 3, 4)] == [1, 1, 1, 0], "a reading two results share is written once"
    assert text.index("# 1. Descriptives") < text.index("# 2. Descriptives") < text.index("# 3. ")
    path = tmp_path / "all.py"
    path.write_text(text, encoding="utf-8")
    ran = runpy.run_path(str(path))
    for name, result in (("result_1", one), ("result_2", two), ("result_3", three), ("result_4", four)):
        assert same(ran[name].result["blocks"], result["blocks"]), name
    # One result alone, named for it.
    single = client.post(f"/files/{fid}/output/export", json={"format": "py", "only": three["id"]}, headers=ME)
    assert single.content.decode("utf-8") == three["script"] and "Correlations.py" in single.headers["content-disposition"]


def test_the_design_goes_into_the_script_without_its_value_labels(client, tmp_path, monkeypatch):
    """The strata, the clusters and the weight are read for their codes alone. On a file of several pooled survey waves
    each country in each wave is a stratum with a label of its own, which made a script for one frequency
    table 600 lines long."""
    regions = {"1": "North", "2": "South", "3": "East", "4": "West"}
    fid = prepared(client, [
        {"op": "variable", "name": "region", "label": "Region", "measure": "nominal", "values": regions, "missing": [4]},
        {"op": "variable", "name": "clinic", "label": "Clinic", "measure": "nominal", "values": {str(i): f"Clinic {i}" for i in range(1, 31)}},
        {"op": "variable", "name": "gender", "label": "Gender", "measure": "nominal", "values": {"1": "Women", "2": "Men"}},
        {"op": "weight", "var": "wt", "kind": "survey", "strata": "region", "cluster": "clinic"},
    ])
    monkeypatch.setenv("TALLY_ENGINE", ENGINE)
    url = f"/files/{fid}/run"
    plain = client.post(url, json={"procedure": "frequencies", "spec": {"slots": {"vars": ["gender"]}, "options": {"ci": True}}}, headers=ME).json()["result"]
    told = plain["reading"]["variables"]
    assert plain["reading"]["design"] == {"kind": "survey", "strata": "region", "cluster": "clinic"}
    assert told["region"] == {"type": "number", "measure": "nominal", "label": "Region", "missing": [4], "decimals": 0}, "what decides which cases count is kept"
    assert "values" not in told["clinic"] and "values" not in told["wt"] and told["gender"]["values"] == {"1": "Women", "2": "Men"}
    assert "North" not in plain["script"] and "Clinic 7" not in plain["script"] and "Women" in plain["script"]
    # A variable the result shows keeps its labels, whatever else it is: here the strata are also the columns.
    shown = client.post(url, json={"procedure": "crosstabs", "spec": {"slots": {"rows": ["gender"], "cols": ["region"]}}}, headers=ME).json()["result"]
    assert shown["reading"]["variables"]["region"]["values"] == regions and "values" not in shown["reading"]["variables"]["clinic"]
    # So do the variables a file is split by.
    client.post(f"/files/{fid}/transform", json={"op": "split", "vars": ["clinic"]}, headers=ME)
    split = client.post(url, json={"procedure": "descriptives", "spec": {"slots": {"vars": ["score1"]}}}, headers=ME).json()["result"]
    assert split["reading"]["variables"]["clinic"]["values"]["7"] == "Clinic 7" and "values" not in split["reading"]["variables"]["region"]
    # Each script still gives the page's figures, from Parquet (which carries the labels) and from CSV (which carries none).
    for fmt in ("parquet", "csv"):
        folder = tmp_path / fmt
        folder.mkdir()
        kept = keep_data(client, fid, folder, fmt)
        for result in (plain, shown, split):
            again = replay.replay(kept, result["reading"], result["procedure"], result["spec"])
            assert same(again.result["blocks"], result["blocks"]), (fmt, result["procedure"])


def test_an_analysis_with_no_file_has_a_script_with_no_data(client, tmp_path, monkeypatch):
    monkeypatch.setenv("TALLY_ENGINE", ENGINE)
    result = client.post("/run", json={"procedure": "power", "spec": {"options": {"test": "ttest_ind", "solve": "n", "effect": 0.5, "power": 0.8}}}, headers=ME).json()["result"]
    assert "DATA" not in result["script"] and "replay(None, None, 'power'" in result["script"] and "reading" not in result
    path = tmp_path / "power.py"
    path.write_text(result["script"], encoding="utf-8")
    assert same(runpy.run_path(str(path))["result"].result["blocks"], result["blocks"])


def test_a_csv_will_do_where_every_variable_is_a_number(client, tmp_path):
    fid = prepared(client)
    result = client.post(f"/files/{fid}/run", json={"procedure": "anova_oneway", "spec": {"slots": {"vars": ["score1"], "by": ["region"]}}}, headers=ME).json()["result"]
    csv = keep_data(client, fid, tmp_path, "csv")
    again = replay.replay(csv, result["reading"], result["procedure"], result["spec"])
    assert same(again.result["blocks"], result["blocks"])
    titles = [t for t, _ in again.tables()]
    assert titles and all(isinstance(frame, pd.DataFrame) and len(frame) for _, frame in again.tables())


def test_a_workbook_will_do_though_it_has_other_sheets(client, tmp_path):
    fid = prepared(client)
    result = client.post(f"/files/{fid}/run", json={"procedure": "anova_oneway", "spec": {"slots": {"vars": ["score1"], "by": ["region"]}}}, headers=ME).json()["result"]
    book = keep_data(client, fid, tmp_path, "xlsx")
    assert pd.ExcelFile(book).sheet_names == ["Data", "Variables"]
    assert same(replay.replay(book, result["reading"], result["procedure"], result["spec"]).result["blocks"], result["blocks"])
    data = pd.read_excel(book, sheet_name="Data")
    with pd.ExcelWriter(book) as w:
        pd.DataFrame({"town": ["A", "B"], "people": [1, 2]}).to_excel(w, index=False, sheet_name="Towns")
        data.to_excel(w, index=False, sheet_name="Survey")
    assert same(replay.replay(book, result["reading"], result["procedure"], result["spec"]).result["blocks"], result["blocks"])


def test_text_that_looks_like_numbers_is_read_as_the_page_read_it(tmp_path):
    """From a CSV, "007" comes back as 7. The script says what kind each
    variable was, so it is put back; a Parquet copy never loses it."""
    rng = np.random.default_rng(1)
    df = pd.DataFrame({"code": rng.choice(["007", "010", "100"], 200), "y": rng.normal(size=200)})
    from tally_engine.datasets import Files, adopt_frame
    from tally_engine.procedures import run
    from tally_engine.storage import LocalStore

    files = Files(LocalStore(tmp_path / "store"))
    frame, variables = adopt_frame(df)
    meta = files.create("Codes", frame, {v["name"]: v for v in variables})
    result = run("means", {"slots": {"vars": ["y"], "by": ["code"]}}, files, meta)
    assert result["reading"]["variables"]["code"]["type"] == "text"
    exact = tmp_path / "Codes.parquet"
    frame.to_parquet(exact)
    assert same(replay.replay(exact, result["reading"], "means", result["spec"]).result["blocks"], result["blocks"])
    loose = tmp_path / "Codes.csv"
    frame.to_csv(loose, index=False)
    from_csv = replay.replay(loose, result["reading"], "means", result["spec"]).result
    assert [b["type"] for b in from_csv["blocks"]] == [b["type"] for b in result["blocks"]], "it still runs, with the codes as text"
    assert "100" in json.dumps(from_csv["blocks"])


def test_nothing_a_person_has_named_can_break_the_script(client):
    nasty = 'He said "no" \'twice\' \\ and """left"""\nthen came back'
    fid = prepared(client, [
        {"op": "variable", "name": "gender", "label": nasty, "values": {"1": nasty, "2": '"""'}},
        {"op": "select", "expr": "age >= 30 & region != 9"},
    ])
    client.patch(f"/files/{fid}", json={"name": 'My "survey"; import os\n# \'\'\' 2026'}, headers=ME)
    result = client.post(f"/files/{fid}/run", json={"procedure": "frequencies", "spec": {"slots": {"vars": ["gender"]}}}, headers=ME).json()["result"]
    told = result["reading"]["variables"]["gender"]
    assert told["values"]["2"] == '"""' and "twice" in told["label"], "the awkward labels are part of what the script is told"
    for script in (result["script"], replay.script([{**result, "title": 'Counts """\n    import shutil  # \\'}], 'x"\n"; import shutil')):
        tree = ast.parse(script)                                 # it is still a Python script
        assigned = {t.id: node.value for node in tree.body if isinstance(node, ast.Assign) for t in node.targets if isinstance(t, ast.Name)}
        assert ast.literal_eval(assigned["READING"]) == result["reading"], "what it says of the file is what the page knew, to the letter"
        imported = sorted({getattr(n, "module", None) or n.names[0].name for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))})
        assert imported == ["importlib.util", "os", "pathlib", "sys", "tally_engine.replay"], "nothing the person typed became code"
        calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "replay"]
        assert len(calls) == 1 and ast.literal_eval(calls[0].args[2]) == "frequencies"
        named = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "with_name"][0]
        assert set(ast.literal_eval(named.args[0])) <= set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 ._()-")


def test_the_script_says_which_code_made_it(tmp_path, monkeypatch):
    run = {"title": "Frequencies", "procedure": "frequencies", "spec": {"slots": {"vars": ["a"]}, "options": {}}, "at": "2026-12-08T10:00:00Z",
           "reading": {"weight": None, "filter": None, "split": [], "variables": {"a": {"type": "number", "measure": "nominal", "decimals": 0}}}}
    plain = replay.script([run], "A file")
    assert "Written by Tally on 8 December 2026." in plain and "no commit was recorded" in plain
    monkeypatch.setattr(replay, "version", lambda: "0123456789abcdef0123456789abcdef01234567")
    stamped = replay.script([run], "A file")
    assert "commit 0123456789abcdef0123456789abcdef01234567 of The-Pixel-Scientists/Tally." in stamped
    for text in (plain, stamped):
        compile(text, "script.py", "exec")
        assert chr(0x2014) not in text and "Keep it out of any repository" in text
    with pytest.raises(Exception):
        replay.script([], "A file")


def script_metadata(text: str) -> dict:
    """The script's PEP 723 block, read as the specification's own
    reference code reads it."""
    import re
    import tomllib

    found = [m for m in re.finditer(r"(?m)^# /// (?P<type>[a-zA-Z0-9-]+)$\s(?P<content>(^#(| .*)$\s)+)^# ///$", text) if m.group("type") == "script"]
    assert len(found) == 1
    content = "".join(line[2:] if line.startswith("# ") else line[1:] for line in found[0].group("content").splitlines(keepends=True))
    return tomllib.loads(content)


def test_the_script_says_what_it_needs_so_uv_can_run_it(monkeypatch):
    """uv run reads the script's own list of what it needs (PEP 723). Every
    script pins the analyses' libraries; one from a release also names the
    engine at its commit, so uv fetches that very version; one zipped with
    the engine does not need to."""
    run = {"title": "Frequencies", "procedure": "frequencies", "spec": {"slots": {"vars": ["a"]}, "options": {}}, "at": "2026-12-08T10:00:00Z",
           "reading": {"weight": None, "filter": None, "split": [], "variables": {"a": {"type": "number", "measure": "nominal", "decimals": 0}}}}
    plain = script_metadata(replay.script([run], "A file"))
    assert plain["requires-python"] == ">=3.12,<3.13"
    assert [d.split("==")[0] for d in plain["dependencies"]] == list(replay.NEEDS) and all("==" in d for d in plain["dependencies"])
    monkeypatch.setattr(replay, "version", lambda: "0123456789abcdef0123456789abcdef01234567")
    released = script_metadata(replay.script([run], "A file"))
    assert released["dependencies"][-1] == "tally-engine @ git+https://github.com/The-Pixel-Scientists/Tally@0123456789abcdef0123456789abcdef01234567#subdirectory=engine"
    zipped = script_metadata(replay.script([run], "A file", bundled=True))
    assert not any("tally-engine" in d for d in zipped["dependencies"])
    text = replay.script([run], "A file", bundled=True)
    assert "uv run" in text and "pip install -r requirements.txt" in text
    ast.parse(text)


def test_a_script_is_held_to_twelve_figures_and_every_word():
    """Run again, the same sums may differ in the last figure or two when
    the processor adds in another order (an Intel Mac, #118); anything more
    is a different answer, and so is any change of words or shape."""
    page = [{"type": "table", "rows": [{"hi": 2.5113921460198427, "n": 40, "label": "Wales"}], "text": "p = 0.032"}]
    assert same(page, [{"type": "table", "rows": [{"hi": 2.5113921460198423, "n": 40, "label": "Wales"}], "text": "p = 0.032"}])
    for other in ([{"type": "table", "rows": [{"hi": 2.5113921460, "n": 40, "label": "Wales"}], "text": "p = 0.032"}],
                  [{"type": "table", "rows": [{"hi": 2.5113921460198427, "n": 41, "label": "Wales"}], "text": "p = 0.032"}],
                  [{"type": "table", "rows": [{"hi": 2.5113921460198427, "n": 40, "label": "Wales"}], "text": "p = 0.033"}],
                  [{"type": "table", "rows": [{"hi": 2.5113921460198427, "n": 40.0, "label": "Wales"}], "text": "p = 0.032"}],
                  [{"type": "table", "rows": [], "text": "p = 0.032"}]):
        assert not same(page, other), other


def test_a_p_value_far_out_in_the_tail_has_the_room_that_its_z_has():
    """An Intel Mac's two runs of one count model gave a z alike to 13 figures, and so a p alike to 11."""
    assert same_figures({"p": 2.795257799146516e-10}, {"p": 2.795257799158938e-10}) is None and same_figures({"z": 2.795257799146516e-10}, {"z": 2.795257799158938e-10})
    assert same_figures({"p": 2.795257799e-10}, {"p": 2.795257800e-10}) and same_figures({"p": 0.51234567890123}, {"p": 0.51234567890345})
