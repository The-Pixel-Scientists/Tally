# SPDX-License-Identifier: Apache-2.0
"""Two predictors of a model that may work together: whether what one of them
does depends on the other, as a treatment's effect depends on the visit. The
model has their interaction, and what comes of it is told by what the model
expects of each combination, as nobody can read it off the coefficients."""

from __future__ import annotations

import numpy as np
from scipy import stats

from ..ratings import in_order
from ..results import col, few_pct, fmt_num, fmt_p, in_step, line_chart, significant, told
from . import Problem, Slot

TOGETHER = Slot("together", "Two of the predictors that may work together", types=("number", "text"), min=0, max=2,
                hint="Two that are among the predictors already, such as arm and visit. The model then asks whether the effect of one depends on the other (their interaction)")
MOST_SHOWN = 60                 # combinations in the table; more than this is no table to read


def chosen(ctx, slots, predictors: list[str]) -> list[tuple[str, str]]:
    """The interactions of a model: one, of the two chosen, or none."""
    two = list(dict.fromkeys(slots.get("together") or []))
    if not two:
        return []
    if len(two) != 2:
        raise Problem(f"{ctx.short(two[0])} needs another predictor to work together with. Choose two, or neither.")
    if left := [v for v in two if v not in predictors]:
        raise Problem(f"Put {ctx.short(left[0])} among the predictors as well, so that its own effect is in the model.")
    return [(two[0], two[1])]


def interaction_note(d) -> str:
    """Said under the coefficients: what each one's own B means now."""
    both = next((t for t in d.terms if t.kind == "interaction"), None)
    if both is None:
        return ""
    at = lambda v: f"{d.short[v]} is {d.labels[v][d.reference[v]]}" if v in d.factors else f"{d.short[v]} is 0"
    a, b = both.vars
    return f"With {d.short[a]} and {d.short[b]} working together, the B of {d.short[a]} by itself is its effect where {at(b)}, and that of {d.short[b]} where {at(a)}."


def _steps(ctx, d, df, w, v: str) -> tuple[list, list[str]]:
    """Where to look at one of the two: each group, or a measure at its
    average and a standard deviation either side of it."""
    if v in d.factors:
        return d.factors[v], [d.labels[v][level] for level in d.factors[v]]
    x = df[v].to_numpy(dtype="float64")
    there = np.unique(x)
    if len(there) <= 3:
        at = there.tolist()
        return at, [ctx.vlabel(v, a) for a in at]
    middle = float(np.average(x, weights=w))
    away = float(np.sqrt(np.average((x - middle) ** 2, weights=w)))
    at = [max(middle - away, float(x.min())), middle, min(middle + away, float(x.max()))]
    fig = in_step([away], [middle])
    return at, [f"{word} ({fig(a)})" for word, a in zip(("Low", "Average", "High"), at)]


def _along_the_foot(ctx, d, two: tuple[str, str]) -> tuple[str, str]:
    """Which of the two runs along the foot of the chart, and which has a line
    for each: visits, doses and anything else in order go along the foot."""
    def turns(v: str) -> int:
        if v not in d.factors:
            return 3
        var = ctx.var(v)
        if var["type"] == "number" and var.get("measure") != "nominal" or in_order([d.labels[v][level] for level in d.factors[v]]):
            return 2
        return 0
    a, b = two
    return (a, b) if (turns(a), len(d.factors.get(a, ()))) > (turns(b), len(d.factors.get(b, ()))) else (b, a)


