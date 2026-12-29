"""What an analysis hands back: a title and a list of blocks (tables,
charts, sentences, notices), which the page draws and the exports write out.

Numbers stay numbers here. Each table column says how its values are to be
shown (FORMATS), so the page, Word and Excel all round the same way.

A chart is described, never drawn: its kind, labels and values. The page
draws it. A chart's `studio` field, kept from the web version, describes
it in a form a separate charting tool can open.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from contextvars import ContextVar

import numpy as np
import pandas as pd
from scipy import stats

from .datasets import json_value

FORMATS = ("text", "int", "n", "year", "num", *(f"num{k}" for k in range(1, 10)), "pct", "p", "bf", "auto")


def col(key: str, label: str, fmt: str = "num", **extra) -> dict:
    """plain: the label without a letter that was put to it. The letter goes
    by place, so a document cannot know the column by it (figures.py). A row
    has the same under "_plain"."""
    assert fmt in FORMATS, fmt
    if extra.get("plain") == label:
        del extra["plain"]
    return {"key": key, "label": label, "format": fmt, **extra}


# The first and the last year in what an analysis is of, where it is of any, such as when each case was born: a mean of
# 1983.62 has no comma then. Any other figure that happens to lie between them loses its comma too, which does no harm.
years: ContextVar[tuple[float, float] | None] = ContextVar("years", default=None)


def like_a_year(v) -> bool:
    ends = years.get()
    return ends is not None and isinstance(v, (int, float)) and not isinstance(v, bool) and ends[0] <= v <= ends[1]


# What is one of the answers people gave, or halfway between two
_AN_ANSWER = re.compile(r"\b(median|percentile|quartile|minimum|maximum|lowest|highest|mode|range)\b", re.I)


def small_figures(column: dict, rows: list[dict]) -> dict:
    """The column, with the places its figures need where all of them are
    under a hundredth: 0.00194, 0.00262 and 0.00286, not 0.002, 0.003 and
    0.003 (nor 3.48e-04, which few people read)."""
    if column.get("format", "num") not in ("num", "auto"):
        return column
    if years.get() and all(map(like_a_year, given := [v for r in rows if (v := r.get(column["key"])) is not None])) and given:
        return column | {"format": "year"}
    if column.get("format") == "auto":
        return column
    here = [abs(v) for r in rows if not r.get("_format") and isinstance(v := r.get(column["key"]), (int, float)) and not isinstance(v, bool)]
    biggest = max(here, default=0.0)
    if column.get("format", "num") == "num" and here:
        least = min((v for v in here if v), default=0.0)
        # 87.48 over 105.00, and not 87.484 over 105.00. A median of ratings is 3.00 or 2.75, and never 3.000.
        if biggest >= 100 > least >= 1 or biggest < 100 and _AN_ANSWER.search(column.get("label") or "") and all(abs(v - round(v, 2)) < 1e-9 for v in here):
            return column | {"format": "num2"}
    if not 1e-7 <= biggest < 0.01:
        return column
    places = 2 - math.floor(math.log10(biggest))
    if min(v for v in here if v) < 10.0 ** -places:         # a slope of 0.0000003 beside an intercept of 0.002 would be nought
        return column
    return column | {"format": f"num{places}"}


def column_names(block: dict) -> list[str]:
    """What each column of a table is called on its own: under a banner, the
    question before the answer, since two questions can both have a "Yes"."""
    names = [c.get("label") or "" for c in block.get("columns") or []]
    for s in block.get("spans") or []:
        names[s["from"]:s["to"]] = [f"{s['text']}: {n}" for n in names[s["from"]:s["to"]]]
    return names


def clean(v):
    """A value ready for JSON, lists and dicts included."""
    if isinstance(v, dict):
        return {str(k): clean(x) for k, x in v.items()}
    if isinstance(v, (list, tuple, np.ndarray, pd.Series)):
        return [clean(x) for x in list(v)]
    return json_value(v)


def fmt_p(p) -> str:
    if p is None or (isinstance(p, float) and math.isnan(p)):
        return "p not available"
    if p < 0.001:
        return "p < .001"
    return "p = " + f"{p:.3f}".lstrip("0")


def fmt_num(v, d: int = 2) -> str:
    if v is None or (isinstance(v, float) and (math.isnan(v) or math.isinf(v))):
        return "not available"
    out = f"{v:.{d}f}" if like_a_year(v) else f"{v:,.{d}f}"
    return "0" + out[2:] if out.startswith("-0") and float(out) == 0 else out


def as_named(v) -> str:
    """A figure somebody named, or the line between two groups, as they
    would write it: 3.5, 0.25, 18,677,500, and not 1.86775e+07."""
    if v is None or not math.isfinite(v):
        return fmt_num(v)
    if abs(v) < 10_000:
        return f"{v:g}"
    return f"{v:,.2f}".rstrip("0").rstrip(".")


def in_step(spreads, values=()):
    """How a mean and its standard deviation are written in a sentence, by
    how much the measure varies: two places, more where two would leave
    nothing (0.0012, SD = 0.0021), and none for thousands, where pence
    say nothing (35,018,491). spreads: the standard deviations. values: the
    figures themselves, which are gone by where there is no spread to speak of.

    Returns what writes them, so that figures side by side are alike."""
    def most(given):
        return max((abs(x) for x in given if x is not None and math.isfinite(x)), default=0.0)
    size, whole = most(spreads), most(values)
    if size < 1e-9 * whole or not size:             # no spread, or no more than a computer's last figure
        size = whole
    places = 2 if size == 0 or 0.1 <= size < 1000 else 0 if size >= 1000 else min(12, 1 - math.floor(math.log10(size)))
    return lambda v: fmt_num(v, places)


def a_step(x) -> tuple[float, str]:
    """How much more of a predictor to speak of, and in words. One more, as
    a year of age, unless one is nothing beside how far the cases differ, as
    a pound of income (each 10,000 more), or more than all of it, as a share
    from 0 to 0.2 (each 0.01 more). x: the predictor, case by case."""
    sd = float(np.asarray(x, dtype="float64").std()) if x is not None else 1.0
    if not np.isfinite(sd) or sd <= 0 or 0.1 <= sd < 100:
        return 1.0, "each one more"
    size = math.floor(math.log10(sd))
    if size < 0 and (np.asarray(x, dtype="float64") % 1 == 0).all():       # a rare yes or no: a hundredth of one is nothing anybody has
        return 1.0, "each one more"
    step = 10.0 ** size
    return step, f"each {fmt_num(step, max(0, -size))} more"


def fmt_effect(v, d: int = 2, about: float = 0.0, small: float | None = None) -> str:
    """An effect in a sentence, with d decimal places, or enough to tell it
    from none: a slope of -0.0034 a year is "-0.0034", not "0.00", and a
    ratio of 1.0041 is not "1.00". about: the value that means no effect.
    small: how near that two figures of the difference are written (as near
    as d places can show only one)."""
    if v is None or not math.isfinite(v) or v == about:
        return fmt_num(v, d)
    away = abs(v - about)
    if away >= (10.0 ** (1 - d) if small is None else small):
        return fmt_num(v, d)
    if away < 1e-6 and about == 0:
        return f"{v:.1e}"       # as a table has it
    return fmt_num(v, min(12, 1 - math.floor(math.log10(away))))


COUNT_WHOLE_FROM = 100      # a weighted count this large is written whole: a tenth of a person in 2,311,442,019.7 says nothing


def higher_or_lower(first: str, second: str, up: int, down: int, same: int, beside: bool) -> str:
    """How many went up from the first to the second; or, of two things side
    by side, such as tea and coffee, which was the higher for how many."""
    if beside:
        return f"{second} was higher for {fmt_n(up)}, {first} for {fmt_n(down)}, and they were the same for {fmt_n(same)}"
    return f"{fmt_n(up)} went up, {fmt_n(down)} went down and {fmt_n(same)} stayed the same"


def of_which(figure: str, label: str) -> str:
    """3.20 (Before), and 0.67 for VA before (logMAR), whose label has brackets of its own."""
    return f"{figure} for {label}" if "(" in label else f"{figure} ({label})"


def fmt_n(v) -> str:
    """A count in a sentence. A weighted count is rarely whole: under
    COUNT_WHOLE_FROM it keeps one decimal place (a weighted 12.4 cases is
    not 12), from there up it is rounded."""
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "0"
    return f"{v:,.0f}" if float(v).is_integer() or abs(v) >= COUNT_WHOLE_FROM else f"{v:,.1f}"


def places_of_small(v: float) -> int:
    """The decimals of a small figure in a table, or 0 for one that has the
    usual three: 0.00312 and 0.000348 say more than 0.003 and 3.48e-04."""
    return 2 - math.floor(math.log10(abs(v))) if 1e-5 <= abs(v) < 0.01 else 0


def places_of_pct(v: float) -> int:
    """The decimals of a percentage: one, and more for a share so small, or
    so nearly all, that one would say none or everybody: 0.04% and 99.96%."""
    off = min(abs(v), abs(100 - v))
    return math.ceil(-math.log10(off) - 1e-9) if 1e-5 <= off < 0.05 else 1


def few_pct(*given: float) -> str | list[str]:
    """Shares (0 to 1) that stand beside each other in a sentence, as whole
    percentages, or with the places it takes to tell rare ones apart: 0.75%
    against 0.04%."""
    out = []
    for x in given:
        v = 100 * x
        places = 0 if v < 1e-4 or v >= 3 else 1 if v >= 1 else 1 - math.floor(math.log10(v))
        out.append(f"{f'{v:.{places}f}'.rstrip('0') if places > 1 else f'{v:.{places}f}'}%")
    return out[0] if len(out) == 1 else out


RARE = 0.05             # an answer given by no more than this in any group is rare: a gap of a point can still be many times over


def rare_gap(share, names: list[str]) -> tuple[int, int, int] | None:
    """An answer that is rare in every group and yet far more common in one
    than another (0.75% against 0.04%), which its gap in points hides: which
    answer, where most and where least. share: answers down, groups across,
    0 to 1, with those not to be told missing."""
    import numpy as np

    best = None
    for i, line in enumerate(np.asarray(share, dtype="float64")):
        if np.isfinite(line).sum() < 2 or not 0 < np.nanmax(line) <= RARE or not str(names[i]).strip():
            continue
        hi, lo = int(np.nanargmax(line)), int(np.nanargmin(line))
        if line[hi] >= 1.5 * line[lo] and (best is None or line[hi] - line[lo] > best[0]):
            best = line[hi] - line[lo], i, hi, lo
    return best and best[1:]


def rare_in_words(answer: str, most: float, least: float, at_most: str, at_least: str) -> str:
    """"“Infected” was rare, but about 20 times as common among “Placebo”
    (0.75%) as among “Vaccine” (0.037%)."""
    if least == 0:
        return f"“{answer}” was rare: {few_pct(most)} among “{at_most}”, and none among “{at_least}”."
    high, low = few_pct(most, least)
    return f"“{answer}” was rare, but {_times(most / least)} as common among “{at_most}” ({high}) as among “{at_least}” ({low})."


def _times(ratio: float) -> str:
    return f"about {ratio:,.0f} times" if ratio >= 9.5 else "about twice" if 1.95 <= ratio < 2.05 else f"{ratio:.1f} times"


def yes_chart(chart: dict, answer: str, groups: list[str], values, ends=None) -> dict:
    """The chart of a yes or no: a bar for each group and the yes alone, as
    the no is what is left of 100%. values and ends: percentages, None for
    one that may not be told."""
    out = {**chart, "categories": [str(g) for g in groups], "series": [{"name": answer, "values": list(values)}], "horizontal": max(len(str(g)) for g in groups) > 18, "x_label": "",
           "y_label": f"% answering “{answer}”"}
    out.pop("errors", None)
    if ends:
        out["errors"] = [list(ends)]
    told = sorted(((str(g), v) for g, v in zip(groups, values) if v is not None), key=lambda x: -x[1])
    out["description"] = f"A bar for each of {len(groups)} groups: the % answering “{answer}”, " + listed(told) + "."
    if "studio" in out:
        out["studio"] = {**out["studio"], "orientation": "horizontal" if out["horizontal"] else "vertical"}
    return out


def rare_chart(chart: dict, answer: str, groups: list[str], values, ends=None) -> dict:
    """The chart of a rare answer that has only one other beside it: that
    answer alone, as bars of 0.7% and 0.04% cannot be told apart next to
    99%. values and ends: percentages."""
    hi, lo = (pick(range(len(values)), key=lambda g: values[g]) for pick in (max, min))
    smallest = min(v for v in values if v > 0)
    out = {**yes_chart(chart, answer, groups, values, ends), "decimals": 1 if smallest >= 1 else max(2, places_of_pct(smallest))}
    least = values[lo]
    out["headline"] = f"“{answer}” was {f'{_times(values[hi] / least)} as common among “{groups[hi]}” as among “{groups[lo]}”' if least else f'found among “{groups[hi]}” and not among “{groups[lo]}”'}"
    out["description"] = f"A bar for each of {len(groups)} groups: the % answering “{answer}”, from {format_value(least, 'pct')} among “{groups[lo]}” to {format_value(values[hi], 'pct')} among “{groups[hi]}”. The other answer, given by nearly everybody, is left out."
    return out


def format_value(v, fmt: str = "num") -> str:
    """A table cell as the page shows it. The interface must follow the
    same rules, so the page, Word and Excel agree."""
    if v is None or (isinstance(v, float) and (math.isnan(v) or math.isinf(v))):
        return ""
    if isinstance(v, str):
        return v
    if isinstance(v, bool):
        return "Yes" if v else "No"
    v = float(v)
    whole = v.is_integer()
    if fmt == "text":
        # A number in a column of words (a code with no label): as it is
        # written, with no thousands separator.
        if whole and abs(v) < 1e15:
            return str(int(v))
        fmt = "num"
    if fmt == "int":
        return f"{v:,.0f}"
    if fmt == "year":
        return f"{v:.0f}" if whole else f"{v:.2f}"
    if fmt == "n":
        return f"{v:,.0f}" if whole or abs(v) >= COUNT_WHOLE_FROM else f"{v:,.1f}"
    if fmt == "pct":
        return f"{v:.{places_of_pct(v)}f}%"
    if fmt == "p":
        return "<.001" if v < 0.001 else f"{v:.3f}".lstrip("0") if v < 1 else "1.000"
    if fmt == "num3":
        # A share of 1, a correlation or an effect size: always three places,
        # so that -0.001 sits beside 0.003, and one that rounds to nought has no sign.
        return fmt_num(v, 3)
    if fmt[:3] == "num" and fmt[3:].isdigit():
        return f"{v:,.{int(fmt[3:])}f}"
    if fmt == "auto" and whole and abs(v) < 1e15:
        return f"{v:,.0f}"
    if fmt != "bf" and (places := places_of_small(v)):
        return f"{v:.{places}f}"
    if v != 0 and abs(v) < 0.001 or fmt == "bf" and v >= 1e6:      # a Bayes factor can run to hundreds of digits
        return f"{v:.2e}"
    return f"{v:,.2f}" if abs(v) >= 100 else f"{v:.3f}"


def significant(p, alpha: float = 0.05) -> bool:
    return p is not None and not (isinstance(p, float) and math.isnan(p)) and p < alpha


# What is known of the weight of the analysis under way (procedures.run): {"worth": effective sample size, ...}.
# Read by chance(), so that no analysis calls a finding real when a case or two carry the weight.
resting: ContextVar[dict | None] = ContextVar("resting", default=None)
NOT_SETTLED = 0.1       # up to here a finding is neither shown nor easily put down to chance
ENOUGH = 30             # an effective sample smaller than this carries no claim about chance, whatever p is


def chance(p, what: str = "difference", slight: bool = False) -> str:
    """Whether a finding is likely to be chance, in everyday words, for
    Basic's first sentence (#275). It says nothing about size, which p does
    not measure: a large gap between few cases can easily be chance, and a
    tiny one between very many is not. slight: whether this one is tiny
    (size_word calls it negligible), which is then said too."""
    if p is None or (isinstance(p, float) and math.isnan(p)):
        return ""
    worth = (resting.get() or {}).get("worth")
    if worth is not None and worth < ENOUGH:
        return f"So few cases carry the weight that nobody can say whether this {what} is chance."
    if significant(p):
        return f"This {what} is unlikely to be chance alone{', but it is very small beside how far apart single cases are' if slight else ''}."
    if p < NOT_SETTLED:
        return f"This {what} could be chance: with no real one, about {100 * p:.0f} samples in 100 would show one as large. More cases would help to tell."
    return f"This {what} could easily be chance."


# What a label may give as its unit, and how a figure is said in it: £865.49, 12.3°C, 72.3 kg.
_BEFORE_IT = ("£", "$", "€", "¥", "₹", "₦", "₪", "₩", "₺", "₱", "₫", "₵", "฿", "R$", "A$", "C$", "US$", "NZ$", "HK$", "S$", "AU$", "CA$")
_AGAINST_IT = ("%", "°C", "°F", "p")
_AFTER_IT = frozenset("kr Fr zł Kč Ft ₽ ₴ лв lei грн руб CHF SEK NOK DKK PLN CZK HUF RON AUD CAD NZD SGD HKD ZAR INR JPY CNY AED SAR NGN KES kg g mg lb lbs st oz km m cm mm miles ml l litres minutes mins min hours hrs seconds secs days weeks months years kWh mmHg mmol/l mg/l bpm mph km/h m/s kWh/m² m² ft² km² ha acres hectares kcal kJ dB dBA tonnes cl inches hands bar pp pts points MB GB TB "
                     "µm μm nm µg μg ng mcg t/ha kg/ha g/l g/kg mg/kg mg/dl g/dl µg/l μg/l µg/m³ μg/m³ ug/m3 µmol/l μmol/l umol/l nmol/l mmol/mol kg/m² kg/m2 ml/min m³ ppm ppb HRC MPa kPa hPa kN Nm kW MW MWh Hz kHz lux knots rpm gallons mL L".split()) | {"sq m", "sq ft", "sq km", "minutes late"}
_ITS_UNIT = re.compile(r"(.*\S) \(([^()]{1,12})\)")


_MINUTES = frozenset(("minutes", "mins", "min"))
_PACES = frozenset(("min/km", "mins/km", "min/mile", "mins/mile", "min/mi", "min/100m"))


def _minutes_and_seconds(said: str, x, pace: bool = False) -> str | None:
    """5.75 minutes is 5 min 45 s, and nobody should take it for 5:75. None
    for a figure with no part of a minute in it, or that is not one."""
    m = re.fullmatch(r"([-+\u2212]?)(\d[\d,]*\.\d+)", said)
    if not m:
        return None
    much = float(m[2].replace(",", ""))
    if isinstance(x, (int, float, np.number)) and abs(abs(float(x)) - much) <= 0.5 * 10.0 ** -len(m[2].split(".")[1]) + 1e-9:
        much = abs(float(x))                            # before it was rounded
    if much < 1 / 6 and not pace:
        return f"{m[1]}{fmt_num(much * 60, 1)}\u00a0s"
    whole, left = divmod(math.floor(much * 60 + 0.5), 60)
    if pace:
        return f"{m[1]}{whole:,}:{left:02d}"
    return m[1] + "\u00a0".join([*([f"{whole:,}\u00a0min"] if whole else []), *([f"{left}\u00a0s"] if left or not whole else [])])


# How long one thing took, and not the hours of a contract or a month
_ONE_STRETCH = re.compile(r"\b(sleep|slept|asleep|duration|took|taken|journey|travel|commute|drive|flight|shift|wait(ed|ing)?|screen time|length of stay|operation|surgery|labour|marathon|race)\b", re.I)


def _hours_and_minutes(said: str) -> str | None:
    """Seven hours and four minutes asleep, and not 7.07 hours. None for a whole number of hours, and for more than two days."""
    m = re.fullmatch(r"([-+\u2212]?)(\d+\.\d+)", said)
    if not m or not 0 < (much := float(m[2])) <= 48:
        return None
    whole, left = divmod(round(much * 60), 60)
    return m[1] + "\u00a0".join([*([f"{whole}\u00a0h"] if whole else []), *([f"{left}\u00a0min"] if left or not whole else [])])


def _over_a_minute(said: str) -> str | None:
    """71.77 seconds is 1 min 11.77 s, to as many places as it was said with. None for a minute or less."""
    m = re.fullmatch(r"([-+\u2212]?)(\d[\d,]*)(\.\d+)?", said)
    if not m or (much := float((m[2] + (m[3] or "")).replace(",", ""))) <= 60:
        return None
    places = len(m[3] or ".") - 1
    whole, left = divmod(round(much, places), 60)
    return f"{m[1]}{whole:,.0f}\u00a0min" + (f"\u00a0{left:.{places}f}\u00a0s" if round(left, places) else "")


def _feet_and_inches(said: str) -> str | None:
    """How tall somebody is: 67.3 inches is 5 ft 7.3 in. None for a difference, which is under two feet."""
    m = re.fullmatch(r"(\d+)(?:\.(\d+))?", said)
    if not m or (much := float(said)) < 24:
        return None
    feet, left = divmod(round(much, 1), 12)
    return f"{feet:.0f}\u00a0ft" + (f"\u00a0{left:.1f}".removesuffix(".0") + "\u00a0in" if round(left, 1) else "")


def _years_and_months(said: str) -> str | None:
    """A child's reading age: 103.25 months is 8 years 7 months. None below
    five years, where an age is told in months."""
    if not re.fullmatch(r"\d+(\.\d+)?", said) or float(said) < 60:
        return None
    years, months = divmod(round(float(said)), 12)
    return f"{years}\u00a0years" + (f" {months}\u00a0month{'s' if months > 1 else ''}" if months else "")


def as_said(label: str, fig: Callable = fmt_num) -> tuple[str, Callable]:
    """A measure as an everyday sentence has it, and how its figures are
    said: "Takings (£)" and 865.49 are Takings and £865.49."""
    m = _ITS_UNIT.fullmatch(label)
    unit = m[2] if m and not m[1].endswith("?") else ""            # a question is quoted as it was asked
    if unit in _BEFORE_IT:
        return m[1], lambda x: re.sub(r"^([-\u2212]?)", rf"\g<1>{unit}", fig(x), count=1)
    if unit in _AGAINST_IT:
        return m[1], lambda x: f"{fig(x)}{unit}"
    if unit in _MINUTES:
        return m[1], lambda x: _minutes_and_seconds(fig(x), x) or f"{fig(x)}\u00a0{unit}"
    if unit in ("seconds", "secs", "sec"):
        return m[1], lambda x: _over_a_minute(fig(x)) or f"{fig(x)}\u00a0{unit}"
    if unit in ("hours", "hrs") and _ONE_STRETCH.search(m[1]):
        return m[1], lambda x: _hours_and_minutes(fig(x)) or f"{fig(x)}\u00a0{unit}"
    if unit in ("inches", "in") and re.search(r"\b(height|tall)\b", m[1], re.I):
        return m[1], lambda x: _feet_and_inches(fig(x)) or f"{fig(x)}\u00a0{unit}"
    if unit == "months" and re.search(r"\bage\b", m[1], re.I):
        return m[1], lambda x: _years_and_months(fig(x)) or f"{fig(x)}\u00a0{unit}"
    if unit in _PACES:
        return m[1], lambda x: f"{_minutes_and_seconds(fig(x), x, True) or fig(x)}\u00a0{unit}"
    if unit in _AFTER_IT:
        return m[1], lambda x: f"{fig(x)}\u00a0{unit}"
    if re.match(r"% ?[A-Za-z]", label) and not label.endswith("?") or re.search(r"[A-Za-z)] ?%$", label):          # % sold, and Attendance %
        return label, lambda x: f"{fig(x)}%"
    return label, fig


_COMES_AND_GOES = re.compile(r"(net |transaction |payment )?(amounts?|values?|transactions?|payments?|money|total)( paid)?", re.I)


def in_and_out(label: str, values, say: Callable) -> str:
    """A bank statement has what came in and what went out in one column, and
    the one less the other hides both. Not a profit or a change, whose minus
    is no payment."""
    m = _ITS_UNIT.fullmatch(label)
    if not m or m[2] not in _BEFORE_IT or not _COMES_AND_GOES.fullmatch(m[1].strip()):
        return ""
    came, went = float(values[values > 0].sum()), -float(values[values < 0].sum())
    return f": {say(came)} came in and {say(went)} went out" if came > 0 and went > 0 else ""


def all_said(labels: list[str], fig: Callable = fmt_num) -> tuple[list[str], Callable]:
    """as_said for several measures told in one sentence: Week 0 (cm) and
    Week 6 (cm) are Week 0 and Week 6, and their figures are in cm. With
    different units, or names that would then be one, they stay as they are."""
    said = [as_said(x, fig) for x in labels]
    names, units = [a for a, _ in said], {f(1.0) for _, f in said}
    return (names, said[0][1]) if len(units) == 1 and len(set(names)) == len(set(labels)) else (list(labels), fig)


def one_more(label: str, x=None) -> tuple[str, float, str]:
    """A predictor as an everyday sentence has it, how much more of it to
    speak of (see a_step), and that in words: "Floor area (sq m)" is Floor
    area, 1 and "each sq m more", "Income (£)" may be Income, 10,000 and
    "each £10,000 more". With no unit, "each one more of it"."""
    step, more = a_step(x)
    m = _ITS_UNIT.fullmatch(label)
    unit = m[2] if m and not m[1].endswith("?") else ""
    if unit in _AFTER_IT:
        one = {"mins": "minute", "inches": "inch", "pts": "point"}.get(unit) or re.sub(r"(?<=[a-z]{2})s$", "", unit)
        return m[1], step, f"each {one} more" if step == 1 else more.removesuffix(" more") + f"\u00a0{unit} more"
    if unit in _BEFORE_IT or unit in ("°C", "°F", "p"):
        return m[1], step, f"each {as_said(label, lambda _: '1' if step == 1 else more.split()[1])[1](step)} more"
    return label, step, f"{more} of it"


def so_much_more(label: str, much: str) -> str:
    """38 of "Floor area (sq m)": 38 sq m more of Floor area."""
    m = _ITS_UNIT.fullmatch(label)
    name, say = as_said(label, lambda _: much) if m and m[2] != "%" else (label, lambda _: much)          # 9% more of a % is not 9 points more
    return f"{say(0)} more of {name}"


def date_in_words(said) -> str:
    """2025-06-29 01:00 as a sentence has it, 29 June 2025, 01:00. Anything else stays as it is."""
    m = re.fullmatch(r"(\d{4})-(\d\d)-(\d\d)(?:[ T](\d\d:\d\d)(?::\d\d)?)?", str(said))
    if not m or not 1 <= int(m[2]) <= 12:
        return str(said)
    months = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
    return f"{int(m[3])} {months[int(m[2]) - 1]} {m[1]}{f', {m[4]}' if m[4] else ''}"


def in_a_line(words, most: int = 4) -> str:
    """Names in a sentence: "a, b and c", or "a, b, c and 5 more"."""
    words = list(words)
    if len(words) > most + 1:
        words = [*words[:most], f"{len(words) - most} more"]
    return " and ".join([", ".join(words[:-1]), words[-1]] if len(words) > 1 else words)


def size_word(value: float, cuts: tuple[float, float, float], words=("negligible", "small", "medium", "large")) -> str:
    v = abs(value)
    for cut, word in zip(cuts, words):
        if v < cut:
            return word
    return words[-1]


ONE = re.compile(r"(?<!, )(?<![\d,.\u2013-])\b1 (case|period)s\b")


def once_averaged(text: str) -> str:
    """A file of averages has "Mean of Weight" in it, and the mean of that is said once."""
    if "Mean of " in text:
        text = re.sub(r"\b([Mm]ean of |On average, )(?:Mean of )+", r"\1", text)
    return re.sub(r"\bOn average, (?=(?:Average|Mean|Avg) \w)", "", text) if "On average, " in text else text


def just_one(text: str) -> str:
    """"1 cases" and "0 went up" as anyone would say them. A list of counts ("60, 1, 1 cases") stands as it is."""
    text = re.sub(r"(?<!\.)\.\.(?!\.)", ".", once_averaged(text))                       # a name that ends in a full stop, at the end of a sentence
    return re.sub(r"(?<![\d,.])0 ((?:of the [\d,]+ cases )?(?:went|stayed))\b", r"none \1", ONE.sub(r"1 \1", text))


FROM_MIDNIGHT = " (hours after midnight)"            # how op clock_hours ends its label


def on_the_clock(text: str) -> str:
    """"Bedtime (hours after midnight) was 23.43 for late coffee" as anyone
    would say it: Bedtime was 23:26 for late coffee. Only where the times are
    what the sentence is of, as 0.5 more is no half past midnight."""
    if not re.match(rf"On average, [^.]*?{re.escape(FROM_MIDNIGHT)} was ", text):
        return text
    def clock(m) -> str:
        if m[0][0] == "“":
            return m[0]                                 # a name of a group
        minutes = round(float(m[0]) * 60) % 1440
        return f"{minutes // 60:02d}:{minutes % 60:02d}"
    first, stop, rest = text.replace(FROM_MIDNIGHT, "").partition(". ")
    return re.sub(r"“[^”]*”|(?<![\d.:])\d{1,2}\.\d{1,2}(?![\d.%])", clock, first) + stop + rest


class Result:
    def __init__(self, title: str, procedure: str = ""):
        self.title = title
        self.procedure = procedure
        self.blocks: list[dict] = []
        self.code: str = ""
        self.r: str = ""                    # the same method in R (procedures/rsketch.py), for the analyses that have one
        self.unsaid: list[str] = []         # what those lines leave out of what the person asked for (procedures/sketch.py)
        # What an analysis may leave behind when the person asks for it:
        # new variables for the file ([{name, label, measure, values, value_labels?, weight?}],
        # values a Series on the file's row numbers; weight: the file is weighted by it from then on) and a whole new file
        # ({name, frame, known}).
        self.save: list[dict] = []
        self.new_file: dict | None = None
        self.next: list[dict] = []          # what to do about what was found, each a button under the answer (then)
        self.about = ""             # what the blocks written now are of, when an analysis takes several things in turn (each)

    def each(self, things, called):
        """Goes through what an analysis takes in turn, its measures say, and
        notes on every block which one it is of. "Test" and "Effect size" are
        written once for each, and one that cannot be worked out this time
        must not leave its names to the next (figures.py)."""
        try:
            for thing in things:
                self.about = called(thing)
                yield thing
        finally:
            self.about = ""

    def _add(self, block: dict) -> Result:
        self.blocks.append({**block, "about": self.about} if self.about else block)
        return self

    # -- blocks
    def heading(self, text: str) -> Result:
        self.blocks.append({"type": "heading", "text": text})
        return self

    def table(self, title: str, columns: list[dict], rows: list[dict], footnotes: list[str] | None = None, **extra) -> Result:
        rows = clean([{k: v for k, v in r.items() if k != "_log"} for r in rows])            # what a ratio was before it was one is for working with
        return self._add({"type": "table", "title": title, "columns": [small_figures(c, rows) for c in columns], "rows": rows, "footnotes": [f for f in (footnotes or []) if f], **extra})

    def sentence(self, text: str) -> Result:
        """The finding in plain words, written from a template."""
        return self._add({"type": "sentence", "text": just_one(text)})

    def plain(self, text: str) -> Result:
        """The answer in everyday words, with the counts that carry it, for
        Basic to show first (#275): no statistics, just what happened and
        whether it is likely to be chance. Expert and the exports keep the
        finding in the usual form, so they leave it out. It goes before
        every other block, after any plain sentence already there."""
        at = next((i for i, b in enumerate(self.blocks) if not b.get("plain")), len(self.blocks))
        self.blocks.insert(at, {"type": "sentence", "plain": True, "text": just_one(on_the_clock(text)), **({"about": self.about} if self.about else {})})
        return self

    def then(self, label: str, **step) -> Result:
        """A step the answer calls for, offered as a button under it, so that
        "reverse them first" need not be looked up and typed. One of
        options and slots: the same analysis run again in its place, with
        these over the ones it was given. change and values: a change to the
        data, its dialog filled in. apply: a change to the data that needs
        nothing more said. run: another analysis, set up, whose answer goes
        beside this one."""
        self.next.append({"label": label, **step})
        return self

    def text(self, text: str) -> Result:
        self.blocks.append({"type": "text", "text": text})
        return self

    def notice(self, text: str, level: str = "info") -> Result:
        self.blocks.append({"type": "notice", "level": level, "text": text})
        return self

    def chart(self, chart: dict, check: bool = False) -> Result:
        """check: it says whether the analysis suits the data, and not what was found, so it is read after the tables."""
        chart = {k: once_averaged(v) if isinstance(v, str) else v for k, v in chart.items()}
        return self._add({"type": "chart", "chart": clean(of_years(drawn_in_step(chart))), **({"check": True} if check else {})})

    def extend(self, other: Result) -> Result:
        self.blocks.extend(other.blocks)
        return self

    def to_dict(self) -> dict:
        return {"title": self.title, "procedure": self.procedure, "blocks": answer_first(self.blocks), "code": self.code, **({"r": self.r} if self.r else {}), **({"next": self.next} if self.next else {})}


def context_words(c: dict | None) -> str:
    """How the cases were counted, in words: the weight, the base, the cases
    selected and the split. Under a chart, above a result in a download."""
    c = c or {}
    bits = []
    if c.get("weight") and c.get("kind") == "frequency":
        bits.append(f"cases counted by {c['weight']}")
    elif c.get("weight"):
        design = [f"{word} {c[key]}" for key, word in (("strata", "strata"), ("cluster", "clusters")) if c.get(key)]
        bits.append(f"weighted by {c['weight']}" + (f" ({', '.join(design)})" if design else ""))
    if c.get("base") == "asked":
        bits.append("percentages of everyone asked")
    if c.get("filter"):
        bits.append(f"cases selected: {c.get('filter_words') or c['filter']}")
    if c.get("within"):
        bits.append(f"only {c['within']}")
    if c.get("split"):
        bits.append("split by " + ", ".join(c["split"]))
    return "; ".join(bits)


def told(chart: dict | None, headline: str | None = None, description: str | None = None, n: float | None = None, n_label: str | None = None) -> dict | None:
    """What an analysis says about its own chart (chart description,
    version 2): the finding as a headline, the chart in words, and the
    number of cases behind it, with what they are when they are not
    cases (periods of a time series, studies in a meta-analysis)."""
    if chart is None:
        return None
    if headline:
        chart["headline"] = headline
    if description:
        chart["description"] = description
    if n is not None:
        chart["footer"] = {**(chart.get("footer") or {}), "n": int(round(n))} | ({"n_label": n_label} if n_label else {})
    return chart


def listed(pairs: list[tuple[str, float]], suffix: str = "%", most: int = 5, decimals: int = 1, fig=None) -> str:
    """“North” 31.0%, “South” 24.0% and 3 more: values for a chart's words.
    fig: what writes a figure (in_step), in place of the decimal places."""
    fig = fig or (lambda v: fmt_num(v, decimals))
    items = [f"“{k}” {fig(v)}{suffix}" for k, v in pairs[:most] if v is not None and v == v]
    if len(pairs) > most:
        items.append(f"{len(pairs) - most} more")
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1] if items else ""


def stamp_charts(blocks: list[dict], context: dict | None, source: str | None) -> None:
    """Every chart in a result says who was counted and where the data came
    from (chart description, version 2): a subtitle from how the cases were
    counted, with the group for a split file, and a footer naming the file.
    A chart's own headline, description and number of cases are the
    analysis's to give."""
    for block in blocks:
        if block.get("type") != "chart":
            continue
        chart = block["chart"]
        group = chart.pop("group", None)
        words = context_words({k: v for k, v in (context or {}).items() if k != "split"})
        subtitle = "; ".join(x for x in (group, words) if x)
        chart["version"] = 2
        if subtitle:
            chart["subtitle"] = subtitle
        if source:
            chart["footer"] = {**(chart.get("footer") or {}), "source": source}
        elif chart.get("footer") and not chart["footer"].get("source"):
            chart.pop("footer")


def answer_first(blocks: list[dict]) -> list[dict]:
    """A result with one finding opens with it: the sentence in plain words
    goes above the tables it was written from, so a reader has the answer
    before the working. A result with several findings (one for each measure,
    say) keeps each sentence beside its own tables. Under a heading, as each
    group of a split file is, the same holds for what the heading covers, and
    nothing leaves it: a finding away from its heading is about no one."""
    out: list[dict] = []
    starts = [i for i, b in enumerate(blocks) if b["type"] == "heading"]
    for a, z in zip([0, *starts], [*starts, len(blocks)]):
        part = blocks[a:z]
        head = [part.pop(0)] if part and part[0]["type"] == "heading" else []
        plain = [b for b in part if b.get("plain")]        # Basic's everyday words (#275) lead, wherever a notice was put
        rest = [b for b in part if not b.get("plain")]
        at = [i for i, b in enumerate(rest) if b["type"] == "sentence"]
        if len(at) == 1 and at[0] != 0:
            rest = [rest[at[0]], *rest[: at[0]], *rest[at[0] + 1:]]
        out += [*head, *plain, *rest]
    return blocks if out == blocks else out


# ---------------------------------------------------------------- charts

def drawn_in_step(chart: dict) -> dict:
    """A chart whose labels say something, as in_step does for a sentence:
    bars of 0.0012 and 0.0024 are not both labelled 0.00, and sales of
    35 million have no pence."""
    kind, places = chart.get("kind"), chart.get("decimals")
    if places is None or places > 3 or chart.get("suffix"):         # past three, the analysis chose them itself
        return chart
    if kind in ("bar", "line"):
        shown = [v for s in chart["series"] for v in s["values"]]
    elif kind == "dots":
        shown = [r.get("est") for r in chart["rows"]]
    elif kind in ("estimation", "slope"):
        shown = [m["mean"] for m in chart["groups" if kind == "estimation" else "means"]]
    else:
        return chart
    shown = [float(v) for v in shown if v is not None and math.isfinite(v)]
    biggest = max(map(abs, shown), default=0.0)
    if 0 < biggest < 0.1:
        return chart | {"decimals": max(places, min(12, 2 - math.floor(math.log10(biggest))))}
    if biggest >= 10_000 and max(shown) - min(shown) >= 100:
        return chart | {"decimals": 0}
    return chart


def of_years(chart: dict) -> dict:
    """A chart of years says them without a comma, and a mean of them is a
    dot: bars from nought to 1965 and to 1984 look the same."""
    if years.get() is None:
        return chart
    if chart.get("kind") == "bar" and len(chart["series"]) == 1 and not chart.get("suffix") and all(v is None or like_a_year(v) for v in chart["series"][0]["values"]):
        cats, means = chart["categories"], chart["series"][0]["values"]
        ends = (chart.get("errors") or [[None] * len(cats)])[0]             # none for a group of one, or where none were asked for
        letters = chart.get("letters") or [None] * len(cats)
        rows = [{"label": c, "est": v, "lo": e[0] if e else None, "hi": e[1] if e else None, **({"letters": x} if x else {})}
                for c, v, e, x in zip(cats, means, ends, letters) if v is not None]
        words = {k: chart[k] for k in ("headline", "footer", "credible", "letters_note") if k in chart}
        if chart.get("description"):
            words["description"] = re.sub(r"^(A bar chart|Bars\b)", lambda m: "Dots" if m[0] == "Bars" else "A chart of dots", chart["description"])
        chart = dot_chart(chart["title"], rows, x_label=chart["y_label"], decimals=chart["decimals"]) | words
    return chart | {"years": list(years.get())}


def bar_chart(title, categories, series, *, x_label="", y_label="", stacked=False, horizontal=False, suffix="", decimals=1, errors=None, studio=True, percent_stack=False):
    """series: [{"name": ..., "values": [...]}]; errors: per series [[lo, hi], ...]."""
    chart = {"kind": "bar", "title": title, "x_label": x_label, "y_label": y_label, "categories": [str(c) for c in categories],
             "series": series, "stacked": stacked, "horizontal": horizontal, "suffix": suffix, "decimals": decimals}
    if errors:
        chart["errors"] = errors
    if studio:
        chart["studio"] = {"chartType": "pct" if percent_stack else "stacked" if stacked else "grouped", "orientation": "horizontal" if horizontal else "vertical"}
    return chart


def group_letters(means, different):
    """A compact letter display: a letter set for each group, where two
    groups that share a letter were not found to differ. `different` holds
    (i, j) pairs of group indexes that did. Built by inserting and absorbing
    (Piepho 2004); the letter a goes to the group with the highest mean."""
    k = len(means)
    cols = [set(range(k))]
    for i, j in different:
        nxt = []
        for c in cols:
            if i in c and j in c:
                nxt += [c - {i}, c - {j}]
            else:
                nxt.append(c)
        # Absorb: a column inside another says nothing more.
        nxt = [c for n, c in enumerate(nxt) if c and not any((c < d) or (c == d and m < n) for m, d in enumerate(nxt) if m != n)]
        cols = nxt
    order = sorted(range(k), key=lambda g: -means[g])
    rank = {g: r for r, g in enumerate(order)}
    cols.sort(key=lambda c: min(rank[g] for g in c))
    letters = "abcdefghijklmnopqrstuvwxyz"
    return ["".join(letters[n] for n, c in enumerate(cols) if g in c) for g in range(k)]


def histogram(title, values, *, x_label="", weights=None, bins=None, normal=True):
    values = np.asarray(values, dtype="float64")
    ok = ~np.isnan(values)
    w = None if weights is None else np.asarray(weights, dtype="float64")[ok]
    values = values[ok]
    if not len(values):
        return None
    if bins is None:
        bins = int(np.clip(np.ceil(np.log2(len(values)) + 1), 5, 30))
        distinct = np.unique(values)
        if len(distinct) <= 30 and np.all(np.mod(distinct, 1) == 0):
            lo, hi = distinct.min(), distinct.max()
            if hi - lo <= 30:
                bins = np.arange(lo - 0.5, hi + 1.5, 1.0)
    counts, edges = np.histogram(values, bins=bins, weights=w)
    chart = {"kind": "hist", "title": title, "x_label": x_label, "y_label": "Count",
             "bins": [{"x0": float(edges[i]), "x1": float(edges[i + 1]), "count": float(counts[i])} for i in range(len(counts))],
             "studio": {"chartType": "grouped", "orientation": "vertical"}}
    if normal and len(values) > 2:
        mean = np.average(values, weights=w)
        sd = math.sqrt(np.average((values - mean) ** 2, weights=w)) if w is not None else float(np.std(values, ddof=1))
        if sd > 0:
            xs = np.linspace(edges[0], edges[-1], 60)
            total = float(counts.sum())
            width = float(edges[1] - edges[0])
            chart["curve"] = [[float(x), float(total * width * math.exp(-0.5 * ((x - mean) / sd) ** 2) / (sd * math.sqrt(2 * math.pi)))] for x in xs]
    return chart


def box_stats(values) -> dict | None:
    v = np.asarray(values, dtype="float64")
    v = v[~np.isnan(v)]
    if not len(v):
        return None
    q1, med, q3 = np.percentile(v, [25, 50, 75])
    iqr = q3 - q1
    inside = v[(v >= q1 - 1.5 * iqr) & (v <= q3 + 1.5 * iqr)]
    outliers = v[(v < q1 - 1.5 * iqr) | (v > q3 + 1.5 * iqr)]
    if len(outliers) > 60:
        outliers = np.concatenate([np.sort(outliers)[:30], np.sort(outliers)[-30:]])
    return {"q1": float(q1), "median": float(med), "q3": float(q3), "lo": float(inside.min()) if len(inside) else float(q1),
            "hi": float(inside.max()) if len(inside) else float(q3), "mean": float(v.mean()), "n": int(len(v)), "outliers": [float(o) for o in outliers]}


def box_chart(title, groups, *, y_label="", x_label="", words=None):
    """groups: [(name, values)]; words: what a rating's points say, for the axis to name them (ctx.words)."""
    out = []
    for name, values in groups:
        s = box_stats(values)
        if s:
            out.append({"name": str(name), **s})
    return {"kind": "box", "title": title, "x_label": x_label, "y_label": y_label, "groups": out, **({"words": words} if words else {})} if out else None


def bandwidth_nrd0(x) -> float:
    """R's bw.nrd0: Silverman's rule of thumb, as density() uses by default."""
    x = np.asarray(x, dtype="float64")
    n = len(x)
    if n < 2:
        return 1.0
    sd = float(np.std(x, ddof=1))
    iqr = float(np.subtract(*np.percentile(x, [75, 25])))
    lo = min(sd, iqr / 1.34)
    if not lo > 0:
        lo = sd or abs(float(x[0])) or 1.0
    return 0.9 * lo * n ** -0.2


def density_curve(x, weights=None, *, points=128, cut=3.0):
    """A Gaussian kernel density, on a grid from the lowest value less
    cut bandwidths to the highest plus cut bandwidths, as R's density()
    with its default bandwidth, worked out exactly rather than by FFT.
    With weights, each case counts in proportion to its weight."""
    x = np.asarray(x, dtype="float64")
    w = np.ones_like(x) if weights is None else np.asarray(weights, dtype="float64")
    ok = ~np.isnan(x) & ~np.isnan(w)
    x, w = x[ok], w[ok]
    if len(x) < 2 or np.ptp(x) == 0:
        return None, None
    bw = bandwidth_nrd0(x)
    grid = np.linspace(x.min() - cut * bw, x.max() + cut * bw, points)
    w = w / w.sum()
    dens = np.zeros_like(grid)
    for start in range(0, len(x), 20000):          # in blocks, so a large file stays in memory
        z = (grid[:, None] - x[None, start:start + 20000]) / bw
        dens += (np.exp(-0.5 * z * z) * w[None, start:start + 20000]).sum(axis=1)
    dens /= bw * math.sqrt(2 * math.pi)
    return [[float(g), float(d)] for g, d in zip(grid, dens)], bw


def rain_chart(title, groups, *, x_label="", y_label="", limit=400, seed=1):
    """A raincloud for each group: its density, a box plot, and its cases
    as points (a random `limit` of them in a larger group). groups:
    [(name, values, weights or None)]."""
    out, sampled = [], False
    rng = np.random.default_rng(seed)
    for name, values, weights in groups:
        v = np.asarray(values, dtype="float64")
        keep = ~np.isnan(v)
        s = box_stats(v[keep])
        if not s:
            continue
        curve, bw = density_curve(v[keep], None if weights is None else np.asarray(weights, dtype="float64")[keep])
        pts = v[keep]
        if len(pts) > limit:
            pts = rng.choice(pts, size=limit, replace=False)
            sampled = True
        s.pop("outliers", None)
        out.append({"name": str(name), **s, "density": curve or [], "bandwidth": bw, "points": [float(p) for p in np.sort(pts)]})
    if not out:
        return None
    chart = {"kind": "rain", "title": title, "x_label": x_label, "y_label": y_label, "groups": out}
    if sampled:
        chart["note"] = f"In a group of more than {limit:,} cases, a random {limit:,} are drawn as points; the cloud and box use every case."
    return chart


def ppoints(n: int) -> np.ndarray:
    """R's ppoints: the probabilities at which a normal Q-Q plot puts n sorted values."""
    a = 3 / 8 if n <= 10 else 0.5
    return (np.arange(1, n + 1) - a) / (n + 1 - 2 * a)


SMOOTH_FROM = 100_000       # a smooth line over more cases than this is worked out from a random this many


def smooth_line(x, y, *, seed=1, points=100) -> list[list[float]]:
    """R's lowess(x, y) with its own defaults: a span of two thirds, three
    rounds that play down outliers, and a fit at every hundredth of the range
    with straight lines between. That last is what keeps it quick: a fit at
    every case takes time that grows with the square of their number."""
    from statsmodels.nonparametric.smoothers_lowess import lowess

    if len(x) > SMOOTH_FROM:
        some = np.random.default_rng(seed).choice(len(x), size=SMOOTH_FROM, replace=False)
        x, y = x[some], y[some]
    out = lowess(y, x, frac=2 / 3, it=3, delta=0.01 * float(np.ptp(x)), return_sorted=True)
    return [[float(a), float(b)] for a, b in out[np.unique(np.linspace(0, len(out) - 1, points).astype(int))]]


def residual_check(fitted, resid, std_resid, leverage, n_params, *, limit=2000, seed=1):
    """The four standard checks of a linear model (R's plot.lm): residuals
    against fitted values, a normal Q-Q plot of the standardised residuals,
    scale-location, and standardised residuals against leverage with Cook's
    distance 0.5 and 1 marked. Smooth lines are R's lowess (smooth_line);
    points are a random `limit` of the cases."""
    fitted, resid, sres, lev = (np.asarray(v, dtype="float64") for v in (fitted, resid, std_resid, leverage))
    n = len(fitted)
    cook = sres ** 2 * lev / (np.clip(1 - lev, 1e-12, None) * n_params)
    idx = np.arange(n)
    note = None
    if n > limit:
        idx = np.sort(np.random.default_rng(seed).choice(idx, size=limit, replace=False))
        note = f"A random {limit:,} of {n:,} cases are drawn as points; the " + ("Q-Q positions and Cook's distances use every case." if n > SMOOTH_FROM else "smooth lines, Q-Q positions and Cook's distances use every case.") \
            + (f" The smooth lines use a random {SMOOTH_FROM:,}." if n > SMOOTH_FROM else "")
    root = np.sqrt(np.abs(sres))

    order = np.argsort(sres, kind="stable")
    theo = np.empty(n)
    theo[order] = stats.norm.ppf(ppoints(n))
    hmax = float(lev.max())
    contours = []
    for c in (0.5, 1.0):
        hs = np.linspace(max(1e-3, float(lev.min())), hmax, 40)
        r = np.sqrt(c * n_params * (1 - hs) / hs)
        contours.append({"cook": c, "points": [[float(a), float(b)] for a, b in zip(hs, r)]})
    return {
        "kind": "residuals", "title": "Checks of the model",
        "points": [[float(fitted[i]), float(resid[i]), float(sres[i]), float(lev[i]), float(cook[i]), float(theo[i])] for i in idx],
        "smooth": {"fitted": smooth_line(fitted, resid), "scale": smooth_line(fitted, root)},
        "contours": contours, "n": n, **({"note": note} if note else {}),
        "summary": {"beyond3": int(np.sum(np.abs(sres) > 3)), "max_cook": float(cook.max()), "max_leverage": hmax},
    }


def fit_band(x, y, points=50, level=0.95):
    """The least-squares line through (x, y) with the confidence band for the
    mean of y at each x: [[x, fit, lo, hi]] at `points` evenly spaced x, and
    the slope and intercept. None when x does not vary or n < 3."""
    x, y = np.asarray(x, dtype="float64"), np.asarray(y, dtype="float64")
    n = len(x)
    if n < 3 or np.ptp(x) == 0:
        return None
    xbar = x.mean()
    sxx = float(((x - xbar) ** 2).sum())
    slope = float(((x - xbar) * (y - y.mean())).sum() / sxx)
    inter = float(y.mean() - slope * xbar)
    s = math.sqrt(float(((y - inter - slope * x) ** 2).sum()) / (n - 2))
    t = float(stats.t.ppf(0.5 + level / 2, n - 2))
    out = []
    for x0 in np.linspace(x.min(), x.max(), points):
        fit = inter + slope * x0
        h = t * s * math.sqrt(1 / n + (x0 - xbar) ** 2 / sxx)
        out.append([float(x0), float(fit), float(fit - h), float(fit + h)])
    return {"slope": slope, "intercept": inter, "points": out}


def scatter_chart(title, x, y, *, x_label="", y_label="", groups=None, group_names=None, lines=None, labels=None, limit=3000, seed=1, band=None):
    x = np.asarray(x, dtype="float64")
    y = np.asarray(y, dtype="float64")
    idx = np.arange(len(x))
    note = None
    if len(idx) > limit:
        idx = np.sort(np.random.default_rng(seed).choice(idx, size=limit, replace=False))
        note = f"A random {limit:,} of {len(x):,} points are drawn."
    pts = []
    for i in idx:
        p = [float(x[i]), float(y[i])]
        if groups is not None:
            p.append(int(groups[i]))
        pts.append(p)
    chart = {"kind": "scatter", "title": title, "x_label": x_label, "y_label": y_label, "points": pts}
    if group_names:
        chart["groups"] = [str(g) for g in group_names]
    if lines:
        chart["lines"] = lines
    if band:
        chart["band"] = band
    if labels is not None:
        chart["labels"] = [str(labels[i]) for i in idx]
    if note:
        chart["note"] = note
    return chart


def line_chart(title, x, series, *, x_label="", y_label="", numeric_x=False, suffix="", decimals=2, studio=True, y_min=None, y_max=None, points=None):
    """series: [{"name", "values", "lo"?, "hi"?, "step"?, "dashed"?}].
    points: [{"series", "x", "y", "label", "open"?}], marked on the curves,
    with an open dot where every point has a dot of its own."""
    chart = {"kind": "line", "title": title, "x_label": x_label, "y_label": y_label, "x": list(x), "x_type": "number" if numeric_x else "category",
             "series": series, "suffix": suffix, "decimals": decimals}
    if y_min is not None:
        chart["y_min"] = y_min
    if y_max is not None:
        chart["y_max"] = y_max
    if points:
        chart["points"] = points
    if studio:
        chart["studio"] = {"chartType": "line", "orientation": "vertical"}
    return chart


def heat_chart(title, rows, cols, values, *, lo=-1.0, hi=1.0, decimals=2, sequential=False, x_label="", y_label=""):
    chart = {"kind": "heat", "title": title, "rows": [str(r) for r in rows], "cols": [str(c) for c in cols], "values": values, "min": lo, "max": hi, "decimals": decimals}
    if sequential:
        chart["scale"] = "sequential"
    if x_label:
        chart["x_label"] = x_label
    if y_label:
        chart["y_label"] = y_label
    return chart


def confusion_chart(actual, predicted, labels, *, what="cases"):
    """Who was put where: each actual group's row as percentages across the
    groups it was predicted to be, in one hue, so the diagonal stands out."""
    k = len(labels)
    counts = np.array([[int(np.sum((actual == i) & (predicted == j))) for j in range(k)] for i in range(k)])
    totals = counts.sum(axis=1)
    pct = [[100 * float(counts[i, j]) / totals[i] if totals[i] else None for j in range(k)] for i in range(k)]
    right = 100 * float(np.trace(counts)) / max(int(counts.sum()), 1)
    worst = min(range(k), key=lambda i: pct[i][i] if pct[i][i] is not None else 101)
    chart = heat_chart("Who was classified where (% of each actual group)", labels, labels, pct, lo=0.0, hi=100.0, decimals=0, sequential=True, x_label="Predicted", y_label="Actual")
    return told(chart, f"{right:.1f}% of {what} were put in their own group; {labels[worst]} was hardest to place ({pct[worst][worst] or 0:.0f}% right)",
                f"A grid with a row for each actual group and a column for each predicted one, each cell the percentage of that row's {what}, shaded from 0% (light) to 100% (dark). "
                f"The diagonal holds the {what} placed correctly: " + ", ".join(f"{l} {pct[i][i] or 0:.0f}%" for i, l in enumerate(labels)) + ".",
                n=int(counts.sum()))


def diverging_chart(title, categories, items, *, neutral=None, x_label="", decimals=1):
    """A rating scale's items as bars centred on the middle answer.
    categories: the answers, lowest first; items: [{"name", "values", "n"}],
    values being each answer's percentage; neutral: the index of the middle
    answer, split across the centre, or None for an even scale."""
    return {"kind": "diverging", "title": title, "x_label": x_label, "categories": [str(c) for c in categories],
            "items": items, "neutral": neutral, "decimals": decimals}


def mosaic_chart(title, rows, cols, widths, heights, *, x_label="", y_label="", decimals=1):
    """A crosstab as tiles: each column as wide as its share of the cases
    (widths, in %), each tile in it as tall as the share giving that row's
    answer within the column (heights[column][row], in %)."""
    return {"kind": "mosaic", "title": title, "x_label": x_label, "y_label": y_label, "rows": [str(r) for r in rows], "cols": [str(c) for c in cols],
            "widths": widths, "heights": heights, "decimals": decimals}


def dot_chart(title, rows, *, x_label="", decimals=2, ref=None, band=None, level=95):
    """Estimates as dots with their 95% intervals as lines, one row each:
    rows: [{"label", "est", "lo", "hi", "n"?}]. ref: {"value", "label"}, a
    dashed line at the figure they are read against, such as a test value.
    band: {"lo", "hi", "label"}, a shaded range they are read against, open
    at an end that is None. level: the intervals' own, when not 95%."""
    return {"kind": "dots", "title": title, "x_label": x_label, "rows": rows, "decimals": decimals,
            **({"ref": ref} if ref else {}), **({"band": band} if band else {}), **({"level": level} if level != 95 else {})}


def estimation_chart(title, groups, difference, *, y_label="", decimals=2, limit=300, seed=1):
    """An estimation plot (Gardner-Altman): each group's cases with its
    mean and 95% interval, then the difference between the means with
    its interval on an axis of its own, drawn from zero.
    groups: [{"name", "values", "mean", "lo", "hi", "n"}], the intervals
    as the analysis's own tables give them; difference: {"label", "est",
    "lo", "hi"} from the test the analysis reads."""
    rng = np.random.default_rng(seed)
    out, sampled = [], False
    for g in groups:
        v = np.asarray(g["values"], dtype="float64")
        v = v[~np.isnan(v)]
        if len(v) > limit:
            v = rng.choice(v, size=limit, replace=False)
            sampled = True
        out.append({"name": str(g["name"]), "n": g.get("n"), "mean": g["mean"], "lo": g.get("lo"), "hi": g.get("hi"), "points": [float(p) for p in np.sort(v)]})
    chart = {"kind": "estimation", "title": title, "y_label": y_label, "groups": out, "difference": difference, "decimals": decimals}
    if sampled:
        chart["note"] = f"In a group of more than {limit:,} cases, a random {limit:,} are drawn as points; the means and intervals use every case."
    return chart


def slope_chart(title, labels, x, y, means, *, y_label="", decimals=2, limit=200, seed=1, words=None):
    """Each case's two values joined by a line (a random `limit` of the
    cases in a larger file), with the two means and their 95% intervals,
    as the analysis's own table gives them. means: [{"mean", "lo", "hi"}]
    for the first and second measure. Counts of cases higher, lower and
    the same on the second use every case. words: as in box_chart."""
    x, y = np.asarray(x, dtype="float64"), np.asarray(y, dtype="float64")
    keep = ~(np.isnan(x) | np.isnan(y))
    x, y = x[keep], y[keep]
    idx = np.arange(len(x))
    note = None
    if len(idx) > limit:
        idx = np.sort(np.random.default_rng(seed).choice(idx, size=limit, replace=False))
        note = f"A random {limit:,} of {len(x):,} cases are drawn as lines; the means, intervals and counts use every case."
    chart = {"kind": "slope", "title": title, "y_label": y_label, "labels": [str(v) for v in labels], "pairs": [[float(x[i]), float(y[i])] for i in idx],
             "means": means, "counts": {"up": int((y > x).sum()), "down": int((y < x).sum()), "same": int((y == x).sum())}, "decimals": decimals}
    if words:
        chart["words"] = words
    if note:
        chart["note"] = note
    return chart


def forest_chart(title, rows, *, x_label="", ref=0.0, log=False):
    """rows: [{"label", "est", "lo", "hi", "weight"?, "summary"?}]."""
    return {"kind": "forest", "title": title, "x_label": x_label, "rows": rows, "ref": ref, "log": log}
