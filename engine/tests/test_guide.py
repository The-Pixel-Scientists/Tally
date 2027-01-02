"""What Basic's guide recommends runs, and what will not run is said before it
is pressed (issue #319); long questions stay apart where a label is cut
(#320); and the regression summary reads plainly (#322)."""

import threading
import time

import numpy as np
import pandas as pd
import pytest

from conftest import Study, data
from test_compare import KNOWN

from tally_engine import chooser, quality, transforms
from tally_engine.datasets import Problem
from tally_engine.procedures import cut_apart, load_all, run
from tally_engine.results import format_value


@pytest.fixture
def forms(files):
    """86 made-up feedback forms with a case number, a name for each, and a town with too many values to compare."""
    n = 86
    rng = np.random.default_rng(319)
    df = pd.DataFrame({"ID": np.arange(1.0, n + 1), "ref": [f"F{i:03d}" for i in range(n)], "rating": rng.integers(1, 6, n).astype(float), "after": rng.integers(1, 6, n).astype(float),
                       "income": np.round(rng.lognormal(10, 0.4, n), 2), "site": rng.integers(1, 4, n).astype(float), "year": np.arange(1940.0, 1940 + n)})
    return Study(files, df, known={"rating": {"measure": "ordinal"}, "after": {"measure": "ordinal"}, "site": {"measure": "nominal"}})


def kinds(s, goal, slots):
    return [c["kind"] for c in chooser.cautions(s.files, s.meta, goal, slots)]


def test_a_case_number_chosen_as_groups_is_cautioned_and_not_recommended_a_test(forms):
    slots = {"outcome": ["rating"], "groups": ["ID"]}
    (said,) = chooser.cautions(forms.files, forms.meta, "groups", slots)
    assert said["kind"] == "case_number" and said["variable"] == "ID" and "looks like a case number, not groups" in said["text"]
    found = chooser.suggest_tried(forms.files, forms.meta, "groups", slots)
    refused = {s["procedure"]: s["refused"] for s in found if "refused" in s}
    assert "86 groups, and this takes up to 50" in refused["kruskal_wallis"] and not found[-1]["best"]
    assert found[0]["best"] and "refused" not in found[0]
    run(found[0]["procedure"], {"slots": found[0]["slots"], "options": found[0]["options"]}, forms.files, forms.meta)
    assert kinds(forms, "groups", {"outcome": ["rating"], "groups": ["ref"]}) == ["case_number"]
    assert kinds(forms, "repeated", {"measures": ["rating", "ID", "after"]}) == ["case_number"]
    # a measure with its own value for every case is only wrong where groups are wanted
    assert kinds(forms, "groups", {"outcome": ["income"], "groups": ["site"]}) == []
    (bands,) = chooser.cautions(forms.files, forms.meta, "groups", {"outcome": ["rating"], "groups": ["income"]})
    assert bands["kind"] == "needs_bands" and "case number" not in bands["text"]
    assert kinds(forms, "relate", {"vars": ["year", "income"]}) == [], "years are not a case number"
    assert kinds(forms, "series", {"series": ["income"], "time": ["ID"]}) == [], "a time order is meant to count up"


def test_when_nothing_runs_nothing_is_recommended(forms):
    slots = {"time": ["income"], "event": ["rating"]}
    found = chooser.suggest_tried(forms.files, forms.meta, "survival", slots)
    assert found and not any(s["best"] for s in found) and "should have two" in found[0]["refused"]
    (said,) = chooser.cautions(forms.files, forms.meta, "survival", slots)
    assert said["kind"] == "refused" and "will not run on them as they are" in said["text"] and "should have two" in said["text"]


def test_the_guide_keeps_up_with_the_file(forms):
    """The answers are kept between the guide's steps, but not past a change to the file."""
    slots = {"outcome": ["income"], "groups": ["site"]}
    assert chooser.suggest_tried(forms.files, forms.meta, "groups", slots)[0]["procedure"] == "anova_oneway"
    first = chooser.suggest_tried(forms.files, forms.meta, "groups", slots)
    first[0]["title"] = "changed by whoever asked"
    assert chooser.suggest_tried(forms.files, forms.meta, "groups", slots)[0]["title"] == "One-way ANOVA"
    changed = {**forms.meta, "filter": {"expr": "site = 1"}}
    assert "only one group" in {s["procedure"]: s.get("refused", "") for s in chooser.suggest_tried(forms.files, changed, "groups", slots)}["anova_oneway"]


def test_two_questions_at_the_same_moment_share_one_trial(forms, monkeypatch):
    """The cautions and the suggestions are often asked for at once. The second could wait for a trial that had not started yet, which is an error."""
    begin, started = threading.Thread.start, []

    def slowly(self):
        if self.name == "tally-trial":
            started.append(self)
            time.sleep(0.2)
        begin(self)

    monkeypatch.setattr(threading.Thread, "start", slowly)
    slots, answers = {"outcome": ["income"], "groups": ["site"]}, []
    askers = [threading.Thread(target=lambda: answers.append(chooser.suggest_tried(forms.files, forms.meta, "groups", slots))) for _ in range(3)]
    for a in askers:
        a.start()
        time.sleep(0.03)
    for a in askers:
        a.join()
    assert len(started) == 1 and [a[0]["procedure"] for a in answers] == ["anova_oneway"] * 3


def test_a_big_file_is_judged_by_its_description(files, monkeypatch):
    """Nothing is run on a big file before it is asked for: the limits are read from the catalogue."""
    n = chooser.TRY_CASES + 1
    s = Study(files, pd.DataFrame({"y": np.arange(n) % 97.0, "town": np.arange(n) % 64.0, "word": [f"w{i % 3}" for i in range(n)]}), known={"town": {"measure": "nominal"}, "y": {"measure": "scale"}})
    monkeypatch.setattr(chooser, "run", lambda *a, **k: pytest.fail("an analysis was run"))
    found = {x["procedure"]: x for x in chooser.suggest_tried(files, s.meta, "groups", {"outcome": ["y"], "groups": ["town"]})}
    assert "64 groups" in found["anova_oneway"]["refused"] and found["means"]["best"]
    (said,) = chooser.cautions(files, s.meta, "groups", {"outcome": ["y"], "groups": ["town"]})
    assert said["kind"] == "refused" and "Combine some of them first" in said["text"]


@pytest.fixture(params=["tried", "by description"])
def towns(files, request, monkeypatch):
    """64 towns, 10 of them in the north, and a question asked only there; as a small file and as a big one, on which nothing is tried."""
    if request.param == "by description":
        monkeypatch.setattr(chooser, "TRY_CASES", 0)
    n = 640
    rng = np.random.default_rng(64)
    town = np.arange(n) % 64 + 1.0
    df = pd.DataFrame({"town": town, "north": (town <= 10).astype(float), "score": rng.normal(50, 10, n).round(3), "asked": np.where(town <= 10, rng.normal(50, 10, n).round(3), np.nan),
                       "answer": rng.integers(1, 61, n).astype(float)})
    return Study(files, df, known={x: {"measure": "nominal"} for x in ("town", "north", "answer")})


def anova(s, outcome):
    return next(x for x in chooser.suggest_tried(s.files, s.meta, "groups", {"outcome": [outcome], "groups": ["town"]}) if x["procedure"] == "anova_oneway")


def test_groups_are_counted_among_the_cases_a_test_uses(towns):
    """A filter, or a question asked of some, can leave few enough groups for a test."""
    def warned(outcome):
        return [w["kind"] for w in chooser.check_spec(towns.files, towns.meta, "anova_oneway", {"vars": [outcome], "by": ["town"]}) if w["kind"] == "many_groups"]

    assert "64 groups" in anova(towns, "score")["refused"] and warned("score")
    asked = anova(towns, "asked")
    assert asked["best"] and "refused" not in asked and not warned("asked")
    towns.meta["filter"] = {"expr": "north = 1"}
    assert anova(towns, "score")["best"] and not warned("score")
    towns.meta["filter"] = None
    towns.meta["split"] = ["north"]
    assert "refused" in anova(towns, "score") and warned("score"), "54 of them are in the south"


def test_a_table_too_large_to_read_is_not_recommended(towns):
    found = chooser.suggest_tried(towns.files, towns.meta, "relate", {"vars": ["town", "answer"]})
    table = next(x for x in found if x["procedure"] == "crosstabs")
    assert "too large to read" in table["refused"] and not table["best"]
    said = chooser.check_spec(towns.files, towns.meta, "crosstabs", {"rows": ["town"], "cols": ["answer"]})
    assert any(w["kind"] == "many_groups" and "a table of 64 by 60, too large to read" in w["text"] for w in said)
    fine = chooser.suggest_tried(towns.files, towns.meta, "relate", {"vars": ["town", "north"]})
    assert next(x for x in fine if x["procedure"] == "crosstabs")["best"], "64 towns by two is a long table, not one too large"


def test_the_guide_does_not_wait_for_a_slow_test(forms, monkeypatch):
    """An analysis cannot be stopped half way, so the answer comes without it, and what it finds is there the next time."""
    done, asked = threading.Event(), []

    def slow(procedure, *a, **k):
        asked.append(procedure)
        assert done.wait(60)
        raise Problem("It took its time to say no.")
    monkeypatch.setattr(chooser, "run", slow)
    monkeypatch.setattr(chooser, "TRY_SECONDS", 0.2)
    slots = {"outcome": ["income"], "groups": ["site"]}
    before = time.monotonic()
    found = chooser.suggest_tried(forms.files, forms.meta, "groups", slots)
    assert time.monotonic() - before < 30 and found[0]["best"] and "refused" not in found[0]
    (trial,) = [t for t in threading.enumerate() if t.name == "tally-trial"]
    done.set()
    trial.join(60)
    assert asked == [found[0]["procedure"]], "nothing is started once the guide has stopped waiting"
    later = {x["procedure"]: x.get("refused") for x in chooser.suggest_tried(forms.files, forms.meta, "groups", slots)}
    assert later[found[0]["procedure"]] == "It took its time to say no."


def test_what_takes_long_is_not_tried(files, monkeypatch):
    s = Study(files, pd.DataFrame({"a": [np.nan, *(np.arange(1, 40) % 7.0)], "b": np.arange(40) % 5.0, "times": [4000.0] * 40}))
    ran = []
    monkeypatch.setattr(chooser, "run", lambda procedure, *a, **k: ran.append(procedure))
    found = chooser.suggest_tried(files, s.meta, "missing", {"vars": ["a", "b"]})
    assert "multiple_imputation" in [x["procedure"] for x in found] and ran == ["missing_analysis"]
    # 40 rows that stand for 160,000 cases are a big file
    s.meta.update(weight="times", design={"kind": "frequency"})
    assert chooser.cases_worked_on(files, s.meta) == 160_000
    chooser.suggest_tried(files, s.meta, "missing", {"vars": ["a", "b"]})
    assert ran == ["missing_analysis"]


def test_a_number_that_predicts_survival_is_not_taken_for_groups(files):
    rng = np.random.default_rng(4)
    s = Study(files, pd.DataFrame({"months": rng.exponential(20, 90).round(1) + 0.1, "left": rng.integers(0, 2, 90).astype(float), "income": rng.normal(30000, 6000, 90).round(2),
                                   "ID": np.arange(1.0, 91), "ref": [f"r{i}" for i in range(90)]}), known={"left": {"measure": "nominal"}})
    assert kinds(s, "survival", {"time": ["months"], "event": ["left"], "by": ["income"]}) == []
    assert chooser.suggest_tried(files, s.meta, "survival", {"time": ["months"], "event": ["left"], "by": ["income"]})[0]["procedure"] == "cox"
    assert kinds(s, "survival", {"time": ["months"], "event": ["left"], "by": ["ID"]}) == ["case_number"]
    assert kinds(s, "survival", {"time": ["months"], "event": ["left"], "by": ["ref"]}) == ["case_number"]


def test_groups_with_no_order_are_not_offered_a_mixed_model(files):
    s = Study(files, data("study"), known={"region": {"measure": "nominal"}, "clinic": {"measure": "nominal"}})

    def offers(outcome):
        return [a["procedure"] for a in chooser.suggest_tried(files, s.meta, "predict", {"outcome": [outcome], "predictors": ["age"], "cluster": ["clinic"]})]

    offered = offers("region")
    assert "mixed" not in offered and "gee" not in offered and "regression_multinomial" in offered
    assert offers("score1")[0] == "mixed"


def test_no_recommendation_refuses_to_run(files):
    """Every goal, on many choices of variables, good and bad: what is recommended runs."""
    df = data("study").iloc[:300].copy()
    df["case"] = np.arange(1.0, len(df) + 1)
    df["town"] = np.random.default_rng(1).integers(1, 65, len(df)).astype(float)
    df["ref"] = [f"r{i}" for i in range(len(df))]
    df["same"] = 1.0
    s = Study(files, df.reset_index(drop=True), known={**KNOWN, "town": {"measure": "nominal"}})
    rng, ran = np.random.default_rng(7), 0
    names = [v["name"] for v in s.meta["variables"]]
    for goal in [g for g in chooser.GOALS if g["roles"] and g["id"] != "population"]:      # raking waits for figures only the person has
        for _ in range(12):
            slots = {r["id"]: [str(x) for x in rng.choice(names, size=int(rng.integers(max(1, r["min"]), max(1, min(r["max"] or 3, r["min"] + 1)) + 1)), replace=False)]
                     for r in goal["roles"] if r["min"] or rng.random() < 0.5}
            for best in [x for x in chooser.suggest_tried(files, s.meta, goal["id"], slots) if x["best"]]:
                try:
                    run(best["procedure"], {"slots": best["slots"], "options": best["options"]}, files, s.meta)
                except Problem as e:
                    pytest.fail(f"{goal['id']} {slots}: recommended {best['procedure']}, which refused: {e}")
                ran += 1
    assert ran > 60


MANY = [(p.id, slot.id, slot.most) for p in load_all().values() for slot in p.slots if slot.most]


@pytest.mark.parametrize("procedure, slot, most", MANY)
def test_the_most_groups_a_slot_says_it_takes_is_what_it_takes(files, procedure, slot, most):
    """Slot.most is what the guide and Expert's dialog go by, so it must be the limit the analysis keeps."""
    p = load_all()[procedure]

    def refused(k):
        n = k * 12
        rng = np.random.default_rng(3)
        df = pd.DataFrame({"many": np.arange(n) % k + 1.0, "few": rng.integers(1, 4, n).astype(float), "two": rng.integers(0, 2, n).astype(float),
                           **{f"m{i}": rng.normal(50, 10, n).round(3) for i in range(3)}})
        s = Study(files, df, known={"many": {"measure": "nominal"}, "few": {"measure": "nominal"}, "two": {"measure": "nominal"}})
        slots, spare = {}, ["m0", "m1", "m2"]
        for x in p.slots:
            if x.id == slot:
                slots[x.id] = ["many"]
            elif x.min:
                grouping = x.measures and "scale" not in x.measures or x.id in ("row", "column", "rows", "cols")
                slots[x.id] = ["two"] if x.id == "event" else ["few"] if grouping else [spare.pop(0) for _ in range(x.min)]
        if slot == "factors" and procedure in ("regression_logistic", "glm", "regression_ordinal", "regression_multinomial"):
            slots["dependent"] = [{"regression_logistic": "two"}.get(procedure, "few")]
        if p.one_of and not slots.get("covariates") and slot != "factors":
            slots["covariates"] = [spare.pop(0)]
        if procedure == "key_drivers":
            slots["covariates"] = [spare.pop(0)]  # It shares out between two or more.
        if procedure == "multiple_response":
            slots["vars"] = ["few", "two"]
        if procedure in ("question_grid", "net_score"):
            slots["vars"] = ["few"]
        try:
            run(procedure, {"slots": slots, "options": {}}, files, s.meta)
        except Problem as e:
            return str(e)
        return ""

    assert str(most + 1) in refused(most + 1), refused(most + 1)
    assert str(most) not in refused(most), refused(most)


