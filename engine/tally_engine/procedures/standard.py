# SPDX-License-Identifier: Apache-2.0
"""Yes or no to each of many things: the checks of an audit, an inspection or
a checklist. One line for each with its share of yes, and whether that comes
up to a standard, where ten tables of two lines each would say it worse."""
from __future__ import annotations

import re

import numpy as np

from .. import survey
from ..datasets import Problem, text_key
from ..happened import yes_of
from ..models import holm
from ..ratings import no_answer
from ..results import Result, col, dot_chart, fmt_num, fmt_p, in_a_line, listed, significant, told
from . import WEIGHT_COL as W, Opt, Slot, procedure
from .describe import CAT, SMALL_BASE, logit_ci, proportion_ci, small_base_notice, weights_note
from .overview import answers_test

MOST = 100                  # questions in one table
MOST_GROUPS = 8
MOST_DOTS = 40
CLOSE = "Too close to say"
A_YES = re.compile(r"(yes|y|true|1|✓|✔|✅|☑|√|x|(fully )?met|pass(ed)?|achieved|(fully )?complian(t|ce)|complied|done|completed?|present|satisfactory|in place|ok|correct|ticked|checked)[.!]?")


_NOT_LOOKED_AT = re.compile(r"(not|un)[ -]?(assessed|inspected|observed|seen|tested|checked|examined|audited|scored)[.]?")


def answers_and_none(words: set[str]) -> tuple[set[str], set[str]]:
    """The answers among these words (as text_key has them), and those that are
    none: not applicable, not known, or not looked at where a yes and a no stand beside it."""
    given = {w for w in words if not no_answer(w)}
    looked = {w for w in given if not _NOT_LOOKED_AT.fullmatch(w)}
    if len(looked) > 1:
        given = looked
    return given, words - given


def the_yes_of(words: set[str]) -> set[str]:
    """Which of the answers, as text_key has them, are the yes; none where nothing says."""
    if words == {"1", "2"}:         # which is which is not said: 1 for a yes and 2 for a no, or groups 1 and 2
        return set()
    plain = {w for w in words if A_YES.fullmatch(w)}
    if plain or len(words) != 2:
        return plain
    pair = sorted(words)
    at = yes_of(pair)
    return set() if at is None else {pair[at]}


def said_yes(ctx, names: list[str]) -> tuple[dict, dict, set[str], str]:
    """For each question the cases that answered it, each as yes or not:
    ({question: frame with "yes"}, the answers that are none, the words that
    are a yes, and how it is written)."""
    frames, beside, words = {}, {}, {}
    for n in names:
        df = ctx.frame([n], drop=False)
        df = df[df[n].notna()]
        word = {x: ctx.vlabel(n, x) for x in df[n].unique()}
        frames[n] = df.assign(_said=df[n].map({x: text_key(w) for x, w in word.items()}).astype(object))
        words.update({text_key(w): w for w in word.values()})
    given, none = answers_and_none(set(words))
    for n, df in frames.items():
        if out := sorted(words[w] for w in set(df["_said"]) & none):
            beside[n] = out
        frames[n] = df[df["_said"].isin(given)]
    words = {w: said for w, said in words.items() if w in given}
    yes = the_yes_of(set(words))
    if not yes:
        raise Problem("None of the answers to these questions is a yes, so there is nothing to count. This is for questions answered Yes or No, Met or Not met, or 1 and 0."
                      + (f" These hold {in_a_line([f'“{w}”' for w in sorted(words.values())])}." if words else ""))
    for n, df in frames.items():
        if len(df) and not set(df["_said"]) & yes and len(set(df["_said"])) > 2:
            raise Problem(f"{ctx.short(n)} is not a yes or no question: its answers are {in_a_line([f'“{words[w]}”' for w in sorted(set(df['_said']))])}. Leave it out of this one.")
    return {n: df.assign(yes=df["_said"].isin(yes)) for n, df in frames.items()}, beside, yes, next(words[w] for w in sorted(yes))


