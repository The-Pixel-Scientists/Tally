"""The confirmatory factor analysis dialog and its words. The sums are in
factors.py."""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import stats

from .. import gaps, ordered
from ..datasets import Problem
from ..models import made_of_the_rest, the_repeat
from ..factors import LEVELS, Cases, Shape, analyse, analyse_gaps, analyse_steps, apart, factor_scores, improvements, standardised, stricter
from ..results import Result, col, fmt_num, fmt_p, heat_chart, told
from . import Opt, Slot, procedure

MOST_ITEMS = 100
MOST_WITH_GAPS = 50                 # past this the curvature of all the covariances is too large to hold
FEWEST_TOGETHER = 10                # cases that answered both of any two items
MOST_GROUPS = 20
MOST_STEPS, FEW_STEPS = 10, 4       # different answers to an item: the most that are read as ordered steps, and so few that numbers mislead
CFI_FALL, RMSEA_RISE = 0.010, 0.015 # more than this, and what was held the same is not (Cheung and Rensvold 2002; Chen 2007)


def pairs_named(text: str, names: list[str]) -> list[tuple[int, int]]:
    """Pairs of items typed as "q1 with q2, q4 with q5"."""
    out = []
    for part in re.split(r"[,;\n]+", text):
        if not part.strip():
            continue
        two = [x.strip() for x in re.split(r"\s+with\s+|\s+and\s+|~~|\s+", part.strip()) if x.strip()]
        if len(two) != 2 or two[0] == two[1]:
            raise Problem(f"“{part.strip()}” is not a pair of items. Write each pair as “{names[0]} with {names[1]}”, with commas between pairs.")
        for x in two:
            if x not in names:
                raise Problem(f"{x} is not one of the items, so its error cannot be paired.")
        pair = tuple(sorted(names.index(x) for x in two))
        if pair not in out:
            out.append(pair)
    return out


def fit_word(m: dict) -> str:
    """The usual rules of thumb (Hu and Bentler 1999; Browne and Cudeck 1993)."""
    if "rmsea" not in m:
        return ""
    if m["cfi"] >= 0.95 and m["rmsea"] <= 0.06 and m["srmr"] <= 0.08:
        return "well"
    if m["cfi"] >= 0.90 and m["rmsea"] <= 0.08 and m["srmr"] <= 0.10:
        return "acceptably"
    return "poorly"


@dataclass
class Gathered:
    """The cases a model is fitted to."""
    df: pd.DataFrame
    X: np.ndarray
    n: int
    asked: int                      # cases there were
    partly: int                     # that answered some but not all
    with_gaps: bool                 # and count for those
    points: list[int]               # different answers to each


def gather(ctx, names: list[str], by: str | None, use: bool, word: str = "item") -> Gathered:
    """The cases with an answer to every one of these, or with use, those
    with any. Says plainly what no model could be fitted to."""
    p = len(names)
    df = ctx.frame(names + ([by] if by else []), drop=False, numeric=names)
    asked = len(df)
    holes = df[names].isna()
    partly = int((holes.any(axis=1) & ~holes.all(axis=1)).sum())
    with_gaps = use and partly > 0
    df = df[~holes.all(axis=1)] if with_gaps else df.dropna(subset=names)
    X = df[names].to_numpy(dtype="float64")
    n = len(X)
    if n <= p:
        raise Problem(f"There are {n:,} cases with an answer to every {word}, too few for {p} {word}s." if not with_gaps else f"There are {n:,} cases with an answer, too few for {p} {word}s.")
    if with_gaps:
        if p > MOST_WITH_GAPS:
            raise Problem(f"Cases that skipped some {word}s can be counted with up to {MOST_WITH_GAPS} {word}s, and this model has {p}. Leave those cases out, or take out some {word}s.")
        have = (~np.isnan(X)).astype(float)
        both = have.T @ have
        if both.min() < FEWEST_TOGETHER:
            i, k = np.unravel_index(int(np.argmin(both)), both.shape)
            raise Problem(f"Only {int(both[i, k]):,} cases answered {names[i]}." if i == k else f"Only {int(both[i, k]):,} cases answered both {names[i]} and {names[k]}, too few to say how the two go together. Take one of them out.")
    same = np.nanmax(X, axis=0) == np.nanmin(X, axis=0)
    if same.any():
        raise Problem(f"{names[int(np.argmax(same))]} is the same for every case, so it cannot {'measure' if word == 'item' else 'say'} anything.")
    alike = pd.DataFrame(X).corr().to_numpy() if with_gaps else np.corrcoef(X, rowvar=False)
    if np.any(np.abs(alike[np.tril_indices(p, -1)]) > 1 - 1e-12) or (not with_gaps and np.linalg.matrix_rank(alike) < p):
        spare = None if with_gaps else made_of_the_rest(X)
        raise the_repeat(ctx, names[spare], f"other {word}s") if spare is not None else Problem(f"Some {word}s repeat one another exactly, so a model cannot tell them apart. Take one out.")
    points = [len(np.unique(x[~np.isnan(x)])) for x in X.T]
    return Gathered(df, X, n, asked, partly, with_gaps, points)


