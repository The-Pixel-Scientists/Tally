"""Careless answers: people who gave the same answer all the way down a set
of questions, left most of it blank, or raced through it, and whether the
results change without them."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .. import survey
from ..datasets import Problem
from ..results import Result, bar_chart, col, fmt_n, fmt_num, histogram, told
from . import Opt, Slot, procedure
from .describe import weights_note
from .scale import against, can_tell

FEW_QUESTIONS = 6               # with fewer, honest people often give one answer to them all
PART = {"half": (1 / 2, "half"), "third": (1 / 3, "a third"), "quarter": (1 / 4, "a quarter")}


def longest_run(X: np.ndarray) -> np.ndarray:
    """For each row, the most times one answer was given in a row, going
    from question to question and passing over those left blank."""
    last, run, best = np.full(len(X), np.nan), np.zeros(len(X), dtype="int64"), np.zeros(len(X), dtype="int64")
    for x in X.T:
        here = ~np.isnan(x)
        run = np.where(here, np.where(x == last, run + 1, 1), run)
        last = np.where(here, x, last)
        best = np.maximum(best, run)
    return best


@procedure(
    "careless", "describe", "Careless answers", "Did some people answer without reading the questions?",
    slots=[Slot("vars", "Questions, in the order they were asked", min=3, max=200, hint="A long set with the same answers says most, such as statements rated from “Strongly disagree” to “Strongly agree”"),
           Slot("time", "Time taken", measures=("scale", "ordinal"), min=0, hint="How long each person took, in any unit")],
    options=[
        Opt("run", "Same answer in a row, at least", "number", None, min=2, max=200, hint="Left empty, only people who gave the same answer to every question"),
        Opt("blank", "Left unanswered, at least (%)", "number", 50, min=1, max=100),
        Opt("fast", "Time taken, less than", "select", "third", tuple((k, f"{words[0].upper()}{words[1:]} of the usual time") for k, (_, words) in PART.items()), hint="The usual time is the median. This counts only when a time is chosen."),
        Opt("save", "Save how many signs each case shows as a new variable", "check", False, hint="Then select the cases without any (Data, Change, Select cases) to run anything without them"),
        Opt("chart", "Chart of the longest run of the same answer", "check", True),
    ],
    about="Counts the signs people leave when they answer a survey without reading it: the same answer all the way down, most questions left blank, or far less time than others took. It then sets the average answers beside what they are without those people. Nobody is taken out of the file.",
    margins=False,
)
def careless(ctx, slots, o):
    names, time = slots["vars"], (slots["time"] or [None])[0]
    if time in names:
        raise Problem(f"{time} is both a question and the time taken. Take it out of one of them.")
    res, k = Result("Careless answers"), len(names)
    df = ctx.frame([*names, *([time] if time else [])], drop=False)
    n, X = len(df), df[names].to_numpy(dtype="float64")
    if not n:
        raise Problem("No cases are left to look at.")
    if np.isnan(X).all():
        raise Problem("None of these questions has an answer.")
    answered, longest = (~np.isnan(X)).sum(axis=1), longest_run(X)

    # -- the signs
    if o["run"] is None:
        # One answer to all they answered. Two or three answers out of many are a sign of the other kind.
        same, same_words = (longest == answered) & (answered >= max(3, k / 2)), "The same answer to every question"
    else:
        need = int(o["run"])
        if need > k:
            raise Problem(f"There are {k} questions, so nobody can give the same answer {need} times in a row.")
        same, same_words = longest >= need, f"The same answer {need} or more times in a row"
    blank = answered <= k * (1 - o["blank"] / 100) + 1e-9
    signs = [("same", same_words, same), ("blank", f"{o['blank']:g}% or more left unanswered", blank)]
    notes = ["Questions left blank, or answered with a value marked as missing, count as unanswered."]
    if time:
        took = df[time].to_numpy(dtype="float64")
        if np.isnan(took).all():
            raise Problem(f"{ctx.short(time)} has no values.")
        if np.nanmin(took) < 0:
            raise Problem(f"{ctx.short(time)} has values below nought, so it is not a time taken.")
        usual = float(np.nanmedian(took))
        part, part_words = PART[o["fast"]]
        cut = part * usual
        signs.append(("fast", f"Took less than {part_words} of the usual time", np.nan_to_num(took, nan=np.inf) < cut))
        notes.append(f"The usual time is the median, {fmt_num(usual)}, so the line is at {fmt_num(cut)}." + (f" {fmt_n(np.isnan(took).sum())} {'case has' if np.isnan(took).sum() == 1 else 'cases have'} no time." if np.isnan(took).any() else ""))
    count = np.sum([s for _, _, s in signs], axis=0)
    any_, several = count > 0, count > 1
    rows = [{"sign": words, "n": int(s.sum()), "pct": 100 * float(s.mean())} for _, words, s in signs]
    rows += [{"sign": "At least one of these", "n": int(any_.sum()), "pct": 100 * float(any_.mean()), "_total": True}, {"sign": "More than one", "n": int(several.sum()), "pct": 100 * float(several.mean())}]
    if ctx.weighted:
        notes.append("People are counted as they are here, without the weight.")
    told_of = [f"{fmt_n(r['n'])} {what}" for (key, _, _), r in zip(signs, rows) if r["n"]
               for what in [{"same": "gave the same answer to every question" if o["run"] is None else f"gave the same answer {int(o['run'])} or more times in a row",
                             "blank": f"left {o['blank']:g}% or more unanswered", "fast": f"took less than {PART[o['fast']][1]} of the usual time"}[key]]]
    if any_.any():
        listed = told_of[0] if len(told_of) == 1 else f"{', '.join(told_of[:-1])} and {told_of[-1]}"
        res.sentence(f"Of {fmt_n(n)} people, {fmt_n(any_.sum())} ({fmt_num(100 * any_.mean(), 1)}%) showed at least one sign of careless answers: {listed}." + (f" {fmt_n(several.sum())} showed more than one." if several.any() else ""))
        res.notice("A sign is not proof. Look at these people's answers before you leave them out, and say in your report how many you left out and why.")
    else:
        res.sentence(f"Nobody among the {fmt_n(n)} people showed any of these signs of careless answers.")

    res.table("Signs of careless answers", [col("sign", "", "text"), col("n", "People", "int"), col("pct", "% of all", "pct")], rows, [f"{fmt_n(n)} cases and {k} questions.", *notes])

    # -- how far the same answer throughout can be believed
    if same.any():
        if k < FEW_QUESTIONS and o["run"] is None:
            res.notice(f"{k} questions are few to judge by: honest people often give the same answer to them all.", "warn")
        whole = X[~np.isnan(X).any(axis=1)]
        spread = np.cov(whole, rowvar=False) if len(whole) > 2 else np.zeros((k, k))
        turned = against(spread, len(whole))
        if turned:
            res.notice(f"{_and([ctx.short(names[j]) for j in turned[:3]])}{f' and {len(turned) - 3} more' if len(turned) > 3 else ''} {'runs' if len(turned) == 1 else 'run'} against the other questions. Agreeing with them all is then hard to believe, unless the answer is the middle one.")
        elif o["run"] is None and not can_tell(spread, len(whole)):
            res.notice("Whether a question here is worded the other way round could not be checked: it takes 10 people who answered every one, and some difference between them on each. If none is, someone who is very content, or very unhappy, may give the same answer to them all and mean it.")
        elif o["run"] is None:
            res.notice("No question here is worded the other way round from the rest, so someone who is very content, or very unhappy, may give the same answer to them all and mean it.")
        if o["run"] is None and same.sum() > 1:
            answers, times = np.unique(np.nanmax(X[same], axis=1), return_counts=True)
            most = answers[int(np.argmax(times))]
            words = {ctx.vlabel(v, most) for v in names}          # the code itself, where the questions do not call it the same
            res.sentence(f"The answer they gave most often was “{words.pop() if len(words) == 1 else f'{most:g}'}” ({fmt_n(times.max())} of {fmt_n(same.sum())}).")

    # -- whether it matters
    measured = [j for j, v in enumerate(names) if ctx.var(v).get("measure") != "nominal" or len(np.unique(X[~np.isnan(X[:, j]), j])) == 2]
    rest = ~any_
    if any_.any() and rest.any() and measured:
        w = np.asarray(ctx.w(df), dtype="float64")
        found = []
        for j in measured:
            x, here = X[:, j], ~np.isnan(X[:, j])
            if not (here & rest).any():
                continue
            everyone, without = survey.wmean(x[here], w[here]), survey.wmean(x[here & rest], w[here & rest])
            found.append({"question": ctx.label(names[j]), "all": everyone, "without": without, "change": without - everyone, "n": int(here.sum()), "left": int((here & rest).sum()), "_at": j})
        if found:
            res.table("The average answer with and without them", [col("question", "Question", "text"), col("all", "Mean, everyone"), col("without", "Mean, without them"), col("change", "Change"), col("n", "Cases, everyone", "int"), col("left", "Cases, without them", "int")],
                      [{key: v for key, v in r.items() if key != "_at"} for r in found], ["Without everyone who showed at least one sign.", weights_note(ctx, n, what="means are weighted")])
            far = max(found, key=lambda r: round(abs(r["change"]), 12))
            res.sentence(f"Leaving them out would change the mean answer {'most for' if len(found) > 1 else 'for'} “{ctx.short(names[far['_at']])}”, from {fmt_num(far['all'])} to {fmt_num(far['without'])}.")
    elif not rest.any():
        res.notice("Everyone shows at least one of these signs, so they tell nobody apart here. Set the options higher.", "warn")

    if o["chart"]:
        most = int(longest.max())
        title, words = "Longest run of the same answer", f"{fmt_num(100 * float(same.mean()), 1)}% gave {same_words[0].lower()}{same_words[1:]}"
        about = f"How many of the {k} questions in a row each person gave the same answer to. The median is {fmt_num(float(np.median(longest)), 0)} and the longest {most}."
        if k <= 30:
            chart = bar_chart(title, [str(r) for r in range(int(longest.min()), most + 1)], [{"name": "People", "values": [100 * float(np.mean(longest == r)) for r in range(int(longest.min()), most + 1)]}],
                              x_label="Same answer in a row", y_label="% of people", suffix="%")
        else:
            chart = histogram(title, longest.astype("float64"), x_label="Same answer in a row", normal=False)
        res.chart(told(chart, words, about, n=n))
    if o["save"]:
        res.save = [{"name": "Careless", "label": "Signs of careless answers", "measure": "ordinal", "values": pd.Series(count.astype("float64"), index=df.index), "value_labels": {str(i): w for i, w in enumerate(["None", "One", "Two", "Three"][: len(signs) + 1])}}]
        if any_.any() and rest.any():
            on = (ctx.meta.get("filter") or {}).get("expr")
            res.then("Leave out everyone who showed a sign", apply={"op": "select", "mode": "filter", "expr": f"({on}) and {{saved}} = 0" if on else "{saved} = 0"})
    elif any_.any() and rest.any():
        res.then("Save the signs, to leave these people out", options={"save": True})
    res.code = ctx.code_intro([*names, *([time] if time else [])]) + _sketch(names, time, o, k)
    return res


def _and(words: list[str]) -> str:
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}"


def _sketch(names, time, o, k) -> str:
    lines = [f"answers = df[{names!r}]", "answered = answers.notna().sum(axis=1)", "",
             "def longest_run(row):  # the most times one answer was given in a row", "    row = row.dropna()", "    return row.groupby((row != row.shift()).cumsum()).size().max() if len(row) else 0", "",
             "longest = answers.apply(longest_run, axis=1)",
             f"same = (longest == answered) & (answered >= {max(3, k / 2):g})" if o["run"] is None else f"same = longest >= {int(o['run'])}",
             f"blank = answered <= {k * (1 - o['blank'] / 100):g}", "signs = same.astype(int) + blank.astype(int)"]
    if time:
        lines += [f"fast = df[{time!r}] < df[{time!r}].median() * {PART[o['fast']][0]!r}", "signs += fast.astype(int)"]
    return "\n".join([*lines, "print(signs.value_counts())", "print(answers.mean(), answers[signs == 0].mean())  # with and without them", ""])
