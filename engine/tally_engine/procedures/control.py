"""Control charts: whether a figure has changed, or only goes up and down as it
always has. The limits come from how far each figure is from the one before,
so a real change does not widen the limits that would show it."""

from __future__ import annotations

import math

import numpy as np
from scipy import stats

from ..datasets import Problem
from ..results import Result, as_said, col, date_in_words, fmt_n, fmt_num, in_a_line, in_step, line_chart, told
from . import Opt, Slot, procedure
from .rate import _per, once_each
from .series import SERIES, TIME, file_order, ordered

NEXT_TO = 1.128             # the average gap between two figures next to one another, in standard deviations (d2 for two)
FEWEST = 5                  # points that limits are worked out from
RISING = 7                  # figures in a row that each go the same way
KINDS = {"xmr": "Individual figures (XmR chart)", "c": "Counts (c chart)", "p": "Shares (p chart)", "u": "Rates (u chart)"}


def spread_of(z: np.ndarray) -> float:
    """How far figures in time order spread, from the gaps between neighbours."""
    return float(np.abs(np.diff(z)).mean()) / NEXT_TO


def limits(kind: str, y: np.ndarray, n: np.ndarray | None, first: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    """The average, the lower limit and the upper one at each point, three
    standard deviations either way, and how many times wider the limits of
    shares and rates are than chance alone would have them (Laney's p' and
    u'). first: how many of the points they are worked out from."""
    use, one = slice(0, first), np.ones(len(y))
    if kind == "xmr":
        mid, sd, wider = float(y[use].mean()) * one, spread_of(y[use]) * one, 1.0
    elif kind == "c":
        mid = float(y[use].mean()) * one
        sd, wider = np.sqrt(mid), 1.0
    else:
        mid = float(y[use].sum() / n[use].sum()) * one
        sd = np.sqrt(mid * ((1 - mid) if kind == "p" else 1) / n)
        with np.errstate(all="ignore"):
            wider = spread_of(((y / n - mid) / sd)[use]) if (sd > 0).all() else 1.0
        wider = wider if math.isfinite(wider) and wider > 1.1 else 1.0
        sd = sd * wider
    values = y if n is None or kind in ("xmr", "c") else y / n
    lo, hi = mid - 3 * sd, mid + 3 * sd
    if values.min() >= 0:
        lo = np.maximum(lo, 0.0)
    if kind == "p":
        hi = np.minimum(hi, 1.0)
    return mid, lo, hi, wider


def _runs(same: list, least: int) -> list[tuple[int, int]]:
    """From where to where the same thing holds, at least so many times in a
    row. A figure exactly on the average (0) neither counts nor breaks a run."""
    out, start, last, count, now = [], None, None, 0, 0
    for i, s in enumerate([*same, None]):
        if s == 0:
            continue
        if s == now:
            last, count = i, count + 1
            continue
        if now and count >= least:
            out.append((start, last))
        start, last, count, now = i, i, 1, s
    return out


def signals(v: np.ndarray, mid: np.ndarray, lo: np.ndarray, hi: np.ndarray, run: int) -> list[dict]:
    """What chance alone would seldom do: a figure outside the limits, a run
    on one side of the average, a steady climb or fall, and two of three
    near the same limit. Each with where it starts and ends."""
    close = 1e-9 * max(1.0, float(np.abs(v).max()))
    out = [{"what": "above" if v[i] > hi[i] else "below", "from": i, "to": i} for i in range(len(v)) if v[i] > hi[i] + close or v[i] < lo[i] - close]
    side = [0 if abs(d) <= close else (1 if d > 0 else -1) for d in v - mid]
    level = [{"what": "high" if side[a] > 0 else "low", "from": a, "to": b, "n": sum(1 for s in side[a:b + 1] if s)} for a, b in _runs(side, run)]
    steps = [2 if abs(d) <= close else (1 if d > 0 else -1) for d in np.diff(v)]              # two alike break a climb
    climbs = [{"what": "rose" if steps[a] > 0 else "fell", "from": a, "to": b + 1, "n": b - a + 1} for a, b in _runs(steps, RISING - 1) if steps[a] != 2]
    taken = {i for s in (*out, *level, *climbs) for i in range(s["from"], s["to"] + 1)}
    wide = np.maximum(hi - mid, mid - lo)                      # a limit cut off at 0 is nearer than three deviations, and no figure is close to it for that
    third = (v - mid) / np.where(wide > 0, wide, np.inf)
    near = []
    for i in range(len(v) - 2):
        for way in (1, -1):
            two = [j for j in range(i, i + 3) if way * third[j] > 2 / 3]
            if len(two) >= 2 and not taken & set(two):
                near.append({"what": "near the upper" if way > 0 else "near the lower", "from": two[0], "to": two[-1], "n": len(two)})
                taken |= set(two)
    return sorted([*out, *level, *climbs, *near], key=lambda s: (s["from"], s["to"]))


def like_the_last(v: np.ndarray) -> float:
    """How far each figure goes along with the one before it."""
    return float(np.corrcoef(v[:-1], v[1:])[0, 1]) if np.ptp(v[:-1]) and np.ptp(v[1:]) else 0.0


def changed_at(v: np.ndarray, mid: np.ndarray, n: np.ndarray | None) -> int:
    """The point from which it seems to have been different: where the sum of
    the gaps from the average, so far, is furthest from nought. A run by
    itself starts late or stops early, by the luck of a figure or two."""
    gaps = (v - mid) * (1 if n is None else n)
    far = np.abs(np.cumsum(gaps - gaps.mean()))[FEWEST - 1:-FEWEST]
    return FEWEST + int(far.argmax()) if len(far) else 0


def _starts(said: str, labels: list[str]) -> list[int]:
    """Where new limits start, from the periods named: as the chart has them, or in words."""
    out = []
    for part in [p.strip() for p in str(said or "").split(";") if p.strip()]:
        known = [i for i, l in enumerate(labels) if part.casefold() in (l.casefold(), date_in_words(l).casefold(), l.casefold().removesuffix(" 00:00"))]
        if not known:
            raise Problem(f"There is no period called “{part}”. Write it as the chart has it, such as “{labels[len(labels) // 2]}”.")
        out.append(known[0])
    return sorted({i for i in out if i})


def settle(ctx, slots, o) -> tuple:
    """The figures in time order, what they are out of, the kind of chart, and
    from where to where each set of limits holds."""
    base = slots["base"][0] if slots["base"] else None
    if base and base in (*slots["series"], *slots["time"]):
        raise Problem("Choose different variables: the series, its time order, and what it is out of.")
    name, y, labels = ordered(ctx, slots, [base] if base else ())
    kind = o["kind"]
    if kind in ("p", "u") and not base:
        raise Problem("Choose what the counts are out of, such as the patients seen each month.")
    n = None
    if base and kind in ("auto", "p", "u"):
        n = ordered(ctx, {**slots, "series": [base]}, [name])[1]
        if (n <= 0).any():
            raise Problem(f"{ctx.short(base)} is 0 or below in some periods, so there is no rate for them. Leave those out first.")
    if kind == "auto":
        kind = "xmr" if n is None else "p" if once_each(ctx, base, y, n) else "u"
    if kind in ("c", "p", "u") and ((y < 0).any() or not np.allclose(y, np.round(y))):
        raise Problem(f"{ctx.short(name)} has values that are not whole counts. Choose individual figures instead.")
    if kind == "p" and (y > n).any():
        raise Problem(f"{ctx.short(name)} is more than {ctx.short(base)} in some periods, so it is no share of it. Choose rates instead.")
    if np.ptp(y if n is None else y / n) == 0:
        raise Problem(f"{ctx.short(name)} is the same in every period, so there is nothing to chart.")
    given = _starts(o["since"], labels)
    ends = [0, *given, len(y)]
    parts = list(zip(ends, ends[1:]))
    if short := next((p for p in parts if p[1] - p[0] < FEWEST), None):
        raise Problem(f"There are only {short[1] - short[0]} points {'before' if short[0] == 0 else 'from'} {date_in_words(labels[given[0] if short[0] == 0 else short[0]])}, and limits need at least {FEWEST}.")
    first = int(o["first"] or 0)
    if 0 < first < FEWEST:
        raise Problem(f"Limits need at least {FEWEST} points to be worked out from.")
    if first and given:
        raise Problem("Choose one of the two: limits from the first so many points, or new limits from a period.")
    return name, base, y, n, labels, kind, parts, first


@procedure(
    "control_chart", "series", "Control chart", "Has it really changed, or is it only going up and down as it always has?",
    slots=[SERIES, TIME, Slot("base", "Out of how many", measures=("scale", "ordinal", "nominal"), min=0, types=("number",), hint="Such as patients seen, items checked or bed days, where the series is a count of some of them")],
    options=[Opt("kind", "Kind of chart", "select", "auto", (("auto", "Judge by the variables"), *KINDS.items())),
             Opt("since", "Work out new limits from", "text", "", hint="A period as the chart has it, such as one when something was done differently. Put a semicolon between two."),
             Opt("first", "Work out the limits from the first so many points (0 for all)", "number", 0, min=0, max=1000),
             Opt("run", "Points in a row on one side of the average that count as a change", "number", 8, min=6, max=12)],
    weights="ignored",
    about="Limits three standard deviations either side of the average, from the gaps between neighbouring figures (XmR), or from a count, a share or a rate. Where shares or rates vary more than chance alone would have them, their limits are widened to match (Laney).",
)
def control_chart(ctx, slots, o):
    name, base, y, n, labels, kind, parts, first = settle(ctx, slots, o)
    drawn = [limits(kind, y[a:b], None if n is None else n[a:b], first or b - a) for a, b in parts]
    mid, lo, hi = (np.concatenate([d[i] for d in drawn]) for i in range(3))
    values = y if n is None or kind not in ("p", "u") else y / n
    if (hi - lo).max() <= 0:
        raise Problem("The first of those figures are all the same, so they give no limits.")
    found = [{**s, "from": s["from"] + a, "to": s["to"] + a} for a, b in parts for s in signals(values[a:b], mid[a:b], lo[a:b], hi[a:b], int(o["run"]))]

    pct = "%" if kind == "p" and max(float(d[0][0]) for d in drawn) >= 0.01 else ""                # 0.02% of items is 2 in 10,000
    per = 100 if pct else _per([float(d[0][0]) for d in drawn], False) if n is not None else 1
    called, seen = ctx.short(name, 40), [date_in_words(l) if slots["time"] else f"point {l}" for l in labels]
    what = f"{called} as a share of {ctx.short(base, 40)}" if pct else f"{called} per {f'{per:,} ' if per > 1 else ''}{ctx.short(base, 40)}" if n is not None else called
    step = in_step([float((hi - mid).mean()) * per / 3], [float(mid.mean()) * per])
    of_so_many = f" per {f'{per:,} ' if per > 1 else ''}{ctx.short(base, 40)}" if n is not None and not pct else ""
    whole = kind in ("xmr", "c") and bool((y == np.round(y)).all())
    fig = lambda x: f"{fmt_num(per * x, 1) if pct or whole and (hi - mid).mean() > 3 else step(per * x)}{pct}"
    own = (lambda x: fmt_n(int(x))) if whole else fig               # a figure as the file has it, beside a limit that has decimals
    level = lo.max() - lo.min() < 1e-12 and hi.max() - hi.min() < 1e-12
    res = Result("Control chart")
    file_order(res, ctx, slots, evenly=False)
    span = lambda x: fig(x.min()) if fig(x.min()) == fig(x.max()) else f"{fig(x.min())} to {fig(x.max())}"
    rows = [{"part": f"{seen[a]} to {seen[b - 1]}", "n": b - a, "mid": per * float(m[0]), "lo": per * float(l[0]) if np.ptp(l) < 1e-12 else None, "hi": per * float(h[0]) if np.ptp(h) < 1e-12 else None,
             "lows": span(l), "highs": span(h)} for (a, b), (m, l, h, _) in zip(parts, drawn)]
    even = all(r["lo"] is not None and r["hi"] is not None for r in rows)
    form = "pct" if pct else "auto"
    wide = max(d[3] for d in drawn)
    res.table(f"{KINDS[kind].split(' (')[0]}: {what}", ([col("part", "Points", "text")] if len(rows) > 1 else []) + [col("n", "Number of points", "int"), col("mid", "Average", form)]
              + ([col("lo", "Lower limit", form), col("hi", "Upper limit", form)] if even else [col("lows", "Lower limit", "text"), col("highs", "Upper limit", "text")]), rows,
              [{"xmr": f"The limits are 2.66 times the average gap between one figure and the next ({step(np.mean([spread_of(y[a:b][:first or None]) for a, b in parts]) * NEXT_TO)}) either side of the average.",
                "c": "The limits are three times the square root of the average either side of it, as counts of separate events vary."}.get(kind, f"Each point has limits of its own, narrower the larger its {ctx.short(base, 40) if base else 'base'}."
                + (f" The points vary more than chance alone would have them, so the limits are {fmt_num(wide, 1)} times as wide as they would be otherwise (Laney’s {kind}′ chart)." if wide > 1 else "")),
               f"The limits come from the first {first} points." if first else "", "A lower limit below 0 is drawn at 0." if values.min() >= 0 and (lo == 0).any() else ""])
    place = lambda s: seen[s["from"]] if s["from"] == s["to"] else f"{seen[s['from']]} to {seen[s['to']]}"
    told_as = lambda s: {"above": "Above the upper limit", "below": "Below the lower limit", "high": f"{s.get('n')} in a row above the average", "low": f"{s.get('n')} in a row below the average",
                         "rose": f"Rose {s.get('n')} times in a row", "fell": f"Fell {s.get('n')} times in a row"}.get(s["what"], f"{s.get('n')} of 3 close to {s['what'].removeprefix('near ')} limit")
    if found:
        res.table("What stands out", [col("when", "When", "text"), col("value", "Figure", "text"), col("why", "Why", "text")],
                  [{"when": place(s), "value": own(values[s["from"]]) if s["from"] == s["to"] else f"{own(values[s['from']:s['to'] + 1].min())} to {own(values[s['from']:s['to'] + 1].max())}", "why": told_as(s)} for s in found],
                  ["Even with nothing going on, about 1 chart in 8 of 24 points shows one of these, and 1 in 5 of 36."])
    # Where one change is all there was, each side of it holds to its own limits.
    lasting = [s for s in found if s["what"] in ("high", "low")]
    at = changed_at(values, mid, n) if lasting and len(parts) == 1 and not first else 0
    sides = [(slice(0, at), at), (slice(at, None), len(y) - at)] if at else []
    judged = [limits(kind, y[s], None if n is None else n[s], k) for s, k in sides]
    left = [s for (part, _), (m, l, h, _) in zip(sides, judged) for s in signals(values[part], m, l, h, int(o["run"]))]
    once = at and not any(s["what"] in ("high", "low", "rose", "fell") for s in left) and sum(s["what"] in ("above", "below") for s in left) <= len(y) / 10
    along = float(stats.spearmanr(np.arange(len(y)), values)[0])
    way = 0 if once or not found or abs(along) < 0.85 else 1 if along > 0 else -1               # it climbs, or falls, the whole way
    change = (seen[at], fig(judged[0][0][0]), fig(judged[1][0][0]), judged[1][0][0] > judged[0][0][0],
              [(part.start or 0) + i for (part, _), (m, l, h, _) in zip(sides, judged) for i in np.flatnonzero((values[part] < l) | (values[part] > h) | (np.abs(values[part] - m) > (hi - mid)[part]))]) if once else None
    steps = _steps(parts, drawn, seen, fig, called) if len(parts) > 1 else ("", "")
    words = _in_words(what, found, seen, values, mid, lo, hi, fig, own, level, len(y), change, way)
    res.plain(f"{steps[0]} {words if found else 'Within each of those times nothing else stands out.'}" if steps[0] else words)
    out = [s for s in found if s["what"] in ("above", "below")]
    res.sentence(f"The {ctx.short(name, 40)} control chart ({KINDS[kind].split('(')[1].rstrip(')')}, {fmt_n(len(y))} points) had a mean of {', then '.join(fig(float(d[0][0])) for d in drawn)}{of_so_many}" + (f" and limits of {fig(lo[0])} to {fig(hi[0])}" if level else "")
                 + (f", with {len(out) or 'no'} {'point' if len(out) == 1 else 'points'} outside the limits and {len(found) - len(out) or 'no'} other {'signal' if len(found) - len(out) == 1 else 'signals'} of a change." if found else ", and no sign of a change."))
    if len(y) < 12:
        res.notice(f"With only {len(y)} points the limits are rough. They settle at about 20.", "warn")
    if once:
        res.notice(f"The limits here are of the whole time. The time before the change and the time after can each be judged by limits of their own, with new ones from {date_in_words(labels[at])}.")
        res.then(f"Work out new limits from {date_in_words(labels[at])}", options={"since": labels[at]})
    lean = like_the_last(values) if len(y) >= 20 else 0.0
    cuts = sorted({0, len(y), *(i for s in lasting for i in (s["from"], s["to"] + 1))})
    if lean > 0.6 and not way and kind == "xmr" and like_the_last(np.concatenate([values[a:b] - values[a:b].mean() for a, b in zip(cuts, cuts[1:])])) > 0.3:        # a change of level by itself would do as much
        res.notice(f"Each figure is much like the one before it (r = {fmt_num(lean, 2)}), as with a stock, a running total or a season. Limits taken from the gaps between neighbours are then too narrow, and a run needs no cause of its own.", "warn")
    marked = {i for s in found for i in range(s["from"], s["to"] + 1)}
    outside = [s["from"] for s in out]
    named = set(sorted(outside, key=lambda i: -abs(values[i] - mid[i]))[:4])          # more names than that lie over one another
    series = [{"name": what, "values": [per * float(v) for v in values]},
              {"name": "Average", "values": [per * float(m) for m in mid], "lo": [per * float(l) for l in lo], "hi": [per * float(h) for h in hi], "dashed": True, "step": len(parts) > 1, "bands": ["Between the limits"]}]
    res.chart(told(line_chart(f"{what} over time{', with an open dot where it stands out' if marked else ''}", labels, series, x_label=ctx.short(slots["time"][0], 40) if slots["time"] else "Point", y_label=what, suffix=pct, studio=False,
                              points=[{"series": what, "x": labels[i], "y": per * float(values[i]), "label": f"{seen[i]}, {own(values[i])}" if i in named else "", "open": True} for i in sorted(marked)]),
                   steps[1] or _headline(called, found, seen, own, values, change, way),
                   f"A line of {what} over {fmt_n(len(y))} points, with the average dashed, the limits shaded and a dot at each point that stands out" + (f", {fig(lo[0])} to {fig(hi[0])}" if level else "") + ". "
                   + ("What stands out: " + "; ".join(f"{place(s)}, {told_as(s)[0].lower()}{told_as(s)[1:]}" for s in found[:6]) + (" and more" if len(found) > 6 else "") + "." if found else "Every point is inside the limits, in no pattern."),
                   n=len(y), n_label="points"))
    res.code = _script(ctx, name, base if n is not None else None, slots["time"], kind, parts, first, wide > 1)
    return res


def _steps(parts, drawn, seen, fig, called) -> tuple[str, str]:
    """What the average was in each of the times that have limits of their
    own, and whether the step from one to the next is more than chance."""
    each = [float(d[0][0]) for d in drawn]
    said = f"The average of {called} was " + ", then ".join(f"{fig(m)} from {seen[a]}" if a else f"{fig(m)} until {seen[b - 1]}" for (a, b), m in zip(parts, each)) + "."
    if len(parts) > 2:
        return said, f"{called} had an average of {', then '.join(map(fig, each))}"
    spread = [float((d[2] - d[0]).mean()) / 3 for d in drawn]
    apart = abs(each[1] - each[0]) > 3 * math.sqrt(sum(s ** 2 / (b - a) for s, (a, b) in zip(spread, parts)))
    if not apart:
        return said + " A step of that size could easily come of its usual ups and downs.", f"{called} was much the same before and after {seen[parts[1][0]]}"
    return said + " That is a bigger step than its usual ups and downs would make.", f"{called} {'rose' if each[1] > each[0] else 'fell'} from an average of {fig(each[0])} to {fig(each[1])} from {seen[parts[1][0]]}"


def _script(ctx, name: str, base: str | None, time: list[str], kind: str, parts: list[tuple[int, int]], first: int, wider: bool) -> str:
    """The same limits in a few lines of Python."""
    chosen = [name, *([base] if base else []), *time]
    sd = {"c": "np.sqrt(mean) * np.ones(len(v))", "p": "np.sqrt(mean * (1 - mean) / n[a:b])", "u": "np.sqrt(mean / n[a:b])"}
    use = f"a:a + {first}" if first else "a:b"
    of = "[:%d]" % first if first else ""
    lines = [f"d = df{f'.sort_values({time[0]!r})' if time else ''}.dropna(subset={chosen!r})", f"e = d[{name!r}].to_numpy(dtype=float)", *([f"n = d[{base!r}].to_numpy(dtype=float)"] if base else []),
             f"for a, b in {parts!r}:", f"    v = e[a:b]{' / n[a:b]' if base else ''}", f"    mean = {f'e[{use}].sum() / n[{use}].sum()' if base else f'v{of}.mean()'}"]
    lines += [f"    sd = np.abs(np.diff(v{of})).mean() / {NEXT_TO} * np.ones(len(v))"] if kind == "xmr" else [f"    sd = {sd[kind]}"]
    if wider:
        lines += [f"    sd = sd * max(1, np.abs(np.diff(((v - mean) / sd){of})).mean() / {NEXT_TO})      # Laney"]
    lines += ["    low, high = mean - 3 * sd, mean + 3 * sd", "    print(mean, low, high)", "    print('Outside the limits:', [(a + i + 1, x) for i, x in enumerate(v) if x < low[i] or x > high[i]])"]
    return ctx.code_intro(chosen) + "\n".join(lines) + "\n"


def _in_words(called, found, seen, values, mid, lo, hi, fig, own, level, n, change, way) -> str:
    """What the chart says, for somebody who has not seen one."""
    label = called
    (called, fig), (_, own) = as_said(label, fig), as_said(label, own)
    if found and all(s["what"].startswith("near") for s in found):
        s = found[0]
        return f"There is a faint sign of a change in {called}: {s['n']} of 3 figures in a row, from {seen[s['from']]}, are close to {s['what'].removeprefix('near ')} limit. By itself that is weak evidence, so see what comes next."
    if not found:
        inside = f"between {fig(lo[0])} and {fig(hi[0])}, the limits of its usual ups and downs" if level else "inside the limits of its usual ups and downs"
        return f"Nothing stands out. All {fmt_n(n)} figures for {called} are {inside}, and they make no pattern. A single high or low one inside them needs no explaining."
    if way:
        return (f"{called[0].upper()}{called[1:]} goes {'up' if way > 0 else 'down'} over the whole time, from {own(values[0])} in {seen[0]} to {own(values[-1])} in {seen[-1]}. ".replace(" in point ", " at point ")
                + "A control chart is for a figure that should hold steady, so its limits say little here. Chart what it gains from one time to the next, or look at the trend instead.")
    said, runs = [], [s for s in found if s["what"] in ("high", "low")]
    if runs:
        s = runs[-1]
        since = f"Every figure from {seen[s['from']]} on, {s['n']} in all, is" if s["to"] >= n - 2 else f"The {s['n']} figures from {seen[s['from']]} to {seen[s['to']]} are all"
        said.append(f"{since} {'above' if s['what'] == 'high' else 'below'} the average of {fig(mid[s['from']])}.")
    out = [s for s in found if s["what"] in ("above", "below")]
    if out:
        one = [f"{seen[s['from']]} ({own(values[s['from']])}) is {'above' if s['what'] == 'above' else 'below'} {'the' if level else 'its'} {'upper' if s['what'] == 'above' else 'lower'} limit of {fig((hi if s['what'] == 'above' else lo)[s['from']])}" for s in out]
        said.append(f"{one[0][0].upper()}{one[0][1:]}." if len(out) == 1 else f"{len(out)} of the {fmt_n(n)} figures are outside the limits of its usual ups and downs." if len(out) > n / 4 else f"{len(out)} figures are outside the limits of its usual ups and downs: {in_a_line([f'{seen[s['from']]} ({own(values[s['from']])})' for s in out])}.")
    for s in [s for s in found if s["what"] in ("rose", "fell")][:1]:
        said.append(f"It {s['what']} {s['n']} times in a row, from {own(values[s['from']])} in {seen[s['from']]} to {own(values[s['to']])} in {seen[s['to']]}.".replace(" in point ", " at point "))
    lasting = any(s["what"] in ("high", "low", "rose", "fell") for s in found)
    if change:
        said.insert(1, "The change seems to have come at about {}: the average was {} until then and {} since.".format(*change))
        said[2:] = [f"Even so, {in_a_line([f'{seen[i]} ({own(values[i])})' for i in change[4]])} {'stand' if len(change[4]) > 1 else 'stands'} out."] if change[4] else []
    return f"{called[0].upper()}{called[1:]} has done more than go up and down as chance would have it. " + " ".join(said) + (" Ask what was different." if change else " That looks like a lasting change, so ask what was different." if lasting else " Ask what was different then.")


def _headline(called, found, seen, own, values, change, way) -> str:
    if change:
        when, before, after, up, _ = change
        return f"{called} {'rose' if up else 'fell'} at about {when}, from an average of {before} to {after}"
    if way:
        return f"{called} goes {'up' if way > 0 else 'down'} over the whole time"
    if not found:
        return f"{called} goes up and down as chance would have it"
    s = next((s for s in reversed(found) if s["what"] in ("high", "low")), None) or next((s for s in found if s["what"] in ("rose", "fell")), None) or found[0]
    return {"high": f"{called} ran above its average from {seen[s['from']]} to {seen[s['to']]}" if s["to"] < len(seen) - 2 else f"{called} has been above its average since {seen[s['from']]}", "low": f"{called} ran below its average from {seen[s['from']]} to {seen[s['to']]}" if s["to"] < len(seen) - 2 else f"{called} has been below its average since {seen[s['from']]}",
            "rose": f"{called} rose {s.get('n')} times in a row, up to {seen[s['to']]}", "fell": f"{called} fell {s.get('n')} times in a row, down to {seen[s['to']]}",
            "above": f"{called} was out of the ordinary in {seen[s['from']]} ({own(values[s['from']])})", "below": f"{called} was out of the ordinary in {seen[s['from']]} ({own(values[s['from']])})"}.get(
                s["what"], f"{called} was close to its limit around {seen[s['from']]}").replace(" in point ", " at point ")