def fit_tables(ctx, res: Result, r, fits: dict, got: Gathered, stepped: bool = False, one: str = "item") -> str:
    """The test of a model and its measures of fit, and how well that is in a word."""
    chi = r.test if r.df else 0.0
    n, partly, with_gaps, missing = got.n, got.partly, got.with_gaps, got.asked - got.n
    left_out = ""
    if missing:
        left_out = f"{missing:,} {'case was' if missing == 1 else 'cases were'} left out for lack of " + ("any answer." if with_gaps else f"an answer to every {one}.")
        if not with_gaps and partly:
            left_out += f" To count the {'one' if partly == 1 else f'{partly:,}'} that answered some, change “Cases that skipped some of the {one}s”."
    how = "Weighted least squares on the correlations underneath the answers (WLSMV)" if stepped else "Robust maximum likelihood (MLR)" if r.robust else "Maximum likelihood"
    res.table("Test of the model", [col("chi", "Chi-square"), col("df", "df", "int"), col("p", "p", "p")] + ([col("scale", "Scaling correction")] if r.robust and not stepped else []) + [col("n", "N", "int")],
              [{"chi": chi, "df": r.df, "p": r.p, "scale": r.scale, "n": n}],
              [how + (f", weighted by {ctx.weight}." if ctx.weighted else "."), "The test asks whether the model fits exactly. With many cases it is significant for small faults too, so read it with the measures of fit." if r.df else f"The model uses up everything the {one}s can tell it (df = 0), so its fit cannot be tested.",
               f"{partly:,} {'case' if partly == 1 else 'cases'} skipped some of the {one}s and {'counts' if partly == 1 else 'count'} for what {'it' if partly == 1 else 'they'} did answer ({'each pair of items uses the cases that answered both, which is fair only if skipping had nothing to do with the answers' if stepped else 'full information maximum likelihood'})." if with_gaps else "",
               "Each item is read as cuts of something smooth underneath that follows a bell curve. The correlations are between those (polychoric), and the test is scaled and shifted to behave as chi-square does." if stepped else "", left_out])
    word = fit_word(fits)
    if r.df:
        measures = [{"name": "Comparative fit index (CFI)", "value": fits["cfi"], "good": "0.95 or more"}, {"name": "Tucker-Lewis index (TLI)", "value": fits["tli"], "good": "0.95 or more"},
                    {"name": "Error of approximation (RMSEA)", "value": fits["rmsea"], "lo": fits["lo"], "hi": fits["hi"], "good": "0.06 or less"},
                    {"name": "Standardised residual (SRMR)", "value": fits["srmr"], "good": "0.08 or less"}]
        if "aic" in fits and not ctx.weighted:
            measures += [{"name": "AIC", "value": fits["aic"], "good": "Lower than another model's"}, {"name": "BIC", "value": fits["bic"], "good": "Lower than another model's"}]
        res.table("Measures of fit", [col("name", "", "text"), col("value", "Value"), col("lo", "90% CI from"), col("hi", "to"), col("good", "Usually wanted", "text")], measures,
                  [f"Chance of an RMSEA this high if it were really 0.05 or less: {fmt_p(fits['close'])}.", "CFI, TLI and RMSEA compare the correlations underneath with the model's as maximum likelihood would (Savalei 2021), so that the usual limits apply. The figures other programs take from the test itself tend to look better." if stepped else "CFI, TLI and RMSEA are worked out as if nobody had skipped anything, with Zhang and Savalei's correction, since gaps in the answers make a poor fit look better." if with_gaps else "CFI, TLI and RMSEA are the robust versions." if r.robust else "", "The usual limits are rules of thumb, not tests. A CFI or TLI of 0.90, an RMSEA of 0.08 and an SRMR of 0.10 are often accepted."])
    return word


