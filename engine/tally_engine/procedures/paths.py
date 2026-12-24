"""The path model dialog and its words. The sums are in pathways.py."""

from __future__ import annotations

import json
import math

import numpy as np
from scipy import stats

from ..datasets import Problem
from ..factors import analyse, analyse_gaps
from ..pathways import MOST_ROUTES, Web, effects, improvements, order_of, standardised
from ..results import Result, col, fmt_num, fmt_p, told
from . import Opt, Slot, group_names, procedure
from .confirm import fit_tables, gather, pairs_named

MOST_ITEMS, MOST_USED, MOST_PATHS = 60, 25, 60
FEW_ANSWERS = 4                     # an outcome with so few different answers is poorly read as a number
MOST_ACROSS, MOST_DOWN = 6, 10       # boxes in a diagram
MOST_EFFECTS = 60                   # shown in the table
Z = 1.959963984540054


def shape_of(items: list[str], used: list[str], factors: list[dict] | None, paths: list[dict], errors: str, ends: bool) -> tuple[Web, list[str], list[str]]:
    """The model as pathways.py takes it, with the names of the things and
    of what each case answers. Refuses, in words, what is no model."""
    heads = group_names(factors, items)
    given = (factors or [{"name": heads[0], "items": items}]) if items else []
    names, things = items + used, heads + used
    both = [x for x in items if x in used]
    if both:
        raise Problem(f"{both[0]} is in both boxes. It either measures a factor or is used as it is.")
    low = [x.lower() for x in things]
    twice = next((x for i, x in enumerate(things) if x.lower() in low[:i]), None)
    if twice:
        raise Problem(f"Two things in the model are called {twice}. Give each factor a name of its own.")
    for h, g in zip(heads, given):
        if len(g["items"]) < 2:
            raise Problem(f"{h} needs at least two items. To use a single question, put it with the variables used as they are.")
    loose = [x for x in items if not any(x in g["items"] for g in given)]
    if loose:
        raise Problem(f"{', '.join(loose[:5])}{' and others' if len(loose) > 5 else ''} {'is' if len(loose) == 1 else 'are'} in no factor. Tick a factor for {'it' if len(loose) == 1 else 'each'}, or take {'it' if len(loose) == 1 else 'them'} out.")
    at = {x: j for j, x in enumerate(things)}
    arrows = [(at[g["to"]], at[x]) for g in paths for x in g["from"]]
    if not arrows:
        raise Problem("Say what leads to what: a path model needs at least one path.")
    if len(arrows) > MOST_PATHS:
        raise Problem(f"This model has {len(arrows)} paths, and up to {MOST_PATHS} can be fitted.")
    if order_of(len(things), arrows) is None:
        raise Problem(f"{circle(things, arrows)}: that goes round in a circle, which this cannot fit. Take one of those paths out.")
    alone = [x for x in used if not any(at[x] in a for a in arrows)]
    if alone:
        raise Problem(f"{', '.join(alone[:5])}{' and others' if len(alone) > 5 else ''} {'has' if len(alone) == 1 else 'have'} no path to or from {'it' if len(alone) == 1 else 'them'}. Add one, or take {'it' if len(alone) == 1 else 'them'} out.")
    led, leads = {a for a, _ in arrows}, {b for _, b in arrows}
    begin, last = [j for j in range(len(things)) if j not in led], [j for j in range(len(things)) if j in led and j not in leads]
    ties = [(j, k) for group in ([begin, last] if ends else [begin]) for x, j in enumerate(group) for k in group[x + 1:]]
    pairs = []
    for i, k in pairs_named(errors, names):
        if i < len(items) and k < len(items):
            pairs.append((i, k))
            continue
        if i < len(items) or k < len(items):
            raise Problem(f"The errors of {names[i]} and {names[k]} cannot be paired: one measures a factor and the other is used as it is.")
        pair = (len(heads) + i - len(items), len(heads) + k - len(items))
        if pair[0] not in led or pair[1] not in led:
            raise Problem(f"{names[i] if pair[0] not in led else names[k]} has nothing that leads to it, so it has no error to pair. The things nothing leads to may go together already.")
        if pair not in ties:
            ties.append(pair)
    # A factor is scaled by its first item, so begin with those it does not share.
    shared = {x for x in items if sum(x in g["items"] for g in given) > 1}
    loads = [[names.index(x) for x in sorted(g["items"], key=lambda x: x in shared)] for g in given] + [[len(items) + i] for i in range(len(used))]
    return Web(len(names), loads, pairs, real=len(heads), paths=arrows, ties=ties), things, names


