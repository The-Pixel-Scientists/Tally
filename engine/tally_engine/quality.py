"""The data check: what in a file is worth a look before it is analysed.

It runs when a file is opened. Every check is a plain rule worked out from
the data and from what the file says about its variables; nothing here is a
guess by a model, and the same file always gets the same findings.

A finding says what was found, in which variables, and how many cases it
touches. Where the remedy is one safe change, the finding carries it as a
`fix`: an ordinary Data menu change (transforms.py) that the page offers as
a button, so it is saved, described and undone like any other.

Findings come in three weights:

    fix     likely to make an analysis wrong if it is left
    look    may well be right, but worth a look
    note    good to know

The findings name variables and quote values from the person's own data, so
they go to that person's page and nowhere else: never into a log.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import re

import numpy as np
import pandas as pd

from . import amounts, counted, dated, one_choice, personal, placed, published, responses, same_words, studies, worked_out
from .asked import only_where
from .datasets import TICK_BOX, apply_missing, best_spelling, clean_name, code_key, json_value, one_answer, text_key
from .expressions import FormulaError, names_used
from .opentext import made_from
from .ratings import as_asked, in_letters, in_order
from .survey import kish_n
from .textfiles import HOW_MANY, a_count, could_be_swapped, dates_two_ways, days_of_no_year, no_figures, short_codes, span_of, two_dates, years_typed
from .ticks import columns_of_ticks, columns_of_yes_and_no, separator_in, so_many, split_cells
from .worded import names_for, number_and_word

# Raise this when a rule changes what a file is told, so that answers kept
# under the old rules are worked out again.
RULES = 50
LEVELS = ("fix", "look", "note")
SHOWN = 5            # cases named for one variable, to be gone to
LISTED = 12          # variables named in one finding; the rest are counted
MOSTLY_MISSING = 0.5
FAR_OUT = 3.0        # times the middle half's spread beyond it: "far out" in Tukey's terms

# Numbers that surveys use for "don't know", "refused" and "not applicable".
NO_ANSWER_HIGH = (77, 88, 96, 97, 98, 99, 777, 888, 996, 997, 998, 999, 9996, 9997, 9998, 9999)
NO_ANSWER_LOW = (-1, -2, -3, -7, -8, -9, -77, -88, -97, -98, -99, -777, -888, -997, -998, -999, -9999)
NO_ANSWER_LABEL = re.compile(r"don'?[’']?t know|\bdk\b|refus|not applicable|\bn/?a\b|no answer|no response|prefer not|missing|not stated|not asked", re.I)
# What a spreadsheet leaves in a cell that has no answer.
NO_ANSWER_TEXT = {"na", "n/a", "#n/a", "n.a.", "n/k", "n.k.", "n/r", "null", "none", "nan", "nil", "-", "--", "---", "\u2013", "\u2014", ".", "..", "?", "missing", "no data", "nodata", "data_expired", "data expired", "consent_revoked", "consent revoked", "no data!", "nodata!", "invalid!", "#div/0!", "#value!", "#ref!", "#name?", "#num!", "#null!"}
# Beside numbers, what says why there is none. As answers to a question they are answers, so they count for nothing elsewhere.
_WHY_NO_FIGURE = re.compile(r"undetermined|indeterminate|errors?|err|invalid|void|insufficient( sample)?|qns|nss|lnr|wnl|rip|deceased|died|h[ae]+molysed|failed|lost|broken|spoil(t|ed)|not (done|tested|recorded|measured|taken|available|known|reported|collected|weighed|stated)|"
                            r"(unknown|unk)( ?\d{1,3})?|(no|non)[- ]?(response|reply|answer)|not (rated|answered|scored|given)|did not (answer|respond|reply)|didn'?t (answer|respond|reply)|left blank|unanswered|skipped|absent|refused|declined|dna|did not attend|pending|awaiting ?\w*|to follow|tb[acd]|n/?[kr]|sample (lost|missing|broken|spilt)|nv|mc|wd|w/d|dq|dsq|dn[sfpc]|cut|ret(ired)?|withdr(ew|awn)|late|exc?|excused?|exempt|not (submitted|handed in|sat)|no show|abs|ill|sick|on leave|holiday|closed|shut|cancell?ed|postponed|abandoned|no (reading|sample|result|data|record)", re.I)
# And of those, what says what became of the case.
_WHAT_BECAME = re.compile(r"died|deceased|declined|withdrawn|withdrew|refused|rejected|failed|lost", re.I)
# The marks official statistics put for a figure too small to show. Beside 0, 1 and 2, an x is one more answer.
_KEPT_BACK = re.compile(r"\[[a-z]{1,4}\]|[cxzuks:~]|\*{1,2}|supp?(ressed)?|disclosive|confidential|not applicable", re.I)
# In a count of birds or of plants: there, and nobody said how many.
_NOT_COUNTED = re.compile(r"x|p|\+|present|seen|heard|recorded|some|several|many|lots|numerous|uncounted|not counted|too many", re.I)
# Nobody left these out: they have no allergies, or need no help.
NONE_IS_AN_ANSWER = re.compile(r"(^|[^a-z])(dietary|diet|allerg(y|ies)|requirements?|(access|support|special|additional|other) needs|needs|adjustments?|conditions?|disabilit(y|ies)|impairments?|medications?|medicines?|illness(es)?|symptoms?|side effects?|restrictions?|injur(y|ies)|complaints?|qualifications?|religion|faith|pets?|benefits?)($|[^a-z])", re.I)
# What everybody has one of, so that None there is a gap: a town, a gender. Under any other question with a few answers
# (smoking, exercise, airbags), None is the answer of those who have none, and marking it as no answer drops them.
EVERYONE_HAS = re.compile(r"(^|[^a-z])(towns?|city|cities|place|location|region|district|county|country|state|nationality|area|ward|postcode|address|gender|sex|age|ethnic\w*|race|language|name|surname|department|dept|team|office|branch|site|centre|status|category|type|group|date|day|month|year)($|[^a-z])", re.I)
# A variable named like a survey weight, and not like a person's weight in kilograms.
# Beside the plain names, those of large published surveys: WTMEC2YR (NHANES), WTSSPS (the General Social Survey),
# pspwght and anweight (the European Social Survey), PERWT (IPUMS), _LLCPWT (BRFSS).
WEIGHT_NAME = re.compile(r"(^|_)(wt|wgt|wght|weights?|weighting)($|_|\d)|^wt(mec|int|saf|ss|comb|nr|fin|fact)|(wght|wgt|weight)$|^_?(proj|final|per|hh|asec|llcp|samp)wt($|_|\d)", re.I)
WEIGHT_LABEL = re.compile(r"\b(survey|sampling|design|post-?\s?strat\w*|population|cross-?sectional|longitudinal|grossing|non-?response)\b[^.]*\bweight\b|\b(interview|sample|respondent)\s+weighting\b|\b(interview|sample)\s+weight\b|\bweight(ing)?\s+(factor|variable)\b", re.I)
_ANY_WEIGHT = re.compile(r"_?([a-z_]*?)_?(?:wt|wgt|wght|weight)s?(?:_?\d*|_([a-z]+)_?\d*)$", re.I)
_A_SURVEYS = re.compile(r"(an|d|p|ps|psp|pop\w*|proj|final|fin|per|person|ind\w*|hh|house\w*|asec|llcp|samp\w*|survey|svy|design|rim|rak\w*|cal\w*|resp\w*|post\w*|norm\w*|trim\w*|gross\w*|cross\w*|long\w*|non\w*|eq\w*|wave\w*|scal\w*|adj\w*|comb\w*|total|all|main|core|web|phone|uk|gb|us|national|adult\w*)$", re.I)
_WEIGHED_WHEN = re.compile(r"\bweights? (at |on |in )?(before|after|now|then|baseline|start|end|week|day|month|visit)|\b(before|after|baseline|start(ing)?|initial|(week|day|month|visit) ?\d+) weight", re.I)          # Weight before the diet
NOT_A_SURVEY_WEIGHT = re.compile(r"\bkg\b|kilo|\blbs?\b|pound|stone|gram|body|birth|baby|height|bmi|overweight|underweight|lost|gain|current|ideal|desired|self|['’]s\b", re.I)
# How the sample was drawn, by the names such surveys give it: SDMVSTRA and SDMVPSU, vstrat and vpsu, stratum and psu.
STRATA_NAME = re.compile(r"(^|_)(v?strat|strata|stratum|sdmvstra|sampstrat|ststr)($|_|\d)", re.I)
STRATA_LABEL = re.compile(r"\b(sampling|sample|variance|design)\s+(strat(um|a)|stratification)\b", re.I)
CLUSTER_NAME = re.compile(r"(^|_)(v?psu|sdmvpsu|secu|clusters?)($|_|\d)", re.I)
CLUSTER_LABEL = re.compile(r"\bprimary sampling units?\b|\b(sampling|sample|variance|design)\s+(unit|cluster|point)s?\b", re.I)
NOT_THE_SAMPLES = re.compile(r"k-means|hierarchical|cluster analysis|latent class", re.I)      # groups somebody made from the answers, Tally's own included
FEWEST_CLUSTERS = 5  # clusters beyond the first in each stratum: on fewer than this no margin of error could be worked out worth having
ALL_NUMBERS = "every value is a number"
RATED = 40           # different spellings of answers that may be a rating in words
TICKS = {"y", "yes", "x", "✓", "✔", "✅", "☑", "√", "true", "tick", "ticked", "done", "paid", "attended", "present"}          # what is typed for yes where no is left blank
FEW_ANSWERS = 12     # a variable with no more answers than this, each with a label, is a question and not a measurement
# Short codes that are answers in their own right: Namibia's country code is NA.
_SHORT_CODE = re.compile(r"^[A-Z]{2,3}$")
ID_NAME = re.compile(r"(^|_)((id|uuid|guid|key|serial|respondent|record|case|upn|uprn|sku|barcode|ean|isbn|mpan|mprn)(_?(id|no|num|number|key))?|(nhs|patient|participant|pupil|student|customer|account|phone|mobile|telephone)_?(no|num|number|ref)|(pt|pat|subj|subject|resp|emp|employee|client|invoice|rec|row)_?(no|num|number|nr|id))($|_)", re.I)


def signature(meta: dict) -> str:
    """Changes whenever the data or anything the check reads about the
    variables does, so a kept answer is reused only while it still holds."""
    seen = [meta.get("tag") or meta.get("changed_at"), meta.get("rows"), meta.get("weight"), meta.get("design"),
            [[v["name"], v.get("label"), v["type"], v.get("measure"), v.get("values"), v.get("missing"), v.get("missing_range"), v.get("either_way")] for v in meta["variables"]], *([meta["filter"]] if meta.get("filter") else [])]
    return hashlib.sha256(json.dumps(seen, sort_keys=True, default=str).encode()).hexdigest()[:24]


# ---------------------------------------------------------------- reading numbers out of text

_THOUSANDS = re.compile(r"^-?\d{1,3}(,\d{3})+(\.\d+)?$")
_DECIMAL_COMMA = re.compile(r"^-?\d+,\d+$")
_LEADING_ZERO = re.compile(r"^-?0\d")
_IN_BRACKETS = re.compile(r"^\((\d[\d.,]*)\)$")
# A comma that can only be a decimal one ("3,5", "0,125", "1.234,50"), one that can only be between thousands or
# beside a decimal point ("1,234,567", "1,250.5", "3.5"), and one that could be either ("2,125").
_ONLY_COMMA = re.compile(r"^-?(\d+,(\d{1,2}|\d{4,})|0,\d+|\d{4,},\d+|\d{1,3}(\.\d{3})+,\d+)$")
_ONLY_POINT = re.compile(r"^-?(\d{1,3}(,\d{3})*\.(\d{1,2}|\d{4,})|\d{4,}\.\d+|0?\.\d+|\d{1,3}(,\d{3}){2,}|\d{1,3}(,\d{3})+\.\d+)$")
_EITHER = re.compile(r"^-?[1-9]\d{0,2},\d{3}$")
_EURO_THOUSANDS = re.compile(r"^\s*[-\u2212(]?\s*€\s*[-\u2212]?\s*[1-9]\d{0,2}(\.\d{3})+\)?\s*$")          # no price has three figures after its point


# Most words are told from a number by their first letter, and most codes by what follows their first figures: 7382-38, 12A, 3/4.
_MAY_BE = re.compile(r"(?!\D{0,3}\d+\s*[-/:A-DF-Za-df-z])\s*[-+\u2212(£$€.,\d½¼¾⅓⅔⅛⅜⅝⅞]|(?:GBP|EUR|USD|US\$)\s*\d")


_SIGNED = re.compile(r"^([-+(]?)[£$€]")               # -£5.00 as banks write it, and (£5.00) as accountants do


_NUMBERED = re.compile(r"\(\d{1,4}\)")               # (103), a layer of a dig or a footnote. A loss has a pound sign, a comma or company that is not one


def _bare(text) -> str:
    """A number as typed, less its currency sign, percent sign and spaces,
    with brackets or a typeset minus made an ordinary minus."""
    text = amounts.with_signs(amounts.parts_as_decimals(str(text)))
    parts = text.split()
    if len(parts) > 1 and all(p.isdigit() for p in parts) and (len(parts[0]) > 3 or parts[0][0] == "0" or any(len(p) != 3 for p in parts[1:])):          # 943 476 5919 is a number to be known by, and 07700 900123 one to ring
        return str(text)
    s = _SIGNED.sub(r"\1", "".join(parts).replace("\u2212", "-")).rstrip("%")
    return _IN_BRACKETS.sub(r"-\1", s)


def comma_is_decimal(answers) -> bool:
    """Whether a column writes 3,5 for three and a half, as most of Europe
    does, judged on all of its answers: "2,125" beside "3,5" is just over
    two, and beside "12,500" it is two thousand."""
    sure = either = 0
    for a in map(str, answers):
        if ("," in a or "." in a) and _MAY_BE.match(a):
            if _ONLY_POINT.match(s := _bare(a)):
                return False
            sure, either = sure + bool(_ONLY_COMMA.match(s)), either + bool(_EITHER.match(s))
    return sure > 0 and sure >= either or any(_EURO_THOUSANDS.match(a) for a in map(str, answers))


def _as_number(text, decimal_comma: bool = False):
    """One cell of text as a number, or None: "1,250", "12,5", "£40" and
    "35%" read as numbers, as a person would read them."""
    if text is None or text != text:
        return None
    if not _MAY_BE.match(str(text)):
        return None
    s = _bare(text)
    if not s:
        return None
    if decimal_comma:
        s = s.replace(".", "").replace(",", ".")
    elif _THOUSANDS.match(s):
        s = s.replace(",", "")
    elif _DECIMAL_COMMA.match(s):
        s = s.replace(",", ".")
    try:
        out = float(s)
    except ValueError:
        return None
    return out if np.isfinite(out) else None


def to_numbers(series: pd.Series) -> pd.Series:
    """A text column read as numbers; what does not read as one is missing.
    Each different value is read once, however many cases hold it."""
    seen = series.dropna().unique()
    comma = comma_is_decimal(seen)
    table = {v: _as_number(v, comma) for v in seen}
    return pd.Series([np.nan if v is None or v != v or table.get(v) is None else table[v] for v in series], index=series.index, dtype="float64")


def as_amounts(series: pd.Series, label: str = "") -> tuple[pd.Series, str] | None:
    """A text column of amounts with their units (amounts.py) as numbers, and
    the unit, where that reads nearly all of it and to_numbers does not."""
    cases = series.dropna().astype(str)
    cases = cases[~cases.map(text_key).isin(NO_ANSWER_TEXT)]
    counts = cases.value_counts()
    found = amounts.read(counts.index, label) if len(cases) else None
    apart = found and amounts.without_a_time(counts.index, found[1]) | _said_instead(list(counts.index), counts.tolist(), range(len(counts)), found[0], counts[counts.index.isin(found[0])].sum() / len(cases))
    if found is None or counts[counts.index.isin(found[0])].sum() < AMOUNTS * (len(cases) - counts[counts.index.isin(apart)].sum()):
        return None
    return pd.Series([found[0].get(str(v), np.nan) if v is not None and v == v else np.nan for v in series], index=series.index, dtype="float64"), found[1]


_LIMIT = re.compile(r"^(<=?|>=?|≤|≥|less than|under|below|more than|over|above)\s*(\S.*)$|^(\S.*?)\s*(\+|(?:or|and) (?:more|over|above|older))$", re.I)
_A_P_VALUE = re.compile(r"(^|[^a-z])(p|q|p[ .-]?adj(usted)?|adj(usted)?[ .-]?p|[pq][ .-]?val(ue)?s?|fdr|sig(nificance)?)($|[^a-z])", re.I)
_TOO_LITTLE = re.compile(r"n\.?d\.?|not detect(ed|able)|non-?\s?detect(ed|able)?|undetect(ed|able)|[<≤]?\s?(lod|loq|mdl|lloq)|bdl|bql|bloq|blq|trace|below (the )?(limit of )?(detection|quantification)( limit)?|below (the )?(lod|loq|mdl|limit)", re.I)
_RAIN = re.compile(r"\b(rain|snow|precip|ppt|mm)", re.I)              # tr is a trace of it
_TOO_MANY = re.compile(r"tntc|too numerous( to count)?|too many( to count)?|confluent( growth)?|[>≥]\s?(uloq|loq)|above (the )?(range|limit|scale)|over ?range|off (the )?scale", re.I)
OF_AGE = re.compile(r"(^|[^a-z])(age[ds]?|old)($|[^a-z])", re.I)


def _with_unit(x: float, unit: str) -> str:
    """7.33 hours, and 1 day."""
    if unit in ("£", "$", "€"):
        return f"{'-' if x < 0 else ''}{unit}{_show(abs(x)) if x == int(x) else f'{abs(x):,.2f}'}"
    return f"{_show(x)}{f' {unit[:-1] if x == 1 and (unit in amounts._LONG or amounts.of_things(unit)) else unit}' if unit else ''}"


def past_limits(answers, label: str, comma: bool | None = None) -> dict[str, tuple[float, bool]]:
    """Readings given only as past what could be measured, "<0.5" and
    ">200", as {answer: (the number it is read as, whether it is a low one)}:
    half of a lower limit, as laboratories do, and an upper limit itself. An
    age under 18 is 18, as nobody's guess is nine. {} unless there are many
    different numbers beside them, as "1, 2, 3 or more" is a set of groups.
    ND and TNTC (too numerous to count) go with the limits the others give,
    or else with half the lowest reading, or the highest."""
    comma = comma_is_decimal(answers) if comma is None else comma
    out = {}
    for a in answers:
        if (m := _LIMIT.match(str(a).strip())) and (at := _as_number(m[2] or m[3], comma)) is not None:
            low = bool(m[1]) and m[1].lower() in ("<", "<=", "≤", "less than", "under", "below")
            out[a] = (at / 2 if low and at > 0 and not OF_AGE.search(label) else at, low)
    figures = {x for a in answers if (x := _as_number(a, comma)) is not None}
    if out and len(figures) >= 3 and all(x == int(x) for x in figures) and all(low and str(a).strip()[:1] in "<≤" for a, (_, low) in out.items()) and all(2 * at <= min((x for x in figures if x > 0), default=0.0) for at, _ in out.values()) and not OF_AGE.search(label):
        return out                              # <1 beside 0, 1, 2 and 3, as Google Trends has it: with the sign there it is no group
    if len(figures) < (3 if not out and any(x != int(x) for x in figures) or _A_P_VALUE.search(label.replace("_", " ")) and max(figures, default=2) <= 1 else MANY):            # trace beside 0.4 and 12.6 is rain; beside 1, 2 and 3 it is a test strip
        return {}
    for words, low in ((_TOO_LITTLE, True), (_TOO_MANY, False)):            # a laboratory's own words for past the limit
        if said := [a for a in answers if a not in out and (words.fullmatch(str(a).strip()) and (len(str(a).strip()) > 2 or out) or low and text_key(a) == "tr" and _RAIN.search(label))]:
            stated = [x for x, below in out.values() if below is low]
            reading = [x for x in figures if x > 0]
            if stated or reading:
                at = (min(stated) if stated else min(reading) / 2) if low else max(stated or reading)
                out |= {a: (at, low) for a in said}
    return out


def or_more(answers, comma: bool | None = None) -> tuple[dict[str, float], str] | None:
    """A count whose highest answer is open, 1, 2, 3 and "4+": each answer as
    a number, 4 for the last, and that last answer as it was typed. The families
    with the most children would be gone if "4+" were read as no number."""
    comma = comma_is_decimal(answers) if comma is None else comma
    tops, rest = [], {}
    for a in answers:
        said = str(a).strip()
        if (x := _as_number(a, comma)) is not None:
            rest[a] = x
        elif text_key(a) in ("none", "nil"):
            rest[a] = 0.0
        elif (m := _LIMIT.match(said)) and (at := _as_number(m[2] or m[3], comma)) is not None and not (m[1] and m[1].lower() in ("<", "<=", "≤", "less than", "under", "below")):
            tops.append((a, at + 1 if m[1] and m[1].lower() in (">", "more than", "over", "above") else at))
        elif text_key(a) not in NO_ANSWER_TEXT:
            return None
    if len(tops) != 1:
        return None
    (last, top), below = tops[0], set(rest.values())
    if len(below) < 2 or not 3 <= top <= 15 or max(below) >= top or min(below) not in (0, 1) or any(x != int(x) for x in (*below, top)) or len(below) < (top - min(below)) / 2:
        return None
    return {**rest, last: top}, str(last).strip()


def nil_is_nought(answers, about: str = "") -> bool:
    """Whether "nil" is nought, and not that nobody said: nearly all the other answers are numbers."""
    others = [a for a in map(str, answers) if text_key(a) not in NO_ANSWER_TEXT]
    if sum(_as_number(a) is not None for a in others) >= max(2, 0.9 * len(others)):
        return True
    read = amounts.read(others, about)          # beside 5 units and 14 units, or 2.4mm and a trace of rain
    return read is not None and len(read[0]) >= 0.9 * len(others)


_FREE = {"free", "no charge", "free of charge", "foc", "gratis", "complimentary", "nothing", "waived", "no fee", "no fine", "zero rated", "zero-rated"}


_NO_BEDROOM = {"studio", "bedsit", "studio flat", "studio apartment"}
_BEDS = re.compile(r"\d{1,2}\s?-?\s?(?:bed(?:room)?s?|br|bdrms?)(?: (?:flat|house|apartment))?", re.I)
_BEDROOMS = re.compile(r"(?<![a-z])(bed(room)?s?|br|bdrms?)(?![a-z])", re.I)


_HOW_MANY_ASKED = re.compile(r"\bhow many\b[^?]*\?", re.I)
_BESIDE_ME = re.compile(r"\b(guests?|with you|bring(ing)?|plus ones?|accompan(y|ied|ying))\b", re.I)
_ALONE = {"just me", "only me", "me", "just myself", "myself", "by myself", "on my own", "alone", "just me!", "nobody", "nobody else", "no one", "no-one", "no one else"}

_COLONIES = re.compile(r"(?<![a-z])(c\.?f\.?u|colony|colonies|plates?|tvc|aerobic count|coliforms?|e\. ?coli)(?![a-z])", re.I)
_NO_GROWTH = re.compile(r"ng|n/g|(no|nil|zero) (growth|colonies)|sterile", re.I)


def words_for_nought(answers, about: str = "") -> set[str]:
    """Free among £2.50 and £3.00, E or Even among -4 and +3 to par, and a
    Studio among flats with 1 and 2 bedrooms, U among grades from 9 to 1: answers that are nought."""
    said = list(map(str, answers))
    figures = [a for a in said if _as_number(a) is not None]
    if sum(_BEDS.fullmatch(a.strip()) is not None for a in said) >= 2:               # Studio beside 1 bed and 2 bed
        return {a for a in said if text_key(a) in _NO_BEDROOM}
    if len(figures) < 2:
        return set()
    out = {a for a in said if text_key(a) in _FREE} if any(re.search(r"[£$€]", a) for a in figures) else set()
    if all(re.match(r"\s*(?:[-+\u2212]\s?\d|0\s*$)", a) for a in figures) and any("+" in a for a in figures):
        out |= {a for a in said if text_key(a) in ("e", "even", "level", "par", "ev", "sts", "same", "the same", "stayed the same", "no change", "unchanged", "maintained", "=")}
    if (a_count(about) or a_count(about[: len(about) // 2].strip())) and not re.search(r"\b(sold|sales|booked|attend\w*)\b", about, re.I):          # sold out is none left, and not none sold
        out |= {a for a in said if text_key(a) in ("oos", "out of stock", "sold out")}
    if any(re.match(r"\s*[-\u2212]\s?\d", a) for a in figures):
        out |= {a for a in said if text_key(a) == "plano"}                   # a lens of no power, beside -0.25 and +1.50
    if _BESIDE_ME.search(about):
        out |= {a for a in said if text_key(a).rstrip(".!") in _ALONE}
    if _BEDROOMS.search(about):
        out |= {a for a in said if text_key(a) in _NO_BEDROOM}
    if _COLONIES.search(about) or any(_TOO_MANY.fullmatch(a.strip()) for a in said):           # no growth on a plate, beside others too numerous to count
        out |= {a for a in said if _NO_GROWTH.fullmatch(a.strip())}
    if any(a.strip().upper() == "U" for a in said):                         # ungraded, beside a GCSE's 9 to 1
        grades = {_as_number(a) for a in figures}
        if len(grades) >= 5 and max(grades) >= 7 and grades <= set(range(1, 10)):
            out |= {a for a in said if a.strip().upper() == "U"}
    return out


_CAN_BE_NONE = re.compile(r"\b(down ?time|(lost|extra) (time|hours|minutes)|(time|hours|minutes|days) lost|over ?time|delays?|snow(fall)?|rain(fall)?|alcohol|arrears|savings|discounts?|deductions?|waste|wastage|scrap|leakage|spillage|tips|donations?|donated|gift ?aid|bonus(es)?|commission|pocket money|fees?|fines|surcharges?|refunds?|debts?|dividends?|pledged?|amount raised|allowance)\b", re.I)


# How much, for those who did not count. Beside figures they say that "none" is a figure too.
_VAGUE = {"lots", "loads", "many", "several", "plenty", "a few", "few", "some", "a lot", "tons", "heaps", "masses", "too many", "not many", "a couple", "lots and lots", "loads and loads"}
_SO_MANY = re.compile(r"\b[a-z]{2,}(?:s|ren|ple) (?:left|remaining|left over|over|spare|eaten|sold|found|seen|caught|used|taken|lost|broken|missing|returned|unsold)\b", re.I)          # Cakes left


def can_be_none(label: str) -> bool:
    """Whether "none" under this heading is nought: How many pets? and Tips."""
    return any(x.search(label) for x in (HOW_MANY, _CAN_BE_NONE, _SO_MANY)) or a_count(label)


def none_is_nought(answers, label: str) -> bool:
    """Whether "None" is how many, and not that nobody said: beside 1, 2 and
    3 or more, or under How many children?, where nobody has 0."""
    plain = {text_key(a) for a in answers} - NO_ANSWER_TEXT
    numbers = [_as_number(a) for a in plain]
    if HOW_MANY.search(label) and amounts.roughly(answers, label):
        return True                         # typed by hand, beside "about 6" and maybe 0
    if len(plain & _VAGUE) and len(counted := {x for x in numbers if x is not None}) >= 3 and all(x >= 0 and x % 1 == 0 for x in counted) and len(plain) - len(counted) - len(plain & _VAGUE) <= 1:
        return True                         # 1, 2, 5, lots and none
    if (_CAN_BE_NONE.search(label.replace("_", " ")) or _SO_MANY.search(label.replace("_", " "))) and (len(plain) > 2 and sum(x is not None or _LIMIT.match(a) is not None for a, x in zip(plain, numbers)) >= 0.9 * len(plain) or as_amounts(pd.Series(sorted(plain)), label)):
        return True                         # no downtime beside 20m and 1h 5m
    if all(x is None for x in numbers) and (read := as_amounts(pd.Series(sorted(plain)), label)) and amounts.of_things(read[1]):
        return True                         # ½ bag, 2 bags and none
    if "some" in plain and len([x for x in numbers if x is not None and x > 0]) >= 3:
        return True                         # years of experience asked for: none, some, 2 or 5
    if _HOW_MANY_ASKED.search(label) and sum(x is not None for x in numbers) >= 2 and all(x is None or x >= 0 for x in numbers):
        return True                         # a question answered by people: None is what 0 is, whether or not somebody typed 0
    if "0" in plain or not (whole := [x for x in numbers if x is not None]) or min(whole) < 0 or any(x % 1 for x in whole):
        return False
    rest = [a for a, x in zip(plain, numbers) if x is None]
    open_ended = [a for a in rest if (m := _LIMIT.match(a)) and m[3] and _as_number(m[3]) is not None]
    return len(open_ended) == len(rest) and 1 in whole and bool(open_ended or HOW_MANY.search(label))


MANY = 10               # different numbers, from which a column is measured and not a few groups
AMOUNTS = 0.9           # of the answers, how many have to be written the same way


# ---------------------------------------------------------------- the pieces of a finding

def _n(count: int, one: str, many: str | None = None) -> str:
    return f"{count:,} {one if count == 1 else (many or one + 's')}"


def _show(value) -> str:
    """A value as the page prints it in a sentence."""
    if isinstance(value, float) and value.is_integer():
        return f"{int(value):,}" if abs(value) >= 10000 else str(int(value))
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    if isinstance(value, float) and abs(value) < 0.1:                # 0.005, which is not 0.01
        return f"{value:.3f}".rstrip("0").rstrip(".") if abs(value) >= 0.001 else f"{value:.2g}"
    if isinstance(value, float):
        return f"{value:,.2f}".rstrip("0").rstrip(".")
    return f"“{value}”"


def _day(when: pd.Timestamp) -> str:
    return f"{when.day} {when:%B %Y}"


_ORDER_SAID = {"day": "Day first", "month": "Month first", "year": "Year first"}


def _like_a_date(value, among: pd.Series) -> str:
    """010524 as the file has it, and not the 10,524 it was read as."""
    return str(value).strip() if isinstance(value, str) else str(int(value)).zfill(8 if among.max() > 99_12_31 else 6)


def _list_or(words: list[str]) -> str:
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} or {words[-1]}"


def _list(words: list[str]) -> str:
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}"


def _finding(kind: str, level: str, title: str, detail: str, items: list[dict] | None = None, cases: int | None = None, fix: dict | None = None, ways: list[dict] | None = None, at=None) -> dict:
    items = items or []
    out = {"id": kind, "level": level, "title": title, "detail": detail,
           "vars": items[:LISTED], "more": max(0, len(items) - LISTED), "cases": cases}
    if at is not None:          # the first few of the cases, to be gone to
        out["at"] = [int(x) for x in at[:SHOWN]]
    if fix:
        out["fix"] = fix
    if ways:                    # one of these, which only the person can say
        out["ways"] = ways
    return out


# What is as good as never a number of itself: 1 and 2 under Gender stand for words. A site, a school or a ward may well be called 3.
_A_CODE = re.compile(r"\b(gender|sex|ethnic(ity)?|ethnic group|race|treatment|treat|trt|arm|condition|group|region|country|marital( status)?|status|education|qualification|employment|occupation|smok(er|ing)|tenure|religion|department|dept|category|type|role)$", re.I)
# Typeform and many a database write No and Yes as 0 and 1. "Do you prefer tea or coffee?" may have either as its 1.
_YES_OR_NO = re.compile(r"^\W*(?:q?\d+\w?\W+)?(?:do|does|did|have|has|had|are|is|was|were|will|would|can|could|should|may)\b\s+\w", re.I)
# And so does one word for something that happened or did not: converted, survived, active.
_IT_HAPPENED = re.compile(r"\W*(?:(?:has|ever|been|user|customer|patient|email) )?(?:converted|conversion|clicked|opened|subscribed|unsubscribed|purchased|bought|churn(?:ed)?|survived|died|deceased|renewed|attended|responded|completed|cancelled|canceled|returned"
                          r"|refunded|passed|retained|defaulted|enrolled|consented|signed up|registered|donated|volunteered|promoted|selected|shortlisted|hired|appointed|active|eligible|disabled|pregnant|vaccinated|readmitted|relapsed|recovered|smoker|diabetic|diabetes|hypertension|retired|employed|married|voted|resolved|urgent)\W*", re.I)
_ONE_OR_THE_OTHER = re.compile(r"\bor\b|\bwhich\b|/", re.I)
_IN_A_RUN = re.compile(r"__\d+$")

# What a thing or a person is called. "Job title" is not here: people word their own, and sorting them is worth doing.
_CALLED = re.compile(r"(?<!job )(?<!role )(?<!post )title\b|(name|author|publisher|address|street|venue|countr(y|ie)|track|journal)s?\b", re.I)


def says_whether(v: dict) -> bool:
    """Whether a variable asks something with a yes or a no to it, by its heading."""
    said = str(v.get("label") or v["name"]).replace("_", " ")
    return bool(_IT_HAPPENED.fullmatch(said) or _YES_OR_NO.search(said) and not _ONE_OR_THE_OTHER.search(said))


def _in_a_sentence(answer: str) -> bool:
    """Whether an answer reads as writing and not as a name: Somis Union
    Elementary and Yemen, Republic of have hardly a word in small letters.
    Capitals throughout, or a script that has none, say nothing."""
    words = [w for w in answer.replace("et al", "").split()[1:] if w[:1].isalpha()]
    small = sum(not w[0].isupper() for w in words)
    return answer.isupper() or small > len(words) / 3


def own_words(answers: list[str], cases: list[int], about: str = "") -> bool:
    """Whether a question was answered in writing: sentences more often than
    single words, and most of them given by one person alone. Addresses,
    references and the like are mostly figures and are not, and nor are the
    names of people, places and things. about: the heading."""
    if len(about.split()) <= 4 and _CALLED.search(about) and "?" not in about:
        return False
    alone = [a for a, n in zip(answers, cases) if n == 1]
    if len(alone) < 8 or len(alone) < len(answers) / 2:
        return False
    length = sorted(len(a.split()) for a in alone)
    if length[len(length) // 2] < 3 or sum(any(c.isdigit() for c in a) for a in alone) >= len(alone) / 2:
        return False
    longer = [a for a in alone if len(a.split()) >= 3]
    return sum(map(_in_a_sentence, longer)) >= len(longer) / 2


_A_REMARK = re.compile(r"(?<![a-z])(?:comments?|notes?|remarks?|observations?)\W*$", re.I)            # most cases need none


def _is_id(var: dict) -> bool:
    return bool(ID_NAME.search(var["name"])) or bool(re.search(r"\bidentifier\b|\bunique id\b", var.get("label") or "", re.I))


BATCH = 12          # variables read at a time from a file too large to hold whole (40 took twice the room for a second saved)
WHOLE = 20_000_000  # cases times variables up to which a file is checked as one table


def standing_apart(x: np.ndarray) -> np.ndarray:
    """The values above the rest with a gap below them: far out in Tukey's
    terms, and twice as far from the middle as the last one before the gap.
    The long tail of incomes or waiting times runs on without one, and is
    how such things are, not a slip."""
    q1, middle, q3 = np.percentile(x, [25, 50, 75])
    if q3 <= q1:
        return x[:0]
    x = np.sort(x)
    first = int(np.searchsorted(x, q3 + FAR_OUT * (q3 - q1), side="right"))
    out, before = x[first:], x[first - 1:-1]
    apart = np.flatnonzero((out - before >= q3 - q1) & (out - middle >= 2 * (before - middle)))
    return out[apart[0]:] if len(apart) else x[:0]


class Columns:
    """A file's table as the check reads it: a batch of variables at a time.
    Several waves of a large survey in one file can be half a million cases by 300
    variables, and holding that whole, with the copies the checks make of
    it, took more than four gigabytes. A table handed over whole (a
    DataFrame) is one batch, and is checked exactly as it always was.

    read(names) gives the frame of those variables."""

    def __init__(self, names: list[str], rows: int, read, whole: pd.DataFrame | None = None):
        self.columns, self.rows, self._read, self.whole = list(names), int(rows), read, whole

    @classmethod
    def of(cls, df: pd.DataFrame) -> "Columns":
        return cls(list(df.columns), len(df), lambda names: df if list(names) == list(df.columns) else df[list(names)], whole=df)

    def __len__(self) -> int:
        return self.rows

    def read(self, names: list[str]) -> pd.DataFrame:
        return self._read(list(names))

    def one(self, name: str) -> pd.Series:
        return self._read([name])[name]

    def batches(self, names: list[str]):
        """The named variables' frames, in order: one frame for a table held whole."""
        size = max(1, len(names)) if self.whole is not None else BATCH
        for i in range(0, len(names), size):
            yield self._read(names[i:i + size])


