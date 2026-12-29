"""The results whose R is held to Tally's figures: by test_rsketch.py, and by
reference/make_r_sketches.py, which runs it."""

import functools
import math
import re
import tempfile
from pathlib import Path

import numpy as np

from conftest import Study
from tally_engine.datasets import Files
from tally_engine.storage import LocalStore
from test_sketch import ITEMS, RUNS, study_frame

HERE = Path(__file__).resolve().parent / "reference"
MODEL = {"dependent": ["score1"], "covariates": ["age", "score2"], "factors": ["gender"]}
WEIGHTED = {"weight": "wt", "design": {"kind": "survey", "strata": "region", "cluster": None}}
YES = {**MODEL, "dependent": ["satisfied"]}
VISITS = {**MODEL, "dependent": ["visits"]}
SOME_PATHS = {"factors": [{"name": "Trust", "items": ITEMS[:3]}, {"name": "", "items": ITEMS[3:]}], "paths": [{"to": "Factor 2", "from": ["Trust", "age"]}, {"to": "score1", "from": ["Factor 2", "age"]}]}
# name: (analysis, slots, options, how the file is read)
CASES = {
    **{p: (p, *(v if isinstance(v, tuple) else (v, {})), {}) for p, v in RUNS.items()},
    "crosstabs, two each way": ("crosstabs", {"rows": ["region", "worry"], "cols": ["gender"]}, {}, {}),
    "descriptives, several": ("descriptives", {"vars": ["score1", "income"]}, {"ci": True}, {}),
    "means, two ways": ("means", {"vars": ["score1", "score2"], "by": ["region", "gender"]}, {}, {}),
    "anova, tukey": ("anova_oneway", {"vars": ["score1"], "by": ["region"]}, {"posthoc": "tukey"}, {}),
    "anova, bonferroni": ("anova_oneway", {"vars": ["score1"], "by": ["region"]}, {"posthoc": "bonferroni"}, {}),
    "factorial, main effects": ("anova_factorial", {"dependent": ["score1"], "factors": ["region", "gender"]}, {"interactions": False}, {}),
    "factorial, in blocks": ("anova_factorial", {"dependent": ["score1"], "factors": ["region", "arm"], "blocks": ["gender"]}, {}, {}),
    "correlations, spearman": ("correlations", {"vars": ["age", "score1", "score2"]}, {"method": "spearman"}, {}),
    "linear, robust": ("regression_linear", MODEL, {"robust": True}, {}),
    "linear, against the placebo": ("regression_linear", {**MODEL, "factors": ["gender", "arm"]}, {}, {}),
    "logistic, against the placebo": ("regression_logistic", {**YES, "factors": ["arm"]}, {}, {}),
    "multinomial, against the placebo": ("regression_multinomial", {"dependent": ["arm"], "covariates": ["age"], "factors": ["gender"]}, {}, {}),
    "cox, against the placebo": ("cox", {"time": ["time"], "event": ["event"], "covariates": ["age"], "factors": ["arm"]}, {}, {}),
    "mixed, against the placebo": ("mixed", {**VISITS, "factors": ["arm"], "cluster": ["clinic"]}, {"family": "poisson"}, {}),
    "linear, two together": ("regression_linear", {**MODEL, "factors": ["gender", "arm"], "together": ["gender", "arm"]}, {}, {}),
    "logistic, two together": ("regression_logistic", {**YES, "together": ["age", "gender"]}, {}, {}),
    "mixed, two together": ("mixed", {**MODEL, "cluster": ["clinic"], "together": ["age", "gender"]}, {}, {}),
    "counts, two together": ("glm", {**VISITS, "factors": ["gender", "arm"], "together": ["gender", "arm"]}, {"family": "poisson"}, {}),
    "gee, two together": ("gee", {**YES, "cluster": ["clinic"], "together": ["age", "gender"]}, {"family": "logit"}, {}),
    "cox, two together": ("cox", {"time": ["time"], "event": ["event"], "covariates": ["age"], "factors": ["arm", "gender"], "together": ["arm", "gender"]}, {}, {}),
    "linear, clustered": ("regression_linear", {**MODEL, "cluster": ["clinic"]}, {}, {}),
    "linear, fixed effects": ("regression_linear", {**MODEL, "fixed": ["region"]}, {}, {}),
    "logistic, the other answer": ("regression_logistic", YES, {"event": "0"}, {}),
    "logistic, clustered": ("regression_logistic", {**YES, "cluster": ["clinic"]}, {}, {}),
    "poisson, a rate": ("glm", {**VISITS, "covariates": ["score1"], "exposure": ["age"]}, {"family": "poisson"}, {}),
    "negative binomial": ("glm", VISITS, {"family": "negbin"}, {}),
    "gamma": ("glm", {**MODEL, "dependent": ["time"]}, {"family": "gamma"}, {}),
    "probit": ("glm", YES, {"family": "probit"}, {}),
    "ordinal, probit": ("regression_ordinal", {**MODEL, "dependent": ["worry"]}, {"link": "probit"}, {}),
    "mixed, varying effect": ("mixed", {**MODEL, "cluster": ["clinic"], "slope": ["age"]}, {"reml": False}, {}),
    "mixed, yes or no": ("mixed", {**YES, "cluster": ["clinic"]}, {"family": "logit"}, {}),
    "mixed, counts": ("mixed", {**VISITS, "cluster": ["clinic"]}, {"family": "poisson"}, {}),
    "gee, yes or no": ("gee", {**YES, "cluster": ["clinic"]}, {"family": "logit"}, {}),
    "summary table of everyone": ("summary_table", {"vars": ["age", "income", "transport"], "by": []}, {}, {}),
    "summary table, medians, each on its own": ("summary_table", {"vars": ["age", "score1", "satisfied"], "by": ["gender"]}, {"numbers": "median", "test": "raw"}, {}),
    "weighted summary table": ("summary_table", {"vars": ["age", "transport", "satisfied"], "by": ["gender"]}, {"numbers": "mean"}, WEIGHTED),
    "weighted frequencies": ("frequencies", {"vars": ["region"]}, {"ci": True}, {"weight": "wt"}),
    "weighted descriptives": ("descriptives", {"vars": ["score1", "income"]}, {"ci": True}, WEIGHTED),
    "weighted crosstabs": ("crosstabs", {"rows": ["transport"], "cols": ["gender"]}, {}, WEIGHTED),
    "weighted means, two ways": ("means", {"vars": ["score1"], "by": ["region", "gender"]}, {}, WEIGHTED),
    "weighted means": ("means", {"vars": ["score1"], "by": ["gender"]}, {}, WEIGHTED),
    "weighted t-test": ("ttest_independent", {"vars": ["score1"], "by": ["gender"]}, {}, WEIGHTED),
    "weighted paired": ("ttest_paired", {"first": ["score1"], "second": ["score2"]}, {}, WEIGHTED),
    "weighted t-test of one": ("ttest_one", {"vars": ["score1"]}, {"value": 60}, WEIGHTED),
    "weighted anova": ("anova_oneway", {"vars": ["score1"], "by": ["worry"]}, {"posthoc": "none"}, WEIGHTED),
    "weighted correlations": ("correlations", {"vars": ["score1", "score2"]}, {}, {"weight": "wt"}),
    "weighted correlations with gaps": ("correlations", {"vars": ["warmth", "repeat", "income"]}, {}, {"weight": "wt"}),
    "weighted correlations, complete cases": ("correlations", {"vars": ["warmth", "repeat", "income"]}, {"missing": "listwise"}, {"weight": "wt"}),
    "weighted linear": ("regression_linear", MODEL, {}, WEIGHTED),
    "weighted logistic": ("regression_logistic", YES, {}, WEIGHTED),
    "weighted counts": ("glm", VISITS, {"family": "poisson"}, WEIGHTED),
    "net score, promoters the wrong way round": ("net_score", {"vars": ITEMS[:2], "by": ["region"]}, {"count": "two", "best": "low"}, {}),
    "weighted net score": ("net_score", {"vars": ITEMS[:2], "by": ["gender"]}, {}, WEIGHTED),
    "waves, by their means": ("wave_change", {"vars": ["worry", "score1", "transport"], "by": ["region"]}, {"since": "first", "follow": "mean"}, {}),
    "weighted waves": ("wave_change", {"vars": ["worry", "score1", "transport", "satisfied"], "by": ["region"]}, {}, {"weight": "wt"}),
    "waves, a rating in words": ("wave_change", {"vars": ["agree"], "by": ["region"]}, {}, {}),
    "waves, a rating in words, weighted": ("wave_change", {"vars": ["agree"], "by": ["region"]}, {}, {"weight": "wt"}),
    "how many at a time, by the year": ("how_many_at_a_time", {"start": ["came"], "end": ["went"]}, {"every": "year"}, {}),
    "how many at a time, all still there": ("how_many_at_a_time", {"start": ["came"]}, {"every": "quarter"}, {}),
    "the ones that say yes, highest first": ("case_list", {"vars": ["age", "region"], "only": ["satisfied"], "sort": ["score1"]}, {"order": "down", "most": 12}, {}),
    "every case, by its words": ("case_list", {"vars": ["age", "score1"], "sort": ["region"]}, {}, {}),
    "the share of yes in groups": ("yes_share", {"vars": ["satisfied", "event"], "by": ["region"]}, {}, {}),
    "the share of yes in groups, weighted": ("yes_share", {"vars": ["satisfied", "event"], "by": ["gender"]}, {}, WEIGHTED),
    "the same people twice, by high answers": ("paired_change", {"first": [*ITEMS[:2], "score1"], "second": [*ITEMS[2:4], "score2"]}, {"follow": "share"}, {}),
    "the same people twice, every answer": ("paired_change", {"first": ["region"], "second": ["worry"]}, {"follow": "each"}, {}),
    "the same people twice, weighted": ("paired_change", {"first": [*ITEMS[:2], "score1"], "second": [*ITEMS[2:4], "score2"]}, {}, {"weight": "wt"}),
    "the same people twice, high answers weighted": ("paired_change", {"first": ITEMS[:1], "second": ITEMS[1:2]}, {"follow": "share"}, WEIGHTED),
    "the same people three times": ("paired_change", {"first": [ITEMS[0], "score1"], "second": [ITEMS[1], "score2"], "later": [ITEMS[2], "score3"]}, {}, {}),
    "change in two groups": ("paired_change", {"first": [*ITEMS[:2], "score1"], "second": [*ITEMS[2:4], "score2"], "by": ["gender"]}, {}, {}),
    "change in two groups, by high answers": ("paired_change", {"first": ITEMS[:2], "second": ITEMS[2:4], "by": ["gender"]}, {"follow": "share"}, {}),
    "change in several groups": ("paired_change", {"first": [*ITEMS[:2], "score1"], "second": [*ITEMS[2:4], "score2"], "by": ["region"]}, {}, {}),
    "change in two groups, weighted": ("paired_change", {"first": [*ITEMS[:2], "score1"], "second": [*ITEMS[2:4], "score2"], "by": ["gender"]}, {}, {"weight": "wt"}),
    "change in several groups, weighted": ("paired_change", {"first": ["score1"], "second": ["score2"], "by": ["region"]}, {}, {"weight": "wt"}),
    "equivalence, one side": ("equivalence_independent", {"vars": ["score1"], "by": ["gender"]}, {"margin": 3, "units": "raw", "side": "lower", "level": "0.025"}, {}),
    "rates of two": ("rates", {"events": ["event"], "base": ["time"], "by": ["gender"]}, {"kind": "many"}, {}),
    "rates out of so many": ("rates", {"events": ["satisfied"], "base": ["one"], "by": ["gender"]}, {"kind": "once"}, {}),
    "a rate of everybody": ("rates", {"events": ["visits"], "base": ["age"]}, {}, {}),
    "rates on one mix": ("rates", {"events": ["satisfied"], "base": ["one"], "by": ["region"], "within": ["gender"]}, {"kind": "many"}, {}),
    "agreement of three": ("agreement", {"raters": ITEMS[:3]}, {}, {}),
    "agreement of two on numbers": ("agreement", {"raters": ["score1", "score2"]}, {}, {}),
    "agreement of three on numbers": ("agreement", {"raters": ["score1", "score2", "score3"]}, {}, {}),
    "path model with factors": ("path_model", {"items": ITEMS, "used": ["age", "score1"]}, SOME_PATHS, {}),
    "path model, normal theory": ("path_model", {"items": ITEMS, "used": ["age", "score1"]}, {**SOME_PATHS, "method": "ml", "errors": "q2 with q5"}, {}),
    "path model with gaps": ("path_model", {"used": ["age", "warmth", "repeat"]}, {"paths": [{"to": "warmth", "from": ["age"]}, {"to": "repeat", "from": ["warmth"]}], "gaps": "use"}, {}),
    "weighted path model": ("path_model", {"items": ITEMS, "used": ["age", "score1"]}, SOME_PATHS, {"weight": "wt"}),
    "weighted key drivers": ("key_drivers", {"dependent": ["score1"], "covariates": ["age", "score2"], "factors": ["gender"]}, {}, {"weight": "wt"}),
    "weighted moderation": ("moderation", {"x": ["age"], "w": ["satisfied"], "y": ["score1"], "covariates": ["score2"]}, {}, WEIGHTED),
    "runs about the mean": ("runs_test", {"vars": ["score1", "age"]}, {"cut": "mean"}, {}),
    "bayes regression, three": ("bayes_regression", {"dependent": ["score1"], "covariates": ["age", "visits", "score3"]}, {"prior": "wide"}, {}),
    "clusters by average linkage": ("hierarchical", {"vars": ["score1", "score2", "score3"]}, {"method": "average", "k": 4, "standardise": False}, {}),
    "a control chart of counts": ("control_chart", {"series": ["visits"]}, {"kind": "c", "first": 40}, {}),
    "a control chart of rates": ("control_chart", {"series": ["visits"], "base": ["age"]}, {"kind": "u"}, {}),
    "a control chart of shares": ("control_chart", {"series": ["visits"], "base": ["age"]}, {"kind": "p"}, {}),
    "a control chart with new limits": ("control_chart", {"series": ["income"], "time": ["when"]}, {"since": "101"}, {}),
    "autocorrelations of the differences": ("autocorrelation", {"series": ["value"], "time": ["when"]}, {"difference": True, "lags": 6}, {}),
    "a multiplying season": ("decomposition", {"series": ["value"], "time": ["when"]}, {"model": "multiplicative"}, {}),
    "a seasonal arima": ("arima", {"series": ["value"], "time": ["when"]}, {"p": 0, "d": 0, "q": 1, "sp": 1, "horizon": 4}, {}),
    "tables, by a banner": ("tables", {"rows": ["region", "transport"], "cols": ["gender", "worry"]}, {"stats": ["count", "colpct", "rowpct"]}, {}),
    "tables, of a measure": ("tables", {"rows": ["region"], "cols": ["gender"], "summary": ["score1"]}, {"stats": ["mean", "median", "sd", "min", "max"]}, {}),
    "tables, weighted": ("tables", {"rows": ["agree"], "cols": ["place"]}, {}, WEIGHTED),
    "tables, weighted means": ("tables", {"rows": ["region"], "cols": ["gender"], "summary": ["score1"]}, {"stats": ["mean"]}, WEIGHTED),
    "raking on two": ("rake", {"vars": ["gender", "agree"], "start": ["wt"]}, {"targets": [
        {"vars": ["gender"], "cells": [{"at": ["1"], "share": 51}, {"at": ["2"], "share": 49}]},
        {"vars": ["agree"], "cells": [{"at": [a], "share": s} for a, s in (("Agree", 30), ("Disagree", 25), ("Neither", 25), ("Strongly agree", 20))]}]}, {}),
    "matching every combination": ("rake", {"vars": ["gender", "satisfied"]}, {"method": "cells", "targets": [
        {"vars": ["gender", "satisfied"], "cells": [{"at": [g, s], "share": n} for g, s, n in (("1", "0", 30), ("1", "1", 20), ("2", "0", 32), ("2", "1", 18))]}]}, {}),
    "non-response, each alone": ("nonresponse", {"answered": ["satisfied"], "factors": ["region"], "covariates": ["age"], "start": ["wt"]}, {"method": "each"}, {}),
    "non-response in groups": ("nonresponse", {"answered": ["satisfied"], "factors": ["gender", "region"], "covariates": ["score1"], "start": ["wt"]}, {"groups": 4, "event": "0"}, {}),
    "careless, with the time taken": ("careless", {"vars": ITEMS, "time": ["time"]}, {"run": 3, "blank": 20}, {}),
    "power, cases needed": ("power", {}, {"test": "ttest_ind", "effect": 0.35, "deff": 1.4}, {}),
    "power, with some lost": ("power", {}, {"test": "ttest_ind", "effect": 0.35, "deff": 1.4, "lost": 20}, {}),
    "power, of an anova": ("power", {}, {"test": "anova", "solve": "power", "effect": 0.2, "n": 60, "groups": 4}, {}),
    "power, of two shares": ("power", {}, {"test": "proportions", "p1": 0.4, "p2": 0.52, "power": 0.9}, {}),
    "power, the least correlation": ("power", {}, {"test": "correlation", "solve": "effect", "n": 120}, {}),
    "power, of a paired test": ("power", {}, {"test": "ttest_paired", "solve": "power", "effect": 0.3, "n": 80}, {}),
    "power, of a chi-square": ("power", {}, {"test": "chisquare", "solve": "power", "effect": 0.15, "n": 400, "df": 3}, {}),
    "gaps in several": ("missing_analysis", {"vars": ["repeat", "score3", "income"]}, {}, {}),
    "clusters in the design": ("regression_linear", MODEL, {}, {"weight": "wt", "design": {"kind": "survey", "strata": None, "cluster": "clinic"}}),
    "a frequency weight": ("ttest_one", {"vars": ["score1"]}, {"value": 60}, {"weight": "clinic", "design": {"kind": "frequency"}}),
    # awkward names, words for codes, and missing codes
    "missing codes": ("descriptives", {"vars": ["warmth", "repeat"]}, {"ci": True}, {}),
    "missing codes, compared": ("ttest_independent", {"vars": ["warmth"], "by": ["place"]}, {"group1": "Côte d'Ivoire", "group2": 'The "old" town'}, {}),
    "words for codes": ("frequencies", {"vars": ["place", "agree"]}, {"ci": True}, {}),
    "words in order": ("anova_oneway", {"vars": ["warmth"], "by": ["agree"]}, {"posthoc": "tukey"}, {}),
    "words to predict with": ("regression_linear", {"dependent": ["warmth"], "covariates": ["repeat", "T"], "factors": ["place", "agree"]}, {}, {}),
    "words to predict": ("regression_logistic", {"dependent": ["said"], "covariates": ["repeat", "yes"], "factors": ["agree"]}, {"event": "No"}, {}),
    "words to predict, no order": ("regression_multinomial", {"dependent": ["place"], "covariates": ["repeat"], "factors": ["said"]}, {}, {}),
    "words, weighted": ("crosstabs", {"rows": ["agree"], "cols": ["place"]}, {}, {"weight": "wt"}),
    "words, weighted means": ("means", {"vars": ["warmth"], "by": ["place"]}, {}, {"weight": "wt"}),
    "words and clusters": ("mixed", {"dependent": ["warmth"], "covariates": ["T"], "factors": ["place"], "cluster": ["clinic"]}, {}, {}),
    "a partial correlation with an odd name": ("partial_correlation", {"vars": ["warmth", "repeat"], "controls": ["T"]}, {}, {}),
    "everyone asked": ("frequencies", {"vars": ["heard"]}, {"ci": True}, {"base": "asked"}),
    "everyone asked, weighted": ("crosstabs", {"rows": ["heard"], "cols": ["gender"]}, {}, {"base": "asked", "weight": "wt"}),
    "words over time": ("kaplan_meier", {"time": ["time"], "event": ["said"], "by": ["place"]}, {"happened": "Yes"}, {}),
    "one group of a split file": ("ttest_one", {"vars": ["score1"]}, {"value": 60}, {"split": ["gender"]}),
}


