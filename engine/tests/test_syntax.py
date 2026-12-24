"""SPSS syntax used on the open file (syntax.py). The expected values are
worked out by hand from IBM's Command Syntax Reference."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from test_engine import client, upload  # noqa: F401  (client is a fixture)

from tally_engine import syntax
from tally_engine.datasets import Problem, build_variables
from tally_engine.expressions import mask as formula_mask


def study():
    return pd.DataFrame({"id": [1.0, 2, 3, 4, 5, 6], "sex": [1.0, 2, 2, 1, 9, None], "q1": [1.0, 2, 3, 4, 5, 99], "q2": [5.0, 4, None, 2, 1, 98], "q3": [2.0, 2, 2, None, 5, 99],
                         "town": ["L", "Y ", "L", None, "x", ""], "day": pd.to_datetime(["2024-01-01"] * 6)})


def used(text, df=None, **about):
    df = study() if df is None else df
    work = syntax.Work({"variables": build_variables(df, about), "weight": None, "filter": None, "split": [], "sets": []}, df)
    work.run(syntax.read(text))
    return work


def told(work, name):
    return work.variables[name]


def column(work, name):
    return [None if pd.isna(x) else x for x in work.df[name]]


REFERENCE = json.loads((Path(__file__).parent / "reference" / "syntax_reference.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("script", REFERENCE["scripts"], ids=lambda s: s["name"])
def test_a_script_gives_what_pspp_gives(script):
    """Every case of every variable, against another program that reads SPSS syntax (reference/make_syntax_reference.py)."""
    w = used(script["text"], pd.DataFrame(REFERENCE["data"]), **{k: {"missing": v} for k, v in REFERENCE["missing"].items()})
    assert not w.left and [n.lower() for n in w.df.columns] == [n.lower() for n in script["names"]]
    for name, theirs in ({**REFERENCE["data"], **script["changed"]}).items():
        if name in script["names"]:
            ours = [None if x == "" else x for x in column(w, w.find(name))]
            assert ours == [x if x is None or isinstance(x, str) else pytest.approx(x, abs=1e-8) for x in theirs], name


def test_the_commands_of_a_page_of_syntax():
    got = syntax.read("""* A comment with 'a quote. and more
  of it.
GET FILE='C:\\my data.sav'.
variable labels q1 'It''s 5.0 /* not a comment */' /* a comment. */
  /q2 "Second".

VAL LAB sex 1 'M' 2 'F'
/* only a comment on this line */
  9 'No answer'

BEGIN PROGRAM.
import spss.
COMPUTE x = 1.
END PROGRAM.
exec.
COMP y=1.
""")
    assert [(c["line"], c["name"]) for c in got] == [(3, "GET"), (4, "VARIABLE LABELS"), (7, "VALUE LABELS"), (11, "BEGIN PROGRAM"), (15, "EXECUTE"), (16, "COMPUTE")]
    assert "It''s 5.0 /* not a comment */" in got[1]["rest"] and "a comment." not in got[1]["rest"]
    with pytest.raises(Problem, match="Paste some"):
        syntax.read("  ")


def test_labels_missing_codes_measures_and_decimals():
    w = used("""VARIABLE LABELS q1 'How ' + 'happy?' Q2 "Then" nowhere 'x'.