def empty_cases(df: pd.DataFrame, variables: list[dict]) -> pd.Series:
    """True for a case with nothing in any variable but an identifier. A
    blank is a cell with nothing in it: an answer of "refused" that is marked
    as missing is still an answer, and its case is not empty."""
    other = [v["name"] for v in variables if not _is_id(v) and v["name"] in df.columns]
    if not other:
        return pd.Series(False, index=df.index)
    return df[other].isna().all(axis=1)


# ---------------------------------------------------------------- the checks

def _copies_and_blanks(table: Columns, variables: list[dict]) -> tuple[np.ndarray, np.ndarray]:
    """Which cases repeat an earlier one on every variable, and which
    have nothing in any variable but an identifier. A table read in batches
    is compared by a number worked from each case's values, batch after
    batch, so no two batches are ever held together; two different cases
    share such a number about once in a million million files."""
    if table.whole is not None:
        return np.flatnonzero(table.whole.duplicated(keep="first")), np.flatnonzero(empty_cases(table.whole, variables))
    other = {v["name"] for v in variables if not _is_id(v)}
    key, blank = np.zeros(len(table), dtype="uint64"), np.ones(len(table), dtype=bool)
    for part in table.batches(table.columns):
        with np.errstate(over="ignore"):
            key = key * np.uint64(1099511628211) + pd.util.hash_pandas_object(part, index=False).to_numpy(dtype="uint64")
        names = [c for c in part.columns if c in other]
        if names:
            blank &= part[names].isna().all(axis=1).to_numpy()
    return np.flatnonzero(pd.Series(key).duplicated(keep="first")), np.flatnonzero(blank) if other else np.array([], dtype=int)


