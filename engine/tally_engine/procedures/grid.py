"""Question grid: a set of questions that share the same answers, such as
statements rated from "Strongly disagree" to "Strongly agree", in one table
and one chart, for everyone and for each group."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
from scipy import stats

from .. import survey
from ..datasets import Problem, missing_mask
from ..models import holm
from ..results import Result, bar_chart, col, diverging_chart, fmt_n, fmt_num, fmt_p, heat_chart, listed, significant, told
from . import WEIGHT_COL as W, Opt, Slot, procedure
from .compare import oneway_anova, weighted_test
from .describe import CAT, chi_square_table, describe_numbers, ends_missing, logit_ci, proportion_ci, scale_words, shared_answers, small_base_notice, weights_note

MOST_GROUPS = 12
TAKE = {"one": 1, "two": 2, "three": 3}


def together(labels: list[str]) -> str:
    """Several answers in a row, as a heading has them."""
    return labels[0] if len(labels) == 1 else f"{labels[0]} or {labels[1]}" if len(labels) == 2 else f"{labels[0]} to {labels[-1]}"


def share_test(ctx, high: np.ndarray, group: np.ndarray, G: int, w) -> float:
    """Whether the share of high answers differs between the groups: the
    same test Crosstabs gives a table of two rows. NaN when there is none."""
    counts = np.zeros((2, G))
    np.add.at(counts, (high.astype(int), group), 1.0)
    here = np.flatnonzero(counts.sum(axis=0) > 0)
    if len(here) < 2 or not np.all(counts.sum(axis=1) > 0):
        return float("nan")
    if ctx.weighted:
        place = {g: i for i, g in enumerate(here)}
        return survey.rao_scott(None, high.astype(int), np.array([place[g] for g in group]), w, 2, len(here))["p"]
    chi = chi_square_table(counts[:, here])
    if len(here) == 2 and (chi["expected"] < 5).any():
        return float(stats.fisher_exact(counts[:, here])[1])
    return chi["p"]


def mean_test(ctx, df, name: str, by: str, groups: int) -> float:
    """Whether the mean answer differs between the groups: the test Means gives."""
    if groups < 2 or df[name].nunique() < 2 or len(df) <= groups:
        return float("nan")
    if ctx.weighted:
        try:
            return weighted_test(ctx, df, name, by)[2][3]
        except Problem:
            return float("nan")
    return float(oneway_anova(df[name].to_numpy(dtype="float64"), df[by].to_numpy(), None)["p"])


@procedure(
    "question_grid", "describe", "Question grid", "How did people answer a set of questions that share the same answers?",
    slots=[Slot("vars", "Questions with the same answers", max=60, hint="Such as statements rated from “Strongly disagree” to “Strongly agree”"),
           Slot("by", "Compare groups (optional)", measures=CAT, types=("number", "text"), min=0, most=MOST_GROUPS)],
    options=[
        Opt("nets", "Add up", "select", "middle", (("middle", "The answers above the middle, and those below it"), ("one", "The highest answer and the lowest"), ("two", "The highest two and the lowest two"),
                                                   ("three", "The highest three and the lowest three"))),
        Opt("mean", "Mean and standard deviation of the answers' codes", "check", True),
        Opt("ci", "95% confidence interval for the share of high answers", "check", False),
        Opt("order", "Order of the questions", "select", "listed", (("listed", "As you listed them"), ("high", "Most high answers first"))),
        Opt("compare", "Compare the groups by", "select", "share", (("share", "Their share of high answers"), ("mean", "Their mean answer"), ("both", "Both"))),
        Opt("chart", "Charts", "check", True),
    ],
    about="One table with a line for each question and a column for each answer, the high and low answers added up, and one chart centred on the middle answer. With groups, a second table sets them side by side for every question.",
)
def question_grid(ctx, slots, o):
    names, by = slots["vars"], (slots["by"] or [None])[0]
    res = Result("Question grid")
    counted = ctx.counted_codes(names)              # the file's base is everyone asked: marked codes stay in the percentages
    frames = {name: ctx.frame([name], codes=[name] if name in counted else []) for name in names}
    empty = [n for n in names if not len(frames[n])]
    for n in empty:
        res.notice(f"{n} has no valid values.", "warn")
    names = [n for n in names if n not in empty]
    if not names:
        raise Problem("None of these questions has an answer.")
    marked = {n: missing_mask(frames[n][n], ctx.var(n)).to_numpy(dtype=bool) if n in counted else np.zeros(len(frames[n]), dtype=bool) for n in names}
    codes, labels = shared_answers(ctx, {n: list(frames[n][n][~marked[n]].unique()) for n in names})
    k = len(codes)
    if k < 2:
        raise Problem("Everyone gave the same answer to these questions, so there is nothing to set side by side.")
    for n in names:
        gone = ends_missing(ctx, n, list(frames[n][n][~marked[n]].unique()), codes)
        if gone:
            res.notice(f"Nobody answered {' or '.join(f'{c:g}' for c in gone)} to {ctx.short(n)}, and it has no label there. If it was never offered, its answers are not the same as the others', so leave it out.", "warn")
    aside: dict[str, set] = {}                      # each marked answer's words, and its code in the questions that have it
    for n in names:
        for c in sorted(frames[n][n][marked[n]].unique()):
            aside.setdefault(ctx.vlabel(n, c), set()).add((n, float(c)))
    take = k // 2 if o["nets"] == "middle" else TAKE[o["nets"]]
    if 2 * take > k:
        take = k // 2
        res.notice(f"With {k} answers, the high and low ones are the {'highest and the lowest' if take == 1 else f'highest {take} and lowest {take}'}: any more would count an answer twice.")
    high, low = codes[-take:], codes[:take]
    high_words, low_words = together(labels[-take:]), together(labels[:take])

    # -- everyone
    rows = []
    for name in names:
        df, x = frames[name], frames[name][name].to_numpy(dtype="float64")
        w, own = df[W].to_numpy(dtype="float64"), ~marked[name]
        row = {"question": ctx.label(name), "n": len(df), "_name": name}
        for j, c in enumerate(codes):
            row[f"a{j}"] = 100 * float(w[own & (x == c)].sum()) / w.sum()
        for j, (_, where) in enumerate(aside.items()):
            mine = [c for n, c in where if n == name]
            row[f"m{j}"] = 100 * float(w[~own & np.isin(x, mine)].sum()) / w.sum()
        top = own & np.isin(x, high)
        row["high"], row["low"] = 100 * float(w[top].sum()) / w.sum(), 100 * float(w[own & np.isin(x, low)].sum()) / w.sum()
        if o["ci"]:
            if ctx.weighted:
                wv = ctx.w(df)
                p, se = survey.mean_se(top.astype("float64"), wv)
                lo, hi = logit_ci(p, se, survey.design_df(wv))
            else:
                lo, hi = proportion_ci(float(top.sum()), len(df))
            row.update(lo=100 * lo, hi=100 * hi)
        if o["mean"] and own.any():
            d = describe_numbers(x[own], ctx.w(df[own]) if ctx.weighted else None)
            row.update(mean=d["mean"], sd=d["sd"])
        rows.append(row)
    if o["order"] == "high":
        rows.sort(key=lambda r: -r["high"])
        names = [r["_name"] for r in rows]
    cols = ([col("question", "Question", "text")] + [col(f"a{j}", l, "pct") for j, l in enumerate(labels)] + [col(f"m{j}", l, "pct") for j, l in enumerate(aside)]
            + ([col("low", f"Low: {low_words}", "pct"), col("high", f"High: {high_words}", "pct")] if take > 1 else [])
            + ([col("lo", "95% CI from", "pct"), col("hi", "to", "pct")] if o["ci"] else []) + ([col("mean", "Mean"), col("sd", "Std. deviation")] if o["mean"] else []) + [col("n", "Cases", "int")])
    whole = "of everyone asked" if counted else "of the cases with an answer to that question"
    codes_said = ", ".join(f"{l} = {c:g}" for l, c in zip(labels, codes)) if any(l != f"{c:g}" for l, c in zip(labels, codes)) else ""
    res.table("How each question was answered", cols, [{key: v for key, v in r.items() if key != "_name"} for r in rows],
              [f"Percentages are {whole}.", weights_note(ctx, max(r["n"] for r in rows), what="percentages, means and standard deviations are weighted"), ctx.base_note(names),
               f"The mean is of the codes ({codes_said}){', without the values marked as missing' if aside else ''}." if o["mean"] and codes_said else "",
               ("Intervals are for the high answers: " + ("made on the logit scale from linearised standard errors." if ctx.weighted else "Wilson's method.")) if o["ci"] else ""])
    ranked = sorted(((ctx.short(r["_name"]), r["high"]) for r in rows), key=lambda x: -x[1])
    (first, most), (last, least) = ranked[0], ranked[-1]
    if len(rows) > 1 and most > least:
        res.sentence(f"Of the {len(rows)} questions, “{first}” had the most answers of “{high_words}” ({fmt_num(most, 1)}%) and “{last}” the fewest ({fmt_num(least, 1)}%).")
    else:
        res.sentence(f"“{high_words}” made up {fmt_num(most, 1)}% of the answers to {f'“{first}”' if len(rows) == 1 else 'each question'}.")
    if o["chart"]:
        items = [(r["_name"], [r[f"a{j}"] for j in range(k)], r["n"]) for r in rows]
        about = scale_words([(ctx.short(n), v) for n, v, _ in items], labels)
        res.chart(told(diverging_chart(f"Answers to {'the ' + str(len(items)) + ' questions' if len(items) > 1 else ctx.short(items[0][0])}", labels, [{"name": ctx.label(n), "values": v, "n": c} for n, v, c in items],
                                       neutral=k // 2 if k % 2 else None, x_label="% of everyone asked" if counted else "% of cases with an answer"), n=max(r["n"] for r in rows), **about))
    if by:
        _by_group(ctx, res, names, by, o, counted, high, high_words, labels)
    listing = f"answers = df[{names!r}]\n"
    if ctx.weighted:
        listing += f"print(pd.DataFrame({{q: df.groupby(q)[{ctx.weight!r}].sum() / df.loc[df[q].notna(), {ctx.weight!r}].sum() for q in answers}}).mul(100).T)\n"
    else:
        listing += "print(answers.apply(lambda q: q.value_counts(normalize=True)).mul(100).T)\n"
    listing += f"print(answers.isin({[float(c) for c in high]!r}).where(answers.notna()).groupby(df[{by!r}]).mean().mul(100).T)  # high answers in each group{', before weighting' if ctx.weighted else ''}\n" if by else ""
    res.code = ctx.code_intro(names + ([by] if by else []), counted) + listing
    return res


def _by_group(ctx, res, names, by, o, counted, high, high_words, labels) -> None:
    """The groups of a variable side by side for every question."""
    frames = {}
    for name in names:
        frames[name] = ctx.frame([name, by], codes=[name] if name in counted else [])
    seen = ctx.levels(by, pd.Series(list({v for df in frames.values() for v in df[by].unique()})))
    G, title = len(seen), ctx.short(by)
    if G < 2:
        res.notice(f"{title} has {'only one group' if G else 'no group'} here, so there is nothing to compare.")
        return
    if G > MOST_GROUPS:
        raise Problem(f"{title} has {G} groups, and a grid has room for {MOST_GROUPS}. Recode it into fewer, or select the cases of some.")
    place, heads = {v: g for g, v in enumerate(seen)}, ctx.level_labels(by, seen)
    # Everyone in a group who answered any of the questions. A frequency weight repeats a case's row, and each repeat is a case.
    anyone = ctx.frame([*names, by], drop=False, codes=[n for n in names if n in counted]).dropna(subset=[by]).dropna(subset=names, how="all")
    cases = [int((anyone[by] == v).sum()) for v in seen]
    wanted = ("share", "mean") if o["compare"] == "both" else (o["compare"],)
    for what in wanted:
        rows, ps = [], []
        for name in names:
            df = frames[name]
            group = df[by].map(place).to_numpy(dtype=int)
            x, w = df[name].to_numpy(dtype="float64"), df[W].to_numpy(dtype="float64")
            # A question's own marked codes are in the base, and never a high answer or a number to average.
            own = ~missing_mask(df[name], ctx.var(name)).to_numpy(dtype=bool) if name in counted else np.ones(len(df), dtype=bool)
            if what == "mean":
                df, group, x, w = df[own], group[own], x[own], w[own]
            y = (own & np.isin(x, high)).astype("float64") if what == "share" else x
            size = np.bincount(group, weights=w, minlength=G)
            with np.errstate(divide="ignore", invalid="ignore"):
                each = np.bincount(group, weights=w * y, minlength=G) / size
            unit = 100 if what == "share" else 1
            rows.append({"question": ctx.label(name), **{f"g{g}": unit * float(v) for g, v in enumerate(each)}, "total": unit * float((w * y).sum() / w.sum()) if len(y) else float("nan")})
            ps.append(share_test(ctx, y == 1, group, G, ctx.w(df)) if what == "share" else mean_test(ctx, df, name, by, int((size > 0).sum())))
        tested = [i for i, p in enumerate(ps) if p == p]
        for i, p in zip(tested, holm([ps[i] for i in tested])):
            rows[i]["p"] = p
        fmt = "pct" if what == "share" else "num"
        named = f"High answers (“{high_words}”)" if what == "share" else "Mean answer"
        test = (("Rao and Scott's test" if ctx.weighted else "a chi-square test, or Fisher's exact test for two small groups") if what == "share"
                else "a Wald test on a weighted regression" if ctx.weighted else "a one-way analysis of variance")
        res.table(f"{named} by {title}", [col("question", "Question", "text")] + [col(f"g{g}", h, fmt) for g, h in enumerate(heads)] + [col("total", "Total", fmt), col("p", "p, corrected" if len(tested) > 1 else "p", "p")],
                  [*rows, {"question": "Cases in the group", "_format": "int", **{f"g{g}": n for g, n in enumerate(cases)}, "total": sum(cases), "_total": True}],
                  [f"Each p is from {test}" + (f", corrected by Holm's method for the {len(tested)} questions tested." if len(tested) > 1 else "."),
                   weights_note(ctx, sum(cases), what="percentages are weighted" if what == "share" else "means are weighted")], spanner=title)
        if what == wanted[0]:
            small_base_notice(res, ctx, by, heads, cases)
        sure = [i for i in tested if significant(rows[i]["p"])]
        thing = f"the share answering “{high_words}”" if what == "share" else "the mean answer"

        def ends(i):
            big = [g for g in range(G) if rows[i][f"g{g}"] == rows[i][f"g{g}"]]
            top, bottom = max(big, key=lambda g: rows[i][f"g{g}"]), min(big, key=lambda g: rows[i][f"g{g}"])
            return top, bottom, rows[i][f"g{top}"] - rows[i][f"g{bottom}"]

        def shown(v):
            return f"{fmt_num(v, 1)}%" if what == "share" else fmt_num(v, 2)
        if sure:
            i = max(sure, key=lambda i: ends(i)[2])
            top, bottom, _ = ends(i)
            example = f"“{ctx.short(names[i])}”: {shown(rows[i][f'g{top}'])} among “{heads[top]}” against {shown(rows[i][f'g{bottom}'])} among “{heads[bottom]}”"
            res.sentence((f"{thing[0].upper()}{thing[1:]} differed between the groups of {title} for {len(sure)} of the {len(tested)} questions tested. The widest gap was for {example}, {fmt_p(rows[i]['p'])}."
                          if len(names) > 1 else f"{thing[0].upper()}{thing[1:]} differed between the groups of {title}: {example}, {fmt_p(rows[i]['p'])}."))
        elif tested:
            res.sentence(f"No clear difference was found between the groups of {title} in {thing}" + (f", on any of the {len(tested)} questions tested." if len(tested) > 1 else f", {fmt_p(rows[tested[0]]['p'])}."))
        if not o["chart"]:
            continue
        questions = [ctx.short(n) for n in names]
        values = [[r[f"g{g}"] if r[f"g{g}"] == r[f"g{g}"] else None for g in range(G)] for r in rows]
        flat = [v for line in values for v in line if v is not None]
        words = (f"Differences by {title} on {len(sure)} of {len(tested)} questions" if len(sure) and len(names) > 1 else f"Answers to “{questions[0]}” differed by {title}" if sure
                 else f"No clear difference between the groups of {title}" if tested else f"{named} by {title}")
        described = (f"{thing[0].upper()}{thing[1:]} to {f'each of {len(names)} questions' if len(names) > 1 else f'“{questions[0]}”'}, for each of the {G} groups of {title}, from {shown(min(flat))} to {shown(max(flat))}. "
                     + " ".join(f"{q}: {listed([(h, v) for h, v in zip(heads, line) if v is not None], most=G, suffix='%' if what == 'share' else '', decimals=1 if what == 'share' else 2)}." for q, line in list(zip(questions, values))[:6]))
        if G <= 6 and G * len(names) <= 48:
            chart = bar_chart(f"{named} by {title}", questions, [{"name": h, "values": [line[g] for line in values]} for g, h in enumerate(heads)], y_label=f"% answering “{high_words}”" if what == "share" else "Mean answer",
                              horizontal=True, suffix="%" if what == "share" else "", decimals=1 if what == "share" else 2)
        else:
            chart = heat_chart(f"{named} by {title}", questions, heads, values, lo=0.0 if what == "share" else math.floor(min(flat)), hi=100.0 if what == "share" else math.ceil(max(flat)), decimals=0 if what == "share" else 2,
                               sequential=True, x_label=title)
        res.chart(told(chart, words, described, n=sum(cases)))