def share(ctx, df) -> tuple[float, float, float]:
    """The percentage of yes and its 95% interval: Wilson's, or with a weight the logit one."""
    y, w = df["yes"].to_numpy(dtype=float), df[W].to_numpy(dtype="float64")
    if ctx.weighted:
        p, se = survey.mean_se(y, ctx.w(df))[:2]
        lo, hi = logit_ci(p, se, survey.design_df(ctx.w(df)))
    else:
        p = float((y * w).sum() / w.sum())
        lo, hi = proportion_ci(float((y * w).sum()), float(w.sum()))
    return 100 * p, 100 * lo, 100 * hi


@procedure(
    "yes_share", "describe", "Share saying yes", "How many said yes to each of these, and does each come up to a standard?",
    slots=[Slot("vars", "Yes or no questions", types=("number", "text"), max=MOST, hint="Such as the checks of an audit, an inspection or a checklist"),
           Slot("by", "Compare groups", measures=CAT, types=("number", "text"), min=0, max=1)],
    options=[
        Opt("target", "Standard to come up to (%)", "number", None, min=0, max=100, hint="Such as 90, where nine in ten should be a yes. Left empty, none is set"),
        Opt("order", "Order of the questions", "select", "listed", (("listed", "As you listed them"), ("low", "The lowest share first"), ("high", "The highest share first"))),
        Opt("chart", "Chart", "check", True),
    ],
    about="One table with a line for each question: how many said yes, out of how many answered, the percentage and its 95% interval. Name a standard, such as 90%, and it says which questions come up to it. Answers such as N/A are left out question by question. With groups, a second table sets them side by side and says whether they differ.",
)
def yes_share(ctx, slots, o):
    names, by = slots["vars"], (slots["by"] or [None])[0]
    if by in names:
        raise Problem(f"{ctx.short(by)} is one of the questions as well as the groups. Choose another variable for the groups.")
    res = Result("Share saying yes")
    stem = ctx.asked_of(names)
    frames, beside, yes, word = said_yes(ctx, names)
    said = {w for df in frames.values() for w in df["_said"].unique()}
    if empty := [ctx.short(n) for n in names if not len(frames[n])]:
        res.notice(f"Nobody answered {in_a_line(empty)}, so {'it is' if len(empty) == 1 else 'they are'} left out.", "warn")
    target = o["target"]
    rows = []
    for n in names:
        df = frames[n]
        if not len(df):
            continue
        pct, lo, hi = share(ctx, df)
        rows.append({"question": ctx.label(n), "yes": int(df["yes"].sum()), "n": len(df), "pct": pct, "lo": lo, "hi": hi, "_name": n,
                     "met": "" if target is None else "Met" if pct >= target - 1e-9 else "Below" if hi < target else CLOSE})
    if not rows:
        raise Problem("None of these questions has an answer.")
    if o["order"] != "listed":
        rows.sort(key=lambda r: r["pct"], reverse=o["order"] == "high")
    if beside:
        res.notice(f"Left out as no answer: {in_a_line(list(dict.fromkeys(f'“{w}”' for none in beside.values() for w in none)))}. Each share is of the cases that a question was answered for.")
    if len(said) == 1:
        res.notice(f"The only answer here is “{word}”, so every share is of nothing but that. If a blank means no, fill the blanks in first (Data, Change, Recode values).", "warn")
    if small := [r for r in rows if r["n"] < SMALL_BASE]:
        res.notice(f"Fewer than {SMALL_BASE} cases answered {in_a_line([ctx.short(r['_name'], 50) for r in small])}. A share of so few is uncertain, as its interval shows.", "warn")

    fig = lambda v: f"{fmt_num(v, 1 if target is not None and v < target and fmt_num(v, 0) == fmt_num(target, 0) else 0)}%"      # 89.6% is no 90%
    short = lambda r: ctx.short(r["_name"], 60)
    low, high = min(rows, key=lambda r: r["pct"]), max(rows, key=lambda r: r["pct"])
    met, under = [r for r in rows if r["met"] == "Met"], [r for r in rows if r["met"] in ("Below", CLOSE)]
    lead = f"{stem.rstrip('.:')}: " if stem else ""
    if target is not None:
        sure = [r for r in under if r["met"] == "Below"]
        worst = sorted(under, key=lambda r: r["pct"])
        if not under:
            res.plain(f"{lead}{'All ' + str(len(rows)) + ' come' if len(rows) > 1 else 'This comes'} up to the standard of {fmt_num(target, 0)}%.{f' The lowest is {short(low)}, at {fig(low['pct'])}.' if len(rows) > 1 else ''}")
        else:
            res.plain(f"{lead}{len(met)} of {len(rows)} {'comes' if len(met) == 1 else 'come'} up to the standard of {fmt_num(target, 0)}%. Furthest below it: {in_a_line([f'{short(r)} ({fig(r['pct'])})' for r in worst[:3]])}."
                      + (f" With so few cases, {'all of those below' if not sure and len(under) > 1 else 'that' if not sure else f'{len(under) - len(sure)} of the {len(under)} below'} could be under it by chance." if len(sure) < len(under) else ""))
    elif len(rows) > 1:
        res.plain(f"{lead}“{word}” was most common for {short(high)} ({fig(high['pct'])}) and least for {short(low)} ({fig(low['pct'])}).")
    else:
        res.plain(f"{lead}{rows[0]['yes']:,} of {rows[0]['n']:,} answered “{word}” for {short(low)}, which is {fig(low['pct'])}.")
    res.table(f"Share answering “{word}”", [col("question", stem or "Question", "text"), col("yes", word, "int"), col("n", "Answered", "int"), col("pct", "Share", "pct"), col("lo", "95% CI from", "pct"), col("hi", "to", "pct")]
              + ([col("met", f"Standard of {fmt_num(target, 0)}%", "text")] if target is not None else []),
              [{k: v for k, v in r.items() if k[0] != "_" and (k != "met" or target is not None)} for r in rows],
              [f"“{CLOSE}” is a share under the standard, with an interval that reaches it." if any(r["met"] == CLOSE for r in rows) else "",
               weights_note(ctx, max(r["n"] for r in rows), what="percentages are weighted") if ctx.weighted else ""])
    if o["chart"]:
        shown = rows if len(rows) <= MOST_DOTS else sorted(rows, key=lambda r: r["pct"])[:MOST_DOTS]
        res.chart(told(dot_chart(f"{stem or 'Share answering'}{'' if stem else f' “{word}”'} (% with 95% interval)", [{"label": ctx.short(r["_name"], 60), "est": r["pct"], "lo": r["lo"], "hi": r["hi"]} for r in shown],
                                 x_label=f"% “{word}”", decimals=0, **({"ref": {"value": target, "label": f"Standard, {fmt_num(target, 0)}%"}} if target is not None else {})),
                       (f"{len(met)} of {len(rows)} come up to {fmt_num(target, 0)}%" if len(met) != 1 else f"1 of {len(rows)} comes up to {fmt_num(target, 0)}%") if target is not None
                       else f"{short(low)} has the lowest share, {fig(low['pct'])}" if len(rows) > 1 else f"{fig(low['pct'])} answered “{word}”",
                       f"The share answering “{word}”, a dot with its 95% interval for each question: " + listed([(short(r), r["pct"]) for r in shown], most=8, suffix="%", decimals=0) + (f" The line is at the standard, {fmt_num(target, 0)}%." if target is not None else ""),
                       n=max(r["n"] for r in rows)))
    if by:
        in_groups(ctx, res, by, rows, frames, stem, target)
    res.code = script(ctx, [r["_name"] for r in rows], frames, by)
    return res


