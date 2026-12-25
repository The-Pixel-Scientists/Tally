"""Changes to a file that must not give a wrong answer without a word:
Recode, bands, standard scores, ranks, counts and stacking.

Where PSPP has the same command its answer is given here, from
`pspp` 2.0 on the seven cases below (AUTORECODE, RANK, DESCRIPTIVES /SAVE,
with WEIGHT BY w and FILTER BY g)."""

import numpy as np
import pandas as pd
import pytest

from tally_engine.datasets import Problem, apply_missing, build_variables
from tally_engine.expressions import evaluate, renamed
from tally_engine.transforms import OPS

NAN = np.nan
SEVEN = pd.DataFrame({"q": [1, 2, 3, 99, NAN, 5, 5], "g": [1, 1, 1, 2, 2, 2, 0], "w": [1, 2, 1, 1, 1, 3, 1], "t": ["1", "01", "x", "99", None, "1", "y"]}, dtype=None)
SEVEN = SEVEN.astype({"q": "float64", "g": "float64", "w": "float64"})
ABOUT = {"q": {"label": "Agree?", "values": {"1": "Agree", "5": "Disagree", "99": "Refused"}, "missing": [99.0]}, "t": {"missing": ["99"]}}


def change(op, o, df=SEVEN, about=ABOUT, **meta):
    m = {"name": "x", "rows": len(df), "variables": build_variables(df, about), "weight": None, "filter": None, "split": [], "sets": [], "design": None, **meta}
    return OPS[op](m, df, o), m


def column(got, name):
    return [None if v is None or v != v else v for v in got["df"][name].tolist()]


FILTER = {"filter": {"expr": "g > 0"}}
COUNTED = {**FILTER, "weight": "w", "design": {"kind": "frequency"}}


# ---------------------------------------------------------------- recode

def test_turning_a_scale_round_takes_its_labels_with_it():
    got, _ = change("recode", {"vars": ["q"], "rules": [{"from": "1", "to": "5"}, {"from": "5", "to": "1"}]})
    assert column(got, "q") == [5, 2, 3, 99, None, 1, 1]
    assert got["known"]["q"]["values"] == {"1": "Disagree", "5": "Agree", "99": "Refused"}
    assert "1 is now “Disagree”" in got["say"]


def test_a_missing_code_that_is_copied_is_still_missing():
    got, _ = change("recode", {"vars": ["q"], "into": ["q2"], "rules": [{"from": 1, "to": 2}, {"from": "else", "to": "copy"}]})
    assert column(got, "q2") == [2, 2, 3, 99, None, 5, 5]
    assert got["known"]["q2"]["missing"] == [99.0]
    assert got["known"]["q2"]["values"] == {"5": "Disagree", "99": "Refused"}        # 2 holds an answer with no label too
    # the whole range, and a code marked by a range
    about = {"q": {"missing_range": [90.0, 100.0]}}
    got, _ = change("recode", {"vars": ["q"], "into": ["q2"], "rules": [{"from": "else", "to": "copy"}]}, about=about)
    assert got["known"]["q2"]["missing"] == [99.0]


def test_a_missing_code_given_a_number_of_its_own_says_it_now_counts():
    for into in ([], ["q2"]):
        got, _ = change("recode", {"vars": ["q"], "into": into, "rules": [{"from": 99, "to": 9}, {"from": "else", "to": "copy"}]})
        assert column(got, "q2" if into else "q") == [1, 2, 3, 9, None, 5, 5]
        assert "1 case marked as missing before now counts as an answer in q" in got["say"]
        # asked for in words, or given a code that is marked too
        assert "counts as" not in change("recode", {"vars": ["q"], "into": into, "rules": [{"from": "missing", "to": 0}, {"from": "else", "to": "copy"}]})[0]["say"]
    about = {"q": {"missing": [98.0, 99.0]}}
    assert "counts as" not in change("recode", {"vars": ["q"], "rules": [{"from": 99, "to": 98}]}, about=about)[0]["say"]


def test_codes_joined_have_all_their_labels_or_none():
    rules = [{"from": 1, "to": 1}, {"from": 5, "to": 1}]
    got, _ = change("recode", {"vars": ["q"], "into": ["q2"], "rules": rules})
    assert got["known"]["q2"]["values"] == {"1": "Agree or Disagree"}
    got, _ = change("recode", {"vars": ["q"], "into": ["q2"], "rules": [{"from": {"lo": 1, "hi": 5}, "to": 1}]})
    assert got["known"]["q2"]["values"] == {}
    got, _ = change("recode", {"vars": ["q"], "into": ["q2"], "rules": rules, "value_labels": {"1": "Either end"}})
    assert got["known"]["q2"]["values"] == {"1": "Either end"}
    got, _ = change("recode", {"vars": ["q"], "rules": [{"from": 2, "to": 1}]})
    assert got["known"]["q"]["values"]["1"] == "Agree" and "1 (“Agree”) in q now holds other values too" in got["say"]