VALUE LABELS q1 TO q3 1 'Not at all', 5 "Very" -9 'None' /sex 1 'Man' 2 'Woman' /town 'L' 'Leeds' /day 1 'x'.
ADD VALUE LABELS sex 9 'Refused'.
MISSING VALUES sex (9) q1 TO q3 (98, 99) /town ('x', '').
VARIABLE LEVEL q1 q2 (ORDINAL) /id (SCALE) town (SCALE).
FORMATS q1 (F8.2) id (N6) day (DATE11).
MISSING VALUES id (LO THRU 0, 999).""")
    assert told(w, "q1")["label"] == "How happy?" and told(w, "q2")["label"] == "Then"
    assert told(w, "q3")["values"] == {"1": "Not at all", "5": "Very", "-9": "None"} and told(w, "sex")["values"] == {"1": "Man", "2": "Woman", "9": "Refused"} and told(w, "town")["values"] == {"L": "Leeds"}
    assert told(w, "sex")["missing"] == [9] and told(w, "q3")["missing"] == [98, 99] and told(w, "town")["missing"] == ["x", ""]
    assert (told(w, "id")["missing"], told(w, "id")["missing_range"]) == ([999], [None, 0])
    assert told(w, "q2")["measure"] == "ordinal" and told(w, "id")["measure"] == "scale" and told(w, "q1")["decimals"] == 2
    assert [(x["line"], x["why"]) for x in w.left] == [(1, "There is no nowhere in this file."), (2, "day is a date, and Tally keeps no labels on dates."), (5, "town is text, which cannot be a scale.")]
    assert w.done[1] == {"line": 2, "command": "VALUE LABELS", "say": "Values of 5 variables labelled."}
    assert not syntax.needs_data(syntax.read("VAR LAB a 'x'. ")) and syntax.needs_data(syntax.read("VAR LAB a 'x'.\nCOMPUTE b=1."))


def test_a_command_that_cannot_be_read_to_its_end_does_nothing():
    w = used("VARIABLE LABELS q1 'Kept out' q2.\nRECODE q1 (1=2) /q2 (1=).\nMISSING VALUES q1 (9) q2 (abc).")
    assert told(w, "q1")["label"] == "" and column(w, "q1") == [1, 2, 3, 4, 5, 99] and told(w, "q1")["missing"] == [] and len(w.left) == 3 and not w.done


def test_recode_takes_the_first_rule_and_treats_blanks_as_spss_does():
    w = used("""MISSING VALUES q1 q2 (98, 99).
RECODE q1 (1,2=1) (2 THRU 4=2) (ELSE=COPY) INTO a.
RECODE q2 (MISSING=0) (4 THRU HI=1) INTO b.
RECODE q2 (LO THRU HI=1) (SYSMIS=7) INTO c /q3 (ELSE=5) INTO d.
RECODE q2 (98=SYSMIS).
RECODE sex (1='M') (2='F') (ELSE='?') INTO s.
RECODE town ('L'='Leeds') ('Y'='York').""")
    assert column(w, "a") == [1, 1, 2, 2, 5, 99] and column(w, "b") == [1, 1, 0, None, None, 0], "no rule: blank in a new variable"
    assert column(w, "c") == [1, 1, 7, 1, 1, 1] and column(w, "d") == [5] * 6, "a range takes in missing codes and not blanks; ELSE takes in both"
    assert column(w, "q2") == [5, 4, None, 2, 1, None] and column(w, "s") == ["M", "F", "F", "M", "?", "?"]
    assert column(w, "town") == ["Leeds", "York", "Leeds", None, "x", ""] and not w.left
    w = used("RECODE q1 TO q3 (1=5) (5=1) INTO r1 TO r3.\nRECODE q1 (1=2) INTO q2.\nRECODE town (1=2).\nRECODE q1 (1='a').\nRECODE q1 q2 (1=2) INTO z.\nRECODE town (CONVERT) INTO t.")
    assert column(w, "r2") == [1, None, None, None, 5, None] and len(w.left) == 5 and "z" not in w.variables


def test_count():
    w = used("""COUNT low = q1 TO q3 (1, 2) sex (1) / high = q1 q2 (4 THRU HI).