def in_groups(ctx, res, by: str, rows: list[dict], frames: dict, stem: str, target) -> None:
    """The same shares in each group, and whether the groups differ."""
    held = {}
    for r in rows:
        both = ctx.frame([r["_name"], by])
        held[r["_name"]] = frames[r["_name"]].loc[lambda d: d.index.isin(both.index)].assign(_by=both[by])
    import pandas as pd

    groups = ctx.levels(by, pd.concat([d["_by"] for d in held.values()], ignore_index=True))
    title = ctx.short(by)
    if len(groups) < 2:
        res.notice(f"{title} has {'one group' if groups else 'no group'} here, so there is nothing to set side by side.")
        return
    if len(groups) > MOST_GROUPS:
        raise Problem(f"{title} has {len(groups)} groups here, and this sets up to {MOST_GROUPS} side by side. Merge some of them first (Data, Change, Recode values).")
    heads = ctx.level_labels(by, groups)
    small_base_notice(res, ctx, by, heads, [max(int((d["_by"] == g).sum()) for d in held.values()) for g in groups])
    out = []
    for r in rows:
        d = held[r["_name"]]
        line = {"question": r["question"], "_name": r["_name"]}
        for i, g in enumerate(groups):
            here = d[d["_by"] == g]
            line[f"g{i}"] = share(ctx, here)[0] if len(here) else None
        line["p"] = answers_test(ctx, d["yes"].to_numpy(dtype=int), pd.Categorical(d["_by"], groups).codes, len(groups), ctx.w(d))[0]
        out.append(line)
    tested = [x for x in out if x["p"] == x["p"]]
    for x, p in zip(tested, holm([x["p"] for x in tested])):
        x["p"] = p
    many = len(tested) > 1
    res.table(f"The share in each group of {title}", [col("question", stem or "Question", "text"), *(col(f"g{i}", h, "pct") for i, h in enumerate(heads)), col("p", "p, corrected" if many else "p", "p")],
              [{k: v for k, v in x.items() if k[0] != "_"} for x in out],
              [f"Each p is from {'the Rao-Scott test' if ctx.weighted else 'a chi-square test, or Fisher’s exact test where a table of two groups has few cases'} of whether the groups differ" + (f", corrected by Holm's method for the {len(tested)} questions." if many else ".")])
    sure = sorted((x for x in tested if significant(x["p"])), key=lambda x: x["p"])
    if sure:
        x = sure[0]
        said = sorted(((heads[i], x[f"g{i}"]) for i in range(len(groups)) if x[f"g{i}"] is not None), key=lambda v: -v[1])
        res.sentence((f"The groups of {title} differ on {len(sure)} of {len(tested)} by more than chance would easily give. The clearest is " if many else f"The groups of {title} differ on ")
                     + f"{ctx.short(x['_name'], 60)}: {fmt_num(said[0][1], 0)}% in “{said[0][0]}” against {fmt_num(said[-1][1], 0)}% in “{said[-1][0]}”, {fmt_p(x['p'])}.")
    else:
        res.sentence(f"The groups of {title} do not differ on {'any of these' if len(out) > 1 else 'this'} by more than chance could give." if tested else f"There is no test between the groups of {title}: everybody gave one answer.")


def script(ctx, names: list[str], frames: dict, by: str | None) -> str:
    """The shares in pandas."""
    out = []
    for n in names:
        df = frames[n]
        yes = [x for x in df.loc[df["yes"], n].unique()]
        kept = sorted(df[n].unique().tolist(), key=str)
        out.append(f"d = df[df[{n!r}].isin({kept!r})]\nyes = d[{n!r}].isin({yes!r})")
        if ctx.weighted:
            out.append(f"print({n!r}, (yes * d[{ctx.weight!r}]).sum() / d[{ctx.weight!r}].sum() * 100)")
        else:
            out.append(f"print({n!r}, yes.sum(), len(yes), yes.mean() * 100)")
        if by:
            out.append(f"print((yes * d[{ctx.weight!r}]).groupby(d[{by!r}]).sum() / d.groupby({by!r})[{ctx.weight!r}].sum() * 100)" if ctx.weighted else f"print(yes.groupby(d[{by!r}]).mean() * 100)")
    return ctx.code_intro(names + ([by] if by else [])) + "\n".join(out) + "\n"
