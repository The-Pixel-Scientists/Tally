"""Equivalence tests, checked against R's one-sided t-tests and survey
(tests/reference/make_equivalence_reference.R)."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from conftest import Study, data
from test_compare import KNOWN, close
from tally_engine import chooser
from tally_engine.datasets import Problem

R = json.loads((Path(__file__).parent / "reference" / "equivalence_reference.json").read_text())
GROUPS = {"vars": ["score1"], "by": ["gender"]}
PAIR = {"first": ["score1"], "second": ["score2"]}


@pytest.fixture()
def s(study):
    return study(data("study"), known=KNOWN)


def held(out, r):
    low, high, any_ = out.table("Tests against")["rows"]
    row = out.table("Difference and margin")["rows"][0]
    for ours, theirs in ((low["t"], "t_low"), (low["p"], "p_low"), (high["t"], "t_high"), (high["p"], "p_high"), (low["df"], "df"), (any_["p"], "p_any"),
                         (row["lo"], "lo"), (row["hi"], "hi"), (row["margin"], "m")):
        close(ours, r[theirs])
    c = out.charts()[0]
    assert (c["band"]["lo"], c["band"]["hi"], c["level"]) == (-row["margin"], row["margin"], 90) and c["ref"]["value"] == 0
    assert (c["rows"][0]["est"], c["rows"][0]["lo"], c["rows"][0]["hi"]) == (row["diff"], row["lo"], row["hi"])


def test_two_groups_and_pairs_match_r(s):
    held(s.run("equivalence_independent", {"margin": 3, "units": "raw"}, vars=["score1"], by=["gender"]), R["groups_raw"])
    held(s.run("equivalence_independent", {"margin": 0.2}, **GROUPS), R["groups_sd"])
    held(s.run("equivalence_paired", {"margin": 2, "units": "raw"}, first=["score1"], second=["score2"]), R["paired_raw"])
    held(s.run("equivalence_paired", {"margin": 0.3}, **PAIR), R["paired_sd"])
    row = s.run("equivalence_independent", {"margin": 0.5, "level": "0.025"}, **GROUPS).table("Difference and margin")["rows"][0]
    close(row["lo"], R["groups_95"]["lo"]); close(row["hi"], R["groups_95"]["hi"])


@pytest.mark.parametrize("kind, design", [("weighted", None), ("clustered", {"kind": "survey", "strata": "region", "cluster": "clinic"})])
def test_with_a_weight_on_they_match_survey(study, kind, design):
    s = study(data("study"), known=KNOWN, weight="wt", **({"design": design} if design else {}))
    held(s.run("equivalence_independent", {"margin": 3, "units": "raw"}, **GROUPS), R[f"groups_{kind}"])
    held(s.run("equivalence_paired", {"margin": 2, "units": "raw"}, **PAIR), R[f"paired_{kind}"])


# The difference is -2.78 (90% interval -3.91 to -1.65), first group minus second.
@pytest.mark.parametrize("side, margin, plain, formal, headline", [
    ("both", 4, "but it is small enough to count as the same, going by the 4.00 you allowed", "were equivalent within a margin of 4.00", "are close enough to count as the same on score1"),
    ("both", 3, "This does not show that they are the same: the gap could be as big as 3.91, and you allowed 3.00", "were not shown to be equivalent", "could be bigger than the margin"),
    ("both", 1, "bigger than the 1.00 you allowed, so they do not count as the same", "differed by more than the margin of 1.00", "differ by more than the margin"),
    ("lower", 4, "“Women” is not lower than “Men” by more than the 4.00", "was not lower than", "is not lower than"),
    ("lower", 3, "it could be lower by as much as 3.91", "was not shown to be no lower than", "could be lower than"),
    ("lower", 1, "“Women” was lower than “Men” by more than the 1.00", "was lower than", "is lower than"),
    ("higher", 1, "“Women” is not higher than “Men” by more than the 1.00", "was not higher than", "is not higher than"),
])
def test_the_words_follow_the_interval_and_the_margin(s, side, margin, plain, formal, headline):
    out = s.run("equivalence_independent", {"margin": margin, "units": "raw", "side": side}, **GROUPS)
    assert plain in out.plain()[0] and formal in out.sentences()[0] and headline in out.charts()[0]["headline"]
    assert not any(word in out.plain()[0] for word in ("p =", "p <", "CI", "df"))
    assert ("wholly outside the margin" in out.sentences()[0]) == (margin == 1 and side != "higher")
    assert len(out.table("Tests against")["rows"]) == (3 if side == "both" else 2)
    band = out.charts()[0]["band"]
    assert (band["lo"], band["hi"]) == {"both": (-margin, margin), "lower": (-margin, None), "higher": (None, margin)}[side]


def test_swapping_the_groups_turns_the_question_round(s):
    a = s.run("equivalence_independent", {"margin": 3, "units": "raw", "side": "lower"}, **GROUPS).table("Tests against")["rows"][0]
    b = s.run("equivalence_independent", {"margin": 3, "units": "raw", "side": "higher", "group1": "Men", "group2": "Women"}, **GROUPS).table("Tests against")["rows"][0]
    close(a["p"], b["p"]); close(a["t"], -b["t"])


def test_a_small_margin_is_not_written_as_nought(study):
    rng = np.random.default_rng(2)
    df = pd.DataFrame({"share": rng.normal(0.01, 0.002, 200), "arm": ["a", "b"] * 100})
    out = study(df).run("equivalence_independent", {"margin": 0.002, "units": "raw"}, vars=["share"], by=["arm"])
    assert "the 0.0020 you allowed" in out.plain()[0] and out.charts()[0]["decimals"] == 4


def test_the_margin_is_written_as_typed_and_never_like_the_end_it_is_judged_by(s):
    out = s.run("equivalence_independent", {"margin": 4.125, "units": "raw"}, **GROUPS)
    assert "the 4.125 you allowed" in out.plain()[0] and "margin of 4.125" in out.sentences()[0] and out.charts()[0]["band"]["label"] == "Margin: −4.125 to 4.125"
    far = -out.table("Difference and margin")["rows"][0]["lo"]
    for units, size in (("raw", 1), ("sd", out.table("Difference and margin")["rows"][0]["d"] / out.table("Difference and margin")["rows"][0]["diff"])):
        out = s.run("equivalence_independent", {"margin": (far - 0.002) * size, "units": units}, **GROUPS)
        said = out.plain()[0]
        reached, rest = said.split("as big as ")[1].split(", and you allowed ")
        assert reached not in rest and float(reached) > out.table("Difference and margin")["rows"][0]["margin"]


def test_what_cannot_be_tested_is_said(study, s):
    for bad in ({"margin": 0}, {"margin": -1}, {"margin": None}, {"margin": ""}, {}):       # and none is ever filled in for the person (#346)
        with pytest.raises(Problem, match="a number above zero"):
            s.run("equivalence_paired", bad, **PAIR)
    with pytest.raises(Problem, match="Name both groups to compare, or neither: only “North” is named, and Region has 4 groups"):
        s.run("equivalence_independent", {"margin": 1, "group1": "North"}, vars=["score1"], by=["region"])
    first = lambda **o: s.run("equivalence_independent", {"margin": 1, **o}, **GROUPS).table("Difference and margin")["rows"][0]["diff_of"]
    assert first(group1="Women") == first(group2="Men") == "“Women” minus “Men”" and first(group2="Women") == first(group1="Men") == "“Men” minus “Women”", "one of two names both"
    with pytest.raises(Problem, match="two different variables"):
        s.run("equivalence_paired", {"margin": 1}, first=["score1"], second=["score1"])
    df = pd.DataFrame({"same": [1.0, 2.0] * 6, "lone": [1.0] + [np.nan] * 11, "g": ["a", "b"] * 6})
    out = study(df, known={"same": {"measure": "scale"}, "lone": {"measure": "scale"}}).run("equivalence_independent", {"margin": 1}, vars=["same"], by=["g"])
    assert "nothing for a test to work with" in out.notices()[0] and not out.tables()


def test_basic_offers_it_after_the_tests_of_a_difference(s):
    for got, proc, after in ((chooser.suggest(s.meta, "groups", {"outcome": ["score1"], "groups": ["gender"]}), "equivalence_independent", "ttest_independent"),
                             (chooser.suggest(s.meta, "repeated", {"measures": ["score1", "score2"]}), "equivalence_paired", "ttest_paired")):
        order = [x["procedure"] for x in got]
        assert order.index(after) < order.index(proc)


def test_basic_asks_for_the_margin_and_offers_a_start_in_words(s, study):
    """It used to run on half a standard deviation and say that the person
    had allowed it (#346)."""
    pick = lambda st, goal, proc, slots: next(x for x in chooser.suggest_tried(st.files, st.meta, goal, slots) if x["procedure"] == proc)
    got = pick(s, "groups", "equivalence_independent", {"outcome": ["score1"], "groups": ["gender"]})
    half = s.run("equivalence_independent", {"margin": 0.5}, **GROUPS).table("Difference and margin")["rows"][0]["margin"]
    assert "refused" not in got and got["options"] == {"units": "raw"}, "nothing is filled in"
    assert got["ask"]["option"] == "margin" and got["ask"]["start"] == pytest.approx(half, rel=0.05) and f"{got['ask']['start']:g} would be half" in got["ask"]["text"]
    got = pick(s, "repeated", "equivalence_paired", {"measures": ["score1", "score2"]})
    assert got["ask"]["start"] > 0 and "spread of the changes" in got["ask"]["text"]
    got = pick(s, "groups", "equivalence_independent", {"outcome": ["score1", "score2"], "groups": ["gender"]})
    assert got["options"] == {"units": "sd"} and got["ask"]["start"] == 0.5 and "in standard deviations" in got["ask"]["text"]


def test_a_margin_wider_than_a_large_difference_is_warned_of(files):
    """Three where everything is near a ten-thousandth: nothing could fail."""
    rng = np.random.default_rng(2)
    f = pd.DataFrame({"dose": (rng.normal(1.8e-5, 2.6e-6, 80)).round(9), "again": (rng.normal(1.8e-5, 2.6e-6, 80)).round(9), "arm": np.repeat([1.0, 2.0], 40)})
    study = Study(files, f, arm="nominal")
    for said in (study.run("equivalence_independent", {"margin": 3.0, "units": "raw"}, vars=["dose"], by=["arm"]), study.run("equivalence_paired", {"margin": 3.0, "units": "raw"}, first=["dose"], second=["again"])):
        assert any("over 100 standard deviations wide" in n for n in said.notices())
        assert "M = 0.0000" in said.sentences()[0] and "= 0.00," not in said.sentences()[0]
    said = study.run("equivalence_independent", {"margin": 0.5, "units": "sd"}, vars=["dose"], by=["arm"])
    assert not any("wide" in n for n in said.notices())
