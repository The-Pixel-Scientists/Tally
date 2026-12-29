"""Net score: the percentage of people who gave a high answer less the
percentage who gave a low one, as in "net agree" and the Net Promoter Score.

It is the mean of a score of 100 for a high answer, -100 for a low one and
nought for the rest, so its standard error, interval and tests are those of
a mean, and follow the weight and the sample design as a mean's do."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.oneway import anova_oneway

from .. import survey
from ..datasets import Problem, missing_mask
from ..models import holm
from ..ratings import WOULD_RECOMMEND, ends_in_words
from ..results import Result, bar_chart, chance, col, dot_chart, fmt_n, fmt_num, fmt_p, listed, significant, told
from . import WEIGHT_COL as W, Opt, Slot, procedure
from .compare import weighted_test
from .describe import CAT, SMALL_BASE, shared_answers, small_base_notice, weights_note
from .grid import together

MOST_GROUPS = 12
MOST_ROWS = 40                  # dots a chart has room for


def sides(codes: list[float], count: str) -> tuple[list[float], list[float]]:
    """The high answers and the low ones among a question's, lowest first."""
    if count == "promoters":
        return [c for c in codes if c >= 9], [c for c in codes if c <= 6]
    take = {"middle": len(codes) // 2, "one": 1, "two": 2}[count]
    take = min(take, len(codes) // 2)
    return codes[-take:], codes[:take]


def from_nought_to_ten(codes: list[float]) -> bool:
    return codes[0] == 0 and codes[-1] == 10 and all(c.is_integer() for c in codes)


def asked_to_recommend(said: str, codes: list[float], labels: list[str]) -> bool:
    """How likely are you to recommend us, with 60 answers and nobody who said
    0: a Net Promoter Score all the same, unless a label says it began at 1."""
    return bool(WOULD_RECOMMEND.search(said.replace("_", " "))) and ends_in_words(said) in (None, (0, 10)) and codes[0] >= 0 and 9 <= codes[-1] <= 10 and all(c.is_integer() for c in codes) and labels[0] == f"{codes[0]:g}"


def in_words(side: list[float], said: dict[float, str]) -> str:
    """The answers on one side, as a person says them: "Agree or Strongly
    agree", and by number where only some have a label, "0 (Not likely) to 6"."""
    if all(said[c] != f"{c:g}" for c in said):
        return together([said[c] for c in side])
    return together([f"{c:g}" if said[c] == f"{c:g}" else f"{c:g} ({said[c]})" for c in side])


def net_of(ctx, s: np.ndarray, w) -> tuple[float, float, float]:
    """The mean of a score with its 95% interval: a t interval, on the
    design's degrees of freedom with a weight on (R: confint of svymean)."""
    if ctx.weighted:
        m, se = survey.mean_se(s, w)
        free = survey.design_df(w)
    else:
        m, se, free = float(s.mean()), float(s.std(ddof=1) / math.sqrt(len(s))) if len(s) > 1 else math.nan, len(s) - 1
    if not (se == se and free > 0):
        return m, math.nan, math.nan
    half = float(stats.t.ppf(0.975, free)) * se
    return m, max(m - half, -100.0), min(m + half, 100.0)


def test_between(ctx, df, name: str, by: str) -> dict:
    """Whether the net score differs between the groups: Welch's F, as
    scores of -100, 0 and 100 seldom spread alike, or with a weight on a
    Wald test of a weighted regression. An empty line when nothing can be said."""
    if ctx.weighted:
        try:
            F, df1, df2, p = weighted_test(ctx, df.assign(**{name: df["_net"]}), name, by)[2]
        except Problem:
            return {}
    else:
        groups = [g.to_numpy() for _, g in df.groupby(by)["_net"]]
        if len(groups) < 2 or any(len(g) < 2 or g.std() == 0 for g in groups):
            return {}
        found = anova_oneway(groups, use_var="unequal", welch_correction=True)
        F, df1, df2, p = float(found.statistic), float(found.df_num), float(found.df_denom), float(found.pvalue)
    return {"F": F, "df1": df1, "df2": df2, "p": p} if p == p else {}


@procedure(
    "net_score", "describe", "Net score", "How far do the high answers outweigh the low ones?",
    slots=[Slot("vars", "Questions with ratings", measures=("ordinal", "scale"), max=30, hint="Such as “How likely are you to recommend us?” from 0 to 10, or how far people agree"),
           Slot("by", "Compare groups", measures=CAT, types=("number", "text"), min=0, most=MOST_GROUPS)],
    options=[
        Opt("count", "High and low answers are", "select", "auto", (("auto", "What suits each question"), ("promoters", "9 and 10, and 0 to 6 (Net Promoter Score)"), ("middle", "Those above and below the middle"),
                                                                    ("two", "The highest two and the lowest two"), ("one", "The highest and the lowest")),
            hint="What suits a question from 0 to 10 is the Net Promoter Score, and any other the answers above and below its middle"),
        Opt("best", "The best answer is", "select", "high", (("high", "The highest"), ("low", "The lowest, as when 1 is “Very good”"))),
        Opt("chart", "Chart of the scores, with 95% intervals", "check", True),
    ],
    about="The percentage who gave a high answer less the percentage who gave a low one, from -100 to 100: a Net Promoter Score, or net agreement. Each score has a 95% interval, and groups are set side by side and tested.",
)
def net_score(ctx, slots, o):
    by, res = (slots["by"] or [None])[0], Result("Net score")
    counted = ctx.counted_codes(slots["vars"])                  # with everyone asked as the base, a "don't know" is one of those in between
    questions, unsure = [], []
    for name in slots["vars"]:
        if ctx.var(name)["type"] != "number":
            raise Problem(f"{ctx.short(name)} holds text, and text has no order from low to high. Recode it into numbers first, under Data, Change.")
        kept = [name] if name in counted else []
        df = ctx.frame([name], codes=kept)
        x = df[name].to_numpy(dtype="float64")
        own = ~missing_mask(df[name], ctx.var(name)).to_numpy(dtype=bool) if kept else np.ones(len(df), dtype=bool)
        if not own.any():
            res.notice(f"{ctx.short(name)} has no answers here, so it is left out.", "warn")
            continue
        codes, labels = shared_answers(ctx, {name: list(np.unique(x[own]))})
        if len(codes) < 2:
            res.notice(f"Everyone gave the same answer to {ctx.short(name)}, and it has no labels to say what else they could have said, so it is left out.", "warn")
            continue
        count = o["count"] if o["count"] != "auto" else "promoters" if from_nought_to_ten(codes) or asked_to_recommend(f"{name} {ctx.label(name)}", codes, labels) else "middle"
        if count == "promoters" and not from_nought_to_ten(codes):
            if codes[0] < 0 or codes[-1] > 10 or codes[-1] < 9:
                raise Problem(f"{ctx.short(name)} has answers from {codes[0]:g} to {codes[-1]:g}, and a Net Promoter Score is for a question from 0 to 10. Choose another way to count, or leave it out.")
            res.notice(f"{ctx.short(name)} is counted as a question from 0 to 10, though its answers and labels here go from {codes[0]:g} to {codes[-1]:g}. If it went from 1 to 10, it is not a Net Promoter Score.", "warn")
        unsure += [name] if count != "promoters" and ends_in_words(ctx.label(name)) != (codes[0], codes[-1]) and any(label == f"{c:g}" for c, label in ((codes[0], labels[0]), (codes[-1], labels[-1]))) else []
        high, low = sides(codes, count)
        if count == "two" and len(high) < 2:
            res.notice(f"{ctx.short(name)} has {len(codes)} answers, so only the highest and the lowest are counted: two of each would count one twice.")
        said = dict(zip(codes, labels))
        words = [in_words(side, said) for side in (high, low)]
        if o["best"] == "low":
            high, low, words = low, high, words[::-1]
        found = {"name": name, "df": df, "split": ctx.frame([name, by], codes=kept) if by else None, "good": words[0], "bad": words[1], "high": high, "low": low}
        for part in (df, found["split"]):
            if part is not None:                    # a code marked as missing is on neither side: shared_answers leaves it out
                part["_net"] = 100.0 * part[name].isin(high) - 100.0 * part[name].isin(low)
        questions.append(found)
    if not questions:
        raise Problem("There are no answers here to take a net score of: choose a question that people answered.")

    if unsure:
        names = " and ".join(f"“{ctx.short(n)}”" for n in unsure) if len(unsure) < 3 else f"“{ctx.short(unsure[0])}” and {len(unsure) - 1} others"
        res.notice(f"{names} {'has' if len(unsure) == 1 else 'have'} no label at one or both ends, so the lowest and highest answers anybody in the file gave are taken as the ends of the scale. If people could choose lower or higher ones, label those answers first, under Data, Variables: where the middle falls depends on it.")

    def line(q, df) -> dict:
        s, w = df["_net"].to_numpy(), ctx.w(df) if ctx.weighted else df[W].to_numpy(dtype="float64")
        net, lo, hi = net_of(ctx, s, w)
        good, bad = (100 * float(np.sum(w * (s == side)) / np.sum(w)) for side in (100.0, -100.0))
        return {"good": good, "between": max(100 - good - bad, 0.0), "bad": bad, "net": net, "lo": lo, "hi": hi, "n": len(df)}

    whole = "of everyone asked" if counted else "of those with an answer"
    figures = [col("good", "% high" if o["best"] == "high" else "% low (best)", "pct"), col("between", "% between", "pct"), col("bad", "% low" if o["best"] == "high" else "% high (worst)", "pct"),
               col("net", "Net score", "num1"), col("lo", "95% CI from", "num1"), col("hi", "to", "num1"), col("n", "Cases", "int")]
    taken = {(q["good"], q["bad"]) for q in questions}
    notes = ([f"The net score is the % answering “{q['good']}” less the % answering “{q['bad']}”." for q in questions[:1]] if len(taken) == 1
             else [f"{ctx.short(q['name'])}: “{q['good']}” less “{q['bad']}”." for q in questions[:8]] + ([f"The other {len(questions) - 8} are counted in the same way."] if len(questions) > 8 else []))
    notes += [f"Percentages are {whole}.", "Intervals are for a mean of 100, 0 and -100" + (", from linearised standard errors." if ctx.weighted else ".")]
    rows = [{"question": ctx.label(q["name"]), **line(q, q["df"])} for q in questions]
    res.table("Net scores", [col("question", "Question", "text"), *figures], rows,
              [*notes, weights_note(ctx, max(r["n"] for r in rows), what="percentages and scores are weighted"), ctx.base_note([q["name"] for q in questions])])

    def said_of(r) -> str:
        return f"{signed(r['net'])}" + (f", 95% CI [{signed(r['lo'])}, {signed(r['hi'])}]" if r["lo"] == r["lo"] else "")

    order = sorted(range(len(rows)), key=lambda i: -rows[i]["net"])
    top, last = order[0], order[-1]
    if len(rows) == 1 or rows[top]["net"] == rows[last]["net"]:
        q, r = questions[0], rows[0]
        if len(rows) == 1 and not by:
            res.plain(f"{fmt_num(r['good'], 0)}% answered “{q['good']}” to “{ctx.short(q['name'])}”, and {fmt_num(r['bad'], 0)}% “{q['bad']}”. The one less the other is a net score of {signed(r['net'])}, on a scale from -100 to 100.")
        res.sentence(f"“{ctx.short(q['name'])}” had a net score of {said_of(r)}: {fmt_num(r['good'], 1)}% answered “{q['good']}” and {fmt_num(r['bad'], 1)}% “{q['bad']}”.")
    else:
        res.sentence(f"Of the {len(rows)} questions, “{ctx.short(questions[top]['name'])}” had the highest net score, {said_of(rows[top])}, and “{ctx.short(questions[last]['name'])}” the lowest, {said_of(rows[last])}.")
    if by:
        _groups(ctx, res, questions, rows, by, o, figures, line, said_of)
    elif o["chart"]:
        if len(rows) == 1:
            q, r = questions[0], rows[0]
            names = [f"High: {q['good']}", "Between", f"Low: {q['bad']}"] if o["best"] == "high" else [f"Best: {q['good']}", "Between", f"Worst: {q['bad']}"]
            chart = bar_chart(ctx.label(q["name"]), names, [{"name": "%", "values": [r["good"], r["between"], r["bad"]]}], y_label=f"% {whole}", horizontal=True, suffix="%")
            res.chart(told(chart, f"“{ctx.short(q['name'])}”: a net score of {signed(r['net'])}", f"Bars for the {'high' if o['best'] == 'high' else 'best'} answers ({fmt_num(r['good'], 1)}%), those between ({fmt_num(r['between'], 1)}%) and the {'low' if o['best'] == 'high' else 'worst'} ones ({fmt_num(r['bad'], 1)}%). The first less the last is the net score, {signed(r['net'])}.", n=r["n"]))
        else:
            chart = dot_chart("Net scores", [{"label": ctx.short(q["name"]), "est": r["net"], **ends(r), "n": r["n"]} for q, r in zip(questions, rows)], x_label="Net score", decimals=1, ref={"value": 0.0, "label": "As many high as low"})
            res.chart(told(chart, f"“{ctx.short(questions[top]['name'])}” had the highest net score, “{ctx.short(questions[last]['name'])}” the lowest" if rows[top]["net"] > rows[last]["net"] else "The questions have the same net score",
                           f"The net score of each question with its 95% interval: {listed([(ctx.short(questions[i]['name']), rows[i]['net']) for i in order], most=8, suffix='')}.", n=max(r["n"] for r in rows)))
    res.code = ctx.code_intro([*[q["name"] for q in questions], *([by] if by else [])], counted) + _sketch(ctx, questions, by, o)
    return res


def signed(v: float) -> str:
    """A score as it is said: with its sign, except nought."""
    text = fmt_num(v, 1)
    return text if v <= 0 or not float(text.replace(",", "")) else f"+{text}"


def ends(r: dict) -> dict:
    return {"lo": r["lo"], "hi": r["hi"]} if r["lo"] == r["lo"] else {"lo": r["net"], "hi": r["net"]}


def _groups(ctx, res, questions, whole, by, o, figures, line, said_of) -> None:
    """The groups of a variable side by side for each question, and the test between them."""
    seen = ctx.levels(by, pd.Series(list({v for q in questions for v in q["split"][by].unique()})))
    title = ctx.short(by)
    if len(seen) < 2:
        res.notice(f"{title} has {'only one group' if seen else 'no group'} here, so there is nothing to compare.")
        return
    if len(seen) > MOST_GROUPS:
        raise Problem(f"{title} has {len(seen)} groups; this takes up to {MOST_GROUPS}. Recode it into fewer, or select the cases of some.")
    heads = dict(zip(seen, ctx.level_labels(by, seen)))
    rows, tests, dots = [], [], []
    for q, all_ in zip(questions, whole):
        found = [(v, line(q, q["split"][q["split"][by] == v])) for v in seen if (q["split"][by] == v).any()]
        rows += [{"question": ctx.label(q["name"]), "group": heads[v], **r} for v, r in found]
        if len(found) > 1:
            tests.append({"_q": q, "_found": found, "question": ctx.label(q["name"]), **test_between(ctx, q["split"], q["name"], by)})
        dots.append((q, found))
    res.table(f"Net scores by {title}", [col("question", "Question", "text", merge=True), col("group", title, "text"), *figures], rows,
              [weights_note(ctx, sum(r["n"] for _, r in dots[0][1]), what="percentages and scores are weighted")])
    widest = max(dots, key=lambda d: len(d[1]))[1]
    small_base_notice(res, ctx, by, [heads[v] for v, _ in widest], [r["n"] for _, r in widest])
    sure = [t for t in tests if "p" in t]
    for t, p in zip(sure, holm([t["p"] for t in sure])):
        t["p_all"] = p
    if sure:
        res.table("Do the groups differ?", [col("question", "Question", "text"), col("F", "F"), col("df1", "df1", "int"), col("df2", "df2", "num1"), col("p", "p", "p"), *([col("p_all", "p, corrected", "p")] if len(sure) > 1 else [])],
                  [{k: v for k, v in t.items() if not k.startswith("_")} for t in sure],
                  ["With a weight on, a Wald test on a weighted regression of the scores." if ctx.weighted else "Welch's test on the scores, which does not take the groups to be spread alike.",
                   f"Corrected by Holm's method for the {len(sure)} questions tested." if len(sure) > 1 else ""])
    untested = [ctx.short(t["_q"]["name"]) for t in tests if "p" not in t]
    if untested:
        res.notice(f"There is no test for {', '.join(f'“{u}”' for u in untested[:5])}{f' and {len(untested) - 5} more' if len(untested) > 5 else ''}: in one of the groups there is a single case, or everybody is on the same side.")

    def gap(t):
        enough = [f for f in t["_found"] if f[1]["n"] >= SMALL_BASE]            # a handful of people is no headline
        among = enough if len(enough) > 1 else t["_found"]
        return max(among, key=lambda f: f[1]["net"]), min(among, key=lambda f: f[1]["net"]), len(among) < len(t["_found"])

    differ = [t for t in sure if significant(t["p_all"])]
    told_of = max(differ or sure, key=lambda t: gap(t)[0][1]["net"] - gap(t)[1][1]["net"], default=None)
    headline = f"Net scores by {title}"
    if told_of:
        (a, ra), (b, rb), some = gap(told_of)
        of_these = f"Of the groups with at least {SMALL_BASE} cases, the" if some else "The"
        example = f"{said_of(ra)}, among “{heads[a]}” and {said_of(rb)}, among “{heads[b]}”"
        which = f"“{ctx.short(told_of['_q']['name'])}”"
        res.plain(f"The net score of {which} was the same in every group{f' of at least {SMALL_BASE} cases' if some else ''}." if ra["net"] == rb["net"] else f"{of_these} net score of {which} was highest among “{heads[a]}” ({signed(ra['net'])}) and lowest among “{heads[b]}” ({signed(rb['net'])}). {chance(told_of['p_all'])}")
        if differ:
            res.sentence((f"The net scores differed between the groups of {title} for {len(differ)} of the {len(sure)} questions tested. The widest gap{f' between groups of at least {SMALL_BASE} cases' if some else ''} was for {which}: {example}, {fmt_p(told_of['p_all'])}." if len(sure) > 1
                          else f"The net score of {which} differed between the groups of {title}, {fmt_p(told_of['p_all'])}: {example}{f', the furthest apart of the groups with at least {SMALL_BASE} cases' if some else ''}."))
            headline = f"The net scores differ between the groups of {title}" if some else f"{which}: highest among “{heads[a]}”, lowest among “{heads[b]}”"
        else:
            res.sentence(f"No clear difference was found between the groups of {title}" + (f" on any of the {len(sure)} questions tested." if len(sure) > 1 else f" in the net score of {which}, {fmt_p(told_of['p_all'])}."))
            headline = f"No clear difference in net score between the groups of {title}"
    if not o["chart"]:
        return
    if sum(len(f) for _, f in dots) > MOST_ROWS:
        res.notice(f"The chart would need {sum(len(f) for _, f in dots)} lines, more than can be read, so there is none. Choose fewer questions for one.")
        return
    one = len(dots) == 1
    lines = [{"label": heads[v] if one else f"{ctx.short(q['name'], 30)}: {heads[v]}", "est": r["net"], **ends(r), "n": r["n"]} for q, f in dots for v, r in f]
    res.chart(told(dot_chart(f"Net score of {ctx.short(dots[0][0]['name'])} by {title}" if one else f"Net scores by {title}", lines, x_label="Net score", decimals=1, ref={"value": 0.0, "label": "As many high as low"}), headline,
                   f"The net score of each group of {title} with its 95% interval" + ("" if one else f", for each of {len(dots)} questions") + f": {listed([(d['label'], d['est']) for d in lines], most=8, suffix='')}.",
                   n=sum(r["n"] for _, r in dots[0][1])))


def _sketch(ctx, questions, by, o) -> str:
    out = ["# 100 for a high answer, -100 for a low one, and nought between: the mean is the net score"]
    for q in questions:
        name = q["name"]
        out.append(f"net = (100.0 * df[{name!r}].isin({q['high']!r}) - 100.0 * df[{name!r}].isin({q['low']!r})).where(df[{name!r}].notna())")
        mean = f"(net * df[{ctx.weight!r}]).sum() / df.loc[net.notna(), {ctx.weight!r}].sum()" if ctx.weighted else "net.mean()"
        out.append(f"print({name!r}, {mean})")
        if by and not ctx.weighted:
            out.append(f"print(net.groupby(df[{by!r}]).mean())")
    return "\n".join(out) + "\n"