def _by_the_item(df: Columns, variables: list[dict]) -> bool:
    """Whether each row is one thing in an order, and the order is told of on its first row."""
    from .layout import on_the_first_row
    from .transforms import missing_mask

    info = {v["name"]: v for v in variables}
    return on_the_first_row(lambda n: (col := df.one(n)).mask(missing_mask(col, info[n])), list(info), len(df)) is not None


_ORDER = re.compile(r"(?:.*\b)?(?:order|invoice|receipt|basket|transaction|bill|ticket|sale|booking|till)s?(?: *(?:no\.?|num(?:ber)?|id|ref(?:erence)?|code|#))?", re.I)
_HOW_MANY = re.compile(r"\b(qty|quantity|units|no\.? of items|items)\b", re.I)


def _lines_of_orders(df: Columns, variables: list[dict], copies: np.ndarray) -> tuple[bool, bool]:
    """Whether each row is a line of an order, with the order's number on
    each, so that two the same may be two of the same thing; and whether how
    many of it were bought is there, so that they would more often be one
    line. An export that holds its orders twice over is no such file."""
    called = {v["name"]: str(v.get("label") or v["name"]).replace("_", " ") for v in variables}
    for v in variables:
        if v["type"] not in ("text", "number") or not _ORDER.fullmatch(called[v["name"]].strip()) or v["type"] == "number" and df.one(v["name"]).mod(1).any():
            continue
        order = df.one(v["name"])
        if order.isna().any() or not 0.2 * len(order) <= order.nunique() <= 0.95 * len(order):
            continue
        again = np.zeros(len(order), dtype=int)
        again[copies] = 1
        each = pd.DataFrame({"again": again}).groupby(order.to_numpy())["again"].agg(["sum", "size"])
        several = each[(each["sum"] > 0) & (each["size"] - each["sum"] > 1)]             # of several things, one or more there again
        if len(several) and (several["sum"] >= several["size"] - several["sum"]).mean() >= 0.5:
            return False, False
        return True, any(_HOW_MANY.search(c) for c in called.values())
    return False, False


def _where(col: pd.Series, answers: list) -> list[int]:
    """The first few cases that hold one of these answers, counted from 0."""
    return np.flatnonzero(col.isin(answers).to_numpy(dtype=bool, na_value=False))[:SHOWN].tolist() if answers else []


def _cases(df: Columns, variables: list[dict]) -> list[dict]:
    out = []
    n = len(df)
    if n < 2:
        return out
    ids = [v for v in variables if _is_id(v)]
    copies, blanks = _copies_and_blanks(df, variables)
    dup, empty = len(copies), len(blanks)
    if dup and _by_the_item(df, variables):             # two mugs in one order are two mugs
        dup = 0
    in_an_order, counted = _lines_of_orders(df, variables, copies) if dup else (False, False)
    if in_an_order and not counted:
        dup = 0
    # Where a fifth of the cases or more repeat, repeats are what the file is (a few questions, many people), not a fault.
    if dup and dup / n <= 0.2:
        # Two people cannot share an identifier, or a measure that takes a different value for nearly everyone, by chance;
        # two people can well give the same answers to a handful of questions. Only the first is safe to delete in one go.
        sure = not in_an_order and (bool(ids) or any(v["type"] != "text" and df.one(v["name"]).nunique() >= 0.5 * n for v in variables))
        out.append(_finding(
            "duplicate_cases", "look", "Cases that are exact copies",
            f"{_n(dup, 'case')} {'is' if dup == 1 else 'are'} identical to an earlier case on every variable. "
            + ("That usually means the same record was entered or exported twice." if sure else "They may be two of the same thing in one order, or one line entered twice." if in_an_order else "The same record may have been entered or exported twice, though in a file with few variables two people can simply have given the same answers."),
            cases=dup, fix={"label": "Delete the copy" if dup == 1 else f"Delete the {dup:,} copies, keeping one of each", "op": "clean_cases", "args": {"what": "duplicates"}} if sure else None, at=copies))
    items = []
    for v in ids:
        s = df.one(v["name"]).dropna()
        again = int(s.duplicated(keep=False).sum())
        # an identifier that mostly repeats is a group's number (a household, a school), not a case's
        if again and again / max(1, len(s)) <= 0.2:
            items.append({"name": v["name"], "note": f"{_n(int(s[s.duplicated(keep='first')].nunique()), 'value')} shared by {_n(again, 'case')}", "cases": np.flatnonzero(df.one(v["name"]).duplicated().to_numpy() & df.one(v["name"]).notna().to_numpy())[:SHOWN].tolist()})
    if items:
        out.append(_finding(
            "duplicate_ids", "fix", "The same identifier on more than one case",
            "An identifier should pick out one case. Where two cases share one, a person may be in the file twice, and matching this file to another will go wrong.",
            items))
    if empty and empty < n:
        out.append(_finding(
            "empty_cases", "look", "Cases with no answers at all",
            f"{_n(empty, 'case')} {'has' if empty == 1 else 'have'} nothing in any variable{' but the identifier' if ids else ''}. {'It adds' if empty == 1 else 'They add'} to the count of cases without adding any information.",
            cases=empty, fix={"label": "Delete the empty case" if empty == 1 else f"Delete the {empty:,} empty cases", "op": "clean_cases", "args": {"what": "empty"}}, at=blanks))
    return out


def _named_a_weight(var: dict) -> bool:
    label = var.get("label") or ""
    return bool(WEIGHT_NAME.search(var["name"]) or WEIGHT_LABEL.search(label)) and not NOT_A_SURVEY_WEIGHT.search(f"{var['name']} {label}")


def _like_a_weight(var: dict, w: pd.Series, design: bool = False) -> bool:
    """Whether a variable is a survey's weight, by its name and its label. A
    column headed weight, or wt, is far more often what somebody or
    something weighs, so its figures have to be a survey's too: about one on
    average, or a thousand people and more to a case. design: the file names
    the strata or clusters of a sample."""
    label = var.get("label") or ""
    if not _named_a_weight(var):
        return False
    m = _ANY_WEIGHT.match(var["name"])
    weighed_when = not WEIGHT_LABEL.search(label) and _WEIGHED_WHEN.search(f"{var['name']} {label}".replace("_", " "))
    if not weighed_when and (WEIGHT_LABEL.search(label) or not m or _A_SURVEYS.match(m[1]) or _A_SURVEYS.match(m[2] or "") or design):
        return True
    w = w[w.notna()].to_numpy(dtype="float64")
    if not len(w):
        return False
    return 0.7 <= w.mean() <= 1.4 or w.mean() >= 1_000 and bool((w % 1 != 0).any() or w.max() >= 20 * w.min())


def _design_named(df: Columns, meta: dict) -> dict[str, str]:
    """The variables named as the strata and the clusters of the sample. None
    at all where two could be either: half a design, taken for the whole, is
    worse than being told nothing."""
    out = {}
    for what, name, label in (("strata", STRATA_NAME, STRATA_LABEL), ("cluster", CLUSTER_NAME, CLUSTER_LABEL)):
        found = [v["name"] for v in meta["variables"] if v["name"] in df.columns and v["type"] != "date" and v["name"] != meta.get("weight") and v["name"] not in out.values()
                 and (name.search(v["name"]) or label.search(v.get("label") or "")) and not NOT_THE_SAMPLES.search(v.get("label") or "")
                 and 2 <= df.one(v["name"]).nunique() < len(df)]
        if len(found) > 1:
            return {}
        if found:
            out[what] = found[0]
    if "cluster" in out:
        columns = {k: df.one(n) for k, n in out.items()}
        pairs = pd.DataFrame(columns).dropna().drop_duplicates()
        if len(pairs) - (pairs["strata"].nunique() if "strata" in out else 1) < FEWEST_CLUSTERS:
            return {}
    return out


def _in_words(design: dict) -> str:
    return " and ".join(([f"strata {design['strata']}"] if "strata" in design else []) + ([f"clusters {design['cluster']}"] if "cluster" in design else []))


def _weight(df: Columns, meta: dict) -> list[dict]:
    name = meta.get("weight")
    if not name:
        # no weight is switched on: is there a variable that looks like one?
        maybe, sampled = [], bool(_design_named(df, meta))
        for v in meta["variables"]:
            if v["type"] != "number" or v["name"] not in df.columns or not _named_a_weight(v) or not _like_a_weight(v, w := df.one(v["name"]).dropna(), sampled):
                continue
            if len(w) >= 20 and (w > 0).mean() >= 0.95 and w.nunique() >= 10:
                maybe.append(v["name"])
        if not maybe:
            return []
        design = _design_named(df, meta) if len(maybe) == 1 else {}
        return [_finding(
            "weight_not_set", "look", "A weight that is not switched on",
            f"{_list(maybe[:3])} {'looks' if len(maybe) == 1 else 'look'} like a survey weight, and no weight is switched on, so every case counts the same. If the file is a weighted survey, its percentages and averages will not match the published ones until it is.",
            [{"name": m, "note": "named like a weight"} for m in maybe],
            fix={"label": f"Weight cases by {maybe[0]}{f', with {_in_words(design)}' if design else ''}", "op": "weight", "args": {"var": maybe[0], **design}} if len(maybe) == 1 else None)]
    if name not in df.columns:
        return []
    w = pd.to_numeric(df.one(name), errors="coerce")
    out = []
    bad = int((w.isna() | (w <= 0)).sum())
    if bad:
        out.append(_finding(
            "weight_unusable", "fix", "Cases the weight leaves out",
            f"The weight, {name}, is missing, zero or negative for {_n(bad, 'case')}. A weighted analysis cannot use those cases, so they drop out without a word.",
            [{"name": name, "note": f"{_n(bad, 'case')} with no usable weight"}], cases=bad))
    design = {} if meta.get("design") else _design_named(df, meta)
    if design:
        out.append(_finding(
            "design_not_set", "look", "How the sample was drawn is not used",
            f"{_list(list(design.values()))} {'looks' if len(design) == 1 else 'look'} like the {' and the '.join({'strata': 'strata', 'cluster': 'clusters'}[k] for k in design)} the sample was drawn by, and the weight is on without {'it' if len(design) == 1 else 'them'}. "
            "Percentages and averages are the same either way. Margins of error and tests are not: people in one cluster tend to answer alike, and leaving that out makes results look surer than they are.",
            [{"name": n, "note": f"named like the {'strata' if k == 'strata' else 'clusters'}"} for k, n in design.items()],
            fix={"label": f"Use {_in_words(design)}", "op": "weight", "args": {"var": name, **design}}))
    good = w[(w > 0) & w.notna()].to_numpy(dtype="float64")
    if len(good) >= 20:
        eff = kish_n(good)
        top = float(good.max() / good.mean())
        if eff / len(good) < 0.5 or top > 10:
            out.append(_finding(
                "weight_uneven", "look", "A few cases carry much of the weight",
                f"The largest weight is {top:,.1f} times the average, and the weighted file is worth about {eff:,.0f} equally weighted cases out of {len(good):,}. Results will be less certain than the number of cases suggests; the standard errors allow for it.",
                [{"name": name, "note": f"largest {_show(float(good.max()))}, smallest {_show(float(good.min()))}"}]))
    return out


_MAY_FALL = re.compile(r"(?<![a-z])(chang\w*|diff|difference\w*|net|balance|swing|variance|gains?|growth|gd|delta|movement|moved|profit|temp|temperature|progress|versus|vs|groc|gric|pgic|cgi|rating of change|delay\w*|late(?:ness)?|early|overrun|time from|subscribers?|followers?)(?![a-z])", re.I)


def _stands_apart(var: dict, x: float, low: float, high: float) -> bool:
    """A usual code well clear of every real answer: 99 on a scale of 1 to
    5, but not 99 among ages up to 95, nor 88 out of 100 beside 71 and 78.
    A change of -1 is a change."""
    if x in NO_ANSWER_HIGH:
        return x - high >= max(3.0, 0.5 * (high - low), 0.25 * high)
    return low >= 0 and not (x > -10 and var.get("signed")) and not (x > -10 and _MAY_FALL.search(f"{var.get('name') or ''} {var.get('label') or ''}".replace("_", " ")))


