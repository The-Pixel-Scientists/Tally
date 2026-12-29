"""Change between waves: how each question has moved since the wave before,
or since the first, with what chance alone could give. And change for each
person, where the same people answered twice."""

from __future__ import annotations

import math
import re
from dataclasses import replace

import numpy as np
import pandas as pd
from scipy import stats

from .. import ratings, survey
from ..datasets import Problem, missing_mask, text_key
from ..models import holm
from ..occasions import apart, twice
from ..results import Result, col, dot_chart, fmt_num, fmt_p, line_chart, listed, significant, told
from . import WEIGHT_COL as W, Opt, Slot, procedure
from .describe import CAT, SMALL_BASE, YES, chi_square_table, describe_numbers, proportion_ci, shared_answers, small_base_notice, weights_note
from .grid import together

MOST_WAVES = 12
MOST_ANSWERS = 12           # answers of one question given a line each
MOST_LINES = 8              # lines a chart of the waves can hold and still be read
MOST_DOTS = 40
MOST_COMPARED = 8           # groups whose changes stand side by side in a table
CHANGE = "__change"
# What the answers of a rating say. Any labelled question with a few codes opens as "ordinal", so the measure
# alone does not tell a rating from a choice, and the "high answers" of a choice mean nothing.
RATING = re.compile(r"agree|satisf|\b(good|bad|poor|fair|excellent|outstanding|terrible|awful|never|always|often|rarely|seldom|sometimes|occasionally|(un)?likely|(un)?important|very|fairly|quite|extremely|completely|totally|"
                    r"not at all|slightly|moderately|strongly|somewhat|neither|neutral|average|high(er|est)?|low(er|est)?|better|worse|the same|(a )?lot|(a )?little|a great deal|much|more|less|easy|difficult|hard|(un)?safe|"
                    r"(un)?happy|worried|concerned|confident|well|badly|positive|negative|daily|weekly|monthly|yearly)\b|^-?\d+$", re.I)


def share_change(ctx, y: np.ndarray, before: np.ndarray, now: np.ndarray, w) -> tuple[float, float, float, float]:
    """The change in a share between two waves, its 95% interval and its p.
    Unweighted: Newcombe's interval and the test Crosstabs gives a table of
    two rows. Weighted: a t test on the linearised standard error of the
    difference between two domains, as survey::svycontrast gives it."""
    if ctx.weighted:
        return mean_change(ctx, y, before, now, w)
    a, b = y[before], y[now]
    pa, pb = float(a.mean()), float(b.mean())
    (la, ua), (lb, ub) = proportion_ci(float(a.sum()), len(a)), proportion_ci(float(b.sum()), len(b))
    d = pb - pa
    lo, hi = d - math.hypot(pb - lb, ua - pa), d + math.hypot(ub - pb, pa - la)
    counts = np.array([[a.sum(), b.sum()], [len(a) - a.sum(), len(b) - b.sum()]], dtype="float64")
    if not np.all(counts.sum(axis=1) > 0):          # everyone, or nobody, in both waves
        return d, lo, hi, float("nan")
    chi = chi_square_table(counts)
    return d, lo, hi, float(stats.fisher_exact(counts)[1]) if (chi["expected"] < 5).any() else chi["p"]


def mean_change(ctx, y: np.ndarray, before: np.ndarray, now: np.ndarray, w) -> tuple[float, float, float, float]:
    """The change in a mean: Welch's t test, or with a weight a t test on
    the linearised standard error of the difference between two domains."""
    a, b = y[before], y[now]
    nothing = float("nan"), float("nan"), float("nan")
    if ctx.weighted:
        plain = np.asarray(w, dtype="float64")
        wa, wb = np.where(before, plain, 0.0), np.where(now, plain, 0.0)
        ma, mb = survey.wmean(y, wa), survey.wmean(y, wb)
        if len(a) < 2 or len(b) < 2 or (np.ptp(a) == 0 and np.ptp(b) == 0):
            return mb - ma, *nothing
        z = wb * (y - mb) / wb.sum() - wa * (y - ma) / wa.sum()
        se, df = math.sqrt(max(float(survey.total_cov(z[:, None], w)[0, 0]), 0.0)), survey.design_df(w)
    else:
        ma, mb = float(a.mean()), float(b.mean())
        if len(a) < 2 or len(b) < 2 or (np.ptp(a) == 0 and np.ptp(b) == 0):
            return mb - ma, *nothing
        va, vb = float(a.var(ddof=1)) / len(a), float(b.var(ddof=1)) / len(b)
        se = math.sqrt(va + vb)
        df = (va + vb) ** 2 / (va ** 2 / (len(a) - 1) + vb ** 2 / (len(b) - 1))
    d = mb - ma
    if not se > 0 or not df > 0:
        return d, *nothing
    half = float(stats.t.ppf(0.975, df)) * se
    return d, d - half, d + half, float(2 * stats.t.sf(abs(d) / se, df))


def in_order(ctx, by: str, found: set) -> list:
    """The waves, earliest first. Codes are taken in order, unless their
    labels say when each wave was and say another. Words are only
    where they say it themselves, as "Wave 2" and "Wave 10", "Before" and
    "After" or "Autumn 2024" and "Spring 2025" do (ratings.in_order)."""
    words = [v for v in found if isinstance(v, str)]
    if not words:
        codes = sorted(found)
        labels = ctx.level_labels(by, codes)
        turn = ratings.by_when(labels) if len(set(labels)) == len(codes) else None              # an earlier wave added last has the highest number
        return [codes[labels.index(x)] for x in turn] if turn else codes
    turn = ratings.in_order(words)
    if turn is not None and not turn.rating and not turn.ranked and not turn.beside and len(turn.steps) == len(words):
        return list(turn.steps)
    bare = {re.sub(r"\d+", "#", w.strip().casefold()) for w in words}
    if len(bare) > 1 or not all(len(re.findall(r"\d+", w)) == 1 for w in words):
        raise Problem(f"{ctx.short(by)} holds words, and nothing in them says which wave came first. Give the waves numbers in order (Data, Change, Recode values), with the words as their labels.")
    return sorted(words, key=lambda w: int(re.search(r"\d+", w).group()))


def a_rating(ctx, name: str, given: list) -> bool:
    """Whether a question's answers run from low to high: at least half of
    its labels say so, or it has some answers without a label, as a scale
    with only its ends labelled has."""
    labels = [str(x) for x in (ctx.var(name).get("values") or {}).values() if str(x).strip()]
    words = [ctx.vlabel(name, c) for c in given]
    return not labels or 2 * sum(bool(RATING.search(w)) for w in words) >= len(words)


def high_half(labels: list[str]) -> int:
    """How many of a rating's answers, from the top, are high ones. The
    middle of a scale is not, though nobody gave the answer at its top."""
    take = len(labels) // 2
    return take - (take > 0 and bool(ratings.NEUTRAL.match(labels[-take].strip().lower())))


