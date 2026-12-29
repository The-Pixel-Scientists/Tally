"""Quit smoking: Yes, No, and Lost to follow up, which is no third answer."""
import pandas as pd
import pytest

from tally_engine import chooser, transforms

N = 40


def adopt(files, lost="Lost to follow up", called="Quit at 4 weeks", yes="Yes", no="No", **more):
    d = pd.DataFrame({"arm": ["App", "Usual"] * N, "quit": ([yes, no, yes, no, no, no, lost, yes] * N)[: 2 * N], "later": ([no, no, yes, no, no, lost, lost, yes] * N)[: 2 * N]})
    return files.adopt("quit", d, {"quit": {"label": called}, "later": {"label": "Quit at 52 weeks"}, **more}, {"kind": "upload"})


def said(files, meta, goal="groups", **slots):
    return next((c for c in chooser.cautions(files, meta, goal, slots or {"outcome": ["quit"], "groups": ["arm"]}) if c["kind"] == "neither_yes_nor_no"), None)


def done(files, meta, fix):
    return transforms.apply(files, meta["id"], fix["op"], {k: v for k, v in fix.items() if k != "op"})["meta"]


def test_those_lost_can_be_left_out_or_counted_as_no(files):
    meta = adopt(files)
    told = said(files, meta)
    assert told["text"].startswith("“Lost to follow up” is neither “Yes” nor “No”: nobody knows which it was. As it is, Quit at 4 weeks has a third answer, given by 10 of 80 cases. ")
    assert (told["fix_label"], told["or"]["fix_label"]) == ("Leave them out", "Count them as “No”")
    after = done(files, meta, told["or"]["fix"])
    new, = told["or"]["fills"]["outcome"]
    assert files.read_frame(after)[new].value_counts().to_dict() == {"No": 50, "Yes": 30}
    assert next(v for v in after["variables"] if v["name"] == new)["label"] == "Quit at 4 weeks (Lost to follow up counted as No)" and said(files, after, outcome=[new], groups=["arm"]) is None
    again = said(files, after)
    assert "fix" not in again["or"] and again["or"]["fills"] == {"outcome": [new]}, "the variable made last time is there to use"
    assert said(files, done(files, after, told["fix"])) is None


def test_two_questions_are_seen_to_at_once(files):
    meta = adopt(files)
    told = said(files, meta, outcome=["quit", "later"], groups=["arm"])
    assert "Quit at 4 weeks and Quit at 52 weeks have a third answer, given by 10 of 80 cases in the first." in told["text"]
    after = done(files, meta, told["or"]["fix"])
    assert set(told["or"]["fills"]["outcome"]) <= {v["name"] for v in after["variables"]}
    assert said(files, meta, "repeated", measures=["quit", "later"])["or"]["fills"]["measures"] == told["or"]["fills"]["outcome"]


@pytest.mark.parametrize("lost", ["LTFU", "Withdrew", "Not known", "not recorded", "Pending", "Did not attend", "Lost to F/U"])
def test_why_nobody_knows(files, lost):
    assert said(files, adopt(files, lost))


@pytest.mark.parametrize("lost, more", [("Don't know", {}), ("Maybe", {}), ("Not sure", {}), ("Withdrew", {"yes": "Passed", "no": "Merit"})])
def test_what_somebody_answered_stays_an_answer(files, lost, more):
    assert said(files, adopt(files, lost, **more)) is None


def test_nobody_lost_is_counted_as_alive(files):
    told = said(files, adopt(files, called="Died within a year"))
    assert "or" not in told and told["text"].endswith("Leave those cases out, and say how many there were.")
