"""A survey as its own program hands it out, with its maker's trials and the responses that stopped part way."""

import pytest
from tally_engine import quality, transforms
from tally_engine.procedures import run

pd = pytest.importorskip("pandas")


def survey(n=60, **more):
    return pd.DataFrame({"StartDate": pd.date_range("2026-11-01", periods=n, freq="h"), "Status": ["Survey Preview"] * 3 + ["IP Address"] * (n - 3), "Progress": [40.0 if i % 10 == 5 else 100.0 for i in range(n)],
                         "Finished": [0.0 if i % 10 == 5 else 1.0 for i in range(n)], "ResponseId": [f"R_{i:04d}" for i in range(n)], "Q1": [1.0 + i % 5 for i in range(n)], **more})


def found(files, df, name="survey"):
    meta = files.adopt(name, df, {}, {"kind": "upload"})
    return meta, {f["id"]: f for f in quality.check(meta, files.read_frame(meta))["findings"]}


def test_trials_and_unfinished_responses_can_be_left_out_one_after_the_other(files):
    meta, said = found(files, survey())
    assert said["trial_answers"]["cases"] == 3 and said["part_way"]["cases"] == 6
    meta = transforms.apply(files, meta["id"], "select", said["trial_answers"]["fix"]["args"])["meta"]
    again = {f["id"]: f for f in quality.check(meta, files.read_frame(meta))["findings"]}
    assert "trial_answers" not in again and again["part_way"]["fix"]["args"]["expr"] == '(Status <> "Survey Preview") and Finished = 1'
    meta = transforms.apply(files, meta["id"], "select", again["part_way"]["fix"]["args"])["meta"]
    assert "part_way" not in {f["id"] for f in quality.check(meta, files.read_frame(meta))["findings"]}
    out = run("descriptives", {"slots": {"vars": ["Q1"]}, "options": {}}, files, meta)
    assert any("over 51 cases" in b["text"] for b in out["blocks"] if b["type"] == "sentence")


def test_partial_beside_complete_and_progress_alone(files):
    df = pd.DataFrame({"Response ID": range(1, 41), "Time Started": pd.date_range("2026-11-01", periods=40, freq="h"), "Date Submitted": pd.date_range("2026-11-01", periods=40, freq="h"), "Status": ["Partial" if i % 8 == 3 else "Complete" for i in range(40)], "Q": [i % 5 for i in range(40)]})
    assert found(files, df)[1]["part_way"]["fix"]["args"]["expr"] == 'Status <> "Partial"'
    assert found(files, survey().drop(columns=["Finished", "Status"]).assign(**{"Recorded Date": "x"}))[1]["part_way"]["fix"]["args"]["expr"] == "Progress = 100"


def test_a_list_of_jobs_that_are_not_done_is_no_survey(files):
    jobs = pd.DataFrame({"Task": [f"Job {i}" for i in range(40)], "Status": ["Incomplete" if i % 4 else "Complete" for i in range(40)], "Progress": [100 if i % 4 == 0 else 30 for i in range(40)], "Hours": [i % 7 for i in range(40)]})
    assert not {"trial_answers", "part_way"} & set(found(files, jobs)[1])