def rated_in_words(ctx, said: dict[str, set]) -> dict[str, ratings.Order]:
    """The questions whose answers are ratings in words, "Satisfied" and "Very
    satisfied", with the answers from the lowest up. An answer nobody gave to
    one question is on its scale if another with the same answers has it."""
    alone = {n: ratings.in_order(tuple(sorted(w))) for n, w in said.items() if 2 <= len(w) <= ratings.MOST}
    scales: list[set] = []
    out = {}
    for n, own in alone.items():
        if own is None or not own.rating or own.listed:
            continue
        for words in scales:
            if len({text_key(w) for w in words} & {text_key(w) for w in said[n]}) >= 2 and (both := ratings.in_order(tuple(sorted(words | said[n])))) and both.rating:
                words |= said[n]
                break
        else:
            scales.append(set(said[n]))
    for n, own in alone.items():
        if own is None or not own.rating or own.listed:
            continue
        words = next(w for w in scales if said[n] <= w)
        order = ratings.as_asked(ratings.in_order(tuple(sorted(words))), ctx.label(n))
        if len({text_key(w) for w in order.steps}) > 2 and 2 * sum(bool(RATING.search(w)) for w in order.steps) >= len(order.steps):
            spelt = {text_key(w): w for w in [*order.steps, *sorted(said[n])]}              # as this question has it, where it does
            out[n] = replace(order, steps=tuple(dict.fromkeys(spelt[text_key(w)] for w in order.steps)), beside=tuple(dict.fromkeys(spelt[text_key(w)] for w in order.beside)))
    return out


def words_in_steps(ctx, frames: dict, follow: str) -> tuple[dict, dict]:
    """The ratings in words among the questions, each with its answers in
    order, and the frames without the answers that are none, "Did not
    attend": as they are once the answers are numbered."""
    if follow == "each":
        return {}, frames
    said = {n: set(f[n][~missing_mask(f[n], ctx.var(n))].dropna()) for n, f in frames.items() if ctx.var(n)["type"] == "text"}
    found = rated_in_words(ctx, said)
    return found, {n: f[~f[n].isin(found[n].beside)] if n in found and found[n].beside else f for n, f in frames.items()}


def followed(ctx, name: str, given: list, share: np.ndarray, how: str, order: ratings.Order | None = None) -> tuple[str, list[tuple[str, list]], int]:
    """What to follow in a question: ("mean", [], 0), or ("share", its
    answers as (words, codes) with a line each, how many more there are).
    order: the answers from the lowest up, of a rating in words. given: the answers anyone gave, and share how much of the answers each is."""
    v = ctx.var(name)
    rating = v["type"] == "number" and v["measure"] == "ordinal" and len(given) > 2 and a_rating(ctx, name, given)
    if v["type"] == "number" and (v["measure"] == "scale" or (how == "mean" and rating)):
        return "mean", [], 0
    if rating and how == "share":
        try:
            codes, labels = shared_answers(ctx, {name: given})
        except Problem:                         # more answers than a rating has, as when a "Don't know" is not marked as missing
            codes, labels = [], []
            ctx.shared.setdefault("too_long", []).append(name)
        if len(codes) > 2 and (take := high_half(labels)):
            return "share", [(together(labels[-take:]), codes[-take:])], 0
    if order and how != "each" and (take := high_half(order.steps)):
        return "share", [(together(list(order.steps[-take:])), list(order.steps[-take:]))], 0
    if len(given) == 2:                         # the other one is what is left
        words = ctx.level_labels(name, given)
        pick = next((i for i, x in enumerate(words) if x.strip().lower() in YES), 1 if sorted(map(str, words)) == ["0", "1"] else 0)
        return "share", [(words[pick], [given[pick]])], 0
    keep = given if len(given) <= MOST_ANSWERS else [g for g, _ in sorted(zip(given, share), key=lambda x: -x[1])[:MOST_ANSWERS]]
    return "share", [(ctx.vlabel(name, c), [c]) for c in given if c in keep], len(given) - len(keep)


def one_spelling(col, var: dict) -> tuple:
    """A text question with each answer in its commonest spelling, as Tidy
    spellings gives it, and the spellings that were taken as another's:
    a wave typed as "female" holds the women of one typed as "Female"."""
    have = col[~missing_mask(col, var)].dropna()
    counts = have.value_counts()
    best: dict = {}
    for v in sorted(counts.index, key=lambda v: (-counts[v], v)):
        best.setdefault(text_key(v), v)
    other = {v: best[text_key(v)] for v in counts.index if best[text_key(v)] != v}
    return (col.where(~col.isin(list(other)), col.map(other)) if other else col), other


