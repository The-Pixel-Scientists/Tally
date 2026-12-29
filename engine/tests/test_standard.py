# SPDX-License-Identifier: Apache-2.0
"""One table for the checks of an audit: the share of yes to each, and which come up to a standard."""
import numpy as np
import pandas as pd
import pytest

from conftest import data, run_shown
from tally_engine import chooser, procedures
from tally_engine.datasets import Problem
from tally_engine.procedures.standard import answers_and_none, the_yes_of

CHECKS = ["Allergies recorded", "Weight recorded", "Letter sent in two days"]


def audit(n: int = 60) -> pd.DataFrame:
    # 58 of 60, 42 of 60, and 45 of the 55 that it applied to
    return pd.DataFrame({
        "Ward": [f"Ward {'ABC'[i % 3]}" for i in range(n)],
        CHECKS[0]: ["No" if i < 2 else "Yes" for i in range(n)],
        CHECKS[1]: ["Yes" if i % 10 < 7 else "No" for i in range(n)],
        CHECKS[2]: ["N/A" if i < 5 else "No" if i < 15 else "Yes" for i in range(n)],
    })


@pytest.fixture
def opened(files):
    meta = files.adopt("Audit", audit(), {}, {"kind": "upload"}, dates=True)
    by = {v.get("label") or v["name"]: v["name"] for v in meta["variables"]}
    return files, meta, [by[c] for c in CHECKS], by["Ward"]


def blocks(result, kind):
    return [b for b in result["blocks"] if b["type"] == kind]


def words(result):
    return " ".join(b.get("text", "") for b in result["blocks"])


def run(opened, options=None, by=False, names=None):
    files, meta, checks, ward = opened
    return procedures.run("yes_share", {"slots": {"vars": names or checks, "by": [ward] if by else []}, "options": options or {}}, files, meta)


def test_a_line_for_each_check(opened):
    rows = blocks(result := run(opened), "table")[0]["rows"]
    assert [(r["yes"], r["n"], round(r["pct"], 1)) for r in rows] == [(58, 60, 96.7), (42, 60, 70.0), (45, 55, 81.8)]
    assert (round(rows[1]["lo"], 2), round(rows[1]["hi"], 2)) == (57.49, 80.10)          # Wilson's
    assert "“N/A”" in words(result)             # a check that did not apply is neither a yes nor a no
    assert "met" not in rows[0]


def test_which_come_up_to_the_standard(opened):
    result = run(opened, {"target": 85, "order": "low"})
    rows = blocks(result, "table")[0]["rows"]
    assert [(r["question"], r["met"]) for r in rows] == [(CHECKS[1], "Below"), (CHECKS[2], "Too close to say"), (CHECKS[0], "Met")]
    assert "1 of 3 comes up to the standard of 85%." in words(result)
    assert blocks(result, "chart")[0]["chart"]["ref"]["value"] == 85
    assert "All 3 come up to the standard of 60%." in words(run(opened, {"target": 60}))


def test_a_share_just_under_is_not_said_to_be_the_standard(files):
    df = pd.DataFrame({"Hands washed": ["Yes"] * 896 + ["No"] * 104})
    meta = files.adopt("Hands", df, {}, {"kind": "upload"}, dates=True)
    said = words(procedures.run("yes_share", {"slots": {"vars": [meta["variables"][0]["name"]]}, "options": {"target": 90}}, files, meta))
    assert "89.6%" in said and "(90%)" not in said


def test_side_by_side_for_groups(opened):
    table = blocks(result := run(opened, by=True), "table")[1]
    assert [c["label"] for c in table["columns"]][1:] == ["Ward A", "Ward B", "Ward C", "p, corrected"]
    df = audit()
    for r in table["rows"]:
        x = df[df[r["question"]] != "N/A"]
        assert [r[f"g{i}"] for i in range(3)] == pytest.approx([100 * (x.loc[x["Ward"] == f"Ward {w}", r["question"]] == "Yes").mean() for w in "ABC"])
    assert "do not differ" in words(result)