def drawable(m: int, arrows: list[tuple[int, int]]) -> bool:
    """Whether a diagram of the model can be read: not too many steps across, nor boxes down."""
    step = [0] * m
    for j in order_of(m, arrows) or []:
        step[j] = max((step[b] + 1 for a, b in arrows if a == j), default=0)
    return max(step) < MOST_ACROSS and max(step.count(x) for x in set(step)) <= MOST_DOWN


def circle(things: list[str], arrows: list[tuple[int, int]]) -> str:
    """A circle there is among the paths, in words: "Trust leads to Worry and Worry to Trust"."""
    left = set(range(len(things)))
    while True:                     # what nothing left leads to is in no circle
        free = {j for j in left if not any(a == j and b in left for a, b in arrows)}
        if not free:
            break
        left -= free
    way = [min(left)]
    while way[-1] not in way[:-1]:
        way.append(next(b for a, b in arrows if a == way[-1] and b in left))
    way = way[way.index(way[-1]):][::-1]
    said = [f"{things[a]} to {things[b]}" for a, b in zip(way[1:], way[2:])]
    return f"{things[way[0]]} leads to {things[way[1]]}" + ("".join(f", {x}" for x in said[:-1]) + f" and {said[-1]}" if said else "")


@procedure(
    "path_model", "predict", "Path model", "How do several things lead to one another, all at once?",
    slots=[Slot("items", "Questions that measure a factor", measures=("scale", "ordinal"), two=True, min=0, max=MOST_ITEMS, hint="Optional. For something no one question measures, such as trust. Say which factor each belongs to under Options."),
           Slot("used", "Variables used as they are", measures=("scale", "ordinal"), two=True, min=0, max=MOST_USED, hint="Such as age, a score, or a yes or no question coded 0 and 1.")],
    options=[Opt("factors", "Which items measure which factor", "groups", None, hint="Each factor is put on the scale of the first item that is its alone.", of="items"),
             Opt("paths", "What leads to what", "paths", None, hint="The arrows of the model, as you think things work. They cannot go round in a circle.", of="used", with_="factors"),
             Opt("method", "How to read the answers", "select", "robust", (("robust", "Robust to answers that do not follow a bell curve (MLR)"), ("ml", "As answers that follow a bell curve (ML)")), hint="With a survey weight on, it is always robust."),
             Opt("gaps", "Cases that skipped some of the variables", "select", "out", (("out", "Leave them out"), ("use", "Count them for what they did answer")), hint="Counting them uses every answer (full information maximum likelihood). It assumes nobody skipped a question because of what they would have answered, beyond what their other answers show. Leaving cases out assumes more."),
             Opt("ends", "What else moves the last outcomes may go together", "check", True, hint="For outcomes that lead to nothing further. They often share causes the model leaves out."),
             Opt("errors", "Other pairs whose errors may be related", "text", "", hint="Such as q1 with q2, q4 with q5. For items that share something besides their factor, such as their wording."),
             Opt("chart", "Diagram of the model", "check", True), Opt("changes", "What would improve the fit most", "check", True)],
    one_of=[(("items", "used"), "Add the variables of the model.")],
    about="Fits a whole picture of what leads to what: every arrow at once, what goes by way of something else, and how well the picture fits the answers. Factors measured by several questions can take part (a structural equation model). For one thing in between, mediation is simpler.",
)
def path_model(ctx, slots, o):
    items, used = slots["items"], slots["used"]
    shape, things, names = shape_of(items, used, o["factors"], o["paths"], o["errors"], bool(o["ends"]))
    p, m, real = shape.p, shape.m, shape.real
    count = sum(len(x) - 1 for x in shape.loads) + len({i for x in shape.loads[:real] for i in x}) + len(shape.pairs) + len(shape.paths) + m + len(shape.ties)
    if count > p * (p + 1) // 2:
        raise Problem(f"This model has more to work out ({count}) than the answers' variances and covariances can tell it ({p * (p + 1) // 2}). Give each factor at least three items, or take out some paths, cross-loadings or pairs of errors.")
    got = gather(ctx, names, None, o["gaps"] == "use", "variable")
    X, n = got.X, got.n
    res = Result("Path model")
    w = ctx.w(got.df) if ctx.weighted else None
    r = (analyse_gaps if got.with_gaps else analyse)(X, shape, o["method"] == "robust", w)
    f, fits = r.model, r.measures()
    se = np.sqrt(np.clip(np.diag(r.cov), 0, None))
    std = standardised(f)
    label = [ctx.short(x, 50) for x in names]
    head = things[:real] + [ctx.short(x, 50) for x in used]

    def ends(name):
        value, d = std[name]
        s = math.sqrt(max(float(d @ r.cov @ d), 0.0))
        return {"std": value, "lo": value - Z * s, "hi": value + Z * s, "p": float(2 * stats.norm.sf(abs(value / s))) if s > 0 else float("nan")}

    # -- the paths
    share = 1 - np.diag(f.P) / np.diag(f.F)
    led = {j for j, _ in shape.paths}
    order = order_of(m, shape.paths) or []
    rows = []
    for j in (j for j in order if j in led):
        for x, k in enumerate(k for a, k in shape.paths if a == j):
            b, s = f.B[j, k], se[f.at[("path", j, k)]]
            rows.append({"to": head[j] if x == 0 else "", "from": head[k], "b": b, "se": s, "lo": b - Z * s, "hi": b + Z * s, "p": float(2 * stats.norm.sf(abs(b / s))) if s > 0 else float("nan"), "std": std[("path", j, k)][0], "r2": share[j] if x == 0 else None, "at": (j, k)})
    top = max(rows, key=lambda x: abs(x["std"]))
    j, k = top["at"]
    if o["chart"] and drawable(m, shape.paths):
        res.chart(told({"kind": "flow", "title": "Path model", "decimals": 2,
                        "things": [{"name": ctx.short(x, 34) if j >= real else x, "factor": j < real, "r2": share[j] if j in led else None} for j, x in enumerate(things)],
                        "paths": [{"from": x["at"][1], "to": x["at"][0], "std": x["std"], "p": x["p"]} for x in rows],
                        "links": [{"a": j, "b": k, "r": std[("factor", j, k)][0], "p": ends(("factor", j, k))["p"]} for j, k in shape.ties]},
                       f"The strongest path ran from {head[k]} to {head[j]}" if len(rows) > 1 else f"The path from {head[k]} to {head[j]}",
                       "A diagram of the model: an arrow for each path, thicker the stronger it is, labelled with its standardised value. " + "; ".join(f"{head[x['at'][1]]} to {head[x['at'][0]]} {fmt_num(x['std'])}" for x in rows[:20]) + ("; and others." if len(rows) > 20 else "."), n=n))
    res.table("Paths", [col("to", "Outcome", "text"), col("from", "Led to by", "text"), col("b", "B"), col("se", "Std. error"), col("lo", "95% CI from"), col("hi", "to"), col("p", "p", "p"), col("std", "Standardised", "num3"), col("r2", "R²", "num3")], [{k: v for k, v in x.items() if k != "at"} for x in rows],
              ["Each path allows for whatever else leads to the same outcome. B is the change in the outcome for one more of what leads to it; standardised, both are in standard deviations.",
               "R² is the share of an outcome's variance that the paths to it explain.",
               "The arrows are the model's own. The answers can show that they do not fit, but not that they point the right way: a model with an arrow turned round often fits as well."])
    word = fit_tables(ctx, res, r, fits, got, one="variable")

    # -- by way of something else
    found, every = effects(r)
    if found:
        said = lambda e: "All the routes together" if e.way == "indirect" else "In all, with the path straight there" if e.way == "total" else "Through " + ", then ".join(head[j] for j in e.way[1:-1])
        shown = found[:MOST_EFFECTS]
        res.table("Indirect and total effects", [col("pair", "", "text"), col("way", "", "text"), col("b", "Effect"), col("se", "Std. error"), col("lo", "95% CI from"), col("hi", "to"), col("std", "Standardised", "num3")],
                  [{"pair": f"{head[e.start]} → {head[e.end]}" if i == 0 or (shown[i - 1].start, shown[i - 1].end) != (e.start, e.end) else "", "way": said(e), "b": e.b, "se": e.se, "lo": e.lo, "hi": e.hi, "std": e.std} for i, e in enumerate(shown)],
                  ["An effect by way of something else is the product of the paths on that route. Each interval is the middle 95% of 100,000 draws of the paths from their errors (the Monte Carlo method); an effect is clear when its interval does not take in nought.",
                   f"The first {MOST_EFFECTS} of {len(found)}." if len(found) > MOST_EFFECTS else "", f"Where there are more than {MOST_ROUTES} routes from one thing to another, only what they come to together is given." if not every else ""])

    # -- the factors
    weak = []
    if real:
        lrows = []
        for j in range(real):
            for x, i in enumerate(shape.loads[j]):
                e = ends(("load", i, j))
                if abs(e["std"]) < 0.4:
                    weak.append(label[i])
                row = {"factor": head[j] if x == 0 else "", "item": label[i], "b": f.L[i, j], **e, "r2": 1 - f.E[i, i] / f.S[i, i]}
                if ("load", i, j) in f.at:
                    row["se"] = se[f.at[("load", i, j)]]
                lrows.append(row)
        res.table("Loadings", [col("factor", "Factor", "text"), col("item", "Item", "text"), col("b", "B"), col("se", "Std. error"), col("std", "Standardised", "num3"), col("lo", "95% CI from"), col("hi", "to"), col("p", "p", "p"), col("r2", "R²", "num3")], lrows,
                  ["Each factor is measured in the units of its first item, whose B is set to 1. p tests the standardised loading. A standardised loading below about 0.4 says little of its factor."])
    if shape.ties or shape.pairs:
        res.table("What goes together without an arrow", [col("a", "", "text"), col("b", "", "text"), col("what", "", "text"), col("std", "Correlation"), col("lo", "95% CI from"), col("hi", "to"), col("p", "p", "p")],
                  [{"a": head[j], "b": head[k], "what": "What else moves them" if j in led else "Nothing leads to them", **ends(("factor", j, k))} for j, k in shape.ties]
                  + [{"a": label[i], "b": label[k], "what": "Their errors", **ends(("error", i, k))} for i, k in shape.pairs])

    better = [x for x in improvements(r)[:10] if x["mi"] >= 3.84] if o["changes"] and r.df else []

    def change(x):
        return f"{head[x['j']]} led to {head[x['i']]}" if x["kind"] == "path" else f"{label[x['i']]} also measured {head[x['j']]}" if x["kind"] == "load" else f"The errors of {label[x['i']]} and {label[x['j']]} were related"

    if better:
        res.table("What would improve the fit most", [col("change", "If the model allowed that", "text"), col("mi", "Chi-square would fall by about", "num1"), col("std", "Expected value, standardised")], [{"change": change(x), "mi": x["mi"], "std": x["std"]} for x in better],
                  ["One change at a time, largest first; a fall of 3.84 is significant at 5%. Two arrows with the same fall fit as well as each other, so the answers cannot say which way it goes.", "Change a model only where you can say why. One tuned to these answers may not hold for others, so test it on new data."])

    # -- in words
    j, k = top["at"]
    clear = [x for x in rows if x["p"] < 0.05]
    unsure = bool(r.df) and word == "poorly" and r.p >= 0.05        # as with few cases: the measures are poor, and may be so by chance
    end = f"χ²({r.df}) = {fmt_num(r.test)}, {fmt_p(r.p)}; CFI = {fmt_num(fits['cfi'], 3)}, RMSEA = {fmt_num(fits['rmsea'], 3)}, SRMR = {fmt_num(fits['srmr'], 3)}" if r.df else ""
    how_many = ("Both" if len(rows) == 2 else f"All {len(rows)}") if len(clear) == len(rows) else str(len(clear)) if clear else "None"
    res.sentence(("The model has as many parts as the answers can tell it, so its fit cannot be tested. " if not r.df else f"The measures of fit were poor, but not beyond chance ({end}). " if unsure else f"The model fitted the answers {word} ({end}). ")
                 + (f"{how_many} of its {'' if len(clear) == len(rows) else f'{len(rows)} '}paths {'was' if len(clear) == 1 else 'were'} significant. The strongest ran" if len(rows) > 1 else "Its path ran")
                 + f" from {head[k]} to {head[j]}, β = {fmt_num(top['std'])}, {fmt_p(top['p'])}.")
    fitted = "The picture you drew has an arrow or a link for every pair, so the answers cannot test it as a whole." if not r.df else "There are too few answers here to say whether the picture you drew fits them." if unsure else \
        {"well": "The answers fit the picture you drew.", "acceptably": "The answers fit the picture you drew fairly well, though not closely.", "poorly": "The answers do not fit the picture you drew."}[word]
    if word != "poorly" or not r.df:
        up = f"higher {head[k]} goes with {'higher' if top['std'] > 0 else 'lower'} {head[j]}"
        fitted += (f" {how_many} of its {'' if len(clear) == len(rows) else f'{len(rows)} '}arrows {'is' if len(clear) == 1 else 'are'} clear, and the strongest says that {up}." if clear and len(rows) > 1 else f" Its arrow is clear: {up}." if clear else f" But {'none of its arrows is' if len(rows) > 1 else 'its arrow is not'} clear.")
    res.plain(fitted)
    if r.df and word == "poorly" and not unsure:
        res.notice("The model fits poorly, so do not rest much on its paths. " + (f"The fit would gain most if {change(better[0])[0].lower() + change(better[0])[1:] if better[0]['kind'] == 'error' else change(better[0])}." if better else "Look again at what leads to what."), "warn")
    wrong = [label[i] for i in range(len(items)) if f.E[i, i] < 0] + [head[j] for j in range(m) if f.P[j, j] < 0]
    if wrong:
        res.notice(f"What is left of {', '.join(wrong)} came out below nought, which cannot be. The sample is small for this model, or the model is wrong: too few items for a factor, or a path that is not there.", "warn")
    few = [head[j] for j in range(real, m) if j in led and got.points[len(items) + j - real] <= FEW_ANSWERS]
    if few:
        two = [head[j] for j in range(real, m) if j in led and got.points[len(items) + j - real] == 2]
        res.notice(f"{', '.join(few)} {'has' if len(few) == 1 else 'have'} only a few different answers, and {'is an outcome' if len(few) == 1 else 'are outcomes'} read here as {'a number' if len(few) == 1 else 'numbers'}. " + ("For a yes or no outcome, check what leads to it with logistic regression." if two else "Check what leads to " + ("it" if len(few) == 1 else "them") + " with an ordinal model."), "warn")
    if weak:
        res.notice(f"{', '.join(weak[:4])}{' and others' if len(weak) > 4 else ''} {'has' if len(weak) == 1 else 'have'} a standardised loading below 0.4, so {'it says' if len(weak) == 1 else 'they say'} little about {'its' if len(weak) == 1 else 'their'} factor.")
    if o["chart"] and not drawable(m, shape.paths):
        res.notice(f"There is no diagram: this model has more than {MOST_ACROSS} steps in a row, or more than {MOST_DOWN} things side by side, too many to read.")
    if n < 10 * f.q:
        res.notice(f"{n:,} cases is few for a model with {f.q} things to work out: at least 10 for each is a common guide. Treat the figures as rough.", "warn")

    res.code = ctx.code_intro(names) + (in_r(shape, things, names, o["method"] == "robust" or ctx.weighted, True, ctx.weight if ctx.weighted else None) if got.with_gaps else sketch(shape, things, names, ctx.weight if ctx.weighted else None))
    return res