@procedure(
    "wave_change", "describe", "Change between waves", "What has changed since the last wave of a survey?",
    slots=[Slot("vars", "Questions to follow", types=("number", "text"), max=60, hint="Of any kind: ratings, choices or numbers"),
           Slot("by", "Waves", measures=CAT, types=("number", "text"), max=1, most=MOST_WAVES, hint="The variable that says which wave a case is from, in order")],
    options=[
        Opt("since", "Change since", "select", "previous", (("previous", "The wave before"), ("first", "The first wave"))),
        Opt("follow", "In a rating, follow", "select", "share", (("share", "The share of high answers"), ("mean", "The mean answer"), ("each", "Every answer"))),
        Opt("chart", "Charts", "check", True),
    ],
    about="One table with a line for each question and a column for each wave, the change to the latest wave with its 95% interval, and whether it is more than chance would easily give. A rating is followed by its high answers, a choice by each answer and a number by its mean.",
)
def wave_change(ctx, slots, o):
    names, by = [n for n in slots["vars"] if n != slots["by"][0]], slots["by"][0]
    if not names:
        raise Problem("Choose at least one question besides the waves themselves.")
    res = Result("Change between waves")
    counted = ctx.counted_codes(names)
    frames = {n: ctx.frame([n, by], codes=[n] if n in counted else []) for n in names}
    respelt = {}
    for n in names:
        if ctx.var(n)["type"] == "text":
            words, other = one_spelling(frames[n][n], ctx.var(n))
            if other:
                respelt[n], frames[n] = other, frames[n].assign(**{n: words})
    before = {n: len(f) for n, f in frames.items()}
    in_words, frames = words_in_steps(ctx, frames, o["follow"])
    no_answer = {n: order.beside for n, order in in_words.items() if len(frames[n]) < before[n]}
    waves = in_order(ctx, by, {v for df in frames.values() for v in df[by].unique()})
    G, title = len(waves), ctx.short(by)
    if G < 2:
        raise Problem(f"{title} has {'only one wave' if G else 'no wave'} here, so there is no change to show.")
    if G > MOST_WAVES:
        raise Problem(f"{title} has {G} different values, and this follows up to {MOST_WAVES} waves. Choose the variable that says which wave a case is from.")
    heads = ctx.level_labels(by, waves)
    aim = G - 2 if o["since"] == "previous" else 0
    rows: dict[str, list[dict]] = {"share": [], "mean": []}
    unasked, other_base, cut, one_answer = [], [], [], []
    for name in names:
        df = frames[name]
        x, group = df[name].to_numpy(), df[by].map({v: g for g, v in enumerate(waves)}).to_numpy(dtype=int)
        own = ~missing_mask(df[name], ctx.var(name)).to_numpy(dtype=bool) if name in counted else np.ones(len(df), dtype=bool)
        asked = [g for g in range(G) if (own & (group == g)).any()]
        if G - 1 not in asked or len(asked) < 2:
            unasked.append(name)
            continue
        earlier = [g for g in asked if g < G - 1]
        base = max(earlier) if o["since"] == "previous" else min(earlier)
        if base != aim:
            other_base.append((name, base))
        given = ctx.levels(name, df[name][own])
        for g in (base, G - 1):                 # a file of many waves can hold a question not asked in one as everyone's No
            there = x[own & (group == g)]
            other = x[own & (group == (G - 1 if g == base else base))]
            if len(given) > 1 and len(there) >= SMALL_BASE and all(v == there[0] for v in there) and np.mean([v == there[0] for v in other]) ** len(there) < 0.05:       # 98% and then all of them is no wonder
                one_answer.append((name, g, there[0]))
        w_all = df[W].to_numpy(dtype="float64")
        kind, answers, more = followed(ctx, name, given, np.array([w_all[own & (x == c)].sum() for c in given]), o["follow"], in_words.get(name))
        if more:
            cut.append((name, more))
        if kind == "mean":
            df, x, group = df[own], x[own], group[own]
        w = ctx.w(df)
        plain, before, now = np.asarray(w, dtype="float64"), group == base, group == G - 1
        size = np.bincount(group, weights=plain, minlength=G)
        for words, codes in answers or [("Mean", None)]:
            y = x.astype("float64") if codes is None else (own & np.isin(x, codes)).astype("float64")
            with np.errstate(divide="ignore", invalid="ignore"):
                each = np.bincount(group, weights=plain * y, minlength=G) / size
            unit = 1 if codes is None else 100
            d, lo, hi, p = (mean_change if codes is None else share_change)(ctx, y, before, now, w)
            rows[kind].append({"question": ctx.label(name), "answer": words, **{f"g{g}": unit * float(v) if g in asked else None for g, v in enumerate(each)},
                               "change": unit * d, "lo": unit * lo, "hi": unit * hi, "p": p, "_name": name, "_base": base})
    lines = rows["share"] + rows["mean"]
    if not lines:
        raise Problem(f"None of these questions was asked both in {heads[-1]} and in an earlier wave, so there is no change to show.")
    tested = [r for r in lines if r["p"] == r["p"]]
    for r, p in zip(tested, holm([r["p"] for r in tested])):
        r["p"] = p
    for r in lines:
        r["moved"] = "" if r["p"] != r["p"] else ("Up" if r["change"] > 0 else "Down") if significant(r["p"]) else "No clear change"

    # -- what is said before the tables
    def some(items: list[str]) -> str:
        return ", ".join(items[:5]) + (f" and {len(items) - 5} more" if len(items) > 5 else "")
    if unasked:
        res.notice(f"Not asked in both {heads[-1]} and an earlier wave, so left out: {some([ctx.short(n) for n in unasked])}.", "warn")
    if other_base:
        res.notice(f"Not asked in {heads[aim]}, so the change is from the {'last' if o['since'] == 'previous' else 'first'} wave that did: {some([f'{ctx.short(n)} ({heads[g]})' for n, g in other_base])}.")
    if one_answer:
        res.notice(f"Every case gave the same answer: {some([f'{ctx.short(n)} in {heads[g]} (“{ctx.vlabel(n, v)}”)' for n, g, v in one_answer])}. "
                   "That can mean the question was not asked in that wave, in which case its change means nothing. Check the survey's own notes before using it.", "warn")
    if respelt:
        res.notice(f"The same answers are spelt in more than one way, and are counted as one here: {some([f'{ctx.short(n)} (' + some([f'“{a}” as “{b}”' for a, b in sorted(o.items())]) + ')' for n, o in respelt.items()])}. "
                   "Other analyses count them apart until the file has one spelling for each (Data, Change, Tidy spellings).", "warn")
    if no_answer:
        res.notice(f"Counted as no answer: {some([f'{ctx.short(n)} (' + ', '.join(f'“{w}”' for w in beside) + ')' for n, beside in no_answer.items()])}. The shares are of the cases that gave a rating.")
    if in_words and o["follow"] == "mean":
        res.notice(f"{some([ctx.short(n) for n in in_words])} {'holds' if len(in_words) == 1 else 'hold'} words, which have no mean, so the share of high answers is followed. For means, number the answers first: Data, Change, Number the categories.")
    for name in ctx.shared.pop("too_long", []):
        res.notice(f"{ctx.short(name)} has too many answers to be followed as a rating, so each answer has a line. If one of them means no answer, such as “Don't know”, mark it as missing and run this again.", "warn")
    for name, more in cut:
        res.notice(f"{ctx.short(name)} has {more + MOST_ANSWERS} answers. The {MOST_ANSWERS} most common are shown.")
    anyone = ctx.frame([*names, by], drop=False, codes=counted).dropna(subset=[by])
    for n, beside in no_answer.items():
        anyone[n] = anyone[n].where(~anyone[n].isin(beside))
    anyone = anyone.dropna(subset=names, how="all")
    cases = [int((anyone[by] == v).sum()) for v in waves]
    small_base_notice(res, ctx, by, heads, cases, [survey.kish_n(anyone.loc[anyone[by] == v, W].to_numpy(dtype="float64")) if n else 0 for v, n in zip(waves, cases)] if ctx.weighted else None)

    def called(r) -> str:
        return f"“{ctx.short(r['_name'])}”" + (f" ({r['answer']})" if r["answer"] != "Mean" else " (mean)")

    def moved(r) -> str:
        share = r["answer"] != "Mean"
        if r["change"] == 0:
            return f"{called(r)} stayed at {fmt_num(r[f'g{G - 1}'], 1 if share else 2)}{'%' if share else ''}"
        size = f"{fmt_num(abs(r['change']), 1)} points" if share else fmt_num(abs(r["change"]), 2)
        a, b = (f"{fmt_num(v, 1)}%" if share else fmt_num(v, 2) for v in (r[f"g{r['_base']}"], r[f"g{G - 1}"]))
        return f"{called(r)} went {'up' if r['change'] > 0 else 'down'} {size}, from {a} to {b}"
    # since quarter 3, and since 2019 or Baseline as they are
    since = f"{title if title.isupper() else title.lower()} {heads[aim]}" if re.fullmatch(r"\d{1,3}", heads[aim]) and re.fullmatch(r"[A-Za-z]{2,12}", title) else heads[aim]
    sure = sorted((r for r in tested if significant(r["p"])), key=lambda r: r["p"])
    many = len(tested) > 1
    if sure:
        res.sentence((f"Since {since}, {len(sure)} of {len(tested)} figures moved by more than chance would easily give. " if many else "")
                     + (f"The clearest: {moved(sure[0])}, {fmt_p(sure[0]['p'])}." if many else f"{moved(sure[0])}, {fmt_p(sure[0]['p'])}."))
    elif tested:
        near = min(tested, key=lambda r: r["p"])
        res.sentence((f"No clear change since {since} in any of the {len(tested)} figures tested. The nearest to one: {moved(near)}, {fmt_p(near['p'])}." if many else f"{called(near)} did not clearly move since {since}, {fmt_p(near['p'])}.")
                     + " The intervals show how large a change could have been missed.")
    else:
        res.sentence(f"No change since {since} could be tested, because the answers do not vary.")

    # -- the tables and charts, shares and means apart because they are in different units
    for kind, mine in rows.items():
        if not mine:
            continue
        share, fmt = kind == "share", "pct" if kind == "share" else "num"
        name = "Shares" if share else "Means"
        res.table(f"{name} in each wave, and the change since {since}",
                  [col("question", "Question", "text")] + ([col("answer", "Answer", "text")] if share else []) + [col(f"g{g}", h, fmt) for g, h in enumerate(heads)]
                  + [*(col(k, h, "num1" if share else "num") for k, h in (("change", "Change"), ("lo", "95% CI from"), ("hi", "to"))), col("p", "p, corrected" if many else "p", "p"), col("moved", "Moved?", "text")],
                  [{k: v for k, v in r.items() if k[0] != "_" and (share or k != "answer")} for r in mine]
                  + [{"question": "Cases with an answer", "_format": "int", **{f"g{g}": n for g, n in enumerate(cases)}, "_total": True}],
                  [("Changes are in percentage points." if share else "Changes are in the units of each question."),
                   "Each p is from " + ("a t test that allows for the weight" if ctx.weighted else "a chi-square test, or Fisher's exact test where few cases are expected" if share else "Welch's t test")
                   + (f", corrected by Holm's method for the {len(tested)} figures tested; the intervals are not corrected." if many else "."),
                   "The waves are taken to be different people. If the same people answered more than one, use a test for paired answers.",
                   weights_note(ctx, sum(cases), what="percentages are weighted" if share else "means are weighted"), ctx.base_note(names) if share else ""])
        if not o["chart"]:
            continue
        here = [r for r in mine if r["lo"] == r["lo"]]
        clear = [r for r in here if r in sure]
        if here:
            shown = here if len(here) <= MOST_DOTS else sorted(here, key=lambda r: r["p"] if r["p"] == r["p"] else 2)[:MOST_DOTS]
            top = clear and max(clear, key=lambda r: abs(r["change"])) if share else clear and min(clear, key=lambda r: r["p"])
            words = f"{called(top)} {'rose' if top['change'] > 0 else 'fell'} since {since}{f', the largest of {len(clear)} clear changes' if len(clear) > 1 and share else ''}" if top else f"No clear change since {since}"
            res.chart(told(dot_chart(f"Change since {since}" + ("" if share else ", means"), [{"label": ctx.short(r["_name"]) + (f": {r['answer']}" if share else ""), "est": r["change"], "lo": r["lo"], "hi": r["hi"]} for r in shown],
                                     x_label=f"Change since {since}" + (", in percentage points" if share else ""), decimals=1 if share else 2, ref={"value": 0, "label": "No change"}),
                           words[0].upper() + words[1:],
                           f"The change in {f'{len(shown)} figures' if len(shown) > 1 else 'one figure'} from {since} to {heads[-1]},{' each' if len(shown) > 1 else ''} a dot with its 95% interval. " + listed([(ctx.short(r["_name"]), r["change"]) for r in shown], most=6, decimals=1 if share else 2) + ".",
                           n=sum(cases)))
        if G >= 3 and len(mine) <= MOST_LINES:
            series = [{"name": ctx.short(r["_name"]) + (f": {r['answer']}" if share else ""), "values": [r[f"g{g}"] for g in range(G)]} for r in mine]
            words = f"{len(clear)} of {len(mine)} {'shares' if share else 'means'} moved clearly since {since}" if clear and len(mine) > 1 else "Moved clearly since " + since if clear else f"No clear change since {since}"
            res.chart(told(line_chart(f"{name} in each wave", heads, series, y_label="% of cases with an answer" if share else "Mean", suffix="%" if share else "", decimals=1 if share else 2, **({"y_min": 0} if share else {})), words,
                           f"A line for each of {len(series)} figures over the {G} waves. " + " ".join(f"{s['name']}: {listed([(h, v) for h, v in zip(heads, s['values']) if v is not None], most=G, suffix='%' if share else '', decimals=1 if share else 2)}." for s in series[:6]),
                           n=sum(cases)))
    blank = "".join(f"df[{n!r}] = df[{n!r}].where(~df[{n!r}].isin({list(beside)!r}))\n" for n, beside in no_answer.items())
    listing = "\n".join(f"print(df.groupby({by!r})[{r['_name']!r}].mean())" for r in rows["mean"])
    listing += ("\n" if listing and rows["share"] else "") + "\n".join(f"print(pd.crosstab(df[{n!r}], df[{by!r}], normalize='columns').mul(100))" for n in dict.fromkeys(r["_name"] for r in rows["share"]))
    if ctx.weighted:
        listing = "# These are before weighting.\n" + listing
    res.code = ctx.code_intro(names + [by], counted, respelt) + blank + listing + "\n"
    return res


