"""Do two or more raters, methods or readings of the same things agree:
kappa and Krippendorff's alpha for categories, intraclass correlations and
the limits of agreement for numbers."""

from __future__ import annotations

import math
from itertools import combinations

import numpy as np
import pandas as pd
from scipy import stats

from .. import ratings
from ..datasets import Problem
from ..results import Result, all_said, bar_chart, col, fmt_n, fmt_num, fmt_p, heat_chart, in_a_line, scatter_chart, told
from . import Opt, Slot, plain_code, procedure

MOST = 30               # the most answers there can be
KAPPA_WORDS = ((0.2, "poor"), (0.4, "fair"), (0.6, "moderate"), (0.8, "good"), (math.inf, "very good"))      # Altman (1991)
ICC_WORDS = ((0.5, "poor"), (0.75, "moderate"), (0.9, "good"), (math.inf, "excellent"))                        # Koo and Li (2016)


def in_words(value: float, words) -> str:
    return next(w for top, w in words if value < top)


# ---------------------------------------------------------------- categories

def _fleiss_part(c: np.ndarray) -> np.ndarray:
    m = c.sum()
    return np.append(c, [(c * (c - 1)).sum() / (m * (m - 1)), 1.0])


def _fleiss_from(total: np.ndarray) -> float:
    share = total[:-2] / total[:-2].sum()
    same, by_chance = total[-2] / total[-1], float((share ** 2).sum())
    return float((same - by_chance) / (1 - by_chance)) if by_chance < 1 - 1e-12 else math.nan


def _alpha_part(c: np.ndarray) -> np.ndarray:
    return (np.outer(c, c) - np.diag(c)) / (c.sum() - 1)


def _alpha_from(met: np.ndarray, ordered: bool) -> float:
    totals = met.sum(axis=1)
    n, k = totals.sum(), len(totals)
    if ordered:                     # by how many answers lie between the two
        upto = np.concatenate([[0.0], np.cumsum(totals)])
        middle = upto[:-1] + totals / 2
        d = (middle[:, None] - middle[None, :]) ** 2
    else:
        d = 1.0 - np.eye(k)
    expected = float((np.outer(totals, totals) * d).sum())
    return 1 - (n - 1) * float((met * d).sum()) / expected if expected > 1e-9 else math.nan


