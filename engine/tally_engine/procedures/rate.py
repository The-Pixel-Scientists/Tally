"""Rates: how many there were, out of how many people or how much time. The
deaths of three regions say little until they are set against how many live
in each."""

from __future__ import annotations

import math
import re

import numpy as np
from scipy import stats

from .. import counted
from ..datasets import Problem
from ..happened import control_of
from ..ratings import in_order
from ..results import Result, chance, col, dot_chart, fmt_n, fmt_num, fmt_p, significant, told
from . import Opt, Slot, procedure

PER = (100, 1_000, 10_000, 100_000, 1_000_000)
MOST = 100                  # groups
Z = 1.959963984540054
# What a count is set against, by its heading. The ones in OUT_OF (counted.py) are of things that each count once at most.
AT_RISK = re.compile(r"population|\b(?:person|patient|woman|child|life|staff|employee|worker|device|catheter|line|bed|vehicle|passenger)[- ]*(?:years?|months?|weeks?|days?|hours?|miles|km|kilomet(?:re|er)s)\b|\bpyrs?\b|years? (?:at risk|of follow[- ]?up)|"
                     r"\bat risk\b|\bexposure\b|\bdenominator\b|\b(?:list|panel|cohort|class|roll) size\b|\bhead ?count\b|\bresidents\b|\binhabitants\b|\bhours worked\b|\bmiles (?:driven|travelled)\b", re.I)
ONE_EACH = re.compile(r"^\s*(?:(?:number|no\.?|total|all|count)[ ]?(?:of)?[ ]?)?(?:(?:live )?births|appointments|admissions|discharges|referrals|calls|orders|deliveries|operations|procedures|applications|applicants|candidates|entries|entrants|attempts|leads|emails sent|matches played|games played|played)\s*$", re.I)
# Things that were gone through, some of them with a fault or late: calls taken, items checked, patients seen
_THINGS = r"appointments|calls|orders|deliveries|operations|procedures|applications|referrals|patients|people|customers|clients|cases|items|units|parts|pieces|products|batches|samples|tests|scans|records|forms|letters|parcels|invoices|claims|trips|flights|trains|jobs|tickets|requests|lines"
GONE_THROUGH = re.compile(rf"^\s*(?:(?:number|no\.?|total|all|count)[ ]?(?:of)?[ ]?)?(?:{_THINGS}) (?:taken|received|handled|made|seen|served|treated|discharged|admitted|checked|inspected|produced|tested|reported on|shipped|dispatched|sent|processed|completed|closed|run|audited|reviewed|offered|answered|dispensed|issued|scanned|picked|packed|delivered|arrived|attended|booked|raised)\s*$|^\s*(?:inspected|checked|produced|eligible|booked|bookings)\s*$", re.I)

# How many there is room for, and those who took the room up: 14 booked of 16 places is 88% full
ROOM_FOR = re.compile(r"^\s*(?:(?:number|no\.?|total|max(?:imum)?|full)[ ]?(?:of)?[ ]?)?(?:(?:class |room |venue |seating |event )?capacity|(?:class |course )?(?:places|seats|spaces|beds|pitches|rooms|desks|bays|slots|covers|tickets)(?: (?:available|offered|on offer|provided|for sale|in total))|(?:beds|seats|places|spaces|pitches))\s*$", re.I)
TOOK_IT_UP = re.compile(r"^\s*(?:(?:number|no\.?|total|count)[ ]?(?:of)?[ ]?)?(?:(?:class |course |online )?(?:booked|bookings|attended|attendance|attendees|enrolled|enrolments?|occupied|filled|taken(?: up)?|sold|on roll|pupils|residents|delegates|sign[- ]?ups)|(?:places|seats|spaces|beds|pitches|rooms|desks|bays|slots|tickets) (?:booked|filled|taken|sold|occupied|used))\s*$", re.I)


