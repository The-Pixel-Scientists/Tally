"""The latent class analysis dialog and its words. The sums are in
classes.py."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
from scipy import stats

from .. import classes
from ..datasets import Problem
from ..results import Result, col, fmt_n, fmt_num, fmt_p, heat_chart, line_chart, told
from . import Opt, Slot, procedure
from .describe import weights_note

MOST_CLASSES, MOST_QUESTIONS, MOST_ANSWERS = 10, 60, 20
FEWEST = 30                     # cases
SMALL = 0.05                    # a class with a smaller share than this is one to doubt
MOST_ROWS = 40                  # answers a heat map has room for
UNEXPLAINED = 4.0               # a pair of questions left with more than this still goes together inside a class (3.84 is the .05 point on one degree of freedom)


@procedure(
    "latent_class", "classify", "Latent class analysis", "Do the cases fall into a few kinds, by how they answered a set of questions?",
    slots=[Slot("vars", "Questions", measures=("nominal", "ordinal"), types=("number", "text"), min=3, max=MOST_QUESTIONS, hint="Questions with a few answers each, such as yes or no")],
    options=[Opt("how", "Number of classes", "select", "best", (("best", "Choose for me (the lowest BIC)"), ("fixed", "This many"))),
             Opt("k", "How many", "number", 3, min=1, max=MOST_CLASSES, show_if={"option": "how", "equals": "fixed"}),
             Opt("most", "Try up to", "number", 6, min=1, max=MOST_CLASSES, hint="The table of fit compares every number of classes from one to this."),
             Opt("gaps", "Cases that skipped some of the questions", "select", "use", (("use", "Count them for what they did answer"), ("out", "Leave them out")),
                 hint="Counting them assumes nobody skipped a question because of what they would have answered, beyond what their other answers show."),
             Opt("left", "Pairs of questions the classes do not explain", "check", False, hint="Inside a class the answers should have nothing to do with each other. This shows the pairs that still go together."),
             Opt("seed", "Random seed", "number", 1, min=0, max=999999),
             Opt("save", "Save each case's class, and how sure it is, as new variables", "check", False),
             Opt("chart", "Chart of the answers in each class", "check", True), Opt("curve", "Chart of the BIC for each number of classes", "check", False)],
    about="Looks for kinds of case that nobody asked about, from the pattern of their answers. It is like cluster analysis, for questions answered in categories. Each kind is described by how likely it is to give each answer.",
    margins=False,
)
def latent_class(ctx, slots, o):
    names = slots["vars"]
    res = Result("Latent class analysis")
    # -- the answers
    df = ctx.frame(names, drop=False)
    asked = len(df)
    df = df[df[names].notna().any(axis=1)] if o["gaps"] == "use" else df.dropna(subset=names)
    if len(df) < FEWEST:
        raise Problem(f"There are {len(df):,} cases {'with an answer' if o['gaps'] == 'use' else 'with an answer to every question'}, and this needs at least {FEWEST}.")
    levels, codes = [], np.empty((len(df), len(names)), dtype="int16")
    for j, name in enumerate(names):
        found = ctx.levels(name, df[name])
        if len(found) < 2:
            raise Problem(f"{ctx.short(name)} has {'no answer' if not found else 'the same answer'} for every case here, so it cannot tell kinds of case apart. Leave it out.")
        if len(found) > MOST_ANSWERS:
            raise Problem(f"{ctx.short(name)} has {len(found):,} different answers, and this takes questions with up to {MOST_ANSWERS}. Cut it into bands first (Data, Change, Cut into bands).")
        levels.append(found)
        codes[:, j] = pd.Categorical(df[name], categories=found).codes
    sizes = [len(x) for x in levels]
    n, partly = len(df), int((codes < 0).any(axis=1).sum())
    w = np.asarray(ctx.w(df), dtype="float64") if ctx.weighted else None
    a = classes.answers(codes, sizes, w)
    # -- the fits
    wanted = int(o["k"]) if o["how"] == "fixed" else 0
    tried = [k for k in range(1, max(int(o["most"]), wanted) + 1) if classes.can_be_told(sizes, k, n)]
    if not tried:
        raise Problem(f"{n:,} cases are too few for {len(names)} questions with this many answers. Use fewer questions.")
    if wanted and wanted not in tried:
        raise Problem(f"These questions cannot tell {wanted} classes apart: there would be {classes.parameters(sizes, wanted):,} figures to find, too many for the answers of {n:,} cases. Ask for fewer classes, or add questions.")
    fits = [classes.fit(a, k, int(o["seed"])) for k in tried]
    lowest = min(fits, key=lambda f: f.bic(n))
    f = next(x for x in fits if x.k == wanted) if wanted else lowest
    sure = classes.belongs(a, f)[a.row]
    put = sure.argmax(axis=1)
    heads = [f"Class {c + 1}" for c in range(f.k)]
    # -- how many classes
    rows = []
    for x in fits:
        rows.append({"k": f"{x.k}{' (shown below)' if x is f else ''}", "ll": x.loglik, "par": x.parameters, "aic": x.aic(), "bic": x.bic(n), "abic": x.adjusted_bic(n), "ent": classes.entropy(a, x), "small": 100 * float(x.share.min())})
    more = max(int(o["most"]), wanted) > len(tried)
    res.table("How many classes", [col("k", "Classes", "text"), col("bic", "BIC", "num1"), col("aic", "AIC", "num1"), col("abic", "Adjusted BIC", "num1"), col("ent", "Entropy", "num3"),
                                   col("small", "Smallest class", "pct"), col("ll", "Log-likelihood", "num2"), col("par", "Parameters", "int")], rows,
              ["A lower AIC or BIC is a better balance of fit and simplicity. Entropy runs from 0 to 1: near 1, almost every case is clearly in one class.",
               f"These questions cannot tell more than {len(tried)} class{'es' if len(tried) != 1 else ''} apart." if more else "",
               weights_note(ctx, n, w, "the classes and their percentages are weighted") + " AIC, BIC and entropy are then a guide only." if ctx.weighted else ""])
    skipped = asked - n
    if skipped:
        res.notice(f"{fmt_n(skipped)} case{'s were' if skipped != 1 else ' was'} left out for lack of {'any answer' if o['gaps'] == 'use' else 'an answer to every question'}.")
    if partly:
        res.notice(f"{fmt_n(partly)} case{'s' if partly != 1 else ''} skipped some of the questions and count{'s' if partly == 1 else ''} for what {'it' if partly == 1 else 'they'} did answer.")
    # -- the classes
    if f.k > 1:
        res.table("Class sizes", [col("cls", "", "text"), col("share", "Share of cases", "pct"), col("n", "Cases put in it", "int"), col("sure", "How sure, on average", "pct")],
                  [{"cls": h, "share": 100 * float(f.share[c]), "n": int((put == c).sum()), "sure": 100 * float(sure[put == c, c].mean()) if (put == c).any() else None} for c, h in enumerate(heads)],
                  ["The share is the model's. A case is put in the class it most likely belongs to, and how sure is the average chance that it does." + (" The number of cases put in it is unweighted." if ctx.weighted else "")])
    overall = fits[0].chance[:, 0]
    item = a.item
    said = [(j, ctx.vlabel(names[j], v)) for j, found in enumerate(levels) for v in found]
    res.table("Answers in each class", [col("q", "", "text", merge=True), col("answer", "Answer", "text"), col("all", "All cases", "pct"), *([col(f"c{c}", h, "pct") for c, h in enumerate(heads)] if f.k > 1 else [])],
              [{"q": ctx.short(names[j]), "answer": label, "all": 100 * float(overall[i]), **({f"c{c}": 100 * float(f.chance[i, c]) for c in range(f.k)} if f.k > 1 else {})} for i, (j, label) in enumerate(said)],
              ["Of those in each class who answered, the percentage giving each answer." if f.k > 1 else ""])
    fit = None if ctx.weighted else classes.against_all_sets(a, f)
    if fit:
        res.table("Fit against every possible set of answers", [col("test", "", "text"), col("chi", "χ²", "num2"), col("df", "df", "int"), col("p", "p", "p")],
                  [{"test": "Likelihood ratio (G²)", "chi": fit["g2"], "df": fit["df"], "p": float(stats.chi2.sf(fit["g2"], fit["df"]))}, {"test": "Pearson", "chi": fit["x2"], "df": fit["df"], "p": float(stats.chi2.sf(fit["x2"], fit["df"]))}],
                  ["A small p says the classes do not account for all of the pattern." + (f" With {fit['cells']:,} possible sets of answers for {n:,} cases, most are rare and neither p can be relied on." if n < 5 * fit["cells"] else "")])
    pairs = classes.left_over(a, f) if o["left"] else []
    if pairs:
        res.table("Pairs of questions the classes do not explain", [col("first", "Question", "text"), col("second", "and", "text"), col("left", "Left over", "num2")],
                  [{"first": ctx.short(names[i]), "second": ctx.short(names[j]), "left": x} for i, j, x in pairs[:15]],
                  [f"Bivariate residuals: Pearson's chi-square for the pair over its degrees of freedom. Near 1 is what chance leaves, and above about {UNEXPLAINED:g} the two still go together inside a class.",
                   f"The {15} largest of {len(pairs):,} pairs." if len(pairs) > 15 else ""])
    # -- in words
    marks = [_marks(f, c, item, said) for c in range(f.k)] if f.k > 1 else []
    shares = _and([f"{100 * x:.0f}%" for x in f.share])
    if f.k == 1:
        res.plain("No separate kinds of case show up in these answers: " + ("that is what one class means." if wanted else "treating everyone as one group describes them best." if len(fits) > 1 else "the questions are too few to look for any."))
        res.sentence(f"A latent class model of {len(names)} questions " + ("was fitted with one class" if wanted else f"with one class had the lowest BIC of the {len(fits)} tried") + f" (BIC = {fmt_num(f.bic(n), 1)}, N = {fmt_n(n)}).")
    else:
        told_of = [f"{h} ({100 * f.share[c]:.0f}% of cases) stands out for answering {_and([_said(ctx, names, m) for m in marks[c]])}" for c, h in enumerate(heads) if marks[c]]
        res.plain((f"By how they answered, the cases {'were sorted' if wanted else 'fall'} into {f.k} kinds. " + "".join(f"{x}. " for x in told_of[:4]) + ("The table shows the rest. " if len(told_of) > 4 else "")
                  + (f"{'One kind' if lowest.k == 1 else 'Fewer kinds'} would describe the answers better." if lowest.k < f.k else "")).strip())
        ent = classes.entropy(a, f)
        res.sentence(f"A latent class model of {len(names)} questions " + (f"with {f.k} classes had the lowest BIC of the {len(fits)} tried" if f is lowest else f"was fitted with {f.k} classes")
                     + f" (BIC = {fmt_num(f.bic(n), 1)}, entropy = {fmt_num(ent)}, N = {fmt_n(n)}). The classes hold {shares} of cases."
                     + (f" The BIC was lower with {lowest.k} class{'es' if lowest.k != 1 else ''} ({fmt_num(lowest.bic(n), 1)})." if f is not lowest else ""))
        if f.share.min() < SMALL:
            res.notice(f"The smallest class holds {100 * f.share.min():.1f}% of cases, so its figures rest on few of them. A model with fewer classes may be safer.", "warn")
    if f.k > 1 and f.again < 2:
        res.notice(f"Only one of the {f.ended} best random starts ended at this answer, so a better one may have been missed. Run it again with another seed, or ask for fewer classes.", "warn")
    if not f.settled:
        res.notice("The figures had not quite settled when the search stopped, which happens with a very large file or more classes than the answers support. Read them as close, not exact.", "warn")
    if not wanted and lowest.k == tried[-1] and len(tried) > 1 and not more and lowest.k < MOST_CLASSES:
        res.notice(f"The BIC was still falling at {lowest.k} classes, the most that were tried. Raise “Try up to” to see whether more fit better.")
    # -- charts
    if f.k > 1 and o["chart"]:
        res.chart(_profile(ctx, names, f, heads, said, item, sizes, shares, n))
    if (o["curve"] or f.k == 1 and o["chart"]) and len(fits) > 1:
        res.chart(told(line_chart("BIC for each number of classes", [x.k for x in fits], [{"name": "BIC", "values": [x.bic(n) for x in fits]}], x_label="Classes", y_label="BIC"),
                       headline=f"{lowest.k} class{'es' if lowest.k != 1 else ''} had the lowest BIC", n=n,
                       description="A line of the BIC for each number of classes, where lower is better: " + ", ".join(f"{fmt_num(x.bic(n), 0)} for {x.k}" for x in fits) + "."))
    if o["save"] and f.k > 1:
        res.save = [{"name": "Class", "label": f"Latent class ({f.k})", "measure": "nominal", "values": pd.Series(put + 1.0, index=df.index), "value_labels": {str(c + 1): h for c, h in enumerate(heads)}},
                    {"name": "Class_chance", "label": "Chance of belonging to that class", "measure": "scale", "values": pd.Series(sure.max(axis=1), index=df.index)}]
    elif f.k > 1:
        res.then("Save each case's class as a new variable", options={"save": True})
    elif o["save"]:
        res.notice("Nothing was saved, because everyone is in the one class.")
    res.code = ctx.code_intro(names) + _sketch(names, f.k, int(o["seed"]), o["gaps"] == "use", ctx.weighted)
    return res


def _and(words: list[str]) -> str:
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}" if words else ""


def _marks(f: classes.Fit, c: int, item: np.ndarray, said: list, most: int = 2) -> list[tuple]:
    """The answers this class gives most above the other classes together:
    [(question, answer, its chance here, its chance elsewhere)], one for a question."""
    others = np.delete(f.share, c)
    rest = np.delete(f.chance, c, axis=1) @ (others / others.sum())
    out, used = [], set()
    for i in np.argsort(-np.round(f.chance[:, c] - rest, 9), kind="stable"):
        if item[i] in used or f.chance[i, c] - rest[i] < 0.05:
            continue
        used.add(item[i])
        out.append((int(item[i]), said[i][1], float(f.chance[i, c]), float(rest[i])))
        if len(out) == most:
            break
    return out


def _said(ctx, names, mark) -> str:
    j, answer, here, elsewhere = mark
    return f"“{answer}” to {ctx.short(names[j])} ({100 * here:.0f}%, against {100 * elsewhere:.0f}% of the rest)"


def _profile(ctx, names, f, heads, said, item, sizes, shares, n) -> dict:
    """The chance of each answer in each class, as a heat map. A question
    with two answers needs one row, since the other is what is left of 100%."""
    rows = [i for i in range(len(said)) if sizes[item[i]] > 2 or i == len(said) - 1 or item[i + 1] != item[i]]
    cut = ""
    if len(rows) > MOST_ROWS:
        apart = np.ptp(f.chance, axis=1)
        order = sorted(range(len(sizes)), key=lambda j: (-round(float(apart[item == j].max()), 9), j))
        kept: set[int] = set()
        for j in order:
            if sum(1 for i in rows if item[i] in kept or item[i] == j) > MOST_ROWS and kept:
                break
            kept.add(j)
        rows = [i for i in rows if item[i] in kept]
        cut = f" Only the {len(kept)} questions that tell the classes apart most are drawn."
    labels = [f"{ctx.short(names[said[i][0]])}: {said[i][1]}" for i in rows]
    chart = heat_chart("Answers in each class (% of those in the class)", labels, [f"{h} ({100 * s:.0f}%)" for h, s in zip(heads, f.share)], [[100 * float(x) for x in f.chance[i]] for i in rows],
                       lo=0.0, hi=100.0, decimals=0, sequential=True, x_label="Class, and its share of cases")
    far = max(rows, key=lambda i: round(float(np.ptp(f.chance[i])), 9))
    top, low = int(np.argmax(f.chance[far])), int(np.argmin(f.chance[far]))
    return told(chart, headline=f"{f.k} kinds of case, holding {shares}", n=n,
                description=f"A grid with a row for each answer and a column for each class, each cell the percentage of that class giving the answer, shaded from 0% (light) to 100% (dark). The widest gap is in “{said[far][1]}” to {ctx.short(names[said[far][0]], 40)}: "
                            f"{100 * f.chance[far, top]:.0f}% in {heads[top]} and {100 * f.chance[far, low]:.0f}% in {heads[low]}.{cut}")


def _sketch(names: list[str], k: int, seed: int, gaps: bool, weighted: bool) -> str:
    """The same model by the plain EM algorithm, which is short enough to read."""
    keep = "d = df[names].dropna(how='all')" if gaps else "d = df[names].dropna()"
    weigh = "weight = (w / w[d.index].mean())[d.index].to_numpy()[:, None]" if weighted else ""
    return "\n".join(x for x in [
        f"names = {names!r}", keep, weigh,
        "X = pd.get_dummies(d, columns=names).to_numpy(dtype=float)  # a column for each answer",
        "of = np.repeat(np.arange(len(names)), [d[n].nunique() for n in names])  # the question each belongs to",
        f"rng, best = np.random.default_rng({seed}), -np.inf",
        "for start in range(20):",
        f"    share, chance = np.full({k}, 1 / {k}), rng.uniform(0.2, 0.8, (X.shape[1], {k}))",
        "    for step in range(1000):",
        "        fit = np.log(share) + X @ np.log(np.maximum(chance, 1e-12))",
        "        total = np.logaddexp.reduce(fit, axis=1, keepdims=True)",
        f"        belongs = np.exp(fit - total){' * weight' if weighted else ''}",
        "        share = belongs.sum(axis=0) / belongs.sum()",
        "        chance = X.T @ belongs",
        "        chance = chance / np.array([chance[of == q].sum(axis=0) for q in of])",
        f"    loglik = (total{' * weight' if weighted else ''}).sum()",
        "    if loglik > best:",
        "        best, found = loglik, (share, chance)",
        "print('Log-likelihood', best)",
        "print('Share of cases', found[0].round(4))",
        "print(pd.DataFrame(found[1].round(4), index=pd.get_dummies(d, columns=names).columns))"] if x) + "\n"