COUNT gaps = q1 q2 q3 (MISSING) /blank = q1 q2 q3 (SYSMIS) /codes = q1 (99) q2 (98) /leeds = town ('L' 'Y').
COUNT q3 = q3 (2).""", q1={"missing": [99]}, q2={"missing": [98]})
    assert not w.left and column(w, "low") == [3, 2, 1, 2, 1, 0], "never blank"
    assert column(w, "high") == [1, 1, 0, 1, 1, 2], "a range takes in missing codes"
    assert column(w, "gaps") == [0, 0, 1, 1, 0, 2] and column(w, "blank") == [0, 0, 1, 1, 0, 0] and column(w, "codes") == [0, 0, 0, 0, 0, 2]
    assert column(w, "leeds") == [1, 1, 1, 0, 0, 0] and column(w, "q3") == [1, 1, 1, 0, 0, 0]
    assert told(w, "low")["measure"] == "scale" and told(w, "low")["decimals"] == 0
    assert w.done[0]["say"] == "low, high counted."


def test_autorecode():
    df = study().assign(name=["b", "A", "a ", "", None, "B"])
    w = used("""AUTORECODE VARIABLES=q1 name /INTO q1r TO q1r.
AUTORECODE q1 name /INTO q1r namer /PRINT.
AUTORECODE VARIABLES = q2 name /INTO q2r down /DESCENDING.
AUTORECODE name /INTO tight /BLANK=MISSING.""", df, q1={"missing": [2], "values": {"1": "Low"}, "label": "How"})
    assert len(w.left) == 1
    assert column(w, "q1r") == [1, 6, 2, 3, 4, 5], "missing codes come after the rest"
    assert told(w, "q1r")["missing"] == [6] and told(w, "q1r")["label"] == "How" and told(w, "q1r")["values"] == {"1": "Low", "2": "3", "3": "4", "4": "5", "5": "99", "6": "2"}
    assert column(w, "namer") == [5, 2, 3, None, None, 4], "SPSS gives an empty text 1, and has a capital just before the same small letter"
    assert "1 is left free for them in namer" in w.done[0]["say"] and "blank" not in w.done[1]["say"]
    assert column(w, "q2r") == [2, 3, None, 4, 5, 1] and column(w, "down") == [1, 4, 3, None, None, 2] and column(w, "tight") == [4, 1, 2, None, None, 3]


def test_compute_and_if():
    w = used("""MISSING VALUES q1 q2 q3 (98, 99).