# Whatever else was looked at or could have been, where the count is of the same: ponds with newts of the ponds surveyed
_LOOKED_AT = re.compile(r"^\s*(?:(?:number|no\.?|total)[ ]?(?:of)?[ ]?)?(?:(?P<things>[a-z]{3,}s) (?:surveyed|checked|inspected|sampled|sown|laid|planted|scheduled|knocked|visited|asked|tested|examined|screened|monitored|assessed|possible|offered|available|planned|due|expected|attempted|played|set|trapped|ringed|contacted|in total)"
                        r"|(?:possible|scheduled|available|planned|expected|total|all) (?P<these>[a-z]{3,}s))\s*$", re.I)


# How far people went, from being shown something to paying for it. Each is some of the one before
_WENT = [re.compile(rf"\s*(?:(?:number|no\.?|total|count) (?:of )?)?(?:{x})\s*", re.I) for x in (
    r"impressions|times shown|shown", r"(?:emails?|letters?|texts?|leaflets?|messages?|invitations?|invites?|surveys?) sent(?: out)?|sent(?: out)?|mailed|invited|recipients", r"(?:emails? )?delivered",
    r"(?:emails? )?open(?:s|ed)|unique opens", r"(?:link |unique )?click(?:s|ed)|click[- ]?throughs|(?:web(?:site)? |page )?visit(?:s|ors)|sessions", r"enquir(?:ies|ed)|inquir(?:ies|ed)|leads|sign[- ]?ups|signed up|registrations|registered|applications|applied|applicants|trials started",
    r"shortlisted|interview(?:s|ed)|qualified(?: leads)?|quotes(?: sent)?|quoted", r"offers(?: made)?|offered", r"orders|sales|purchases|conversions|converted|bought|paid|accepted|hired|appointed|joined|attended|completed")]


def how_far_along(said: str) -> int | None:
    said = said.replace("_", " ")
    return next((i for i, x in enumerate(_WENT) if x.fullmatch(said)), None)


def one_after_another(called: list[str], counts: list[np.ndarray]) -> list[tuple[int, int, float]]:
    """Of how many were shown, clicked and signed up, each as a share of the
    one before: (which, of which, per cent). Nothing unless every row says so."""
    at = [how_far_along(x) for x in called]
    steps = sorted((i for i, x in enumerate(at) if x is not None), key=lambda i: at[i])
    if len(steps) < 2 or len({at[i] for i in steps}) < len(steps):
        return []
    whole = np.logical_and.reduce([np.isfinite(counts[i]) for i in steps])
    each = {i: counts[i][whole] for i in steps}
    if whole.sum() < 2 or any((x < 0).any() or (x != np.round(x)).any() for x in each.values()) or any((each[b] > each[a]).any() or each[a].sum() <= 0 for a, b in zip(steps, steps[1:])):
        return []
    return [(b, a, 100 * float(each[b].sum()) / float(each[a].sum())) for a, b in zip(steps, steps[1:])]


def some_of_those(count: str, of: str) -> bool:
    """Whether two headings are of the same things, some of them and all
    that were looked at: Sessions absent, and Possible sessions."""
    if (at := how_far_along(of)) is not None and (on := how_far_along(count)) is not None:
        return on > at                      # Sign-ups, beside Clicks
    if not (m := _LOOKED_AT.match(of.replace("_", " "))):
        return False
    bare, things = " ".join(count.replace("_", " ").split()), re.escape(m["things"] or m["these"])
    if re.fullmatch(r"(?:hatched|fledged|germinated|survived|infected|positive|occupied|damaged|diseased|flowered|failed|answered|returned|completed|passed)", bare, re.I):          # Hatched, beside Eggs laid
        return True
    return bool(re.match(rf"(?:(?:number|no\.?) (?:of )?)?{things} \w+|(?:(?:number|no\.?) (?:of )?)?\w+ {things}$", bare, re.I)) and not _LOOKED_AT.match(bare)


# Numbers that are no count of anything, beside those in NOT_COUNTS
_NO_COUNT = re.compile(r"\b(?:hosp|case|pat|sch|school|site|unit|shop|store|acc|rec)\w{0,5} ?(?:no|num|nr|id)\b|\b(row number|no heading|periods?|visits?|waves?|rounds?|study|trial|strat(a|um)|blocks?|cent(er|re)|replicates?|grade|level|types?|ref|grp|groups?|class|gdp|prop(ortion)?|per|pc|month|week|day|quarter|temp(erature)?|places?|positions?|rank(ing)?|finish)\b", re.I)