def test_the_lines_shown_give_the_same_shares(opened, capsys):
    files, meta, checks, _ward = opened
    run_shown(run(opened)["code"], files.read_frame(meta, checks))
    assert "58 60 96.6" in capsys.readouterr().out


@pytest.mark.parametrize("answers, yes", [
    ({"yes", "no"}, {"yes"}), ({"y", "n", "yes", "no"}, {"y", "yes"}), ({"met", "not met"}, {"met"}), ({"1", "0"}, {"1"}),
    ({"compliant", "non-compliant"}, {"compliant"}), ({"done", "not done"}, {"done"}), ({"1", "2"}, set()), ({"male", "female"}, set()),
])
def test_which_answer_is_the_yes(answers, yes):
    assert the_yes_of(answers) == yes


def test_what_was_not_looked_at_is_no_answer():
    assert answers_and_none({"yes", "no", "not assessed", "n/a"}) == ({"yes", "no"}, {"not assessed", "n/a"})
    assert answers_and_none({"checked", "not checked"}) == ({"checked", "not checked"}, set())


def test_what_is_no_yes_is_refused_in_words(files):
    meta = files.adopt("People", pd.DataFrame({"Sex": ["Male", "Female"] * 10, "Smokes": ["Yes", "No"] * 10, "Region": list("abcd") * 5}), {}, {"kind": "upload"}, dates=True)
    with pytest.raises(Problem, match="None of the answers"):
        procedures.run("yes_share", {"slots": {"vars": ["Sex"]}}, files, meta)
    with pytest.raises(Problem, match="not a yes or no question"):
        procedures.run("yes_share", {"slots": {"vars": ["Smokes", "Region"]}}, files, meta)


def test_the_guide_offers_it_for_three_or_more(opened):
    files, meta, checks, ward = opened
    for goal, slots in (("describe", {"vars": checks}), ("describe", {"vars": checks, "by": [ward]}), ("groups", {"outcome": checks, "groups": [ward]})):
        first = chooser.suggest_tried(files, meta, goal, slots)[0]
        assert first["procedure"] == "yes_share" and first["best"]
        assert first["ask"]["option"] == "target" and first["ask"]["optional"]
        assert procedures.run("yes_share", {"slots": first["slots"], "options": first["options"]}, files, meta)["blocks"]
    assert chooser.suggest_tried(files, meta, "describe", {"vars": checks[:2]})[0]["procedure"] != "yes_share"


def test_the_guide_leaves_ratings_and_choices_alone(files):
    rng = np.random.default_rng(4)
    df = pd.DataFrame({f"q{i}": rng.integers(1, 6, 80) for i in range(4)} | {f"s{i}": rng.choice(["Tea", "Coffee"], 80) for i in range(3)})
    meta = files.adopt("Ratings", df, {}, {"kind": "upload"}, dates=True)
    for names in ([f"q{i}" for i in range(4)], [f"s{i}" for i in range(3)]):
        assert all(s["procedure"] != "yes_share" for s in chooser.suggest_tried(files, meta, "describe", {"vars": names}))


def test_each_check_is_judged_with_the_groups_alone(opened):
    """A check that few were asked is no reason to call the others few."""
    files, meta, checks, ward = opened
    df = audit()
    df.loc[12:, CHECKS[2]] = None
    meta = files.adopt("Audit two", df, {}, {"kind": "upload"}, dates=True)
    by = {v.get("label") or v["name"]: v["name"] for v in meta["variables"]}
    said = [c["text"] for c in chooser.cautions(files, meta, "groups", {"outcome": [by[c] for c in CHECKS], "groups": [by["Ward"]]})]
    assert not any("answer all of these" in s for s in said)


def test_wilsons_interval_as_r_gives_it(study):
    # prop.test(175, 600, correct = FALSE) and prop.test(483, 600, correct = FALSE)
    rows = study(data("study")).run("yes_share", {"target": 80}, vars=["satisfied", "event"]).table("Share answering")["rows"]
    assert [r["yes"] for r in rows] == [175, 483]
    assert [100 * x for x in (0.25671439, 0.32926965)] == pytest.approx([rows[0]["lo"], rows[0]["hi"]], abs=1e-5)
