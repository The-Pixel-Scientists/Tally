"""Summary table: everything about the cases in one table, averages for the
numbers and percentages for the groups, for everyone and for each group side
by side. A report, a paper and a trial all begin with one."""

from __future__ import annotations

import math

import numpy as np
from scipy import stats

from .. import survey
from ..datasets import Problem, code_key
from ..models import holm
from ..results import Result, bar_chart, col, fmt_n, fmt_num, fmt_p, in_a_line, significant, told, yes_chart
from . import WEIGHT_COL as W, Opt, Slot, procedure
from .describe import CAT, chi_square_table, describe_numbers, small_base_notice, the_yes, too_large, weights_note
from .grid import mean_test

MOST_GROUPS = 12
MOST_ANSWERS = 15       # to a question before the rarest are put together
MANY_POINTS = 7         # points of a rating past which an average says more than a share for each
SKEWED = 1.0            # skewness past which a few far-out cases pull the average


def answers_test(ctx, codes: np.ndarray, group: np.ndarray, G: int, w) -> tuple[float, str]:
    """Whether the answers differ between the groups, by the test Crosstabs
    gives, and which test that was. NaN when there is none."""
    seen, row = np.unique(codes, return_inverse=True)
    here, column = np.unique(group, return_inverse=True)
    if len(seen) < 2 or len(here) < 2:
        return float("nan"), ""
    if ctx.weighted:
        return survey.rao_scott(None, row, column, w, len(seen), len(here))["p"], "answers"
    counts = np.zeros((len(seen), len(here)))
    np.add.at(counts, (row, column), 1.0)
    chi = chi_square_table(counts)
    if counts.shape == (2, 2) and (chi["expected"] < 5).any():
        return float(stats.fisher_exact(counts)[1]), "fisher"
    return chi["p"], "sparse" if (chi["expected"] < 5).mean() > 0.2 else "answers"


def runs_on(x: np.ndarray) -> bool:
    """Whether numbers only count the cases (1001, 1002, 1003 and so on), so
    that an average of them says nothing."""
    return len(x) >= 20 and len(np.unique(x)) == len(x) and bool((x % 1 == 0).all()) and x.max() - x.min() < 1.5 * len(x)


def as_number(var: dict, points: int, ratings: str) -> bool:
    """Whether a variable is told as an average, and not as a share for each answer."""
    if var["type"] != "number" or var.get("measure") == "nominal":
        return False
    return var.get("measure") != "ordinal" or ratings == "average" or ratings == "fit" and points > MANY_POINTS


def by_median(numbers: str, d: dict) -> bool:
    """Whether a number is told by its median: when asked, or when a few cases far from the rest pull its mean."""
    skew = d.get("skew", float("nan"))
    return numbers == "median" or numbers == "fit" and skew == skew and abs(skew) > SKEWED


def day(d) -> str:
    return f"{d.day} {d:%b %Y}"


def places(d: dict) -> int:
    """How many decimals say something about figures that spread this far."""
    spread = d.get("sd") or 0
    return 0 if spread >= 100 else 1 if spread >= 1 else 2 if spread >= 0.1 or spread <= 0 else min(12, 1 - math.floor(math.log10(spread)))


def number_words(d: dict, middle: bool, decimals: int) -> str:
    if not d["n"]:
        return "–"
    if middle:
        return f"{fmt_num(d['median'], decimals)} ({fmt_num(d['q1'], decimals)} to {fmt_num(d['q3'], decimals)})"
    return f"{fmt_num(d['mean'], decimals)} ({fmt_num(d['sd'], decimals)})" if d["n"] > 1 else fmt_num(d["mean"], decimals)


def most_apart(ctx, t: dict, by: str, heads: list[str], n: int) -> dict:
    """The chart of the one thing that differs most between the groups."""
    name, b, d = ctx.short(t["name"], 40), ctx.short(by, 30), t["drawn"]
    sure = significant(t["p"])
    if "answers" in d:
        chart = bar_chart(f"{name}, by {b}", d["answers"], [{"name": h, "values": v} for h, v in zip(heads, d["values"])], x_label=name, y_label="% of each group", suffix="%", decimals=0, horizontal=len(d["answers"]) > 5)
        if (yes := the_yes(d["answers"])) is not None:
            chart = yes_chart(chart, d["answers"][yes], heads, [v[yes] for v in d["values"]])
    else:
        chart = bar_chart(f"{d['what']} {name}, by {b}", heads, [{"name": d["what"], "values": d["values"]}], x_label=b, y_label=f"{d['what']} {name}", decimals=d["decimals"], horizontal=len(heads) > 6)
    return told(chart, headline=f"{name} differs most between the groups of {b}" if sure else f"Nothing here clearly differs between the groups of {b}",
                description=(f"{name}, by {b}: of everything in the table, this differs most." if sure else f"{name}, by {b}: the nearest to a difference, and chance could give one as big."), n=n)


