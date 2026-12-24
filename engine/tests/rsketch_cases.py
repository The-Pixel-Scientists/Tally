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
# name: (analysis, slots, options, how the file is read)
CASES = {
    **{p: (p, *(v if isinstance(v, tuple) else (v, {})), {}) for p, v in RUNS.items()},
    "crosstabs, two each way": ("crosstabs", {"rows": ["region", "worry"], "cols": ["gender"]}, {}, {}),
    "descriptives, several": ("descriptives", {"vars": ["score1", "income"]}, {"ci": True}, {}),
    "means, two ways": ("means", {"vars": ["score1", "score2"], "by": ["region", "gender"]}, {}, {}),
    "anova, tukey": ("anova_oneway", {"vars": ["score1"], "by": ["region"]}, {"posthoc": "tukey"}, {}),
    "anova, bonferroni": ("anova_oneway", {"vars": ["score1"], "by": ["region"]}, {"posthoc": "bonferroni"}, {}),
    "factorial, main effects": ("anova_factorial", {"dependent": ["score1"], "factors": ["region", "gender"]}, {"interactions": False}, {}),
    "correlations, spearman": ("correlations", {"vars": ["age", "score1", "score2"]}, {"method": "spearman"}, {}),
    "linear, robust": ("regression_linear", MODEL, {"robust": True}, {}),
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
    "weighted frequencies": ("frequencies", {"vars": ["region"]}, {"ci": True}, {"weight": "wt"}),
    "weighted descriptives": ("descriptives", {"vars": ["score1", "income"]}, {"ci": True}, WEIGHTED),
    "weighted crosstabs": ("crosstabs", {"rows": ["transport"], "cols": ["gender"]}, {}, WEIGHTED),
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


def held(out: dict, said: str) -> tuple[list, list]:
    """The figures of a result that R printed, to as many digits as it
    printed, and those it did not: every number with a fraction in the
    tables, whichever way round its sign. A 1 that one computer works out as
    0.9999999999 is a whole number all the same."""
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
                if isinstance(v, float) and v and math.isfinite(v) and not (round(v) and abs(v - round(v)) <= 1e-9 * abs(v)):
                    near = any(
                        abs(x - w) <= max(slack, 5e-5 * x) and slack <= 0.02 * w or w < 1e-4 and x < 1e-3 and slack < 1e-3
                        for w in (abs(v), abs(v) / 100)   # R gives a share where Tally gives a percentage
                        for x, slack in printed
                    )
                    (there if near else gone).append(f"{block['title'][:18]}/{i}/{key}={v:.6g}")
    return there, gone