# Measured and not counted: 3,900 tonnes of 9,000 are not 9,000 things that each went one way or the other
MEASURED = re.compile(r"\b(?:tonn(?:e|age)s?|tons?|kg|kilos?|kilograms?|grams?|lit(?:re|er)s?|gallons?|pints?|[kmg]wh?|[kmg]w ?h|met(?:re|er)s|miles|km|hectares?|acres?|cubic|minutes|mins|hours|hrs)\b|\((?:g|l|t|m|ml|m[²³23]|ha)\)|[£$€]", re.I)


def out_of(said: str) -> bool:
    """Whether a heading is of what a count is set against. Base, size and
    sample alone may be anything: a baseline, a floor, a specimen."""
    said = said.replace("_", " ")
    return not re.fullmatch(r"\s*(base|size|sample)\s*", said, re.I) and bool(AT_RISK.search(said) or ONE_EACH.search(said) or GONE_THROUGH.search(said) or counted.OUT_OF.search(said))


def counts_of(said: str) -> bool:
    """Whether a heading may be of a count, and not of a figure worked out."""
    plain = said.replace("_", " ")
    return not counted.NOT_COUNTS.search(plain) and not MEASURED.search(plain) and not _NO_COUNT.search(plain) and not out_of(said)


_JUST_A_COUNT = re.compile(r"(?:the )?(?:counts?|n|number|numerators?|num|obs(?:erved)?|total|frequency|freq)", re.I)


def once_each(ctx, base: str, events: np.ndarray, n: np.ndarray, of: str = "") -> bool:
    """Whether the base counts things that it happened to once at most, as
    visitors who bought, and not time or a population it could happen in
    many times. of: the variable that counts the events: places are each
    booked once, and may have several falls."""
    said = counted.said_as(ctx.var(base)).replace("_", " ")
    return not AT_RISK.search(said) and (out_of(said) or bool(ROOM_FOR.search(said) and of and TOOK_IT_UP.search(counted.said_as(ctx.var(of)).replace("_", " "))) or bool(of) and some_of_those(counted.said_as(ctx.var(of)), said)) and bool((events <= n).all() and (n == np.round(n)).all())


def apart_by(e: np.ndarray, n: np.ndarray, rows_of: list, once: bool) -> tuple[float, int]:
    """How far the rows of a group differ, in times what chance would give,
    and on how many degrees of freedom (Pearson's estimate, as R's
    quasipoisson has it). 1 where chance is enough, where there is a row to
    a group, and where so few are expected in a row that nobody can say."""
    fitted, met = np.zeros(len(e)), 0
    for r in rows_of:
        fitted[r] = n[r] * e[r].sum() / n[r].sum()
        met += int(e[r].sum() > 0)
    use = fitted > 0
    left = int(use.sum()) - met
    if left < 1 or np.mean(fitted[use] >= 1) < 0.8 or once and (fitted[use] >= n[use]).any():
        return 1.0, left
    phi = float(((e[use] - fitted[use]) ** 2 / (fitted[use] * ((1 - fitted[use] / n[use]) if once else 1))).sum()) / left
    return (phi, left) if phi > 1 and stats.chi2.sf(phi * left, left) < 0.05 else (1.0, left)


def interval(e: float, n: float, once: bool, phi: float, df: float) -> tuple[float, float]:
    """The 95% interval of a rate: Wilson's for a share, the exact Poisson
    one for a rate, and one on the log scale where the rows of a group
    differ by more than chance (phi)."""
    if phi > 1 and e > 0:
        half = float(stats.t.ppf(0.975, df)) * math.sqrt(phi / e)
        return e / n * math.exp(-half), min(e / n * math.exp(half), 1.0 if once else math.inf)
    if once:
        p, z2 = e / n, Z * Z
        middle, half = (p + z2 / (2 * n)) / (1 + z2 / n), Z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / (1 + z2 / n)
        return max(0.0, middle - half) if e else 0.0, min(1.0, middle + half) if e < n else 1.0
    return float(stats.chi2.ppf(0.025, 2 * e)) / 2 / n if e else 0.0, float(stats.chi2.ppf(0.975, 2 * e + 2)) / 2 / n