def test_else_says_when_it_takes_in_people_who_did_not_answer():
    got, _ = change("recode", {"vars": ["q"], "into": ["yes"], "rules": [{"from": 1, "to": 1}, {"from": "else", "to": 0}]})
    assert column(got, "yes") == [1, 0, 0, 0, 0, 0, 0]              # as in SPSS
    assert "took in the 2 cases with no answer too, now 0 in yes" in got["say"]
    got, _ = change("recode", {"vars": ["q"], "into": ["yes"], "rules": [{"from": 1, "to": 1}, {"from": "missing", "to": "missing"}, {"from": "else", "to": 0}]})
    assert column(got, "yes") == [1, 0, 0, None, None, 0, 0] and "else" not in got["say"]


def test_a_recode_says_what_it_did_not_change():
    got, _ = change("recode", {"vars": ["q"], "into": ["k"], "rules": [{"from": 1, "to": 1}, {"from": 7, "to": 2}, {"from": {"lo": 20, "hi": 30}, "to": 3}]})
    assert "No case has 7 or a value from 20 to 30, so those rules changed nothing." in got["say"]
    assert "4 answers in k fit no rule and are now blank." in got["say"]
    got, _ = change("recode", {"vars": ["q"], "rules": [{"from": 2, "to": 99}]})
    assert "1 case in q now has a value that is marked as missing." in got["say"]


@pytest.mark.parametrize("rule, why", [({"from": "1,2", "to": 1}, "“1,2” is not one"), ({"from": {"lo": 5, "hi": 1}, "to": 1}, "from the lower number to the higher")])
def test_a_rule_that_could_never_fit_is_refused(rule, why):
    with pytest.raises(Problem, match=why):
        change("recode", {"vars": ["q"], "rules": [rule]})


def test_a_date_is_not_recoded_into_blanks():
    df = pd.DataFrame({"d": pd.to_datetime(["2026-01-01", None])})
    with pytest.raises(Problem, match="holds dates"):
        change("recode", {"vars": ["d"], "into": ["k"], "rules": [{"from": {"lo": 1, "hi": 5}, "to": 1}, {"from": "else", "to": 0}]}, df, {})
    got, _ = change("recode", {"vars": ["d"], "into": ["k"], "rules": [{"from": "missing", "to": 0}, {"from": "else", "to": 1}]}, df, {})
    assert column(got, "k") == [1, 0]


def test_text_stays_as_it_was_typed():
    got, _ = change("recode", {"vars": ["t"], "rules": [{"from": "1", "to": "7"}]})
    assert column(got, "t") == ["7", "01", "x", "99", None, "7", "y"]          # not “7.0”, and 01 is not 1
    got, _ = change("recode", {"vars": ["t"], "into": ["k"], "rules": [{"from": "1", "to": "7"}, {"from": "x", "to": "8"}]})
    assert column(got, "k") == [7.0, None, 8.0, None, None, 7.0, None]        # new values that are all numbers make a number
    got, _ = change("recode", {"vars": ["q"], "into": ["k"], "rules": [{"from": 1, "to": "low"}, {"from": "else", "to": "copy"}]})
    assert column(got, "k") == ["low", "2", "3", "99", None, "5", "5"]


# ---------------------------------------------------------------- autorecode, count

def test_autorecode_keeps_missing_codes_last_and_marked_as_pspp_does():
    got, _ = change("autorecode", {"var": "q", "into": "a"})
    assert column(got, "a") == [1, 2, 3, 5, None, 4, 4]
    assert got["known"]["a"]["missing"] == [5.0] and got["known"]["a"]["values"]["5"] == "Refused"


def test_count_finds_numbers_held_as_text():
    got, _ = change("count", {"vars": ["t", "q"], "into": "n", "values": ["1", "8"]})
    assert column(got, "n") == [2, 0, 0, 0, 0, 1, 0]
    assert got["say"] == "n made. No case has 8 in any of them."


# ---------------------------------------------------------------- bands, standard scores and ranks go by the cases in use