@procedure(
    "cfa", "scale", "Confirmatory factor analysis", "Do the questions measure the things they were written to measure?",
    slots=[Slot("items", "Items", measures=("scale", "ordinal"), two=True, min=3, max=MOST_ITEMS, hint="Every question in the model. Say which factor each belongs to under Options."),
           Slot("group", "Groups to compare", measures=("nominal", "ordinal"), types=("number", "text"), min=0, hint="Tests whether the questions work in the same way for each group (measurement invariance), as they must before the groups' scores are compared.")],
    options=[Opt("factors", "Which items measure which factor", "groups", None, hint="A factor is what a set of items was written to measure, such as trust. Each is put on the scale of the first item that is its alone.", of="items"),
             Opt("method", "How to read the answers", "select", "robust", (("robust", "As numbers, robust to answers that do not follow a bell curve (MLR)"), ("ml", "As numbers that follow a bell curve (ML)"), ("steps", "As ordered steps, for ratings with two to four points (WLSMV)")),
                 hint="Robust numbers suit ratings with five or more points. With a survey weight on, numbers are always robust."),
             Opt("gaps", "Cases that skipped some of the items", "select", "out", (("out", "Leave them out"), ("use", "Count them for what they did answer")), hint="Counting them uses every answer (full information maximum likelihood). It assumes nobody skipped an item because of what they would have answered, beyond what their other answers show. Leaving cases out assumes more."),
             Opt("related", "Factors may be related to one another", "check", True),
             Opt("errors", "Pairs of items whose errors may be related", "text", "", hint="Such as q1 with q2, q4 with q5. For items that share something besides the factor, such as their wording."),
             Opt("chart", "Diagram of the model", "check", True), Opt("changes", "What would improve the fit most", "check", True),
             Opt("residuals", "Heat map of the correlations the model misses", "check", False), Opt("save", "Save factor scores as new variables", "check", False)],
    about="Tests a structure you already have in mind: which questions go with which underlying factor. Shows how well it fits, how strongly each question reflects its factor, and how reliable each factor is. To find a structure instead, use factor analysis.",
)
def cfa(ctx, slots, o):
    names = slots["items"]
    by = (slots.get("group") or [None])[0]
    if by in names:
        raise Problem(f"{by} is one of the items, so it cannot be the groups as well.")
    given = o["factors"] or [{"name": "Factor 1", "items": names}]
    heads = [g["name"] or f"Factor {j + 1}" for j, g in enumerate(given)]
    if len({h.lower() for h in heads}) < len(heads):
        raise Problem("Two factors have the same name. Give each its own.")
    for h, g in zip(heads, given):
        if len(g["items"]) < 2:
            raise Problem(f"{h} needs at least two items, and three to stand on its own.")
    used = {x for g in given for x in g["items"]}
    loose = [x for x in names if x not in used]
    if loose:
        raise Problem(f"{', '.join(loose[:5])}{' and others' if len(loose) > 5 else ''} {'is' if len(loose) == 1 else 'are'} in no factor. Tick a factor for {'it' if len(loose) == 1 else 'each'}, or take {'it' if len(loose) == 1 else 'them'} out.")
    # A factor is scaled by its first item, so begin with those it does not share: a small cross-loading would make a poor scale.
    shared = {x for x in names if sum(x in g["items"] for g in given) > 1}
    shape = Shape(len(names), [[names.index(x) for x in sorted(g["items"], key=lambda x: x in shared)] for g in given], pairs_named(o["errors"], names), bool(o["related"]))
    p, m = shape.p, shape.m
    count = sum(len(x) for x in shape.loads) + p + len(shape.pairs) + len(shape.links())
    df_ = p * (p + 1) // 2 - count
    if df_ < 0:
        raise Problem(f"This model has more to work out ({count}) than the items' variances and covariances can tell it ({p * (p + 1) // 2}). Give each factor at least three items, or take out cross-loadings or pairs of errors.")
    res = Result("Confirmatory factor analysis")
    stepped = o["method"] == "steps"
    if stepped and by:
        raise Problem("Groups can only be compared when the answers are read as numbers. Take out the groups, or change “How to read the answers”.")
    if stepped and p > MOST_WITH_GAPS:
        raise Problem(f"Answers can be read as ordered steps for up to {MOST_WITH_GAPS} items, and this model has {p}. Read them as numbers, or take out some items.")
    if by and p > MOST_WITH_GAPS:
        raise Problem(f"Groups can be compared on up to {MOST_WITH_GAPS} items, and this model has {p}. Take out the groups, or some items.")
    got = gather(ctx, names, by, o["gaps"] == "use")
    df, X, n, points, with_gaps, partly = got.df, got.X, got.n, got.points, got.with_gaps, got.partly
    if stepped and max(points) > MOST_STEPS:
        raise Problem(f"{names[int(np.argmax(points))]} has {max(points):,} different answers, too many to read as ordered steps: the most is {MOST_STEPS}. Read the answers as numbers, or take it out.")
    w = ctx.w(df) if ctx.weighted else None
    if stepped:
        r = analyse_steps(X, shape, w)
        i, k = np.unravel_index(int(np.argmax(np.abs(np.tril(r.C, -1)))), r.C.shape)
        if abs(r.C[i, k]) > ordered.HIGHEST - 1e-6:
            raise Problem(f"Once read as ordered steps, {names[k]} and {names[i]} go together perfectly, so a model cannot tell them apart. Take one out.")
    else:
        r = (analyse_gaps if with_gaps else analyse)(X, shape, o["method"] == "robust", w)
    f, fits = r.model, r.measures()
    se = np.sqrt(np.clip(np.diag(r.cov), 0, None))
    std = standardised(f)
    label = [ctx.short(x, 50) for x in names]

    def spreads(name):
        value, d = std[name]
        s = math.sqrt(max(float(d @ r.cov @ d), 0.0))
        z = value / s if s > 0 else float("nan")
        return {"std": value, "std_se": s, "lo": value - 1.959963984540054 * s, "hi": value + 1.959963984540054 * s, "p": float(2 * stats.norm.sf(abs(z)))}

    # -- the fit
    chi = r.test if r.df else 0.0
    word = fit_tables(ctx, res, r, fits, got, stepped=stepped)

    # -- the loadings
    rows, weak = [], []
    for j, items in enumerate(shape.loads):
        for k, i in enumerate(items):
            name = ("load", i, j)
            if abs(std[name][0]) < 0.4:
                weak.append(label[i] + (f" (on {heads[j]})" if names[i] in shared else ""))
            row = {"factor": heads[j] if k == 0 else "", "item": label[i], "b": f.L[i, j], **spreads(name), "r2": 1 - f.E[i, i] / f.S[i, i]}
            if name in f.at:
                row["se"] = se[f.at[name]]
            rows.append(row)
    res.table("Loadings", [col("factor", "Factor", "text"), col("item", "Item", "text"), col("b", "B"), col("se", "Std. error"), col("std", "Standardised", "num3"), col("lo", "95% CI from"), col("hi", "to"), col("p", "p", "p"), col("r2", "R²", "num3")], rows,
              ["Each factor is measured in the units of its first item, whose B is set to 1. p tests the standardised loading.", "R² is the share of an item's variance its factor explains. A standardised loading of 0.7 explains about half; below about 0.4 the item says little of its factor."])

    # -- each factor, and how they go together
    link = np.eye(m)
    for j, k in shape.links():
        link[j, k] = link[k, j] = std[("factor", j, k)][0]
    frows = []
    for j, items in enumerate(shape.loads):
        sums = np.zeros(p)
        sums[items] = 1.0
        shared = float((sums @ f.L[:, j]) ** 2 * f.P[j, j])
        omega = shared / float(sums @ f.S @ sums)
        ave = float(np.mean([std[("load", i, j)][0] ** 2 for i in items]))
        near = max((link[j, k] ** 2 for k in range(m) if k != j), default=None)
        row = {"factor": heads[j], "k": len(items), "var": f.P[j, j], "se": se[f.at[("factor", j, j)]], "omega": omega, "ave": ave, "near": near}
        frows.append(row)
    res.table("The factors", [col("factor", "", "text"), col("k", "Items", "int"), col("var", "Variance"), col("se", "Std. error"), col("omega", "Reliability (omega)"), col("ave", "Average variance extracted")] + ([col("near", "Largest squared correlation with another")] if m > 1 and shape.free else []), frows,
              ["Omega is the reliability of the items added up; 0.7 or more is usually wanted." + (" Here it is for what lies underneath the answers. The answers themselves, added up, are less reliable." if stepped else ""), "Average variance extracted is the mean of the squared standardised loadings; 0.5 or more is usually wanted" + (", and more than the squared correlation with any other factor." if m > 1 and shape.free else ".")])
    if shape.links():
        res.table("Correlations between factors", [col("a", "", "text"), col("b", "", "text"), col("std", "Correlation"), col("lo", "95% CI from"), col("hi", "to"), col("p", "p", "p")],
                  [{"a": heads[j], "b": heads[k], **spreads(("factor", j, k))} for j, k in shape.links()])
    if shape.pairs:
        res.table("Correlations between errors", [col("a", "", "text"), col("b", "", "text"), col("std", "Correlation"), col("lo", "95% CI from"), col("hi", "to"), col("p", "p", "p")],
                  [{"a": label[i], "b": label[k], **spreads(("error", i, k))} for i, k in shape.pairs])

    if stepped:
        most = max(len(x) for x in r.steps.cuts)
        res.table("Thresholds", [col("item", "Item", "text")] + [col(f"t{k}", str(k + 1)) for k in range(most)], [{"item": label[i], **{f"t{k}": x for k, x in enumerate(cuts)}} for i, cuts in enumerate(r.steps.cuts)],
                  ["Where what lies underneath is cut into one answer and the next, in standard deviations from its mean."])
        if r.steps.empty:
            pairs = p * (p - 1) // 2
            res.notice(f"{r.steps.empty:,} of the {pairs:,} pairs of items have a combination of answers that nobody gave, so their correlations are rougher than their errors suggest. Merging rare answers helps.")
        if np.linalg.eigvalsh(r.C)[0] < 1e-8:
            res.notice("The correlations underneath cannot all hold at once, as can happen with few cases or many gaps. CFI, TLI and RMSEA are then taken from the test itself, and look better than the usual limits expect.", "warn")
    elif min(points) <= FEW_STEPS:
        few = [label[i] for i in range(p) if points[i] <= FEW_STEPS]
        res.notice(f"{', '.join(few[:4])}{' and others' if len(few) > 4 else ''} {'has' if len(few) == 1 else 'have'} only {'two' if max(points[i] for i in range(p) if points[i] <= FEW_STEPS) == 2 else 'a few'} different answers. Read as numbers, such items look more weakly related than they are. Choose “As ordered steps” under “How to read the answers”.")
    alike_in = _across(ctx, res, df, names, by, shape, heads, o["method"] == "robust") if by else None

    better = improvements(r) if o["changes"] and r.df else []

    def said(x):
        a, b = (label[x["i"]], heads[x["j"]]) if x["kind"] == "load" else (label[x["i"]], label[x["j"]]) if x["kind"] == "error" else (heads[x["i"]], heads[x["j"]])
        return f"{a} also measures {b}" if x["kind"] == "load" else f"The errors of {a} and {b} are related" if x["kind"] == "error" else f"{a} and {b} are related"

    if better:
        top = [x for x in better[:10] if x["mi"] >= 3.84]
        if top:
            res.table("What would improve the fit most", [col("change", "If the model allowed that", "text"), col("mi", "Chi-square would fall by about", "num1"), col("std", "Expected value, standardised")], [{"change": said(x), "mi": x["mi"], "std": x["std"]} for x in top],
                      ["One change at a time, largest first; a fall of 3.84 is significant at 5%.", "Change a model only where you can say why. One tuned to these answers may not hold for others, so test it on new data."])

    # -- in words
    strong = max(rows, key=lambda x: abs(x["std"]))
    what = f"{m} factors" if m > 1 else "one factor"
    end = f"χ²({r.df}) = {fmt_num(chi)}, {fmt_p(r.p)}; CFI = {fmt_num(fits['cfi'], 3)}, RMSEA = {fmt_num(fits['rmsea'], 3)}, SRMR = {fmt_num(fits['srmr'], 3)}" if r.df else ""
    res.sentence((f"The model with {what} fitted the answers {word} ({end}). " if r.df else f"The model with {what} has as many parts as the items can tell it, so its fit cannot be tested. ")
                 + f"The standardised loadings ran from {fmt_num(min(x['std'] for x in rows))} to {fmt_num(max(x['std'] for x in rows))}" + (f", and {strong['item']} reflected its factor most strongly." if abs(strong["std"]) < 1 else ".")
                 + (" " + alike_in[0] if alike_in else ""))
    idea = f"that these {p} items measure {m} things" if m > 1 else f"that these {p} items measure one thing"
    good = sum(abs(x["std"]) >= 0.4 for x in rows)
    if r.df:
        res.plain({"well": f"The answers fit the idea {idea}.", "acceptably": f"The answers fit the idea {idea} fairly well, though not closely.", "poorly": f"The answers do not fit the idea {idea}."}[word]
                  + ("" if word == "poorly" else f" {'Every item goes' if good == len(rows) else f'{good} of the {len(rows)} links between an item and its factor are'} {'clearly with its factor' if good == len(rows) else 'clear'}."))
    else:
        res.plain(f"There are too few items to test the idea {idea}. The figures below show how strongly each item goes with {'its factor' if m > 1 else 'the rest'}.")
    if alike_in:
        res.plain(alike_in[1])
    if word == "poorly":
        res.notice("The model fits poorly, so do not rest much on its loadings or reliabilities. " + (f"The largest single fault: {said(better[0])[0].lower() + said(better[0])[1:] if better[0]['kind'] == 'error' else said(better[0])}." if better else "Look again at which items belong together."), "warn")
    wrong = [label[i] for i in range(p) if f.E[i, i] < 0]
    if wrong:
        res.notice(f"The error variance of {', '.join(wrong)} came out below nought, which cannot be. The sample is small for this model, or the model is wrong: too few items for a factor, or a cross-loading that is not there.", "warn")
    if m > 1 and np.linalg.eigvalsh(link)[0] < 1e-8 or np.any(np.diag(f.P) <= 0):
        res.notice("The factors' correlations came out beyond what is possible (a correlation above 1, or a set that cannot hold together). Two of the factors may really be one.", "warn")
    elif m > 1 and shape.free:
        j, k = max(shape.links(), key=lambda x: abs(link[x]))
        if abs(link[j, k]) > 0.85:
            res.notice(f"{heads[j]} and {heads[k]} are correlated {fmt_num(link[j, k])}, so high that these items may be measuring one thing. Compare the fit of a model that joins them.", "warn")
    if weak:
        res.notice(f"{'; '.join(weak[:4])}{' and others' if len(weak) > 4 else ''} {'has' if len(weak) == 1 else 'have'} a standardised loading below 0.4, so {'it says' if len(weak) == 1 else 'they say'} little about {'its' if len(weak) == 1 else 'their'} factor.")
    if n < 10 * count:
        res.notice(f"{n:,} cases is few for a model with {count} things to work out: at least 10 for each is a common guide. Treat the figures as rough.", "warn")

    if o["chart"] and p <= 40:
        key = lambda i, j: ("load", i, j)
        res.chart(told({"kind": "factors", "title": "Standardised loadings", "decimals": 2,
                        "items": [ctx.short(x, 34) for x in names],
                        "factors": [{"name": heads[j], "loads": [{"item": i, "std": std[key(i, j)][0], "p": spreads(key(i, j))["p"]} for i in items]} for j, items in enumerate(shape.loads)],
                        "links": [{"a": j, "b": k, "r": link[j, k], "p": spreads(("factor", j, k))["p"]} for j, k in shape.links()]},
                       f"The model with {what} fitted the answers {word}" if r.df else f"Loadings on {what}",
                       "A diagram of the model: each factor with a line to each of its items, thicker the more strongly the item reflects it, labelled with the standardised loading"
                       + (", and curves between the factors labelled with their correlations. " if shape.links() else ". ")
                       + " ".join(f"{heads[j]}: {', '.join(f'{ctx.short(names[i], 30)} {fmt_num(std[key(i, j)][0])}' for i in items[:8])}{' and others' if len(items) > 8 else ''}." for j, items in enumerate(shape.loads)), n=n))
    if o["residuals"] and p <= 40:
        sd = np.sqrt(np.diag(r.C))
        off = (r.C - f.S) / np.outer(sd, sd)
        a, b = max(((i, k) for i in range(p) for k in range(i)), key=lambda x: abs(off[x]))
        res.chart(told(heat_chart("Correlations the model misses", [ctx.short(x, 24) for x in names], [ctx.short(x, 24) for x in names], off.tolist()),
                       f"The model missed {ctx.short(names[a], 30)} and {ctx.short(names[b], 30)} by most ({fmt_num(off[a, b])})",
                       f"A grid of each pair of the {p} items: the correlation in the answers less the one the model gives. Beyond about 0.1 either way, the model misses something about the pair.", n=n))
    if o["save"]:
        if stepped:
            codes = [np.where(np.isnan(x), -1, np.searchsorted(kinds, np.nan_to_num(x, nan=kinds[0]))).astype(int) for x, kinds in zip(X.T, r.steps.values)]
            s = ordered.likeliest(codes, r.steps.cuts, f.L, f.P)
        elif with_gaps:                         # the likeliest scores, given what each case did answer
            s = gaps.Answers(X).filled(r.mean, f.S) @ f.L @ f.P
        else:
            plain = np.asarray(ctx.w(df)) if ctx.weighted else np.ones(n)
            s = factor_scores(f, X - plain @ X / plain.sum())
        if s is None:
            res.notice("The factor scores were not saved, because this model does not settle them: it leaves an item little or no error of its own.", "warn")
        else:
            res.save = [{"name": heads[j], "label": f"{heads[j]} (factor score)", "measure": "scale", "values": pd.Series(s[:, j], index=df.index)} for j in range(m)]
    else:
        res.then("Save factor scores as new variables", options={"save": True})
    if stepped:
        res.code = ctx.code_intro(names) + _in_r(names, shape, ', ordered = TRUE' + (', missing = "pairwise"' if with_gaps else "") + _more(shape, ctx.weight if ctx.weighted else None))
        return res
    res.code = ctx.code_intro(names) + (_sketch_gaps if with_gaps else _sketch)(names, shape, ctx.weight if ctx.weighted else None)
    if alike_in:
        res.code += _sketch_across(names, shape, by, r.robust, with_gaps, ctx.weight if ctx.weighted else None)
    return res