Z = float(stats.norm.ppf(0.975))


def share_moved(up: int, down: int, n: int) -> tuple[float, float, float]:
    """The interval and the p of a change in a share among the same n people:
    up who moved to the answer and down who moved from it. The interval is
    Bonett and Price's (2012), which holds in small samples, and the p that of
    the McNemar test: exact where fewer than 25 moved."""
    a, b = (up + 1) / (n + 2), (down + 1) / (n + 2)
    half = Z * math.sqrt(max(a + b - (a - b) ** 2, 0.0) / (n + 2))
    if not up + down:
        return max(a - b - half, -1.0), min(a - b + half, 1.0), float("nan")
    p = float(stats.binomtest(up, up + down, 0.5).pvalue) if up + down < 25 else float(stats.chi2.sf((abs(up - down) - 1) ** 2 / (up + down), 1))
    return max(a - b - half, -1.0), min(a - b + half, 1.0), p


def two_times(ctx, first: list[str], second: list[str]) -> tuple[list[tuple[str, str]], list[str] | None, list[str]]:
    """The pairs, each question's words and what the two times are called.
    In the order given, unless the words pair them another way."""
    if found := twice([ctx.var(n) for n in [*first, *second]]):
        pairs, stems, times = found
        for turned in (False, True):            # the later was given first, and is taken so
            if all((b if turned else a) in first and (a if turned else b) in second for a, b in pairs):
                return [(b, a) if turned else (a, b) for a, b in pairs], stems, times[::-1] if turned else times
    return list(zip(first, second)), None, ["First time", "Second time"]