def test(e: np.ndarray, n: np.ndarray, once: bool, phi: float, df: float) -> dict:
    """Whether the groups' rates differ: exact for two groups, chi-square
    for more, and F where the rows of a group differ by more than chance."""
    g, whole = len(e), e.sum() / n.sum()
    expected = n * whole
    chi = float(((e - expected) ** 2 / expected).sum())
    if once:
        chi = chi / (1 - whole) if whole < 1 else math.nan
    out = {"chi": chi, "df": g - 1}
    if phi > 1:
        f = chi / (g - 1) / phi
        return out | {"name": "f", "f": f, "p": float(stats.f.sf(f, g - 1, df))}
    if g == 2:
        p = float(stats.fisher_exact([[e[0], n[0] - e[0]], [e[1], n[1] - e[1]]])[1]) if once else float(stats.binomtest(int(e[0]), int(e.sum()), float(n[0] / n.sum())).pvalue)
        return out | {"name": "exact", "p": p}
    return out | {"name": "chi", "p": float(stats.chi2.sf(chi, g - 1)), "least": float(expected.min())}


def on_one_mix(e: np.ndarray, n: np.ndarray, rows_of: list, parts: list, once: bool, phi: float, df: float) -> tuple[np.ndarray, np.ndarray, list]:
    """Each group's rate as it would be if every group were made up alike,
    as all of them are together (direct standardisation): the rates, the
    variances of their logs, and their 95% intervals (Fay and Feuer 1997,
    or on the log scale for shares and for rows that differ by more than
    chance). parts: the rows of each age, or whatever is held steady."""
    share = np.array([n[p].sum() for p in parts])
    share = share / share.sum()
    a = np.array([[e[r & p].sum() for p in parts] for r in rows_of])
    b = np.array([[n[r & p].sum() for p in parts] for r in rows_of])
    each = a / b
    rate = (share * each).sum(axis=1)
    var = phi * (share ** 2 * each * ((1 - each) if once else 1) / b).sum(axis=1)
    ends = []
    for y, v, most in zip(rate, var, (share / b).max(axis=1)):
        if not once and phi == 1:
            up = v + most ** 2
            ends.append((v / (2 * y) * float(stats.chi2.ppf(0.025, 2 * y * y / v)) if v else 0.0, up / (2 * (y + most)) * float(stats.chi2.ppf(0.975, 2 * (y + most) ** 2 / up))))
        elif v:
            half = (float(stats.t.ppf(0.975, df)) if phi > 1 else Z) * math.sqrt(v) / y
            ends.append((y * math.exp(-half), min(y * math.exp(half), 1.0 if once else math.inf)))
        else:
            ends.append((math.nan, math.nan))
    return rate, np.divide(var, rate ** 2, out=np.full(len(rate), np.nan), where=rate > 0), ends


def test_logs(rate: np.ndarray, var: np.ndarray, phi: float, df: float) -> dict:
    """Whether rates put on one mix differ, from their logs. A group with
    none has no log, and is left out."""
    use = np.isfinite(var) & (var > 0)
    log, w = np.log(rate[use]), 1 / var[use]
    q, d = float((w * (log - (w * log).sum() / w.sum()) ** 2).sum()), int(use.sum()) - 1
    if d < 1:
        return {"name": "chi", "chi": math.nan, "df": 0, "p": math.nan}
    return {"name": "f", "chi": q * phi, "df": d, "f": q / d, "p": float(stats.f.sf(q / d, d, df))} if phi > 1 else {"name": "chi", "chi": q, "df": d, "p": float(stats.chi2.sf(q, d))}


def _per(rates: list[float], once: bool) -> int:
    seen = [r for r in rates if r > 0]
    return 100 if not seen or once and max(seen) >= 0.001 else next((p for p in PER if min(seen) * p >= 1), PER[-1])


