"""Weights for a survey some people did not answer (unit non-response).

The file holds everybody who was asked, with what was known of them before
anybody answered, such as their region from the sampling list. A logit model
gives each person's chance of answering from that. Those who answered then
count for more the less likely they were to answer:

  in groups   everybody is sorted by their chance and cut into groups of the
              same size. Each group's weight is one over the share of it that
              answered (Little 1986). A few people with a tiny chance cannot
              then get a huge weight.
  each alone  one over the person's own chance.

A starting weight (a design weight) counts in the model, in the shares that
answered and in the weight that comes out. Those who did not answer get no
weight, so weighted analyses leave them out."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from ..datasets import Problem
from ..happened import answered_of
from ..models import build_design, fit_glm
from ..results import Result, bar_chart, col, fmt_num, in_step, told
from . import Opt, Slot, procedure
from .predict import binary_outcome, coefficient_rows
from .sketch import target, terms
from .weighting import CHART_ROWS, FEW, _listed, design_effect, read

LEAST = 5                   # people who answered, for a group to have a weight of its own
ALIKE = 0.02                # standard deviations: averages nearer than this are as good as the same
FIGURES = 10                # decimals a chance is compared to, so that equal ones stay together


def grouped(chance: np.ndarray, answered: np.ndarray, base: np.ndarray, wanted: int) -> tuple[np.ndarray, bool]:
    """(each person's group, from the least likely to answer up; whether some
    were joined because too few in them answered)."""
    p = np.round(chance, FIGURES)
    edges = np.unique(np.round(np.quantile(p, np.arange(1, wanted) / wanted), FIGURES))
    of = np.unique(np.searchsorted(edges, p, side="left"), return_inverse=True)[1]
    joined = False
    while of.max() > 0:
        few = np.flatnonzero(np.bincount(of[answered], minlength=of.max() + 1) < LEAST)
        if not len(few):
            break
        k = max(int(few[0]), 1)                 # with the group below, or the lowest with the one above it
        of = np.where(of >= k, of - 1, of)
        joined = True
    return of, joined


@procedure(
    "nonresponse", "plan", "Weights for people who did not answer", "How should those who answered count, to stand for those who did not?",
    slots=[Slot("answered", "Whether they answered (two categories)", measures=("nominal", "ordinal", "scale"), types=("number", "text"), hint="The file needs a case for everybody who was asked, whether they answered or not."),
           Slot("factors", "Known about everybody: groups", measures=("nominal", "ordinal"), types=("number", "text"), min=0, max=12, hint="Such as region or type of customer, from the list the sample was drawn from."),
           Slot("covariates", "Known about everybody: measures", measures=("scale", "ordinal"), min=0, max=12, hint="Such as age, or years as a customer."),
           Slot("start", "Weight to start from", measures=("scale", "ordinal", "nominal"), min=0, hint="A design weight, when some people were more likely to be chosen than others. Empty: everybody starts equal.")],
    options=[Opt("event", "Category that means they answered (empty: read from the words, or the higher one)", "text", "", levels_of="answered"),
             Opt("method", "Weight by", "select", "groups", (("groups", "Groups of people with a similar chance of answering"), ("each", "Each person's own chance of answering")), hint="Groups keep a few unlikely people from counting for a great deal."),
             Opt("groups", "How many groups", "number", 5, min=2, max=20, show_if={"method": "groups"}),
             Opt("keep", "Add the weight to the file", "check", True), Opt("name", "Name of the weight", "text", "reply_weight", show_if={"keep": True}), Opt("use", "Weight the file by it from now on", "check", True, show_if={"keep": True}),
             Opt("chart", "Chart of everybody beside those who answered", "check", True), Opt("model", "What goes with answering", "check", True)],
    weights="none", split=False,
    one_of=[(("covariates", "factors"), "Name at least one thing known about everybody who was asked.")],
    about="For a survey that some people did not answer. Uses what you knew about everybody who was asked to see who was less likely to answer, and lets those like them who did answer count for more. To match figures for a whole population as well, start “Weights to match a population” from this weight.",
)
def nonresponse(ctx, slots, o):
    name, factors, covs, start = slots["answered"][0], slots["factors"], slots["covariates"], (slots["start"] or [None])[0]
    known = [*factors, *covs]
    if not known:
        raise Problem("Name at least one thing known about everybody who was asked.")
    if name in known or start in [name, *known]:
        raise Problem("Whether they answered, what is known about them and the weight to start from must be different variables.")
    res = Result("Weights for people who did not answer")
    plain, df, base, no_start = read(ctx, [name, *known], start)
    whole = len(df)
    complete = df[[name, *known]].notna().all(axis=1).to_numpy()
    df, base, gaps = df[complete], base[complete], whole - int(complete.sum())
    if not len(df):
        raise Problem("Nobody has an answer to every one of these.")
    y, yes, no = binary_outcome(plain, df, name, o["event"], answered_of)
    answered, n = y.astype(bool), len(df)
    r = int(answered.sum())
    if min(r, n - r) < LEAST:
        raise Problem(f"Only {min(r, n - r)} {'person' if min(r, n - r) == 1 else 'people'} {'answered' if r < n - r else 'did not answer'}, which is too few to see who does. This needs at least {LEAST} of each.")
    d = build_design(plain, df, factors=factors, covariates=covs)
    even = base / base.mean()
    f = fit_glm(y, d.X, "logit", even if start else None)
    chance = f.mu
    if o["method"] == "groups":
        of, joined = grouped(chance, answered, base, int(o["groups"]))
        rate = np.bincount(of, base * answered) / np.bincount(of, base)
        up = 1 / rate[of]
    else:
        of, joined, rate, up = None, False, None, 1 / chance
    w = base[answered] * up[answered]
    w = w / w.mean()
    deff, overall = design_effect(w), float(base @ answered / base.sum())
    size = r / deff

    # -- everybody, those who answered, and those once weighted
    rows, moved = [], []
    share = lambda mask, weights: float(weights[mask].sum() / weights.sum())  # noqa: E731
    for v in factors:
        values = df[v]
        for i, level in enumerate(plain.levels(v, values)):
            here = (values == level).to_numpy()
            row = {"variable": ctx.short(v, 40) if i == 0 else "", "category": plain.vlabel(v, level), "n": int(here.sum()), "rate": 100 * float(base[here] @ answered[here] / base[here].sum()),
                   "all": 100 * share(here, base), "some": 100 * share(here[answered], base[answered]), "after": 100 * share(here[answered], w)}
            rows.append(row)
            moved.append({**row, "of": ctx.short(v, 40), "name": row["category"] if len(factors) == 1 else f"{ctx.short(v, 40)}: {row['category']}"})
    if rows:
        res.table("Who answered", [col("variable", "", "text"), col("category", "Category", "text"), col("n", "Asked", "int"), col("rate", "Answered", "pct"), col("all", "Share of everybody", "pct"), col("some", "Share of those who answered", "pct"), col("after", "Once weighted", "pct")], rows,
                  [f"Percentages start from {start}." if start else "", "Once weighted, those who answered should be close to everybody."])
    means = []
    for v in covs:
        x = df[v].to_numpy(dtype="float64")
        all_, some, after = float(np.average(x, weights=base)), float(np.average(x[answered], weights=base[answered])), float(np.average(x[answered], weights=w))
        sd = float(np.sqrt(np.average((x - all_) ** 2, weights=base))) or 1.0
        means.append({"variable": ctx.short(v, 40), "all": all_, "some": some, "after": after, "off": abs(some - all_) / sd, "left": abs(after - all_) / sd})
    if means:
        res.table("Averages", [col("variable", "", "text"), col("all", "Everybody"), col("some", "Those who answered"), col("after", "Once weighted")], [{k: v for k, v in x.items() if k not in ("off", "left")} for x in means], [f"Averages start from {start}." if start else ""])
    if of is not None:
        res.table("The groups", [col("group", "Chance of answering", "text"), col("n", "Asked", "int"), col("r", "Answered", "int"), col("rate", "Share that answered", "pct"), col("up", "Each counts for")],
                  [{"group": ("Lowest" if k == 0 else "Highest" if k == of.max() else str(k + 1)) if of.max() else "Everybody", "n": int((of == k).sum()), "r": int((of[answered] == k).sum()), "rate": 100 * float(rate[k]), "up": 1 / float(rate[k])} for k in range(of.max() + 1)],
                  ["Everybody asked, sorted by the chance of answering the model gives them. Each who answered counts for that many of their group.",
                   f"Groups in which fewer than {LEAST} people answered were joined to the next." if joined else "", "Fewer groups than you asked for, because many people have the same chance." if not joined and of.max() + 1 < int(o["groups"]) else ""])
    q = np.percentile(w, [25, 50, 75])
    spread = float(np.sqrt(np.sum(base * (chance - np.average(chance, weights=base)) ** 2) / base.sum()))
    res.table("The weights", [col("n", "Cases", "int"), col("lo", "Smallest"), col("q1", "Lower quartile"), col("mid", "Median"), col("q3", "Upper quartile"), col("hi", "Largest"), col("deff", "Design effect"), col("size", "Effective sample size", "int")],
              [{"n": r, "lo": float(w.min()), "q1": q[0], "mid": q[1], "q3": q[2], "hi": float(w.max()), "deff": deff, "size": round(size)}],
              ["As multiples of the average weight.", "The design effect is Kish's, from the weights alone: the sample size divided by it is the size of an equally weighted sample as precise.",
               f"R-indicator: {1 - 2 * spread:.2f}. It is 1 when everybody was as likely to answer, on what is known here, and lower the more the chances differ (Schouten, Cobben and Bethlehem 2009)."])
    if o["model"]:
        res.table("What goes with answering", [col("term", "", "text"), col("exp", "Odds ratio"), col("exp_lo", "95% CI from"), col("exp_hi", "to"), col("p", "p", "p")], [x for x in coefficient_rows(d, f, exp=True) if x["term"] != "(Intercept)"],
                  ["A logit model of answering. Above 1, people were more likely to answer; below 1, less likely."])

    # -- in words
    on = _listed([ctx.short(x, 40) for x in known])
    text = f"{r:,} of the {n:,} people asked answered ({100 * overall:.0f}%{', weighted' if start else ''}). "
    left = max((abs(x["after"] - x["all"]) for x in moved), default=0.0)
    far = max(moved, key=lambda x: abs(x["some"] - x["all"]), default=None)
    mean = max(means, key=lambda x: x["off"], default=None)
    # An average and a share are set side by side in standard deviations.
    if mean and mean["off"] >= ALIKE and (far is None or mean["off"] > abs(far["some"] - far["all"]) / math.sqrt(max(far["all"] * (100 - far["all"]), 1e-9))):
        fig = in_step([], [mean["all"]])
        text += f"The average of {mean['variable']} was furthest off: {fig(mean['all'])} for everybody but {fig(mean['some'])} for those who answered. Weighted, it is {fig(mean['after'])}"
        text += f", and every category is within {max(left, 0.1):.1f} percentage points of everybody. " if moved else ". "
    elif moved:
        text += (f"“{far['category']}” ({far['of']}) was furthest off: {far['all']:.1f}% of everybody but {far['some']:.1f}% of those who answered. " if abs(far["some"] - far["all"]) >= 0.05 else "Those who answered were already very like everybody. ")
        text += f"Weighted, every category is within {left:.1f} percentage points of everybody. " if left >= 0.05 else f"Weighted, they match everybody on {on}. "
    else:
        text += "Those who answered were already very like everybody. "
    if left > 2:
        res.notice(f"The weights leave a category {left:.1f} percentage points off. More groups, or each person's own chance, would bring it closer.", "warn")
    over = [x for x in means if x["left"] > 0.1]
    if over:
        res.notice(f"The weights leave the average of {_listed([x['variable'] for x in over])} more than a tenth of a standard deviation off. More groups, or each person's own chance, would bring it closer.", "warn")
    res.sentence(text + f"They are then as precise as about {size:,.0f} equally weighted people (design effect {fmt_num(deff)}).")
    res.notice("This corrects for what is known about everybody who was asked, and for nothing else. If those who did not answer would have said something different from people like them who did, no weight can show it.")
    if deff > 2:
        res.notice(f"The weights vary a good deal: more than half of the sample's precision goes to correcting it (design effect {fmt_num(deff)}). Fewer groups, or fewer things known, would lower it.", "warn")
    small = [x for x in moved if x["n"] and round(x["n"] * x["rate"] / 100) < FEW]
    if small and not start:
        res.notice(f"Fewer than {FEW} people answered in {_listed([f'“{x['name']}”' for x in small[:4]] + ([f'{len(small) - 4} more'] if len(small) > 4 else []))}. What they said is carried up to stand for the rest.", "warn")
    if gaps or no_start:
        why = ([f"{no_start:,} with no starting weight"] if no_start else []) + ([f"{gaps:,} with nothing in one of these variables"] if gaps else [])
        res.notice(f"{gaps + no_start:,} {'person was' if gaps + no_start == 1 else 'people were'} left out ({', '.join(why)}) and {'gets' if gaps + no_start == 1 else 'get'} no weight.", "warn")
    if ctx.weight and ctx.weight != start:
        res.notice(f"The file is weighted by {ctx.weight}, which played no part here. If it is a design weight, name it as the weight to start from.", "warn")
    if o["chart"] and moved:
        shown = sorted(sorted(range(len(moved)), key=lambda i: -abs(moved[i]["some"] - moved[i]["all"]))[:CHART_ROWS])
        part = [moved[i] for i in shown]
        res.chart(told(bar_chart("Everybody asked, and those who answered", [x["name"] for x in part], [{"name": "Everybody", "values": [x["all"] for x in part]}, {"name": "Those who answered", "values": [x["some"] for x in part]}], y_label="Per cent", suffix="%", horizontal=True),
                       f"“{far['category']}” was furthest off: {far['all']:.1f}% of everybody but {far['some']:.1f}% of those who answered",
                       f"Pairs of bars for {'the ' + str(len(part)) + ' categories that were furthest off' if len(part) < len(moved) else f'each of {len(part)} categories'}: its share of everybody who was asked, and its share of those who answered, before weighting.", n=n))
    if o["keep"]:
        res.save = [{"name": o["name"].strip() or "reply_weight", "label": f"Weight for those who answered, by {', '.join(ctx.short(x, 40) for x in known)}"[:400], "measure": "scale", "values": pd.Series(w, index=df.index[answered]), "weight": bool(o["use"])}]
        if o["use"]:
            res.text(f"The {n - r:,} who did not answer have no weight, so weighted analyses leave them out.")

    used = [name, *known, *([start] if start else [])]
    res.code = plain.code_intro(used) + (
        "import statsmodels.api as sm\nimport statsmodels.formula.api as smf\n"
        f"d = df.dropna(subset={used!r}).copy()\n"
        + (f"d = d[d[{start!r}] > 0]\n" if start else "")
        + f"d['answered'] = (d[{name!r}] == {target(df[name], answered)}).astype(int)\n"
        f"d['base'] = {f'd[{start!r}] / d[{start!r}].mean()' if start else '1.0'}\n"
        f"d['chance'] = smf.glm('answered ~ {terms(covs, factors, plain.against)}', d, family=sm.families.Binomial(), freq_weights=d['base']).fit().predict().round({FIGURES})\n"
        + (f"edges = d['chance'].quantile([k / {int(o['groups'])} for k in range(1, {int(o['groups'])})]).round({FIGURES}).drop_duplicates()\n"
           "d['group'] = edges.searchsorted(d['chance'], side='left')\n"
           + (f"# This leaves out the joining of groups in which fewer than {LEAST} answered, so its weights are not quite the ones here. Copy script gives the ones here.\n" if joined else "")
           + "rate = (d['base'] * d['answered']).groupby(d['group']).transform('sum') / d['base'].groupby(d['group']).transform('sum')\n" if of is not None else "rate = d['chance']\n")
        + "d['w'] = (d['base'] / rate).where(d['answered'] == 1)\n"
        "d['w'] /= d['w'].mean()\n"
        "print(d['w'].describe(), d['w'].count() * (d['w'] ** 2).sum() / d['w'].sum() ** 2)   # and the design effect\n")
    return res