def told_together(ctx, res, d, df, w, beta, cov, outcome: str, n: int, *, dfe: float | None = None, inverse=None, share: bool = False, level: bool = True, chart: bool = True) -> dict:
    """The test of the interaction, what the model expects of each
    combination, and the two in words: {"plain", "sentence", "p"}. dfe: the
    degrees of freedom of a t, or None for a normal. inverse: from the model's
    scale to the outcome's. share: the outcome is a chance. level: the model
    has an intercept to say how high each is, which fixed effects take away."""
    both = next(t for t in d.terms if t.kind == "interaction")
    cols = both.cols
    q = len(cols)
    chi = float(beta[cols] @ np.linalg.solve(cov[np.ix_(cols, cols)], beta[cols]))
    p = float(stats.f.sf(chi / q, q, dfe)) if dfe else float(stats.chi2.sf(chi, q))
    a, b = both.vars
    clear = significant(p)
    test = f"F({q}, {int(dfe)}) = {fmt_num(chi / q)}" if dfe else f"χ²({q}) = {fmt_num(chi)}"
    alone = "" if clear else ", so without the two put together the model is simpler to read and says as much"
    out = {"p": p, "sentence": f" {d.short[a]} and {d.short[b]} {'worked together' if clear else 'did not clearly work together'} (interaction {test}, {fmt_p(p)}).",
           "plain": f"{'The effect of' if clear else 'There is no clear sign that the effect of'} {d.short[a]} depends on {d.short[b]}{alone}."}
    res.table(f"Do {d.short[a]} and {d.short[b]} work together?", [col("what", "", "text"), col("stat", "F" if dfe else "Wald chi-square"), col("df1", "df1" if dfe else "df", "int"), *([col("df2", "df2", "int")] if dfe else []), col("p", "p", "p")],
              [{"what": f"{d.short[a]} × {d.short[b]}", "stat": chi / q if dfe else chi, "df1": q, "df2": dfe, "p": p}],
              ["Whether the effect of one is the same at every level of the other. " + ("It is not, so read what the model expects of each combination, below, and not either one alone." if clear and level else "It is not." if clear else "Nothing here says that it is not.")])
    if not level:
        return out
    foot, lines = _along_the_foot(ctx, d, (a, b))
    (at_foot, feet), (at_line, names) = _steps(ctx, d, df, w, foot), _steps(ctx, d, df, w, lines)
    if len(feet) * len(names) > MOST_SHOWN:
        return out
    inverse = inverse or (lambda e: e)
    base = np.average(d.X, axis=0, weights=w)
    pieces = lambda v, x: d.code_level(v, x) if v in d.factors else np.array([float(x)])
    rows = np.tile(base, (len(feet) * len(names), 1))
    for i, (x, line) in enumerate((x, line) for line in at_line for x in at_foot):
        held = {foot: pieces(foot, x), lines: pieces(lines, line)}
        for t in d.terms:
            if t.vars in ((foot,), (lines,)):
                rows[i, t.cols] = held[t.vars[0]]
        rows[i, cols] = np.kron(held[a], held[b])
    eta = rows @ beta[:rows.shape[1]]
    half = (stats.t.ppf(0.975, dfe) if dfe else stats.norm.ppf(0.975)) * np.sqrt(np.clip(np.einsum("ij,jk,ik->i", rows, cov[:rows.shape[1], :rows.shape[1]], rows), 0.0, None))
    est, lo, hi = ((100 if share else 1) * np.asarray(inverse(e)).reshape(len(names), len(feet)) for e in (eta, eta - half, eta + half))
    others = len(d.terms) > 3
    what = f"chance of {outcome}" if share else outcome
    kind = "pct" if share else "num"
    res.table("What the model expects of each combination", [col("line", d.short[lines], "text", merge=True), col("foot", d.short[foot], "text"), col("est", f"{what[0].upper()}{what[1:]}", kind), col("lo", "95% CI from", kind), col("hi", "to", kind)],
              [{"line": names[i], "foot": feet[j], "est": est[i, j], "lo": lo[i, j], "hi": hi[i, j]} for i in range(len(names)) for j in range(len(feet))],
              ["The other predictors are held at their averages." if others else "",
               "Low and High are a standard deviation below and above the average." if any(v not in d.factors and names_[0].startswith("Low (") for v, names_ in ((foot, feet), (lines, names))) else ""])
    fig = (lambda x: few_pct(x / 100)) if share else in_step([float(np.ptp(est)) or 1.0], est.ravel().tolist())
    if clear:
        # the two lines whose gap changes most from one place along the foot to another
        gaps = {(i, k): est[i] - est[k] for i in range(len(names)) for k in range(i)}
        (i, k), gap = max(gaps.items(), key=lambda g: float(np.ptp(g[1])))
        wide, near = int(np.abs(gap).argmax()), int(np.abs(gap).argmin())
        each = lambda j: f"{fig(est[k, j])} against {fig(est[i, j])}"
        out["plain"] = (f"The effect of {d.short[a]} depends on {d.short[b]}: the gap between “{names[k]}” and “{names[i]}” is widest at “{feet[wide]}” ({each(wide)}) and narrowest at “{feet[near]}” ({each(near)}).")
    if chart:
        heading = f"What the model expects of {'the ' if share else ''}{what}"
        res.chart(told(line_chart(f"{heading}: {d.short[foot]} by {d.short[lines]}", feet, [{"name": ctx.group_named(lines, level_, names[i]) if lines in d.factors else f"{ctx.short(lines, 24)}: {names[i]}", "values": est[i].tolist(), "lo": lo[i].tolist(), "hi": hi[i].tolist()} for i, level_ in enumerate(at_line)],
                                  x_label=ctx.short(foot), y_label=f"{what[0].upper()}{what[1:]}"[:60], **({"suffix": "%"} if share else {})),
                       headline=f"The effect of {d.short[lines]} {'depended' if clear else 'did not clearly depend'} on {d.short[foot]}",
                       description=f"Lines of what the model expects of {'the ' if share else ''}{what} across {d.short[foot]}, one for each of {len(names)} {'groups' if lines in d.factors else 'levels'} of {d.short[lines]}, each point with its 95% confidence interval. "
                                   f"Lines that are not parallel suggest that the two work together; the test of it gives {test}, {fmt_p(p)}.",
                       n=n))
    return out
