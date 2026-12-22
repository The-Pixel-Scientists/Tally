"""Weights that make a sample match a population: raking and
post-stratification.

A person knows some shares of the population (from a census, say) and gives
them; the weights found are the ones closest to where the weights started
(1 for every case, or a design weight) that give those shares. "Closest" is
the same sense raking has always had: each case's weight is its starting
weight times one factor for each category it is in, w = d exp(x'b).

  raking               each variable's shares on their own, reached by
                       adjusting to one variable after another until all
                       hold (iterative proportional fitting, survey::rake)
  post-stratification  the shares of every combination of the variables,
                       reached in one step (survey::postStratify). It is
                       raking to a single margin, and is run as that.
  a cap                no weight above so many times the average. The
                       answer is then w = min(d exp(x'b), cap): the closest
                       weights of all those that keep under the cap and
                       still give the shares (survey::calibrate with a
                       truncated raking distance), not raked weights cut
                       off afterwards, which would miss the shares.

Cases that share a category in every variable and start from the same
weight get the same weight, so the sums are done once for each such type
of case and not for each case.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from ..datasets import Problem, code_key
from ..results import Result, bar_chart, col, fmt_num, histogram, told
from . import Ctx, Opt, Slot, plain_code, procedure

MOST_CATEGORIES = 60        # in one variable
MOST_CELLS = 400            # combinations of the variables
ROUNDS = 5000
SLOW = 30                   # rounds after which it is worth asking whether the shares can be met at all
SETTLED = 1e-10             # largest gap left, as a share of the population
NEAR = 5e-5                 # a gap too small to show (0.005 of a percentage point)
FEW = 30                    # cases below which a category's weight rests on little
CHART_ROWS = 30


# ---------------------------------------------------------------- the weights

class NotMet(Exception):
    """The shares cannot all be met. gap: how far the worst one stayed off.
    least: the lowest cap that would let them be, None when none would."""

    def __init__(self, margin: int, category: int, gap: float, least: float | None):
        self.margin, self.category, self.gap, self.least = margin, category, gap, least


def _capped_factor(v, m, k, size, target, factor, limit):
    """For each category, the factor f that makes the sum of m min(v f, limit)
    over its types the target. The set of types at the cap only grows as f
    does, so stepping f up settles in a few steps."""
    f = factor
    for _ in range(200):
        at = v * f[k] >= limit
        held = np.bincount(k, weights=np.where(at, m, 0.0), minlength=size) * limit
        free = np.bincount(k, weights=np.where(at, 0.0, m * v), minlength=size)
        new = np.where(free > 0, np.maximum(target - held, 0.0) / np.where(free > 0, free, 1.0), f)
        if np.allclose(new, f, rtol=1e-14, atol=0):
            return new
        f = new
    return f


def rake(base: np.ndarray, codes: list[np.ndarray], shares: list[np.ndarray], cap: float | None = None) -> tuple[np.ndarray, int, float]:
    """The weights, averaging 1: (weights, rounds taken, largest gap left).

    base: each case's starting weight, above nought. codes: for each margin,
    each case's category as a whole number from 0. shares: for each margin,
    its categories' shares of the population, each summing to 1.
    cap: the most any weight may be, as a multiple of the average."""
    n = len(base)
    # Types of case: the same category in every margin and the same start.
    kind = np.unique(base, return_inverse=True)[1].astype("int64")
    for c in codes:
        kind = np.unique(kind * (int(c.max()) + 1) + c, return_inverse=True)[1].astype("int64")
    _, first = np.unique(kind, return_index=True)
    m = np.bincount(kind).astype("float64")
    d = base[first] * (n / base.sum())
    k = [c[first] for c in codes]
    limit = None if cap is None else float(cap)
    v, w = d.copy(), d.copy()
    if limit is not None:
        w = np.minimum(w, limit)
    sizes = [len(s) for s in shares]
    targets = [s * n for s in shares]
    gap, worst = math.inf, (0, 0)
    rounds = 0
    for rounds in range(1, ROUNDS + 1):
        for j, t in enumerate(targets):
            if limit is None:
                w = w * (t / np.bincount(k[j], weights=m * w, minlength=sizes[j]))[k[j]]
            else:
                start = t / np.maximum(np.bincount(k[j], weights=m * v, minlength=sizes[j]), 1e-300)
                v = v * _capped_factor(v, m, k[j], sizes[j], t, start, limit)[k[j]]
                w = np.minimum(v, limit)
        gap = 0.0
        for j, t in enumerate(targets):
            off = np.abs(np.bincount(k[j], weights=m * w, minlength=sizes[j]) - t) / n
            i = int(np.argmax(off))
            if not off[i] <= gap:
                gap, worst = float(off[i]), (j, i)
        if gap < SETTLED or (limit is not None and v.max() > 1e200):      # settled, or pushing at a cap that cannot give way
            break
        if rounds == SLOW and gap > NEAR:           # nearly all settle well before this; one that cannot would go on for thousands
            least = smallest_cap(codes, shares)
            if least is None or (limit is not None and least > limit * (1 + 1e-6)):
                raise NotMet(worst[0], worst[1], gap, least)
    if not gap < NEAR:
        raise NotMet(worst[0], worst[1], gap, smallest_cap(codes, shares))
    return w[kind], rounds, gap


def smallest_cap(codes: list[np.ndarray], shares: list[np.ndarray]) -> float | None:
    """The lowest cap (a multiple of the average weight) under which these
    shares can still be met, or None when no weights at all meet them: a
    small linear programme over the combinations of categories there are."""
    from scipy.optimize import linprog
    from scipy.sparse import coo_matrix, csr_matrix, hstack, identity

    kind = np.zeros(len(codes[0]), dtype="int64")
    for c in codes:
        kind = np.unique(kind * (int(c.max()) + 1) + c, return_inverse=True)[1].astype("int64")
    _, first = np.unique(kind, return_index=True)
    count = np.bincount(kind).astype("float64") / len(kind)
    cells = len(count)
    rows, start = [], 0
    for c, s in zip(codes, shares):
        rows.append(c[first] + start)
        start += len(s)
    margins = coo_matrix((np.ones(cells * len(codes)), (np.concatenate(rows), np.tile(np.arange(cells), len(codes)))), shape=(start, cells))
    found = linprog(np.r_[np.zeros(cells), 1.0],
                    A_ub=hstack([identity(cells), csr_matrix(-count[:, None])]).tocsr(), b_ub=np.zeros(cells),
                    A_eq=hstack([margins, csr_matrix((start, 1))]).tocsr(), b_eq=np.concatenate(shares), method="highs")
    return float(found.x[-1]) if found.status == 0 else None


# ---------------------------------------------------------------- the variables and their categories

class Margin:
    """One set of shares: a variable, or several crossed, with each case's
    category (-1 where it has no answer)."""

    def __init__(self, ctx, df: pd.DataFrame, names: list[str], base: np.ndarray):
        self.names = names
        codes, levels = [], []
        for n in names:
            got = ctx.levels(n, df[n])
            if len(got) < 2:
                raise Problem(f"{ctx.short(n)} has {'no answers' if not got else 'only one category'} among these cases, so there is nothing to match on it.")
            if len(got) > MOST_CATEGORIES:
                raise Problem(f"{ctx.short(n)} has {len(got)} different values; this takes up to {MOST_CATEGORIES}. Cut it into bands first (Change, Cut into bands).")
            codes.append(pd.Categorical(df[n], categories=got).codes.astype("int64"))
            levels.append(got)
        combined = codes[0].copy()
        for c, lv in zip(codes[1:], levels[1:]):
            combined = np.where((combined < 0) | (c < 0), -1, combined * len(lv) + c)
        answered = combined >= 0
        there = np.unique(combined[answered])
        if len(there) > MOST_CELLS:
            raise Problem(f"These variables make {len(there):,} combinations; post-stratification takes up to {MOST_CELLS}. Use raking, which needs only each variable's own shares, or combine categories first.")
        self.codes = np.full(len(df), -1, dtype="int64")
        self.codes[answered] = np.searchsorted(there, combined[answered])
        self.values, self.at, self.labels = [], [], []
        for cell in there:
            parts = []
            for lv in reversed(levels):
                cell, i = divmod(int(cell), len(lv))
                parts.append(lv[i])
            parts.reverse()
            self.values.append(tuple(plain_code(p) for p in parts))
            self.at.append(tuple(code_key(p) for p in parts))
            self.labels.append(", ".join(ctx.vlabel(n, p) for n, p in zip(names, parts)))
        self.n = np.bincount(self.codes[answered], minlength=len(there))
        self.sample = np.bincount(self.codes[answered], weights=base[answered], minlength=len(there))
        self.sample = self.sample / self.sample.sum() if len(there) else self.sample
        self.title = " by ".join(ctx.short(n, 40) for n in names)
        self.levels = levels
        self.vlabel = ctx.vlabel


def read(ctx, names: list[str], start: str | None) -> tuple[Ctx, pd.DataFrame, np.ndarray, int]:
    """The cases to be weighted. The weight now on the file plays no part,
    unless it is named as the one to start from: these are the cases the
    filter keeps, less those with no starting weight."""
    plain = Ctx(ctx.files, {**ctx.meta, "weight": None, "design": None}, used=ctx.used, shared={})
    df = plain.frame(list(dict.fromkeys(names + ([start] if start else []))), drop=False, numeric=[start] if start else None)
    whole = len(df)
    if start:
        w = df[start].to_numpy(dtype="float64")
        df = df[np.isfinite(w) & (w > 0)]
    if not len(df):
        raise Problem("No case has a starting weight above nought." if whole else "No cases are left to weight.")
    base = df[start].to_numpy(dtype="float64") if start else np.ones(len(df))
    return plain, df, base, whole - len(df)


def shares(files, meta: dict, names: list[str], crossed: bool, start: str | None = None) -> list[dict]:
    """The categories a person is asked to give figures for, with how many
    cases are in each and their share now: what the dialog lays out."""
    ctx = Ctx(files, meta)
    names = list(dict.fromkeys(names))
    for n in names + ([start] if start else []):
        ctx.var(n)
    if not names:
        return []
    plain, df, base, _ = read(ctx, names, start)
    out = []
    for group in ([names] if crossed else [[n] for n in names]):
        g = Margin(plain, df, group, base)
        out.append({"vars": group, "title": g.title,
                    "cells": [{"at": list(at), "label": label, "n": int(n), "share": 100 * float(s)} for at, label, n, s in zip(g.at, g.labels, g.n, g.sample)],
                    "unanswered": int((g.codes < 0).sum())})
    return out


def given(g: Margin, targets: list[dict]) -> tuple[np.ndarray, float]:
    """A margin's population shares from what the person typed: (shares
    summing to 1, what the figures added up to). Percentages, proportions
    and numbers of people all do, since each figure is read as its part of
    their total."""
    mine = next((t for t in targets if set(t["vars"]) == set(g.names)), None)
    typed: dict[tuple, float | None] = {}
    if mine:
        order = [mine["vars"].index(n) for n in g.names]
        typed = {tuple(c["at"][i] for i in order): c["share"] for c in mine["cells"]}
    wanted = []
    for at, label, n in zip(g.at, g.labels, g.n):
        v = typed.pop(at, None)
        if v is None:
            raise Problem(f"Give the population figure for “{label}” ({g.title}).")
        if v == 0:
            raise Problem(f"The population figure for “{label}” ({g.title}) is nought, but {n:,} {'case is' if n == 1 else 'cases are'} in it. Leave those cases out first (Change, Select cases), or give the figure.")
        wanted.append(v)
    for at, v in typed.items():
        if v:
            words = ", ".join(g.vlabel(n, _as_code(lv, a)) for n, lv, a in zip(g.names, g.levels, at))
            raise Problem(f"No case is “{words}” ({g.title}), so no weight can give it its share of the population. Combine it with a category that has cases, in the data and in the figures.")
    total = float(sum(wanted))
    return np.array(wanted, dtype="float64") / total, total


def _as_code(levels: list, key: str):
    """The value a key of the targets stands for, as value labels know it."""
    for v in levels:
        if code_key(v) == key:
            return v
    return key


def sum_note(g: Margin, total: float) -> str:
    """What to say when a margin's figures look like percentages that do
    not add up. Numbers of people, and shares out of 1, pass."""
    if abs(total - 100) <= 0.5 or abs(total - 1) <= 0.005 or total > 1000:
        return ""
    return f"The figures for {g.title} add up to {total:,.6g}, not 100, so each was taken as its part of that total."


def design_effect(w: np.ndarray) -> float:
    """Kish's design effect from unequal weights."""
    return float(len(w) * np.sum(w ** 2) / np.sum(w) ** 2)