def test_a_band_says_where_it_ends():
    df = pd.DataFrame({"x": [1.0, 2, 3, 4, 5, 6], "y": [0.5, 1, 1.5, 2, 2.5, 3]})
    got, _ = change("bins", {"var": "x", "into": "b", "method": "cutpoints", "cuts": [2.5, 4]}, df, {})
    assert got["known"]["b"]["values"] == {"1": "2.5 or less", "2": "More than 2.5, up to 4.0", "3": "More than 4.0"}
    got, _ = change("bins", {"var": "x", "into": "b", "n": 2}, df, {})
    assert column(got, "b") == [1, 1, 1, 2, 2, 2] and got["known"]["b"]["values"] == {"1": "3 or less", "2": "4 or more"}
    ages = pd.DataFrame({"x": [18.0, 24, 25, 34, 35, 36, 70]})
    got, _ = change("bins", {"var": "x", "into": "b", "method": "cutpoints", "cuts": [24, 34, 35]}, ages, {})
    assert column(got, "b") == [1, 1, 2, 2, 3, 4, 4] and [*got["known"]["b"]["values"].values()] == ["24 or less", "25 to 34", "35", "36 or more"], "as a person says them"


@pytest.mark.parametrize("method", ["quantiles", "equal_width"])
def test_every_band_label_is_true_of_the_cases_in_it(method):
    rng = np.random.default_rng(7)
    for x in (rng.integers(0, 40, 200), rng.normal(0, 1, 200), rng.normal(50, 9, 200).round(1), rng.exponential(0.01, 200), rng.integers(0, 3, 200) * 1000):
        df = pd.DataFrame({"x": x.astype("float64")})
        for n in (2, 4, 7, 20):
            got, _ = change("bins", {"var": "x", "into": "b", "method": method, "n": n}, df, {})
            bands = got["df"].groupby("b")["x"]
            for code, label in got["known"]["b"]["values"].items():
                numbers = [float(w.replace(",", "")) for w in label.replace(", up", " up").split() if w[0] in "-0123456789"]
                if "or more" in label or " to " in label and "up to" not in label or len(label.split()) == 1:           # whole numbers, both ends in the band
                    seen = bands.get_group(float(code)) if float(code) in bands.groups else pd.Series(dtype="float64")
                    assert ((seen >= numbers[0]) & (seen <= (np.inf if "or more" in label else numbers[-1]))).all(), label
                    continue
                seen = bands.get_group(float(code)) if method == "quantiles" or float(code) in bands.groups else pd.Series(dtype="float64")
                low, high = (numbers if len(numbers) == 2 else [-np.inf, numbers[0]] if "or less" in label else [numbers[0], np.inf]) if numbers else (-np.inf, np.inf)
                assert ((seen > low) & (seen <= high)).all(), label


def test_bands_are_cut_among_the_cases_in_use():
    df = pd.DataFrame({"x": np.arange(1.0, 101), "w": [3.0] * 50 + [1.0] * 50})
    got, _ = change("bins", {"var": "x", "into": "b", "n": 2}, df, {}, filter={"expr": "x > 60"})
    assert got["known"]["b"]["values"]["1"] == "80 or less" and "the 40 cases in use" in got["say"]
    got, _ = change("bins", {"var": "x", "into": "b", "n": 4}, df, {}, weight="w", design={"kind": "frequency"})
    whole = np.quantile(np.repeat(df.x, df.w.astype(int)), 0.25, method="weibull")
    assert [b == 1 for b in column(got, "b")] == [x <= whole for x in df.x] and "weighted by w" in got["say"]
    got, _ = change("bins", {"var": "w", "into": "b", "n": 4}, df, {})
    assert "2 bands. That is fewer than 4" in got["say"]


def test_standard_scores_and_ranks_go_by_the_filter_and_the_weight_as_pspp_does():
    got, _ = change("standardise", {"vars": ["q"]}, **COUNTED)
    assert [None if v is None else round(v, 2) for v in column(got, "Zq")] == [-1.34, -0.75, -0.17, None, None, 1.01, None]
    got, _ = change("rank", {"var": "q", "into": "r"}, **COUNTED)
    assert column(got, "r") == [1, 2.5, 4, None, None, 6, None]
    assert "The other case is blank." in got["say"]