# ---------------------------------------------------------------- the method, in code

def model_lines(shape: Web, things: list[str], names: list[str]) -> list[str]:
    """The model as lavaan writes it. Factors are F1, F2 and so on, as a name may hold anything."""
    called = [f"F{j + 1}" if j < shape.real else x for j, x in enumerate(things)]
    lines = [f"{called[j]} =~ {' + '.join(names[i] for i in shape.loads[j])}" for j in range(shape.real)]
    for j in range(shape.m):
        by = [called[k] for a, k in shape.paths if a == j]
        if by:
            lines.append(f"{called[j]} ~ {' + '.join(by)}")
    return lines + [f"{called[j]} ~~ {called[k]}" for j, k in shape.ties] + [f"{names[i]} ~~ {names[k]}" for i, k in shape.pairs]


def in_r(shape: Web, things: list[str], names: list[str], robust: bool, gaps: bool, weight: str | None) -> str:
    more = (', estimator = "MLR"' if robust else "") + (', missing = "fiml"' if gaps else "") + (f", sampling.weights = {json.dumps(weight)}" if weight else "")
    return "\n".join(["", "# The analysis, in R with lavaan (d: the same cases):", "# model <- '", *[f"#   {x}" for x in model_lines(shape, things, names)], "# '",
                      f"# fit <- sem(model, d, fixed.x = FALSE, auto.cov.lv.x = FALSE, auto.cov.y = FALSE{more})", "# summary(fit, fit.measures = TRUE, standardized = TRUE)"]) + "\n"