COMPUTE total = SUM(q1 TO q3).
COMPUTE most=mean.2(q1, q2, q3).
COMPUTE both = q1 + q2.
COMPUTE old = (q1 GE 3 AND sex NE 9).
COMPUTE near = RND(q1 / 2 - 1.75).
COMPUTE left = MOD(q1 - 4, 3).
COMPUTE blank = SYSMIS(sex).
COMPUTE #half = q1 / 2.
COMPUTE whole = #half * 2.
IF (sex = 1 & ~MISSING(q2)) grp = 1.
IF (sex EQ 2) grp = 2.
COMPUTE filter_$ = (q1 <= 3).
VARIABLE LABELS filter_$ 'q1 <= 3 (FILTER)'.
FILTER BY filter_$.""")
    assert column(w, "total") == [8, 8, 5, 6, 11, None] and column(w, "both") == [6, 6, None, 6, 6, None]
    assert np.allclose(w.df["most"].fillna(-1), [8 / 3, 8 / 3, 2.5, 3, 11 / 3, -1])
    assert column(w, "old") == [0, 0, 1, 1, 0, None], "false and anything is false; a test on a blank is blank"
    assert column(w, "near") == [-1, -1, 0, 0, 1, None], "-1.25, -0.75, -0.25, 0.25, 0.75"
    assert column(w, "left") == [0, -2, -1, 0, 1, None] and column(w, "blank") == [0, 0, 0, 0, 0, 1]
    assert column(w, "whole") == [1, 2, 3, 4, 5, None] and "half" not in w.variables and "half" not in w.df
    assert column(w, "grp") == [1, 2, 2, 1, None, None]
    assert w.meta["filter"] == {"expr": "filter != 0"} and told(w, "filter")["label"] == "q1 <= 3 (FILTER)" and not w.left


@pytest.mark.parametrize("command, why", [
    ("COMPUTE x = CFVAR(q1, q2).", "no function that does what CFVAR does"), ("COMPUTE x = q9.", "There is no q9"), ("COMPUTE x = SYSMIS(q1).", "q1 has missing codes"),
    ("COMPUTE x = (q1.", "Check its brackets"), ("COMPUTE town = 1.", "is text"), ("COMPUTE x = day.", "SPSS counts a date in seconds"), ("COMPUTE x = RND(q1, 0.5, 2).", "another number of values"),
    ("IF q1 = 1.", "a condition and what to do"), ("IF q1 = x = 2.", "a condition and what to do"), ("WEIGHT BY q1.", "Weight cases"), ("FREQUENCIES VARIABLES=q1.", "An analysis"), ("RANK q1 /RANK INTO x.", "does not read this command"),
    ("AUTORECODE q1 q2 /INTO x.", "not the same length"), ("AUTORECODE q1 /INTO q2.", "q2 is in this file already"), ("AUTORECODE q1 /INTO x /GROUP.", "begins GROUP"), ("AUTORECODE day /INTO x.", "day is a date"),
    ("COUNT x = q1 q9 (1).", "There is no q9"), ("COUNT x = q1 (1", "values to count"), ("COUNT x = q1 ().", "values to count"), ("COUNT x = q1 ('a').", "the old values are texts"), ("COUNT x = town (1 THRU 3).", "no ranges"),
    ("COUNT x = q1.", "expected “(”"), ("COUNT x = .", "does not say what to count"), ("COUNT town = q1 (1).", "cannot hold a count"),
    ("LOOP #i = 1 TO 3.\nCOMPUTE x = 1.\nEND LOOP.", "nothing inside is done"), ("DO IF (q9 = 1).\nCOMPUTE x = 1.\nEND IF.", "There is no q9 in this file. Nothing from here to END IF is done."),
    ("DO IF q1 = 1.\nSELECT IF q2 = 1.\nEND IF.", "no place inside DO IF"), ("DO REPEAT v = q1 q2 /n = x.\nCOMPUTE n = v.\nEND REPEAT.", "not the same length"), ("DO REPEAT v = ALL.\nCOMPUTE x = v.\nEND REPEAT.", "over ALL"),
    ("DO REPEAT v = 1 TO 1.5.\nCOMPUTE x = v.\nEND REPEAT.", "whole number"), ("DO REPEAT v = 1 TO 4000.\nCOMPUTE x = v.\nCOMPUTE x = v.\nEND REPEAT.", "more commands"), ("DO REPEAT.\nCOMPUTE x = 1.\nEND REPEAT.", "over nothing"),
    ("TEMPORARY.\nDO IF q1 = 1.\nCOMPUTE x = 1.\nEND IF.", "next analysis"), ("TEMPORARY.\nCOMPUTE x = 1.", "next analysis")])
def test_what_is_left_out_is_said_and_changes_nothing(command, why):
    w = used(command + "\nVARIABLE LABELS q3 'After'.", q1={"missing": [99]})
    assert any(why in x["why"] for x in w.left), w.left
    assert "x" not in w.variables and w.meta["filter"] is None and column(w, "town")[0] == "L"


def test_syntax_for_another_file_stops_there():
    w = used("DATA LIST FILE='a.dat' /q1 1 q2 2.\nVAR LAB q1 'One'.\nBEGIN DATA\n12\nEND DATA.\nDATASET NAME d1.\nDATASET ACTIVATE d1.\nVAR LAB q2 'Two'.\nDATASET ACTIVATE d1.\nVAR LAB q3 'Three'.\nMATCH FILES /FILE=*.\nVAR LAB id 'No'.")
    assert [told(w, n)["label"] for n in ("q1", "q2", "q3", "id")] == ["One", "Two", "Three", ""]
    assert [(x["line"], x["command"]) for x in w.left] == [(11, "MATCH FILES")]


def test_which_cases():
    w = used("SELECT IF (q1 >= 2).\nSELECT IF sex = 2 OR sex = 1.")
    assert w.meta["filter"]["expr"] == "(q1 >= 2) and (sex = 2 or sex = 1)" and len(w.df) == 6
    for back in ("USE ALL.", "FILTER OFF."):         # as in SPSS, what SELECT IF dropped stays dropped
        assert used("FILTER BY sex.\nSELECT IF (q1 >= 2).\n" + back).meta["filter"]["expr"] == "q1 >= 2"
        assert used("FILTER BY sex.\n" + back).meta["filter"] is None
    assert used("SELECT IF (q1 >= 2).\nUSE ALL.\nFILTER BY sex.").meta["filter"]["expr"] == "(sex != 0) and (q1 >= 2)"
    assert used("SELECT IF (town = 'L').\nRENAME VARIABLES (town = L).").meta["filter"]["expr"] == 'L = "L"'
    assert used("SELECT IF (q1 >= 2).\nRENAME VARIABLES (q1 q2 = q2 q1).").meta["filter"]["expr"] == "q2 >= 2"


@pytest.mark.parametrize("later", ["RECODE q1 (1 THRU 3=1) (4 THRU HI=0).", "COMPUTE q1 = 0.", "MISSING VALUES q1 (4, 5).", "IF (sex = 1) q1 = 0."])
def test_a_condition_holds_for_the_answers_as_they_were(later):
    """SPSS drops the cases there and then, so what happens to the variable afterwards cannot bring them back."""
    first = used("SELECT IF (q1 >= 2).")
    kept = [bool(x) for x in formula_mask("q1 >= 2", first.data(["q1"]))]
    w = used(f"SELECT IF (q1 >= 2).\n{later}")
    assert w.meta["filter"]["expr"] == "selected = 1" and [x == 1 for x in column(w, "selected")] == kept
    assert "kept in a new variable, selected" in w.done[0]["say"] and told(w, "selected")["values"] == {"1": "Kept", "0": "Set aside"}
    both = used(f"SELECT IF (q1 >= 2).\n{later}\nSELECT IF (sex = 1).")
    assert both.meta["filter"]["expr"] == "(sex = 1) and (selected = 1)"


def test_a_scratch_variable_is_never_a_real_one():
    w = used("COMPUTE #q1 = q1 * 10.\nCOMPUTE q3 = #q1.\nCOMPUTE #half = 1.\nCOMPUTE half = 5.\nCOMPUTE t = #q9.")
    before = used("VAR LAB id 'x'.")
    assert column(w, "q1") == column(before, "q1") and column(w, "half") == [5.0] * len(w.df)
    assert set(w.variables) == {*before.variables, "half"} and list(w.df.columns) == [v["name"] for v in w.meta["variables"]]
    assert [x["why"] for x in w.left] == ["There is no #q9 in this file."] and w.done[0]["say"] == "#q1 worked out (a working value, not kept)."
    w = used("COMPUTE #ok = (q1 >= 2).\nSELECT IF (#ok = 1).\nFILTER BY #ok.")
    assert w.meta["filter"]["expr"] == "selected = 1" and w.done[1]["say"].startswith("Only cases where #ok = 1 are used.")
    assert "gone when the syntax ends" in w.left[0]["why"]


def test_blocks_inside_blocks_and_macros_on_one_line():
    w = used("LOOP #i = 1 TO 2.\nLOOP #j = 1 TO 2.\nCOMPUTE x = 1.\nEND LOOP.\nCOMPUTE y = 2.\nEND LOOP.\nCOMPUTE z = 3.")
    assert "z" in w.variables and not {"x", "y"} & set(w.variables)
    assert "z" in used("DEFINE !path () 'C:\\data' !ENDDEFINE.\nCOMPUTE z = 3.").variables
    assert "z" in used("DEFINE !two ()\nCOMPUTE x = 1.\nCOMPUTE y = 1. !ENDDEFINE.\nCOMPUTE z = 3.").variables
    for never in ("DO IF (q1 = 1).\nCOMPUTE x = 1.", "DEFINE !m ()\nCOMPUTE x = 1."):
        w = used("VAR LAB q1 'One'.\n" + never)
        assert "everything after it is left out" in w.left[-1]["why"] and w.left[-1]["line"] == 2 and "x" not in w.variables


def test_what_do_repeat_did_is_said_once_for_each_line():
    w = used("DO REPEAT v = q1 q2 q9 /n = a b c.\nCOMPUTE n = v * 2.\nVARIABLE LABELS n 'It is n, not v'.\nEND REPEAT.\nDO IF q1 = 1.\nCOMPUTE one = 1.\nEND IF.")
    assert [(x["line"], x["say"]) for x in w.done] == [(2, "a made. And 1 more like it, from DO REPEAT."), (3, "1 variable labelled. And 1 more like it, from DO REPEAT."),
                                                      (6, "one made. Only for the cases that DO IF chooses.")]
    assert [(x["line"], x["command"]) for x in w.left] == [(2, "COMPUTE"), (3, "VARIABLE LABELS")] and told(w, "a")["label"] == "It is n, not v", "nothing in quotes is a stand-in"


def test_do_repeat_takes_its_lists_as_they_are():
    pairs = used("COMPUTE same = 0.\nDO REPEAT a = q1 q1 q2 /b = q2 q3 q3 /k = 1 2 4.\nIF (a = b) same = same + k.\nEND REPEAT.", pd.DataFrame({"q1": [1.0, 1, 1, 2], "q2": [1.0, 2, 3, 1], "q3": [1.0, 1, 3, 1]}))
    assert column(pairs, "same") == [7, 2, 4, 4] and not pairs.left, "a variable named twice is there twice"
    w = used("COMPUTE #a = 0.\nCOMPUTE #b = 0.\nDO REPEAT s = #a #b /v = id sex.\nCOMPUTE s = v * 2.\nEND REPEAT.\nCOMPUTE t = #a + #b.")
    assert column(w, "t") == [4, 8, 10, 10, 28, None] and [v for v in w.variables if "scratch" in v] == [], "a #name is the one made before"
    w = used("DO REPEAT i = 1 TO 1000.\nDO REPEAT j = 1 TO 4000.\nCOMPUTE x = j.\nEND REPEAT.\nEND REPEAT.")
    assert all("more commands" in x["why"] for x in w.left) and len(w.done) <= 1, "one inside another counts too"


def test_sums_with_dates_are_left_out_and_the_rest_is_not():
    """(b - a) / 86400 is days in SPSS, which counts a date in seconds. Tally's b - a is days already."""
    df = pd.DataFrame({"a": pd.to_datetime(["2024-01-31", "2024-02-01", None]), "b": pd.to_datetime(["2024-02-29", "2024-01-01", "2024-01-01"]), "q": [1.0, 2, 3]})
    for text in ("COMPUTE x = (b - a) / 86400.", "COMPUTE x = b - a.", "IF b - a > 2592000 x = 1.", "IF (q = 1) x = b - a.", "COMPUTE x = MAX(a, b).", "COMPUTE x = -a.", "DO IF (b - a) > 5.\nCOMPUTE x = 1.\nEND IF.", "SELECT IF (b - a > 2592000)."):
        w = used(text, df)
        assert "counts a date in seconds" in w.left[0]["why"] and "x" not in w.variables and w.meta["filter"] is None, text
    assert "compared with a number" in used("IF a > 13000000000 x = 1.", df).left[0]["why"]
    w = used("COMPUTE late = (b > a).\nCOMPUTE none = MISSING(a).\nCOMPUTE n = NVALID(a, b, q).", df)
    assert (column(w, "late"), column(w, "none"), column(w, "n")) == ([1, 0, None], [0, 0, 1], [3, 3, 2]) and not w.left