def test_a_survey_weight_does_not_change_ranks_and_says_so():
    got, _ = change("rank", {"var": "q", "into": "r", "order": "desc", "ties": "min"}, weight="w")
    assert column(got, "r") == [5, 4, 3, None, None, 1, 1] and "not the weight w" in got["say"]
    got, _ = change("rank", {"var": "q", "into": "r", "by": ["g"], "ties": "max"}, **COUNTED)
    assert column(got, "r") == [1, 3, 4, None, None, 3, None]
    got, _ = change("rank", {"var": "q", "into": "r", "by": ["g"], "ties": "max", "order": "desc"}, **COUNTED)
    assert column(got, "r") == [4, 3, 1, None, None, 3, None]


def test_what_cannot_be_standardised_or_ranked_is_refused():
    with pytest.raises(Problem, match="two different values"):
        change("standardise", {"vars": ["g"]}, filter={"expr": "g = 1"})
    with pytest.raises(Problem, match="no order to rank"):
        change("rank", {"var": "t", "into": "r"})


# ---------------------------------------------------------------- compute

def test_a_computed_variable_says_when_its_old_labels_may_not_fit():
    got, _ = change("compute", {"target": "q", "expr": "6 - q"})
    assert "still has the value labels it had" in got["say"]
    got, _ = change("compute", {"target": "q", "expr": "99", "if": "g = 1"})
    assert "3 cases now have a value that is marked as missing in q." in got["say"]
    got, _ = change("compute", {"target": "z", "expr": "zscore(q)"}, **COUNTED)
    assert "leaves the filter and the weight aside; Standardise goes by them." in got["say"]
    assert change("compute", {"target": "z", "expr": "q + 1"}, **COUNTED)[0]["say"] == "z made."
    assert "looks at every case" in change("compute", {"target": "z", "expr": "ZSCORE(q)"}, **COUNTED)[0]["say"]
    assert "looks at every case" in change("compute", {"target": "z", "expr": "q", "if": "rank(q) < 3"}, **COUNTED)[0]["say"]
    long = " + ".join(["q"] * 400)                                  # each fits the limit, and together they do not
    assert change("compute", {"target": "z", "expr": long, "if": f"{long} > 0"}, **COUNTED)[0]["say"] == "z made."


def test_ntile_never_parts_cases_with_the_same_value():
    df = pd.DataFrame({"x": [1.0, 1, 1, 1, 2, 2, 3, NAN]})
    assert evaluate("ntile(x, 2)", df).tolist()[:7] == [1, 1, 1, 1, 2, 2, 2]
    seven = SEVEN.assign(q=SEVEN.q.where(SEVEN.q != 99))
    assert evaluate("ntile(q, 3)", seven).fillna(0).tolist() == [1, 2, 2, 0, 0, 3, 3]        # RANK q /NTILES(3)


# ---------------------------------------------------------------- stacking, and renaming what a filter names

def test_stacking_keeps_missing_codes_out_of_the_answers():
    df = pd.DataFrame({"a": [1.0, 99.0], "b": [2.0, 1.0]})
    same = {"a": {"missing": [99.0], "values": {"1": "Yes"}}, "b": {"missing": [99.0], "values": {"2": "No"}}}
    got, _ = change("restructure", {"vars": ["a", "b"]}, df, same)
    assert got["new_file"]["known"]["value"]["missing"] == [99.0] and got["new_file"]["known"]["value"]["values"] == {"1": "Yes", "2": "No"}
    differ = {"a": {"missing": [99.0], "values": {"1": "Yes"}}, "b": {"missing": [2.0], "values": {"1": "No"}}}
    got, _ = change("restructure", {"vars": ["a", "b"]}, df, differ)
    assert got["new_file"]["df"]["value"].isna().sum() == 2 and "Values marked as missing are blank" in got["say"]
    assert "1 is “Yes” in a and “No” in b" in got["say"]
    # a variable kept on every row is as it was, its own missing codes too
    got, _ = change("restructure", {"id": ["r"], "vars": ["a", "b"]}, df.assign(r=[1.0, 9.0]), {**differ, "r": {"missing": [9.0]}})
    assert got["new_file"]["df"]["r"].tolist() == [1, 1, 9, 9] and got["new_file"]["known"]["r"]["missing"] == [9.0]


def test_renaming_a_variable_leaves_the_words_in_a_filter_alone():
    assert renamed('town = "north" and north = 1 or north(north) = 2', "north", "n2") == 'town = "north" and n2 = 1 or north(n2) = 2'
    df = pd.DataFrame({"north": [1.0, 0], "town": ["north", "south"]})
    _, meta = change("variable", {"name": "north", "rename": "up"}, df, {}, filter={"expr": 'town = "north" and north = 1'})
    assert meta["filter"]["expr"] == 'town = "north" and up = 1'