@functools.cache
def frame():
    """The study data, with what people's own files have: names R would trip on, words, and codes for no answer."""
    df = study_frame()
    n = np.arange(len(df))
    return df.assign(
        warmth=np.where(n % 41 == 0, 998.0, np.where(n % 53 == 0, 5.0, df["score1"])),
        repeat=df["score2"].where(n % 37 != 0, -1),
        T=df["age"],
        place=np.array(["Sud", "Côte d'Ivoire", 'The "old" town'])[n * 7 % 11 % 3],
        agree=np.array(["Disagree", "Neither", "Agree", "Strongly agree"])[np.digitize(df["score1"], [54, 60, 66])],
        heard=np.where(n % 9 == 4, 9, df["region"]),
        one=1,
        said=np.where(df["satisfied"] == 1, "Yes", "No"),
    )


KNOWN = {"warmth": {"missing": [5], "missing_range": [990, None]}, "repeat": {"missing_range": [None, 0]}, "heard": {"measure": "nominal", "missing": [9]}}


@functools.cache
def file():
    files = Files(LocalStore(tempfile.mkdtemp()))
    return files, Study(files, frame(), known=KNOWN).meta["id"]


def result(case: str) -> dict:
    from tally_engine.procedures import run

    proc, slots, options, read = CASES[case]
    files, at = file()
    return run(proc, {"slots": slots, "options": options}, files, {**files.read_meta(at), **read})