@procedure(
    "rates", "compare", "Compare rates", "How often did it happen, for how many people or how much time, and do the groups differ?",
    slots=[Slot("events", "How many it happened to, or how many times", measures=("scale", "ordinal", "nominal"), hint="A count, such as deaths, cases, accidents or sales"),
           Slot("base", "Out of how many, or how much time", measures=("scale", "ordinal", "nominal"), hint="Such as population, person-years, visitors or bed days"),
           Slot("by", "Groups to compare", types=("number", "text"), min=0),
           Slot("within", "On the same mix of", types=("number", "text"), min=0, hint="Such as age band, so that an older place is not taken for a sicker one")],
    options=[Opt("per", "Rates for every", "select", "auto", (("auto", "Whichever reads best"), *((str(p), f"{p:,}") for p in PER))),
             Opt("kind", "What it is out of", "select", "auto", (("auto", "Judge by the heading"), ("once", "People or things that count once at most"), ("many", "A population or time, in which it can happen many times"))),
             Opt("against", "The group the others are compared with", "text", "", levels_of="by"),
             Opt("chart", "Chart of the rates", "check", True)],
    weights="ignored",
    about="One row for each place, group or period, with a count and what it is out of. The rows of a group are added up first. Rates have exact Poisson intervals, or Wilson's where each thing counts once at most, and the ratio of each group's rate to the first or the control group's. Where the rows of a group differ by more than chance, the intervals and the test allow for it.",
)
def rates(ctx, slots, o):
    ev, base = slots["events"][0], slots["base"][0]
    by = slots["by"][0] if slots["by"] else None
    within = slots["within"][0] if slots["within"] else None
    chosen = [v for v in (ev, base, by, within) if v]
    if len(set(chosen)) < len(chosen):
        raise Problem("Choose different variables: the count, what it is out of, and the groups.")
    if within and not by:
        raise Problem(f"Choose the groups to compare as well. {ctx.short(within)} is held steady between them.")
    df = ctx.frame(chosen, numeric=[ev, base])
    df = df[df[base] != 0] if (df.loc[df[base] == 0, ev] == 0).all() else df
    if not len(df):
        raise Problem("No case has a value for all of these.")
    e_, n_ = df[ev].to_numpy(dtype="float64"), df[base].to_numpy(dtype="float64")
    what, of = ctx.short(ev, 40), ctx.short(base, 40)
    rated = "rate" if _JUST_A_COUNT.fullmatch(what) else f"rate of {what}"                     # "the rate of Count" says nothing
    if (e_ < 0).any() or (e_ != np.round(e_)).any():
        raise Problem(f"{what} has values that are not whole numbers from 0 up, so it cannot be a count of how many times something happened.")
    if (n_ <= 0).any():
        raise Problem(f"{of} is 0 or below for some rows that have a count, so there is nothing to set the count against.")
    once = o["kind"] == "once" or o["kind"] == "auto" and once_each(ctx, base, e_, n_, ev)
    if once and (e_ > n_).any():
        raise Problem(f"{what} is more than {of} in some rows, so it cannot be out of those. Choose “A population or time” under Options if it can happen more than once.")
    if e_.sum() == 0:
        raise Problem(f"{what} is 0 all the way down, so there is no rate to give.")
    levels = ctx.levels(by, df[by]) if by else [None]
    if by:
        ctx.told_apart(by, levels, "group")
    if len(levels) > MOST:
        raise Problem(f"{ctx.short(by)} has {len(levels):,} groups, and this compares up to {MOST}.")
    names = ctx.level_labels(by, levels) if by else [f"All {len(df):,} rows"]
    rows_of = [(df[by] == l).to_numpy() if by else np.ones(len(df), dtype=bool) for l in levels]
    e, n = np.array([e_[r].sum() for r in rows_of]), np.array([n_[r].sum() for r in rows_of])

    parts = [(df[within] == l).to_numpy() for l in ctx.levels(within, df[within])] if within else []
    if len(parts) > MOST:
        raise Problem(f"{ctx.short(within)} has {len(parts):,} groups, and this takes up to {MOST}.")
    if within and (gap := next(((names[i], ctx.level_labels(within, ctx.levels(within, df[within]))[j]) for i, r in enumerate(rows_of) for j, p in enumerate(parts) if not n_[r & p].sum()), None)):
        raise Problem(f"{gap[0]} has no {of} where {ctx.short(within)} is “{gap[1]}”, so it cannot be put on the same mix as the others. Put some groups of {ctx.short(within)} together, or leave {gap[0]} out with a filter.")
    phi, left = apart_by(e_, n_, [r & p for r in rows_of for p in parts] if within else rows_of, once)
    spread = phi > 1
    rate = e / n
    per = int(o["per"]) if o["per"] != "auto" else _per(list(rate), once)
    unit = "%" if per == 100 and once else f"per {per:,} {of[0].lower() + of[1:] if of[1:2].islower() else of}"
    shown = lambda r: f"{fmt_num(per * r, 1 if per * r >= 10 or unit == '%' and per * r >= 1 else 2)}{'%' if unit == '%' else ''}"
    ends = [interval(a, b, once, phi, left) for a, b in zip(e, n)]
    bare, logs = rate, np.divide(phi, e, out=np.full(len(e), np.nan), where=e > 0) - (phi / n if once else 0)
    mix = ctx.short(within, 40) if within else ""
    places = "pct" if unit == "%" else "num"
    res = Result("Rates")
    head = "Rate (%)" if unit == "%" else f"Rate {unit}"
    table = [{"group": names[i], "events": e[i], "base": n[i], "rate": per * rate[i], "lo": per * ends[i][0], "hi": per * ends[i][1]} for i in range(len(levels))]
    if within:
        rate, logs, ends = on_one_mix(e_, n_, rows_of, parts, once, phi, left)
        for i, r in enumerate(table):
            r.update(same=per * rate[i], same_lo=per * ends[i][0], same_hi=per * ends[i][1])
    whole = interval(e.sum(), n.sum(), once, phi, left)
    if by:
        table.append({"group": "All of them", "events": e.sum(), "base": n.sum(), "rate": per * e.sum() / n.sum(), "lo": per * whole[0], "hi": per * whole[1]})
    res.table("Rates", [col("group", ctx.short(by, 30) if by else "", "text"), col("events", what, "int"), col("base", of, "int" if (n == np.round(n)).all() else "num"), col("rate", head, places), col("lo", "95% CI from", places), col("hi", "to", places),
                        *([col("same", f"On one mix of {mix}", places), col("same_lo", "95% CI from", places), col("same_hi", "to", places)] if within else [])], table,
              [f"On one mix of {mix}: what the rate would be if each group were made up as all of them are together (direct standardisation)." if within else "",
               f"{len(df):,} rows, added up for each group." if by and len(df) > len(levels) else "",
               "Wilson's intervals for a share." if once and not spread else "Intervals from the Poisson distribution, for counts of things that happen on their own." if not spread else ""])
    if spread:
        res.notice(f"The rows of one group differ more than chance would have them ({fmt_num(phi, 1)} times as much), so {'other things matter besides these groups' if by else 'the rate is not the same all over'}. The intervals{' and the test' if by else ''} are wider to allow for it.")
    if not by:
        res.plain(f"{'The rate' if rated == 'rate' else what}: {shown(rate[0])}{'' if unit == '%' else ' ' + unit}, from {fmt_n(e[0])} in {fmt_n(n[0])}. It could be anything from {shown(whole[0])} to {shown(whole[1])}.")
        res.sentence(f"The rate was {shown(rate[0])}{'' if unit == '%' else ' ' + unit} (95% CI {shown(whole[0])} to {shown(whole[1])}).")
    else:
        t = test_logs(rate, logs, phi, left) if within else test(e, n, once, phi, left)
        if t.get("least", 9) < 5:
            res.notice("Some groups would have fewer than five by chance, so the chi-square test is rough. Put small groups together, or read the intervals.")
        asked = str(o["against"] or "").strip().casefold()
        first = next((i for i, l in enumerate(levels) if asked and asked in (str(l).casefold(), str(names[i]).casefold())), None)
        if asked and first is None:
            raise Problem(f"{ctx.short(by)} has no group called “{o['against']}”.")
        control = control_of(names)
        first = first if first is not None else control if control is not None else 0
        if e[first] == 0 and not asked:
            first = int(np.argmax(e))
        ctx.against[by] = levels[first]
        ratios = []
        for i in range(len(levels)):
            if i == first or not e[i] or not e[first]:
                ratios.append({"group": names[i], "ratio": 1.0 if i == first else rate[i] / rate[first] if e[first] else None})
                continue
            se = math.sqrt(logs[i] + logs[first])
            z = float(stats.t.ppf(0.975, left)) if spread else Z
            r = rate[i] / rate[first]
            at = abs(math.log(r)) / se if se else math.inf
            ratios.append({"group": names[i], "ratio": r, "lo": r * math.exp(-z * se), "hi": r * math.exp(z * se), "p": float(2 * (stats.t.sf(at, left) if spread else stats.norm.sf(at)))})
        res.table(f"Each rate against {names[first]}", [col("group", ctx.short(by, 30), "text"), col("ratio", "Rate ratio"), col("lo", "95% CI from"), col("hi", "to"), col("p", "p", "p")], ratios,
                  [f"How many times the rate of {names[first]} each one is." + (" The p-values are not adjusted for how many there are." if len(levels) > 3 else "")])
        res.table("Do the rates differ?", [col("name", "Test", "text"), col("chi", "Chi-square"), col("df", "df", "int"), *([col("f", "F")] if spread else []), col("p", "p", "p")],
                  [{"name": {"f": "F, allowing for how far the rows of a group differ", "exact": "Exact test of two rates" if not once else "Fisher's exact test", "chi": "Chi-square"}[t["name"]], "chi": t["chi"], "df": t["df"], "f": t.get("f"), "p": t["p"]}], [])
        if by and all(re.fullmatch(r"[\d.]+", str(x)) for x in names):                 # 2 had the highest rate, of the deciles 1 to 10
            names = [f"{ctx.label(by)} {x}" for x in names]
        elif by and all(re.fullmatch(r"y|n|yes|no|true|false", str(x), re.I) for x in names):          # N had the higher rate, of what?
            names = [f"“{x}” for {ctx.short(by, 40)}" for x in names]
        elif all(len(str(x)) < 3 for x in names):
            names = [f"“{x}”" for x in names]
        order = sorted(range(len(levels)), key=lambda i: -rate[i])
        top, low = order[0], order[-1]
        measure = "" if unit == "%" else f" {unit}"
        times = f": {fmt_num(rate[top] / rate[low], 1)} times as high" if rate[low] and rate[top] / rate[low] >= 1.5 else ""
        most = int(np.argmax(e))
        level = not significant(t["p"]) and rate[low] > 0 and rate[top] / rate[low] < 1.05
        text = f"{names[top]} had the higher {rated}, {shown(rate[top])}{measure} against {shown(rate[low])} in {names[low]}{times}." if len(levels) == 2 and rate[top] > rate[low] else f"{names[top]} had the highest {rated}, {shown(rate[top])}{measure}, and {names[low]} the lowest, {shown(rate[low])}{times}." if rate[top] > rate[low] else f"The {rated} was the same in every group, {shown(rate[top])}{measure}."
        if level and rate[top] > rate[low]:
            text = f"The {rated} was much the same in every group, {shown(e.sum() / n.sum())}{measure} in all."
        if within:
            looked = int(np.argmax(bare))
            text = f"On the same mix of {mix}, {text[0].lower() + text[1:] if text.startswith('The ') else text}" + (f" Before that, {names[looked]} looked highest ({shown(bare[looked])}), because of its own mix." if looked != top and not level else "")
        elif not level and most != top and rate[top] > rate[low]:
            text += f" {names[most]} had the most in number ({fmt_n(e[most])}), out of {fmt_n(n[most])}."
        text += " The groups differ by more than chance would easily give." if significant(t["p"]) else f" {chance(t['p'])}" if rate[top] > rate[low] and not level else ""
        res.plain(text)
        stat = f"F({t['df']}, {left}) = {fmt_num(t['f'])}, " if spread else f"χ²({t['df']}) = {fmt_num(t['chi'])}, " if t["name"] == "chi" else "exact "
        res.sentence((f"With {mix} held steady, t" if within else "T") + f"he {rated} {'differed' if significant(t['p']) else 'did not differ significantly'} between the groups of {ctx.short(by)}, {stat}{fmt_p(t['p'])}. "
                     + (f"It ran from {shown(rate[low])} ({names[low]}) to {shown(rate[top])}{measure} ({names[top]})." if len(levels) > 2 else f"It was {shown(rate[0])} in {names[0]} and {shown(rate[1])}{measure} in {names[1]}."))
        in_turn = ctx.var(by)["type"] == "number" and ctx.var(by).get("measure") != "nominal" or in_order(tuple(names)) is not None
        if o["chart"]:
            drawn = list(range(len(levels))) if in_turn or len(levels) == 2 else order
            res.chart(told(dot_chart(f"{what}{' as a share of ' + ctx.short(base, 40) if unit == '%' else ', ' + unit}", [{"label": names[i], "est": per * rate[i], "lo": per * ends[i][0], "hi": per * ends[i][1], "n": n[i]} for i in drawn[:60]], x_label=head, decimals=1 if per * rate.max() >= 10 else 2,
                                     ref={"value": per * e.sum() / n.sum(), "label": f"All of them: {shown(e.sum() / n.sum())}"}),
                           headline=(f"The {rated} {'was' if len(levels) == 2 else 'ran'} {'higher in ' + names[top] if len(levels) == 2 else 'from ' + shown(rate[low]) + ' in ' + names[low] + ' to ' + shown(rate[top]) + ' in ' + names[top]}{measure if len(levels) > 2 else ''}"
                                     if significant(t["p"]) else f"No clear difference in the {rated}"),
                           description=f"A dot for the rate of each group with its 95% interval, beside a line at the rate of them all. " + ", ".join(f"{names[i]} {shown(rate[i])}" for i in drawn[:12]) + "."))
    if not by and o["chart"]:
        rows = [{"label": what, "est": per * rate[0], "lo": per * whole[0], "hi": per * whole[1], "n": n[0]}]
        res.chart(told(dot_chart(f"{what}, {'%' if unit == '%' else unit}", rows, x_label=head), headline=f"{what}: {shown(rate[0])}{'' if unit == '%' else ' ' + unit}", description=f"One dot at {shown(rate[0])}, with its 95% interval from {shown(whole[0])} to {shown(whole[1])}."))
    group = f".groupby({by!r})" if by else ""
    if within:
        res.code = ctx.code_intro(chosen) + (
            f"d = df.dropna(subset={chosen!r})\nt = d.groupby([{by!r}, {within!r}])[[{ev!r}, {base!r}]].sum()\nshare = t[{base!r}].groupby(level=1).sum() / t[{base!r}].sum()\n"
            f"each = (t[{ev!r}] / t[{base!r}]).unstack()\nprint('Before', {per} * t[{ev!r}].groupby(level=0).sum() / t[{base!r}].groupby(level=0).sum())\nprint('On one mix', {per} * (each * share).sum(axis=1))\n")
        return res
    res.code = ctx.code_intro([ev, base, *([by] if by else [])]) + (
        f"d = df.dropna(subset={[ev, base, *([by] if by else [])]!r})\n" + (f"t = d{group}[[{ev!r}, {base!r}]].sum()\n" if by else f"t = d[[{ev!r}, {base!r}]].sum().to_frame().T\n")
        + f"t['rate'] = {per} * t[{ev!r}] / t[{base!r}]\nprint(t)\n"
        + (f"whole = t[{ev!r}].sum() / t[{base!r}].sum()\nexpected = whole * t[{base!r}]\nchi = ((t[{ev!r}] - expected) ** 2 / expected).sum(){' / (1 - whole)' if once else ''}\n"
           f"from scipy import stats\nprint('Chi-square', chi, 'p', stats.chi2.sf(chi, len(t) - 1))\n" if by else ""))
    return res