def test_a_text_code_is_labelled_as_it_is_written():
    df = pd.DataFrame({"c": ["01", "1"]})
    _, meta = change("variable", {"name": "c", "values": {"01": "Leeds", "1": "York"}}, df, {})
    assert meta["variables"][0]["values"] == {"01": "Leeds", "1": "York"}


def test_missing_codes_survive_a_change_between_text_and_numbers():
    df = pd.DataFrame({"t": ["1", "2", "99", "n/a"], "n": [1.0, 2.0, 98.0, 99.0]})
    about = {"t": {"missing": ["99"], "values": {"1": "Yes", "99": "Refused"}}, "n": {"missing_range": [90.0, 100.0]}}
    got, _ = change("as_numbers", {"vars": ["t"]}, df, about)
    assert got["known"]["t"]["missing"] == [99.0] and got["known"]["t"]["values"] == {"1": "Yes", "99": "Refused"}
    got, _ = change("variable", {"name": "n", "type": "text"}, df, about)
    assert apply_missing(got["df"], {"variables": build_variables(got["df"], got["known"])})["n"].isna().tolist() == [False, False, True, True]
    got, _ = change("recode", {"vars": ["n"], "rules": [{"from": 1, "to": "one"}]}, df, about)
    assert apply_missing(got["df"], {"variables": build_variables(got["df"], got["known"])})["n"].isna().tolist() == [False, False, True, True]


# ---------------------------------------------------------------- one score from several questions (#380)

AGREE = {"1": "Strongly disagree", "2": "Disagree", "3": "Neither", "4": "Agree", "5": "Strongly agree"}
MOOD = pd.DataFrame({"a": [1, 2, 3, 4, 5, 5, 4, 2, 1, 3, 9, NAN], "b": [2, 2, 3, 5, 4, 5, 4, 1, 1, 3, 4, NAN], "c": [5, 4, 3, 1, 2, 1, 2, 5, 4, 3, NAN, 1], "d": [1, 3, 3, 4, 4, 5, 5, 2, 2, NAN, NAN, NAN]})
LIKERT = {n: {"values": {**AGREE, "9": "Refused"}, "missing": [9.0]} for n in "abcd"}


def mood(about=LIKERT, df=MOOD, **o):
    return change("scale", {"vars": list("abcd"), "into": "mood", "reverse": ["c"], **o}, df, about)[0]


def test_a_scale_is_the_score_psych_gives():
    # psych::scoreItems(list(s = c("a", "b", "-c", "d")), d, impute = "none", min = 1, max = 5)
    r = [1.25, 2.25, 3.0, 4.5, 4.25, 5.0, 4.25, 1.5, 1.5, 3.0, 4.0, 5.0]
    got = mood(least=1)
    assert column(got, "mood") == r
    assert "for 12 cases. c was turned round, on answers from 1 to 5. 3 cases left some of them unanswered and are scored on the rest." in got["say"]
    assert column(mood(least=1, score="sum"), "mood") == [4 * v for v in r]
    assert column(mood(least=1, score="percent"), "mood") == [25 * (v - 1) for v in r]
    assert got["df"][list("abcd")].equals(MOOD)          # the questions stay as they are


def test_a_scale_needs_enough_of_its_questions_answered():
    got = mood()                                        # half of four, unless told otherwise
    assert column(got, "mood")[9:] == [3.0, None, None]
    assert "2 cases answered fewer than 2 and have no score." in got["say"] and "1 case left some of them unanswered and is scored on the rest." in got["say"]
    assert column(mood(least=4), "mood")[8:] == [1.5, None, None, None]
    for least in (0, 5, "x"):
        with pytest.raises(Problem):
            mood(least=least)


def test_a_scale_says_which_question_should_have_been_turned_round():
    more = pd.concat([MOOD, MOOD], ignore_index=True)        # nine whole cases are too few to say
    assert "c runs against the rest. Is it worded the other way round?" in mood(df=more, reverse=[])["say"]
    assert "against" not in mood(df=more)["say"] and "against" not in mood(reverse=[])["say"]
    assert "a runs against the rest. Is it worded the other way round, or turned round by mistake?" in mood(df=more, reverse=["a", "c"])["say"]
    assert " c runs against the rest." in mood(df=more, vars=["a", "b", "c"], reverse=[])["say"]