def test_recode_adds_to_a_variable_made_in_the_same_syntax():
    """IBM's reference: for one that is there already, what no rule names is not changed."""
    assert column(used("RECODE q1 (1=1) (2=2) INTO r.\nRECODE q2 (1=9) (2=8) INTO r."), "r") == [1, 2, None, 8, 9, None]


def test_a_variable_made_in_steps_is_described_by_what_it_ends_as():
    w = used("NUMERIC score.\nCOMPUTE score = 0.\nCOMPUTE score = id * 2.5 + q2.\nNUMERIC r.\nRECODE q1 (1=0.5) (ELSE=1.25) INTO r.\nCOMPUTE said = 0.\nVARIABLE LEVEL said (ORDINAL).\nFORMATS said (F8.3).\nCOMPUTE said = id * 2.5.")
    plain = used("COMPUTE score = id * 2.5 + q2.\nRECODE q1 (1=0.5) (ELSE=1.25) INTO r.")
    for n in ("score", "r"):
        assert (told(w, n)["measure"], told(w, n)["decimals"]) == (told(plain, n)["measure"], told(plain, n)["decimals"])
    assert told(w, "r")["decimals"] == 2 and (told(w, "said")["measure"], told(w, "said")["decimals"]) == ("ordinal", 3)


def test_names_change_places_and_new_ones_are_made():
    w = used("RENAME VARIABLES (q1 q2 = q2 q1) (sex=all.b).\nVAR LAB q1 'Was q2' /all.b 'Sex'.\nNUMERIC n1 TO n3 (F2.0) /big.\nSTRING s (A10).\nRECODE q3 (2='two') INTO s.\nRENAME VARIABLES id = q3.")
    assert list(w.df.columns)[:5] == ["id", "all_b", "q2", "q1", "q3"] and column(w, "q1") == [5, 4, None, 2, 1, 98] and told(w, "q1")["label"] == "Was q2" and told(w, "all_b")["label"] == "Sex"
    assert {"n1", "n2", "n3", "big"} <= set(w.variables) and column(w, "s") == ["two", "two", "two", None, None, None]
    assert [v["name"] for v in w.meta["variables"]] == list(w.df.columns) and [x["why"] for x in w.left] == ["There is already a variable called q3."]