def test_experts_dialog_says_when_there_are_too_many_groups(forms):
    said = chooser.check_spec(forms.files, forms.meta, "kruskal_wallis", {"vars": ["income"], "by": ["ID"]})
    assert any(w["kind"] == "many_groups" and w["slot"] == "by" and "takes up to 50" in w["text"] for w in said)
    assert not any(w["kind"] == "many_groups" for w in chooser.check_spec(forms.files, forms.meta, "kruskal_wallis", {"vars": ["income"], "by": ["site"]}))


# ---------------------------------------------------------------- long questions

BEFORE = "How confident do you feel about managing your money? (before the workshop)"
AFTER = BEFORE.replace("before", "after")


def test_labels_are_cut_where_they_do_not_differ():
    assert cut_apart("Age", [BEFORE]) == "Age"
    assert cut_apart(BEFORE, ["Age"], 40) == "How confident do you feel about…", "after a whole word"
    assert cut_apart("Unternehmensverantwortung heute", [], 20) == "Unternehmensverantw…"
    assert cut_apart(BEFORE, [AFTER], 40) == "How confident do… (before the workshop)" and cut_apart(AFTER, [BEFORE], 40) == "How confident do… (after the workshop)"
    assert cut_apart(AFTER, [BEFORE], 60).endswith("(after the workshop)"), "both are cut alike, though “after” alone would just fit"
    asked = [f"Thinking of the {w} workshop you came to, how satisfied were you with the {x} overall?" for w in ("first", "second") for x in ("room", "speaker")]
    cut = [cut_apart(t, [o for o in asked if o != t], 60) for t in asked]
    assert cut[0] == "Thinking of the… first… room overall?" and len(set(cut)) == 4 and all(len(c) <= 60 for c in cut)


def test_before_and_after_stay_apart_throughout_a_result(files):
    rng = np.random.default_rng(320)
    x = rng.integers(1, 5, 80).astype(float)
    s = Study(files, pd.DataFrame({"q_before": x, "q_after": np.minimum(5, x + rng.integers(0, 2, 80))}),
              known={"q_before": {"label": BEFORE, "measure": "ordinal"}, "q_after": {"label": AFTER, "measure": "ordinal"}})
    out = s.run("wilcoxon", {"slope": True}, first=["q_before"], second=["q_after"]).result
    chart = next(b["chart"] for b in out["blocks"] if b["type"] == "chart")
    assert "(before the workshop)" in chart["labels"][0] and "(after the workshop)" in chart["labels"][1]
    for text in (chart["headline"], chart["description"], *(b["text"] for b in out["blocks"] if b["type"] == "sentence")):
        assert "before the workshop" in text and "after the workshop" in text, text


# ---------------------------------------------------------------- the regression summary

def test_a_model_that_explains_nothing_says_so_plainly(files):
    rng = np.random.default_rng(322)
    s = Study(files, pd.DataFrame({"y": rng.normal(size=400), "x": rng.normal(size=400)}))
    out = s.run("regression_linear", dependent=["y"], covariates=["x"])
    said = [b["text"] for b in out.result["blocks"] if b["type"] == "sentence" and not b.get("plain")][0]
    assert "The model explained 0." in said and "no more than could be expected by chance (R² = 0.00" in said and "significantly explain" not in said and "effect" not in said.split("No single")[0]
    adjusted = next(c for c in out.table("Model summary")["columns"] if c["key"] == "adj")
    assert adjusted["format"] == "num3"


def test_shares_and_effect_sizes_keep_three_places():
    assert [format_value(v, "num3") for v in (-7.54e-4, 0.0034, -7.54e-5, 1.0, None)] == ["-0.001", "0.003", "0.000", "1.000", ""]


def test_a_test_against_a_figure_asks_for_the_figure(files):
    """It ran against nought, and then said "against the 0 you named" to a person who had named nothing."""
    rng = np.random.default_rng(11)
    df = pd.DataFrame({"score": rng.normal(6, 1, 60).round(2), "came": rng.choice(["Yes", "No"], 60), "ticked": rng.integers(0, 2, 60).astype(float), "side": rng.choice(["Left", "Right"], 60), "late": rng.choice(["N", "Y"], 60)})
    s = Study(files, df, known={"ticked": {"measure": "nominal"}})

    def asked(name):
        return {x["procedure"]: x for x in chooser.suggest_tried(s.files, s.meta, "value", {"vars": [name]})}

    score = asked("score")
    for p in ("ttest_one", "bayes_ttest_one"):
        assert score[p]["ask"]["option"] == "value" and "target" in score[p]["ask"]["text"] and "start" not in score[p]["ask"], "no figure is right by default"
        assert score[p]["ask"]["needs"].startswith("Give the figure")
    assert "ask" not in score["normality"]
    # A share is of one answer, so the words say which, and it is the yes of a yes and no.
    for p in ("binomial_test", "bayes_proportion"):
        for name, answer in (("came", "Yes"), ("ticked", "1"), ("side", "Left"), ("late", "Y")):
            s_ = asked(name)[p]
            assert f"who answered “{answer}”" in s_["ask"]["text"] and s_["ask"]["start"] == 0.5, (p, name)
            said = next(b["text"] for b in run(p, {"slots": s_["slots"], "options": {**s_["options"], "proportion": 0.4}}, s.files, s.meta)["blocks"] if b.get("plain"))
            assert f"“{answer}”" in said and "the 40% you named" in said
            as_a_percentage = run(p, {"slots": s_["slots"], "options": {**s_["options"], "proportion": 40}}, s.files, s.meta)["blocks"]
            assert next(b["text"] for b in as_a_percentage if b.get("plain")) == said, "40 is 40%"


def test_what_a_test_leaves_out_is_said(files):
    """Two things chosen of three, and the third dropped without a word."""
    rng = np.random.default_rng(12)
    n = 120
    df = pd.DataFrame({"plan": rng.choice(["Basic", "Plus"], n), "left": rng.choice(["Yes", "No"], n), "heard": rng.choice(["Friend", "Advert", "Search"], n), "age": rng.integers(18, 80, n).astype(float), "calls": rng.poisson(3, n).astype(float)})
    s = Study(files, df, known={"calls": {"measure": "scale"}})
    mixed = chooser.suggest_tried(s.files, s.meta, "groups", {"outcome": ["left", "age", "calls"], "groups": ["plan"]})
    assert mixed[0]["procedure"] == "summary_table" and mixed[0]["best"] and mixed[0]["slots"] == {"vars": ["left", "age", "calls"], "by": ["plan"]} and "does not use" not in mixed[0]["why"]
    why = {x["procedure"]: x["why"] for x in mixed}
    assert why["crosstabs"].endswith("It does not use age and calls.") and why["ttest_independent"].endswith("It does not use left.")
    assert chooser.suggest(s.meta, "groups", {"outcome": ["age", "calls"], "groups": ["plan"]})[0]["procedure"] == "ttest_independent", "one kind of measure has a test for all of it"
    # Clusters on the one number would be its low and high ends.
    themes = chooser.suggest(s.meta, "structure", {"vars": ["left", "heard", "age"]})
    assert [x["procedure"] for x in themes][:2] == ["crosstabs", "kmeans"] and themes[1]["why"].endswith("It does not use left and heard.")
    assert chooser.suggest(s.meta, "structure", {"vars": ["left", "age", "calls"]})[0]["procedure"] == "kmeans"
    some = chooser.suggest(s.meta, "relate", {"vars": ["left", "heard", "age", "calls"]})
    assert some[0]["procedure"] == "summary_table" and {x["procedure"]: x["slots"] for x in some}["crosstabs"] == {"rows": ["left"], "cols": ["heard"]}, "both kinds have a test, and neither of them leaves out its own"


def after(files, meta, c, second=False):
    """What the guide goes on with once the button is pressed: the file, and what is in each place."""
    c = {**c, **c["or"]} if second else c
    done = transforms.apply(files, meta["id"], c["fix"]["op"], c["fix"])
    return files.read_meta(done["new_file"]["id"]) if done.get("new_file") else done["meta"]


def test_a_set_of_questions_in_words_is_not_a_dead_end(files):
    """The guide said that no test fits, with the button that would mend it left on the page before."""
    rng = np.random.default_rng(13)
    words = ["Strongly disagree", "Disagree", "Neither", "Agree", "Strongly agree"]
    s = Study(files, pd.DataFrame({**{f"q{i}": rng.choice(words, 80) for i in range(3)}, **{f"r{i}": rng.choice(["Right", "Wrong"], 80) for i in range(3)}, **{f"b{i}": rng.choice(["Shell", "BP", "Esso"], 80) for i in range(2)}}))
    for goal, slots, best in (("scale", {"items": ["q0", "q1", "q2"]}, "reliability"), ("scale", {"items": ["r0", "r1", "r2"]}, "reliability"), ("repeated", {"measures": ["q0", "q1"]}, "wilcoxon")):
        s = Study(files, files.read_frame(s.meta))
        (c,) = chooser.cautions(files, s.meta, goal, slots)
        assert c["kind"] == "ratings_as_words" and "umber" in c["fix_label"]
        assert chooser.suggest(after(files, s.meta, c), goal, slots)[0]["procedure"] == best
    # Two answers to choose from need no numbers to be compared, and brands have none to give.
    s = Study(files, files.read_frame(s.meta))
    assert kinds(s, "repeated", {"measures": ["r0", "r1"]}) == [] and chooser.suggest(s.meta, "repeated", {"measures": ["r0", "r1"]})[0]["procedure"] == "mcnemar"
    assert kinds(s, "repeated", {"measures": ["b0", "b1"]}) == [] and chooser.suggest(s.meta, "repeated", {"measures": ["b0", "b1"]})[0]["procedure"] == "crosstabs"
    assert kinds(s, "scale", {"items": ["b0", "b1"]}) == []


def test_a_series_with_several_rows_a_month_is_added_up_or_averaged(files):
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    df = pd.DataFrame([(m, shop, 100.0 * (i + 1) + 10 * j) for i, m in enumerate(months) for j, shop in enumerate(("Hull", "Leeds"))], columns=["Month", "Shop", "Sales"])
    s = Study(files, df)
    (c,) = chooser.cautions(files, s.meta, "series", {"series": ["Sales"], "time": ["Month"]})
    assert c["kind"] == "several_a_period" and "24 rows for 12 different values of Month" in c["text"]
    for second, january in ((False, 210), (True, 105)):
        made = after(files, s.meta, c, second)
        slots = {**c, **(c["or"] if second else {})}["fills"]
        got = files.read_frame(made)
        assert len(got) == 12 and got.set_index("Month")[slots["series"]]["Jan"] == january
        best = chooser.suggest_tried(files, made, "series", {k: [v] for k, v in slots.items()})[0]
        assert best["best"] and "refused" not in best and "several_a_period" not in kinds(Study(files, got), "series", {k: [v] for k, v in slots.items()})
    one = Study(files, df[df.Shop == "Hull"].reset_index(drop=True))
    assert "several_a_period" not in kinds(one, "series", {"series": ["Sales"], "time": ["Month"]})


def test_a_number_to_weight_by_opens_its_bands(files):
    s = Study(files, pd.DataFrame({"Age": np.arange(18.0, 78), "Spent": np.arange(60) * 7.5, "Age_band": ["x", "y"] * 30}))
    age, spent = chooser.cautions(files, s.meta, "population", {"vars": ["Age", "Spent"]})
    assert age["change"] == "bins" and age["values"] == {"var": ["Age"], "into": "Age_band2", "method": "cutpoints", "cuts": "24, 34, 44, 54, 64"} and age["fix_label"] == "Cut Age into bands"
    assert "cuts" not in spent["values"], "only the person knows where a census cuts an amount"


@pytest.mark.parametrize("freq", ["7D", "MS", "QS", "YS"])
def test_dates_already_a_week_or_more_apart_are_the_periods(files, freq):
    """Three shops' figures for each month were added up by week, with a nought for each week between."""
    when = pd.date_range("2015-01-01", periods=36, freq=freq)
    df = pd.DataFrame([(w, shop, 100.0 + i) for i, w in enumerate(when) for shop in "abc"], columns=["When", "Shop", "Sales"])
    for rows in (df, df[:3 * 9]):
        s = Study(files, rows.reset_index(drop=True))
        (c,) = chooser.cautions(files, s.meta, "series", {"series": ["Sales"], "time": ["When"]})
        assert "every" not in c["fix"]
        got = files.read_frame(after(files, s.meta, c))
        assert len(got) == len(rows) / 3 and (got["Sales_sum"] >= 300).all()


def test_a_date_for_each_visit_is_added_up_by_month_with_none_skipped(files):
    """Gifts come on any day, so a figure a day goes up and down by who came: a month's worth is what can be followed."""
    rng = np.random.default_rng(15)
    days = pd.Timestamp("2023-01-05") + pd.to_timedelta(np.sort(rng.integers(0, 700, 300)), unit="D")
    df = pd.DataFrame({"Seen": days, "Given": rng.gamma(2, 20, 300).round(2)})
    df = df[~df.Seen.between("2023-08-01", "2023-08-31")].reset_index(drop=True)            # shut in August
    s = Study(files, df)
    (c,) = chooser.cautions(files, s.meta, "series", {"series": ["Given"], "time": ["Seen"]})
    assert c["fix"]["every"] == "month" and c["fix_label"] == "Add up Given for each month" and "different days" in c["text"]
    got = files.read_frame(after(files, s.meta, c)).set_index("Seen")
    assert len(got) == 24 and got.loc["2023-08-01", "Given_sum"] == 0 and got.loc["2023-08-01", "N_cases"] == 0, "a month with nobody in it is nought, and not left out"
    assert got["Given_sum"].sum() == pytest.approx(df.Given.sum()) and got.loc["2023-02-01", "Given_sum"] == pytest.approx(df[df.Seen.dt.strftime("%Y-%m") == "2023-02"].Given.sum())
    average = files.read_frame(after(files, s.meta, c, second=True)).set_index("Seen")
    assert np.isnan(average.loc["2023-08-01", "Given_mean"]), "there is no average of nobody"
    weeks = df[df.Seen < "2023-05-01"].reset_index(drop=True)
    w = Study(files, weeks)
    (c,) = chooser.cautions(files, w.meta, "series", {"series": ["Given"], "time": ["Seen"]})
    assert c["fix"]["every"] == "week" and set(files.read_frame(after(files, w.meta, c))["Seen"].dt.day_of_week) == {0}