def ticked(ctx, names: list[str], frame) -> dict[str, tuple[str, str]]:
    """The answers to a tick all that apply question among these: {variable:
    (the question, the code that says it was chosen)}. Each is a line of its
    question, and how many did not choose it goes without saying."""
    out = {}
    for s in ctx.meta.get("sets") or []:
        mine = [n for n in names if n in s["vars"]]
        chosen = code_key(s.get("counted", 1))
        held = {n: {code_key(x) for x in frame[n].dropna().unique()} for n in mine}
        if s.get("kind") == "dichotomy" and len(mine) > 1 and len(both := set().union(*held.values())) == 2 and chosen in both and all(held.values()):
            out |= {n: (s.get("label") or s["name"], chosen) for n in mine if n not in out}
    return out


@procedure(
    "summary_table", "describe", "Summary table", "Who or what is in the data, all in one table?",
    slots=[Slot("vars", "What to describe", types=("number", "text", "date"), max=100, hint="Groups and numbers together"),
           Slot("by", "Side by side for each", measures=CAT, types=("number", "text"), min=0, most=MOST_GROUPS)],
    options=[
        Opt("numbers", "Numbers as", "select", "fit", (("fit", "Mean, or median where a few cases are far from the rest"), ("mean", "Mean (standard deviation)"), ("median", "Median (middle half)"))),
        Opt("ratings", "Answers in order as", "select", "fit", (("fit", "Percentages, or an average past 7 points"), ("share", "Percentages"), ("average", "An average"))),
        Opt("everyone", "A column for everyone, beside the groups", "check", True),
        Opt("test", "Compare the groups", "select", "holm", (("holm", "p, corrected for how many things are compared"), ("raw", "p for each on its own"), ("none", "No test"))),
        Opt("missing", "Say how many are missing", "check", True),
        Opt("chart", "Chart of what differs most between the groups", "check", True),
    ],
    about="One table with averages for numbers and percentages for groups, the way a report or a paper describes the people in it. With groups, each has a column of its own and a test of whether they differ.",
)
def summary_table(ctx, slots, o):
    names, by = [n for n in slots["vars"] if n not in slots["by"]], (slots["by"] or [None])[0]
    if not names:
        raise Problem("Choose something to describe besides the groups.")
    res = Result("Summary table")
    everyone = ctx.frame([*names, *([by] if by else [])], drop=False)
    lost = int(everyone[by].isna().sum()) if by else 0
    if by:
        everyone = everyone.dropna(subset=[by])
        levels = ctx.levels(by, everyone[by])
        if len(levels) < 2:
            raise Problem(f"{ctx.short(by)} has {'only one group' if levels else 'no group'} here, so there is nothing to set side by side.")
        if len(levels) > MOST_GROUPS:
            raise Problem(f"{ctx.short(by)} has {len(levels)} groups, and the table has room for {MOST_GROUPS}. Recode it into fewer, or select the cases of some.")
        heads = ctx.level_labels(by, levels)
        group = everyone[by].map({v: g for g, v in enumerate(levels)}).to_numpy(dtype=int)
    else:
        heads, group = [], np.zeros(len(everyone), dtype=int)
    if not len(everyone):
        raise Problem("No case has a value for these.")
    w_all, G = everyone[W].to_numpy(dtype="float64"), len(heads)
    sizes = [int((group == g).sum()) for g in range(G)]
    parts = [(f"g{g}", group == g) for g in range(G)] + ([("all", np.ones(len(everyone), dtype=bool))] if o["everyone"] or not by else [])

    counted = ctx.counted_codes(names)              # the file's base is everyone asked: marked codes stay in the percentages
    codes = ctx.frame([*names, *([by] if by else [])], drop=False, codes=counted) if counted else everyone
    codes = codes.dropna(subset=[by]) if by and counted else codes

    ticks = ticked(ctx, names, everyone)
    first = {q: next(n for n in names if ticks.get(n, ("",))[0] == q) for q, _ in ticks.values()}
    names = sorted(names, key=lambda n: names.index(first[ticks[n][0]] if n in ticks else n))          # the answers to one question stand together
    rows, tested, used, averaged, shared, apart, crowded, untested = [], [], set(), [], [], [], [], False
    chose: list[tuple[str, str, float]] = []
    left_blank: dict[str, dict[str, dict]] = {}              # of each tick all that apply question, who is missing from each answer
    for name in names:
        var, label = ctx.var(name), ctx.label(name)
        number = as_number(var, everyone[name].nunique(), o["ratings"])
        frame = everyone if number or name not in counted else codes
        have = frame[name].notna().to_numpy(dtype=bool)
        mine: list[dict] = []
        if not have.any():
            res.notice(f"{ctx.short(name)} has no valid values, so it is not in the table.", "warn")
            continue
        p, how, drawn = float("nan"), "", None
        if var["type"] == "date":
            days = {k: frame[name][have & at] for k, at in parts}
            mine.append({"what": "First to last", **{k: f"{day(s.min())} to {day(s.max())}" if len(s) else "–" for k, s in days.items()}})
        elif number:
            x = frame[name].to_numpy(dtype="float64", na_value=np.nan)
            if runs_on(x[have]):
                apart.append(name)
                continue
            each = {k: describe_numbers(x[have & at], ctx.w(frame[have & at]) if ctx.weighted else None) for k, at in parts}
            whole = each.get("all") or describe_numbers(x[have], ctx.w(frame[have]) if ctx.weighted else None)
            middle = by_median(o["numbers"], whole)
            decimals = places(whole)
            mine.append({"what": "Median (middle half)" if middle else "Mean (SD)", **{k: number_words(d, middle, decimals) for k, d in each.items()}})
            averaged.append((name, whole["median" if middle else "mean"], middle, decimals))
            used.add("median" if middle else "mean")
            drawn = {"what": "Median" if middle else "Mean", "values": [each[k]["median" if middle else "mean"] if each[k]["n"] else None for k, _ in parts if k != "all"], "decimals": decimals}
            if by and o["test"] != "none":
                kept = frame[have]
                if middle and ctx.weighted:
                    untested = True
                elif middle:
                    pieces = [x[have & at] for k, at in parts if k != "all" and (have & at).any()]
                    if len(pieces) > 1 and len(np.unique(x[have])) > 1:
                        p, how = float(stats.kruskal(*pieces)[1]), "ranks"
                else:
                    p, how = mean_test(ctx, kept, name, by, len(np.unique(group[have]))), "means"
        else:
            seen = ctx.levels(name, frame[name][have], most=len(frame))
            if var["type"] == "text" and len(seen) > MOST_ANSWERS and len(seen) >= 0.9 * have.sum():
                apart.append(name)
                continue
            place = {v: i for i, v in enumerate(seen)}
            code = np.full(len(frame), -1)
            code[have] = frame[name][have].map(place).to_numpy(dtype=int)
            weight = frame[W].to_numpy(dtype="float64")
            words = ctx.level_labels(name, seen)
            total = {k: weight[have & at].sum() for k, at in parts}
            order = list(range(len(seen)))
            if len(seen) > MOST_ANSWERS:
                size = np.bincount(code[have], minlength=len(seen))
                order = sorted(sorted(order, key=lambda i: -size[i])[:MOST_ANSWERS - 1])

            def cell(at, which) -> str:
                here = have & at & which
                return f"{fmt_n(int(here.sum()))} ({fmt_num(100 * weight[here].sum() / weight[have & at].sum(), 1)}%)" if (have & at).any() else "–"
            drawn = {"answers": [words[i] for i in order], "values": [[100 * weight[at & (code == i)].sum() / weight[have & at].sum() if (have & at).any() else None for i in order] for k, at in parts if k != "all"]}
            for i in [] if name in ticks else order:
                mine.append({"what": words[i], **{k: cell(at, code == i) for k, at in parts}})
            if name in ticks:
                yes = np.isin(code, [i for i, v in enumerate(seen) if code_key(v) == ticks[name][1]])
                mine.append({"what": label, **{k: cell(at, yes) for k, at in parts}})
                chose.append((name, ticks[name][0], 100 * float(weight[have & yes].sum() / max(weight[have].sum(), 1e-300))))
            if len(order) < len(seen):
                rest = ~np.isin(code, order)
                mine.append({"what": f"({len(seen) - len(order):,} other answers)", **{k: cell(at, rest) for k, at in parts}})
            share = np.bincount(code[have], weights=weight[have], minlength=len(seen)) / max(sum(weight[have]), 1e-300)
            if name not in ticks:
                shared.append((name, words[int(np.argmax(share))], 100 * float(share.max())))
            used.add("share")
            if by and o["test"] != "none" and too_large(len(seen), G):
                crowded.append(name)
            elif by and o["test"] != "none" and total:
                p, how = answers_test(ctx, code[have], group[have], G, ctx.w(frame[have]) if ctx.weighted else None)
        gone = {k: int((~have & at).sum()) for k, at in parts}
        if name in ticks:
            label = ticks[name][0]
            left_blank.setdefault(label, {})[name] = gone
            if len(left_blank[label]) == sum(1 for q, _ in ticks.values() if q == label) and o["missing"]:
                alike = len({tuple(g.values()) for g in left_blank[label].values()}) == 1
                for n, g in list(left_blank[label].items())[:1 if alike else None]:
                    if any(g.values()):
                        mine.append({"what": "Missing" if alike else f"Missing from {ctx.label(n)}", **{k: fmt_n(c) for k, c in g.items()}})
        elif o["missing"] and any(gone.values()):
            mine.append({"what": "Missing", **{k: fmt_n(n) for k, n in gone.items()}})
        mine = [{"name": label, **r} for r in mine]
        if p == p:
            tested.append({"name": name, "p": p, "row": mine[0], "drawn": drawn})
            used.add(how)
        rows += mine
    if apart:
        res.notice(f"{in_a_line([ctx.short(n) for n in apart])} {'is' if len(apart) == 1 else 'are'} not in the table: nearly every case has one of its own there.")
    if not rows:
        raise Problem("None of these can be put in a summary table: each has a different answer for nearly every case.")
    for t, p in zip(tested, holm([t["p"] for t in tested]) if o["test"] == "holm" else [t["p"] for t in tested]):
        t["p"] = t["row"]["p"] = float(p)

    top = [col(f"g{g}", f"{h} (n\u00a0=\u00a0{n:,})") for g, (h, n) in enumerate(zip(heads, sizes))]
    if parts[-1][0] == "all":
        top.append(col("all", f"Everyone (n\u00a0=\u00a0{len(everyone):,})"))
    fixed = o["test"] == "holm" and len(tested) > 1
    tests = {"means": "a Wald test on a weighted regression for means" if ctx.weighted else "a one-way analysis of variance for means", "ranks": "the Kruskal-Wallis test for medians",
             "answers": "Rao and Scott's test for percentages" if ctx.weighted else "a chi-square test for percentages", "fisher": "Fisher's exact test for two small groups"}
    if "sparse" in used:
        used.add("answers")
    res.table("Summary of the data" + (f" by {ctx.short(by)}" if by else ""), [col("name", "", "text", merge=True), col("what", "", "text"), *top, *([col("p", "p, corrected" if fixed else "p", "p")] if tested else [])], rows, [
        "Percentages are of the cases with an answer to that question, so without the missing ones." if "share" in used and not counted else "",
        f"More than one answer could be chosen to {in_a_line([f'“{q}”' for q in left_blank])}, so {'its' if len(left_blank) == 1 else 'their'} percentages may add to more than 100." if left_blank else "",
        "The middle half runs from the lower quartile to the upper one." + (" It stands where a few cases are far from the rest and would pull the mean." if o["numbers"] == "fit" else "") if "median" in used else "",
        weights_note(ctx, len(everyone), what="percentages, means and medians are weighted, and the numbers of cases are not"), ctx.base_note(names),
        ("Each p is from " + in_a_line([said for key, said in tests.items() if key in used]) + (f", corrected by Holm's method for the {len(tested)} things compared." if fixed else ".")) if tested else "",
        "The medians are not tested: the test for them takes no account of a weight." if untested else "",
        f"{in_a_line([ctx.short(n) for n in crowded])} {'has' if len(crowded) == 1 else 'have'} too many different answers to test." if crowded else "",
        "Some answers are so rare that the chi-square test is a rough one: more than a fifth of the counts it expects are under 5." if "sparse" in used else "",
        f"{lost:,} case{'' if lost == 1 else 's'} with no {ctx.short(by)} {'is' if lost == 1 else 'are'} left out." if lost else ""], **({"spanner": ctx.short(by)} if by else {}))
    if by and tested and o["chart"]:
        res.chart(most_apart(ctx, min(tested, key=lambda t: t["p"]), by, heads, len(everyone)))
    if by:
        small_base_notice(res, ctx, by, heads, sizes)

    sure = sorted((t for t in tested if significant(t["p"])), key=lambda t: t["p"])
    if tested:
        differ = in_a_line([ctx.short(t["name"], 40) for t in sure[:6]]) + (f" and {len(sure) - 6} more" if len(sure) > 6 else "")
        res.plain(f"Of the {fmt_n(len(tested))} things compared, {fmt_n(len(sure))} differ{'s' if len(sure) == 1 else ''} between the groups of {ctx.short(by, 40)} by more than chance would give: {differ}." if sure else
                  f"The groups of {ctx.short(by, 40)} differ on {'neither of the two' if len(tested) == 2 else f'none of the {fmt_n(len(tested))}'} things compared by more than chance could give." if len(tested) > 1 else
                  f"The groups of {ctx.short(by, 40)} do not differ on {ctx.short(tested[0]['name'], 40)} by more than chance could give.")
        res.sentence(f"The groups of {ctx.short(by)} {f'differed on {len(sure)}' if sure else 'did not differ significantly on any'} of the {len(tested)} compared" + (": " + "; ".join(f"{ctx.short(t['name'], 40)}, {fmt_p(t['p'])}" for t in sure[:6]) if sure else "") + ".")
    else:
        said = [f"“{word}” is the most common answer for {ctx.short(name, 40)} ({share:.0f}%)" for name, word, share in shared[:1]]
        if chose and not said:
            most = max((c for c in chose if c[1] == chose[0][1]), key=lambda c: c[2])
            said = [f"{ctx.short(most[0], 40)} was chosen most for “{most[1]}” ({most[2]:.0f}%)"]
        said += [f"{ctx.short(name, 40)} {'has its middle at' if middle else 'averages'} {fmt_num(value, d)}" for name, value, middle, d in averaged[:1]]
        res.plain(f"This describes {fmt_n(len(everyone))} cases" + (f" in {G} groups of {ctx.short(by, 40)}" if by else "") + ("." if not said else ". " + in_a_line(said)[0].upper() + in_a_line(said)[1:] + "."))
        res.sentence(f"{len(everyone):,} cases were described on {len({r['name'] for r in rows}):,} variable{'s' if len(names) > 1 else ''}" + (f", by {ctx.short(by)}" if by else "") + ".")
    numbers, others = [n for n, *_ in averaged], [n for n in names if n in {*(x for x, *_ in shared), *(x for x, *_ in chose)}]
    lines, grouped = [], f".groupby({by!r})" if by else ""
    if numbers:
        lines.append(f"print(df{grouped}[{numbers!r}].describe().T)")
    if others:
        lines += [f"for name in {others!r}:", f"    print(pd.crosstab(df[name], df[{by!r}], margins=True), pd.crosstab(df[name], df[{by!r}], normalize='columns').mul(100).round(1))" if by else
                  "    print(pd.DataFrame({'n': df[name].value_counts(), '%': df[name].value_counts(normalize=True).mul(100).round(1)}))"]
    if tested:
        means, medians = [n for n, _, middle, _ in averaged if not middle], [n for n, _, middle, _ in averaged if middle]
        lines += ["from scipy import stats", "p = {}"]
        for some, test in ((means, "f_oneway"), (medians if not ctx.weighted else [], "kruskal")):
            if some:
                lines += [f"for name in {some!r}:", f"    p[name] = stats.{test}(*[part.dropna() for _, part in df.groupby({by!r})[name]]).pvalue"]
        if others:
            lines += [f"for name in {others!r}:", f"    t = pd.crosstab(df[name], df[{by!r}])", "    chi = stats.chi2_contingency(t, correction=False)",
                      "    p[name] = stats.fisher_exact(t).pvalue if t.shape == (2, 2) and (chi.expected_freq < 5).any() else chi.pvalue"]
        lines += ["from statsmodels.stats.multitest import multipletests", "print(dict(zip(p, multipletests(list(p.values()), method='holm')[1])))"] if fixed else ["print(p)"]
    if ctx.weighted:
        res.unsaid.append("the weight")
    res.code = ctx.code_intro([*names, *([by] if by else [])], counted) + "\n".join(lines) + "\n"
    return res