def _across(ctx, res: Result, df: pd.DataFrame, names: list[str], by: str, shape: Shape, heads: list[str], robust: bool) -> tuple[str, str] | None:
    """Whether the model holds in the same way for each group: its shape,
    then the loadings, then the items' starting points as well. Adds the
    tables, and returns the finding in the usual form and in plain words."""
    p, m, what = shape.p, shape.m, ctx.short(by, 40)
    here = df[df[by].notna()]
    levels = ctx.levels(by, here[by])
    if len(levels) > MOST_GROUPS:
        raise Problem(f"{by} has {len(levels)} groups, and up to {MOST_GROUPS} can be compared. Merge some of them first.")
    kept, left = [], []
    for v, text in zip(levels, ctx.level_labels(by, levels)):
        X = here.loc[here[by] == v, names].to_numpy(dtype="float64")
        have = (~np.isnan(X)).astype(float)
        spread = [np.ptp(x[~np.isnan(x)]) if (~np.isnan(x)).any() else 0.0 for x in X.T]
        able = len(X) > 2 * p and (have.T @ have).min() >= max(FEWEST_TOGETHER, p + 1) and min(spread) > 0
        if able:                                # no two items the same as each other here, whatever they are elsewhere
            able = float(np.nanmax(np.abs(np.tril(pd.DataFrame(X).corr().to_numpy(), -1)))) < 1 - 1e-12 and (np.isnan(X).any() or np.linalg.matrix_rank(np.corrcoef(X, rowvar=False)) == p)
        (kept if able else left).append((v, text, len(X)))
    if len(kept) < 2:
        res.notice(f"The groups of {what} were not compared: fewer than two have enough cases for {p} items, with answers that vary and no two items alike.", "warn")
        return None
    here = here[here[by].isin([v for v, _, _ in kept])]
    of = here[by].map({v: g for g, (v, _, _) in enumerate(kept)}).to_numpy(dtype=int)
    groups, G = [text for _, text, _ in kept], len(kept)
    try:
        cases = Cases(here[names].to_numpy(dtype="float64"), shape, robust, ctx.w(here) if ctx.weighted else None, of)
        fits = [cases.fit(level) for level in LEVELS]
        alone = [standardised(f) for f in fits[0].joint.models]
    except (Problem, np.linalg.LinAlgError):    # the model for everyone together still stands
        res.notice(f"The groups of {what} could not be compared: the model did not settle on a possible answer in every one of them. The figures here are for everyone together. Fewer or larger groups, or a simpler model, may work.", "warn")
        return None
    steps = [(a, b, *stricter(a, b)) for a, b in zip(fits, fits[1:])]
    said = ["The same items on the same factors", "And the same loadings", "And the same starting points (intercepts)"]
    res.table(f"Does the model hold in the same way for each group of {what}?",
              [col("held", "What every group shares", "text"), col("chi", "Chi-square"), col("df", "df", "int"), col("cfi", "CFI"), col("rmsea", "RMSEA"), col("srmr", "SRMR")],
              [{"held": x, "chi": f.chi / f.scale, "df": f.df, **{k: f.measures.get(k) for k in ("cfi", "rmsea", "srmr")}} for x, f in zip(said, fits)],
              ["Groups: " + ", ".join(f"{text} ({n:,})" for _, text, n in kept) + ".",
               f"Left out, with too few cases, answers that do not vary, or items that repeat one another: {', '.join(f'{text} ({n:,})' for _, text, n in left)}." if left else "",
               "SRMR here counts the items' means as well, so it is not quite the one above."])
    rows, held, why = [], [], []
    for x, (a, b, chi, d, pv) in zip(said[1:], steps):
        fall, rise = a.measures["cfi"] - b.measures["cfi"], b.measures["rmsea"] - a.measures["rmsea"] if a.df else 0.0
        over = ([f"CFI fell by {fmt_num(fall, 3)}"] if fall > CFI_FALL else []) + ([f"RMSEA rose by {fmt_num(rise, 3)}"] if rise > RMSEA_RISE else [])
        held.append(not over)
        why.append(" and ".join(over))
        rows.append({"held": (x[4].upper() + x[5:]).removesuffix(" (intercepts)"), "chi": chi, "df": d, "p": pv, "cfi": round(-fall, 6) + 0.0, "rmsea": round(rise, 6) + 0.0 if a.df else None,
                     "ok": "No" if not held[-1] else "Yes" if all(held) else "Not reached"})
    res.table("What each step costs", [col("held", "Now shared as well", "text"), col("chi", "Chi-square rose by"), col("df", "df", "int"), col("p", "p", "p"), col("cfi", "CFI changed by"), col("rmsea", "RMSEA changed by"), col("ok", "Holds", "text")], rows,
              [f"A step holds if CFI falls by no more than {CFI_FALL:.2f} and RMSEA rises by no more than {RMSEA_RISE:.3f} (Cheung and Rensvold 2002; Chen 2007). With many cases the chi-square finds differences too small to matter.",
               "The rise in chi-square is Satorra and Bentler's scaled difference. It is not one of the figures above less another, as each of those has a correction of its own." if cases.robust else "",
               "The scaled difference cannot be worked out for a step with no figure: its correction came out below nought." if any(x["p"] is None for x in rows) else ""])
    std = []
    for x in alone:                             # a factor whose first item hardly goes with it can come out upside down
        way = [1 if sum(x[("load", i, j)][0] for i in items) >= 0 else -1 for j, items in enumerate(shape.loads)]
        std.append({k: v[0] * way[k[2]] for k, v in x.items() if k[0] == "load"})
    if G <= 8:
        res.table("Standardised loadings in each group", [col("factor", "Factor", "text"), col("item", "Item", "text")] + [col(f"g{g}", text) for g, text in enumerate(groups)],
                  [{"factor": heads[j] if k == 0 else "", "item": ctx.short(names[i], 50), **{f"g{g}": x[("load", i, j)] for g, x in enumerate(std)}} for j, items in enumerate(shape.loads) for k, i in enumerate(items)],
                  ["From the model with nothing shared but which items go with which factor."])
    word = fit_word(fits[0].measures)
    fails = next((k for k, x in enumerate(held) if not x), None)
    culprit = ""
    if fails is not None and word != "poorly":
        asks = apart(fits[fails + 1])
        name = lambda x: ctx.short(names[x["i"]], 50) + (f" (on {heads[x['j']]})" if x["j"] is not None and sum(x["i"] in items for items in shape.loads) > 1 else "")
        thing = "loading" if fails == 0 else "starting point"
        res.table(f"Whose {thing} differs most between the groups", [col("item", "Item", "text"), col("chi", "Chi-square would fall by about", "num1"), col("df", "df", "int"), col("p", "p", "p")], [{"item": name(x), **{k: x[k] for k in ("chi", "df", "p")}} for x in asks[:10]],
                  [f"If that item's {thing} alone could differ between the groups. One item at a time, largest first."])
        culprit = f" {name(asks[0])} differed most."
    if fails is None and word != "poorly":
        last = fits[2]
        joint, se = last.joint, np.sqrt(np.clip(np.diag(last.cov), 0, None))
        sizes = np.array([a.size for a in cases.answers]) / cases.n
        rows = []
        for j in range(m):
            sd = math.sqrt(max(sum(s * f.P[j, j] for s, f in zip(sizes, joint.models)), 1e-300))
            for g in range(1, G):
                d, e = joint.middles[g][j], se[joint.where[(g, "middle", j)]]
                rows.append({"factor": heads[j] if g == 1 else "", "group": f"{groups[g]} less {groups[0]}", "d": d, "se": e, "lo": d - 1.959963984540054 * e, "hi": d + 1.959963984540054 * e, "p": float(2 * stats.norm.sf(abs(d / e))), "sds": d / sd})
        res.table("How far apart the groups are on each factor", [col("factor", "Factor", "text"), col("group", "", "text"), col("d", "Difference"), col("se", "Std. error"), col("lo", "95% CI from"), col("hi", "to"), col("p", "p", "p"), col("sds", "In standard deviations")], rows,
                  ["From the model with the same loadings and starting points, in the units of each factor's first item. The last column divides by the factor's standard deviation within the groups."])
    if min(n for _, _, n in kept) < 100:
        res.notice(f"The smallest group of {what} has {min(n for _, _, n in kept):,} cases. With fewer than about 100 in each, a comparison can miss real differences between groups.")
    all_ = "both groups" if G == 2 else f"all {G} groups"
    if word == "poorly":
        return (f"Fitted to {all_} of {what} at once, the model did not suit them even with nothing else shared (CFI = {fmt_num(fits[0].measures['cfi'], 3)}, RMSEA = {fmt_num(fits[0].measures['rmsea'], 3)}), so whether it holds in the same way for each says little.",
                f"The idea does not fit the groups of {what} taken one by one, so their scores should not be compared.")
    if fails == 0:
        return (f"The loadings could not be held the same in {all_} of {what} ({why[0]}).{culprit}",
                f"The questions do not work in the same way for each group of {what}, so their scores do not mean the same thing. Do not compare them.")
    if fails == 1:
        return (f"The loadings could be held the same in {all_} of {what}, but not the starting points ({why[1]}).{culprit}",
                f"The questions go together in the same way for each group of {what}, but some groups give higher answers to some questions whatever their {'factor' if m == 1 else 'factors'}. Compare how scores relate to other things, not their averages.")
    return (f"The loadings and the starting points could be held the same in {all_} of {what}, so the groups' scores can be compared.",
            f"The questions work in the same way for each group of {what}, so their average scores can be compared.")