NUMBER = re.compile(r"(?<![A-Za-z_.\d])-?\d+(?:\.(\d+))?(?:e([-+]\d+))?")


def held(out: dict, said: str, near: float = 5e-5) -> tuple[list, list]:
    """The figures of a result that R printed, to as many digits as it
    printed, and those it did not: every number with a fraction in the
    tables, whichever way round its sign. A 1 that one computer works out as
    0.9999999999 is a whole number all the same. near is how far apart two
    figures that a search arrived at may be, as a share of them."""
    printed = []
    for m in NUMBER.finditer(said):
        if m.group(1) or m.group(2):
            at = int(m.group(2) or 0) - len(m.group(1) or "")
            if abs(at) < 300:
                printed.append((abs(float(m.group())), 0.6 * 10.0 ** at))
    there, gone = [], []
    for block in out["blocks"]:
        if block["type"] != "table":
            continue
        for i, row in enumerate(block["rows"]):
            for key, v in row.items():
                own = 0.0                   # how far Tally's own figure is rounded, where a table gives it in words
                if isinstance(v, str) and (words := re.fullmatch(r"(\d+\.\d+)( \(.+\))?", v)):      # "0.2523 (small)"
                    v, own = float(words[1]), 0.6 * 10.0 ** -len(words[1].partition(".")[2])
                if isinstance(v, float) and v and math.isfinite(v) and not (round(v) and abs(v - round(v)) <= 1e-9 * abs(v)):
                    same = any(
                        abs(x - w) <= max(slack, near * x, own) and slack <= 0.02 * w or w < 1e-4 and x < 1e-3 and slack < 1e-3
                        for w in (abs(v), abs(v) / 100)   # R gives a share where Tally gives a percentage
                        for x, slack in printed
                    )
                    (there if same else gone).append(f"{block['title'][:18]}/{i}/{key}={v:.6g}")
    return there, gone