def at_times(ctx, slots) -> tuple[list[dict], list[str]]:
    """Each question beside itself at each time after the first: {"a", "b",
    "question", "when"}, and what the times are called, the first one first."""
    first, second, later = (slots.get(k) or [] for k in ("first", "second", "later"))
    if not later:
        pairs, stems, times = two_times(ctx, first, second)
        times = [t or ("First time" if i == 0 else "Second time") for i, t in enumerate(times)]
        stems = stems or [ctx.short(a) if ctx.short(a) == ctx.short(b) else f"{ctx.short(a)} → {ctx.short(b)}" for a, b in pairs]
        return [{"a": a, "b": b, "question": q, "when": times[1]} for (a, b), q in zip(pairs, stems)], times
    if len(later) % len(first):
        raise Problem(f"There are {len(first)} for the first time and {len(later)} for the later ones. Choose the same questions for every time.")
    names, k = [*first, *second, *later], len(first)
    if (whole := apart([ctx.var(n) for n in names], 1)) and len(whole["of"]) == k:
        turn = [next(i for i in range(len(whole["times"])) if any(q[i] == part[0] for q in whole["of"].values())) for part in (first, second)]
        turn += [i for i in range(len(whole["times"])) if i not in turn]
        if len(turn) == len(whole["times"]) and {q[turn[0]] for q in whole["of"].values()} == set(first):
            times = [whole["times"][i] for i in turn]
            return [{"a": q[turn[0]], "b": q[i], "question": whole["called"][key], "when": whole["times"][i]} for key, q in whole["of"].items() for i in turn[1:]], times
    times = [("First", "Second", "Third", "Fourth", "Fifth", "Sixth")[i] + " time" if i < 6 else f"Time {i + 1}" for i in range(len(names) // k)]
    return [{"a": first[j], "b": names[i * k + j], "question": ctx.short(first[j]), "when": times[i]} for j in range(k) for i in range(1, len(times))], times


def both_times(ctx, a: str, b: str, by: str | None = None) -> dict:
    """The cases that answered a question both times, and are in a group of
    by where that is given: {"df", "respelt"}."""
    df, respelt = ctx.frame([a, b, *([by] if by else [])]), {}
    if ctx.var(a)["type"] != ctx.var(b)["type"]:
        raise Problem(f"{ctx.short(a)} holds {'words' if ctx.var(a)['type'] == 'text' else 'numbers'} and {ctx.short(b)} {'words' if ctx.var(b)['type'] == 'text' else 'numbers'}, so they cannot be compared. Number the answers of both (Data, Change, Number the categories).")
    one, two = ctx.var(a).get("values") or {}, ctx.var(b).get("values") or {}
    if clash := next((c for c in one if c in two and text_key(one[c]) != text_key(two[c])), None):
        raise Problem(f"{ctx.short(a)} and {ctx.short(b)} do not share the same answers: {clash} is “{one[clash]}” in the one and “{two[clash]}” in the other. Give the same answer the same number (Data, Change, Recode values).")
    if ctx.var(a)["type"] == "text":
        long = pd.concat([df[a], df[b]], ignore_index=True)
        words, respelt = one_spelling(long, ctx.var(a))
        df = df.assign(**{a: words.iloc[:len(df)].to_numpy(), b: words.iloc[len(df):].to_numpy()})
    return {"df": df, "respelt": respelt}


def in_places(ctx, held: dict[tuple[str, str], dict], follow: str) -> None:
    """What is followed in each question asked twice: adds "kind", "answers",
    "more", "given", "order", and "beside", the answers that are none. For
    their mean, ratings in words are taken by their places: 1 for the lowest."""
    said: dict[str, set] = {}
    for (a, b), got in held.items():                # the same scale for a question at every time
        if ctx.var(a)["type"] == "text":
            said.setdefault(a, set()).update(got["df"][a], got["df"][b])
    orders = rated_in_words(ctx, said) if follow != "each" else {}
    long: dict[str, list] = {}
    for (a, b), got in held.items():
        df, order = got["df"], orders.get(a)
        got["order"], got["beside"] = order, tuple(w for w in order.beside if w in said[a]) if order else ()
        if got["beside"]:
            df = df[~(df[a].isin(order.beside) | df[b].isin(order.beside))]
        got["places"] = {w: float(i) for i, w in enumerate(order.steps, 1)} if order and follow == "mean" else {}
        if got["places"]:
            df = df.assign(**{n: df[n].map(got["places"]).astype("float64") for n in (a, b)})
        got["df"] = df
        long.setdefault(a, []).extend([df[a], df[b]])
    for (a, _), got in held.items():
        every = pd.concat(long[a], ignore_index=True)
        got["given"] = ctx.levels(a, every)
        share = np.array([float((every == g).sum()) for g in got["given"]])
        got["kind"], got["answers"], got["more"] = ("mean", [], 0) if got["places"] or not got["given"] else followed(ctx, a, got["given"], share, follow, got["order"])


def each_answer(ctx, a: str, b: str, got: dict):
    """What is followed in a question asked twice, a line at a time: (what
    it is, its codes or None for a mean, each person's figure at the first
    time and the second, and how far up they went, over the whole rating)."""
    x, y = got["df"][a].to_numpy(), got["df"][b].to_numpy()
    ladder = {v: i for i, v in enumerate(got["order"].steps)} if got["order"] and not got["places"] else None
    rising = ladder is not None or ctx.var(a)["type"] == "number" and (got["kind"] == "mean" or len(got["answers"]) == 1 and len(got["given"]) > 2)
    for words, codes in got["answers"] or [("Mean", None)]:
        one, two = (v.astype("float64") if codes is None else np.isin(v, codes).astype("float64") for v in (x, y))
        yield words, codes, one, two, np.array([ladder[v] - ladder[u] for u, v in zip(x, y)]) if ladder else y.astype("float64") - x.astype("float64") if rising else two - one


def own_change(ctx, one: np.ndarray, two: np.ndarray, w, mean: bool) -> tuple[list[float], float, float, float]:
    """The figure at each time for the same people, the interval of the change and its p."""
    d = two - one
    if w is None and not mean:
        return [float(one.mean()), float(two.mean())], *share_moved(int((d > 0).sum()), int((d < 0).sum()), len(d))
    s, varies = describe_numbers(d, w), np.ptp(d) > 0
    lo, hi = (s.get("ci_lo"), s.get("ci_hi")) if varies else (float("nan"), float("nan"))
    p = float(2 * stats.t.sf(abs(s["mean"] / s["se"]), s["dof"])) if varies and s["se"] > 0 else float("nan")
    return [describe_numbers(v, w)["mean"] for v in (one, two)], lo, hi, p


def groups_differ(ctx, df, d: np.ndarray, by: str, there: list, w) -> tuple[float, float, float, float]:
    """Whether each person's change differs between groups: for two, how much
    more the first changed than the second, its interval and its p; for more, the p alone."""
    group = df[by].to_numpy()
    nan = float("nan")
    if len(there) == 2:
        return mean_change(ctx, d, group == there[1], group == there[0], w)
    parts = [d[group == g] for g in there]
    if any(len(v) < 2 or np.ptp(v) == 0 for v in parts):
        return nan, nan, nan, nan
    if ctx.weighted:
        from .compare import weighted_test

        try:
            return nan, nan, nan, float(weighted_test(ctx, df.assign(**{CHANGE: d}), CHANGE, by)[2][3])
        except Problem:
            return nan, nan, nan, nan
    n, m, v = (np.array(x, dtype="float64") for x in zip(*((len(v), v.mean(), v.var(ddof=1)) for v in parts)))
    k, u = len(parts), n / v                            # Welch (1951)
    centre, off = (u * m).sum() / u.sum(), ((1 - u / u.sum()) ** 2 / (n - 1)).sum()
    F = (u * (m - centre) ** 2).sum() / (k - 1) / (1 + 2 * (k - 2) / (k * k - 1) * off)
    return nan, nan, nan, float(stats.f.sf(F, k - 1, (k * k - 1) / (3 * off)))


def compared(ctx, res, by: str, held: dict, called: dict, when: dict, times: list[str], chart: bool) -> dict[str, list[dict]]:
    """The change in each group, and whether one changed more than another."""
    known = {v for got in held.values() for v in got["df"][by].unique()}
    groups = ctx.levels(by, pd.Series(list(known)))
    title = ctx.short(by)
    if len(groups) < 2:
        raise Problem(f"{title} has {'only one group' if groups else 'no group'} among the people who answered both times, so there is nothing to compare. Leave it out to see the change for everybody.")
    if len(groups) > MOST_COMPARED:
        raise Problem(f"{title} has {len(groups)} groups here, and this compares up to {MOST_COMPARED}. Merge some of them first (Data, Change, Recode values).")
    heads = dict(zip(groups, ctx.level_labels(by, groups)))
    small_base_notice(res, ctx, by, list(heads.values()), [max(int((got["df"][by] == g).sum()) for got in held.values()) for g in groups])
    if len(times) > 2:
        called = {k: f"{q}: {when[k]}" for k, q in called.items()}
    to = times[1] if len(times) == 2 else "each later time"
    two, rows, each = len(groups) == 2, {"share": [], "mean": []}, {"share": [], "mean": []}
    for (a, b), got in held.items():
        df = got["df"]
        w_all, group = ctx.w(df) if ctx.weighted else None, df[by].to_numpy()
        there = [g for g in groups if (group == g).any()]
        for words, codes, one, last, step in each_answer(ctx, a, b, got) if len(there) > 1 else ():
            kind, unit = ("mean", 1) if codes is None else ("share", 100)
            row = {"question": called[a, b], "answer": words, "_a": a, "_b": b, "_codes": codes, "_went": {}}
            for i, g in enumerate(groups):
                own = group == g
                n = int(own.sum())
                if not n:
                    row[f"g{i}"] = None
                    continue
                at, lo, hi, _ = own_change(ctx, one[own], last[own], None if w_all is None else w_all[own], codes is None) if n > 1 else ([float(one[own][0]), float(last[own][0])], None, None, None)
                row[f"g{i}"] = row["_went"][g] = unit * (at[1] - at[0])
                lo, hi = (None if v is None or v != v else unit * v for v in (lo, hi))
                each[kind].append({"question": called[a, b], "answer": words, "group": heads[g], "one": unit * at[0], "two": unit * at[1], "change": unit * (at[1] - at[0]), "lo": lo, "hi": hi,
                                   "up": int((step[own] > 0).sum()), "same": int((step[own] == 0).sum()), "down": int((step[own] < 0).sum()), "n": n})
            d, lo, hi, row["p"] = groups_differ(ctx, df, last - one, by, there, w_all)
            rows[kind].append(row | ({"diff": unit * d, "lo": unit * lo, "hi": unit * hi} if two else {}))
    lines = rows["share"] + rows["mean"]
    if not lines:
        raise Problem(f"No question was answered both times by people in more than one group of {title}, so there is nothing to compare.")
    tested = [r for r in lines if r["p"] == r["p"]]
    for r, p in zip(tested, holm([r["p"] for r in tested])):
        r["p"] = p
    for r in lines:
        r["differs"] = "" if r["p"] != r["p"] else "Yes" if significant(r["p"]) else "Not clearly"

    def named(r) -> str:
        return f"“{r['question']}”" + (f" ({r['answer']})" if r["answer"] != "Mean" else "")

    def went(r) -> str:
        fig = (lambda v: f"{fmt_num(v, 1)} points") if r["answer"] != "Mean" else (lambda v: fmt_num(v, 2))
        said = [(g, v) for g, v in r["_went"].items()]
        if len(said) > 3:                       # the furthest apart
            said = [max(said, key=lambda x: x[1]), min(said, key=lambda x: x[1])]
        parts = [f"{'stayed the same' if v == 0 else ('went ' if i == 0 or said[i - 1][1] == 0 else '') + ('up ' if v > 0 else 'down ') + fig(abs(v))} in “{heads[g]}”" for i, (g, v) in enumerate(said)]
        return f"{', '.join(parts[:-1])} and {parts[-1]}"
    sure = sorted((r for r in tested if significant(r["p"])), key=lambda r: r["p"])
    if sure:
        res.sentence((f"The change differed between the groups of {title} by more than chance would easily give in {len(sure)} of {len(tested)} figures. The clearest: " if len(tested) > 1 else f"The change differed between the groups of {title}: ")
                     + f"{named(sure[0])} {went(sure[0])}, {fmt_p(sure[0]['p'])}.")
    elif tested:
        near = min(tested, key=lambda r: r["p"])
        res.sentence(f"No clear difference between the groups of {title} in how much {'any of the ' + str(len(tested)) + ' figures' if len(tested) > 1 else named(near)} changed. {'The nearest to one: ' + named(near) if len(tested) > 1 else 'It'} {went(near)}, {fmt_p(near['p'])}.")
    else:
        res.sentence("Too few people changed, or too few are in a group, for the groups to be compared.")
    if sure:
        which = list(dict.fromkeys(named(r) for r in lines if r in sure))
        shown = which if len(which) < 6 else [*which[:4], f"{len(which) - 4} more"]
        res.plain(f"{f'{', '.join(shown[:-1])} and {shown[-1]}' if len(shown) > 1 else shown[0]} changed by different amounts in the groups of {title}, by more than chance would easily give: "
                  f"{named(sure[0]) + ' ' if len(which) > 1 else 'it '}{went(sure[0])}. That may be down to who is in each group, unless people were put in one or another by chance.")
    else:
        res.plain(f"The groups of {title} changed by much the same amount{' on all of these' if len(lines) > 1 else ''}, or there are too few people to be sure of a difference.")

    many = len(tested) > 1
    for kind, mine in rows.items():
        if not mine:
            continue
        share, fmt = kind == "share", "pct" if kind == "share" else "num"
        q = [col("question", "Question", "text")] + ([col("answer", "Answer", "text")] if share else [])
        num = "num1" if share else "num"
        test = ("a t test on the weighted averages" if two else "a Wald test of a weighted regression") if ctx.weighted else "Welch's t test" if two else "Welch's analysis of variance"
        res.table(f"How much each group's {'share' if share else 'mean'} changed, and whether they differ",
                  q + [col(f"g{i}", heads[g], num) for i, g in enumerate(groups)] + ([col("diff", "Difference", num), col("lo", "95% CI from", num), col("hi", "to", num)] if two else [])
                  + [col("p", "p, corrected" if many else "p", "p"), col("differs", "Differs", "text")],
                  [{k: v for k, v in r.items() if k[0] != "_" and (share or k != "answer")} for r in mine],
                  [f"Each group's column is its change from {times[0]} to {to}{', in percentage points' if share else ''}." + (f" The difference is the change for “{heads[groups[0]]}” less the change for “{heads[groups[1]]}”." if two else ""),
                   f"Each p is from {test} on how much each person changed" + (f", corrected by Holm's method for the {len(tested)} figures tested{'; the intervals are not' if two else ''}." if many else ".")])
        res.table(f"{'Shares' if share else 'Means'} at the two times, in each group",
                  q + [col("group", title, "text"), col("one", times[0], fmt), col("two", times[1] if len(times) == 2 else "Then", fmt), col("change", "Change", num), col("lo", "95% CI from", num), col("hi", "to", num),
                       col("up", "Went up", "int"), col("same", "Stayed", "int"), col("down", "Went down", "int"), col("n", "People", "int")],
                  [{k: v for k, v in r.items() if share or k != "answer"} for r in each[kind]],
                  ["Only people who answered both times are counted.", weights_note(ctx, sum(r["n"] for r in each[kind][:len(groups)]), what="percentages are weighted" if share else "means are weighted") if ctx.weighted else ""])
        order = {id(r): i for i, r in enumerate(sorted(mine, key=lambda r: r["p"] if r["p"] == r["p"] else 2))}
        keep = {(r["question"], r["answer"]) for r in mine if order[id(r)] < max(MOST_DOTS // len(groups), 1)}
        shown = [r for r in each[kind] if r["lo"] is not None and (r["question"], r["answer"]) in keep]
        if chart and shown:
            alone = len({(r["question"], r["answer"]) for r in shown}) == 1
            top = next((r for r in sure if r in mine), None)
            words = f"{named(top)} changed {'more in one group than the other' if two else 'by different amounts in the groups'}" if top else "No clear difference between the groups"
            res.chart(told(dot_chart(f"Change from {times[0]} to {to} in each group" + ("" if share else ", means"),
                                     [{"label": r["group"] if alone else f"{r['question']}{f' ({r['answer']})' if share else ''}: {r['group']}", "est": r["change"], "lo": r["lo"], "hi": r["hi"]} for r in shown],
                                     x_label="Change" + (", in percentage points" if share else ""), decimals=1 if share else 2, ref={"value": 0, "label": "No change"}),
                           words,
                           "The change in each group, a dot with its 95% interval. " + listed([(f"{r['question']}: {r['group']}", r["change"]) for r in shown], most=6, suffix=" points" if share else ""),
                           n=sum(r["n"] for r in each[kind][:len(groups)])))
    return rows


@procedure(
    "paired_change", "compare", "Change for each person", "What has changed for the same people since the first time, over several questions?",
    slots=[Slot("first", "The first time", types=("number", "text"), max=60, hint="One question or several, as answered before"),
           Slot("second", "The second time", types=("number", "text"), max=60, hint="The same questions, answered again"),
           Slot("later", "Later times", types=("number", "text"), min=0, max=240, hint="The same questions once more, such as six months on. Each time is compared with the first"),
           Slot("by", "Groups to compare", types=("number", "text"), min=0, max=1, hint="Such as those who had the course and those who did not. Leave empty for everybody together")],
    options=[
        Opt("follow", "In a rating, follow", "select", "mean", (("mean", "The mean answer"), ("share", "The share of high answers"), ("each", "Every answer"))),
        Opt("chart", "Chart of the changes", "check", True),
    ],
    about="One table with a line for each question: the first time, the second, the change with its 95% interval, how many people went up, stayed and went down, and whether it is more than chance would easily give. A rating and a number are followed by their means, and a choice by each answer. Later times, such as six months on, are each compared with the first. With groups to compare, it says whether one changed more than another. For the same people twice; Change between waves is for different people each time.",
)
def paired_change(ctx, slots, o):
    first, second, later = slots["first"], slots["second"], slots.get("later") or []
    if len(first) != len(second):
        raise Problem(f"There {'is' if len(first) == 1 else 'are'} {len(first)} for the first time and {len(second)} for the second. Choose the same questions for both.")
    if again := [n for n in [*second, *later] if n in first or n in second and n in later]:
        raise Problem(f"{ctx.short(again[0])} is under {'more than one time' if later else 'both times'}. Choose its answers from the other time for one of them.")
    res = Result("Change for each person")
    asked, times = at_times(ctx, slots)
    pairs = [(x["a"], x["b"]) for x in asked]
    called, when = ({(x["a"], x["b"]): x[k] for x in asked} for k in ("question", "when"))
    several = len(times) > 2
    named_at = {p: f"{called[p]}: {when[p]}" if several else called[p] for p in pairs}
    rows: dict[str, list[dict]] = {"share": [], "mean": []}
    nobody, few, cut, respelt, none_of = [], [], [], {}, {}
    by = slots["by"][0] if slots.get("by") else None
    if by in [*first, *second, *later]:
        raise Problem(f"{ctx.short(by)} is one of the questions as well as the groups. Choose another variable for the groups.")
    held = {(a, b): both_times(ctx, a, b, by) for a, b in pairs}
    in_places(ctx, held, o["follow"])
    for (a, b), got in held.items():
        df = got["df"]
        if len(df) < 2:
            nobody.append(named_at[a, b])
            continue
        if len(df) < SMALL_BASE:
            few.append((named_at[a, b], len(df)))
        if got["respelt"]:
            respelt[a, b] = got["respelt"]
        if got["beside"]:
            none_of[a, b] = got["beside"]
        if got["more"] and (called[a, b], got["more"]) not in cut:
            cut.append((called[a, b], got["more"]))
        w = ctx.w(df) if ctx.weighted else None
        for words, codes, one, two, step in each_answer(ctx, a, b, got):
            unit = 1 if codes is None else 100
            at, lo, hi, p = own_change(ctx, one, two, w, codes is None)
            rows["mean" if codes is None else "share"].append({
                "question": called[a, b], "when": when[a, b], "answer": words, "one": unit * at[0], "two": unit * at[1], "change": unit * (at[1] - at[0]), "lo": unit * lo, "hi": unit * hi, "p": p,
                "up": int((step > 0).sum()), "same": int((step == 0).sum()), "down": int((step < 0).sum()), "n": len(df), "_a": a, "_b": b})
    lines = rows["share"] + rows["mean"]
    if not lines:
        raise Problem("Nobody answered any of these questions both times, so there is no change to show. Each case has to hold one person's answers from both times.")
    tested = [r for r in lines if r["p"] == r["p"]]
    for r, p in zip(tested, holm([r["p"] for r in tested])):
        r["p"] = p
    for r in lines:
        r["moved"] = "" if r["p"] != r["p"] else ("Up" if r["change"] > 0 else "Down") if significant(r["p"]) else "No clear change"

    def some(items: list[str]) -> str:
        return ", ".join(items[:5]) + (f" and {len(items) - 5} more" if len(items) > 5 else "")
    if nobody:
        res.notice(f"Not answered both times by anybody, so left out: {some(nobody)}.", "warn")
    if few and not by:                      # each group's own size is told of below
        res.notice((f"Only {max(n for _, n in few):,} people answered both times." if len(few) == len(pairs) - len(nobody) else f"Fewer than {SMALL_BASE} people answered both times: {some([f'{q} ({n})' for q, n in few])}.")
                   + " Take the figures as a first sign and no more.", "warn")
    if none_of:
        res.notice(f"Counted as no answer: {some(list(dict.fromkeys(f'{called[p]} (' + ', '.join(f'“{w}”' for w in beside) + ')' for p, beside in none_of.items())))}.")
    if respelt:
        res.notice(f"The same answers are spelt in more than one way, and are counted as one here: {some([f'{named_at[p]} (' + some([f'“{x}” as “{y}”' for x, y in sorted(m.items())]) + ')' for p, m in respelt.items()])}.", "warn")
    for q, more in cut:
        res.notice(f"{q} has {more + MOST_ANSWERS} answers. The {MOST_ANSWERS} most common are shown.")
    scales = list(dict.fromkeys(f"from 1 (“{next(iter(got['places']))}”) to {len(got['places'])} (“{list(got['places'])[-1]}”)" for got in held.values() if got["places"]))
    if scales:
        res.notice(f"Answers in words are counted by their place, {some(scales)}.")

    def listing(rows: dict[str, list[dict]]) -> str:
        """The change worked out with pandas, for the script."""
        aside = f", {by!r}" if by else ""

        def lines_for(a: str, b: str) -> str:
            blank = f"d = d[~d[[{a!r}, {b!r}]].isin({list(none_of[a, b])!r}).any(axis=1)]\n" if (a, b) in none_of else ""
            placed = f"d[[{a!r}, {b!r}]] = d[[{a!r}, {b!r}]].apply(lambda x: x.map({places!r}).astype(float))\n" if (places := held[a, b]["places"]) else ""
            return f"d = df[[{a!r}, {b!r}{aside}]].dropna()\n{blank}{placed}"
        out = "# These are before weighting.\n" if ctx.weighted else ""
        for r in rows["mean"]:
            a, b = r["_a"], r["_b"]
            out += lines_for(a, b) + (f"d['change'] = d[{b!r}] - d[{a!r}]\nprint(d.groupby({by!r})['change'].agg(['mean', 'std', 'count']))\n" if by else f"print(d.mean(), (d[{b!r}] - d[{a!r}]).mean())\n")
        for a, b in dict.fromkeys((r["_a"], r["_b"]) for r in rows["share"]):
            out += lines_for(a, b) + (f"for group, d in d.groupby({by!r}):\n    print(group, pd.crosstab(d[{a!r}], d[{b!r}]), sep='\\n')\n" if by
                                      else f"print(pd.crosstab(d[{a!r}], d[{b!r}]))\nprint(d.apply(lambda x: x.value_counts(normalize=True)).mul(100))\n")
        names = list(dict.fromkeys(n for p in pairs for n in p)) + ([by] if by else [])
        return ctx.code_intro(names, respelt={n: m for p in pairs if (m := respelt.get(p)) for n in p}) + out

    if by:
        res.code = listing(compared(ctx, res, by, held, called, when, times, o["chart"]))
        return res
    then, now = times[0], "Then" if several else times[1]

    def named(r) -> str:
        return f"“{r['question']}”" + (f" ({r['answer']})" if r["answer"] != "Mean" else " (mean)")

    def moved(r) -> str:
        share = r["answer"] != "Mean"
        fig = (lambda v: f"{fmt_num(v, 1)}%") if share else (lambda v: fmt_num(v, 2))
        span = f" ({then} to {r['when']})" if several else ""
        if r["change"] == 0:
            return f"{named(r)} stayed at {fig(r['two'])}{span}"
        return f"{named(r)} went {'up' if r['change'] > 0 else 'down'} from {fig(r['one'])} to {fig(r['two'])}{span}"
    sure = sorted((r for r in tested if significant(r["p"])), key=lambda r: r["p"])
    many = len(tested) > 1
    if sure:
        res.sentence((f"{len(sure)} of {len(tested)} figures moved by more than chance would easily give. The clearest: " if many else "") + f"{moved(sure[0])}, {fmt_p(sure[0]['p'])}. "
                     f"Of the {sure[0]['n']:,} people who answered both times, {sure[0]['up']:,} went up, {sure[0]['same']:,} stayed and {sure[0]['down']:,} went down.")
    elif tested:
        near = min(tested, key=lambda r: r["p"])
        res.sentence((f"No clear change in any of the {len(tested)} figures tested. The nearest to one: {moved(near)}, {fmt_p(near['p'])}." if many else f"No clear change: {moved(near)}, {fmt_p(near['p'])}.")
                     + " The intervals show how large a change could have been missed.")
    else:
        res.sentence("Nobody moved, or everybody moved by the same amount, so no change could be tested.")

    def went(now_lines: list[dict]) -> str:
        """Which went up and which down, as part of a sentence."""
        said = []
        for way in ("Up", "Down"):
            which = list(dict.fromkeys(f"“{r['question']}”" + (f" ({r['answer']})" if r["answer"] != "Mean" else "") for r in now_lines if r["moved"] == way))
            if which:
                shown = which if len(which) < 6 else [*which[:4], f"{len(which) - 4} more"]
                said.append((f"{', '.join(shown[:-1])} and {shown[-1]}" if len(shown) > 1 else shown[0]) + f" went {way.lower()}")
        return ", and ".join(said)
    why = "This shows that people changed, and not why: something else between the times could be the reason."
    if several and sure:
        at = [(t, went([r for r in lines if r["when"] == t])) for t in times[1:]]
        spans = [f"from {then} to {t}" for t, _ in at]
        same = f"For the same people, {at[0][1]} by more than chance would easily give, {'both ' if len(at) == 2 else ''}{', '.join(spans[:-1])} and {spans[-1]}." if len({s for _, s in at}) == 1 else ""
        res.plain((same or "For the same people, by more than chance would easily give: " + " ".join(f"{'from' if i == 0 else 'From'} {then} to {t}, {said or 'nothing clearly changed'}." for i, (t, said) in enumerate(at))) + f" {why}")
    elif sure:
        res.plain(f"For the same people, {went(lines)}, by more than chance would easily give.{' Nothing else clearly changed.' if len(sure) < len(lines) else ''} {why.replace('the times', 'the two times')}")
    else:
        res.plain(f"The same people gave much the same answers {'every time' if several else 'both times'}{' on all of these' if len(called) > 1 else ''}, or too few of them changed to be sure.")

    for kind, mine in rows.items():
        if not mine:
            continue
        share, fmt = kind == "share", "pct" if kind == "share" else "num"
        res.table(f"{'Shares' if share else 'Means'} at {'each time' if several else 'the two times'}, for the same people",
                  [col("question", "Question", "text")] + ([col("when", "Time", "text")] if several else []) + ([col("answer", "Answer", "text")] if share else []) + [col("one", then, fmt), col("two", now, fmt)]
                  + [*(col(k, h, "num1" if share else "num") for k, h in (("change", "Change"), ("lo", "95% CI from"), ("hi", "to"))), col("p", "p, corrected" if many else "p", "p"), col("moved", "Moved", "text")]
                  + [col("up", "Went up", "int"), col("same", "Stayed", "int"), col("down", "Went down", "int"), col("n", "People", "int")],
                  [{k: v for k, v in r.items() if k[0] != "_" and (share or k != "answer") and (several or k != "when")} for r in mine],
                  [("Changes are in percentage points." if share else "Changes are in the units of each question.") + (f" Each time is compared with {then}, for the people who answered at both." if several else " Only people who answered both times are counted."),
                   "Each p is from " + ("a t test of each person's change that allows for the weight" if ctx.weighted else "the McNemar test" if share else "a paired t test") + (f", corrected by Holm's method for the {len(tested)} figures tested; the intervals are not corrected." if many else "."),
                   "Went up and went down go by the whole of a rating, and not only by whether the answer was a high one." if share and any(" or " in r["answer"] or " to " in r["answer"] for r in mine) else "",
                   weights_note(ctx, max(r["n"] for r in mine), what="percentages are weighted" if share else "means are weighted") if ctx.weighted else ""])
        here = [r for r in mine if r["lo"] == r["lo"]]
        if o["chart"] and here:
            shown = here if len(here) <= MOST_DOTS else sorted(here, key=lambda r: r["p"] if r["p"] == r["p"] else 2)[:MOST_DOTS]
            clear = [r for r in here if r in sure]
            top = clear and (max(clear, key=lambda r: abs(r["change"])) if share else min(clear, key=lambda r: r["p"]))
            words = f"{named(top)} {'rose' if top['change'] > 0 else 'fell'}{f" from {then} to {top['when']}" if several else ''}{f', the largest of {len(clear)} clear changes' if len(clear) > 1 and share else ''}" if top else "No clear change"
            res.chart(told(dot_chart(f"Change for the same people{f' since {then}' if several else f': {then} to {now}'}" + ("" if share else ", means"), [{"label": r["question"] + (f" ({r['answer']})" if share and several else f": {r['answer']}" if share else "") + (f": {r['when']}" if several else ""), "est": r["change"], "lo": r["lo"], "hi": r["hi"]} for r in shown],
                                     x_label="Change" + (", in percentage points" if share else ""), decimals=1 if share else 2, ref={"value": 0, "label": "No change"}),
                           words[0].upper() + words[1:],
                           f"The change in {f'{len(shown)} figures, each' if len(shown) > 1 else 'one figure,'} a dot with its 95% interval. " + listed([(r["question"] + (f" ({r['answer']})" if share else "") + (f", {r['when']}" if several else ""), r["change"]) for r in shown], most=6, suffix=" points" if share else "", decimals=1 if share else 2),
                           n=max(r["n"] for r in mine)))
    res.code = listing(rows)
    return res