def sketch(shape: Web, things: list[str], names: list[str], weight: str | None) -> str:
    """The method in a page of SciPy: the same estimates, by a general optimiser."""
    return f'''from scipy.optimize import minimize

d = df[{names!r}].dropna()
n, p = d.shape
S = np.cov(d.to_numpy().T, bias=True{", aweights=w[d.index]" if weight else ""})
sd = np.sqrt(np.diag(S))
R = S / np.outer(sd, sd)
things = {things!r}
items = {shape.loads!r}             # what each thing is measured by, by position: one item is the thing itself
real = {shape.real}                 # how many of the things are factors
paths = {shape.paths!r}             # (to, from), by position in things
together = {shape.ties!r}           # things that may go together beyond their paths
errors = {shape.pairs!r}            # items whose errors may covary
free = [(i, j) for j in range(real) for i in items[j][1:]]
noisy = sorted({{i for x in items[:real] for i in x}})


def implied(x):
    m, at = len(things), iter(x)
    L, B, P, E = np.zeros((p, m)), np.zeros((m, m)), np.zeros((m, m)), np.zeros((p, p))
    for j, own in enumerate(items):
        L[own[0], j] = 1
    for i, j in free:
        L[i, j] = next(at)
    for j, k in paths:
        B[j, k] = next(at)
    for j in range(m):
        P[j, j] = next(at)
    for i in noisy:
        E[i, i] = next(at)
    for M, pairs in ((P, together), (E, errors)):
        for i, k in pairs:
            M[i, k] = M[k, i] = next(at)
    G = L @ np.linalg.inv(np.eye(m) - B)
    return G @ P @ G.T + E


def misfit(x):
    M = implied(x)
    sign, logdet = np.linalg.slogdet(M)
    return logdet + np.trace(np.linalg.solve(M, R)) - np.linalg.slogdet(R)[1] - p if sign > 0 else 1e6


# From several beginnings, as there can be more than one place where no small step helps.
begin = np.random.default_rng(1)
starts = [np.r_[begin.uniform(0.6, 1.2, len(free)), begin.uniform(-0.1, 0.3, len(paths)), np.full(len(things) + len(noisy), 0.5), np.zeros(len(together) + len(errors))] for _ in range(6)]
fit = min((minimize(misfit, x, method="BFGS") for x in starts), key=lambda f: f.fun)
print("chi-square", n * fit.fun, "df", p * (p + 1) // 2 - len(fit.x))       # before the robust correction
unit = [sd[x[0]] for x in items]                                    # back from standard deviations to the answers' own units
for (j, k), v in zip(paths, fit.x[len(free):]):
    print(things[k], "to", things[j], round(v * unit[j] / unit[k], 4))
'''