def test_the_season_comes_from_the_dates(files):
    """Twelve is right for months. A figure a day was fitted a season of 12 days."""
    n = 60
    y = np.arange(n) + 10 * np.sin(np.arange(n)) + np.random.default_rng(16).normal(0, 1, n)
    for freq, season in (("D", 7), ("B", 5), ("W", 52), ("MS", 12), ("QS", 4), ("YS", 0)):
        s = Study(files, pd.DataFrame({"when": pd.date_range("1960-01-01", periods=n, freq=freq), "y": y}))
        found = {x["procedure"]: x for x in chooser.suggest_tried(files, s.meta, "series", {"series": ["y"], "time": ["when"]})}
        assert found["smoothing"]["options"]["period"] == season and "refused" not in found["smoothing"], freq
        assert not [b for b in s.run("smoothing", {"period": season}, series=["y"], time=["when"]).result["blocks"] if "no figure in the file" in b.get("text", "")], freq
    s = Study(files, pd.DataFrame({"when": [f"{2010 + i // 4} Q{i % 4 + 1}" for i in range(n)], "y": y}))
    assert chooser.suggest_tried(files, s.meta, "series", {"series": ["y"], "time": ["when"]})[0]["options"]["period"] == 4
    short = Study(files, pd.DataFrame({"when": pd.date_range("2024-01-01", periods=11, freq="MS"), "y": y[:11]}))
    assert chooser.suggest_tried(files, short.meta, "series", {"series": ["y"], "time": ["when"]})[0]["options"]["horizon"] == 3, "eleven months say little of the next twelve"
    left = pd.DataFrame({"when": pd.date_range("2020-01-01", periods=n, freq="MS"), "y": y}).drop([7, 8]).reset_index(drop=True)
    said = [b["text"] for b in Study(files, left).run("smoothing", series=["y"], time=["when"]).result["blocks"] if "no figure in the file" in b.get("text", "")]
    assert len(said) == 1 and said[0].startswith("2 months between the first and the last have no figure")


def test_a_number_chosen_as_the_groups_is_cut_into_bands(files):
    """Score by Age was a test that would not run and a table with 60 rows, with where to go in words."""
    rng = np.random.default_rng(19)
    df = pd.DataFrame({"Age": rng.integers(18, 80, 240).astype(float), "Pay": rng.gamma(3, 9000, 240).round(), "Score": rng.normal(50, 9, 240).round(1),
                                   "After": rng.normal(52, 9, 240).round(1), "Team": rng.choice(list("abc"), 240)})
    for goal, slots, role in (("groups", {"outcome": ["Score"], "groups": ["Age"]}, "groups"), ("groups", {"outcome": ["Team"], "groups": ["Pay"]}, "groups"),
                              ("describe", {"vars": ["Score"], "by": ["Pay"]}, "by"), ("repeated", {"measures": ["Score", "After"], "groups": ["Age"]}, "groups")):
        s = Study(files, df)
        (c,) = chooser.cautions(files, s.meta, goal, slots)
        assert c["kind"] == "needs_bands" and ("or" in c) is (slots.get("outcome", slots.get("vars")) == ["Score"])
        made = after(files, s.meta, c)
        now = {**slots, role: [c["becomes"]]}
        assert kinds(Study(files, files.read_frame(made)), goal, now) in ([], ["one_answer"]) and "refused" not in chooser.suggest_tried(files, made, goal, now)[0], goal
        if "or" in c:
            assert chooser.suggest_tried(files, s.meta, c["or"]["goal"], c["or"]["fills"])[0]["procedure"] == "correlations"
    assert "ten years" in chooser.cautions(files, s.meta, "groups", {"outcome": ["Score"], "groups": ["Age"]})[0]["text"]