def _no_answer_codes(var: dict, s: pd.Series, distinct: int | None = None) -> list:
    """Values of a number variable that look like "no answer" codes and are
    not marked as missing. `s` already has the marked ones taken out.
    distinct: how many different values s has, when known. A measure with
    very many (a million incomes) is looked at through the few values that
    could be codes, not by counting every value (_codes_among_many)."""
    if distinct is not None and distinct > MANY_VALUES:
        return _codes_among_many(var, s, distinct)
    counts = s.value_counts()
    if counts.empty:
        return []
    values = [float(x) for x in counts.index]
    labels = var.get("values") or {}
    found = [x for x in values if NO_ANSWER_LABEL.search(str(labels.get(code_key(x), "")))] if labels else []
    codes = set(NO_ANSWER_HIGH) | set(NO_ANSWER_LOW)
    # A code the file itself names as an answer ("97 = Other") is an answer, whatever its number.
    named = {x for x in values if str(labels.get(code_key(x), "")).strip()} if labels else set()
    maybe = [x for x in values if x in codes and x not in found and x not in named]
    if len(values) in (5, 7) and sorted(values) == list(range(-(len(values) // 2), len(values) // 2 + 1)):          # -2 to 2 and -3 to 3 are scales with a middle
        maybe = []
    rest = [x for x in values if x not in codes and x not in found]
    if maybe and len(rest) >= 2:
        low, high = min(rest), max(rest)
        # in a measure with many values, one stray case proves nothing: the code has to come up more than once
        often = 2 if len(values) > 20 else 1
        # and where hardly any figure comes twice, as in a table of amounts, £777 beside £571 is an amount
        hardly_twice = len(values) > 0.8 * counts.sum()
        above = [x for x in rest if x > 0]
        priced = len(above) >= 2 and sum(x % 10 == 9 for x in above) >= 0.8 * len(above)          # £19, £49 and £99 a month
        for x in maybe:
            if priced and x > 0 and x % 10 == 9:
                continue
            if counts[x] < often or hardly_twice and counts[x] == 1 and 100 < x < 2 * high:
                continue
            if _stands_apart(var, x, low, high):
                found.append(x)
    return sorted(found)


MANY_VALUES = 1000          # past this many different values, _no_answer_codes counts only the values that could be codes


def _among(s: pd.Series, values) -> np.ndarray:
    """Which of a number variable's values are among a few: Series.isin's
    answer, worked by comparing with each in turn, which for a handful of
    values on millions of cases takes a tenth of the time of isin's table."""
    x = s.to_numpy(dtype="float64")
    hit = np.zeros(len(x), dtype=bool)
    for v in set(values):
        hit |= x == float(v)
    return hit


def _distinct(var: dict, s: pd.Series) -> int:
    """How many different values a number variable has once its missing
    codes are set aside (s), or, for a measure with very many, a number of
    them that is surely past MANY_VALUES: every use of the count asks only
    whether it is past 1, 10, 60 or MANY_VALUES. The file's own count,
    made when the column was saved (datasets.column_stats), is of the values
    before the codes are set aside, and each code can take away only one;
    it is used only when the count of values it was made from still holds."""
    stats, codes = var.get("stats") or {}, [c for c in var.get("missing") or [] if isinstance(c, (int, float))]
    if not var.get("missing_range") and isinstance(stats.get("distinct"), int) and isinstance(stats.get("valid"), int):
        floor = stats["distinct"] - len(codes)
        if floor > MANY_VALUES and (stats["valid"] >= len(s) if codes else stats["valid"] == len(s)):
            return floor
    return int(s.nunique())


_A_FAULT = re.compile(r"fault|error|fail|missing|invalid|offline|no (reading|signal|data)|disconnect|calibrat|unknown|estimat|n/?a(?![a-z])|not ", re.I)


def _of_its_own_kind(df, variables: list[dict], s: pd.Series, a: float) -> bool:
    """Whether a figure that comes again and again has a reason beside it:
    2,150.00 is always BACS SALARY, and nothing else is. Not where that
    reason is that there was no reading."""
    at = s.index[s == a]
    for v in variables:
        if v["type"] == "text" and v["name"] != s.name and 2 <= (v.get("stats") or {}).get("distinct", 0) <= 200:
            beside = df.one(v["name"]).loc[s.index]
            given = beside.loc[at].dropna().unique()
            if len(given) == 1 and beside.loc[at].notna().all() and not (beside.drop(at) == given[0]).any() and not _A_FAULT.search(str(given[0])) and text_key(given[0]) not in NO_ANSWER_TEXT:
                return True
    return False


def taken_back(df, variables: list[dict], name: str, s: pd.Series, codes: list) -> bool:
    """Whether -1 and -3 under Qty are goods brought back, and not codes for
    no answer: every case that has one is below nought in another variable
    as well (Total, -£3.40), and mostly by a figure that is no such code."""
    if not codes or max(codes) >= 0:
        return False
    at = s.index[_among(s, codes)]
    usual = set(NO_ANSWER_LOW)
    for v in variables:
        low = ((v.get("stats") or {}).get("said") or v.get("stats") or {}).get("min")
        if v["name"] != name and v["type"] == "number" and (low is None or low < 0):
            beside = df.one(v["name"]).loc[at].astype("float64")
            if (beside < 0).all() and beside.isin(usual).mean() < 0.5:
                return True
    return False


def _codes_among_many(var: dict, s: pd.Series, distinct: int) -> list:
    """_no_answer_codes for a measure with many different values, with the
    same answer: the values it weighs are the labelled ones and the usual
    codes, so only those are counted. The rest come in only through their
    lowest and highest value."""
    labels = var.get("values") or {}
    candidates = set(NO_ANSWER_HIGH) | set(NO_ANSWER_LOW)
    for k in labels:
        try:
            x = float(k)
        except ValueError:
            continue
        if code_key(x) == k:
            candidates.add(x)
    hits = s[_among(s, candidates)].value_counts()
    present = {float(x): int(c) for x, c in hits.items()}
    found = [x for x in present if NO_ANSWER_LABEL.search(str(labels.get(code_key(x), "")))] if labels else []
    codes = set(NO_ANSWER_HIGH) | set(NO_ANSWER_LOW)
    named = {x for x in present if str(labels.get(code_key(x), "")).strip()} if labels else set()
    maybe = [x for x in present if x in codes and x not in found and x not in named]
    rest = s[~_among(s, codes | set(found))]
    if maybe and len(rest) and rest.min() < rest.max():          # at least two different values besides the codes
        low, high = float(rest.min()), float(rest.max())
        for x in maybe:
            if present[x] < 2:                                     # many values: a code has to come up more than once
                continue
            if _stands_apart(var, x, low, high):
                found.append(x)
    return sorted(found)


# Dates that are meant to be years ahead: when a lease or a warranty ends, or a loan is paid off
_STILL_TO_COME = re.compile(r"\b(ends?|ending|expir\w+|due|renewals?|matur\w+|until|valid (to|till)|best before|use by|target|retire\w*|review|break|warranty|deadline|planned|forecast|next|completion)\b", re.I)
_HEIGHT = re.compile(r"(?<![a-z])(heights?|how tall|stature)(?![a-z])", re.I)


def in_two_units(said: str, s: pd.Series) -> pd.Series | None:
    """Which heights are in metres, where people gave 1.72 and 172 to the
    same question. None for any other column."""
    if not _HEIGHT.search(said.replace("_", " ")) or not len(s):
        return None
    metres, centimetres = s.between(1.1, 2.3), s.between(110, 230)
    return metres if metres.sum() >= 2 and centimetres.sum() >= 2 and (metres | centimetres).all() else None


def _said_instead(spell: list[str], cases: list[int], real_at: list[int], read: dict, share: float) -> set[str]:
    """“died” for a few of the plants where the rest have 10.2cm: a word or
    two that come up again and again, and are no amount."""
    left = [i for i in real_at if spell[i] not in read]
    if len(left) == 2 and len({cases[i] for i in real_at}) == 1:               # 1time, 2times, drugD and drugE, ten of each: the groups of an experiment
        return set()
    return {spell[i] for i in left} if share >= 0.6 and len(left) <= 2 and all(cases[i] > 2 and not any(c.isdigit() for c in spell[i]) for i in left) else set()


def words_that_tell(left: dict[str, int], out_of: int) -> list[str]:
    """Declined and Withdrawn, for many of the grants where the rest have
    £6,000: a word or three that say what became of those cases, which reading
    the figures as numbers would lose. Not a rare one, nor one that says only why
    there is no figure (TBC, abs, void).
    left: how many cases have each answer that is no number."""
    said: dict[str, list] = {}
    for a, n in left.items():
        if text_key(a) not in NO_ANSWER_TEXT:
            said.setdefault(text_key(a), [" ".join(str(a).split()), 0])[1] += n
    told = list(said.values())
    return [a for a, _ in told] if 1 <= len(told) <= 3 and all(n > 2 and len(a) > 3 and not any(c.isdigit() for c in a) and (_WHAT_BECAME.fullmatch(a) or not _WHY_NO_FIGURE.fullmatch(a)) for a, n in told) and sum(n for _, n in told) >= 0.2 * out_of else []


def numbers_as_text(meta: dict, var: dict, series: pd.Series) -> dict | None:
    """Whether a variable held as text is a number to a person ("£1,250"), by
    the rule the check goes by: its finding, with the fix, or None."""
    found = _variables(Columns([var["name"]], len(series), lambda _: series.to_frame(var["name"])), {**meta, "sets": [], "filter": None}, [var])
    return next((f for f in found if f["id"] in ("numbers_as_text", "amounts_as_text", "past_limits")), None)


def beside_words(name: str, s: pd.Series):
    """textfiles.dates_beside_words, of a variable that may hold dates by its name."""
    from .datasets import NO_DATE
    from .textfiles import dates_beside_words

    return None if NO_DATE.search(name.replace("_", " ")) else dates_beside_words(s)


_A_WEEKDAY = {d[:k]: i for i, d in enumerate(("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")) for k in (2, 3, 4, 5, len(d))} | {"weds": 2}


def _year_by_the_day(df: Columns, variables: list[dict], name: str, latest: int) -> tuple[int, str] | None:
    """The year that 3 Nov is of, where a column beside it says that it was
    a Monday, and that column's name. Not a rota, whose days are not its dates' own."""
    for v in variables:
        if v["type"] != "text" or v["name"] == name or not 3 <= (v.get("stats") or {}).get("distinct", 0) <= 7:
            continue
        both = df.read([name, v["name"]]).dropna()
        day = both[v["name"]].map(lambda x: _A_WEEKDAY.get(str(x).strip().lower().rstrip(".")))
        if day.isna().any() or not len(both):
            continue
        for year in range(latest, latest - 11, -1):
            read = days_of_no_year(both[name], year)
            if read and (read[0].dt.weekday == day).mean() >= 0.95:
                return year, v.get("label") or v["name"]
    return None


def _variables(df: Columns, meta: dict, variables: list[dict], weight: str | None = None) -> list[dict]:
    n = len(df)
    with_ends: list[str] = []
    one_value: list[dict] = []
    open_top: list[dict] = []
    money = worked_out.money_in_and_out(df.read, variables, made_already=True) or {}
    in_and_out = {money.get("in"), money.get("out")}
    empty, constant, mostly, codes, blanks, as_text, untidy, unlabelled, far, dates, either, measured, rated, together, written, measured_in, limited, by_hand, spans, paired, clocks, ticked_or_blank, so_many_of, worded = [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], []
    part_dates: list[dict] = []
    no_year: list[dict] = []
    which_first: list[dict] = []
    any_way: list[dict] = []
    tall: list[dict] = []
    in_order_of: list[dict] = []                # things put in order, with all of the order in a cell
    yes_or_no: list[dict] = []                  # 0 and 1 to Do you want to hear more?
    unnamed: list[dict] = []                    # codes with nothing to say what each means
    whose: list[dict] = []                      # what says who people are
    letters: set[str] = set()                   # the answers of the ratings cut to their first letters, SA and SD
    short_of: dict[str, list[str]] = {}
    only: dict[str, object] = {}                # the one value of each variable that has just one, None for a variable with none
    full: set[str] = set()                      # the variables every case has a value for
    a_slip: list[dict] = []                     # answers one letter from one that many gave
    ticked_in: dict[str, tuple | None] = {}     # how many each of those was chosen by, if it is a tick
    held: dict[str, set[str]] = {}              # what is in each variable that holds one or two different things
    ticked = {s.get("label") for s in meta.get("sets") or []}                 # the questions already made into ticks
    # words that the filter or a set of tick boxes goes by cannot be numbered in place
    going_by = (meta.get("filter") or {}).get("expr")
    try:
        spoken_for = {*(names_used(going_by) if going_by else []), *(n for r in meta.get("sets") or [] for n in r["vars"])}
    except FormulaError:
        spoken_for = {v["name"] for v in meta["variables"]}
    code_fix, blank_fix = [], []
    today = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    by_name = {v["name"]: v for v in variables}
    cleaned = ((name, clean[name]) for part in df.batches([v["name"] for v in variables]) for clean in [apply_missing(part, meta)] for name in clean.columns)
    for name, column in cleaned:
        v = by_name[name]
        kind = v["type"]
        s = column.dropna()
        have = len(s)
        if have == 0:
            empty.append({"name": name, "note": "no values"})
            only[name] = None
            ticked_in[name] = one_choice.glance(column, v)
            continue
        distinct = _distinct(v, s) if kind == "number" else int(s.nunique())
        if have == n:
            full.add(name)
        if distinct <= 2 and kind != "date":
            ticked_in[name] = one_choice.glance(column, v)
            held[name] = {text_key(str(code_key(x) if kind == "number" else x)) for x in s.unique()}
        if distinct == 1:
            only[name] = json_value(s.iloc[0])
        some = s.iloc[:: max(1, have // 2000)].unique()
        if kind == "text" or kind == "number" and abs(float(some[0])) >= 1e8 and float(some[0]).is_integer():
            told = personal.kind(personal.said(v), [str(x) if kind == "text" else f"{float(x):.0f}" for x in some], have)
            if told:
                whose.append({"name": name, "note": told[0], "_alone": told[1]})
        elif kind == "number" and distinct >= 10 and (told := personal.place(personal.said(v))):
            whose.append({"name": name, "note": told[0], "_alone": told[1]})
        elif kind == "date" and personal.born(personal.said(v)):
            whose.append({"name": name, "note": "dates of birth", "_alone": False})
        if distinct == 1 and n > 1 and 3 <= have < n and not (v.get("missing") or v.get("missing_range")) and (kind == "text" and (text_key(s.iloc[0]) in TICKS or text_key(s.iloc[0]) in (text_key(name), text_key(v.get("label") or name))) or kind == "number" and s.iloc[0] == 1 and (v.get("values") or TICK_BOX) == TICK_BOX):
            ticked_or_blank.append({"name": name, "note": f"{_show(json_value(s.iloc[0]))} for {_n(have, 'case')} and nothing for {n - have:,}", "_text": kind == "text", "_as": sorted(map(str, s.unique()))})
        elif distinct == 1 and n > 1:
            always = (v.get("values") or {}).get(code_key(s.iloc[0])) or json_value(s.iloc[0])          # a code, such as an account number, has no commas
            constant.append({"name": name, "note": f"always {int(always) if v['measure'] == 'nominal' and isinstance(always, float) and always.is_integer() else _show(always)}"})
        if n and have / n < 1 - MOSTLY_MISSING and not (ticked_or_blank and ticked_or_blank[-1]["name"] == name):
            if name not in in_and_out and not (kind == "text" and _A_REMARK.search((v.get("label") or name).replace("_", " "))):
                mostly.append({"name": name, "note": f"{100 * (1 - have / n):.0f}% missing", "_gap": 1 - have / n})

        if kind in ("number", "text") and (orders := dates_two_ways(s, f"{v.get('label') or ''} {name}")):
            one = _like_a_date(s.iloc[0], s)
            which_first.append({"name": name, "note": f"“{one}” may be {_list_or([_day(when.iloc[0]) for when in orders.values()])}", "_orders": orders, "_one": one})
            continue

        if kind == "number":
            found = _no_answer_codes(v, s, distinct)
            if found and taken_back(df, variables, name, s, found):
                found = []
            if found:
                hit = int(_among(s, found).sum())
                # Beside 0 and 1 alone, -1 is either no answer or worse, the same and better. Which of them, only the person knows.
                centred = found == [-1] and distinct == 3 and set(s.unique()) == {-1, 0, 1} and hit >= 0.05 * len(s)
                codes.append({"name": name, "note": f"{', '.join(_show(x) for x in found)} ({_n(hit, 'case')})" + (", unless it is one end of a scale of -1, 0 and 1. Mark it under Variables if it is not" if centred else ""), "_cases": hit})
                if not centred:
                    code_fix.append({"name": name, "codes": found})
            labels = v.get("values") or {}
            if not labels and distinct in (2, 3) and says_whether(v) \
                    and {float(x) for x in s.unique()} - set(found) == {0, 1}:
                yes_or_no.append({"name": name, "note": f"0 and 1, with {int((s == 1).sum()):,} of {have:,} saying 1"})
            elif not labels and 2 <= distinct <= 12 and have >= 3 * distinct and _A_CODE.search(name.replace("_", " ")) and not _IN_A_RUN.search(name):
                means = sorted(float(x) for x in s.unique() if x not in found)
                if len(means) >= 2 and means[0] in (0, 1) and all(x.is_integer() for x in means) and means[-1] <= 12:
                    unnamed.append({"name": name, "note": _list([_show(x) for x in means]) if len(means) <= 4 else f"{_show(means[0])} to {_show(means[-1])}"})
            if labels and distinct <= 60:
                seen = [float(x) for x in s.unique()]
                bare = sorted(x for x in seen if code_key(x) not in labels and x not in found)
                # labels on most of the answers and not on a few: a stray value. Labels on the two ends of a scale only is ordinary.
                if bare and (len(seen) - len(bare)) / len(seen) >= 0.6:
                    unlabelled.append({"name": name, "note": f"{', '.join(_show(x) for x in bare[:6])}{' and more' if len(bare) > 6 else ''} ({_n(int(s.isin(bare).sum()), 'case')})", "_at": bare})
                elif not bare and v.get("measure") == "scale" and 2 <= distinct <= FEW_ANSWERS:
                    measured.append({"name": name, "note": ", ".join(str(labels[k]) for k in sorted((code_key(x) for x in seen if code_key(x) in labels), key=float)[:3]) + (" and so on" if distinct > 3 else ""),
                                     "_measure": "nominal" if distinct <= 2 else "ordinal"})
            in_metres = in_two_units(f"{v.get('label') or ''} {name}", s)
            if in_metres is not None:
                tall.append({"name": name, "note": f"{_n(int(in_metres.sum()), 'case')} such as {_show(float(s[in_metres].iloc[0]))}, beside {_n(int((~in_metres).sum()), 'case')} such as {_show(float(s[~in_metres].iloc[0]))}", "_metres": 2 * int(in_metres.sum()) > len(s)})
            # a survey weight is meant to be uneven, and has its own check (_weight)
            elif v.get("measure") == "scale" and distinct > 10 and not _is_id(v) and name != weight and not _like_a_weight(v, s):
                x = s[~_among(s, found)].to_numpy(dtype="float64") if found else s.to_numpy(dtype="float64")
                above, below = standing_apart(x), -standing_apart(-x)
                again = [float(side[0]) for side in (below, above) if len(side) >= 3 and side.min() == side.max()]
                if again and (kinds := [a for a in again if _of_its_own_kind(df, variables, s, a)]):          # a salary among the other money paid in
                    above, below = above[~np.isin(above, kinds)], below[~np.isin(below, kinds)]
                    again = [a for a in again if a not in kinds]
                if again and (within := x[~np.isin(x, again)]).size and (again := [a for a in again if a < within.min() or a >= 5 * within.max() > 0]):
                    one_value.append({"name": name, "note": f"{' and '.join(f'{_show(a)} ({_n(int((x == a).sum()), "case")})' for a in again)}, beside {_show(float(within.min()))} to {_show(float(within.max()))}",
                                      "_cases": int(np.isin(x, again).sum()), "_codes": again, "_at": again})
                    above, below = above[~np.isin(above, again)], below[~np.isin(below, again)]
                if len(above) + len(below):
                    bits = ([f"{len(above):,} far above the rest, up to {_show(float(above.max()))}"] if len(above) else []) + ([f"{len(below):,} far below, down to {_show(float(below.min()))}"] if len(below) else [])
                    far.append({"name": name, "note": "; ".join(bits), "_cases": len(above) + len(below), "_at": [float(a) for a in (*above, *below)]})

        elif kind == "text":
            # Worked out over the different spellings, each with its number of cases, so a long file costs no more than a short one.
            counts = s.value_counts()
            spell, cases = [str(x) for x in counts.index], [int(c) for c in counts.to_numpy()]
            keys = [text_key(x) for x in spell]
            blank_at = [i for i, k in enumerate(keys) if k in NO_ANSWER_TEXT]
            # "NA" among two-letter country codes is Namibia, and among other short codes is one of them: where
            # nearly every answer is a short code in capitals, a placeholder spelt the same way is read as a code too.
            short = sum(1 for x in spell if _SHORT_CODE.match(x.strip()))
            if blank_at and (len(spell) >= 10 and short / len(spell) >= 0.9 or short_codes(f"{name} {v.get('label') or ''}", [x for x in spell if x.strip() != "NA"])):
                blank_at = [i for i in blank_at if not _SHORT_CODE.match(spell[i].strip())]
            about = f"{v.get('label') or ''} {name}".replace("_", " ")
            if any(keys[i] == "none" for i in blank_at) and none_is_nought(spell, about):
                blank_at = [i for i in blank_at if keys[i] != "none"]
            if any(keys[i] == "nil" for i in blank_at) and nil_is_nought(spell, about):
                blank_at = [i for i in blank_at if keys[i] != "nil"]                # nil beside 1, 2 and 5 is nought
            if NONE_IS_AN_ANSWER.search(about) or "some" in keys or any(keys[i] == "none" for i in blank_at) and len(spell) <= 12 and (
                    (turn := in_order(spell)) and any(text_key(x) == "none" for x in turn.steps)          # None, Mild, Moderate, Severe
                    or not EVERYONE_HAS.search(about) and not all(k in NO_ANSWER_TEXT or _as_number(x) is not None for k, x in zip(keys, spell))):
                blank_at = [i for i in blank_at if keys[i] != "none"]
            if {"+", "-"} <= {x.strip() for x in spell}:                              # positive and negative
                blank_at = [i for i in blank_at if spell[i].strip() != "-"]
            real_at = [i for i in range(len(keys)) if i not in set(blank_at)]
            blank = sorted(spell[i] for i in blank_at)
            real = sum(cases[i] for i in real_at)
            comma = comma_is_decimal([spell[i] for i in real_at])
            if real >= 3 and all(amounts.time_of_day(spell[i]) is not None for i in real_at):
                clocks.append(name)
            free = words_for_nought([spell[i] for i in real_at], about)
            labels = all(_NUMBERED.fullmatch(spell[i]) for i in real_at)
            none, nil = none_is_nought(spell, about), nil_is_nought(spell, about)
            nums = {i: None if labels else 0.0 if keys[i] == "none" and none or keys[i] == "nil" and nil or spell[i] in free else _as_number(spell[i], comma) for i in real_at}
            ok = sum(cases[i] for i in real_at if nums[i] is not None)
            how_many = a_count(f"{name}\n{v.get('label') or ''}")
            kept_back = any(_KEPT_BACK.fullmatch(keys[i]) for i in real_at) and len({x for x in nums.values() if x is not None}) >= MANY
            no_figure = {i for i in real_at if nums[i] is None and (_WHY_NO_FIGURE.fullmatch(keys[i]) or kept_back and _KEPT_BACK.fullmatch(keys[i]) or how_many and _NOT_COUNTED.fullmatch(keys[i] or spell[i].strip()))}
            stated = real - sum(cases[i] for i in no_figure)
            # "007" and "01234 567890" are codes that happen to be digits: read as numbers they would lose their zeros
            coded = _is_id(v) or any(_LEADING_ZERO.match(spell[i].strip()) for i in real_at) or bool(no_figures(pd.Series([spell[i].strip() for i in real_at]), about))
            between = separator_in([spell[i] for i in real_at], [cases[i] for i in real_at]) if len(real_at) > 2 else None
            if (part := beside_words(name, s)) is not None:
                part_dates.append({"name": name, "note": f"{_list([_show(x) for x in part[2][:3]])}{' and more' if len(part[2]) > 3 else ''} beside {_n(int(part[0].notna().sum()), 'date')}"})
            elif not ok and real >= 3 and (found := days_of_no_year(s)):
                known = _year_by_the_day(df, variables, name, found[1])
                found = known and days_of_no_year(s, known[0]) or found
                no_year.append({"name": name, "note": f"such as {_show(spell[real_at[0]])}, read as {span_of(found[0])}" + (f", when the days were those in {known[1]}" if known else ""), "_year": found[1]})
            elif len(real_at) > 2 and not any(n.startswith(f"{name[:50]}_year") for n in by_name) and in_order(tuple(spell[i] for i in real_at)) is None and (years := years_typed([spell[i] for i in real_at])) \
                    and not ((made := amounts.read([spell[i] for i in real_at], about)) and len(made[0]) >= len(years) and all(1000 <= x <= 2100 for x in made[0].values())):
                left = [spell[i] for i in real_at if spell[i] not in years]
                any_way.append({"name": name, "note": f"such as {_list([_show(x) for x in list(years)[:3]])}, from {min(years.values()):.0f} to {max(years.values()):.0f}" + (f", with {_list([_show(x) for x in left[:3]])} missing" if left else "")})
            elif len(real_at) > 2 and placed.in_an_order([spell[i] for i in real_at], [cases[i] for i in real_at]):
                if not placed.made_already(name, v, variables):
                    in_order_of.append({"name": name, "note": f"such as {_show(' '.join(spell[real_at[0]].split())[:80])}"})
            elif len(real_at) > 2 and (many := so_many([spell[i] for i in real_at])):
                if not any(n.startswith(f"{name[:32]}_") and n.endswith("_in_all") for n in by_name):
                    like = max(many[0], key=lambda a: (len(many[0][a]) in (2, 3), cases[spell.index(a)]))
                    so_many_of.append({"name": name, "note": f"such as {_show(' '.join(like.split())[:80])}, {_list([f'{n:,} for {many[1][k]}' for k, n in list(many[0][like].items())[:3]])}"})
            elif between:
                if clean_name(v.get("label") or name, 200) not in ticked:
                    apart = dict(zip(spell, split_cells(spell, between)))
                    most = max(spell, key=lambda x: (len(apart[x]) in (2, 3), counts[x]))
                    together.append({"name": name, "note": f"such as {_show(' '.join(most.split())[:80])}"})
            elif real >= 3 and not ok and f"{name[:50]}_from" not in by_name and (ends := two_dates([spell[i] for i in real_at])):
                like = next((e for e, (began, over) in ends.items() if began < over), next(iter(ends)))
                spans.append({"name": name, "note": f"such as {_show(like)}, from {_day(ends[like][0])} to {_day(ends[like][1])}"})
            elif ok < real and amounts.half_named(name, v.get("label") or name, amounts.two_names(about, by_name, [spell[i] for i in real_at])[0]) in by_name and amounts.two_readings([spell[i] for i in real_at], about):
                pass                            # each reading has a variable of its own already, and these are the answers as typed
            elif real >= 3 and ok < real and amounts.half_named(name, v.get("label") or name, amounts.two_names(about, by_name, [spell[i] for i in real_at])[0]) not in by_name and (halves := amounts.two_readings([spell[i] for i in real_at], about)):
                like = next(iter(halves))
                if times := amounts.multiplied(list(halves), about):
                    paired.append({"name": name, "_three": len(times[1]) >= 3, "note": f"such as {_show(like)}, {_list([f'{x:g} as {what}' for x, what in zip(halves[like], times[1])])}"})
                elif len(halves[like]) == 3:
                    x, low, high = halves[like]
                    with_ends.append(name)
                    paired.append({"name": name, "note": f"such as {_show(like)}, {x:g} between {low:g} and {high:g}"})
                else:
                    paired.append({"name": name, "note": f"such as {_show(like)}, {' and '.join(f'{what}{x:g}' if what in ('£', '$', '€') else f'{x:g}' + ('' if what in ('figure', 'number', 'bracketed') else {'1min': ' at 1 minute', '5min': ' at 5 minutes', **{k: f' as the {k}' for k in ('mean', 'SD', 'SE', 'spread')}, **({'pregnancies': ' pregnancy', 'births': ' birth'} if x == 1 else {})}.get(what, f' {what}')) for x, what in zip(halves[like], amounts.two_names(about, by_name, list(halves))))}"})
            elif real >= 3 and not ok and (halves := number_and_word([spell[i] for i in real_at], about)):
                like = next(iter(halves[0]))
                if not all(n in by_name for n, _ in names_for(name, "", halves[1])):
                    worded.append({"name": name, "note": f"such as {_show(like)}, {halves[0][like][0]:g} as the {halves[1][0].split()[0].lower()} and {halves[0][like][1]} as the {halves[1][1].lower()}"})
            elif real and not coded and stated >= real / 2 and AMOUNTS * stated / 2 <= ok < real and (near := amounts.roughly([spell[i] for i in real_at], about)) and ok + (guessed := sum(cases[i] for i in real_at if nums[i] is None and spell[i] in near)) >= AMOUNTS * stated:
                most = sorted((i for i in real_at if nums[i] is None and spell[i] in near), key=lambda i: -cases[i])
                left = [spell[i] for i in real_at if nums[i] is None and spell[i] not in near]
                by_hand.append({"name": name, "note": ", ".join(f"{_show(spell[i])} read as {_show(near[spell[i]])}" for i in most[:3]) + (" and so on" if len(most) > 3 else "") + f" ({_n(guessed, 'case')}, {100 * guessed / real:.0f}%)" + (f", with {_list([_show(x) for x in left[:4]])} missing" if left else "")})
            elif real >= 3 and not coded and ok < real and (steps := or_more([spell[i] for i in real_at], comma)):
                last, top = steps[1], max(steps[0].values())
                left = [spell[i] for i in real_at if spell[i] not in steps[0]]
                open_top.append({"name": name, "note": f"{_show(last)} read as {_show(top)}, and still called {_show(last)} ({_n(sum(cases[i] for i in real_at if spell[i].strip() == last), 'case')})" + (f", with {_list([_show(x) for x in left[:4]])} missing" if left else "")})
            elif real and not coded and stated >= real / 2 and stated / 4 <= ok < real and (limit := past_limits([spell[i] for i in real_at], about, comma)) and ok + (past := sum(cases[i] for i in real_at if spell[i] in limit)) >= AMOUNTS * stated:
                most = sorted((i for i in real_at if spell[i] in limit), key=lambda i: -cases[i])
                left = [spell[i] for i in real_at if nums[i] is None and spell[i] not in limit]
                limited.append({"name": name, "note": ", ".join(f"{_show(spell[i])} read as {_show(limit[spell[i]][0])}" for i in most[:3]) + (" and so on" if len(most) > 3 else "") + f" ({_n(past, 'case')}, {100 * past / real:.0f}%)" + (f", with {_list([_show(x) for x in sorted(free)[:3]])} read as 0" if free else "") + (f"{' and' if free else ', with'} {_list([_show(x) for x in left[:4]])} missing" if left else "")})
            elif real >= 3 and ok < real and not ((turn := in_order(tuple(spell[i] for i in real_at))) and turn.ranked) and (read := amounts.read([spell[i] for i in real_at], about)) and (covered := sum(cases[i] for i in real_at if spell[i] in read[0] or keys[i] in ("nil", "none"))) >= AMOUNTS * (real - sum(cases[i] for i in real_at if spell[i] in (no_time := amounts.without_a_time(spell, read[1]) | _said_instead(spell, cases, real_at, read[0], covered / real)))) and covered > ok:
                as_read = [spell[i] for i in real_at if spell[i] in read[0] and nums[i] is None]
                left = [spell[i] for i in real_at if spell[i] not in read[0] and nums[i] != 0]                       # a bare 154 among kilos may be pounds
                like = max(as_read, key=lambda a: (not amounts.a_guess(a, about), not a.lstrip("£$€-").replace(",", "").startswith(f"{read[0][a]:g}"), read[0][a] != 0))             # the first that tells most: 90 mins, read as 1.5 hours
                measured_in.append({"name": name, "_like": like, "_read": read[0][like], "_unit": (read[1], float(np.median(list(read[0].values())))), "_about": about,
                                    "note": (f", with {_list([_show(x) for x in noughts[:3]])} read as 0" if (noughts := sorted(set(free) | {spell[i] for i in real_at if keys[i] in ("none", "nil") and nums[i] == 0})) else "") + (f", with {_list([_show(x) for x in left[:4]])} missing" + (", and kept in a second variable" if words_that_tell({spell[i]: cases[i] for i in real_at if spell[i] in left}, real) else "") if left else "")
                                    + (f", and the {_n(sum(n for x, n in zip(spell, cases) if x in some), 'case')} like {_show(some[0])} as near as can be" if (some := [x for x in as_read if amounts.a_guess(x, about)]) else "")
                                    + (f", and pay by the hour as {_show(amounts.HOURS_IN_A_YEAR)} hours a year" if read[1] == "a year" and any(amounts.BY_THE_HOUR.search(x) for x in as_read) else "")
                                    + (f", and {_show(remarked[0])} as {_show(amounts.less_the_remark(remarked[0]))}" if (remarked := [x for x in as_read if x not in some and amounts.less_the_remark(x) != x]) else "")
                                    + (f", and {_show(bare[0])} with no unit as {_show(round(read[0][bare[0]], 2))}" if (bare := [spell[i] for i in real_at if nums[i] and spell[i] in read[0] and abs(read[0][spell[i]] - nums[i]) > 1e-9]) else "")})
            elif real and ok < real and len(real_at) <= 6 and 0 < sum(nums[i] is None and _LIMIT.match(spell[i].strip()) is not None for i in real_at) == sum(nums[i] is None for i in real_at) and in_order(tuple(spell[i] for i in real_at)) is not None:
                pass                    # 0, 1 and "2+" are three groups in order, and those at "2+" matter most
            elif real and ok >= 3 and not coded and (ok / real >= 0.9 or ok / real >= 0.5 and len({x for x in nums.values() if x is not None}) >= 3 and all(keys[i] in _VAGUE for i in real_at if nums[i] is None) or ok / real >= 0.4 and all(cases[i] > 2 for i in real_at if nums[i] is None) and _measured_but_for([spell[i] for i in real_at if nums[i] is None], {x for x in nums.values() if x is not None}, 2 if all(re.search(r"[£$€]", spell[i]) for i in real_at if nums[i]) else 3 if how_many or amounts.in_units_of_time(about) or "U" in free else 10)
                                                or ok / real >= 0.5 and all(i in no_figure for i in real_at if nums[i] is None) and (len({x for x in nums.values() if x is not None}) > 2 or ok < 10)          # 20%, 0% and Exempt are the groups of a tax
                                                or ok / real >= 0.25 and ok >= 10 and all(re.search(r"[£$€]", spell[i]) for i in real_at if nums[i]) and words_that_tell({spell[i]: cases[i] for i in real_at if nums[i] is None}, real)):
                # one finding for the variable, not two: reading it as numbers also clears its placeholders
                odd = sorted({spell[i] for i in real_at if nums[i] is None} | set(blank))
                nought = sorted(set(free) | {spell[i] for i in real_at if keys[i] in ("none", "nil") and nums[i] == 0})
                zero = f"with {', '.join(_show(x) for x in nought)} read as 0" if nought else ""
                money = sorted(set(amounts.currencies(spell).values()))
                told = words_that_tell({spell[i]: cases[i] for i in real_at if nums[i] is None}, real)
                as_text.append({"name": name, "_at": list(odd), "_much": [spell[i] for i in real_at if nums[i] is None and keys[i] in _VAGUE - {"few", "a few", "some", "not many", "a couple"}], "note": f"in {' and '.join(money)}, so a second variable will say which" if money else zero or ALL_NUMBERS if not odd else f"every value but {', '.join(_show(x) for x in odd[:4])}{' and more' if len(odd) > 4 else ''} ({_n(sum(cases[i] for i in range(len(spell)) if spell[i] in odd), 'case')}){', ' + zero if zero else ''}{', kept in a second variable' if told else ''}"})
            else:
                if own_words([spell[i] for i in real_at], [cases[i] for i in real_at], (v.get("label") or name).replace("_", " ")) and not _is_id(v) and not made_from(meta, name):
                    written.append({"name": name, "note": f"{_n(real, 'answer')}, {len(real_at):,} of them different" if len(real_at) < real else f"{_n(real, 'answer')}, all different"})
                if blank:
                    hit = sum(cases[i] for i in blank_at)
                    blanks.append({"name": name, "note": f"{', '.join(_show(x) for x in blank[:4])} ({_n(hit, 'case')})", "_cases": hit})
                    blank_fix.append({"name": name, "codes": blank})
                if distinct <= RATED and name not in spoken_for and (order := in_order(tuple(spell))) and order.rating:
                    steps = list(dict.fromkeys(text_key(x) for x in as_asked(order, about).steps))
                    ends = [next(x for x in spell if text_key(x) == k) for k in (steps[0], steps[-1])]
                    rated.append({"name": name, "note": f"{' '.join(ends[0].split())} to {' '.join(ends[1].split())}", "_words": {text_key(x) for x in spell}})
                    if in_letters(spell):
                        letters |= {text_key(x) for x in spell}
                elif 3 <= distinct <= 5 and name not in spoken_for and all(len(x.strip()) <= 4 for x in spell):
                    short_of[name] = spell
                if real and distinct <= 500:
                    groups: dict[str, list[str]] = {}
                    one = one_answer([spell[i] for i in real_at])
                    for i in real_at:
                        groups.setdefault(one[spell[i]], []).append(spell[i])
                    twice = [sorted(g) for g in groups.values() if len(g) > 1]
                    if twice:
                        untidy.append({"name": name, "note": f"{_n(len(twice), 'answer')} spelt more than one way, such as {_list([_show(x) for x in twice[0][:3]])}"})
                    together_as: dict[str, int] = {}
                    neat = best_spelling({spell[i]: cases[i] for i in real_at})
                    for i in real_at:
                        together_as[neat[spell[i]]] = together_as.get(neat[spell[i]], 0) + int(cases[i])
                    if slipped := same_words.slips(together_as):
                        a_slip.append({"name": name, "note": _list([f"{_show(a)} ({together_as[a]}) for {_show(b)} ({together_as[b]:,})" for a, b in list(slipped.items())[:4]]) + (f" and {len(slipped) - 4} more" if len(slipped) > 4 else ""), "_at": list(slipped)})

        elif kind == "date":
            when = pd.to_datetime(s, errors="coerce").dropna()
            if v.get("either_way") and could_be_swapped(when):
                either.append({"name": name, "note": f"read as {_day(when.min())} to {_day(when.max())}"})
            if len(when):
                early = int((when < pd.Timestamp(1900, 1, 1)).sum())
                if early > len(when) / 2 and when.nunique() > 10 and when.value_counts().iloc[0] < early / 2:            # a parish register is all of it as old as that, and no slip
                    early = 0
                to_come = _STILL_TO_COME.search(f"{v.get('label') or ''} {name}".replace("_", " ")) is not None
                late = int((when > pd.Timestamp(today) + pd.Timedelta(days=366 * (150 if to_come else 1))).sum())
                if early or late:
                    ahead = "150 years" if to_come else "a year"
                    bits = ([f"{_n(early, 'date')} before 1900"] if early else []) + ([f"{_n(late, 'date')} more than {ahead} ahead"] if late else [])
                    dates.append({"name": name, "note": " and ".join(bits)})

    out = []
    if codes:
        codes.sort(key=lambda i: -i["_cases"])
        out.append(_finding(
            "no_answer_codes", "fix", "Codes for “no answer” counted as real answers",
            f"{_n(len(codes), 'variable')} {'holds' if len(codes) == 1 else 'hold'} a number that looks like a code for “don’t know”, “refused” or “not applicable”, and it is not marked as missing. Left as it is, it goes into every average and percentage as if it were an answer.",
            codes, fix={"label": "Mark these codes as missing", "op": "missing_codes", "args": {"items": code_fix}} if code_fix else None))
    if in_order_of:
        one = len(in_order_of) == 1
        out.append(_finding(
            "order_in_a_cell", "fix", "An order of things, in one cell",
            f"{_n(len(in_order_of), 'question')} asked people to put things in order, and {'holds' if one else 'hold'} the whole order in one cell, as Microsoft Forms writes it. Every order counts as an answer of its own. "
            "With a variable for each thing that holds the place it was given, 1 for first, Tally can say what came first and how far people agree.",
            in_order_of, fix={"label": "Give each thing its place", "op": "split_answers", "args": {"vars": [i["name"] for i in in_order_of]}}))
    if so_many_of:
        one = len(so_many_of) == 1
        out.append(_finding(
            "counted_in_words", "fix", "How many of each, in one cell",
            f"{_n(len(so_many_of), 'variable')} {'says' if one else 'say'} how many there are of several things in one cell. Every mix counts as an answer of its own, and none of it can be added up or averaged. A variable for each thing holds how many there are of it, and one more holds how many there are in all.",
            so_many_of, fix={"label": "Make a number for each", "op": "split_answers", "args": {"vars": [i["name"] for i in so_many_of]}}))
    if together:
        one = len(together) == 1
        out.append(_finding(
            "several_answers", "fix", "Several answers in one cell",
            f"{_n(len(together), 'question')} let people choose more than one answer, and {'holds' if one else 'hold'} everything each person chose in one cell, as Microsoft Forms and Google Forms write it. Every mix of answers counts as an answer of its own, so no table can say how many chose each.",
            together, fix={"label": "Make a tick for each answer", "op": "split_answers", "args": {"vars": [i["name"] for i in together]}}))
    single = [(q, g) for q, g in one_choice.spread(variables, {k: g for k, g in ticked_in.items() if k not in spoken_for}, n, lambda k: df.one(k))]
    if single:
        inside = {x for _, g in single for x in g}
        empty, constant, mostly, ticked_or_blank, rated = ([i for i in found if i["name"] not in inside] for found in (empty, constant, mostly, ticked_or_blank, rated))
        spoken_for |= inside
    single = [(q, g) for q, g in single if not one_choice.said_already(variables, g, lambda n: df.one(n))]
    if single:
        one = len(single) == 1
        two = {g[0]: one_choice.with_two(variables, g, lambda n: df.one(n)) for _, g in single}
        out.append(_finding(
            "one_choice", "fix", "One answer spread over several variables",
            f"{_n(len(single), 'question')} {'has' if one else 'have'} a variable for each answer, and {'hardly anybody' if any(two.values()) else 'nobody'} has more than one of them, as a paper form is often typed up or a file is made ready for a model. As one variable of words, {'it' if one else 'each'} can be counted in one table and used to compare groups. The variables as they are stay beside it.",
            [{"name": g[0], "note": f"{q.rstrip(' .:') or 'headings alone'}: {_n(len(g), 'answer')}, {_list([_show(a) for a in one_choice.told_apart([by_name[n] for n in g])[1][:4]])}{' and more' if len(g) > 4 else ''}{f", with {_n(two[g[0]], 'case')} that {'has' if two[g[0]] == 1 else 'have'} more than one missing" if two[g[0]] else ''}"} for q, g in single],
            fix={"label": "Put it together as one variable" if one else "Put each together as one variable", "op": "one_choice", "args": {"groups": [g for _, g in single]}}))
    boxes = [(q, g) for q, g in columns_of_ticks(variables, only, full) if g[0] not in spoken_for]
    if boxes:
        inside = {x for _, g in boxes for x in g}
        empty, constant, mostly = ([i for i in found if i["name"] not in inside] for found in (empty, constant, mostly))
        named = [(q, g) for q, g in boxes if clean_name(q, 200) not in ticked]
        if named:
            one = len(named) == 1
            out.append(_finding(
                "ticks_as_words", "fix", "Tick boxes that are blank when not chosen",
                f"{_n(len(named), 'question')} let people choose more than one answer, and {'has' if one else 'have'} a column for each answer that is blank where it was not chosen, as SurveyMonkey and Typeform write it. Nothing in it says who was asked and did not choose an answer, so its percentages would be out of the wrong number of people.",
                [{"name": g[0], "note": f"{q.rstrip(' .:')}: {_n(len(g), 'answer')}"} for q, g in named], fix={"label": "Make a tick for each answer", "op": "split_answers", "args": {"groups": [g for _, g in named]}}))
    apart = [(q, g) for q, g in columns_of_yes_and_no(variables, held) if g[0] not in spoken_for and clean_name(q, 200) not in ticked]
    if apart:
        one = len(apart) == 1
        out.append(_finding(
            "ticks_apart", "look", "One question spread over several variables",
            f"{_n(len(apart), 'question')} let people choose more than one answer, and {'has' if one else 'have'} a variable for each answer that says whether it was chosen. Kept together, {'it is' if one else 'they are'} offered as one question and counted in one table.",
            [{"name": g[0], "note": f"{q.rstrip(' .:')}: {_n(len(g), 'answer')}"} for q, g in apart], fix={"label": "Keep them together" if not one else "Keep it together", "op": "split_answers", "args": {"groups": [g for _, g in apart]}}))
    if blanks:
        blanks.sort(key=lambda i: -i["_cases"])
        out.append(_finding(
            "no_answer_text", "fix", "Placeholders for “no answer” counted as answers",
            f"{_n(len(blanks), 'text variable')} {'holds' if len(blanks) == 1 else 'hold'} a placeholder such as “NA” or “-” that is being read as an answer of its own."
            + (" “None” may be a real answer, as to “Which of these do you use?”: if it is, leave it." if any("none" in text_key(c).split() for f in blank_fix for c in f["codes"]) else ""),
            blanks, fix={"label": "Mark these as missing", "op": "missing_codes", "args": {"items": blank_fix}}))
    if as_text:
        odd = sorted({w.strip() for i in as_text for w in i["_at"]} - {""})
        why = f"because some cells hold {_list([_show(x) for x in odd])}" if 1 <= len(odd) <= 3 else "usually because a few cells hold a word or a stray character"
        out.append(_finding(
            "numbers_as_text", "fix", "Numbers stored as text",
            f"{_n(len(as_text), 'variable')} {'is' if len(as_text) == 1 else 'are'} stored as text though {'its' if len(as_text) == 1 else 'their'} values are numbers, {why}. Text cannot be averaged or used as a measure."
            + (f" Those that said {_list_or([_show(x) for x in much])} would be left out, and as they had many, an average would come out too low." if (much := sorted({w for i in as_text for w in i.pop('_much', [])})) else ""),
            as_text, fix={"label": "Read them as numbers" + ("" if all(i["note"] == ALL_NUMBERS or i["note"].startswith("with ") for i in as_text) else " (anything that is not a number becomes missing)"), "op": "as_numbers", "args": {"vars": [i["name"] for i in as_text]}}))
    if measured_in:
        units = amounts.in_one_unit({i["name"]: i["_unit"] for i in measured_in}, {i["name"]: i["_about"] for i in measured_in})
        measured_in = [{"name": i["name"], "note": f"such as {_show(i['_like'])}, read as {_with_unit(round(i['_read'] * units[i['name']][1], 2), units[i['name']][0])}{i['note']}"} for i in measured_in]
        one = len(measured_in) == 1
        out.append(_finding(
            "amounts_as_text", "fix", "Amounts typed with their units",
            f"{_n(len(measured_in), 'variable')} {'holds amounts' if one else 'hold amounts'} written the way a person says them, such as 1h 20m, 5 kg or £1.2k, and not as plain numbers. Text cannot be averaged or used as a measure. Read as numbers, {'its' if one else 'their'} values are all in one unit, and the label says which.",
            measured_in, fix={"label": "Read them as numbers, all in one unit", "op": "as_numbers", "args": {"vars": [i["name"] for i in measured_in]}}))
    if spans:
        one = len(spans) == 1
        out.append(_finding(
            "period_dates", "fix", "Periods from one date to another",
            f"{_n(len(spans), 'variable')} {'holds' if one else 'hold'} the first and last date of a period in one answer. As text the periods are in the order of the alphabet, and cannot be a series over time. The answers as typed are kept too.",
            spans, fix={"label": "Make each a date of its own", "op": "split_pair", "args": {"vars": [i["name"] for i in spans]}}))
    if paired:
        one = len(paired) == 1
        out.append(_finding(
            "two_readings", "fix", ("Several" if all(i.get("_three") for i in paired) else "Two") + " readings in one answer" if not with_ends else "A figure and its interval in one answer" if len(with_ends) == len(paired) else "Several readings in one answer",
            f"{_n(len(paired), 'variable')} {'holds' if one else 'hold'} {'a figure and the two it lies between' if with_ends and len(with_ends) == len(paired) else 'several numbers' if with_ends or any(i.get('_three') for i in paired) else 'two numbers'} in each answer. {'None of them' if with_ends or any(i.get('_three') for i in paired) else 'Neither'} can be averaged until each has a variable of its own. The answers as typed are kept too.",
            paired, fix={"label": "Give each reading its own variable", "op": "split_pair", "args": {"vars": [i["name"] for i in paired]}}))
    if worded:
        one = len(worded) == 1
        out.append(_finding(
            "number_and_word", "fix", "A number and a word in one answer",
            f"{_n(len(worded), 'variable')} {'holds' if one else 'hold'} two things in each answer, a number and a word. Together they cannot be averaged, and make far too many groups to compare. The answers as typed are kept too.",
            worded, fix={"label": "Give each its own variable", "op": "split_pair", "args": {"vars": [i["name"] for i in worded]}}))
    if limited:
        one = len(limited) == 1
        out.append(_finding(
            "past_limits", "fix", "Readings past what could be measured",
            f"{_n(len(limited), 'variable')} {'holds' if one else 'hold'} numbers beside answers such as “<0.5” or “>200”, which say only that the true value is lower or higher. Text cannot be averaged or used as a measure, and leaving those answers out would lose the lowest or the highest cases. "
            "Read as numbers, one below a limit is half of it, as laboratories do, and one above a limit is the limit. The median and tests by rank hold up well to that. An average is a little off, and more so the more of them there are.",
            limited, fix={"label": "Read them as numbers, limits too", "op": "as_numbers", "args": {"vars": [i["name"] for i in limited]}}))
    if open_top:
        one = len(open_top) == 1
        out.append(_finding(
            "or_more", "fix", "Counts that end in “or more”",
            f"{_n(len(open_top), 'variable')} {'holds' if one else 'hold'} numbers beside an answer such as “4+” or “5 or more”. Text cannot be averaged or used as a measure, and leaving that answer out would lose the highest cases. "
            "Read as numbers, “4+” is 4 and keeps its name in tables and charts. An average is a little low, as some of those had more.",
            open_top, fix={"label": "Read them as numbers, the highest too", "op": "as_numbers", "args": {"vars": [i["name"] for i in open_top]}}))
    if by_hand:
        one = len(by_hand) == 1
        out.append(_finding(
            "typed_by_hand", "fix", "Numbers typed the way people say them",
            f"{_n(len(by_hand), 'variable')} {'holds' if one else 'hold'} numbers beside answers such as “about 6”, “10-15” or “mid 30s”. Text cannot be averaged or used as a measure. "
            "Read as numbers, “about 6” is 6, a range is its middle, and “20+” is 20.",
            by_hand, fix={"label": "Read them all as numbers", "op": "as_numbers", "args": {"vars": [i["name"] for i in by_hand]}}))
    if untidy:
        out.append(_finding(
            "untidy_text", "fix", "The same answer spelt more than one way",
            f"{_n(len(untidy), 'variable')} {'has' if len(untidy) == 1 else 'have'} answers that differ only in how they were typed: capitals, spaces, a full stop or a hyphen, M for Male or Tues for Tuesday. Each spelling is counted as a separate group.",
            untidy, fix={"label": "Use one spelling for each answer", "op": "tidy_text", "args": {"vars": [i["name"] for i in untidy]}}))
    if a_slip:
        out.append(_finding(
            "slips", "look", "Answers that look like slips of the keyboard",
            f"{_n(len(a_slip), 'variable')} {'has' if len(a_slip) == 1 else 'have'} an answer or two that hardly anybody gave, one letter away from an answer that many did. As it is, each is a group of its own. If they are real answers, leave them.",
            a_slip, fix={"label": "Correct them", "op": "tidy_text", "args": {"vars": [i["name"] for i in a_slip], "slips": True}}))
    if shifts := amounts.each_shift({n: str(by_name[n].get("label") or n) for n in clocks}):
        if not any(amounts.hours_of(what) in by_name for *_, what in shifts):
            whats = [what for *_, what in shifts]
            out.append(_finding(
                "start_and_finish", "look", "A start and a finish for each of several times",
                f"{_list(whats)} each have a start and a finish. The hours between can be a variable for each{', with one that adds them up' if amounts.adds_up(whats) else ''}{' and takes off the break' if any(x < 0 for x in amounts.adds_up(whats).values()) else ''}. A finish earlier on the clock than the start is taken to be the next day.",
                [{"name": n, "note": "a time of day"} for a, b, _ in shifts for n in (a, b)], fix={"label": f"Work out the hours of all {len(shifts)}", "op": "time_between", "args": {"shifts": [[a, b] for a, b, _ in shifts]}}))
    elif (shift := _next_wait({n: f"{by_name[n].get('label') or ''} {n}" for n in clocks}, by_name, df)):
        start, end = shift
        out.append(_finding(
            "start_and_finish", "look", "A start and a finish time",
            f"{start} and {end} are times of day. The time from one to the other can be a variable of its own, in hours, or in minutes where most are under an hour. A finish earlier on the clock than the start is taken to be the next day, unless it is only a little early.",
            [{"name": n, "note": "a time of day"} for n in shift], fix={"label": f"Work out the time from {start} to {end}", "op": "time_between", "args": {"start": start, "end": end}}))
    for name, spell in short_of.items():                    # A, N and D by themselves could be anything; beside a question with SA and SD as well they are answers to the same scale
        if {text_key(x) for x in spell} < letters:
            rated.append({"name": name, "note": f"only {_list(sorted(spell))}, of the same answers"})
    # Positive and Negative by themselves are two kinds. Beside questions with the rest of their scale, Agree and Disagree are answers to it.
    rated = [r for r in rated if len(r.get("_words", "all")) > 2 or any(r["_words"] <= o.get("_words", set()) for o in rated if o is not r)]
    if rated:
        one = len(rated) == 1
        out.append(_finding(
            "ratings_as_words", "look", "Ratings held as words",
            f"The answers to {_n(len(rated), 'variable')} run from low to high, and are held as words and not as numbers. Tables show them in that order. Averages, scales and Question grid need numbers: numbering the answers from the lowest up keeps the words as their labels.",
            rated, fix={"label": f"Number {'its' if one else 'their'} answers, lowest first", "op": "autorecode", "args": {"vars": [i["name"] for i in rated], "replace": True}}))
    if empty:
        out.append(_finding(
            "empty_variables", "look", "Variables with nothing in them",
            f"{_n(len(empty), 'variable')} {'has' if len(empty) == 1 else 'have'} no values in any case.",
            empty, fix={"label": f"Delete {'it' if len(empty) == 1 else 'them'}", "op": "delete_variables", "args": {"vars": [i["name"] for i in empty]}}))
    if mostly:
        mostly.sort(key=lambda i: -i["_gap"])
        some = only_where(df.read, by_name, [i["name"] for i in mostly[:60]])
        for i in mostly:
            i["note"] += f": given only where {some[i['name']]}" if i["name"] in some else ""
        whole = f" {'It has' if len(mostly) == 1 else 'All of them have'}" if len(some) == len(mostly) else f" {_n(len(some), 'variable')} {'has' if len(some) == 1 else 'have'}"
        out.append(_finding(
            "mostly_missing", "look", "Variables that are mostly empty",
            f"{_n(len(mostly), 'variable')} {'is' if len(mostly) == 1 else 'are'} missing for more than half the cases. An analysis that uses one runs on the cases that have it, which may not be typical of the rest."
            + (f"{whole} an answer for the cases that another variable points to and for none of the others, as where a question is only put to some people. Nothing may be missing there, and what it shows is about those cases." if some else ""),
            mostly))
    if unlabelled:
        out.append(_finding(
            "unlabelled_values", "look", "Values that have no label",
            f"{_n(len(unlabelled), 'variable')} {'has' if len(unlabelled) == 1 else 'have'} labels for most of {'its' if len(unlabelled) == 1 else 'their'} values and a value with none: a typing slip, or a code the labels have not caught up with.",
            unlabelled))
    if yes_or_no:
        one = len(yes_or_no) == 1
        out.append(_finding(
            "yes_or_no_codes", "look", "Yes and no, held as 1 and 0",
            f"{_n(len(yes_or_no), 'variable')} {'asks something that is answered yes or no, and holds' if one else 'ask something that is answered yes or no, and hold'} 1 and 0. Tables and charts show the numbers until they are given names.",
            yes_or_no, fix={"label": "Call them Yes and No", "op": "variables", "args": {"vars": [i["name"] for i in yes_or_no], "values": {"0": "No", "1": "Yes"}, "measure": "nominal"}}))
    if unnamed:
        one = len(unnamed) == 1
        out.append(_finding(
            "codes_unnamed", "look", "Numbers that stand for something",
            f"{_list([i['name'] for i in unnamed]) if len(unnamed) <= 3 else _n(len(unnamed), 'variable')} {'looks like a code' if one else 'look like codes'}, and nothing here says what each number means. "
            "Until it does, tables and charts can only show the numbers, which nobody else will be able to read.",
            unnamed))
    if measured:
        one = len(measured) == 1
        out.append(_finding(
            "labelled_measures", "look", "Answers with labels, marked as numbers",
            f"Every value of {_n(len(measured), 'variable')} has a label, so {'it looks' if one else 'they look'} like {'a question' if one else 'questions'} with a few answers. {'It is' if one else 'They are'} marked as {'a number' if one else 'numbers'}, which can be averaged but cannot make the groups of a table or a comparison.",
            measured, fix={"label": f"Make {'it' if one else 'them'} groups of answers", "op": "measures", "args": {"measures": {i["name"]: i["_measure"] for i in measured}}}))
    for i in tall:                          # one at a time, as each is worked out from itself
        name, metres = i["name"], i.pop("_metres")
        out.append(_finding(
            "two_units", "fix", "Heights in metres and in centimetres",
            f"{name} has some heights in metres and some in centimetres, and nothing says which is which but their size. An average of the two is the height of nobody.",
            [i], fix={"label": f"Put them all in {'metres' if metres else 'centimetres'}", "op": "compute",
                      "args": {"target": name, "expr": f"{name} / 100" if metres else f"{name} * 100", "if": f"{name} > 100" if metres else f"{name} < 3"}}))
    if one_value:
        one_value.sort(key=lambda i: -i["_cases"])
        one = len(one_value) == 1
        out.append(_finding(
            "one_far_value", "look", "The same value again and again, far from the rest",
            f"{_n(len(one_value), 'measure')} {'has' if one else 'have'} one value that keeps coming back and is nowhere near the others. It is often what a sensor, a form or a database puts where it has no reading, and it moves every average. It may be real too, such as 0 hours for somebody who did not work.",
            one_value, fix={"label": "Mark it as missing" if one and len(one_value[0]["_codes"]) == 1 else "Mark them as missing", "op": "missing_codes", "args": {"items": [{"name": i["name"], "codes": i["_codes"]} for i in one_value]}}))
    if far:
        far.sort(key=lambda i: -i["_cases"])
        out.append(_finding(
            "far_out", "look", "Values far from the rest",
            f"{_n(len(far), 'measure')} {'has' if len(far) == 1 else 'have'} values a long way outside the range of most cases. They may be real, a slip of a decimal point, or a missing code. A few of them can move a mean or a regression a good deal.",
            far))
    if no_year:
        one, year = len(no_year) == 1, max(i.pop("_year") for i in no_year)
        by_day = " and fall on the right days of the week" if any("when the days were" in i["note"] for i in no_year) else ""
        out.append(_finding(
            "dates_no_year", "fix", "Dates with no year",
            f"{_n(len(no_year), 'variable')} {'holds' if one else 'hold'} the day and the month and says no year, as Excel shows a date typed without one. As text they are in no order. Tally takes them as the latest that are not still to come{by_day}. If they are of an earlier year, put the year in the file first.",
            no_year, fix={"label": "Read them as dates", "op": "as_dates", "args": {"vars": [i["name"] for i in no_year], "year": year}}))
    if any_way:
        one = len(any_way) == 1
        out.append(_finding(
            "years_typed", "fix", "Dates typed in different ways",
            f"{_n(len(any_way), 'variable')} {'says' if one else 'say'} when something was in whatever way came to mind, some with a day or a month and some with only the year. As text they are in no order. The year is what all of them say. The answers as typed are kept.",
            any_way, fix={"label": "Make a variable of the year in each", "op": "date_groups", "args": {"vars": [i["name"] for i in any_way], "by": "year"}}))
    if which_first:
        orders = list(which_first[0]["_orders"])                # those that can be read the same ways are asked about together
        same = [i for i in which_first if list(i["_orders"]) == orders]
        others = [i for i in which_first if list(i["_orders"]) != orders]
        shown, one = same[0], len(same) == 1
        out.append(_finding(
            "dates_two_ways", "fix", "Dates that can be read more than one way",
            f"{_n(len(same), 'variable')} {'holds' if one else 'hold'} dates in short, and nothing in the file says which part is the day, the month or the year. Tally does not guess. Choose the one that is right, and {'it' if one else 'they'} can be put in order, grouped by month or counted between." + (f" {_list([i['name'] for i in others[:3]])}{f' and {len(others) - 3} more' if len(others) > 3 else ''} can be read in other ways, and {'is' if len(others) == 1 else 'are'} asked about next." if others else ""),
            [{"name": i["name"], "note": i["note"]} for i in same],
            ways=[{"label": f"{_ORDER_SAID[first]}: {_day(shown['_orders'][first].iloc[0])}", "op": "as_dates", "args": {"vars": [i["name"] for i in same], "first": first}} for first in orders]))
    if part_dates:
        out.append(_finding(
            "dates_as_text", "fix", "Dates stored as text",
            f"{_n(len(part_dates), 'variable')} {'holds' if len(part_dates) == 1 else 'hold'} dates, and words where some of them would be. As text they cannot be put in order, grouped by month or counted between.",
            part_dates, fix={"label": "Read them as dates, and keep the words beside them", "op": "as_dates", "args": {"vars": [i["name"] for i in part_dates]}}))
    if either:
        out.append(_finding(
            "dates_either_way", "look", "Dates that could have day and month swapped",
            f"Nothing in {'this variable says' if len(either) == 1 else 'these variables says'} whether 03/04/2026 is 3 April or 4 March. Tally read the day first. If the first and last dates here are not when they should be, swap them.",
            either, fix={"label": "Swap day and month", "op": "swap_dates", "args": {"vars": [i["name"] for i in either]}}))
    if dates:
        out.append(_finding("odd_dates", "look", "Dates that look wrong", f"{_n(len(dates), 'date variable')} {'holds' if len(dates) == 1 else 'hold'} dates before 1900 or more than a year from now.", dates))
    if named := [i["name"] for i in whose if i["_alone"]]:
        one, left = len(named) == 1, sorted({i["note"] for i in whose if not i["_alone"]})
        written = [i for i in written if i["name"] not in named]
        out.append(_finding(
            "who_people_are", "note", "Details that say who people are",
            f"{_n(len(named), 'variable')} {'says' if one else 'say'} who somebody is, and {'goes' if one else 'go'} along with any copy or project you send. A code can stand in place of each answer, the same code for the same answer. "
            f"Join any other files to this one first, as they could not be matched by {'it' if one else 'them'} afterwards."
            + (f" {_list(left)[0].upper()}{_list(left)[1:]} can tell who somebody is too, beside other answers: make ages or areas from them, and then delete them." if left else ""),
            whose, fix={"label": "Put codes in their place", "op": "codes_for_people", "args": {"vars": named}}))
    if written:
        one = len(written) == 1
        out.append(_finding(
            "own_words", "note", "Answers in people’s own words",
            f"{_n(len(written), 'variable')} {'holds' if one else 'hold'} what people wrote, and almost every answer is different, so counting {'it' if one else 'them'} says little. Sort the answers into categories, and the categories can be counted, charted and compared.",
            written, fix={"label": "Sort the answers", "op": "sort_answers", "args": {"var": written[0]["name"]}}))
    alone = [i for i in ticked_or_blank if i["name"] not in {x for _, g in boxes for x in g}]
    for words in (True, False):
        these = [i for i in alone if i["_text"] is words]
        if these:
            one = len(these) == 1
            rules = [{"from": x, "to": "Yes" if words else 1} for x in (sorted({x for i in these for x in i["_as"]}) if words else [1])] + [{"from": "missing", "to": "No" if words else 0}]
            out.append(_finding(
                "ticked_or_blank", "look", "Ticked, or left empty",
                f"{_n(len(these), 'variable')} {'holds' if one else 'hold'} one answer and gaps. Where a gap means no, it has to say so before a share of all the cases can be worked out. Where it means that nobody knows, leave {'it' if one else 'them'}.",
                these, fix={"label": "Count the gaps as no", "op": "recode", "args": {"vars": [i["name"] for i in these], "rules": rules, **({} if words else {"value_labels": {"1": "Yes", "0": "No"}})}}))
    if constant:
        out.append(_finding(
            "constant", "note", "Variables that never vary",
            f"{_n(len(constant), 'variable')} {'has' if len(constant) == 1 else 'have'} the same value in every case, so {'it' if len(constant) == 1 else 'they'} cannot explain or compare anything.",
            constant))
    for f in out:
        for item in f["vars"]:
            if item.get("_at"):
                item["cases"] = _where(df.one(item["name"]), item["_at"])
            for k in [k for k in item if k.startswith("_")]:
                del item[k]
    return out


def _opening(meta: dict) -> list[dict]:
    """What Tally had to settle, or could not hold, when it read the file."""
    said = [str(n) for n in (meta.get("source") or {}).get("notes") or []]
    return [_finding("opening", "note", "What Tally did when it opened this file", " ".join(said))] if said else []


def _there_already(df: Columns, by_name, start: str, end: str) -> bool:
    """Whether a number in the file is the time from one to the other, under
    whatever name: Variance, beside when a bus was due and when it came."""
    at = [df.one(n).astype("string").str.extract(r"^\s*(\d{1,2}):(\d\d)").astype("float64") for n in (start, end)]
    gone = (at[1][0] - at[0][0]) * 60 + at[1][1] - at[0][1]
    for n, v in by_name.items():
        if v["type"] != "number" or v.get("measure") == "nominal":
            continue
        both = pd.DataFrame({"gone": gone, "held": df.one(n).astype("float64")}).dropna()
        if len(both) >= 5 and any(((both["gone"] - both["held"] * k).abs().mod(1440) <= 1).mean() >= 0.95 for k in (1, 60)) and both["held"].nunique() > 2:
            return True
    return False


def _next_wait(clocks: dict[str, str], by_name, df: Columns) -> tuple[str, str] | None:
    """The start and the finish that nothing has been worked out from yet:
    Arrived and Seen, and once that is done Arrived and Left."""
    while shift := amounts.start_and_finish(clocks):
        if not {f"{unit}_to_{shift[1]}"[:60] for unit in ("hours", "minutes")} & set(by_name) and not _there_already(df, by_name, *shift):
            return shift
        clocks = {n: said for n, said in clocks.items() if n != shift[1]}
    return None


def _measured_but_for(words: list[str], numbers: set[float], least: int = 10) -> bool:
    """Whether what is not a number among many different ones is one word or
    two, however often they are written: "abs" in a column of marks, "not
    detected" in one of readings. "10+" and "<5" hold a figure of their own,
    and a few numbers among words are codes, except where the heading asks how
    many (least): 0, 1, 3 and TBC under Days lost."""
    return len({text_key(w) for w in words}) <= 2 and len(numbers) >= least and not any(c.isdigit() for w in words for c in w)


def _counted(df: Columns, meta: dict, variables: list[dict]) -> list[dict]:
    found = counted.finding(df, variables, meta)
    if not found:
        return []
    return [_finding("counted_up", "look", found["title"], found["detail"], [{"name": n, "note": found["note"]} for n in found["names"]], fix=found["fix"])]


def _date_in_parts(df: Columns, variables: list[dict]) -> list[dict]:
    of = {v["name"]: str(v.get("label") or v["name"]) for v in variables}
    if both := dated.moment(variables, df.one):
        return [_finding("date_in_parts", "note", "A date and its time apart",
                         f"{of[both['date']]} says the day and {of[both['time']]} the time of day. Together they say when each case was, in order, which a trend or a length of time in hours is worked out from.",
                         [{"name": n, "note": f"the {part}"} for part, n in both.items()], fix={"label": "Put them together", "op": "one_date", "args": both})]
    found = dated.parts(variables, df.one)
    if not found:
        return []
    names = [of[n] for n in found.values()]
    if "quarter" in found:
        return [_finding("date_in_parts", "note", "A date in parts",
                         f"{names[0]} says the year and {names[1]} the quarter of it, so no variable says when each case was. Put together, they give the cases an order in time, for a trend or a chart.",
                         [{"name": n, "note": f"the {part}"} for part, n in found.items()], fix={"label": "Put them together", "op": "one_date", "args": found})]
    return [_finding("date_in_parts", "note", "A date in parts",
                     f"{' and '.join([', '.join(names[:-1]), names[-1]])} each hold a part of the date, so no variable says when each case was. Put together, they give the cases an order in time, for a trend or a chart.",
                     [{"name": n, "note": f"the {part}"} for part, n in found.items()], fix={"label": "Make one date of them", "op": "one_date", "args": found})]


def _worked_out(df: Columns, variables: list[dict]) -> list[dict]:
    """What the owner of the file would work out first, from columns that say a part each (worked_out.py)."""
    out = []
    if plates := worked_out.diluted_counts(df.read, variables):
        of = {v["name"]: str(v.get("label") or v["name"]) for v in variables}
        out.append(_finding("diluted_counts", "look", "Colonies on plates that were diluted differently",
                            f"{of[plates['count']]} is what was on each plate, and {of[plates['dilution']]} says how many times over each sample was diluted first. The plates cannot be averaged or compared until each count is multiplied up by its dilution"
                            + (" and divided by the volume on the plate" if plates.get("volume") else "") + ". Plates with fewer than 30 colonies or more than 300 are left out, as is usual, unless hardly any would be left.",
                            [{"name": plates[k], "note": note} for k, note in (("count", "the colonies"), ("dilution", "how diluted it was"), ("volume", "how much was plated")) if plates.get(k)],
                            fix={"label": "Work out the colonies per ml" if plates.get("volume") else "Multiply each count by its dilution", "op": "undilute", "args": plates}))
    if money := worked_out.money_in_and_out(df.read, variables):
        out.append(_finding("in_and_out", "note", "Money in and money out, each in its own column",
                            "Each row has one or the other. One variable with what came in above nought and what went out below it can be added up, to say how much was left each month.",
                            [{"name": money["in"], "note": "what came in"}, {"name": money["out"], "note": "what went out"}],
                            fix={"label": "Make one amount of them", "op": "compute", "args": {k: money[k] for k in ("target", "expr", "label")}}))
    return out


def _from_one_day_to_another(df: Columns, meta: dict, variables: list[dict]) -> list[dict]:
    """The day a case was opened and the day it was closed, and nothing that
    says how long it took. Only where one heading alone says that something
    began and one that it ended, and hardly any case ends before it begins."""
    from .chooser import _BEGAN, _ENDED, _PLANNED

    of = {v["name"]: str(v.get("label") or v["name"]) for v in variables}
    days = {v["name"]: re.sub(r"([a-z])([A-Z])", r"\1 \2", of[v["name"]].replace("_", " ")) for v in variables if v["type"] == "date"}
    first, last = ([n for n, said in days.items() if way.search(said) and not _PLANNED.search(said)] for way in (_BEGAN, _ENDED))
    if len(first) > 1 and len(last) == 1 and re.search(r"(?<![a-z])depart", days[last[0]], re.I):          # booked, and then a stay
        first = [n for n in first if re.search(r"(?<![a-z])arriv", days[n], re.I)]
    lasted = _LASTED
    if len(first) == 1 and not last and re.search(r"(?<![a-z])(booked|requested|referr(ed|al))(?![a-z])", days[first[0]], re.I):          # the wait for an appointment, whatever it says of how long that took
        last = [n for n, said in days.items() if n != first[0] and re.search(r"(?<![a-z])(appt|appointment|seen|visit|clinic|treated|treatment|assess(ed|ment))(?![a-z])", said, re.I)]
        lasted = re.compile(r"(?<![a-z])(wait(ed|ing)?|days)(?![a-z])", re.I)
    out = _how_late(df, of, days, last[0]) if len(last) == 1 else []
    if len(first) != 1 or len(last) != 1 or first == last or any(re.fullmatch(r"(days|hours|minutes|weeks|months|years)_(to|from|since)_.*", n, re.I) for n in of) or any(lasted.search(said) for n, said in of.items() if not n.startswith(("days_after_", "hours_after_", "minutes_after_"))):
        return out
    a, b = first[0], last[0]
    both = df.read([a, b])
    gap = (both[b] - both[a]).dropna()
    if len(gap) < 3 or (gap < pd.Timedelta(0)).mean() > 0.05 or gap.nunique() < 3:
        return out
    into, unit = _told_in(both[a], both[b], f"days_to_{b}"[:60])
    still = int((both[a].notna() & both[b].isna()).sum())
    if how := dated.days_of_time_off(of[a], of[b], both[a], both[b]):
        return out + [_finding("how_long_it_took", "note", "How many days off each was",
                         f"{of[a]} and {of[b]} are dates, and nothing in the file says how many days there were. " + ("Hardly any begins or ends at a weekend, so Tally counts the weekdays, the first and the last with them." if how == "weekdays" else "Tally counts every day, the first and the last with them.")
                         + " Days off can be added up for each group, or for each month."
                         + (f" {_n(still, 'case')} with no {of[b]} yet {'is' if still == 1 else 'are'} left out of it." if still else ""),
                         [{"name": n, "note": note} for n, note in ((a, "the first day"), (b, "the last day"))],
                         fix={"label": "Count the days off", "op": "time_between", "args": {"start": a, "end": b, "unit": "days", "days": how, "open": "leave", "into": "days_off" if "days_off" not in of else into}})]
    return out + [_finding("how_long_it_took", "note", "How long it was from one date to another",
                     f"{of[a]} and {of[b]} are dates, and nothing in the file says how long it was from one to the other. The {unit} between them can be averaged, and compared between groups."
                     + (f" {_n(still, 'case')} with no {of[b]} yet {'is' if still == 1 else 'are'} left out of it." if still else ""),
                     [{"name": n, "note": note} for n, note in ((a, f"up to {of[b]}"), (b, f"from {of[a]}"))],
                     fix={"label": f"Work out the {unit}", "op": "time_between", "args": {"start": a, "end": b, "unit": unit, "open": "leave", "into": into}})]


_SIGNS = {"<", "<=", "≤", ">", ">=", "≥", "=", "~", ""}


def _at_the_limit(df: Columns, variables: list[dict]) -> list[dict]:
    """"<" in a column of its own beside a reading, as water and soil
    laboratories save it: the figure is then the limit, and the true one is
    somewhere under it."""
    figures = [v for v in variables if v["type"] == "number"]
    names = {v["name"] for v in variables}
    for at, v in enumerate(variables):
        if v["type"] != "text" or not 1 <= (v.get("stats") or {}).get("distinct", 0) <= 5:
            continue
        held = df.one(v["name"])
        if not {str(x).strip() for x in held.dropna().unique()} <= _SIGNS:
            continue
        sign = held.fillna("").astype(str).str.strip()
        if not (below := sign.eq("<")).any() or below.mean() > 0.9:
            continue
        near = sorted((f for f in figures if (f.get("stats") or {}).get("valid")), key=lambda f: (abs(variables.index(f) - at), variables.index(f) < at))[:1]
        if not near or abs(variables.index(near[0]) - at) > 3:
            continue
        n = near[0]["name"]
        x, into = df.one(n), f"{n[:50]}_below_halved"
        if into in names or not (x[below] > 0).all() or x[below].median() > x[~below].median():
            continue
        what, cases = (near[0].get("label") or n), int(below.sum())
        return [_finding("at_the_limit", "look", "Readings below what could be measured",
                         f"“<” in {v.get("label") or v["name"]} says that the true {what} is somewhere below the figure beside it, for {_n(cases, 'case')}. Taken as they stand, those are all a little too high. "
                         "Half of the limit is what laboratories commonly use. The median and tests by rank hold up well to that. An average is a little off, and more so the more of them there are.",
                         [{"name": n, "note": f"{_n(cases, 'reading')} at the limit"}, {"name": v["name"], "note": "says which"}],
                         fix={"label": "Halve those", "op": "compute", "args": {"target": into, "expr": f'if(missing({v["name"]}), {n}, if({v["name"]} = "<", {n} / 2, {n}))', "label": f"{what}, half the limit where below it"[:200]}})]
    return []


def _how_late(df: Columns, of: dict[str, str], days: dict[str, str], came: str) -> list[dict]:
    """The day each was due, beside the day it came."""
    due = [n for n, said in days.items() if dated.against_a_target(said, days[came])]
    if len(due) != 1 or any(re.search(r"(?<![a-z])(late|overdue|delay(ed)?|on time|in time)(?![a-z])", said.replace("_", " "), re.I) or re.fullmatch(rf"(days|hours|minutes)_after_{re.escape(due[0])}|{re.escape(came)}_on_time", n) for n, said in of.items()):
        return []
    both = df.read([due[0], came]).dropna()
    if len(both) < 3 or not (both[came] > both[due[0]]).any() or (both[came] - both[due[0]]).nunique() < 3:
        return []
    into, unit = _told_in(both[due[0]], both[came], f"days_after_{due[0]}"[:60])
    return [_finding("how_late", "note", "How late each one was",
                     f"{of[due[0]]} is when each was due and {of[came]} is when it came, and nothing in the file says how late that was. The {unit} between them, below 0 for early, can be averaged and compared between groups. "
                     "Or Tally can make it a yes or a no: whether each came by the day it was due.",
                     [{"name": due[0], "note": "when it was due"}, {"name": came, "note": "when it came"}],
                     ways=[{"label": "Work out how late each was", "op": "time_between", "args": {"start": due[0], "end": came, "unit": unit, "open": "leave", "into": into}},
                           {"label": "On time, yes or no", "op": "on_time", "args": {"due": due[0], "came": came}}])]


_LASTED = re.compile(r"(?<![a-z])(duration|time taken|length of|how long|elapsed|days|hours|nights|turnaround|lead time|los|tenure)(?![a-z])", re.I)


def _told_in(first: pd.Series, last: pd.Series, into: str) -> tuple[str, str]:
    """What to call the time from one to the other, and whether it is told in minutes, hours or days."""
    gap = (pd.to_datetime(last) - pd.to_datetime(first)).dropna()
    timed = any((x.dropna() != x.dropna().dt.normalize()).any() for x in (first, last))
    unit = ("minutes" if gap.abs().median() < pd.Timedelta(hours=2) else "hours") if gap.abs().median() < pd.Timedelta(days=3) and timed else "days"
    return re.sub(r"^days_(?=to_|after_)", f"{unit}_", into), unit


def _studies(meta: dict, variables: list[dict]) -> list[dict]:
    """A row for each study, as a review sets them out, before the one figure of each that a meta-analysis takes is worked out."""
    if not 3 <= int(meta.get("rows") or 0) <= 2000:
        return []
    of = {v["name"]: str(v.get("label") or v["name"]) for v in variables}
    numbers = [v["name"] for v in variables if v["type"] == "number"]
    found = None if studies.ready(of, numbers) else studies.columns_of(of, numbers)
    if not found:
        return []
    gives = found["gives"]
    measure = studies.usual(gives, of.get(found.get("estimate"), ""))
    known = "" if measure == "same" else f", {'' if measure == 'z' else 'the '}{studies.mid(studies.called(measure, of.get(found.get('estimate'), '')))}"
    return [_finding("studies", "look", "Studies that can be put together",
                     f"Each case looks like a study, with {studies.GIVEN[gives]}. A meta-analysis pools one effect from each{known}, and needs its standard error too. Both can be worked out from these. "
                     + ("Study effects, under Change, has the other ways of saying it." if len(studies.TAKES[gives]) > 1 and gives != "interval" else ""),
                     [{"name": n, "note": studies.PARTS[k]} for k, n in found.items() if k != "gives"],
                     fix={"label": "Work out each study's effect", "op": "study_effects", "args": {**found, "measure": measure}})]


def _not_whole(df: Columns, meta: dict, variables: list[dict]) -> list[dict]:
    """Responses a survey's maker left while trying it, and those that stopped part way."""
    found, out = responses.not_whole(df, meta, variables), []
    if one := found.get("trial"):
        out.append(_finding("trial_answers", "fix", "Responses from trying the survey out",
                            f"{_n(one['cases'], 'response')} {'was' if one['cases'] == 1 else 'were'} left while the survey was being tried out or marked as spam, and {'is' if one['cases'] == 1 else 'are'} nobody's answers. Left out, {'it stays' if one['cases'] == 1 else 'they stay'} in the file and can be brought back with Select cases.",
                            [{"name": one["name"], "note": one["note"]}], cases=one["cases"], fix={"label": "Leave it out" if one["cases"] == 1 else "Leave them out", "op": "select", "args": {"expr": one["expr"]}}))
    if one := found.get("part"):
        out.append(_finding("part_way", "look", "Responses that were not finished",
                            f"{_n(one['cases'], 'response')} stopped part way through the survey. The answers given up to there are real, and later questions simply have fewer. Keep them for that, or leave them out if only whole responses are to count.",
                            [{"name": one["name"], "note": one["note"]}], cases=one["cases"], fix={"label": "Keep only the finished ones", "op": "select", "args": {"expr": one["expr"]}}))
    return out


_SAYS_WHAT = re.compile(r"(?:the )?(indicators?|measures?|metrics?|statistics?|series|variables?|parameters?|topic|analyte|test|pollutant|subject)(?: (?:name|title|label|description))?|name of (?:the )?(?:indicator|measure)", re.I)
_SAYS_UNIT = re.compile(r"units?(?: (?:name|label|of measure(?:ment)?|measure))?|uom", re.I)
_JUST_A_VALUE = re.compile(r"(?:(?:obs|observation|data|fact|indicator|reported|numeric) ?)?(?:value|val|figure|observation|result|reading)(?: ?numeric)?", re.I)


def _said_beside(df: Columns, variables: list[dict]) -> list[dict]:
    """A column headed Value, and Smoking prevalence in adults beside it on
    every row, as published tables are laid out: that is what to call it."""
    said = lambda v: " ".join((v.get("label") or v["name"]).replace("_", " ").split())
    values = [v for v in variables if v["type"] == "number" and not v.get("values") and _JUST_A_VALUE.fullmatch(said(v))]
    if len(values) != 1:
        return []

    def always(heading: re.Pattern) -> list[tuple[dict, str]]:
        same = [v for v in variables if v["type"] == "text" and (v.get("stats") or {}).get("distinct") == 1 and heading.fullmatch(said(v))]
        return [(v, " ".join(str(df.one(v["name"]).dropna().iloc[0]).split())) for v in same]
    # The longest says most: APS_SMOKE and Smoking prevalence in adults
    what = max(always(_SAYS_WHAT), key=lambda found: len(found[1]), default=None)
    if not what or not re.search(r"[^\W\d_]{3}", what[1]) or len(what[1]) > 200 or text_key(what[1]) == text_key(said(values[0])):
        return []
    unit = next((u for _, u in always(_SAYS_UNIT) if len(u) <= 40 and u.casefold() not in what[1].casefold()), None)
    call, name = f"{what[1]} ({unit})" if unit else what[1], values[0]["name"]
    return [_finding("said_beside", "look", "What the figures are is told in another column",
                     f"{said(values[0])} says nothing of what it holds, and {said(what[0])} says “{what[1]}” on every row. Given that as its label, every table and chart says what it shows.",
                     [{"name": name, "note": f"to be labelled “{call}”"}], fix={"label": "Use it as the label", "op": "variable", "args": {"name": name, "label": call}})]


def _for_everybody(df: Columns, meta: dict, variables: list[dict]) -> list[dict]:
    """Rows for Persons beside those for Male and Female, which count everybody twice."""
    if meta.get("filter") or not (found := published.everybody_too(df.read, variables)):
        return []
    of = {v["name"]: v.get("label") or v["name"] for v in variables}
    n, said = next(iter(found.items()))
    if published.of_countries(said):
        those = _list([_show(a) for a in published.widest(said)[:3]] + ([f"{len(said) - 3} more"] if len(said) > 3 else []))
        return [_finding("for_everybody", "look", "Groups of countries among the countries",
                         f"In {of[n]}, {those} {'is a group' if len(said) == 1 else 'are groups'} of the other countries. With {'it' if len(said) == 1 else 'them'} in, an average or a total counts the same countries more than once. Set aside, they stay in the file and can be brought back with Select cases.",
                         [{"name": k, "note": _list([_show(a) for a in published.widest(w)][:4])} for k, w in found.items()],
                         fix={"label": "Set those rows aside", "op": "select", "args": {"expr": published.only(found, False)}})]
    return [_finding("for_everybody", "look", "Rows that are for all the others together",
                     f"In {of[n]}, {_show(min(said))} is not one more group: its rows are for all of the others together, as in a published table. With them in, an average or a total counts everybody twice. Set aside, they stay in the file and can be brought back with Select cases.",
                     [{"name": k, "note": _list([_show(a) for a in sorted(w)][:4])} for k, w in found.items()],
                     fix={"label": "Set those rows aside", "op": "select", "args": {"expr": published.only(found, False)}})]


def _over_time(df: Columns, variables: list[dict]) -> list[dict]:
    from . import spans

    found = published.finding(df, variables) or spans.finding(df, variables)
    if not found:
        return []
    return [_finding("over_time", "look", found["title"], found["detail"], [{"name": n, "note": note} for n, note in found["each"].items()], fix=found["fix"])]


def _a_register(df: Columns, variables: list[dict]) -> list[dict] | None:
    """None where there is no register. Of one whose attendance has been
    worked out, only that it can be added up by the day as well."""
    from . import register

    found = register.finding(df.one, len(df), variables)
    if not found:
        return None
    word = found["word"]
    if found["done"]:
        return [_finding(
            "each_day", "note", f"How many came each {word}",
            f"How often each person came is worked out. The same marks can be added up the other way: a file with a row for each {word}, to see whether fewer came as time went on.",
            [{"name": n, "note": ""} for n in found["names"]], fix={"label": f"Make a row for each {word}", "op": "restructure", "args": {"to": "days"}})]
    return [_finding(
        "a_register", "look", "A register of who was there",
        f"{_n(len(found['names']), 'column')} hold a mark for each {word}, which is as many variables as there were {word}s. How often each person came is a number for each of them, to compare between groups or set beside anything else here. "
        f"{register.told(found, register.typed(df.one, found))}",
        [{"name": n, "note": ""} for n in found["names"]], fix={"label": "Work out how often each came", "op": "attendance", "args": {}})]


def _on_a_plate(df: Columns, variables: list[dict]) -> list[dict]:
    from . import plates

    found = plates.finding(df.read, len(df), variables)
    return [_finding(
        "on_a_plate", "fix", f"This is a plate of {found['wells']} wells, and not a row for each case", f"{plates.said(found)} {plates.WHAT_FOR}",
        [{"name": found["of"], "note": "the rows of the plate"}], fix={"label": "Make a row for each well", "op": "restructure", "args": {"to": "wells", "id": [found["of"]]}})] if found else []


def _in_pairs(df: Columns, variables: list[dict]) -> list[dict]:
    from . import pairs

    found = pairs.finding(df.read, len(df), variables)
    if not found:
        return []
    return [_finding(
        "in_pairs", "fix", "This is a table of correlations, and not of cases" if found["what"] == "Correlation" else "This is a table of distances, and not of cases", f"{pairs.said(found)} {pairs.WHAT_FOR}",
        [{"name": n, "note": "what it goes with" if found["what"] == "Correlation" else "how far it is"} for n in found["names"]],
        fix={"label": "Make a row for each pair", "op": "restructure", "args": {"to": "pairs", "id": [found["of"]]}})]


def _a_row_for_each_thing(df: Columns, variables: list[dict]) -> list[dict]:
    from . import facts

    found = facts.finding(df.read, len(df), variables)
    if not found:
        return []
    return [_finding(
        "a_row_each", "fix", "Each row is one thing about somebody, and not a case",
        f"{facts.said(found, {v['name']: v.get('label') or v['name'] for v in variables})} Tally can lay it out so in a new file, and leave this one as it is.",
        [{"name": found["of"], "note": _n(found["things"], "different thing")}, {"name": found["found"], "note": "what was found for each"}],
        fix={"label": "Make a variable for each", "op": "restructure", "args": {"to": "things"}})]


def _on_its_side(df: Columns, variables: list[dict]) -> list[dict]:
    from . import sideways

    found = sideways.finding(df, variables)
    if not found:
        return []
    return [_finding(
        "on_its_side", "fix", "This table lies on its side",
        f"Its rows are {', '.join(found['such'])}{' and so on' if len(df) > 3 else ''}, and its columns are the cases, so each column holds numbers and words together. Tally needs a case in each row and a variable in each column. "
        "Turn it round in a new file, and leave this one as it is.",
        [{"name": n, "note": "a case, not a variable"} for n in found["names"]],
        fix={"label": "Turn the table round", "op": "restructure", "args": {"to": "flip", "id": [found["of"]]}})]


def _numbered_groups(var: dict, col: pd.Series) -> bool:
    """Whether the numbers of a variable stand for groups, 1 and 2 for the
    arms of a trial, and are no amount. One tick of several, symptoms___1, is
    an answer of the day it was given and not of the person."""
    from .chooser import _WHO_THEY_ARE

    held = set(col.dropna().unique())
    return (var.get("measure") == "nominal" or bool(_WHO_THEY_ARE.search(var["name"]))) and not re.search(r"__\d+$", var["name"]) and (held == {0, 1} or 2 <= len(held) <= 9 and held == set(range(1, len(held) + 1)))


def _groups_in_columns(df: Columns, variables: list[dict]) -> list[dict]:
    from . import side_by_side

    found = side_by_side.finding(df.read, len(df), variables)
    return [_finding(
        "groups_in_columns", "look", "Each column looks like a group of its own", f"{side_by_side.said(found)} {side_by_side.WHAT_FOR} If each row is one person or thing measured more than once, leave it as it is.",
        [{"name": n, "note": _n(size, "reading")} for n, size in found["sizes"].items()],
        fix={"label": "Put the groups one under the other", "op": "restructure", "args": {"to": "groups", "vars": list(found["sizes"])}})] if found else []


def _named_once(df: Columns, variables: list[dict]) -> list[dict]:
    """Groups named on their first row only, and a button that fills the rest in."""
    from .layout import on_the_first_row, written_once
    from .transforms import missing_mask

    info = {v["name"]: v for v in variables}
    read = lambda n: (col := df.one(n)).mask(missing_mask(col, info[n]))
    names = written_once(read, list(info), len(df))
    # Only a variable with gaps can be on the first rows alone: of a wide file's full ones, a few are enough to look at.
    gaps = [n for n, v in info.items() if (v.get("stats") or {}).get("valid", 0) < len(df)]
    full = [n for n in info if n not in set(gaps)]
    worth = [n for n in info if n in {*list(info)[:3], *gaps, *full[:8]}]
    if not names and len(gaps) > 1 and (found := on_the_first_row(read, worth, len(df))):
        key, once = found
        fill = [n for n in once if info[n]["type"] != "number" or _numbered_groups(info[n], read(n))]
        amounts_ = [n for n in once if n not in fill]
        if fill:
            called = lambda some: _list([info[n].get("label") or n for n in some])
            return [_finding(
                "named_once", "fix", "Given on the first row of each only",
                f"The rows go together by {info[key].get('label') or key}, and only the first of each has {called(fill)}. As it is, the other rows are left out of anything that uses {'it' if len(fill) == 1 else 'them'}. "
                "Fill them in, and every row can be compared." + (f" {called(amounts_)} {'is' if len(amounts_) == 1 else 'are'} left on the first row, so that adding {'it' if len(amounts_) == 1 else 'them'} up counts each once." if amounts_ else ""),
                [{"name": n, "note": "on the first row only"} for n in fill],
                fix={"label": "Fill them in", "op": "fill_down", "args": {"vars": fill, "by": key}})]
    if not names:
        return []
    one = len(names) == 1
    gaps = {n: int(read(n).isna().sum()) for n in names}
    return [_finding(
        "named_once", "fix", "Groups named on their first row only",
        f"{_n(len(names), 'variable')} {'names a group' if one else 'name groups'} once and {'leaves' if one else 'leave'} the rows under it blank, as a table made to be read does. "
        "As it is, those rows belong to no group and are left out. If each blank means the same as above, fill them in.",
        [{"name": n, "note": f"{_n(gaps[n], 'blank')} under {len(df) - gaps[n]:,} names, such as {_show(str(read(n).iloc[0])[:40])}"} for n in names],
        fix={"label": "Fill each blank from above", "op": "fill_down", "args": {"vars": names}})]


def _sections(df: Columns, meta: dict, variables: list[dict]) -> list[dict]:
    """Rows that name a part of the table, and a button that makes them a variable."""
    from .layout import parts_above, section_rows
    from .transforms import missing_mask

    info = {v["name"]: v for v in variables}
    if not variables or variables[0]["type"] != "text" or len(variables) > 200:
        return []
    read = lambda n: (col := df.one(n)).mask(missing_mask(col, info[n]))
    at = section_rows(read, list(info), len(df))
    first = variables[0]["name"]
    if not at and (at := parts_above(read, list(info), len(df))):
        names = [str(x)[:40] for x in read(first).iloc[at[:3]]]
        return [_finding(
            "sections", "fix", "Totals among the cases",
            f"{_n(len(at), 'row')} each sum up the rows below, such as {_show(names[0])} and {_show(names[1])}, as a pivot table has them. They count as cases until they are taken out, so everything is counted twice. "
            "Give each row below a total its group in a variable of its own, and the groups can be compared.",
            [{"name": first, "note": f"{', '.join(names)}{' and so on' if len(at) > 3 else ''}"}],
            cases=len(at), fix={"label": "Make the groups a variable", "op": "section_names", "args": {"var": first}})]
    if not at:
        return []
    names = [str(x) for x in read(first).iloc[at[:3]]]
    return [_finding(
        "sections", "fix", "Headings among the cases",
        f"{_n(len(at), 'row')} hold{'s' if len(at) == 1 else ''} a name and nothing else, such as {_show(names[0][:40])} and {_show(names[1][:40])}, and {'names' if len(at) == 1 else 'name'} the rows below. "
        "They count as cases until they are taken out. Give each row below its heading in a variable of its own, and the parts can be compared.",
        [{"name": first, "note": f"{', '.join(x[:40] for x in names)}{' and so on' if len(at) > 3 else ''}"}],
        cases=len(at), fix={"label": "Make the headings a variable", "op": "section_names", "args": {"var": first}})]


def _headings_typed(df: Columns, variables: list[dict]) -> list[dict]:
    """Headings typed into the first row, and a button that makes them the names."""
    from .first_row import headings_typed

    names = headings_typed(df.one, variables, len(df))
    if not names:
        return []
    heads = {n: str(df.one(n).iloc[0]).strip() for n in names}
    return [_finding(
        "first_row_names", "fix", "Headings in the first row",
        f"The first case reads {_list([_show(h[:40]) for h in list(heads.values())[:4]])}{' and so on' if len(heads) > 4 else ''}, which look like the names of the variables. "
        "As a case they are counted among the answers, and any numbers under them are taken for words.",
        [{"name": n, "note": f"would be called {h[:40]}"} for n, h in heads.items()],
        cases=1, fix={"label": "Use the first row as the names", "op": "first_row_names", "args": {}})]


def _totals_typed(df: Columns, meta: dict, variables: list[dict]) -> list[dict]:
    """A total typed under the cases of a file started empty. From a file it is left out as it is opened."""
    from .layout import not_cases

    if (meta.get("source") or {}).get("kind") != "blank" or not 3 < len(df) <= 5000 or len(variables) > 200:
        return []
    columns = [[None if x is None or x != x else str(x) if v["type"] == "date" else x for x in df.one(v["name"])] for v in variables]
    at = not_cases([list(r) for r in zip(*columns)])[0]
    if not at:
        return []
    one = len(at) == 1
    return [_finding(
        "totals_typed", "fix", "A total among the cases" if one else "Totals among the cases",
        f"{_n(len(at), 'row')} only {'sums' if one else 'sum'} up the others. As {'a case it is' if one else 'cases they are'} counted with them, and every average and total is wrong. Tally adds up for you, so {'it' if one else 'they'} can go.",
        cases=len(at), at=at, fix={"label": "Take it out" if one else "Take them out", "op": "delete_cases", "args": {"rows": [int(i) for i in at]}})]


def _answer_key(df: Columns, variables: list[dict]) -> list[dict]:
    """The right answers to a quiz, kept as a row of it."""
    from . import quiz
    from .transforms import missing_mask

    info = {v["name"]: v for v in variables}
    read = lambda n: (col := df.one(n)).mask(missing_mask(col, info[n]))
    found = quiz.key_row(read, variables, len(df))
    asked = quiz.questions(read, variables, *found) if found else []
    if not asked:
        return []
    at, said = found
    return [_finding(
        "answer_key", "fix", "The answer key counts as a case",
        f"Row {at + 1:,} holds the right answers, not somebody's. Mark the {len(asked):,} questions by it, and Tally adds whether each was right and how many each case got right, and takes the key out.",
        [{"name": said, "note": f"row {at + 1:,} is {_show(str(read(said).iloc[at])[:40])}"}],
        cases=1, fix={"label": "Mark the answers", "op": "mark_answers", "args": {}})]


def check(meta: dict, df: pd.DataFrame | Columns) -> dict:
    """Every finding for a file, the heaviest first. df: the file's table,
    or a Columns that reads it a batch of variables at a time."""
    if not isinstance(df, Columns):
        df = Columns.of(df)
    variables = [v for v in meta["variables"] if v["name"] in df.columns]
    waiting = (meta.get("source") or {}).get("kind") == "blank" and all((v.get("stats") or {}).get("distinct") == 0 for v in variables)        # started empty, and nothing typed in it yet
    if not waiting and (typed := _headings_typed(df, variables)):            # nothing else can be told until the names are names
        return {"signature": signature(meta), "rules": RULES, "cases": int(len(df)), "variables": len(variables), "counts": {**dict.fromkeys(LEVELS, 0), "fix": 1}, "findings": typed}
    added = [] if waiting else _counted(df, meta, variables)
    register = None if waiting or added else _a_register(df, variables)
    kept = register or []
    timed = kept if register is not None else [] if waiting else _over_time(df, variables)         # a row for each mark of a register tells nobody anything
    if added and timed and not {v["name"] for f in timed for v in f["vars"]} <= {v["name"] for f in added for v in f["vars"]}:
        timed = []                          # sales in each region and month can be counts to table and a series to draw
    named = [] if waiting else _on_a_plate(df, variables) or _in_pairs(df, variables) or _a_row_for_each_thing(df, variables) or _on_its_side(df, variables) or _groups_in_columns(df, variables) or _named_once(df, variables)
    parts = [] if waiting or named else _sections(df, meta, variables) or _totals_typed(df, meta, variables)
    reckoned = [] if waiting else _worked_out(df, variables)
    apart = {v["name"] for f in reckoned if f["id"] == "diluted_counts" for v in f["vars"][:1]} | {v["name"] for f in added + named + kept for v in f["vars"]}            # what holds for a measure says nothing of a count, and a blank that means "as above" is no gap
    limits = [] if waiting else _at_the_limit(df, variables)
    apart |= {f["vars"][1]["name"] for f in limits}                 # blank where the reading is as it stands, and "<" where it is not
    findings = [] if waiting else _opening(meta) + limits + added + timed + _date_in_parts(df, variables) + ([] if waiting else _from_one_day_to_another(df, meta, variables)) + reckoned + ([] if waiting or added else _studies(meta, variables)) + ([] if waiting or added or timed else _for_everybody(df, meta, variables)) + ([] if waiting or added or timed else _said_beside(df, variables)) + ([] if waiting else _not_whole(df, meta, variables)) + named + (parts or _answer_key(df, variables)) + _cases(df, variables) + _weight(df, meta) + _variables(df, meta, [v for v in variables if v["name"] not in apart], meta.get("weight"))
    findings.sort(key=lambda f: LEVELS.index(f["level"]))
    counts = {level: sum(1 for f in findings if f["level"] == level) for level in LEVELS}
    return {"signature": signature(meta), "rules": RULES, "cases": int(len(df)), "variables": len(variables), "counts": counts, "findings": findings}