def _more(shape: Shape, weight: str | None) -> str:
    return (f", sampling.weights = {json.dumps(weight)}" if weight else "") + ("" if shape.free else ", orthogonal = TRUE")


def _model_in_r(names: list[str], shape: Shape) -> list[str]:
    lines = [f"F{j + 1} =~ {' + '.join(names[i] for i in items)}" for j, items in enumerate(shape.loads)]
    return ["# model <- '", *[f"#   {x}" for x in [*lines, *(f"{names[i]} ~~ {names[k]}" for i, k in shape.pairs)]], "# '"]


def _in_r(names: list[str], shape: Shape, more: str) -> str:
    """How to repeat an analysis that is more than a page of SciPy."""
    return "\n".join(["", "# The analysis, in R with lavaan (d: the same cases):", *_model_in_r(names, shape), f"# fit <- cfa(model, d{more})", "# summary(fit, fit.measures = TRUE, standardized = TRUE)"]) + "\n"


def _sketch_across(names: list[str], shape: Shape, by: str, robust: bool, with_gaps: bool, weight: str | None) -> str:
    """The comparison of groups, in the same way."""
    more = (', estimator = "MLR"' if robust else "") + (', missing = "fiml"' if with_gaps else "") + _more(shape, weight)
    text = ["", "# The comparison of the groups, in R with lavaan (d: the same cases):", *_model_in_r(names, shape)]
    for name, equal in (("form", ""), ("loadings", ', group.equal = "loadings"'), ("starts", ', group.equal = c("loadings", "intercepts")')):
        text.append(f"# {name} <- cfa(model, d, group = {json.dumps(by)}{equal}{more})")
    return "\n".join([*text, "# lavTestLRT(form, loadings, starts)"]) + "\n"


