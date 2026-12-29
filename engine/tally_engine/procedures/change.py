"""Change between waves: how each question has moved since the wave before,
or since the first, with what chance alone could give."""

from __future__ import annotations

import math
import re
from dataclasses import replace

import numpy as np
from scipy import stats

from .. import ratings, survey
from ..datasets import Problem, missing_mask, text_key
from ..models import holm
from ..results import Result, col, dot_chart, fmt_num, fmt_p, line_chart, listed, significant, told
from . import WEIGHT_COL as W, Opt, Slot, procedure
from .describe import CAT, SMALL_BASE, YES, chi_square_table, proportion_ci, shared_answers, small_base_notice, weights_note
from .grid import together

MOST_WAVES = 12
MOST_ANSWERS = 12           # answers of one question given a line each
MOST_LINES = 8              # lines a chart of the waves can hold and still be read
MOST_DOTS = 40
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
            if len(given) > 1 and len(there) >= SMALL_BASE and all(v == there[0] for v in there):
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
                           f"The change in {len(shown)} figures from {since} to {heads[-1]}, each a dot with its 95% interval. " + listed([(ctx.short(r["_name"]), r["change"]) for r in shown], most=6, decimals=1 if share else 2) + ".",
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