@procedure(
    "rake", "plan", "Weights to match a population", "How should each case count, so that the sample matches the population?",
    slots=[Slot("vars", "What you know about the population", measures=("nominal", "ordinal"), types=("number", "text"), max=12, most=MOST_CATEGORIES, hint="Categories whose shares you can look up, such as gender, age group and region. Cut a number such as age into bands first."),
           Slot("start", "Weight to start from", measures=("scale", "ordinal", "nominal"), min=0, hint="A design weight, when some people were more likely to be chosen than others. Empty: every case starts equal.")],
    options=[Opt("method", "Match on", "select", "rake", (("rake", "Each variable on its own (raking)"), ("cells", "Every combination of them (post-stratification)")), hint="Raking needs each variable's shares. Post-stratification needs the share of every combination, such as women aged 18 to 24."),
             Opt("targets", "Population figures", "targets", None, hint="Percentages, or numbers of people. Each is read as its part of the total.", of="vars", crossed_when={"method": "cells"}, start_from="start"),
             Opt("missing", "Cases with no answer on one of these", "select", "keep", (("keep", "Weight them, keeping their share as it is"), ("leave", "Leave them without a weight"))),
             Opt("limit", "Cap the weights", "check", False, hint="Stops a few cases counting for a great deal. The population figures are still met."), Opt("cap", "No weight above this many times the average", "number", 5, min=1.01, max=1000, show_if={"limit": True}),
             Opt("total", "Size of the population (optional)", "number", None, min=1, max=1e11, hint="Weighted counts then estimate numbers of people. Empty: the weights average 1."),
             Opt("keep", "Add the weight to the file", "check", True), Opt("name", "Name of the weight", "text", "pop_weight", show_if={"keep": True}), Opt("use", "Weight the file by it from now on", "check", True, show_if={"keep": True}),
             Opt("known", "These figures are known for certain", "check", False, show_if={"keep": True}, hint="Margins of error then allow for it, and are narrower for anything related to them. Right for a census or a register; leave it off when the figures are estimates, such as another survey's."),
             Opt("chart", "Chart of the sample beside the population", "check", True), Opt("spread", "Histogram of the weights", "check", False)],
    weights="none", split=False,
    about="Works out a survey weight from figures you know about the population, such as census shares. Shows how far the sample was from them, and what the weighting costs in precision.",
)
def rake_weights(ctx, slots, o):
    names, start = slots["vars"], (slots["start"] or [None])[0]
    if start in names:
        raise Problem("The weight to start from cannot also be one of the variables to match on.")
    crossed = o["method"] == "cells" and len(names) > 1
    res = Result("Weights to match a population")
    plain, df, base, no_start = read(ctx, names, start)
    margins = [Margin(plain, df, g, base) for g in ([names] if crossed else [[n] for n in names])]
    answered = np.all([g.codes >= 0 for g in margins], axis=0)
    gaps = int((~answered).sum())
    if gaps and o["missing"] == "leave":
        df, base = df[answered], base[answered]
        if not len(df):
            raise Problem("No case has an answer to every one of these.")
        margins = [Margin(plain, df, g.names, base) for g in margins]
    n = len(df)
    targets, codes, wanted, notes = o["targets"] or [], [], [], []
    for g in margins:
        t, total = given(g, targets)
        notes.append(sum_note(g, total))
        c, blank = g.codes, g.codes < 0
        if blank.any():                 # no answer: a category of its own, whose share stays what it was
            share = float(base[blank].sum() / base.sum())
            c, t = np.where(blank, len(t), c), np.r_[t * (1 - share), share]
        codes.append(c)
        wanted.append(t)
        g.target = t[: len(g.at)] / t[: len(g.at)].sum()
    cap = float(o["cap"]) if o["limit"] else None
    try:
        w, rounds, gap = rake(base, codes, wanted, cap)
    except NotMet as e:
        if cap is not None and e.least is not None and e.least > cap * (1 - 1e-9):
            up = math.ceil(e.least * 100) / 100
            raise Problem(f"The population figures cannot all be met with no weight above {cap:g} times the average. The lowest cap that allows them is about {up:g}. Raise the cap, or combine small categories.")
        g = margins[e.margin]
        where = f"“{g.labels[e.category]}” ({g.title})" if e.category < len(g.labels) else g.title
        raise Problem(f"These population figures cannot all be met at once with these cases: {where} stayed {100 * e.gap:.2f} percentage points off. "
                      "Some combination of categories has no cases, or too few. Combine categories, or match on fewer variables.")
    deff = design_effect(w)
    size = n / deff

    rows, moved = [], []
    for g in margins:
        after = np.bincount(np.where(g.codes < 0, len(g.at), g.codes), weights=w, minlength=len(g.at) + 1)
        shown = after[: len(g.at)] / after[: len(g.at)].sum()
        for i, label in enumerate(g.labels):
            rows.append({"variable": g.title if i == 0 or crossed else "", "category": label, "n": int(g.n[i]), "sample": 100 * g.sample[i], "population": 100 * g.target[i],
                         "weighted": 100 * shown[i], "mean": after[i] / g.n[i]})
            moved.append({"name": label if crossed or len(margins) == 1 else f"{g.title}: {label}", "of": g.title, "label": label, "sample": 100 * g.sample[i], "population": 100 * g.target[i], "n": int(g.n[i])})
    if crossed:
        for r in rows:
            del r["variable"]
    some = [g for g in margins if (g.codes < 0).any()]
    res.table("The sample and the population", ([] if crossed else [col("variable", "", "text")]) + [col("category", margins[0].title if crossed else "Category", "text"), col("n", "Cases", "int"), col("sample", "Sample", "pct"), col("population", "Population", "pct"), col("weighted", "Weighted", "pct"), col("mean", "Average weight")], rows,
              [f"Sample percentages start from {start}." if start else "", *notes,
               *[f"{int((g.codes < 0).sum()):,} {'case has' if int((g.codes < 0).sum()) == 1 else 'cases have'} no answer on {g.title}: they keep their share of the sample, and the percentages here are of the cases with an answer." for g in some],
               ("Post-stratification." if crossed else "With one variable, raking and post-stratification are the same thing." if len(margins) == 1 else f"Raking, settled in {rounds:,} rounds.") if cap is None else f"{'Post-stratification' if crossed else 'Raking'} with no weight above {cap:g} times the average."])
    q = np.percentile(w, [25, 50, 75])
    capped = int(np.sum(w >= cap * (1 - 1e-9))) if cap is not None else 0
    res.table("The weights", [col("n", "Cases", "int"), col("lo", "Smallest"), col("q1", "Lower quartile"), col("mid", "Median"), col("q3", "Upper quartile"), col("hi", "Largest"), col("deff", "Design effect"), col("size", "Effective sample size", "int")],
              [{"n": n, "lo": float(w.min()), "q1": q[0], "mid": q[1], "q3": q[2], "hi": float(w.max()), "deff": deff, "size": round(size)}],
              ["As multiples of the average weight.", "The design effect is Kish's, from the weights alone: the sample size divided by it is the size of an equally weighted sample as precise.",
               f"{capped:,} {'case is' if capped == 1 else 'cases are'} at the cap." if cap is not None else ""])
    far = max(moved, key=lambda r: abs(r["sample"] - r["population"]))
    on = _listed([ctx.short(x, 40) for x in names])
    res.sentence(f"The weights make {n:,} cases match the population on {on}. "
                 + (f"“{far['label']}”{'' if crossed else ' (' + far['of'] + ')'} was furthest off, {far['sample']:.1f}% of the sample against {far['population']:.1f}% of the population. " if abs(far["sample"] - far["population"]) >= 0.05 else "The sample was already very close to it. ")
                 + f"Weighted, the sample is as precise as about {size:,.0f} equally weighted cases (design effect {fmt_num(deff)}).")
    if deff > 2:
        res.notice(f"The weights vary a good deal: more than half of the sample's precision goes to correcting it (design effect {fmt_num(deff)}). Combining small categories, matching on fewer variables or capping the weights would lower it.", "warn")
    elif w.max() > 5 and cap is None:
        res.notice(f"The largest weight is {fmt_num(float(w.max()), 1)} times the average, so a few cases count for a great deal. You can cap the weights under Options.", "warn")
    small = [r for r in moved if r["n"] < FEW]
    if small:
        listed = _listed([f"“{r['name']}” ({r['n']})" for r in small[:4]] + ([f"{len(small) - 4} more"] if len(small) > 4 else []))
        res.notice(f"Fewer than {FEW} cases stand for the whole of {listed}. What those few said is carried up to the population's share, so consider combining {'it with another category' if len(small) == 1 else 'categories'}.", "warn")
    out = ctx.n_total() - n
    if out:
        why = ([f"{no_start:,} with no starting weight"] if no_start else []) + ([f"{gaps:,} with no answer on one of the variables"] if gaps and o["missing"] == "leave" else [])
        rest = out - no_start - (gaps if o["missing"] == "leave" else 0)
        why += [f"{rest:,} set aside by the filter"] if rest else []
        res.notice(f"{out:,} {'case gets' if out == 1 else 'cases get'} no weight ({', '.join(why)}), so weighted analyses leave {'it' if out == 1 else 'them'} out.")
    if ctx.weight and ctx.weight != start:
        res.notice(f"The file is weighted by {ctx.weight}, which played no part here. If it is a design weight, name it as the weight to start from.", "warn")
    if o["chart"]:
        shown = sorted(sorted(range(len(moved)), key=lambda i: -abs(moved[i]["sample"] - moved[i]["population"]))[:CHART_ROWS])
        part = [moved[i] for i in shown]
        res.chart(told(bar_chart("The sample beside the population", [r["name"] for r in part], [{"name": "Sample", "values": [r["sample"] for r in part]}, {"name": "Population", "values": [r["population"] for r in part]}], y_label="Per cent", suffix="%", horizontal=True),
                       f"“{far['label']}” was furthest from the population: {far['sample']:.1f}% of the sample against {far['population']:.1f}%",
                       f"Pairs of bars for {'the ' + str(len(part)) + ' categories that were furthest off' if len(part) < len(moved) else f'each of {len(part)} categories'}: its share of the sample before weighting, and its share of the population, which the weights now give it.", n=n))
    if o["spread"]:
        hist = histogram("The weights", w, x_label="Weight, as a multiple of the average", normal=False)
        res.chart(told(hist, f"Weights ran from {fmt_num(float(w.min()))} to {fmt_num(float(w.max()))} times the average",
                       f"A histogram of the {n:,} weights. The further they spread from 1, the more precision the weighting costs (design effect {fmt_num(deff)}).", n=n))
    if o["total"]:
        w = w * float(o["total"]) / n
        res.text(f"The weights add up to {float(o['total']):,.0f}, so weighted counts estimate numbers of people.")
    if o["keep"]:
        res.save = [{"name": o["name"].strip() or "pop_weight", "label": f"Weight to match the population on {', '.join(ctx.short(x, 40) for x in names)}"[:400], "measure": "scale", "values": pd.Series(w, index=df.index), "weight": bool(o["use"]),
                     **({"matched": {"start": start, "margins": [{"vars": g.names, "cells": [{"at": list(at), "share": float(x)} for at, x in zip(g.at, t)]} for g, t in zip(margins, wanted)]}} if o["known"] else {})}]
    # The same weights in a few lines: a gap is a category of its own, at the share it had, as above.
    want = []
    for g, t in zip(margins, wanted):
        target = {v[0] if len(v) == 1 else v: round(float(100 * x), 6) for v, x in zip(g.values, t)}
        want.append((g.names[0] if len(g.names) == 1 else g.names, {**target, "no answer": round(float(100 * t[-1]), 6)} if len(t) > len(g.at) else target))
    needed = (names if gaps and o["missing"] == "leave" else []) + ([start] if start else [])
    res.code = plain.code_intro(names + ([start] if start else [])) + (
        (f"d = df.dropna(subset={needed!r}).copy()\n" if needed else "d = df.copy()\n")
        + (f"d = d[d[{start!r}] > 0]\n" if start else "")
        + f"d['w'] = {f'd[{start!r}]' if start else '1.0'}\n"
        "# each category's share of the population, in per cent, by its code\n"
        f"margins = [{', '.join(f'({k!r}, {t!r})' for k, t in want)}]\n"
        + (f"# This leaves out the cap of {cap:g} times the average, so its weights are not quite the ones here. Copy script gives the ones here.\n" if cap is not None else "")
        + "for _ in range(200):                       # adjust to one set of shares after another until all hold\n"
        "    for by, target in margins:\n"
        + ("        code = pd.Series(list(d[by].itertuples(index=False, name=None)), index=d.index).where(d[by].notna().all(axis=1), 'no answer')\n" if crossed
           else "        code = d[by].astype(object).where(d[by].notna(), 'no answer')\n")
        + "        now = d['w'].groupby(code, sort=False).transform('sum') / d['w'].sum() * 100\n"
        "        d['w'] *= code.map(target).astype(float) / now\n"
        "d['w'] /= d['w'].mean()\n"
        "print(d['w'].describe(), len(d) * (d['w'] ** 2).sum() / d['w'].sum() ** 2)   # and the design effect\n")
    return res


def _listed(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1] if items else ""