def _implied(shape: Shape) -> str:
    """The part of the code that builds a model's covariances."""
    return f'''factors = {shape.loads!r}             # each factor's items, by position
errors = {shape.pairs!r}              # items whose errors may covary
links = {shape.links()!r}             # factors that may correlate
loads = [(i, j) for j, items in enumerate(factors) for i in items]


def implied(x):
    L, P, E = np.zeros((p, len(factors))), np.eye(len(factors)), np.diag(x[len(loads):len(loads) + p])
    for (i, j), v in zip(loads, x):
        L[i, j] = v
    rest = x[len(loads) + p:]
    for M, pairs, values in ((E, errors, rest), (P, links, rest[len(errors):])):
        for (i, j), v in zip(pairs, values):
            M[i, j] = M[j, i] = v
    return L @ P @ L.T + E'''


def _sketch(names: list[str], shape: Shape, weight: str | None) -> str:
    """The method in a page of SciPy: the same estimates, by a general
    optimiser."""
    return f'''from scipy.optimize import minimize

d = df[{names!r}].dropna()
n, p = d.shape
S = np.cov(d.to_numpy().T, bias=True{", aweights=w[d.index]" if weight else ""})
sd = np.sqrt(np.diag(S))
R = S / np.outer(sd, sd)
{_implied(shape)}

def misfit(x):
    M = implied(x)
    sign, logdet = np.linalg.slogdet(M)
    return logdet + np.trace(np.linalg.solve(M, R)) - np.linalg.slogdet(R)[1] - p if sign > 0 else 1e6


# From several beginnings, as there can be more than one place where no small step helps.
begin = np.random.default_rng(1)
starts = [np.r_[begin.uniform(0.1, 0.9, len(loads)), np.full(p, 0.6), np.zeros(len(errors) + len(links))] for _ in range(8)]
fit = min((minimize(misfit, x, method="BFGS") for x in starts), key=lambda f: f.fun)
print("chi-square", n * fit.fun, "df", p * (p + 1) // 2 - len(fit.x))       # before the robust correction
for (i, j), v in zip(loads, fit.x):
    print("factor", j + 1, d.columns[i], round(v, 3))      # standardised loadings
'''