def _patterns(counts: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The different rows of a table of counts, and how often each is met:
    each row as one number where that fits, which sorts far faster."""
    top = int(counts.max()) + 1
    if top ** counts.shape[1] >= 2 ** 62:
        return np.unique(counts, axis=0, return_counts=True)
    _, at, times = np.unique(counts @ (top ** np.arange(counts.shape[1], dtype="int64")), return_index=True, return_counts=True)
    return counts[at], times


def _with_ends(counts: np.ndarray, part, figure) -> dict:
    """A figure worked out from a sum with a part for each thing judged, and
    its 95% interval from leaving each thing out in turn (the jackknife).
    Things judged alike have the same part, so each pattern is left out once."""
    patterns, times = _patterns(counts)
    n = int(times.sum())
    total = sum(t * part(c) for c, t in zip(patterns.astype("float64"), times))
    value = figure(total)
    out = {"value": value, "lo": math.nan, "hi": math.nan}
    each = np.array([figure(total - part(c)) for c in patterns.astype("float64")])
    if n >= 3 and np.isfinite(each).all():
        se = math.sqrt((n - 1) / n * float((times * (each - (each * times).sum() / n) ** 2).sum()))
        half = float(stats.t.ppf(0.975, n - 1)) * se
        out.update(lo=max(-1.0, value - half), hi=min(1.0, value + half))
    return out


def fleiss(counts: np.ndarray) -> dict:
    """Fleiss' kappa. counts: a row for each thing judged and a column for
    each answer, how many raters gave it; every row has the same total."""
    return _with_ends(counts, _fleiss_part, _fleiss_from)


def krippendorff(counts: np.ndarray, ordered: bool) -> dict:
    """Krippendorff's alpha, which takes things that not every rater judged."""
    return _with_ends(counts[counts.sum(axis=1) >= 2], _alpha_part, lambda met: _alpha_from(met, ordered))


def cohen(a: np.ndarray, b: np.ndarray, k: int, weights: str | None = None) -> dict:
    from statsmodels.stats.inter_rater import cohens_kappa

    grid = np.zeros((k, k))
    np.add.at(grid, (a, b), 1)
    if (grid.sum(axis=0) * grid.sum(axis=1)).sum() >= grid.sum() ** 2:           # both gave one answer, the same, all the time
        return {"value": math.nan, "lo": math.nan, "hi": math.nan}
    with np.errstate(all="ignore"):
        out = cohens_kappa(grid, wt=weights)
    lo, hi = max(-1.0, float(out.kappa_low)), min(1.0, float(out.kappa_upp))
    return {"value": float(out.kappa), "lo": lo, "hi": hi}


def _answers(ctx, names: list[str], df: pd.DataFrame) -> tuple[np.ndarray, list[str], bool, list, dict]:
    """Each rater's answers as places in one list of them all (-1 for none),
    that list, whether it runs in an order, the list as the file has it, and
    for each rater what is written another way there (benign for Benign)."""
    order_known = all(ctx.var(v)["type"] == "number" and ctx.var(v).get("measure") in ("ordinal", "scale") for v in names)
    said: dict[str, tuple] = {}                 # as compared: (as the file has it, as shown)
    columns, another = [], {}
    for v in names:
        words = {x: ctx.vlabel(v, x) for x in ctx.levels(v, df[v], most=MOST + 1)}
        for x, w in words.items():
            if said.setdefault(ratings.text_key(w) or w, (x, w))[0] != x:
                another.setdefault(v, {})[x] = said[ratings.text_key(w) or w][0]
        columns.append(df[v].map({x: ratings.text_key(w) or w for x, w in words.items()}))
    if len(said) > MOST:
        raise Problem(f"There are {len(said)} different answers here, and this takes up to {MOST}. If they are measurements, choose “Numbers” under Options.")
    numbers = all(not isinstance(x, str) for x, _ in said.values())
    order = ratings.in_order(tuple(w for _, w in said.values()))
    if numbers:
        keys = sorted(said, key=lambda key: said[key][0])
    else:
        place = {w: i for i, w in enumerate(ratings.sort_words([w for _, w in said.values()]))}
        keys = sorted(said, key=lambda key: place[said[key][1]])
    at = {key: i for i, key in enumerate(keys)}
    X = np.column_stack([c.map(at).fillna(-1).to_numpy(dtype="int64") for c in columns])
    return X, [said[key][1] for key in keys], len(keys) > 2 and (numbers and order_known or order is not None and not order.beside), [plain_code(said[key][0]) for key in keys], another


def _categories(ctx, res: Result, names: list[str], o) -> None:
    X, said, ordered, held, another = _answers(ctx, names, ctx.frame(names, drop=False))
    r, k = len(names), len(said)
    judged = (X >= 0).sum(axis=1)
    every = X[judged == r]
    n = len(every)
    if not n:
        raise Problem("No case has a value for all of these.")
    if n < 2:
        raise Problem("Fewer than two cases have an answer from every one of these. Take out the one with the most gaps and look again.")
    if not any(set(a[a >= 0]) & set(b[b >= 0]) for a, b in combinations(X.T, 2)):
        raise Problem(f"No answer is used by more than one of these: {in_a_line([f'“{x}”' for x in said])}. They may be answers to different questions, or the same answers written in different ways.")
    counts = np.stack([(X == j).sum(axis=1) for j in range(k)], axis=1)
    whole = np.stack([(every == j).sum(axis=1) for j in range(k)], axis=1)
    alike = int((whole.max(axis=1) == r).sum())
    pair_share = float((whole * (whole - 1)).sum() / (n * r * (r - 1)))
    rows = [{"measure": "Every one gave the same answer" if r > 2 else "Gave the same answer", "value": f"{100 * alike / n:.1f}%"}]
    if r > 2:
        rows.append({"measure": "Two picked at random gave the same answer", "value": f"{100 * pair_share:.1f}%"})
    figure = lambda name, got: {"measure": name, "value": fmt_num(got["value"], 3), "lo": got["lo"], "hi": got["hi"]}
    if r == 2:
        kappa = cohen(every[:, 0], every[:, 1], k)
        rows.append(figure("Cohen's kappa", kappa))
        if ordered:
            weighted = cohen(every[:, 0], every[:, 1], k, "linear")
            rows += [figure("Weighted kappa (linear)", weighted), figure("Weighted kappa (quadratic)", cohen(every[:, 0], every[:, 1], k, "quadratic"))]
    else:
        kappa = fleiss(whole)
        rows.append(figure("Fleiss' kappa", kappa))
    of_two = int((judged >= 2).sum())
    rows.append(figure(f"Krippendorff's alpha{' (answers in order)' if ordered else ''}", krippendorff(counts, ordered)))
    share = whole.sum(axis=0) / whole.sum()
    res.table("Agreement", [col("measure", "", "text"), col("value", "Value", "text"), col("lo", "95% CI from"), col("hi", "to")], rows,
              [f"{n:,} cases with an answer from {'both' if r == 2 else f'all {r}'}." + (f" Krippendorff's alpha uses the {of_two:,} with an answer from two or more." if of_two > n else ""),
               "Kappa and alpha are 1 where everybody always agrees, and 0 where they agree no more than chance would have them." if kappa["value"] == kappa["value"] else "",
               "A weighted kappa counts answers one step apart as nearer than answers further apart." if ordered and r == 2 else ""])

    given = whole.sum(axis=0)
    same = np.divide(100.0 * (whole * (whole - 1)).sum(axis=0), given * (r - 1), out=np.full(k, np.nan), where=given > 0)
    use = [j for j in range(k) if given[j]]
    cols = [col("answer", "Answer", "text"), *[col(f"r{i}", ctx.short(v, 30), "int") for i, v in enumerate(names[:10])], col("same", "The other said the same" if r == 2 else "Another said the same", "pct")]
    res.table("Each answer", cols, [{"answer": said[j], **{f"r{i}": int((every[:, i] == j).sum()) for i in range(min(r, 10))}, "same": float(same[j])} for j in use],
              [f"How often each gave each answer, and, where one of them gave it, how often {'the other' if r == 2 else 'another picked at random'} did too."])
    pairs = []
    if r > 2:
        for a, b in combinations(range(r), 2):
            both = X[(X[:, a] >= 0) & (X[:, b] >= 0)]
            if len(both) >= 2:
                pairs.append({"pair": f"{ctx.short(names[a], 40)} and {ctx.short(names[b], 40)}", "n": len(both), "same": 100 * float((both[:, a] == both[:, b]).mean()), "kappa": cohen(both[:, a], both[:, b], k)["value"]})
        res.table("Each two of them", [col("pair", "", "text"), col("n", "Cases", "int"), col("same", "Same answer", "pct"), col("kappa", "Cohen's kappa")], pairs[:200], ["The first 200 pairs are listed." if len(pairs) > 200 else ""])

    who = f"{ctx.short(names[0], 40)} and {ctx.short(names[1], 40)}" if r == 2 else f"All {r}"
    main = weighted if r == 2 and ordered else kappa
    called = "weighted kappa" if r == 2 and ordered else "Cohen's kappa" if r == 2 else "Fleiss' kappa"
    text = f"{who} gave the same answer for {fmt_n(alike)} of the {fmt_n(n)} cases ({100 * alike / n:.0f}%)."
    chance_share = 100 * float((share ** 2).sum()) if r > 2 else 100 * float(sum((every[:, 0] == j).mean() * (every[:, 1] == j).mean() for j in range(k)))
    if main["value"] != main["value"]:
        text += " They gave one answer and no other, so nothing here says whether they could tell the cases apart."
        res.notice("Kappa and alpha compare agreement with what chance would give. Only one answer was ever given, so there is no such figure.")
    else:
        level = in_words(main["value"], KAPPA_WORDS)
        by_chance = f"Two picked at random agreed {100 * pair_share:.0f}% of the time, where chance alone would give about {chance_share:.0f}%" if r > 2 else f"Chance alone would give about {chance_share:.0f}%"
        text += f" {by_chance}, so this is {level} agreement." if main["value"] > 0 else f" {by_chance}, so they agree no more than chance would have them."
        if alike / n >= 0.8 and main["value"] < 0.6 and share.max() >= 0.8:
            res.notice(f"Kappa is low although they mostly gave the same answer, because {100 * share.max():.0f}% of the answers were “{said[int(share.argmax())]}”: two people who gave it to nearly everything would agree as often without looking. "
                       "Look at how often they agreed on the rarer answers, under Each answer.")
    if r == 2 and alike < n:
        grid = np.zeros((k, k))
        np.add.at(grid, (every[:, 0], every[:, 1]), 1)
        off = grid + grid.T
        off[np.tril_indices(k)] = 0
        i, j = np.unravel_index(int(off.argmax()), off.shape)
        if k > 2 and off[i, j] > 1 and off[i, j] >= 0.5 * (n - alike):
            text += f" Most of the {fmt_n(n - alike)} they differed on were “{said[i]}” to one and “{said[j]}” to the other."
    elif pairs and len(pairs) > 1:
        best, worst = max(pairs, key=lambda x: x["same"]), min(pairs, key=lambda x: x["same"])
        if best["same"] - worst["same"] >= 10:
            text += f" {best['pair']} agreed most often ({best['same']:.0f}%), {worst['pair']} least ({worst['same']:.0f}%)."
    res.plain(text)
    interval = f" (95% CI {fmt_num(main['lo'])} to {fmt_num(main['hi'])})" if main["lo"] == main["lo"] else ""
    res.sentence(f"{who} gave the same answer for {100 * alike / n:.1f}% of {n:,} cases" + (f", {called} = {fmt_num(main['value'])}{interval}, {in_words(main['value'], KAPPA_WORDS)} agreement." if main["value"] == main["value"] else "."))
    if o["chart"]:
        if r == 2:
            grid = [[int(((every[:, 0] == i) & (every[:, 1] == j)).sum()) for j in range(k)] for i in range(k)]
            res.chart(told(heat_chart("Who said what of the same cases", said, said, grid, lo=0.0, hi=float(max(map(max, grid))), decimals=0, sequential=True, x_label=ctx.short(names[1]), y_label=ctx.short(names[0])),
                           headline=f"The two gave the same answer for {100 * alike / n:.0f}% of the cases",
                           description=f"A grid with a row for each answer from {ctx.short(names[0], 40)} and a column for each from {ctx.short(names[1], 40)}, with the number of cases in each cell. Those the two agreed on lie on the diagonal: {alike:,} of {n:,}.", n=n))
        else:
            top, low = max(use, key=lambda j: same[j]), min(use, key=lambda j: same[j])
            res.chart(told(bar_chart("Where one gave this answer, how often another did", [said[j] for j in use], [{"name": "% who said the same", "values": [float(same[j]) for j in use]}], y_label="% who said the same", suffix="%"),
                           headline=f"They agreed most on “{said[top]}” and least on “{said[low]}”" if same[top] - same[low] >= 5 else f"They agreed about as often on every answer, near {100 * pair_share:.0f}%",
                           description="A bar for each answer: of the times one of them gave it, the percentage in which another did too. " + ", ".join(f"{said[j]} {same[j]:.0f}%" for j in use[:12]) + ".", n=n))
    a, b = names[:2]
    res.code = ctx.code_intro(names, respelt=another) + (
        f"from statsmodels.stats.inter_rater import cohens_kappa\nd = df[[{a!r}, {b!r}]].dropna()\nanswers = {held!r}\n"
        f"grid = pd.crosstab(d[{a!r}], d[{b!r}]).reindex(index=answers, columns=answers, fill_value=0)\nprint(cohens_kappa(grid))\n"
        + ("print(cohens_kappa(grid, wt='linear'))\nprint(cohens_kappa(grid, wt='quadratic'))\n" if ordered else "") if r == 2 else
        f"from statsmodels.stats.inter_rater import aggregate_raters, fleiss_kappa\nd = df[{names!r}].dropna()\ncounts, answers = aggregate_raters(d.astype(str).to_numpy())\nprint(fleiss_kappa(counts))\n")


# ---------------------------------------------------------------- numbers

def icc(X: np.ndarray) -> dict:
    """Intraclass correlations from a table of things by raters (McGraw and
    Wong 1996): how much of the differences between single readings is real
    difference between things. a: for agreement, so that a rater who reads
    high counts against it; c: for the same order and spacing only; 1: of
    one rater; k: of the average of them all."""
    n, k = X.shape
    whole = X.mean()
    ms_r = k * float(((X.mean(axis=1) - whole) ** 2).sum()) / (n - 1)
    ms_c = n * float(((X.mean(axis=0) - whole) ** 2).sum()) / (k - 1)
    left = X - X.mean(axis=1, keepdims=True) - X.mean(axis=0, keepdims=True) + whole
    df_e = (n - 1) * (k - 1)
    ms_e = float((left ** 2).sum()) / df_e
    out = {"ms_r": ms_r, "ms_c": ms_c, "ms_e": ms_e, "sw": math.sqrt(float(((X - X.mean(axis=1, keepdims=True)) ** 2).sum()) / (n * (k - 1)))}
    of_all = lambda r: k * r / (1 + (k - 1) * r) if r == r and 1 + (k - 1) * r else math.nan
    a1 = (ms_r - ms_e) / (ms_r + (k - 1) * ms_e + k * (ms_c - ms_e) / n)
    c1 = (ms_r - ms_e) / (ms_r + (k - 1) * ms_e)
    if ms_e <= 1e-12 * max(ms_r, 1e-300):               # they differ by the same amount every time, or not at all
        a_lo = a_hi = c_lo = c_hi = math.nan
    else:
        g = k * a1 / (n * (1 - a1))
        h = 1 + k * a1 * (n - 1) / (n * (1 - a1))
        v = (g * ms_c + h * ms_e) ** 2 / ((g * ms_c) ** 2 / (k - 1) + (h * ms_e) ** 2 / df_e)
        up, down = float(stats.f.ppf(0.975, n - 1, v)), float(stats.f.ppf(0.975, v, n - 1))
        rest = k * ms_c + (k * n - k - n) * ms_e
        a_lo, a_hi = n * (ms_r - up * ms_e) / (up * rest + n * ms_r), n * (down * ms_r - ms_e) / (rest + n * down * ms_r)
        f = ms_r / ms_e
        f_lo, f_hi = f / float(stats.f.ppf(0.975, n - 1, df_e)), f * float(stats.f.ppf(0.975, df_e, n - 1))
        c_lo, c_hi = (f_lo - 1) / (f_lo + k - 1), (f_hi - 1) / (f_hi + k - 1)
    out.update(a1=(a1, a_lo, a_hi), ak=tuple(map(of_all, (a1, a_lo, a_hi))), c1=(c1, c_lo, c_hi), ck=tuple(map(of_all, (c1, c_lo, c_hi))))
    return out


def _numbers(ctx, res: Result, names: list[str], o) -> None:
    df = ctx.frame(names, numeric=names)
    X = df[names].to_numpy(dtype="float64")
    n, k = X.shape
    if not n:
        raise Problem("No case has a value for all of these.")
    if n < 3:
        raise Problem("Fewer than three cases have a number from every one of these.")
    if not X.mean(axis=1).std() > 0 or not X.std() > 0:
        raise Problem("Every case has the same reading, so there is nothing to tell apart.")
    got = icc(X)
    shown = [ctx.short(v, 40) for v in names]
    line = lambda name, key: {"kind": name, "value": got[key][0], "lo": got[key][1], "hi": got[key][2]}
    res.table("Intraclass correlation", [col("kind", "", "text"), col("value", "ICC", "num3"), col("lo", "95% CI from", "num3"), col("hi", "to", "num3")],
              [line("One reading, for agreement: ICC(A,1)", "a1"), line(f"The average of the {k}, for agreement: ICC(A,{k})", "ak"), line("One reading, for consistency: ICC(C,1)", "c1"), line(f"The average of the {k}, for consistency: ICC(C,{k})", "ck")],
              [f"{n:,} cases with {'both' if k == 2 else f'all {k}'}.", "For agreement, one that reads higher than the rest counts against it. For consistency it does not, so long as it is higher by the same amount each time.",
               "The rest of the way to 1 is how far readings of the same thing differ, beside how far the things themselves do."])
    means = X.mean(axis=0)
    a1, lo, hi = got["a1"]
    level = in_words(a1, ICC_WORDS)
    middle = X.mean(axis=1)
    interval = f" (95% CI {fmt_num(lo, 3)} to {fmt_num(hi, 3)})" if lo == lo else ""
    if k == 2:
        d = X[:, 0] - X[:, 1]
        bias, sd = float(d.mean()), float(d.std(ddof=1))
        t = float(stats.t.ppf(0.975, n - 1))
        half, wide = t * sd / math.sqrt(n), t * sd * math.sqrt(1 / n + 1.959964 ** 2 / (2 * (n - 1)))
        low, high = bias - 1.959964 * sd, bias + 1.959964 * sd
        res.table(f"The gap: {shown[0]} less {shown[1]}", [col("what", "", "text"), col("value", "Value"), col("lo", "95% CI from"), col("hi", "to")],
                  [{"what": "Average gap (bias)", "value": bias, "lo": bias - half, "hi": bias + half}, {"what": "Lower limit of agreement", "value": low, "lo": low - wide, "hi": low + wide},
                   {"what": "Upper limit of agreement", "value": high, "lo": high - wide, "hi": high + wide}, {"what": "Std. deviation of the gaps", "value": sd}],
                  ["About 95 in 100 gaps lie between the two limits, if the gaps are spread like a bell curve (Bland and Altman)."])
        p = float(stats.ttest_1samp(d, 0).pvalue) if sd > 0 else 0.0
        (first, second), much = all_said(shown)
        if sd == 0 and bias == 0:
            text = f"{first} and {second} are the same for all {fmt_n(n)} cases."
        elif sd == 0:
            text = f"{first} is {much(abs(bias))} {'higher' if bias > 0 else 'lower'} than {second} for every one of the {fmt_n(n)} cases."
        else:
            text = (f"{first} read {much(abs(bias))} {'higher' if bias > 0 else 'lower'} than {second} on average. " if p < 0.05 else f"Neither {first} nor {second} read clearly higher than the other. ")
            text += f"For about 95 in 100 cases, {first} would be between {_beside(low, much)} and {_beside(high, much)} {second}. Whether that is close enough is for you to judge."
        res.plain(text)
        res.sentence(f"The average gap between {shown[0]} and {shown[1]} was {fmt_num(bias)} (95% limits of agreement {fmt_num(low)} to {fmt_num(high)}, n = {n:,}). The intraclass correlation for agreement was {fmt_num(a1, 3)}{interval}, {level}.")
        if n >= 20 and sd > 0:
            grows = stats.spearmanr(np.abs(d - bias), middle)
            if grows.pvalue < 0.01 and grows.statistic > 0.3:
                res.notice("The gaps grow with the size of the reading, so one pair of limits is too wide for small readings and too narrow for large ones. If all the readings are above 0, take the log of each first, with Compute a variable under Change, and the limits become a ratio.")
        if o["chart"]:
            ends = [float(middle.min()), float(middle.max())]
            flat = lambda name, y: {"name": name, "points": [[ends[0], y], [ends[1], y]]}
            res.chart(told(scatter_chart("The gap between the two against their average", middle, d, x_label=f"Average of {shown[0]} and {shown[1]}", y_label=f"{shown[0]} less {shown[1]}",
                                         lines=[flat("Average gap", bias), flat("Upper limit of agreement", high), flat("Lower limit of agreement", low)]),
                           headline=f"{first} reads {much(abs(bias))} {'higher' if bias > 0 else 'lower'} on average, give or take {much(1.959964 * sd)}" if p < 0.05 else f"The two differ by up to about {much(max(abs(low), abs(high)))}, neither clearly higher",
                           description=f"A point for each of {n:,} cases: its average reading across, and {shown[0]} less {shown[1]} up. The average gap is {fmt_num(bias)}, with limits of agreement at {fmt_num(low)} and {fmt_num(high)}, and {int(((d < low) | (d > high)).sum()):,} cases lie outside them.", n=n))
    else:
        res.table("Each of them", [col("name", "", "text"), col("mean", "Mean"), col("sd", "Std. deviation"), col("off", "Above or below the average of all")],
                  [{"name": shown[i], "mean": float(means[i]), "sd": float(X[:, i].std(ddof=1)), "off": float(means[i] - means.mean())} for i in range(k)], [])
        sw = got["sw"]
        res.table("Readings of the same case", [col("sw", "Std. deviation within a case"), col("repeat", "Two would differ by less than this, 95 times in 100"), col("cv", "Within a case, as % of the mean", "pct")],
                  [{"sw": sw, "repeat": 1.959964 * math.sqrt(2) * sw, "cv": 100 * sw / float(X.mean()) if X.min() >= 0 and X.mean() > 0 else None}], [])
        f = got["ms_c"] / got["ms_e"] if got["ms_e"] > 0 else math.inf
        p = float(stats.f.sf(f, k - 1, (n - 1) * (k - 1)))
        top, bottom = int(means.argmax()), int(means.argmin())
        text = f"Two readings of the same case would differ by less than {fmt_num(1.959964 * math.sqrt(2) * sw)} about 95 times in 100. " if sw > 0 else f"All {k} are the same for every case. "
        text += f"{'Almost all' if a1 >= 0.995 else f'About {100 * max(0.0, a1):.0f}%'} of the difference between single readings is real difference between the cases, which is {level} agreement."
        if p < 0.05 and means[top] > means[bottom]:
            text += f" {shown[top]} read highest on average ({fmt_num(means[top])}) and {shown[bottom]} lowest ({fmt_num(means[bottom])}), by more than chance would easily give."
        res.plain(text)
        res.sentence(f"The intraclass correlation for agreement between the {k} was {fmt_num(a1, 3)}{interval}, {level} (n = {n:,} cases). The averages {'differed' if p < 0.05 else 'did not differ'} between them, F({k - 1}, {(n - 1) * (k - 1)}) = {fmt_num(f)}, {fmt_p(p)}.")
        if o["chart"]:
            who = np.tile(np.arange(k), n)
            res.chart(told(scatter_chart("Each reading against the average for its case", np.repeat(middle, k), (X - middle[:, None]).ravel(), x_label="Average for the case", y_label="Above or below that average", groups=who, group_names=shown,
                                         lines=[{"name": "The case's average", "points": [[float(middle.min()), 0.0], [float(middle.max()), 0.0]]}]),
                           headline=f"{shown[top]} reads highest and {shown[bottom]} lowest" if p < 0.05 and means[top] > means[bottom] else f"No one of the {k} reads clearly higher than the rest",
                           description=f"A point for each of the {k} readings of {n:,} cases: the case's average across, and how far the reading is above or below it up. The furthest is {fmt_num(float(np.abs(X - middle[:, None]).max()))} away.", n=n))
    res.code = ctx.code_intro(names) + (f"d = df[{names!r}].dropna()\n" + (
        f"gap = d[{names[0]!r}] - d[{names[1]!r}]\nprint('Average gap', gap.mean(), 'limits', gap.mean() - 1.96 * gap.std(), gap.mean() + 1.96 * gap.std())\n" if k == 2 else "")
        + "n, k = d.shape\nx = d.to_numpy(dtype=float)\nrows, cols = x.mean(axis=1, keepdims=True), x.mean(axis=0, keepdims=True)\n"
          "ms_r = k * ((rows - x.mean()) ** 2).sum() / (n - 1)\nms_c = n * ((cols - x.mean()) ** 2).sum() / (k - 1)\nms_e = ((x - rows - cols + x.mean()) ** 2).sum() / ((n - 1) * (k - 1))\n"
          "print('ICC(A,1)', (ms_r - ms_e) / (ms_r + (k - 1) * ms_e + k * (ms_c - ms_e) / n))\n")


def as_numbers(ctx, names: list[str], o) -> bool:
    return o["kind"] == "numbers" or o["kind"] == "auto" and are_numbers([ctx.var(v) for v in names])


def are_numbers(raters: list[dict]) -> bool:
    """Whether what they gave is measured. The marks out of ten of three
    judges are, as an 8 beside a 7 is close: how often three gave the very same
    mark would call them at odds."""
    if any(v["type"] != "number" for v in raters):
        return False
    marks = len(raters) > 2 and all(v.get("measure") == "ordinal" and not v.get("values") for v in raters) and max((v.get("stats") or {}).get("distinct", 0) for v in raters) >= 7
    return marks or any(v.get("measure") == "scale" for v in raters)


def _beside(gap: float, much=fmt_num) -> str:
    return f"{much(abs(gap))} {'above' if gap >= 0 else 'below'}"


@procedure(
    "agreement", "scale", "Agreement between raters", "Do two or more people, methods or readings of the same things agree?",
    slots=[Slot("raters", "The raters, methods or readings", types=("number", "text"), min=2, max=30, hint="One variable for each, with a row for each thing they judged or measured")],
    options=[Opt("kind", "What they gave", "select", "auto", (("auto", "Whichever the variables hold"), ("categories", "Answers: the same or not"), ("numbers", "Numbers: how far apart"))), Opt("chart", "Chart", "check", True)],
    weights="ignored",
    about="For answers, how often they agreed, Cohen's kappa (weighted as well where the answers have an order) or Fleiss' kappa for three or more, and Krippendorff's alpha. For numbers, intraclass correlations, and for two of them the average gap and the limits of agreement of a Bland-Altman plot.",
)
def agreement(ctx, slots, o):
    names = list(dict.fromkeys(slots["raters"]))
    if len(names) < 2:
        raise Problem("Choose two or more different variables: one for each rater, method or reading.")
    kinds = {ctx.var(v)["type"] for v in names}
    if len(kinds) > 1:
        raise Problem("Some of these are text and some are numbers, so no answer to one could match an answer to another.")
    numbers = as_numbers(ctx, names, o)
    if numbers and kinds != {"number"}:
        raise Problem("These are text, so there is no telling how far apart they are. Choose “Answers” under Options.")
    res = Result("Agreement between raters")
    (_numbers if numbers else _categories)(ctx, res, names, o)
    return res