def test_syntax_through_the_engine_is_one_step_to_undo(client):
    url = f"/files/{upload(client, study()[['id', 'sex', 'q1', 'q2']], 'plain.csv')['id']}"
    text = "GET DATA /TYPE=TXT /FILE='plain.csv'.\nVALUE LABELS sex 1 'Man' 2 'Woman'.\nMISSING VALUES sex (9) q1 q2 (98 THRU HI).\nCROSSTABS q1 BY sex.\n"
    look = client.post(f"{url}/syntax", json={"text": text + "COMPUTE t = q1 + q2."}).json()
    assert [d["say"] for d in look["done"]] == ["Values of 1 variable labelled.", "Missing codes set for 3 variables.", "t made."] and [x["line"] for x in look["left"]] == [4]
    assert "steps" not in client.get(url).json()["file"] or not client.get(url).json()["file"]["steps"], "looking changes nothing"
    labelled = client.post(f"{url}/transform", json={"op": "syntax", "text": text}).json()
    assert labelled["say"] == "SPSS syntax used: 2 commands. 1 left out."
    kept = {v["name"]: v for v in labelled["file"]["variables"]}
    assert kept["sex"]["values"] == {"1": "Man", "2": "Woman"} and kept["q1"]["missing_range"] == [98, None]
    made = client.post(f"{url}/transform", json={"op": "syntax", "text": "COMPUTE t = q1 + q2.\nVARIABLE LABELS t 'Both'."}).json()["file"]
    t = made["variables"][-1]
    assert (t["name"], t["label"], t["stats"]["valid"]) == ("t", "Both", 4)
    assert len(client.post(f"{url}/undo").json()["file"]["variables"]) == 4
    assert "goes with a data file" in client.post("/uploads", json={"fileName": "labels.sps", "size": 10}).text
    bad = client.post(f"{url}/transform", json={"op": "syntax", "text": "FREQUENCIES q1."})
    assert bad.status_code == 400 and "Line 1: An analysis" in bad.text