def test_a_scale_turns_round_on_the_ends_of_the_scale():
    # nobody chose 5 for c: the labels still say the answers go that far
    short = MOOD.assign(c=MOOD["c"].where(MOOD["c"] < 5, 4))
    assert column(mood(df=short), "mood")[0] == 1.5
    # without labels the other questions say it, and the message owns up
    bare = {n: {"missing": [9.0]} for n in "abcd"}
    got = mood(bare, short)
    assert column(got, "mood")[0] == 1.5 and "those are the lowest and highest given" in got["say"]
    got = mood(bare, short, lo=0, hi=10)
    assert column(got, "mood")[0] == (1 + 2 + 6 + 1) / 4 and "from 0 to 10." in got["say"] and "lowest and highest given" not in got["say"]
    with pytest.raises(Problem, match="outside 2 to 5"):
        mood(lo=2, hi=5)
    # a question with its own labels is turned round on its own range
    mixed = {**LIKERT, "c": {"values": {"0": "Never", "10": "Always"}}}
    got = mood(mixed, score="percent", least=1)
    assert column(got, "mood")[11] == 90 and "c was turned round, on answers from 0 to 10." in got["say"]


def test_a_scale_of_questions_with_different_ranges_says_so():
    ten = MOOD.assign(d=MOOD["d"] * 2)
    about = {**LIKERT, "d": {"values": {"0": "None", "10": "All"}}}
    assert "0 to 100 gives each the same say" in mood(about, ten)["say"]
    assert "same say" not in mood(about, ten, score="percent")["say"]


def test_missing_codes_marked_as_a_range_are_not_the_end_of_the_scale():
    about = {n: {"values": {**AGREE, "97": "Not asked", "98": "Don't know", "99": "Refused"}, "missing_range": [97, 99]} for n in "abcd"}
    df = MOOD.replace(9, 98)
    assert column(mood(about, df, least=1), "mood") == column(mood(least=1), "mood")
    assert column(mood(about, df, least=1, score="percent"), "mood") == column(mood(least=1, score="percent"), "mood")


def test_a_question_with_a_range_of_its_own_and_no_labels_is_not_scored_on_the_others_range():
    wide = pd.DataFrame({"a": [1, 2, 3, 4, 5, 5], "b": [0, 2, 5, 8, 10, 10], "c": [0, 1, 5, 7, 9, 10]})
    ask = {"vars": ["a", "b", "c"], "into": "s", "score": "percent"}
    with pytest.raises(Problem, match="a has answers from 1 to 5 and no labels .* from 0 to 10"):
        change("scale", ask, wide, {})
    ends = {"a": {"values": {"1": "Never", "5": "Always"}}}
    assert column(change("scale", ask, wide, ends)[0], "s")[4] == pytest.approx((100 + 100 + 90) / 3)
    assert column(change("scale", {**ask, "lo": 0, "hi": 10}, wide, {})[0], "s")[4] == pytest.approx((50 + 100 + 90) / 3)     # typed: they all go that far
    with pytest.raises(Problem, match="a has answers from 1 to 5"):
        change("scale", {**ask, "score": "mean", "reverse": ["a"]}, wide, {})
    change("scale", {**ask, "score": "mean", "reverse": ["b"]}, wide, {})           # a is not turned round, so its ends do not matter


def test_a_scale_refuses_what_it_cannot_score():
    for o, words in (({"vars": ["a"], "reverse": []}, "at least two"), ({"reverse": ["zz"]}, "no variable"), ({"vars": ["a", "b"], "reverse": ["c"]}, "not one of the questions"), ({"into": "a"}, "already"), ({"lo": 5, "hi": 1}, "below the highest")):
        with pytest.raises(Problem, match=words):
            mood(**o)
    with pytest.raises(Problem, match="not a number"):
        change("scale", {"vars": ["q", "t"], "into": "s"})


def test_how_long_ago_with_no_second_date():
    df = pd.DataFrame({"start": pd.to_datetime(["2020-06-30", "2024-12-31", "2025-08-01", None])})
    got, _ = change("time_between", {"start": "start", "unit": "years", "until": "2025-06-30"}, df=df, about={})
    assert column(got, "years_since_start") == [5.0, 0.5, None, None] and got["settled"] == {"until": "2025-06-30"} and "1 case has a later date" in got["say"]
    got, _ = change("time_between", {"start": "start"}, df=df, about={})
    assert set(got["settled"]) == {"until"} and got["df"]["days_since_start"][0] > 2000
    with pytest.raises(Problem, match="days, weeks, months or years"):
        change("time_between", {"start": "start", "unit": "hours"}, df=df, about={})