def test_a_series_is_offered_the_one_variable_that_says_when(files):
    """The guide said to go back a page and add the time order, with a column called Month in the file."""
    months = [f"{m} {y}" for y in (2023, 2024) for m in ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")]
    df = pd.DataFrame({"when": months, "sales": np.arange(24.0) * 3 % 17 + 100, "notes": ["Good"] * 23 + ["Christmas 2024"], "town": ["Hull", "Leeds", "York", "Bath"] * 6})
    s = Study(files, df)
    (c,) = chooser.cautions(files, s.meta, "series", {"series": ["sales"]})
    assert c["kind"] == "time_order" and c["fills"] == {"time": "when"} and c["fix_label"] == "Use when for the time order"
    assert "time_order" not in kinds(s, "series", {"series": ["sales"], "time": ["when"]}) and "time_order" not in kinds(s, "series", {}) and "time_order" not in kinds(s, "relate", {"vars": ["sales"]})
    for time, offered in ((pd.date_range("2024-01-01", periods=24), True), ([f"2024 Q{i % 4 + 1}" for i in range(24)], True), (np.arange(2001.0, 2025), "year"), (np.arange(24.0), False),
                          ([m[:3] for m in months], False), ([f"{m[:3]}-{m[-2:]}" for m in months], True),
                          ([f"Shop {i}" for i in range(24)], False), ([None, *months[1:]], False)):
        name = "year" if offered == "year" else "x"
        said = kinds(Study(files, pd.DataFrame({name: time, "sales": df["sales"]})), "series", {"series": ["sales"]})
        assert ("time_order" in said) is bool(offered), (name, offered)
    # Two that could say it, and it is for the person to choose.
    assert "time_order" not in kinds(Study(files, df.assign(day=pd.date_range("2024-01-01", periods=24))), "series", {"series": ["sales"]})


def test_amounts_are_added_up_for_each_group(files):
    """The commonest thing asked of a list of donations or hours: how much each comes to."""
    df = pd.DataFrame({"fund": ["Roof", "Food", "Food", "Roof", "Trips", "Food"] * 5, "Donation (£)": [5.0, 10, 20.5, 5, 2.5, 7] * 5, "rate_per_hour": [12.5, 13, 14, 15, 16, 17] * 5})
    s = Study(files, df)
    money, rate = s.meta["variables"][1]["name"], s.meta["variables"][2]["name"]
    first = chooser.fitting(s.meta, "describe", {"vars": [money], "by": ["fund"]})[0]
    assert (first["procedure"], first["options"]["total"], first["options"]["order"]) == ("means", True, "total")
    out = s.run("means", first["options"], **first["slots"])
    table = next(b for b in out.result["blocks"] if b["type"] == "table")
    assert [(r["g0"], r["sum"], round(r["share"], 6)) for r in table["rows"]] == [("Food", 187.5, 75), ("Roof", 50, 20), ("Trips", 12.5, 5), ("Total", 250, 100)]
    assert "comes to £250.00 over 30 cases. The most is from “Food” (£187.50, 75%) and the least from “Trips” (£12.50, 5%)" in out.result["blocks"][0]["text"]
    # A rate is not added up, nor anything in a weighted sample; and with no groups the sum is in the one table.
    assert chooser.fitting(s.meta, "describe", {"vars": [rate], "by": ["fund"]})[0]["procedure"] == "explore"
    assert "sum" in chooser.fitting(s.meta, "describe", {"vars": [money], "by": []})[0]["options"]["stats"]
    assert not any(map(chooser.adds_up, ({"name": n, "type": "number", "measure": "scale"} for n in ("salary", "average_spend", "Cost_per_head", "age", "total_score", "income"))))


def test_a_few_round_sums_are_money_and_not_groups(files):
    """£5, £10 and £20 opened as Groups in order, so nobody was told what they came to."""
    s = Study(files, pd.DataFrame({"Donation": [5, 10, 20] * 9, "Pledge (£)": [25, 50, 100] * 9, "spend_band": [1, 2, 3] * 9, "Spend": [1, 2, 3] * 9, "Nights": [1, 2, 7] * 9, "Number of children": [0, 1, 2] * 9, "Children group": [1, 2, 3] * 9, "region": [11, 12, 13] * 9}))
    assert [v["measure"] for v in s.meta["variables"]] == ["scale", "scale", "ordinal", "ordinal", "scale", "scale", "ordinal", "nominal"]


def test_money_going_both_ways_has_no_shares(files):
    s = Study(files, pd.DataFrame({"who": ["a", "b", "c"] * 4, "paid": [10.0, -30, 5] * 4}))
    table = next(b for b in s.run("means", {"total": True}, vars=["paid"], by=["who"]).result["blocks"] if b["type"] == "table")
    assert [r["sum"] for r in table["rows"]] == [40, -120, 20, -60] and "share" not in {c["id"] if "id" in c else c.get("key") for c in table["columns"]}


def test_a_staff_number_is_nothing_to_average_and_a_date_is_told_once(files):
    s = Study(files, pd.DataFrame({"Staff no": np.random.default_rng(1).permutation(np.arange(1000, 1060)), "Number sold": np.random.default_rng(2).permutation(np.arange(1000, 1060)), "pay": np.arange(60) % 17 + 0.5, "started": pd.date_range("2024-01-03", periods=60, freq="9D")}))
    (said,) = chooser.cautions(files, s.meta, "describe", {"vars": ["Staff_no"]})
    assert said["kind"] == "case_number" and "known by" in said["text"]
    assert "case_number" not in kinds(s, "describe", {"vars": ["Number_sold"]})
    assert kinds(s, "describe", {"vars": ["pay"], "by": ["started"]}) == ["dates_apart"]


def test_several_answers_in_one_cell_are_given_a_variable_each(files):
    rng = np.random.default_rng(6)
    tools = ["Excel", "SPSS", "R", "Tableau, Power BI or similar"]
    df = pd.DataFrame({"Tools you use": [", ".join(t for t in tools if rng.random() < (0.7 if t == "SPSS" else 0.4)) or "None of these" for _ in range(120)],
                       "often": rng.choice(["Weekly", "Monthly", "Never"], 120), "score": rng.integers(0, 50, 120)})
    s = Study(files, df)
    name = s.meta["variables"][0]["name"]
    (c,) = chooser.cautions(files, s.meta, "describe", {"vars": [name, "often"]})
    assert c["kind"] == "several_in_a_cell" and len(c["fills"]["vars"]) == 6 and c["fills"]["vars"][-1] == "often" and "every mix counts" in c["text"]
    made = after(files, s.meta, c)
    assert {n for n in c["fills"]["vars"]} <= {v["name"] for v in made["variables"]}
    best = chooser.suggest_tried(files, made, "describe", {"vars": c["fills"]["vars"][:-1]})[0]
    assert best["procedure"] == "multiple_response" and chooser.cautions(files, made, "describe", c["fills"]) == []
    # Once they are made, the cell is still no thing to count, and those made from it are used.
    (again,) = chooser.cautions(files, made, "describe", {"vars": [name, "often"]})
    assert again["kind"] == "several_in_a_cell" and "fix" not in again and again["fills"] == c["fills"] and again["fix_label"] == "Use the answers made from it"
    # As the groups, one of them at a time.
    (c,) = chooser.cautions(files, s.meta, "groups", {"outcome": ["score"], "groups": [name]})
    assert "commonest, “SPSS”" in c["text"] and c["fills"] == {"groups": [next(v["name"] for v in made["variables"] if v["label"] == "SPSS")]}
    assert "refused" not in chooser.suggest_tried(files, after(files, s.meta, c), "groups", {"outcome": ["score"], **c["fills"]})[0]
    towns = Study(files, pd.DataFrame({"town": ["Leeds, UK", "York, UK", "Hull, UK", "Lyon, France", "Paris, France"] * 6}))
    assert "several_in_a_cell" not in kinds(towns, "describe", {"vars": ["town"]})


def test_a_yes_or_no_is_told_for_each_group_whichever_was_picked_first(files):
    rng = np.random.default_rng(7)
    s = Study(files, pd.DataFrame({"priority": rng.choice(["P1 - Critical", "P2 - High", "P3 - Low"], 200), "met": rng.choice(["Yes", "No"], 200), "seen": rng.choice([0, 1], 200)}),
              known={"seen": {"measure": "nominal", "values": {"0": "No", "1": "Yes"}}})
    for vs, rows in ((["priority", "met"], "met"), (["met", "priority"], "met"), (["priority", "seen"], "seen"), (["seen", "met"], "seen")):
        best = chooser.suggest_tried(files, s.meta, "relate", {"vars": vs})[0]
        assert best["procedure"] == "crosstabs" and best["slots"]["rows"] == [rows], vs


def test_a_blood_pressure_is_split_before_it_is_compared(files, study):
    rng = np.random.default_rng(3)
    low = rng.integers(60, 95, 60)
    s = study(pd.DataFrame({"BP": [f"{a + b}/{a}" for a, b in zip(low, rng.integers(30, 60, 60))], "smoker": ["Yes", "No"] * 30}))
    (c,) = [c for c in chooser.cautions(files, s.meta, "groups", {"outcome": ["BP"], "groups": ["smoker"]}) if c["variable"] == "BP"]
    assert c["kind"] == "two_readings" and c["becomes"] == "BP_systolic" and "the diastolic is beside it" in c["text"]
    after = transforms.apply(files, s.meta["id"], c["fix"]["op"], {k: v for k, v in c["fix"].items() if k != "op"})["meta"]
    assert [v["name"] for v in after["variables"]] == ["BP", "BP_systolic", "BP_diastolic", "smoker"]
    assert not chooser.cautions(files, after, "groups", {"outcome": ["BP_systolic"], "groups": ["smoker"]})


def test_what_is_allowed_for_is_held_steady_whatever_kind_it_is(files, study):
    """A block or a region is held steady as groups are, and a yes or no answer is asked of a model."""
    rng = np.random.default_rng(12)
    n = 120
    block, dose = np.tile(list("ABCD"), 30), np.repeat(["none", "some", "much"], 40)
    s = study(pd.DataFrame({"block": block, "dose": dose, "wet": rng.normal(15, 1, n), "yield_": 6 + (dose == "much") + rng.normal(0, 0.5, n), "fell": np.where(rng.random(n) < 0.4, "Yes", "No"), "kind": rng.choice(["x", "y", "z"], n)}))

    def first(goal, **slots):
        (best, *_) = chooser.suggest_tried(files, s.meta, goal, slots)
        assert "refused" not in best and "does not use" not in best["why"], best
        out = run(best["procedure"], {"slots": best["slots"], "options": best["options"]}, files, s.meta)
        return best, out

    best, out = first("groups", outcome=["yield_"], groups=["dose"], allow=["block", "wet"])
    assert best["procedure"] == "anova_factorial" and best["slots"]["factors"] == ["dose"] and best["slots"]["blocks"] == ["block"] and best["slots"]["covariates"] == ["wet"]
    assert "block and wet held steady" in best["why"] and "with block held steady" in str(out)
    best, out = first("groups", outcome=["fell"], groups=["dose"], allow=["block"])
    assert best["procedure"] == "regression_logistic" and best["slots"]["factors"] == ["dose", "block"]
    assert first("groups", outcome=["kind"], groups=["dose"], allow=["wet"])[0]["procedure"] == "regression_multinomial"
    best, _ = first("relate", vars=["wet", "yield_"], allow=["block"])
    assert best["procedure"] == "regression_linear" and best["slots"]["factors"] == ["block"]
    best, out = first("relate", vars=["dose", "fell"], allow=["block"])
    assert best["slots"]["layer"] == ["block"] and "Where block = A, there was no" in str(out)
    assert first("relate", vars=["dose", "yield_"], allow=["block"])[0]["procedure"] == "anova_factorial"


def test_a_count_of_a_few_has_the_model_for_counts_first(files, study):
    rng = np.random.default_rng(5)
    x = rng.normal(size=200)
    s = study(pd.DataFrame({"orchid_count": rng.negative_binomial(1.5, 1.5 / (1.5 + np.exp(.8 + .4 * x))).astype(float), "score": rng.integers(0, 28, 200).astype(float),
                            "fall_count": rng.poisson(1.2, 200).astype(float), "x": x, "ward": np.repeat(np.arange(20.0), 10)}), known={"fall_count": {"measure": "scale"}, "orchid_count": {"measure": "scale"}})
    asked = lambda y: chooser.suggest_tried(files, s.meta, "predict", {"outcome": [y], "predictors": ["x"]})
    first = asked("orchid_count")[0]
    assert first["procedure"] == "glm" and first["options"]["family"] == "negbin" and first["why"].startswith("orchid_count is a count, and none in ")
    assert (first := asked("fall_count")[0])["procedure"] == "glm" and first["options"]["family"] == "poisson"
    assert asked("score")[0]["procedure"] == "regression_linear"
    mixed = chooser.suggest_tried(files, s.meta, "predict", {"outcome": ["fall_count"], "predictors": ["x"], "cluster": ["ward"]})[0]
    assert mixed["procedure"] == "mixed" and mixed["options"] == {"family": "poisson"} and mixed["why"].endswith("fall_count is a count, so it is modelled as one.")
    told = s.run("glm", {"family": "poisson"}, dependent=["orchid_count"], covariates=["x"])
    assert any("varies more than a Poisson model allows" in n for n in told.notices())
    assert not any("Poisson" in n for n in s.run("glm", {"family": "poisson"}, dependent=["fall_count"], covariates=["x"]).notices())


def test_a_few_long_waits_put_the_test_on_ranks_first_and_it_says_why(files, study):
    rng = np.random.default_rng(3)
    team = np.repeat(["Desk", "Field", "Networks"], 60)
    long_tail = np.exp(rng.normal(2, 1.1, 180))
    s = study(pd.DataFrame({"wait": long_tail, "steady": rng.normal(50, 8, 180), "team": team, "two": np.tile(["a", "b"], 90), "apart": np.where(team == "Field", 400, 10) + rng.normal(0, 2, 180)}), known={"wait": {"label": "Wait (hours)"}})
    asked = lambda goal, **slots: chooser.suggest_tried(files, s.meta, goal, slots)
    first, second = asked("groups", outcome=["wait"], groups=["team"])[:2]
    assert (first["procedure"], second["procedure"]) == ("kruskal_wallis", "anova_oneway") and first["best"]
    assert first["why"].startswith("For Wait, half the cases are at ") and "\u00a0min or less, and the average is " in first["why"]
    assert asked("groups", outcome=["wait"], groups=["two"])[0]["procedure"] == "mann_whitney"
    assert asked("groups", outcome=["steady"], groups=["team"])[0]["procedure"] == "anova_oneway"
    assert asked("groups", outcome=["apart"], groups=["team"])[0]["procedure"] == "anova_oneway", "one team far above the rest is a difference"
    assert asked("relate", vars=["wait", "steady"])[0]["options"] == {"method": "spearman"}
    assert asked("groups", outcome=["wait"], groups=["wait"]) is not None and asked("relate", vars=["wait", "wait"]) is not None, "same_twice says what is wrong with that"
    assert asked("relate", vars=["apart", "steady"])[0]["options"] == {"method": "pearson"}


def test_a_price_is_no_count(files, study):
    rng = np.random.default_rng(5)
    s = study(pd.DataFrame({"visits": rng.poisson(3, 80).astype(float), "price": rng.integers(1000, 9000, 80).astype(float), "x": rng.normal(size=80)}))
    asked = lambda y: [r["procedure"] for r in chooser.suggest(s.meta, "predict", {"outcome": [y], "predictors": ["x"]})]
    assert "glm" in asked("visits") and "glm" not in asked("price")


def test_a_few_doses_are_groups_and_many_amounts_are_not(files, study):
    s = study(pd.DataFrame({"dose": ["0 kg/ha", "100 kg/ha", "200 kg/ha"] * 20, "rent": [f"£{400 + 7 * i}" for i in range(60)], "y": np.arange(60.0)}))
    kinds = lambda **slots: [c["kind"] for c in chooser.cautions(files, s.meta, "groups", {"outcome": ["y"], **slots})]
    assert "numbers_as_text" not in kinds(groups=["dose"])
    assert "numbers_as_text" in kinds(groups=["rent"])


def test_columns_that_add_up_to_a_total_are_told_as_totals_and_shares(study):
    rng = np.random.default_rng(4)
    df = pd.DataFrame(rng.integers(500, 9000, (60, 3)), columns=["Red", "Blue", "Green"]).astype(float)
    df["Red"] *= 2
    df["All votes"] = df.sum(axis=1)
    df["Seats"] = rng.integers(1, 400, 60).astype(float)
    s = study(df)
    first = chooser.suggest_tried(s.files, s.meta, "describe", {"vars": ["Red", "Blue", "Green"]})[0]
    assert first["procedure"] == "descriptives" and first["options"]["parts"] and "All votes" in first["why"]
    out = s.run("descriptives", first["options"], **first["slots"])
    rows = next(b for b in out.result["blocks"] if b["type"] == "table")["rows"]
    assert rows[-1]["sum"] == df["All votes"].sum() and sum(r["share"] for r in rows[:-1]) == pytest.approx(100)
    whole = next(v["name"] for v in s.meta["variables"] if v.get("label") == "All votes" or v["name"] == "All votes" or v["name"] == "All_votes")
    with_it = chooser.suggest_tried(s.files, s.meta, "describe", {"vars": ["Red", "Blue", "Green", whole]})[0]
    assert with_it["slots"]["vars"] == ["Red", "Blue", "Green"], "the total is what they are shares of"
    for names in (["Red", "Blue"], ["Red", "Seats"]):
        assert "parts" not in chooser.suggest_tried(s.files, s.meta, "describe", {"vars": names})[0]["options"], names


def test_ref_among_parties_is_a_party_and_no_reference(files):
    rng = np.random.default_rng(5)
    votes = lambda: rng.choice(np.arange(500, 20000), 60, replace=False)
    s = Study(files, pd.DataFrame({"Con": votes(), "Lab": votes(), "Ref": votes()}))
    assert "case_number" not in kinds(s, "describe", {"vars": ["Con", "Lab", "Ref"]})
    assert "case_number" in kinds(s, "describe", {"vars": ["Ref"]})


def test_budget_and_actual_are_added_up_side_by_side(files):
    s = Study(files, pd.DataFrame({"Category": ["Staff", "Travel", "IT", "Rent", "Training"], "Budget (£)": [120000.0, 8000, 15000, 36000, 5000], "Actual (£)": [118400.0, 9650, 14100, 36000, 1200], "Used (%)": [99.0, 121, 94, 100, 24], "Variance": ["1,600", "(1,650)", "900", "0", "3,800"]}))
    budget, actual, used = (v["name"] for v in s.meta["variables"][1:4])
    first = chooser.suggest_tried(s.files, s.meta, "repeated", {"measures": [budget, actual]})[0]
    assert first["procedure"] == "means" and first["slots"]["by"] == ["Category"]
    assert not chooser.cautions(s.files, s.meta, "repeated", {"measures": [budget, actual]})
    out = s.run("means", first["options"], **first["slots"])
    (table,) = out.tables()
    foot = table["rows"][-1]
    assert (foot["v0"], foot["v1"], foot["gap"]) == (184000, 179350, -4650) and round(foot["of"], 2) == 97.47
    said = str(out.result["blocks"])
    assert "which is £4,650 (2.5%) less" in said and "1 of the 5 went over: “Travel” (by £1,650, 21%)" in said and "Furthest under is “Training” (by £3,800, 76%)" in said
    assert len(out.charts()) == 1
    shares = s.run("means", {"total": True}, vars=[budget, used], by=["Category"])          # money beside percentages has no one total
    assert len(shares.charts()) == 2


def test_pupils_marks_twice_over_are_still_tested(files):
    s = Study(files, pd.DataFrame({"Pupil": list("ABCDEFGH"), "Before": [4.0, 6, 5, 7, 3, 5, 6, 4], "After": [6.0, 7, 7, 8, 5, 5, 8, 6]}))
    assert chooser.suggest_tried(s.files, s.meta, "repeated", {"measures": ["Before", "After"]})[0]["procedure"] != "means"


@pytest.mark.parametrize("left", [False, True])
def test_a_start_date_gives_a_length_of_service(files, left):
    start = pd.date_range("2008-02-01", periods=60, freq="110D")
    df = pd.DataFrame({"Start date": start, "Sick days": np.arange(60) % 9 * 1.0})
    if left:
        df["Leaving date"] = [d + pd.Timedelta(days=60) if i % 6 == 0 else pd.NaT for i, d in enumerate(start)]
    df = df[df["Start date"] < "2025-12-01"]
    s = Study(files, df)
    (one,) = chooser.cautions(s.files, s.meta, "relate", {"vars": ["Start_date", "Sick_days"]})
    assert one["kind"] == "long_since" and one["fix"]["unit"] == "years" and one["or"]["fix"]["by"] == "year"
    assert ("to Leaving date where there is one" in one["text"]) is left
    got = transforms.OPS["time_between"](s.meta, s.files.read_frame(s.meta), {**one["fix"], "until": "2026-02-01"})
    made = got["df"][one["becomes"]]
    assert made[0] == pytest.approx(0.16 if left else 18.0, abs=0.01) and made.notna().all() and made[1] > 17


def test_a_start_date_this_year_is_no_length_of_service(files):
    s = Study(files, pd.DataFrame({"Start date": pd.date_range("2025-01-01", periods=60, freq="D"), "Cost": np.arange(60) % 7 * 1.5}))
    assert [c["kind"] for c in chooser.cautions(s.files, s.meta, "relate", {"vars": ["Start_date", "Cost"]})] == ["dates_apart"]


def test_a_list_with_a_row_for_each_thing_is_set_side_by_side(files):
    """A box plot of one case, and a histogram of it, for every line of a budget."""
    s = Study(files, pd.DataFrame({"Item": ["Rent", "Food", "Travel", "Phone"], "Level": [6937.5, 6195, 7278, 634]}))
    first = chooser.suggest_tried(s.files, s.meta, "describe", {"vars": ["Level"], "by": ["Item"]})[0]
    assert first["procedure"] == "means" and first["options"]["order"] == "mean"
    out = s.run("means", first["options"], **first["slots"])
    said = str(out.result["blocks"])
    assert "fewer than" not in said and "Each group is a single case" in said and "The mean of" not in str([c["headline"] for c in out.charts()])
    cost = Study(files, pd.DataFrame({"Item": ["Rent", "Food", "Travel", "Phone"], "Cost": [6937.5, 6195, 7278, 634]}))
    assert [x["procedure"] for x in chooser.fitting(cost.meta, "describe", {"vars": ["Cost"], "by": ["Item"]})].count("means") == 1
    assert chooser.fitting(cost.meta, "describe", {"vars": ["Cost"], "by": ["Item"]})[0]["options"]["total"]


def test_a_rating_is_averaged_by_period_first_and_sales_added_up(files):
    rng = np.random.default_rng(3)
    s = Study(files, pd.DataFrame({"When": pd.date_range("2025-01-01", periods=60, freq="D").repeat(3), "Rating": rng.integers(1, 6, 180), "Room temp": rng.normal(20, 2, 180), "Sales": rng.uniform(5, 90, 180), "Visits": rng.integers(0, 6, 180)}))
    first = {n: next(c for c in chooser.cautions(s.files, s.meta, "series", {"series": [n], "time": ["When"]}) if c["kind"] == "several_a_period") for n in ("Rating", "Room_temp", "Sales", "Visits")}
    assert {n: c["fix_label"].split()[0] for n, c in first.items()} == {"Rating": "Average", "Room_temp": "Average", "Sales": "Add", "Visits": "Add"}
    assert first["Rating"]["or"]["fix_label"].startswith("Add up") and first["Rating"]["fills"]["series"] == "Rating_mean"


def test_a_few_answers_beside_many_gaps_leave_people_out(study):
    df = pd.DataFrame({"SEN": ["K", "E", None, None] * 20, "House": ["Red", "Blue", "Red", None] * 20, "Total": np.random.default_rng(2).normal(40, 9, 80).round(2)})
    s = study(df)
    (one,) = chooser.cautions(s.files, s.meta, "groups", {"outcome": ["Total"], "groups": ["SEN"]})
    assert one["kind"] == "gaps_beside" and "empty for 40 of the 80 cases" in one["text"]
    transforms.apply(s.files, s.meta["id"], "recode", one["fix"])
    assert set(s.files.read_frame(s.files.read_meta(s.meta["id"]))["SEN"]) == {"K", "E", "None"}
    assert not chooser.cautions(s.files, s.meta, "groups", {"outcome": ["Total"], "groups": ["House"]})


def test_enps_is_told_as_a_net_promoter_score_first(study):
    rng = np.random.default_rng(4)
    s = study(pd.DataFrame({"eNPS": rng.integers(0, 11, 90), "Pain": rng.integers(0, 11, 90), "Team": ["A", "B", "C"] * 30}))
    ids = lambda goal, slots: [x["procedure"] for x in chooser.suggest(s.meta, goal, slots)]
    assert ids("groups", {"outcome": ["eNPS"], "groups": ["Team"]})[0] == ids("describe", {"vars": ["eNPS"]})[0] == "net_score"
    pain = ids("groups", {"outcome": ["Pain"], "groups": ["Team"]})
    assert pain[0] != "net_score" and "net_score" in pain


def test_questions_marked_right_or_wrong_share_a_table(study):
    rng = np.random.default_rng(5)
    s = study(pd.DataFrame({f"Q{i}": rng.integers(0, 2, 60).astype(float) for i in range(1, 5)} | {"Score": rng.integers(0, 5, 60).astype(float)}))
    first = chooser.suggest_tried(s.files, s.meta, "describe", {"vars": ["Q1", "Q2", "Q3", "Q4"]})
    assert first[0]["procedure"] == "question_grid" and sum(x["best"] for x in first) == 1
    assert chooser.suggest_tried(s.files, s.meta, "describe", {"vars": ["Q1", "Q2"]})[0]["procedure"] == "frequencies"


def test_one_word_and_gaps_can_be_two_groups(study):
    df = pd.DataFrame({"Code": (["SAVE10"] + [None] * 3) * 20, "Total": np.random.default_rng(2).normal(40, 9, 80).round(2)})
    s = study(df)
    (one,) = chooser.cautions(s.files, s.meta, "groups", {"outcome": ["Total"], "groups": ["Code"]})
    assert one["kind"] == "gaps_or_none" and "20 cases and empty for the other 60" in one["text"]
    transforms.apply(s.files, s.meta["id"], "recode", one["fix"])
    meta = s.files.read_meta(s.meta["id"])
    assert s.files.read_frame(meta)["Code"].value_counts().to_dict() == {"None": 60, "SAVE10": 20}
    assert chooser.suggest_tried(s.files, meta, "groups", {"outcome": ["Total"], "groups": ["Code"]})[0]["procedure"] == "ttest_independent"


@pytest.mark.parametrize("hours, unit", [(9, "hours"), (200, "days")])
def test_a_date_as_the_outcome_becomes_how_long_it_took(files, hours, unit):
    began = pd.date_range("2025-03-01 09:00", periods=60, freq="7h")
    ended = pd.Series(began + pd.to_timedelta([hours + 3 * (i % 5) for i in range(60)], unit="h")).where(np.arange(60) % 10 != 0)
    s = Study(files, pd.DataFrame({"opened": began, "closed": ended, "type": ["Bug", "Story", "Task"] * 20}))
    (c,) = chooser.cautions(files, s.meta, "groups", {"outcome": ["closed"], "groups": ["type"]})
    assert c["kind"] == "dates_to_time" and c["fills"] == {"outcome": [f"{unit}_to_closed"]} and "6 cases have no closed yet" in c["text"]
    made = after(files, s.meta, c)
    assert "refused" not in chooser.suggest_tried(files, made, "groups", {"outcome": [f"{unit}_to_closed"], "groups": ["type"]})[0]


def test_a_date_as_the_outcome_with_no_other_date(files):
    s = Study(files, pd.DataFrame({"visited": pd.date_range("1980-01-01", periods=40, freq="90D"), "born": pd.date_range("1980-01-01", periods=40, freq="90D"), "sex": ["F", "M"] * 20}))
    (c,) = chooser.cautions(files, s.meta, "predict", {"outcome": ["born"], "predictors": ["sex"]})
    assert c["kind"] == "date_of_birth" and c["fix"]["op"] == "age"
    s = Study(files, s.files.read_frame(s.meta)[["visited", "sex"]])
    (c,) = chooser.cautions(files, s.meta, "predict", {"outcome": ["visited"], "predictors": ["sex"]})
    assert c["kind"] == "dates_to_time" and "fix" not in c and "an average of dates says little" in c["text"]


def test_time_spent_on_projects_is_added_up_and_other_durations_are_not(files):
    s = Study(files, pd.DataFrame({"Duration (minutes)": np.random.default_rng(3).integers(5, 200, 60) + 0.5, "Project": ["Web", "Ads", "Admin"] * 20, "Ward": ["A", "B"] * 30}))
    first = chooser.suggest_tried(files, s.meta, "describe", {"vars": ["Duration_minutes"], "by": ["Project"]})[0]
    assert first["procedure"] == "means" and first["options"]["total"] is True
    assert not any(x["options"].get("total") for x in chooser.suggest_tried(files, s.meta, "describe", {"vars": ["Duration_minutes"], "by": ["Ward"]}))


def test_an_id_that_repeats_is_no_measure(files):
    s = Study(files, pd.DataFrame({"HospitalID": np.repeat(np.arange(101.0, 141), 5), "Site ID": np.tile([1.0, 2, 3, 4], 50), "wait": np.random.default_rng(1).normal(30, 8, 200)}))
    (said,) = chooser.cautions(s.files, s.meta, "relate", {"vars": ["HospitalID", "wait"]})
    assert said["kind"] == "case_number" and "its numbers are only names" in said["text"]
    assert "case_number" not in kinds(s, "groups", {"outcome": ["wait"], "groups": ["HospitalID"]}) and "case_number" not in kinds(s, "relate", {"vars": ["Site_ID", "wait"]})


def test_two_unlike_things_are_not_one_thing_measured_twice(files):
    rng = np.random.default_rng(2)
    s = Study(files, pd.DataFrame({"age": rng.integers(18, 80, 90) + 0.5, "income": rng.normal(30000, 4000, 90).round(1), "weight_1": rng.normal(80, 3, 90).round(1), "weight_2": rng.normal(60, 2, 90).round(1),
                                   "before": rng.normal(80, 3, 90).round(1), "after": rng.normal(60, 2, 90).round(1)}))
    (said,) = chooser.cautions(s.files, s.meta, "repeated", {"measures": ["age", "income"]})
    assert said["kind"] == "unlike" and "far higher on income than on age" in said["text"] and said["goal"] == "relate" and said["fills"] == {"vars": ["age", "income"]}
    assert kinds(s, "repeated", {"measures": ["weight_1", "weight_2"]}) == [] == kinds(s, "repeated", {"measures": ["before", "after"]})


def test_who_somebody_is_did_not_happen_to_them(files):
    s = Study(files, pd.DataFrame({"months": range(1, 41), "sex": ["Men", "Women"] * 20, "status": ["Alive", "Died", "Died", "Alive"] * 10}))
    (said,) = chooser.cautions(s.files, s.meta, "survival", {"time": ["months"], "event": ["sex"]})
    assert said["kind"] == "no_event" and said["fills"] == {"time": ["months"], "event": ["status"], "by": ["sex"]}
    assert "no_event" not in kinds(s, "survival", {"time": ["months"], "event": ["status"], "by": ["sex"]})
    alone = Study(files, pd.DataFrame({"months": range(1, 41), "Treatment": ["A", "B"] * 20}))
    (said,) = chooser.cautions(alone.files, alone.meta, "survival", {"time": ["months"], "event": ["Treatment"]})
    assert "fills" not in said and "such as died, left or relapsed" in said["text"]


def test_groups_nobody_is_in_at_once_are_tested_each_on_its_own(files):
    rng = np.random.default_rng(4)
    size, shape = np.repeat(["Small", "Large", "Large"], 30), np.repeat(["Round", "Round", "Square"], 30)
    s = Study(files, pd.DataFrame({"price": rng.normal(20, 3, 90).round(2), "size": size, "shape": shape}))
    first = chooser.suggest_tried(s.files, s.meta, "groups", {"outcome": ["price"], "groups": ["size", "shape"]})[0]
    assert first["options"] == {"interactions": False} and "refused" not in first and first["why"].startswith("No case is both “Small” on size and “Square” on shape, so this tests each on its own")
    with pytest.raises(Problem, match="Untick “Interactions between factors”"):
        s.run("anova_factorial", dependent=["price"], factors=["size", "shape"])


def test_how_long_it_took_starts_from_when_it_was_opened(files):
    opened = pd.Series(pd.date_range("2026-01-05", periods=40, freq="D"))
    s = Study(files, pd.DataFrame({"Created": opened, "Due": opened + pd.Timedelta(days=7), "Closed": opened + pd.to_timedelta(np.arange(40) % 9 + 3, unit="D"), "Priority": ["High", "Low"] * 20}))
    (said,) = chooser.cautions(s.files, s.meta, "groups", {"outcome": ["Closed"], "groups": ["Priority"]})
    assert (said["fix"]["start"], said["fix"]["end"]) == ("Created", "Closed")
    (said,) = chooser.cautions(s.files, s.meta, "survival", {"time": ["Created"]})
    assert (said["fix"]["start"], said["fix"]["end"]) == ("Created", "Closed")


def test_a_bedtime_is_averaged_across_midnight(files):
    s = Study(files, pd.DataFrame({"Bedtime": ["22:30", "23:30", "00:30", "23:00", "23:30", "01:00"] * 10, "Coffee": ["yes", "no"] * 30}))
    (said,) = [c for c in chooser.cautions(s.files, s.meta, "groups", {"outcome": ["Bedtime"], "groups": ["Coffee"]}) if c["kind"] == "clock_hours"]
    assert "01:00 is 25" in said["text"]
    s.meta = transforms.apply(s.files, s.meta["id"], "clock_hours", {"vars": ["Bedtime"]})["meta"]
    plain = next(b["text"] for b in s.run("ttest_independent", vars=[said["becomes"]], by=["Coffee"]).result["blocks"] if b.get("plain"))
    assert plain.startswith("On average, Bedtime was 23:50 for “no” and 23:30 for “yes”.")


def test_rows_for_everybody_are_no_group(files):
    rows = [(a, s, y) for a in "ABCDEFG" for s in ("Persons", "Male", "Female") for y in (2020, 2021, 2022, 2023)]
    s = Study(files, pd.DataFrame({"Area": [f"Area {r[0]}" for r in rows], "Sex": [r[1] for r in rows], "Year": [f"{r[2]}/{r[2] - 1999}" for r in rows], "Rate": np.arange(len(rows)) * 1.5}))
    (said,) = chooser.cautions(s.files, s.meta, "groups", {"outcome": ["Rate"], "groups": ["Sex"]})
    assert said["kind"] == "for_everybody" and said["fix"]["expr"] == 'Sex <> "Persons"'
    (said,) = chooser.cautions(s.files, s.meta, "describe", {"vars": ["Rate"]})
    assert said["fix"]["expr"] == 'Sex = "Persons"'
    meta = transforms.apply(s.files, s.meta["id"], "select", {"expr": said["fix"]["expr"]})["meta"]
    assert not any(c["kind"] == "for_everybody" for c in chooser.cautions(s.files, meta, "describe", {"vars": ["Rate"]}))
    assert quality.signature(meta) != quality.signature(s.meta)              # and the data check looks again
    # In a survey it is an answer like another.
    s = Study(files, pd.DataFrame({"Which": ["Tea", "Coffee", "All"] * 20, "Spend": range(60)}))
    assert not any(c["kind"] == "for_everybody" for c in chooser.cautions(s.files, s.meta, "groups", {"outcome": ["Spend"], "groups": ["Which"]}))


def test_the_test_fits_the_cases_in_use(files):
    rng = np.random.default_rng(2)
    s = Study(files, pd.DataFrame({"arm": ["A", "B", "C"] * 30, "score": rng.normal(20, 3, 90).round(1)}))
    first = lambda meta: chooser.suggest_tried(s.files, meta, "groups", {"outcome": ["score"], "groups": ["arm"]})[0]["procedure"]
    assert first(s.meta) == "anova_oneway"
    assert first(transforms.apply(s.files, s.meta["id"], "select", {"expr": 'arm <> "C"'})["meta"]) == "ttest_independent"


def test_a_code_for_no_answer_is_said_before_it_is_averaged(files):
    pain = [0, 3, 5, 7, 10, 99] * 15
    s = Study(files, pd.DataFrame({"Pain": [float(x) for x in pain], "Arm": ["A", "B", "B", "A"] * 22 + ["A", "B"], "Agree": [1.0, 2, 3, 4, 5, 9] * 15}),
              known={"Pain": {"values": {"0": "none", "10": "worst", "99": "refused"}, "measure": "scale"}, "Agree": {"values": {"9": "Don't know"}, "measure": "ordinal"}})
    (said,) = chooser.cautions(s.files, s.meta, "groups", {"outcome": ["Pain", "Agree"], "groups": ["Arm"]})
    assert said["kind"] == "no_answer_codes" and "99 (“refused”)" in said["text"] and "so does Agree" in said["text"]
    meta = transforms.apply(s.files, s.meta["id"], said["fix"]["op"], {k: v for k, v in said["fix"].items() if k != "op"})["meta"]
    assert not any(c["kind"] == "no_answer_codes" for c in chooser.cautions(s.files, meta, "groups", {"outcome": ["Pain", "Agree"], "groups": ["Arm"]}))
    assert not chooser.cautions(s.files, s.meta, "describe", {"vars": ["Agree"]})           # counted, and not averaged
    assert not any(c["kind"] == "no_answer_codes" for c in chooser.cautions(s.files, s.meta, "groups", {"outcome": ["Arm"], "groups": ["Agree"]}))


def test_the_guide_takes_the_year_from_dates_typed_any_way(files):
    s = Study(files, pd.DataFrame({"Joined": ["Sept 2019", "01/09/2020", "2022", "Spring 2021", "2018"] * 12, "Score": [x % 7 for x in range(60)]}))
    (said,) = chooser.cautions(s.files, s.meta, "relate", {"vars": ["Joined", "Score"]})
    assert said["kind"] == "years_typed" and said["becomes"] == "Joined_year"
    meta = transforms.apply(s.files, s.meta["id"], said["fix"]["op"], {k: v for k, v in said["fix"].items() if k != "op"})["meta"]
    assert "Joined_year" in [v["name"] for v in meta["variables"]]


@pytest.mark.parametrize("words, told", [
    ({"1": "Strongly agree", "2": "Agree", "3": "Neither", "4": "Disagree", "5": "Strongly disagree", "9": "Don't know"}, "On “I like it”, 5 is “Strongly disagree” and 1 is “Strongly agree”, so a higher figure is nearer “Strongly disagree”."),
    ({"1": "Very poor", "5": "Very good"}, None),
    ({"1": "Tea", "2": "Milk", "3": "Beer"}, None),
])
def test_a_scale_that_runs_back_to_front(files, words, told):
    rng = np.random.default_rng(3)
    s = Study(files, pd.DataFrame({"like": rng.integers(1, 6, 90).astype(float), "dept": ["A", "B", "C"] * 30}), known={"like": {"label": "I like it", "values": words, "measure": "ordinal"}})
    plain = [b["text"] for b in s.run("kruskal_wallis", vars=["like"], by=["dept"]).result["blocks"] if b.get("plain")]
    assert plain[1:] == ([told] if told else [])
    assert not any("nearer" in b["text"] for b in s.run("frequencies", vars=["like"]).result["blocks"] if b.get("plain"))


def test_the_number_of_a_school_is_only_a_name(files):
    rng = np.random.default_rng(8)
    s = Study(files, pd.DataFrame({"schoolNR": rng.integers(1, 40, 300).astype(float), "Visit number": rng.integers(1, 40, 300).astype(float), "score": rng.normal(20, 3, 300).round(1), "ID": np.arange(1.0, 301), "left": rng.integers(0, 2, 300).astype(float)}))
    said = lambda goal, **slots: [c["text"] for c in chooser.cautions(s.files, s.meta, goal, slots) if c["kind"] == "case_number"]
    (one,) = said("predict", outcome=["score"], predictors=["schoolNR"])
    assert "only names" in one and "clusters of" in one
    assert not said("predict", outcome=["score"], predictors=["Visit_number"]) and not said("predict", outcome=["score"], predictors=["left"], cluster=["schoolNR"])
    assert said("survival", time=["ID"], event=["left"]) and not said("series", series=["score"], time=["ID"])


def test_what_the_guide_shows_with_a_filter_on(files):
    s = Study(files, pd.DataFrame({"arm": ["A", "B", "C", None] * 25, "score": [1.0, 2, 3, 99] * 25}), known={"score": {"missing": [99]}})
    assert chooser.counts_in_use(s.files, s.meta, ["arm", "score"]) is None
    meta = transforms.apply(s.files, s.meta["id"], "select", {"expr": 'arm <> "C" or missing(arm)'})["meta"]
    got = chooser.counts_in_use(s.files, meta, ["arm", "score"])
    assert got["variables"]["arm"]["distinct"] == 2 and got["variables"]["score"] == {"valid": 50, "distinct": 2} and got["rows"] in (50, 75)


def test_a_column_of_words_is_not_made_a_column_of_gaps(files):
    s = Study(files, pd.DataFrame({"Plant": ["Fern", "Ivy", "Moss", "Rose"] * 10, "Day 21": ["9.1cm", "10.2cm", "8.8cm", "died"] * 10, "Day 14": ["7cm", "8.1cm", "6.5cm", "7.2cm"] * 10}))
    with pytest.raises(Problem, match="left as it is"):
        transforms.apply(files, s.meta["id"], "as_numbers", {"vars": ["Plant"]})
    done = transforms.apply(files, s.meta["id"], "as_numbers", {"vars": ["Plant", "Day_21"]})
    assert "Plant has no numbers in it" in done["say"] and "10 values" in done["say"]
    frame = files.read_frame(done["meta"])
    assert frame["Plant"].tolist()[:2] == ["Fern", "Ivy"] and frame["Day_21"].tolist()[:3] == [9.1, 10.2, 8.8] and frame["Day_21"].isna().sum() == 10


def test_a_row_for_each_week_is_not_a_list_of_cases(files):
    s = Study(files, pd.DataFrame({"Week": range(1, 41), "Case": range(1, 41), "Sales": [(i * 37) % 23 + i for i in range(40)], "id": [i % 8 for i in range(40)], "Side": ["L", "R"] * 20}))
    said = lambda **slots: [c["kind"] for c in chooser.cautions(files, s.meta, "relate" if "vars" in slots else "groups", slots)]
    assert "case_number" not in said(vars=["Week", "Sales"]) and "case_number" in said(vars=["Case", "Sales"])
    assert "case_number" in said(outcome=["id"], groups=["Side"]), "who it is, though there are only eight of them"


def test_describing_a_few_cases_needs_no_warning_of_a_test(files):
    s = Study(files, pd.DataFrame({"Thing": list("abcdefgh"), "Cost": [2218, 885, 1099, 2735, 6937, 410, 5300, 990], "Weight": [21.5, 8.1, 10.2, 27.3, 69.0, 4.4, 53.1, 9.7]}))
    kinds = lambda goal, **slots: [c["kind"] for c in chooser.cautions(files, s.meta, goal, slots)]
    assert kinds("describe", vars=["Cost", "Weight"]) == [] and kinds("relate", vars=["Cost", "Weight"]) == ["few_cases"]


def test_a_few_periods_are_drawn_where_nothing_can_be_worked_out_from_them(files):
    s = Study(files, pd.DataFrame({"Day": pd.date_range("2025-12-01", periods=6), "Max": [8.2, 9.0, 6.1, 4.9, 7.7, 10.3]}))
    given = {"series": ["Max"], "time": ["Day"]}
    first = chooser.suggest_tried(s.files, s.meta, "series", given)[0]
    assert (first["procedure"], first["options"], chooser.cautions(s.files, s.meta, "series", given)) == ("chart", {"kind": "line", "figure": "mean"}, [])
    assert s.run("chart", first["options"], show=["Max"], along=["Day"]).plain()[0].startswith("Max rose from 8.20")
    longer = Study(files, pd.DataFrame({"Day": pd.date_range("2025-12-01", periods=30), "Max": np.random.default_rng(1).normal(8, 2, 30)}))
    assert chooser.suggest_tried(longer.files, longer.meta, "series", given)[0]["procedure"] == "smoothing"


def test_the_names_down_the_side_of_a_short_table_are_what_its_figures_are_for(files):
    table = pd.DataFrame({"Question": ["I like my job", "My manager listens", "I am paid fairly"], "Agree": [62.0, 48, 30], "Disagree": [38.0, 52, 70]})
    s = Study(files, table)
    everything = {"vars": ["Question", "Agree", "Disagree"], "by": []}
    first = chooser.suggest_tried(s.files, s.meta, "describe", everything)[0]
    assert (first["procedure"], first["slots"]) == ("means", {"vars": ["Agree", "Disagree"], "by": ["Question"]})
    people = Study(files, pd.DataFrame({"Name": [f"Person {i}" for i in range(30)], "Mark": np.arange(30.0)}))
    assert chooser.suggest_tried(people.files, people.meta, "describe", {"vars": ["Name", "Mark"], "by": []})[0]["procedure"] != "means", "a class is averaged"


def test_a_line_that_dips_and_comes_back_says_when(files):
    def said(when, figures):
        return Study(files, pd.DataFrame({"When": when, "Max": figures})).run("chart", {"kind": "line", "figure": "mean"}, show=["Max"], along=["When"]).plain()

    assert said(["1 Dec", "2 Dec", "3 Dec", "4 Dec"], [8.2, 4.9, 7.7, 10.3]) == ["Max rose from 8.20 on 1 Dec to 10.30 on 4 Dec. It was lowest on 2 Dec (4.90)."]
    assert said(["Week 9", "Week 10", "Week 11"], [3.0, 5.0, 9.0]) == ["Max rose from 3 in Week 9 to 9 in Week 11."]
    assert said(["North", "South", "West"], [3.0, 5.0, 9.0]) == ["Max was highest for “West” (9.00) and lowest for “North” (3.00)."], "places are in no order, so nothing rose"


def test_answers_in_words_that_have_an_order_can_be_tested_in_it(files):
    r = np.random.default_rng(4)
    arm = r.choice(["Placebo", "Drug"], 160)
    at = r.normal(0, 1, 160) + 0.4 * (arm == "Drug")
    s = Study(files, pd.DataFrame({
        "Arm": arm, "Response": np.array(["PD", "SD", "PR", "CR"])[np.digitize(at, [-0.8, 0.4, 1.3])],
        "Pain": np.array(["Severe", "Moderate", "Mild", "None"])[np.digitize(at, [-1, 0.2, 1])], "Brand": r.choice(["Acme", "Bolt", "Crow"], 160)}))
    for goal, slots, best in (("groups", {"outcome": ["Response"], "groups": ["Arm"]}, "mann_whitney"), ("relate", {"vars": ["Response", "Pain"]}, "correlations"),
                              ("predict", {"outcome": ["Pain"], "predictors": ["Arm"]}, "regression_ordinal")):
        s = Study(files, files.read_frame(s.meta))
        c = next(c for c in chooser.cautions(files, s.meta, goal, slots) if c["kind"] == "order_unused")
        assert chooser.suggest(after(files, s.meta, c), goal, slots)[0]["procedure"] == best
    s = Study(files, files.read_frame(s.meta))
    for goal, slots in (("groups", {"outcome": ["Brand"], "groups": ["Arm"]}), ("relate", {"vars": ["Response", "Brand"]}), ("relate", {"vars": ["Pain", "Arm"]})):
        assert "order_unused" not in kinds(s, goal, slots)


def test_a_rank_test_of_a_few_named_answers_draws_the_share_giving_each(files):
    r = np.random.default_rng(3)
    group = r.choice(list("ABC"), 200)
    words = {"1": "Very poor", "2": "Poor", "3": "Fair", "4": "Good", "5": "Very good"}
    s = Study(files, pd.DataFrame({"Group": group, "Rating": np.clip(np.round(r.normal(3, 1, 200) + (group == "B") * 0.8), 1, 5), "Half": r.choice(["x", "y"], 200), "Wait": r.exponential(10, 200)}),
              known={"Rating": {"name": "Rating", "label": "Rating", "measure": "ordinal", "values": words}})
    out = s.run("kruskal_wallis", vars=["Rating"], by=["Group"])
    chart = out.charts()[0]
    assert (chart["kind"], chart["categories"], [g["name"] for g in chart["items"]]) == ("diverging", list(words.values()), ["A", "B", "C"])
    for g in chart["items"]:
        assert g["values"] == pytest.approx([100 * (s.files.read_frame(s.meta).query(f"Group == '{g['name']}'")["Rating"] == c).mean() for c in range(1, 6)])
    assert "medians “Good” and “Fair”" in out.plain()[0]
    assert s.run("mann_whitney", vars=["Rating"], by=["Half"]).charts()[0]["kind"] == "diverging"
    assert s.run("mann_whitney", vars=["Wait"], by=["Half"]).charts()[0]["kind"] == "box"


def test_a_meter_only_goes_up(files):
    """What was used is from one reading to the next, whichever way up the list is."""
    rng = np.random.default_rng(3)
    used = rng.integers(60, 120, 24)
    f = pd.DataFrame({"Reading date": pd.date_range("2024-01-01", periods=24, freq="MS"), "Gas (m3)": 10_000 + used.cumsum(), "Temp": rng.normal(10, 4, 24).round(1)})
    for rows in (f, f[::-1].reset_index(drop=True), f.sample(frac=1, random_state=1).reset_index(drop=True)):
        s = Study(files, rows)
        gas, when = s.meta["variables"][1]["name"], s.meta["variables"][0]["name"]
        (said,) = chooser.cautions(s.files, s.meta, "series", {"series": [gas], "time": [when]})
        assert said["kind"] == "only_climbs" and "fills" not in said and said["fix"] == {"op": "since_last", "var": gas, "time": when, "into": f"{gas}_since_last"}
        assert not [c for c in chooser.cautions(s.files, s.meta, "series", {"series": ["Temp"], "time": [when]}) if c["kind"] == "only_climbs"]
        s.meta = transforms.apply(s.files, s.meta["id"], "since_last", said["fix"])["meta"]
        assert sorted(s.files.read_frame(s.meta)[said["becomes"]].dropna()) == sorted(used[1:])
        assert "refused" not in chooser.suggest_tried(s.files, s.meta, "series", {"series": [said["becomes"]], "time": [when]})[0]
    assert chooser.cautions(s.files, s.meta, "series", {"series": [gas]})[-1]["fills"] == {"time": [when]}
    s = Study(files, pd.DataFrame({"mileage": np.arange(20) * 900 + 5000, "price": rng.normal(9, 1, 20)}))              # a list of cars, put in order
    assert not [c for c in chooser.cautions(s.files, s.meta, "describe", {"vars": ["mileage"]}) if c["kind"] == "only_climbs"]


def test_a_postcode_is_grouped_by_its_area(files):
    """Nobody shares a postcode, an email address or a reference, and how each begins or ends is a group."""
    from tally_engine import beginnings

    n = 60
    s = Study(files, pd.DataFrame({"Postcode": [f"{['LS', 'M', 'SW'][i % 3]}{i % 9 + 1} {i % 7 + 1}A{'BDEFGH'[i % 6]}" for i in range(n)], "Email": [f"p{i}@{['nhs.net', 'gmail.com'][i % 2]}" for i in range(n)],
                                   "Ref": [f"{['HR', 'IT'][i % 2]}{i:04d}" for i in range(n)], "Name": [f"Person {i}" for i in range(n)], "Score": np.random.default_rng(1).normal(50, 9, n).round(1)}))
    told = lambda by: chooser.cautions(s.files, s.meta, "groups", {"outcome": ["Score"], "groups": [by]})[0]
    assert [told(x)["kind"] for x in ("Postcode", "Email", "Ref", "Name")] == ["first_part"] * 3 + ["case_number"]
    assert told("Postcode")["fix_label"] == "Use the postcode area" and "By postcode area there are 3 groups, such as “LS” (20)" in told("Postcode")["text"]
    for x in ("Postcode", "Email", "Ref"):
        s.meta = transforms.apply(s.files, s.meta["id"], "first_part", told(x)["fix"])["meta"]
    after = s.files.read_frame(s.meta)
    assert after[["Postcode_area", "Email_domain", "Ref_letters"]].iloc[1].tolist() == ["M", "gmail.com", "IT"]
    with pytest.raises(Problem, match="do not begin in a way"):
        transforms.apply(s.files, s.meta["id"], "first_part", {"vars": ["Name"]})
    leeds = [f"LS{i % 9 + 1} {i % 7 + 1}A{'BDEFGH'[i % 6]}" for i in range(n)] + ["M1 1AA"]
    assert beginnings.of(leeds)[0] == "postcode district" and beginnings.of(leeds)[1]["M1 1AA"] == "M1"
    assert beginnings.of(["Q1", "Q2", "Q3", "Q4", "Q5"]) is None is beginnings.of(["A1", "B2", "C3", "D4", "E5", "F6"])


def test_a_case_opened_is_timed_to_when_it_closed_and_not_to_its_deadline(files):
    opened = pd.Series(pd.date_range("2025-01-01", periods=40, freq="3D"))
    s = Study(files, pd.DataFrame({"Opened": opened, "Due": opened + pd.Timedelta(days=5), "Resolved": opened + pd.to_timedelta([i % 30 + 10 for i in range(40)], unit="D")}))
    (one,) = [c for c in chooser.cautions(s.files, s.meta, "survival", {"time": ["Opened"], "event": []}) if c["kind"] == "dates_to_time"]
    assert one["fix"]["end"] == "Resolved"


def test_no_name_is_given_to_two_patterns():
    """The second would quietly take the place of the first, everywhere it is used."""
    import ast
    import pathlib

    import tally_engine

    for f in pathlib.Path(tally_engine.__file__).parent.rglob("*.py"):
        named = [t.id for x in ast.parse(f.read_text(encoding="utf-8")).body if isinstance(x, ast.Assign) for y in x.targets for t in (y.elts if isinstance(y, ast.Tuple) else [y]) if isinstance(t, ast.Name)]
        twice = {n for n in named if named.count(n) > 1 and n.isupper()}
        assert not twice, f"{f.name}: {twice}"


def test_a_baby_s_age_is_in_months(files):
    # Counted back from today: births five calendar years ago or more are aged to today, in years.
    born = pd.date_range(pd.Timestamp.today().normalize() - pd.Timedelta(days=900), periods=40, freq="17D").repeat(3)
    s = Study(files, pd.DataFrame({"DOB": born, "Date measured": born + pd.to_timedelta(np.tile([60, 120, 180], 40), unit="D"), "Weight": np.tile([4.5, 5.9, 7.3], 40)}))
    (one,) = chooser.cautions(s.files, s.meta, "relate", {"vars": ["DOB", "Weight"]})
    assert one["kind"] == "date_of_birth" and one["fix"]["unit"] == "months"
    got = transforms.OPS["time_between"](s.meta, s.files.read_frame(s.meta), one["fix"])["df"][one["becomes"]]
    assert got.min() == pytest.approx(1.97, abs=0.01) and got.max() == pytest.approx(5.91, abs=0.01)


def test_three_readings_each_of_two_things_are_not_six_occasions(files):
    rng = np.random.default_rng(3)
    names = ["WT_1", "WT_2", "WT_3", "KO_1", "KO_2", "KO_3"]
    s = Study(files, pd.DataFrame({n: rng.normal(200 + 40 * n.startswith("KO"), 20, 40).round(1) for n in names}))
    (one,) = chooser.cautions(s.files, s.meta, "repeated", {"measures": names})
    assert one["kind"] == "taken_again" and "three readings each of WT and KO" in one["text"]
    assert one["fills"] == {"measures": ["WT", "KO"]}
    made = transforms.OPS["averages"](s.meta, s.files.read_frame(s.meta), one["fix"])
    assert made["df"]["WT"].equals(s.files.read_frame(s.meta)[names[:3]].astype("float64").mean(axis=1))
    said = " ".join(s.run("anova_repeated", {}, measures=names).plain())
    assert "occasion" not in said


@pytest.mark.parametrize("words, sets", [
    (["BP before 1", "BP before 2", "BP after 1", "BP after 2"], {"BP before": [0, 1], "BP after": [2, 3]}),
    (["Control rep1", "Treated rep1", "Control rep2", "Treated rep2"], {"Control": [0, 2], "Treated": [1, 3]}),
    (["Week 1", "Week 2", "Day 1", "Day 2"], None), (["HR_visit1", "HR_visit2", "BP_visit1", "BP_visit2"], None),
    (["Q1", "Q2", "Q3"], None), (["Test 1", "Test 2"], None), (["Sales 2023", "Sales 2024", "Costs 2023", "Costs 2024"], None)])
def test_readings_taken_again(words, sets):
    from tally_engine import ratings
    assert ratings.taken_again(words) == sets


def test_a_date_with_a_time_can_go_by_the_hour(files):
    s = Study(files, pd.DataFrame({"Onset": pd.date_range("2025-06-03 01:00", periods=60, freq="3h"), "One day": pd.date_range("2025-06-03 08:00", periods=60, freq="7min")}))
    (one,) = chooser.cautions(s.files, s.meta, "describe", {"vars": ["Onset"]})
    assert "a date and a time, over 8 days" in one["text"] and one["fix"]["by"] == "weekday" and one["or"]["fix"]["by"] == "hour"
    (one,) = chooser.cautions(s.files, s.meta, "describe", {"vars": ["One_day"]})
    assert "over 1 day." in one["text"] and one["fix"]["by"] == "hour"


def test_how_late_a_bus_was(files):
    s = Study(files, pd.DataFrame({"Scheduled": [f"{6 + i % 16:02}:{i % 60:02}" for i in range(80)], "Actual": [f"{6 + i % 16:02}:{min(59, max(0, i % 60 + i % 7 - 2)):02}" for i in range(80)]}))
    (one,) = chooser.cautions(s.files, s.meta, "repeated", {"measures": ["Scheduled", "Actual"]})
    made = transforms.apply(s.files, s.meta["id"], "time_between", {k: v for k, v in one["fix"].items() if k != "op"})["meta"]
    assert not chooser.cautions(s.files, made, "describe", one["fills"])
    assert one["goal"] == "describe" and one["fix"]["op"] == "time_between" and one["fix"]["start"] == "Scheduled" and one["fills"] == {"vars": [one["becomes"]]}


def test_first_second_and_third_choices_and_who_got_their_first(files):
    rng = np.random.default_rng(8)
    picks = [list(rng.permutation(["Art", "Drama", "French", "Music"])[:3]) for _ in range(80)]
    s = Study(files, pd.DataFrame(picks, columns=["Choice A", "Choice B", "Choice C"]).assign(Got=[p[i % 3 and i % 2] for i, p in enumerate(picks)], Sex=["F", "M"] * 40))
    a, b, c = (v["name"] for v in s.meta["variables"][:3])
    found = {x["procedure"]: x for x in chooser.suggest_tried(s.files, s.meta, "describe", {"vars": [a, b, c]})}
    assert found["multiple_response"]["options"]["kind"] == "category"
    assert "multiple_response" not in {x["procedure"] for x in chooser.suggest_tried(s.files, s.meta, "describe", {"vars": [a, "Sex"]})}
    first = chooser.suggest_tried(s.files, s.meta, "repeated", {"measures": [a, "Got"]})[0]
    assert first["procedure"] == "crosstabs"
    same = sum(p[0] == p[i % 3 and i % 2] for i, p in enumerate(picks))
    assert f"were the same for {same} of the 80 cases" in s.run("crosstabs", first["options"], **first["slots"]).plain()[0]


def test_boxes_ticked_with_y(files):
    s = Study(files, pd.DataFrame({"Vomiting": ["Y", "N", "N", "Y"] * 10, "Fever": ["N", "N", "Y", "Y"] * 10}))
    found = {x["procedure"]: x for x in chooser.suggest_tried(s.files, s.meta, "describe", {"vars": ["Vomiting", "Fever"]})}
    assert found["multiple_response"]["options"] == {"kind": "dichotomy", "counted": "Y"}
    s.run("multiple_response", found["multiple_response"]["options"], vars=["Vomiting", "Fever"])


def test_doses_that_go_up_in_multiples_are_put_on_a_log_scale(files):
    doses = np.repeat([0.1, 0.3, 1, 3, 10, 30, 100], 6)
    s = Study(files, pd.DataFrame({"Dose (mg/kg)": doses, "Alive": 100 / (1 + (doses / 5) ** 1.2), "Year level": np.repeat([1, 2, 3, 4, 5, 6, 7], 6)}))
    dose, alive, level = (v["name"] for v in s.meta["variables"])
    (one,) = chooser.cautions(s.files, s.meta, "relate", {"vars": [dose, alive]})
    assert one["kind"] == "in_multiples"
    made = transforms.OPS["compute"](s.meta, s.files.read_frame(s.meta), one["fix"])["df"][one["becomes"]]
    assert made.min() == pytest.approx(-1) and made.max() == pytest.approx(2)
    assert not chooser.cautions(s.files, s.meta, "relate", {"vars": [level, alive]})


@pytest.mark.parametrize("when", ["year", "date"])
def test_two_things_that_both_rise_over_the_years(files, when):
    rng = np.random.default_rng(6)
    t = np.arange(30)
    df = pd.DataFrame({"Year": 1990 + t if when == "year" else pd.date_range("2020-01-01", periods=30, freq="MS"), "Cheese": 10 + t + rng.normal(0, 1.5, 30), "Doctorates": 500 + 9 * t + rng.normal(0, 15, 30), "Rain": rng.normal(80, 9, 30)})
    s = Study(files, df)
    (one,) = chooser.cautions(s.files, s.meta, "relate", {"vars": ["Cheese", "Doctorates"]})
    assert one["kind"] == "both_climb" and "both rise over Year" in one["text"]
    meta = transforms.apply(s.files, s.meta["id"], "time_between", {k: v for k, v in one["fix"].items() if k != "op"})["meta"] if "fix" in one else s.meta
    slots = one["fills"]
    assert not chooser.cautions(s.files, meta, "relate", slots)
    first = chooser.suggest_tried(s.files, meta, "relate", slots)[0]
    s.meta = meta
    said = s.run(first["procedure"], first["options"], **first["slots"]).plain()
    assert "could easily be chance" in " ".join(said), said
    assert not chooser.cautions(s.files, meta, "relate", {"vars": ["Cheese", "Rain"]})


def test_a_part_is_not_set_beside_the_whole_it_is_in(files):
    """All out of work and those out of work under 25 go together because the
    one is in the other. Taken out of it, what is left can be asked about."""
    rng = np.random.default_rng(8)
    young, mid, old = (rng.poisson(m, 40) for m in (300, 500, 250))
    s = Study(files, pd.DataFrame({"Area": [f"Area {i}" for i in range(40)], "All": young + mid + old, "Under 25": young, "25 to 49": mid, "50 and over": old, "Rain": rng.normal(80, 9, 40)}))
    all_, under, middle, over, rain = (v["name"] for v in s.meta["variables"][1:])
    (one,) = chooser.cautions(s.files, s.meta, "relate", {"vars": [all_, under]})
    assert one["kind"] == "a_part_of_it" and one["variable"] == all_ and "added up, so Under 25 is a part of it" in one["text"]
    meta = transforms.apply(s.files, s.meta["id"], "compute", {k: v for k, v in one["fix"].items() if k != "op"})["meta"]
    assert (s.files.read_frame(meta, [one["becomes"]])[one["becomes"]] == mid + old).all()
    assert not chooser.cautions(s.files, meta, "relate", {"vars": [one["becomes"], under]}) and not chooser.cautions(s.files, meta, "relate", {"vars": [all_, rain]})
    assert not chooser.cautions(s.files, meta, "relate", {"vars": [middle, under]})
    for outcome, predictor in ((all_, over), (over, all_)):
        assert "a_part_of_it" in [c["kind"] for c in chooser.cautions(s.files, meta, "predict", {"outcome": [outcome], "predictors": [predictor, rain]})]
    assert "a_part_of_it" not in [c["kind"] for c in chooser.cautions(s.files, meta, "predict", {"outcome": [rain], "predictors": [all_, over]})]


@pytest.mark.parametrize("average", [False, True])
def test_a_scale_beside_one_of_its_questions(files, average):
    rng = np.random.default_rng(3)
    q = np.clip(np.round(3 + rng.normal(0, 0.8, 80)[:, None] + rng.normal(0, 0.9, (80, 5))), 1, 5)
    s = Study(files, pd.DataFrame({**{f"q{i + 1}": q[:, i] for i in range(5)}, "score": q.mean(axis=1).round(2) if average else q.sum(axis=1)}))
    (one,) = [c for c in chooser.cautions(s.files, s.meta, "relate", {"vars": ["score", "q2"]}) if c["kind"] == "a_part_of_it"]
    meta = transforms.apply(s.files, s.meta["id"], "compute", {k: v for k, v in one["fix"].items() if k != "op"})["meta"]
    rest = np.delete(q, 1, axis=1)
    assert np.allclose(s.files.read_frame(meta, [one["becomes"]])[one["becomes"]], rest.mean(axis=1) if average else rest.sum(axis=1), atol=0.02)


def test_of_two_parts_the_other_is_all_that_is_left(files):
    rng = np.random.default_rng(4)
    brown, rainbow = rng.poisson(20, 30), rng.poisson(35, 30)
    s = Study(files, pd.DataFrame({"brown": brown, "rainbow": rainbow, "fish": brown + rainbow}))
    (one,) = chooser.cautions(s.files, s.meta, "relate", {"vars": ["fish", "brown"]})
    assert one["becomes"] == "rainbow" and "fix" not in one
    # Shares of a fund that hardly move are all within a penny of one another, and are not made of each other.
    moves = Study(files, pd.DataFrame(rng.normal(0, 0.002, (60, 4)), columns=["SPI", "LPP25", "LPP40", "LPP60"]))
    assert not chooser.cautions(moves.files, moves.meta, "relate", {"vars": ["SPI", "LPP25"]})


def test_many_schools_among_the_predictors_are_allowed_for(files):

    rng = np.random.default_rng(5)
    school = np.repeat(np.arange(1, 61), 10)
    ahead = rng.normal(0, 1, 600)
    s = Study(files, pd.DataFrame({"school": school, "before": ahead, "after": 0.5 * ahead + rng.normal(0, 0.5, 60)[school - 1] + rng.normal(0, 1, 600)}))
    said = chooser.cautions(files, s.meta, "predict", {"outcome": ["after"], "predictors": ["before", "school"]})
    assert [c["kind"] for c in said] == ["comes_in_clusters"] and said[0]["fills"] == {"predictors": ["before"], "cluster": ["school"]}
    first = chooser.suggest_tried(files, s.meta, "predict", said[0]["fills"] | {"outcome": ["after"]})[0]
    assert first["procedure"] == "mixed" and "refused" not in first
    out = s.run("mixed", first["options"], **first["slots"])
    assert next(b for b in out.result["blocks"] if b["type"] == "chart")["chart"]["headline"] == "The one clear difference in after was with 0.98 more of before: 0.46 higher"
    assert not [c for c in chooser.cautions(files, s.meta, "predict", {"outcome": ["after"], "predictors": ["before"]}) if c["kind"] == "comes_in_clusters"]


def test_two_dates_as_before_and_after_are_so_many_days_apart(files):
    came = pd.date_range("2025-03-01", periods=60, freq="D")
    done = pd.Series(came + pd.to_timedelta([40 + 3 * (i % 5) for i in range(60)], unit="D")).where(np.arange(60) % 10 != 0)
    s = Study(files, pd.DataFrame({"Received": came, "Decided": done, "Ward": ["North", "South", "East"] * 20}))
    (c,) = chooser.cautions(files, s.meta, "repeated", {"measures": ["Received", "Decided"]})
    assert c["goal"] == "describe" and c["fills"] == {"vars": ["days_to_Decided"]} and "6 cases have no Decided yet" in c["text"]
    assert after(files, s.meta, c) is not None
    (c,) = chooser.cautions(files, s.meta, "repeated", {"measures": ["Received", "Decided"], "groups": ["Ward"]})
    assert c["goal"] == "groups" and c["fills"] == {"outcome": ["days_to_Decided"], "groups": ["Ward"]}


def test_two_times_of_day_as_before_and_after_are_so_many_minutes_apart(files):
    s = Study(files, pd.DataFrame({"Rang": [f"{8 + i % 10:02}:{i % 40:02}" for i in range(60)], "On_scene": [f"{8 + i % 10:02}:{i % 40 + 5 + i % 9:02}" for i in range(60)]}))
    (c,) = chooser.cautions(files, s.meta, "repeated", {"measures": ["Rang", "On_scene"]})
    assert c["goal"] == "describe" and c["fix"]["op"] == "time_between" and c["fix"]["unit"] == "minutes" and "5 to 13" in c["text"]


@pytest.mark.parametrize("press, unit, mean", [(0, "minutes", 3.75), (1, "hours", 3.75)])
def test_how_long_a_song_is_may_be_minutes_or_hours(files, press, unit, mean):
    s = Study(files, pd.DataFrame({"Length": ["3:45", "4:15", "3:15"] * 20, "Plays": range(60)}))
    (c,) = chooser.cautions(files, s.meta, "describe", {"vars": ["Length"]})
    assert c["kind"] == "how_long_it_was" and "4 minutes and 15 seconds, or 4 hours and 15 minutes" in c["text"]
    c = [c, {**c, "fix": None, **c["or"]}][press]
    assert c["becomes"] == f"Length_{unit}"
    made = transforms.apply(files, s.meta["id"], c["fix"]["op"], {k: v for k, v in c["fix"].items() if k != "op"})["meta"]
    assert files.read_frame(made)[c["becomes"]].mean() == mean
    assert next(v["label"] for v in made["variables"] if v["name"] == c["becomes"]) == f"Length ({unit})"


def test_months_in_words_as_start_and_end_become_dates_and_then_days(files):
    start = pd.date_range("2022-04-01", periods=30, freq="MS")
    s = Study(files, pd.DataFrame({"Start": start.strftime("%B %Y"), "End": (start + pd.DateOffset(years=2)).strftime("%B %Y"), "SME": ["Yes", "No"] * 15}))
    c, *rest = chooser.cautions(files, s.meta, "repeated", {"measures": ["Start", "End"]})
    assert not rest, rest
    assert c["fix"] == {"op": "as_dates", "vars": ["Start", "End"]} and "Start and End hold months" in c["text"]
    meta = transforms.apply(files, s.meta["id"], "as_dates", {"vars": ["Start", "End"]})["meta"]
    assert files.read_frame(meta)["Start"].tolist() == start.tolist()
    (c,) = chooser.cautions(files, meta, "repeated", {"measures": ["Start", "End"]})
    assert c["fix"]["op"] == "time_between" and c["goal"] == "describe"
    (c,) = chooser.cautions(files, s.meta, "groups", {"outcome": ["Start"], "groups": ["SME"]})
    assert c["fix"]["vars"] == ["Start"]


def test_the_same_variable_in_two_places_is_said_and_taken_out(forms):
    say = lambda goal, slots: chooser.cautions(forms.files, forms.meta, goal, slots)
    (one,) = say("groups", {"outcome": ["income"], "groups": ["income"]})
    assert one["kind"] == "same_twice" and "“What you measured” and under “The groups” as well" in one["text"] and "fills" not in one
    (one,) = say("predict", {"outcome": ["income"], "predictors": ["income", "site"]})
    assert one["fills"] == {"predictors": ["site"]} and one["fix_label"] == "Take it out of “What might predict it”"
    (one,) = say("describe", {"vars": ["site"], "by": ["site"]})
    assert one["fills"] == {"by": []}
    assert "same_twice" not in kinds(forms, "describe", {"vars": ["income", "site"], "by": ["site"]})           # a whole list, split by one of them
    assert "same_twice" not in kinds(forms, "groups", {"outcome": ["income"], "groups": ["site"], "allow": ["rating"]})


def test_how_many_of_so_many_is_never_all_of_them(study):
    s = study(pd.DataFrame({"Class": ["Spin", "Yoga", "HIIT", "Pilates"] * 15, "Booked/Capacity": [f"{4 + i * 7 % 17}/20" for i in range(60)]}))
    found = {f["id"]: f for f in quality.check(s.meta, s.files.read_frame(s.meta))["findings"]}
    meta = transforms.apply(s.files, s.meta["id"], found["two_readings"]["fix"]["op"], found["two_readings"]["fix"]["args"])["meta"]
    assert "amounts_as_text" not in {f["id"] for f in quality.check(meta, s.files.read_frame(meta))["findings"]}, "each has a variable of its own already"


def test_a_table_of_counts_saved_from_r_is_told_past_its_row_numbers(files):
    rows = [(i + 1, c, s, a, (i * 37) % 90) for i, (c, s, a) in enumerate((c, s, a) for c in ("1st", "2nd", "3rd", "Crew") for s in ("Male", "Female") for a in ("Child", "Adult"))]
    titanic = pd.DataFrame(rows, columns=["Unnamed: 0", "Class", "Sex", "Age", "Freq"])
    s = Study(files, titanic)
    found = [f for f in quality.check(s.meta, files.read_frame(s.meta))["findings"] if f["id"] == "counted_up"]
    assert found and [v["name"] for v in found[0]["vars"]] == ["Freq"] and found[0]["fix"]["op"] == "weight"


def test_what_a_filter_left_of_the_row_numbers_is_no_measure(files):
    left = [i for i in range(1, 60) if i % 4]
    s = Study(files, pd.DataFrame({"Unnamed: 0": left, "seqno": left[::-1], "Rate": [i % 7 + 0.5 for i in left]}))
    first = s.meta["variables"][0] if isinstance(s.meta["variables"], list) else next(iter(s.meta["variables"].values()))
    assert first["label"] == "Row number"
    for name in (first["name"], "seqno"):
        assert "case_number" in [c["kind"] for c in chooser.cautions(files, s.meta, "relate", {"vars": [name, "Rate"]})], name
    years = Study(files, pd.DataFrame({"Unnamed: 0": [y for y in range(1950, 2000) if y % 5], "Rate": [i % 7 + 0.5 for i in range(40)]}))
    assert years.meta["variables"][0]["label"] != "Row number"


def test_expert_is_given_the_step_that_numbers_words(files):
    """The question grid refused Agree and Disagree as words, and named a menu where one button would do."""
    said = ["Strongly disagree", "Disagree", "Neither agree nor disagree", "Agree", "Strongly agree"]
    rng = np.random.default_rng(5)
    df = pd.DataFrame({**{f"q{i}": rng.choice(said, 60) for i in range(1, 5)}, "team": rng.choice(["A", "B"], 60)})
    meta = files.adopt("t", df.copy(), {}, {"kind": "upload"})
    slots = {"vars": ["q1", "q2", "q3", "q4"], "by": ["team"]}
    one = next(w for w in chooser.check_spec(files, meta, "question_grid", slots) if w["kind"] == "ratings_as_words")
    assert one["text"].startswith("4 of these hold words") and set(one["fix"]["vars"]) == set(slots["vars"])
    fix = {k: v for k, v in one["fix"].items() if k != "op"}
    meta = transforms.apply(files, meta["id"], one["fix"]["op"], fix)["meta"]
    assert not any(w["kind"] == "ratings_as_words" for w in chooser.check_spec(files, meta, "question_grid", slots))
    assert run("question_grid", {"slots": slots, "options": {}}, files, meta)["blocks"]
    teams = chooser.check_spec(files, meta, "question_grid", {"vars": ["team"], "by": []})
    assert not any(w["kind"] == "ratings_as_words" for w in teams), "teams have no order"


def test_a_gift_left_blank_for_those_who_gave_none_can_be_counted_as_nought(files):
    """Pack B brings in more replies of £10; the average gift alone would call Pack A the better."""
    n = 200
    yes = [i % 100 < (10 if i < 100 else 30) for i in range(n)]
    d = pd.DataFrame({"Pack": ["A"] * 100 + ["B"] * 100, "Responded": np.where(yes, "Yes", "No"), "Gift": [(20.0 if i < 100 else 10.0) + i % 3 if y else np.nan for i, y in enumerate(yes)], "Age": np.arange(n) % 60 + 20.0})
    s = Study(files, d)
    slots = {"outcome": ["Gift"], "groups": ["Pack"]}
    (found,) = [c for c in chooser.cautions(files, s.meta, "groups", slots) if c["kind"] == "blank_where_no"]
    assert "all 160 cases where Responded is “No”" in found["text"] and "other 40" in found["text"]
    made = files.read_frame(transforms.apply(files, s.meta["id"], found["fix"]["op"], found["fix"])["meta"])[found["fills"]["outcome"][0]]
    assert made.notna().all() and made.groupby(d["Pack"]).mean()["B"] > made.groupby(d["Pack"]).mean()["A"]
    some = Study(files, d.assign(Gift=d["Gift"].where(np.arange(n) % 7 > 0)))          # blank for some who did respond as well
    assert not [c for c in chooser.cautions(files, some.meta, "groups", slots) if c["kind"] == "blank_where_no"]


def test_an_answer_most_have_left_empty_is_told_beside_another_as_well(files):
    """Appeal has Upheld and Rejected for a third of the tickets, and nothing where nobody appealed."""
    d = pd.DataFrame({"Street": ["High St", "Mill Lane", "Station Rd"] * 40, "Appeal": [("Upheld", "Rejected", "Rejected")[i % 3] if i % 10 < 3 else None for i in range(120)], "VAT rate": [("20%", "20%", "0%", "20%", "Exempt")[i % 5] for i in range(120)]})
    s = Study(files, d)
    kinds_of = lambda goal, **slots: [c["kind"] for c in chooser.cautions(files, s.meta, goal, slots)]
    assert "gaps_beside" in kinds_of("relate", vars=["Street", "Appeal"]) and "gaps_beside" in kinds_of("groups", outcome=["Appeal"], groups=["Street"])
    assert "gaps_beside" not in kinds_of("relate", vars=["Street", "VAT_rate"])
    assert not [v for f in quality.check(s.meta, files.read_frame(s.meta))["findings"] if (f.get("fix") or {}).get("op") == "as_numbers" for v in f["vars"]]          # 20%, 0% and Exempt are three groups


def test_ten_questions_in_words_are_offered_as_one_grid(files):
    """A form gives Agree and Disagree as words. The guide had a Question grid first for them on a big file, and it refused."""
    words = ["Strongly disagree", "Disagree", "Neither", "Agree", "Strongly agree"]
    n = 300
    r = np.random.default_rng(1)
    s = Study(files, pd.DataFrame({**{f"q{i}": np.array(words)[r.integers(0, 5, n)] for i in range(4)}, "day": np.array(["Early", "Late", "Night"])[r.integers(0, 3, n)]}))
    four = {"vars": [f"q{i}" for i in range(4)]}
    (said,) = chooser.cautions(files, s.meta, "describe", four)
    assert said["kind"] == "ratings_as_words" and "These 4 questions share one set of answers" in said["text"]
    assert [x["procedure"] for x in chooser.suggest_tried(files, s.meta, "describe", four)] == ["frequencies"]
    meta = transforms.apply(files, s.meta["id"], said["fix"]["op"], said["fix"])["meta"]
    assert chooser.suggest_tried(files, meta, "describe", four)[0]["procedure"] == "question_grid" and not chooser.cautions(files, meta, "describe", four)
    assert not [c for c in chooser.cautions(files, s.meta, "describe", {"vars": ["q0", "q1"]}) if c["kind"] == "ratings_as_words"]


def test_a_line_is_drawn_through_figures_and_not_through_words(files, monkeypatch):
    monkeypatch.setattr(chooser, "TRY_CASES", -1)
    s = Study(files, pd.DataFrame({"kind": list("xyzx") * 10, "n": np.arange(40.0), "when": np.repeat(np.arange(10), 4)}))
    found = chooser.suggest_tried(files, s.meta, "series", {"series": ["n", "kind"], "time": ["when"]})
    assert [(x["procedure"], x["slots"]["show"]) for x in found] == [("chart", ["n"])]
    assert "chart" not in [x["procedure"] for x in chooser.suggest_tried(files, s.meta, "series", {"series": ["kind"], "time": ["when"]})]


def test_tonnes_are_measured_and_are_no_count_of_things(files):
    r = np.random.default_rng(3)
    whole, share = r.normal(9000, 400, 40).round(), r.normal(0.42, 0.03, 40)
    some = (whole * share).round()
    for unit, first in (("tonnes", "anova_oneway"), ("bags", "rates")):
        df = pd.DataFrame({"Council": ["A", "B", "C", "D"] * 10, f"Waste collected ({unit})": whole, f"Recycled ({unit})": some, "Recycling rate (%)": (100 * some / whole).round(1)})
        meta = files.adopt("Waste", df, {}, {"kind": "upload"})
        assert chooser.suggest_tried(files, meta, "groups", {"outcome": [meta["variables"][3]["name"]], "groups": ["Council"]})[0]["procedure"] == first


def test_the_takings_come_of_the_tickets_sold(files):
    r = np.random.default_rng(4)
    meta = files.adopt("Shows", pd.DataFrame({"Sold": r.integers(100, 420, 50), "Box office": r.normal(5000, 900, 50).round()}), {}, {"kind": "upload"})
    (line,) = [s for s in chooser.suggest(meta, "relate", {"vars": ["Sold", "Box_office"]}) if s["procedure"] == "regression_linear"]
    assert line["slots"]["dependent"] == ["Box_office"]


@pytest.mark.parametrize("beside, kind", [("Warranty", "long_since"), ("Postcode", "dates_apart")])
def test_how_old_a_laptop_is_and_not_the_day_it_was_bought(files, beside, kind):
    r = np.random.default_rng(5)
    bought = pd.Timestamp("2018-01-01") + pd.to_timedelta(r.integers(0, 2500, 80), unit="D")
    meta = files.adopt("Laptops", pd.DataFrame({"Purchased": bought, beside: ["a", "b"] * 40, "Speed": r.normal(83, 9, 80).round()}), {}, {"kind": "upload"})
    (c,) = [c for c in chooser.cautions(files, meta, "relate", {"vars": ["Purchased", "Speed"]}) if c["variable"] == "Purchased"]
    assert c["kind"] == kind and (kind != "long_since" or "how old a machine is" in c["text"] and c["fix"]["op"] == "time_between")


def test_not_known_marked_as_missing_is_no_third_group(files):
    r = np.random.default_rng(8)
    meta = files.adopt("Horses", pd.DataFrame({"Laminitis": ["Y", "N", "N", "N/K"] * 25, "Weight": r.normal(520, 40, 100).round()}), {"Laminitis": {"missing": ["N/K"]}}, {"kind": "upload"})
    first = lambda goal, **slots: chooser.suggest_tried(files, meta, goal, slots)[0]["procedure"]
    assert first("groups", outcome=["Weight"], groups=["Laminitis"]) == "ttest_independent"
    assert first("predict", outcome=["Laminitis"], predictors=["Weight"]) == "regression_logistic"


@pytest.mark.parametrize("left_out", ["code", "filter"])
def test_what_the_guide_works_out_is_from_the_answers_in_use(files, left_out):
    """Waits of 0 to 40 are no long tail, whatever 9999 for "not recorded" or the rows left out would make of them."""
    r = np.random.default_rng(9)
    df = pd.DataFrame({"Wait": r.uniform(5, 40, 120).round(1), "Site": ["A", "B"] * 60, "Use": 1.0})
    df.loc[::11, ["Wait", "Use"]] = [9999.0, 2.0]
    meta = files.adopt("Waits", df, {"Wait": {"missing": [9999]}} if left_out == "code" else {}, {"kind": "upload"})
    if left_out == "filter":
        meta["filter"] = {"expr": "Use == 1"}
    for goal, slots, first in (("groups", {"outcome": ["Wait"], "groups": ["Site"]}, "ttest_independent"), ("predict", {"outcome": ["Wait"], "predictors": ["Site"]}, "regression_linear")):
        found = chooser.suggest_tried(files, meta, goal, slots)
        assert found[0]["procedure"] == first and not any("9,999" in s["why"] or "average is" in s["why"] for s in found)


def test_three_who_preferred_not_to_say_are_no_group_to_compare(files):
    r = np.random.default_rng(2)
    said = ["Female"] * 60 + ["Male"] * 50 + ["Non-binary"] * 6 + ["Prefer not to say"] * 3
    s = Study(files, pd.DataFrame({"Gender": said, "Salary (£)": r.normal(40000, 6000, len(said)).round(0)}))
    pay = s.meta["variables"][1]["name"]
    (one,) = chooser.cautions(s.files, s.meta, "groups", {"outcome": [pay], "groups": ["Gender"]})
    assert one["kind"] == "not_a_group" and one["fix_label"] == "Leave out Prefer not to say"
    assert one["text"] == "“Prefer not to say” is no answer to Gender, and would be compared as a group like the rest (3 cases)."
    s.meta = transforms.apply(s.files, s.meta["id"], one["fix"]["op"], {k: v for k, v in one["fix"].items() if k != "op"})["meta"]
    slots = {"outcome": [pay], "groups": [one["becomes"]]}
    assert not chooser.cautions(s.files, s.meta, "groups", slots)
    first = chooser.suggest_tried(s.files, s.meta, "groups", slots)[0]
    assert "“Prefer not to say”" not in " ".join(s.run(first["procedure"], first["options"], **first["slots"]).plain())


@pytest.mark.parametrize("sizes, said", [((60, 50, 2), "“C” has only 2 cases."), ((60, 50, 1), "“C” has only 1 case."), ((4, 4, 4), None), ((3, 6, 6), None), ((60, 50, 20), None)])
def test_a_group_of_two_among_many_is_told_of_and_a_small_trial_is_not(files, sizes, said):
    r = np.random.default_rng(3)
    s = Study(files, pd.DataFrame({"Site": [g for g, n in zip("ABC", sizes) for _ in range(n)], "Score": r.normal(50, 9, sum(sizes)).round(2)}))
    found = [c for c in chooser.cautions(s.files, s.meta, "groups", {"outcome": ["Score"], "groups": ["Site"]}) if c["kind"] == "not_a_group"]
    assert [c["text"].startswith(said) for c in found] == ([True] if said else [])


def test_one_answer_of_four_becomes_a_yes_or_a_no(files):
    r = np.random.default_rng(4)
    out = r.choice(["Attended", "DNA", "Cancelled by patient", "Cancelled by clinic", "Not known"], 400, p=[0.6, 0.15, 0.12, 0.08, 0.05])
    s = Study(files, pd.DataFrame({"Outcome": out, "Age": r.normal(50, 15, 400).round(0), "Clinic": r.choice(["Physio", "Podiatry", "Diabetes"], 400)}))
    for goal, slots in (("groups", {"outcome": ["Outcome"], "groups": ["Clinic"]}), ("predict", {"outcome": ["Outcome"], "predictors": ["Age", "Clinic"]}), ("describe", {"vars": ["Outcome"], "by": ["Clinic"]})):
        (one,) = chooser.cautions(s.files, s.meta, goal, slots)
        assert one["kind"] == "one_answer" and "has 4 answers" in one["text"]
        assert [w["fix_label"] for w in (one, *one["ways"])] == ["“Attended”, yes or no", "“DNA”, yes or no", "“Cancelled by clinic”, yes or no", "“Cancelled by patient”, yes or no"]
    way = one["ways"][0]
    s.meta = transforms.apply(s.files, s.meta["id"], way["fix"]["op"], {k: v for k, v in way["fix"].items() if k != "op"})["meta"]
    made = next(v for v in s.meta["variables"] if v["name"] == way["becomes"])
    held = s.files.read_frame(s.meta, [made["name"]])[made["name"]]
    assert made["label"] == "Outcome: DNA" and (held == "Yes").sum() == (out == "DNA").sum() and held.isna().sum() == (out == "Not known").sum()
    slots = {"outcome": [made["name"]], "predictors": ["Age", "Clinic"]}
    assert not chooser.cautions(s.files, s.meta, "predict", slots)
    assert "regression_logistic" in [x["procedure"] for x in chooser.suggest_tried(s.files, s.meta, "predict", slots)]


@pytest.mark.parametrize("words", [["Never", "Sometimes", "Often", "Always"], ["Jan", "Feb", "Mar"], ["Yes", "No", "Don't know"], ["Red", "Blue"]])
def test_answers_with_an_order_or_only_two_are_not_offered_one_at_a_time(files, words):
    r = np.random.default_rng(5)
    s = Study(files, pd.DataFrame({"Answer": r.choice(words, 300), "Site": r.choice(["North", "South"], 300)}))
    assert "one_answer" not in [c["kind"] for c in chooser.cautions(s.files, s.meta, "groups", {"outcome": ["Answer"], "groups": ["Site"]})]


def test_who_did_not_attend_is_known_well_enough(files):
    """The guide said of Attended, Cancelled and Did not attend that nobody knew which of the first two the last one was."""
    s = Study(files, pd.DataFrame({"Outcome": ["Attended", "Did not attend", "Attended", "Cancelled"] * 40, "Clinic": ["Physio", "Podiatry", "Diabetes", "Physio", "Podiatry"] * 32}))
    (one,) = chooser.cautions(s.files, s.meta, "groups", {"outcome": ["Outcome"], "groups": ["Clinic"]})
    assert one["kind"] == "one_answer" and [w["fix_label"] for w in one["ways"]] == ["“Did not attend”, yes or no", "“Cancelled”, yes or no"]