def _sketch_gaps(names: list[str], shape: Shape, weight: str | None) -> str:
    """As _sketch, with each case counting for the items it answered."""
    return f'''from scipy.optimize import minimize

d = df[{names!r}].dropna(how="all")
n, p = d.shape
X = ((d - d.mean()) / d.std()).to_numpy()
weight = {"(w[d.index] * n / w[d.index].sum()).to_numpy()" if weight else "np.ones(n)"}
{_implied(shape)}


# The cases a pattern of answers at a time: how many, their means and their covariances.
seen = ~np.isnan(X)
patterns = []
for have in np.unique(seen, axis=0):
    rows = (seen == have).all(axis=1)
    x, v = X[rows][:, have], weight[rows]
    mean = v @ x / v.sum()
    patterns.append((have, v.sum(), mean, ((x - mean) * v[:, None]).T @ (x - mean) / v.sum()))


def misfit(x):
    """-2 times the log-likelihood of the answers there are, but for a constant."""
    means, M, total = x[:p], implied(x[p:]), 0.0
    if np.linalg.eigvalsh(M)[0] <= 0:
        return 1e9
    for have, count, mean, cov in patterns:
        part, off = M[np.ix_(have, have)], mean - means[have]
        total += count * (np.linalg.slogdet(part)[1] + np.trace(np.linalg.solve(part, cov + np.outer(off, off))))
    return total


# From several beginnings, as there can be more than one place where no small step helps.
begin = np.random.default_rng(1)
starts = [np.r_[np.zeros(p), begin.uniform(0.1, 0.9, len(loads)), np.full(p, 0.6), np.zeros(len(errors) + len(links))] for _ in range(4)]
fit = min((minimize(misfit, x, method="BFGS") for x in starts), key=lambda f: f.fun)
x = fit.x[p:]
sd = np.sqrt(np.diag(implied(x)))
for (i, j), v in zip(loads, x):
    print("factor", j + 1, d.columns[i], round(v / sd[i], 3))      # standardised loadings
'''
