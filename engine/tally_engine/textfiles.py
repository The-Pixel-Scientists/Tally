"""Typed tables: CSV, tab-separated text and a table pasted in.

Such a file says nothing of itself: not how its letters are written, what
stands between its values, which words mean "no answer" or which way round
its dates are. Each is settled here from the whole file rather than guessed
from its first line, because a wrong guess does not look like a fault: every
column one place along, or 3 April for 4 March, opens as neatly as the
truth. Where the file cannot settle it, the choice made is told in a
sentence ("notes"), which the page shows and the data check keeps.
"""

from __future__ import annotations

import codecs
import collections
import csv
import datetime as dt
import io
import itertools
import re
import warnings
from dataclasses import dataclass, field
from typing import Callable

import numpy as np
import pandas as pd

from . import layout, published

# A column that was numbers in one piece of a long file and words in another is dealt with by settle(); the
# warning would only write the column's heading to a log.
warnings.filterwarnings("ignore", category=pd.errors.DtypeWarning)

PEEK = 2000                     # rows looked at to tell codes with noughts in front from numbers
LOOK = 200                      # rows looked at to find what stands between the values
WHOLE = 2 ** 53                 # whole numbers past this are not all told apart as numbers


class ReadError(ValueError):
    """What is wrong with a file, in words for the person who chose it."""


# ---------------------------------------------------------------- words that mean "no answer"

# What programs write for an empty cell, never an answer in words.
NEVER = ["", "#N/A", "#N/A N/A", "#NA", "-1.#IND", "-1.#QNAN", "-NaN", "-nan", "1.#IND", "1.#QNAN", "<NA>", "NULL", "NaN", "nan", "null"]
# These mean it among numbers and dates. Among words, NA is what R writes for it but Namibia too, and
# "None" is an answer: none of these.
BLANKS = ["NA", "N/A", "n/a"]
NONE = ["None"]
DASHES = ["-", "--", "\u2013", "\u2014", ".", ".."]          # typed in a gap; an answer only beside other signs, such as +
TICKS = {"TRUE": 1.0, "True": 1.0, "true": 1.0, "FALSE": 0.0, "False": 0.0, "false": 0.0}
_TWO = re.compile(r"^[A-Z]{2}$")
_COUNTRY = re.compile(r"country|nation|\biso|iso2|(^|[^a-z])cc($|[^a-z])", re.I)


def short_codes(name: str, answers) -> bool:
    """Whether a column holds two-letter codes in capitals, as countries
    have, so that NA in it is Namibia."""
    answers = [str(a).strip() for a in answers]
    fit = sum(1 for a in answers if _TWO.match(a))
    return bool(answers) and fit >= 0.9 * len(answers) and (len(answers) >= 5 or bool(_COUNTRY.search(str(name))))


SCHOOL_AGE = re.compile(r"(?<![a-z])(reading|spelling|maths|comprehension|chronological|actual|real)[ _]age(?![a-z])", re.I)
_A_CODE = re.compile(r"(^|[^a-z])(codes?|fips|zip|postcodes?|ident(ifier)?)($|[^a-z])", re.I)


_A_DIAL = re.compile(r"(?<![a-z])(?:readings?|meter|odometer|mileage)(?![a-z])(?!.*(?<![a-z])(?:id|no|number|serial|ref|code)(?![a-z]))", re.I)


def _a_dial(said: pd.Series, heading) -> bool:
    """041620 and then 041903 under Reading: a meter's dial shows its noughts, and only ever goes up."""
    if not _A_DIAL.search(str(heading).replace("_", " ")) or len(said) < 3:
        return False
    steps = np.diff(said.astype("float64").to_numpy())
    return bool((steps >= 0).mean() >= 0.95 or (steps <= 0).mean() >= 0.95)


def padded(answers: pd.Series, heading="") -> bool:
    """Codes written to one length with noughts in front, such as the student
    number 001234 or the American postcode 02139: read as numbers they would
    lose the noughts. Not for one to three figures, where 07 is as likely an
    age, unless the heading says that it is a code: 01, 02 and 10 under Site code."""
    if len(answers) < 2 or not re.fullmatch(r"[0-9]{2,}" if _A_CODE.search(str(heading)) else r"[0-9]{4,}", str(answers.iloc[0]).strip()):         # most columns, told by one answer
        return False
    said = answers.astype(str).str.strip()
    return bool(said.str.startswith("0").any()) and bool(said.str.fullmatch(r"[0-9]+").all()) and said.str.len().nunique() == 1 and not _a_dial(said, heading) and not (len(said.iloc[0]) in (6, 8) and _A_DATE.search(str(heading).replace("_", " ")) and in_six_or_eight(said.astype("int64")) is not None) and (said.nunique() > 1 or len(said.iloc[0]) > 5 and bool(said.iloc[0].strip("0")))            # one gauge's own number, 01646500


_NUMBERED_PARTS = re.compile(r"(?<![a-z])(?:sections?|clauses?|versions?|rooms?|chapters?|paras?|paragraphs?|rules?|editions?|release|dewey|shelf ?mark|class ?mark|sic|nace|code|ref|refs|reference|outline|heading|step)(?![a-z])", re.I)


def no_figures(said: pd.Series, heading, first: bool = False) -> str:
    """What a column that reads as numbers holds in truth: samples called
    72E4 and 93E10, which are no millions; codes such as 01.12; and
    sections 3.1 to 3.10, whose last would be the first again. "" for
    figures. first: from the first few rows, which may have no 3.10 yet."""
    said = said[said.ne("")]
    if not len(said):
        return ""
    one = said.iloc[0]
    if one[:1] == "+" and said.str.fullmatch(r"\+[1-9]\d{8,14}").all():
        return "phone numbers"
    if re.fullmatch(r"\d+[eE]\d+", one) and said.str.fullmatch(r"\d+[eE]\d+").all() and said.nunique() > 1:
        return f"codes such as {next(iter(two))}, and not numbers with an exponent" if len(two := said[said.str.fullmatch(r"[1-9]\d+[eE]\d+")]) else ""
    if "." not in one and not said.str.contains(".", regex=False).any() or not said.str.fullmatch(r"\d{1,4}(?:\.\d+)?").all():
        return ""
    if (noughts := said[said.str.match(r"0\d+\.")]).size and said.str.len().nunique() == 1:
        return f"codes such as {noughts.iloc[0]}, which would lose the 0 in front"
    if _NUMBERED_PARTS.search(str(heading).replace("_", " ")) and not re.search(r"(?<![a-z])(?:price|cost|score|size|area|value)", str(heading), re.I):
        ends = said[said.str.fullmatch(r"\d+\.\d*0")]
        if first or len(ends) and said.str.replace(r"^\d+\.?", "", regex=True).str.len().nunique() > 1 and ends.str.fullmatch(r"\d+\.[1-9]0").any():
            return f"numbers of parts such as {ends.iloc[0]}, which is not {float(ends.iloc[0]):g}" if len(ends) else "numbers of parts"
    return ""


def typed_codes(answers: pd.Series) -> bool:
    """The text cells of a sheet, of nothing but figures and some with a
    nought in front of three more: a phone number or a student's. Excel takes the noughts off
    anything it holds as a number, so somebody meant these to stay."""
    if not len(answers) or not re.fullmatch(r"[0-9]+", str(answers.iloc[0]).strip()) or not all(isinstance(v, str) for v in answers):          # most columns, told by one answer
        return False
    said = answers.astype("str").str.strip()
    return bool(said.str.fullmatch(r"[0-9]+").all()) and bool((said.str.startswith("0") & (said.str.len() >= 4)).any()) and said.nunique() > 1


_BY_THE_CLOCK = re.compile(r"(?<![a-z])(?:times?|dep(?:art(?:s|ed|ures?)?)?|arr(?:iv(?:es?|ed|als?))?|sched(?:uled)?|start(?:s|ed)?|finish(?:ed)?|end(?:s|ed)?|on|off|in|out|seen|take[- ]?off|landed|hhmm)(?![a-z])", re.I)
_HOW_LONG_OR_MANY = re.compile(r"(?<![a-z])(?:taken|seconds?|secs?|ms|minutes?|mins?|hours?|hrs?|reaction|response|delays?|lag|elapsed|duration|air|total|lap|race|ref|id|no|number|code|years?|costs?|price|spent|per|times)(?![a-z])", re.I)


_IN_A_ZONE = re.compile(r"([01]?\d|2[0-3])[:.]?([0-5]\d)\s?(BST|GMT|UTC|CET|CEST|IST)", re.I)


def by_the_clock(name: str, s: pd.Series) -> pd.Series | None:
    """0835 and 1420 under Sched dep, as a timetable has them: 08:35 and
    14:20. With no nought in front, 835 may be how long a thing took or what it
    cost, so it needs twenty of them, with never more than 59 at the end."""
    different = s.dropna().unique()
    if len(different) and all(isinstance(v, str) for v in different[:20]) and all(_IN_A_ZONE.fullmatch(v.strip()) for v in different[:20]):                 # 0715 BST, whatever it is called
        at = {v: m for v in different if (m := _IN_A_ZONE.fullmatch(v.strip()))}
        return s.astype("object").map({v: f"{int(m[1]):02}:{m[2]}" for v, m in at.items()}) if len(at) == len(different) and len({m[3].upper() for m in at.values()}) == 1 else None
    if not _BY_THE_CLOCK.search(heading := name.replace("_", " ")) or _HOW_LONG_OR_MANY.search(heading):
        return None
    if len(different) < 3 or pd.api.types.is_bool_dtype(s.dtype):
        return None
    if numbers := pd.api.types.is_numeric_dtype(s.dtype):
        at = {v: int(v) for v in different if float(v).is_integer()}
    else:
        at = {v: int(v) for v in different[:20] if isinstance(v, str) and re.fullmatch(r"\d{3,4}", v.strip())}
        if len(at) == min(20, len(different)):
            at = {v: int(v) for v in different if isinstance(v, str) and re.fullmatch(r"\d{3,4}", v.strip())}
    if len(at) < len(different) or not all(0 <= t <= 2400 and t % 100 < 60 for t in at.values()):
        return None
    if numbers and (len(at) < 20 or max(at.values()) < 1300 or min(at.values()) >= 1200) or not numbers and not any(v.strip().startswith("0") for v in at):
        return None
    return s.astype("object").map({v: f"{t // 100:02}:{t % 100:02}" for v, t in at.items()})


def read_the_clock(df: pd.DataFrame) -> list[str]:
    """Every such column of a file written as times of day are. What to tell the person."""
    told = []
    for i in range(df.shape[1]):
        if (made := by_the_clock(str(df.columns[i]), was := df.iloc[:, i])) is not None:
            told.append((df.columns[i], f"{was.dropna().iloc[0]:g}" if pd.api.types.is_numeric_dtype(was.dtype) else str(was.dropna().iloc[0]).strip(), made.dropna().iloc[0]))
            df.isetitem(i, made)
    if not told:
        return []
    listed = [f"“{n}”" for n, *_ in told[:3]] + ([f"{len(told) - 3} more"] if len(told) > 3 else [])
    return [f"{' and '.join(filter(None, [', '.join(listed[:-1]), listed[-1]]))} hold{'s' if len(told) == 1 else ''} times of day written as figures, so {told[0][1]} was read as {told[0][2]}."]


def codes_note(names: list[str], example: str) -> str:
    listed = [f"“{n}”" for n in names[:3]] + ([f"{len(names) - 3} more"] if len(names) > 3 else [])
    said = " and ".join(filter(None, [", ".join(listed[:-1]), listed[-1]]))
    return f"{said} hold{'s' if len(names) == 1 else ''} codes that start with 0, such as {example}, so {'it was' if len(names) == 1 else 'they were'} kept as text and no 0 was lost."


# A question that None is an answer to, and a number: nobody, and not that nobody said.
HOW_MANY = re.compile(r"\bhow many\b|(^|[^a-z])(number|no\.?|count|total) of\b|(^|[^a-z])(children|kids|dependants|dependents|pets)($|[^a-z])", re.I)


# Things that are added up across the rows of a list: what a fund-raiser, a shop or a payroll keeps. A rate or a price is not, and
# neither is a person's pay or age, which is a fact about each.
_ADDS_UP = re.compile(r"(?m:^\W*pts\W*$)|(?m:^\W*(?:[a-z-]+ ){0,2}(?:harvested|picked|gathered|taken|collected|produced|recycled|composted|wasted|landfilled|donated|yield) \((?:kg|g|t|tonnes|tons|lbs?|l|litres|pints|gallons)\)\W*$)|(?m:^\W*(?:[a-z-]+ ){0,2}bills?(?: (?:amount|total))? \([£$€]\)\W*$)|(?m:^\W*(?:debits?|credits?|withdrawals?|deposits?|withdrawn|deposited)(?: amount)?(?: \([^()]*\))?\W*$)|\bmoney (in|out)\b|(?m:^\W*(?:(?:emails?|letters?|surveys?|forms?|questionnaires?|invitations?|total|number of|no\.? of) )*(?:sent|returned|opened|opens|clicked|unsubscribed|bounced|likes|shares|comments|retweets|reposts|views|plays|new followers)\W*$)|(?m:^\W*(?:(?:total|deal|contract|order|grant|award|opportunity|invoice|basket|sales?|stock|transaction|pipeline|bid|expected|annual|yearly|total annual|annual contract|total contract|estimated) )?value \([£$€]\)\W*$)|(?m:^\W*expected [\w ]+ \([£$€]\)\W*$)|\b(points (scored|won|earned|awarded)|amounts?|fines?|budget(ed)?|donat\w+|gifts?|pledged?|sales|sold|paid( (in|out))?|raised|spend|spent|spending|costs?|expenses?|expenditure|fees?|revenue|turnover|takings|overtime|quantity|qty|votes|visits|visitors|footfall|attendees|mileage|hours (worked|from|on|volunteered)|minutes (worked|volunteered)|(miles|km) (travelled|driven|claimed)|(travel|travelled|driven|claimed) \((miles|km)\)|volunteer(ing)? hours|(travel|expenses?|mileage) (claim(ed)?|paid)|(days|hours|shifts|fte) (lost|absent|off)|kwh|units used)\b|^\W*(?:(?:total|no|num|number|new|web|online)\.?(?: of)? )*(?:orders|bookings|conversions|downloads|installs|clicks|sign[- ]?ups|registrations|page ?views|impressions|enquiries|leads|sessions|calls|appointments|referrals|deliveries|parcels|meals|loans|vouchers|(?:(?:home|away|league|penalty) )?goals)(?: (?:made|taken|received|delivered|served|handled|answered|placed|given|given out|issued|scored))?\W*$|^\W*total\b.*[£$€]|^\W*(?:(?:amount|money|cash|total) )?(?:received|collected|banked|invoiced|billed|charged|owed|owing|outstanding|raised|earned|due)\W*\([£$€]\)\W*$|^\W*(?:[a-z-]+ )?(?:meals|lunches|breakfasts|dinners|suppers|teas|snacks|portions|servings|journeys|trips|parcels|loans)\W*$|^\W*(?:gross|net|sub-?total|shipping|postage|vat|tips?|claims?|claimed|refund(?:s|ed)?|reimbursed)(?: (?:amount|total|value))?(?: \([£$€]\))?\W*$|\b(?:invoice|order|contract|gift|claim|deal|grant|line|purchase|stock|asset) (?:value|total)\b", re.I | re.M)
_NOT_ADDED = re.compile(r"%|/|\b(?:time|days|hours|minutes|weeks|months) (?:from|to|until|between|since)\b|\b(rates?|price|unit (cost|value)|cost (each|price)|per|average|mean|median|each|hourly|scores?|balance|share|percent\w*|salary|pay|wages?|income|age|index|ratio)\b", re.I)
# Counts of things, by a heading that is no more than their name: Nights, Guests, Visits
_COUNTED = re.compile(r"\bhow many\b|\b(number|count) of\b|^\W*(?:no|num|nr)\.? of\b|^\s*#\s*of\b|^\W*((total|no|num|number|count)( of)? )?((?:home|away|own|league|penalty) goals|nights|guests|adults|children|kids|people|parcels|bags|boxes|vouchers|meals|loans|deliveries|orders|bookings|passengers|journeys|trips|attendees|(?:party|group|family|household) size|(?:people|persons|adults|children|pets|cars) (?:in|at) (?:the |your |this )?(?:home|household|house|family|party|property)|pax|covers|visits|sessions|lessons|appointments|goals|bedrooms|beds|baths|bathrooms|rooms|pupils|volunteers|tickets|seats|tables|items|units|cases|calls|qty|quantity|stock|days|hours)( (booked|attended|stayed|made|taken|used|sold|played|scored|needed|lost|absent|off|issued|given( out)?|in total|(on|in) (hand|stock|order)|left|ordered|delivered|returned|(this|last|per|a|each) \w+|(under|over|aged) [\w ]+|\([^()]*\)))?\W*$"
                      r"|^\W*(?:(?:grand|overall) )?totals?\W*$|^\W*(?:pts|points)(?: (?:scored|won|earned|awarded))?\W*$|^\W*(?:(?:total|raw|bird|animal|plant|egg|cell|colony|head|max|maximum|peak)[ -]?)?(?:counts?|abundance|individuals)\W*$|^\W*(?:number|no|count)\.? (?:seen|counted|observed|caught|found|spotted|trapped|ringed)\W*$"
                      r"|^\W*(?:(?:total|no|num|number|count)\.?(?: of)? )?(?:falls|incidents|accidents|errors|mistakes|complaints|(?:re)?admissions|deaths|births|injuries|crashes|collisions|defects|faults|breaches|episodes|seizures|relapses|attacks|fatalities|arrests|offences|sightings|absences|infections|near misses|referrals|siblings|offspring|"
                      r"leaves|flowers|fruits|seeds|pods|eggs|hatched|fledged|germinated|chicks|nests|pups|(?:clutch|litter|brood) size|wins|losses|draws|(?:qty |quantity |units |number )?(?:in stock|on hand)|(?:stock|reorder|re-order) (?:level|point|count|quantity|on hand|held)|(?:min|minimum|max|maximum|safety) stock|staff (?:planned|actual|present|on duty|on shift|rostered|needed))(?: (?:made|seen|laid|sown|planted|reported|recorded|logged|(?:in (?:the )?)?(?:this|last|past|previous)(?: \w+){1,2}))?\W*$"
                      r"|^\W*(?:(?:support|phone|home|hospital|gp|sales|site|store|clinic|doctor|late|missed|repeat|previous|total) ){1,2}(?:calls|visits|tickets|payments|appointments|orders|incidents|complaints|admissions|deliveries|returns)\W*$"
                      r"|^\W*(?:likes|shares|comments|retweets|reposts|views|plays|new followers|unsubscribed|bounced)\W*$"
                      r"|^\W*(?:[a-z]+ ){1,3}counts?\W*$", re.I | re.M)


def a_count(said: str) -> bool:
    """Whether a heading asks how many: a small count is a number, though
    it has few different answers. said: the name and the label, a line each.
    "People listen to me" is something to agree with, and no count."""
    said = said.replace("_", " ")
    return bool(_COUNTED.search(said)) and not re.search(r"\bbands?\b", said, re.I)


def amounts_to_add(said: str) -> bool:
    """Whether a heading plainly names amounts to add together: Donations, Hours worked, Cost."""
    said = said.replace("_", " ")
    said = re.sub(r", once for each [^()\n]*", "", said)          # an amount all the same (once_each.py)
    if re.fullmatch(r"\W*[\w ]+ less [\w ]+ \([£$€]\)\W*", said.splitlines()[-1] if said.splitlines() else ""):              # Income less costs (£), made_of.py
        return True
    return bool(_ADDS_UP.search(said)) and not _NOT_ADDED.search(said)


def in_quotes(names: list[str]) -> str:
    return f"{', '.join(f'“{n}”' for n in names[:3])}{' and more' if len(names) > 3 else ''}"


def is_nobody(name, numbers: pd.Series) -> bool:
    """Whether None beside these numbers is 0: under How many children?, where there is a 1 and no 0."""
    return bool(HOW_MANY.search(str(name).replace("_", " ")) and numbers.min() > 0 and (numbers == 1).any() and (numbers % 1 == 0).all())


def none_note(read: list) -> list[str]:
    """What is said of the words and dashes settle() came upon: a name for
    None read as 0, and a name with how many for dashes left as gaps."""
    names, dashed = [x for x in read if isinstance(x, str)], [x for x in read if not isinstance(x, str)]
    said = [f"The dashes in {in_quotes([n for n, _ in dashed])} ({sum(k for _, k in dashed):,} in all) were left as gaps, and no figure there is 0. If a dash means that there were none, turn the gaps into 0 under Change, "
            "Recode values, or every average comes out too high."] if dashed else []
    return said + ([f"“None” in {in_quotes(names)} was read as 0, as the question is how many."] if names else [])


def settle(name, s: pd.Series, typed: bool = False, noughts: list | None = None) -> pd.Series | None:
    """A column as pandas read it with only NEVER as empty, its other words
    for "no answer" settled by what the rest of it holds. None when the
    column must be read again as text: pandas reads a long file in pieces,
    and one it took for numbers in one piece and words in another holds both
    "4" and "4.0" for the same answer. typed: a sheet's column, whose cells
    each have a kind of their own, so none is read again. noughts: given the
    name of a column in which None was read as 0, or a name and how many for
    dashes among counts that may say none, for none_note to say so."""
    if not (pd.api.types.is_object_dtype(s.dtype) or pd.api.types.is_string_dtype(s.dtype)):
        return s
    have = s.dropna()
    if not len(have):
        return s
    text = pd.api.types.infer_dtype(have, skipna=True) == "string"
    if not text and have.map(lambda v: isinstance(v, (bool, np.bool_))).all():
        return s.astype("boolean")
    if text and not (have.isin([*BLANKS, *NONE, *DASHES]).any() or have.str.strip().eq("").any()):
        return s
    words = have if text else have[have.map(lambda v: isinstance(v, str))]
    empty = words.str.strip().eq("").to_numpy(dtype=bool)
    blank, none = words.isin(BLANKS).to_numpy(dtype=bool), words.isin(NONE).to_numpy(dtype=bool)
    dash = words.isin(DASHES).to_numpy(dtype=bool)
    apart = empty | blank | none | dash
    rest = have.drop(words.index[apart])
    if len(rest) and pd.to_numeric(rest.iloc[:20], errors="coerce").notna().all():           # words are known by a few of them
        numbers = pd.to_numeric(rest, errors="coerce")
        if numbers.notna().all() and not (text and (padded(rest) or typed and typed_codes(rest))):
            out = numbers.astype("float64").reindex(s.index)
            if noughts is not None and 2 <= (dashes := int(dash.sum())) and dashes >= 0.05 * len(words) and a_count(str(name)) and numbers.min() == 1 and (numbers % 1 == 0).all():
                noughts.append((str(name), dashes))
            if noughts is not None and none.any() and is_nobody(name, numbers):
                out[words.index[none]] = 0.0
                noughts.append(str(name))
            return out
    if text and len(rest) and set(rest.unique()) <= TICKS.keys():                 # beside NA, as R writes a gap, the same as beside a blank one
        return rest.map(TICKS).astype("boolean").reindex(s.index)
    if not text and not typed:
        return None
    gone = empty
    different = rest.unique()
    if not short_codes(name, different if text else [v for v in different if isinstance(v, str)]):
        gone = gone | blank
    if len(different) and all(DATE.match(str(v)) for v in different[:LOOK]):
        gone = gone | none | dash
    return s.mask(s.index.isin(words.index[gone]))


# ---------------------------------------------------------------- figures typed with a sign

_WHOLE = r"(?:0|[1-9]\d{0,2}(?:,\d{3})+|[1-9]\d*)"
_MONEY = re.compile(rf"(?P<out>\()?\s*(?P<less>[-+\u2212])?\s*(?P<sign>[£$€])\s*(?P<also>[-+\u2212])?\s*(?P<n>{_WHOLE}(?:\.\d+)?)\s*(?(out)\))")
_NOUGHT = re.compile(r"([£$€])\s*[-\u2013]")                  # how Excel's accounting format shows 0
_SHARE = re.compile(r"(?P<out>\()?(?P<less>[-+\u2212])?(?P<n>(?:0|[1-9]\d*)(?:\.\d+)?)\s*(?P<sign>%)(?(out)\))")
_THOUSANDS = re.compile(rf"(?P<out>\()?(?P<less>[-+\u2212])?(?P<n>{_WHOLE}(?:\.\d+)?)(?(out)\))")
# A comma that can only stand between thousands: two of them, or one beside a decimal point.
_SURE = re.compile(r",\d{3},\d{3}|,\d{3}\.\d")
_POINT = re.compile(r"[1-9]\d{0,2}\.\d{3}(?!\d)")


def _all_alike(s: pd.Series, first: str) -> tuple[pd.Series, str] | None:
    """A long column of plain amounts in pounds or dollars, or of
    percentages, read all at once: £1,341.03 and 24.5%, none below nought.
    None for any other, which is read an answer at a time."""
    import pyarrow as pa
    import pyarrow.compute as pc

    sign = next((x for x in "£$%" if x in first), None)
    if sign is None:
        return None
    said, whole = pa.array(s, type=pa.large_string(), from_pandas=True), r"(?:0|[1-9][0-9]{0,2}(?:,[0-9]{3})+|[1-9][0-9]*)(?:\.[0-9]+)?"
    if not pc.all(pc.match_substring_regex(said, rf"^\s*(?:0|[1-9][0-9]*)(?:\.[0-9]+)?\s*%\s*$" if sign == "%" else rf"^\s*[{sign}]\s*{whole}\s*$")).as_py():
        return None
    figures = pc.cast(pc.replace_substring_regex(said, r"[^0-9.]", ""), pa.float64())
    return pd.Series(figures.to_numpy(zero_copy_only=False), index=s.index, name=s.name), sign


_SWISS = re.compile(r"[-+\u2212]?(?:\d{1,3}(?:['\u2019]\d{3})*|\d+)(?:\.\d+)?")


def _with_apostrophes(s: pd.Series) -> tuple[pd.Series, str] | None:
    """6'822.66 beside 950.00, as the Swiss part their thousands, and
    1.250.000 beside 950.000 and 12, where the two points say what they are."""
    kinds = s.dropna().unique()
    if len(kinds) > 1 and all(isinstance(a, str) and re.fullmatch(r"\s*[-+\u2212]?[1-9]\d{0,2}(?:\.\d{3})*\s*|0", a) for a in kinds) and any(a.count(".") > 1 for a in kinds):
        return s.map({a: float(a.replace(".", "").replace("\u2212", "-")) for a in kinds}).astype("float64"), ""
    if len(kinds) < 2 or not all(isinstance(a, str) and _SWISS.fullmatch(a.strip()) for a in kinds) or not any("'" in a or "\u2019" in a for a in kinds):
        return None
    return s.map({a: float(re.sub("['\u2019]", "", a).replace("\u2212", "-")) for a in kinds}).astype("float64"), ""


_IN = {"GBP": "£", "EUR": "€", "USD": "$", "US$": "$"}
_CODED = re.compile(rf"(?P<out>\()?(?P<less>[-+\u2212])?\s*(?:(?P<sign>[A-Z]{{3}}|US\$|A\$|C\$|[₹¥])\s*(?P<also>[-+\u2212])?\s*)?[£$€]?(?P<n>{_WHOLE}(?:\.\d+)?)(?:\s*(?P<after>[A-Z]{{3}}))?(?(out)\))")
_CURRENCIES = frozenset("GBP EUR USD AUD CAD NZD CHF JPY CNY INR SEK NOK DKK PLN CZK HUF ZAR SGD HKD BRL MXN TRY AED SAR ILS KRW THB MYR IDR PHP NGN KES EGP PKR BDT LKR RON BGN ISK".split()) | {"US$", "A$", "C$", "₹", "¥"}


def a_currency(said: str) -> str | None:
    """£, GBP or kr as Tally writes it. None for what is no money."""
    if said.upper() in _CURRENCIES or said in _IN:
        return _IN.get(said.upper(), said.upper() if said.isalpha() else said)
    return said.rstrip(".") if re.fullmatch(_SIGNS, said) and not re.fullmatch(r"[A-Z]{3}", said) else None


def names_a_code(heading) -> bool:
    return bool(_A_CODE.search(str(heading)))


def currency_said(text: str) -> tuple[str, str] | None:
    """GBP 18.00 and 18.00 GBP as £18.00: the sign or the code of the
    currency, and the amount as the rest of Tally reads one. None where the
    capitals are of something else."""
    m = _CODED.fullmatch(text.strip())
    if m is None or bool(m["sign"]) == bool(m["after"]) or (code := m["sign"] or m["after"]) not in _CURRENCIES:
        return None
    below = "-" if m["out"] or (m["less"] or m["also"] or "+") != "+" else ""
    return _IN.get(code, code), f"{below}{m['n']}"


def _in_codes(have: pd.Series) -> dict | None:
    """A column of amounts all in one currency, told by its code."""
    if currency_said(str(have.iloc[0])) is None:
        return None
    read = {a: currency_said(a) if isinstance(a, str) else None for a in have.unique()}
    signs = {x and x[0] for x in read.values()}
    if len(signs) > 1 or None in signs or signs == {"€"} and any("," in a for a in read) and not any(_SURE.search(a) for a in read):
        return None
    return {a: float(n.replace(",", "")) for a, (_, n) in read.items()} | {"": signs.pop()}


A_SHORT_TABLE = 12          # rows: the visitors and sales of two versions of a page


def _figures(s: pd.Series, commas_part: bool = False) -> tuple[pd.Series, str] | None:
    """A column of words that are all figures typed one way (£1,341.03, +24%
    or 12,500, and (300) for 300 below nought), as numbers, with the sign they had. None for any other, and
    where a comma could be a decimal one, which the data check asks about.
    In a file whose own columns are parted by commas (commas_part), eight
    figures that all have three after the comma will do, or two in a short
    table: decimals would have some with fewer. That is a guess, and read_figures says so."""
    have = s.dropna()
    if len(have) < 2 or not isinstance(have.iloc[0], str):
        return None
    first = have.iloc[0].strip()
    if _NOUGHT.fullmatch(first):
        first = next((a.strip() for a in have.unique() if isinstance(a, str) and not _NOUGHT.fullmatch(a.strip())), first)
    way = next((w for w in (_MONEY, _SHARE, _THOUSANDS) if w.fullmatch(first)), None)          # most columns, told by one answer
    if way is None:
        if not re.match(r"[-+(\u2212]?\s*[A-Z₹¥]|.*[A-Z]{3}$", first) or (told := _in_codes(have)) is None:
            return None
        return s.map(told).astype("float64"), told[""]
    if len(have) > 5_000 and (quick := _all_alike(s, first)) is not None:
        return quick
    read, signs, sure = {}, set(), way is not _THOUSANDS
    for a in have.unique():
        if way is _MONEY and isinstance(a, str) and (m := _NOUGHT.fullmatch(a.strip())):
            signs.add(m[1])
            read[a] = 0.0
            continue
        m = way.fullmatch(a.strip()) if isinstance(a, str) else None
        if m is None:
            return None
        got = m.groupdict()
        signs.add(got.get("sign") or "")
        sure = sure or bool(_SURE.search(a))
        read[a] = float(got["n"].replace(",", "")) * (-1 if got.get("out") or (got["less"] or got.get("also") or "+") != "+" else 1)
    parted = [a for a in read if "," in a]
    # 12,400 or (1,650) beside 3,100 and 868 in a short table; 1,234 may be one and a bit, which the data check asks about where there are three or more
    sure = sure or commas_part and (len(parted) >= 8 or len(parted) >= 2 and len(have) <= A_SHORT_TABLE and (len(have) == 2 or any(re.search(r"\d\d,|\(", a) for a in parted)))
    whole = [v for a, v in read.items() if "," not in a]
    sure = sure or commas_part and bool(parted) and len(whole) >= 5 and max(whole) >= 100 and all(v.is_integer() for v in whole)          # 1,041 votes beside 477 and 812, none of them with a decimal
    if len(signs) > 1 or way is _THOUSANDS and not sure and not any("," not in a and v >= 1000 for a, v in read.items()):
        return None
    if "," not in "".join(read) and way is _THOUSANDS:
        return None
    if "€" in signs and any("," in a for a in read) and not any(_SURE.search(a) for a in read):          # €5,500 may be five and a half
        return None
    if "€" in signs and any(_POINT.search(a) for a in read) and not any(_SURE.search(a) or re.search(r"\.(?!\d{3}\b)", a) for a in read):          # and €5.500 is five thousand five hundred
        return None
    return s.map(read).astype("float64"), signs.pop()


def _unwrapped(s: pd.Series) -> pd.Series | None:
    """A column of ="0123", as many programs write what Excel is to leave as
    it is, or of '0' in quotation marks, without them. Numbers, if that is all they are."""
    said = s.dropna()
    if not len(said) or not isinstance(first := said.iloc[0], str) or first.strip()[:1] not in ("=", "'"):
        return None
    kinds = said.unique()
    out = {a: m[1] if m[1] is not None else m[2] for a in kinds if isinstance(a, str) and (m := re.fullmatch(r"""="([^"]*)"|'(-?\d+(?:\.\d+)?)'""", a.strip()))}
    return s.map(out).astype(s.dtype) if len(out) == len(kinds) else None


def _unmarked(s: pd.Series) -> pd.Series | None:
    """A column of '30-12-45, as banks write a sort code, without the mark."""
    said = s.dropna()
    if not len(said) or not isinstance(first := said.iloc[0], str) or first[:1] != "'":
        return None
    kinds = said.unique()
    if not all(isinstance(a, str) and len(a) > 1 and a[0] == "'" and a[1].isdigit() and "'" not in a[1:] and not re.fullmatch(r"'\d\d(?:s|\s?[-/\u2013]\s?\d\d)?", a) for a in kinds):          # the '90s, '98 and 'quoted' are words
        return None
    return s.map({a: a[1:] for a in kinds}).astype(s.dtype)


_CONTINENTAL = re.compile(r"(?P<less>[-+\u2212])?\s*(?P<a>[€%])?\s?(?P<n>(?:\d{1,3}(?:\.\d{3})+|\d+)(?:,\d+)?)\s*(?P<b>[€%])?")


def _with_decimal_commas(s: pd.Series) -> tuple[pd.Series, str] | None:
    """61,4 and 1.234,56 € in a file whose columns are parted by semicolons,
    as Excel writes one where the comma is the decimal point. None where
    every comma has three figures after it, as those may be thousands."""
    kinds = s.dropna().unique()
    if len(kinds) < 2 or not isinstance(kinds[0], str) or not _CONTINENTAL.fullmatch(kinds[0].strip()):
        return None
    read, signs, sure = {}, set(), False
    for a in kinds:
        if not isinstance(a, str) or (m := _CONTINENTAL.fullmatch(a.strip())) is None or m["a"] and m["b"]:
            return None
        signs.add(m["a"] or m["b"] or "")
        sure = sure or bool(re.search(r",(\d\d?|\d{4,})$", m["n"])) or "." in m["n"] and "," in m["n"]
        read[a] = float(m["n"].replace(".", "").replace(",", ".")) * (-1 if m["less"] not in (None, "+") else 1)
    return (s.map(read).astype("float64"), signs.pop()) if sure and len(signs) == 1 else None


# Signs and short words for money. Those in capitals (EUR, SEK) are in _CURRENCIES.
_SIGNS = r"Fr\.|(?:US|CA|AU|NZ|HK|[ACSR])\$|[£$€¥₹₦₪₩₺₱₫₽₴₵฿₡₲₸₾]|Kč|kr\.?|zł|Ft|лв\.?|lei|грн\.?|руб\.?|Rs\.?|[A-Z]{3}|R(?=\s?\d)"
_APART = " .,'\u2019\u00a0\u202f\u2009"                    # what may stand between thousands
_AN_AMOUNT = re.compile(rf"(?P<out>\()?\s*(?P<less>[-+\u2212\u2013])?\s*(?:(?P<a>{_SIGNS})\s*)?(?P<also>[-+\u2212\u2013])?\s*(?P<n>\d(?:[\d{_APART}]*\d)?)\s*(?P<b>{_SIGNS})?\s*(?(out)\))")
_IN_THREES = re.compile(rf"(\d{{1,3}}(?:([{_APART}])\d{{3}})(?:\2\d{{3}})*)(?:(?!\2)([.,])(\d+))?")
_IN_ONE = re.compile(r"(\d+)(?:([.,])(\d+))?")
_COMMA_FOR_THOUSANDS = frozenset("£ $ ¥ ₹ ₦ ₩ ₪ ฿ ₱ US$ CA$ AU$ NZ$ HK$ A$ C$ S$ Rs JPY CNY INR AUD CAD NZD SGD HKD KRW THB PHP NGN KES EGP PKR BDT LKR ILS MXN".split())
_ONLY_OF_MONEY = {"R", "Ft"}                               # R2 may be a room and 5 Ft a height


def _money_as_said(s: pd.Series, heading: str) -> tuple[pd.Series, str, tuple | None] | None:
    """2,944.57 €, 2.944,57 €, 1 234,50 kr and R$ 1.234,50: amounts in one
    currency, its sign on either side, however the thousands and decimals are
    parted. One amount that can be read only one way settles the rest (12,50
    has a decimal comma). None where nothing does, as 5.500 € may be five and
    a half or five thousand. Then the sign, and where a comma was the decimal
    point, an amount and what it is."""
    from .amounts import FOR_MONEY

    said = s.dropna()
    if len(said) < 2 or not isinstance(first := said.iloc[0], str) or not (m := _AN_AMOUNT.fullmatch(first.strip())) or bool(m["a"]) == bool(m["b"]):
        return None
    kinds, signs, parts, points = said.unique(), set(), {}, set()
    for a in kinds:
        if not isinstance(a, str) or (m := _AN_AMOUNT.fullmatch(a.strip())) is None or m["a"] and m["b"]:
            return None
        sign, n = m["a"] or m["b"] or "", m["n"]
        if not sign and n != "0":
            return None
        if sign:
            signs.add(_IN.get(sign, sign.rstrip(".")))
        got = _IN_THREES.fullmatch(n)
        if got and (got[3] or got[2] not in ".," or n.count(got[2]) > 1):
            points.add(got[3] or {",": ".", ".": ","}.get(got[2]))
        elif got:
            points.add(got[2] if n[0] == "0" else ("?", got[2]))                      # 0,500 is a half, and 5.500 may be either
        elif (got := _IN_ONE.fullmatch(n)) and (got[1] == str(int(got[1]))):
            points.add(got[2])
        else:
            return None
        parts[a] = (n, -1 if m["out"] or (m["less"] or m["also"] or "+") != "+" else 1)
    if len(signs) != 1 or len((sign := signs.pop())) == 3 and sign.isalpha() and sign.isupper() and sign not in _CURRENCIES or sign in _ONLY_OF_MONEY and not FOR_MONEY.search(heading.replace("_", " ")):
        return None
    either = {p[1] for p in points if isinstance(p, tuple)}
    points = {p for p in points if isinstance(p, str)}
    if len(points) > 1:
        return None
    if not points and either:                              # nothing settles it but the money: ₩2,945
        if either != {","} or sign not in _COMMA_FOR_THOUSANDS:
            return None
    point = points.pop() if points else "."
    read = {a: less * float(re.sub(rf"[^\d{point}]", "", n).replace(",", ".")) for a, (n, less) in parts.items()}
    such = next((a for a, (n, _) in parts.items() if point == "," and "," in n), None)
    return s.map(read).astype("float64"), sign, (such.strip(), read[such]) if such else None


_ALL_OF_THEM = re.compile(r"(grand |row |overall )?totals?( (owed|due|amount|balance|outstanding))?|sum|balance", re.I)


def _none_by_the_total(df: pd.DataFrame, dashed: list) -> tuple[str, list[str]] | None:
    """What a customer owes at 30, 60 and 90 days, a dash where that is
    nothing, and a total that says so. The dashes are made 0 where the
    figures in front of a total come to it, row for row, and only so. The
    total, and the columns that had them."""
    number = lambda n: pd.api.types.is_numeric_dtype(df[n].dtype) and not pd.api.types.is_bool_dtype(df[n].dtype)
    names = list(df.columns)
    if not dashed or len(set(names)) < len(names) or len(df) < 5:
        return None
    for at, total in enumerate(names):
        if not _ALL_OF_THEM.fullmatch(re.sub(r"[\s_]*[(\[].*$|[_]", " ", str(total)).strip()) or not number(total):
            continue
        parts = []
        for n in reversed(names[:at]):
            if not number(n):
                break
            parts.append(n)
            of = [p for p in parts if p in dashed]
            rows = df[of].isna().any(axis=1) & df[total].notna()
            if len(parts) < 2 or rows.sum() < 3 or df.loc[rows, [p for p in parts if p not in dashed]].isna().any(axis=None):
                continue
            if ((df[parts].sum(axis=1) - df[total]).abs()[df[total].notna()] <= 0.011 * len(parts)).mean() >= 0.98:
                df[of] = df[of].fillna(0.0)
                return str(total), [p for p in names if p in of]
    return None


def _with_sign(label: str, sign: str) -> str:
    label = " ".join(label.replace("_", " ").split())
    return label if sign in label else f"{label} ({sign})"


_SIGN_AFTER = re.compile(rf"(?P<sign>[£$€])?\s?(?P<n>{_WHOLE}(?:\.\d+)?)\s?(?P<end>[-\u2212]|cr\.?|dr\.?|o/?d\.?|overdrawn)?", re.I)


def _sign_after(s: pd.Series) -> tuple[pd.Series, str, str] | None:
    """13.00- as accounts packages write what is below nought, and 1,054.00 CR
    beside 45.20 DR as banks do: as numbers, with the currency sign and what
    to say. What is owed is below nought: DR, or where nothing is marked DR
    and some have no mark, as on a credit card, what is CR. OD is overdrawn."""
    said = s.dropna()
    if len(said) < 3 or not isinstance(first := said.iloc[0], str) or not _SIGN_AFTER.fullmatch(first.strip()) or len(kinds := said.unique()) < 3:
        return None
    found = {a: m for a in kinds if isinstance(a, str) and (m := _SIGN_AFTER.fullmatch(a.strip()))}
    end = lambda m: {"o/d": "dr", "od": "dr", "overdrawn": "dr"}.get(e := (m["end"] or "").lower().rstrip(".").replace("\u2212", "-"), e)
    ends = {end(m) for m in found.values()}
    signs = {m["sign"] for m in found.values() if m["sign"]}
    if len(found) < len(kinds) or not ends - {""} or "-" in ends and len(ends - {""}) > 1 or len(signs) > 1:
        return None
    if "dr" in ends and not signs and "cr" not in ends and not any("." in m["n"] or "," in m["n"] for m in found.values()):
        return None                             # 3dr and 5dr are cars, by their doors
    below = "-" if "-" in ends else "dr" if "dr" in ends else "cr" if "" in ends else ""
    whose = lambda m: end(m) == below and below
    read = {a: float(m["n"].replace(",", "")) * (-1 if whose(m) else 1) for a, m in found.items()}
    such = next((a for a, m in found.items() if whose(m) and read[a]), None)
    return s.map(read).astype("float64"), signs.pop() if signs else "", f"so {such.strip()} is {read[such]:,.10g}" if such else "with the CR left off"


def read_figures(df: pd.DataFrame, known: dict[str, dict], sep: str = "") -> list[str]:
    """Every such column of a file made numbers, its sign kept in its label.
    sep: what parts the columns of a text file. What to tell the person."""
    told: dict[str, list[str]] = {}
    guessed, marked, wrapped = [], [], False
    noted, gaps, beside, continental, after, signs = [], collections.Counter(), [], [], [], {}
    from . import published

    years = published.school_years(df, known)
    dashed = {n for n in df.columns if (known.get(n) or {}).pop("dashes", False)}
    for i, name in enumerate(df.columns):
        if not (pd.api.types.is_object_dtype(df.dtypes.iloc[i]) or pd.api.types.is_string_dtype(df.dtypes.iloc[i])):
            continue
        if (bare := _unwrapped(df.iloc[:, i])) is not None:
            wrapped = True
        if bare is not None or (bare := _unmarked(df.iloc[:, i])) is not None:
            df.isetitem(i, bare)
            marked.append(f"“{name}”")
        if found := _with_decimal_commas(df.iloc[:, i]) if sep == ";" else None:
            continental.append((f"“{name}”", next(a.strip() for a in df.iloc[:, i].dropna() if "," in a), next(x for a, x in zip(df.iloc[:, i].dropna(), found[0].dropna()) if "," in a)))
        else:
            found = _figures(df.iloc[:, i], sep == ",") or _with_apostrophes(df.iloc[:, i])
        if found is None and (money := _money_as_said(df.iloc[:, i], str((known.get(name) or {}).get("label") or name))) is not None:
            found = money[:2]
            if money[2]:
                continental.append((f"“{name}”", *money[2]))
        if found is None and (signed := _sign_after(df.iloc[:, i])) is not None:
            after.append((f"“{name}”", signed[2]))
            df.isetitem(i, signed[0])
            if signed[1]:
                about = known.setdefault(name, {})
                about["label"] = _with_sign(str(about.get("label") or name), signed[1])
            continue
        if found is None:
            if (read := published.marked(df.iloc[:, i], str((known.get(name) or {}).get("label") or name))) is not None:
                df.isetitem(i, read[0])
                if set(read[1]) & set(DASHES[:4]) and not read[2] and len(read[1]) == 1:
                    dashed.add(name)
                    signs[name] = read[1]
                else:
                    noted.append(f"{name}")
                    gaps.update(read[1])
                    beside += read[2]
            continue
        numbers, sign = found
        if not sign and any("," in str(a) for a in df.iloc[:, i].dropna().unique()) and not (continental and continental[-1][0] == f"“{name}”") and not any(_SURE.search(a) for a in df.iloc[:, i].dropna().unique()):
            guessed.append((name, next(a.strip() for a in df.iloc[:, i].dropna() if "," in a)))
        if _tenths(numbers) and _in_pence(df.iloc[:, i], numbers):
            known.setdefault(name, {})["decimals"] = 2
        df.isetitem(i, numbers)
        if sign:
            about = known.setdefault(name, {})
            about["label"] = _with_sign(str(about.get("label") or name), sign)
            told.setdefault(sign, []).append(f"“{name}”")
    for i, name in enumerate(df.columns):               # £17.88 and £28.60, and nothing in the other rows
        if len(df) > 2 and (pd.api.types.is_object_dtype(df.dtypes.iloc[i]) or pd.api.types.is_string_dtype(df.dtypes.iloc[i])):
            have = df.iloc[:, i].dropna()
            if 0 < len(have) < 3 and all(isinstance(a, str) and re.fullmatch(r"([£$])\s?\d{1,3}(,?\d{3})*(\.\d\d)?", a.strip()) for a in have) and len(sign := {a.strip()[0] for a in have}) == 1:
                df.isetitem(i, df.iloc[:, i].map(lambda a: float(re.sub(r"[£$,\s]", "", a)) if isinstance(a, str) else np.nan).astype("float64"))
                about = known.setdefault(name, {})
                about["label"] = _with_sign(str(about.get("label") or name), next(iter(sign)))
                about.setdefault("measure", "scale")
                told.setdefault(next(iter(sign)), []).append(f"“{name}”")
    for i, name in enumerate(df.columns):               # 41% and 44%, too few to be told by themselves, in a table of percentages
        if "%" in told and (pd.api.types.is_object_dtype(df.dtypes.iloc[i]) or pd.api.types.is_string_dtype(df.dtypes.iloc[i])):
            have = df.iloc[:, i].dropna()
            if 0 < len(have) < 3 and all(isinstance(a, str) and re.fullmatch(r"\d+(\.\d+)?\s*%", a.strip()) for a in have):
                df.isetitem(i, df.iloc[:, i].map(lambda a: float(a.strip().rstrip("% ")) if isinstance(a, str) else np.nan).astype("float64"))
                about = known.setdefault(name, {})
                about["label"] = _with_sign(str(about.get("label") or name), "%")
                told["%"].append(f"“{name}”")
    if len(told.get("%", ())) > 2:                      # one with a few different ones is no group for that
        for name in df.columns:
            if f"“{name}”" in told["%"]:
                known[name].setdefault("measure", "scale")
    none = _none_by_the_total(df, [n for n in df.columns if n in dashed])
    for name in (n for n in df.columns if n in signs and not (none and n in none[1])):
        noted.append(f"{name}")
        gaps.update(signs[name])
    some = lambda names: ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "")
    out = [f"{some(names)} {'was' if len(names) == 1 else 'were'} read as numbers, with the {sign} kept in the label." for sign, names in told.items()]
    if after:
        out.append(f"The marks after the figures in {some([name for name, _ in after])} were read as what is owed or taken away, {after[0][1]}.")
    if none:
        out.append(f"The dashes in {some([f'“{n}”' for n in none[1]])} were read as 0, as only then do the figures of each row add up to “{none[0]}”.")
    if noted:
        out.append(published.marks_note(noted, gaps, beside))
    if continental:
        names, such, is_ = [c[0] for c in continental], *continental[0][1:]
        out.append(f"The comma in {some(names)} was read as the decimal point, so {such} is {is_:,.10g}.{' Files parted by semicolons are written that way.' if sep == ';' else ''}")
    if marked:
        out.append(f"The marks in front of the values of {some(marked)}, which Excel uses to say that a cell holds text, were taken off." if wrapped else f"The apostrophe in front of every value of {some(marked)}, which Excel uses to say that a cell holds text, was taken off.")
    if guessed:
        such = guessed[0][1]
        out.append(f"The commas in {some([f'“{n}”' for n, _ in guessed])} were taken to stand between thousands, so {such} is {float(such.replace(',', '')):.0f}. Where they stand before decimals, divide by 1,000 with Compute.")
    return out + years


# ---------------------------------------------------------------- the shape of a text file

def encoding(path: str) -> tuple[str, bool]:
    """How the file's letters are written, and whether that is only a
    guess. The whole file is tried, a piece at a time rather than held."""
    with open(path, "rb") as f:
        start = f.read(4096)
    if start.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return "utf-16", False
    if b"\0" in start and len(start) > 3:                    # two bytes to a letter, and no mark to say so
        even, odd = start[0::2].count(0), start[1::2].count(0)
        if max(even, odd) > len(start) / 8 and min(even, odd) < max(even, odd) / 8:
            return ("utf-16-le" if odd > even else "utf-16-be"), False
    for enc in ("utf-8-sig", "cp1252"):
        decoder = codecs.getincrementaldecoder(enc)()
        try:
            with open(path, "rb") as f:
                while chunk := f.read(1 << 20):
                    decoder.decode(chunk)
                decoder.decode(b"", final=True)
            return enc, False
        except UnicodeDecodeError:
            continue
    # A byte Windows gives no letter to: most often é, è or ç as Excel on a Mac writes them.
    return "mac_roman", True


def _rows(stream, sep: str, skip: int, most: int = LOOK) -> list[list[str]]:
    """The first rows, split at sep; empty ones left out, as pandas does."""
    out = []
    try:
        for row in csv.reader(itertools.islice(stream, skip, None), delimiter=sep):
            if row and row != [""]:
                out.append(row)
                if len(out) == most:
                    break
    except csv.Error:                    # one value longer than a cell may be: a quotation mark never closed
        pass
    return out


def _is_word(cell) -> bool:
    return isinstance(cell, str) and bool(cell.strip()) and not DATE.match(cell) and pd.isna(pd.to_numeric(cell.strip(), errors="coerce"))


TITLE_ROWS = 20                         # how far down the headings can be


def _as_heading(cell) -> str:
    """A cell as the heading it would be: 2024 of a sheet's 2024.0."""
    return str(int(cell)) if isinstance(cell, float) and cell.is_integer() else _said(cell)


def _years_running(row: list) -> list:
    """The headings that are years one after another, in a row with a word or
    more too, or that count up from 1 as those of a plate or a grid do."""
    count = [c for c in row if re.fullmatch(r"\d{1,3}", _as_heading(c))]
    if len(count) >= 3 and len(row) - 2 <= len(count) < len(row) and [int(_as_heading(c)) for c in count] == list(range(1, len(count) + 1)):
        return count
    said = [c for c in row if not isinstance(c, bool) and published.A_YEAR.fullmatch(_as_heading(c))]
    first = [int(_as_heading(c)[:4]) for c in said]
    return said if len(said) > 1 and any(_is_word(c) for c in row) and len({b - a for a, b in zip(first, first[1:])}) == 1 and first[0] != first[1] else []


def headings_at(rows: list[list]) -> int:
    """Which row holds the headings: the first, unless it is a title. A
    table made to be read has its name, its source or a note above it, in a
    cell or two. The headings are then the first row with something in every
    column that has answers: words, no two alike unless a row of headings
    over them tells them apart, above a column that holds numbers or dates. Without such a column nothing tells headings from
    answers, and the first row stands."""
    full = [sum(not (c is None or c != c or str(c).strip() == "") for c in r) for r in rows]
    if _when_it_was_made(rows, full):
        return 1
    for i, r in enumerate(rows[:TITLE_ROWS + 1]):
        below = sorted(n for n in full[i + 1:] if n)
        if i and len(r) > 3 and not _said(r[0]) and full[i] == len(r) - 1 and _years_running(r):          # nothing over the names of the rows
            r = ["Row", *r[1:]]
        width = len(r) if r is not rows[i] else full[i]
        # as wide as most of what is under it: a row or two may have a value too many, which is for reading the file to refuse
        if width >= 2 and below and width >= below[len(below) // 2]:
            if full[0] > width / 2:
                return 0
            years = _years_running(r)                       # a column for each year has a figure for its heading
            heads = [c for c in r if _is_word(c) or c in years]
            at = i + 1 + (_said(rows[i + 1][0] if rows[i + 1] else None).casefold() in ("", "unit", "units"))         # past (kg) and (cm), if they are given
            under = [[(row[j] if j < len(row) else None) for row in rows[at:at + 3]] for j in range(len(r)) if _is_word(r[j]) or r[j] in years]
            apart = any(have and not any(_is_word(c) and layout.number(c) is None for c in have) for col in under for have in [[c for c in col if not (c is None or c != c or str(c).strip() == "")]])
            alike = 2 * len({_as_heading(h).casefold() for h in heads}) <= width          # conf beside each of several measures is only repeated
            return i if len(heads) == width and apart and (not alike or i > 1 and two_rows(rows[i - 1:])) else _under_a_title(rows, full)
    return _under_a_title(rows, full)


def _when_it_was_made(rows: list[list], full: list[int]) -> bool:
    """Whether the first row tells of the file and the second has the
    headings: Glucose Data, Generated on, 14-03-2026 09:12 UTC, and under it
    ten words, as a meter's own program writes. No heading is a date with a
    word over the answers right under it, and a wider row of words below."""
    if len(rows) < 4 or not 2 < full[0] < full[1] or full[1] < max(full):
        return False
    top, heads = [_said(c) for c in rows[0]], [_said(c) for c in rows[1] if _said(c)]
    return (all(top[:full[0]]) and any(map(_a_date, top[:full[0]])) and all(map(_is_word, heads)) and not any(map(_a_date, heads))
            and len({h.casefold() for h in heads}) == len(heads)
            and any(_number(c) is not None or _a_date(c) for r in rows[2:5] for c in r))


def _under_a_title(rows: list[list], full: list[int]) -> int:
    """The second of two rows of headings under a title: Team, 2024 and 2025,
    and under the years n, Agree and Disagree. Neither has something in every
    column. 0 where there are none."""
    for i in range(1, min(TITLE_ROWS, len(rows) - 3)):
        if max(full[:i]) <= 2 <= full[i] and _same_under_each(*([_said(c) for c in r] + [""] * (max(map(len, rows)) - len(r)) for r in rows[i:i + 2]), rows[i + 2:]):
            return i + 1
        if full[i] < 3:
            continue
        under = rows[i + 1]
        numbers = sum(all(_number(r[j]) is not None or layout.number(r[j]) is not None for r in rows[i + 2:i + 5] if j < len(r) and _said(r[j])) and any(j < len(r) and _said(r[j]) for r in rows[i + 2:i + 5]) for j in range(len(under)))
        return i + 1 if max(full[:i]) <= 2 and 2 * numbers > len(under) and not any(_number(c) is not None for c in under) and two_rows(rows[i:]) else 0
    return 0


def _said(cell) -> str:
    return "" if cell is None or cell != cell else str(cell).strip()


def _number(cell) -> float | None:
    if isinstance(cell, bool) or not _said(cell):
        return None
    try:
        return float(cell)
    except (TypeError, ValueError):
        return None


def _a_date(cell) -> bool:
    return hasattr(cell, "year") or isinstance(cell, str) and bool(DATE.match(cell))


NO_HEADINGS = "This file has no headings: its first row holds answers, like the rows under it, and is counted as a case. Give each variable a name to tell them apart."


def no_headings(rows: list[list]) -> bool:
    """Whether the first row is a case like the others. It is when a date
    stands over dates, or numbers over numbers of the same size. Numbers can
    be headings too: years, or the weeks and questions 1, 2, 3, which run in
    order. When in doubt the first row is the headings, as people expect."""
    if len(rows) < 4 or not _said(rows[0][0]) or any(len(r) > len(rows[0]) for r in rows):
        return False
    over = []
    for j, top in enumerate(rows[0]):
        below = [r[j] for r in rows[1:] if j < len(r) and _said(r[j]) and _said(r[j]) not in (*BLANKS, *NONE)]
        if len(below) < 3:
            continue
        if all(map(_a_date, below)):
            if not _a_date(top):
                return False
            over.append(None)
            continue
        numbers = [_number(c) for c in below]
        if None in numbers:
            continue
        if (n := _number(top)) is None:
            if _said(top) and _said(top) not in BLANKS:
                return False
            continue
        spread = max(numbers) - min(numbers)
        near = min(numbers) - spread / 2 <= n <= max(numbers) + spread / 2 or len(numbers) < 10 and min(numbers) - spread <= n <= max(numbers) + spread
        over.append((n, near, all(1900 <= x <= 2100 and x == int(x) for x in numbers)))
    if None in over:
        return True
    heads = [n for n, _, _ in over]
    if not over or sum(near for _, near, _ in over) < 0.75 * len(over):
        return False
    if any(1900 <= n <= 2100 and n == int(n) and not years for n, _, years in over):
        return False
    if any(n < 0 or n != round(n, 2) for n in heads):               # nobody calls a column -3 or 0.0154
        return True
    if len(heads) == 1:
        return heads[0] > 10 or heads[0] != int(heads[0])
    steps = [b - a for a, b in zip(heads, heads[1:])]
    if len(heads) == 2:
        return steps[0] <= 0 or heads[0] > 10
    return not (all(s > 0 for s in steps) or all(s < 0 for s in steps))


def title_note(rows: int) -> str:
    return f"The headings are in row {rows + 1:,}, so {'the row above, which looks like a title, was' if rows == 1 else f'the {rows:,} rows above, which look like a title, were'} left out."


ONE_COLUMN = "\x1f"                     # a separator no typed file holds


def separator(open_: Callable, skip: int = 0, also: str = "") -> str:
    """What stands between the values: whichever of comma, semicolon, tab
    and bar splits the headings and gives most rows the same number of
    values, quotation marks minded. When none does the file has one column,
    and a comma in it is only a comma. Of two that do as well, the one that
    splits the first row too: Case;Share over c1;8,2% is no title. `also`: tried after those."""
    best, chosen = (0, 0, 0), ONE_COLUMN
    for sep in ",;\t|" + also:
        with open_() as f:
            rows = _rows(f, sep, skip)
        above = headings_at(rows) if rows else 0
        rows = rows[above:]                                           # a title is one value, whatever stands between the rest
        if not rows or len(rows[0]) < 2:
            continue
        if len(rows) == 1:
            score = (1, -above, len(rows[0]))
        else:
            wide, many = collections.Counter(len(r) for r in rows[1:]).most_common(1)[0]
            if wide < 2:
                continue
            score = (many / (len(rows) - 1), -above, wide)
            if sep == " " and (score[0] < 1 or chosen != ONE_COLUMN):
                continue
        if chosen == ONE_COLUMN or score > best:
            best, chosen = score, sep
    return chosen


_IMPORT_ID = re.compile(r'^\s*\{"ImportId"')


def is_qualtrics(second_row) -> bool:
    """Whether the row two under the headings is the one Qualtrics writes:
    {"ImportId":"QID1"} under every question. The row between them holds
    each question's wording."""
    cells = [str(c) for c in second_row if c is not None and c == c and str(c).strip()]
    return bool(cells) and all(_IMPORT_ID.match(c) for c in cells)


def qualtrics_label(words) -> str:
    """A question as it was asked, without the "- Selected Choice" that Qualtrics adds to one with a box for another answer."""
    return re.sub(r"\s*-\s*Selected Choice$", "", " ".join(str(words).split()))


QUALTRICS = "This is a Qualtrics export, so its second row became the variables' labels and its third was left out."


ONE_ANSWER = {"response", "open-ended response", "open ended response"}

# "0 - Not at all likely 10 - Extremely likely", under a question answered from 0 to 10: what its two ends mean, and no answer of its own.
_BOTH_ENDS = re.compile(r"\d{1,2} ?[-:=] ?[^\d]{2,60} \d{1,3} ?[-:=] ?[^\d]{2,60}|[^\d]{2,60}[-:=] ?\d{1,2} [^\d]{2,60}[-:=] ?\d{1,3}")

TWO_ROWS = "This file has two rows of headings, such as a question and under it its answers. They were put together, and the second is not counted as a case."


def two_rows(rows: list[list]) -> list[tuple[str, str]] | None:
    """The headings of a file with two rows of them: a question over the
    first of its answers and nothing over the others, and under it each
    answer, or "Response" for a question with one column. For each column,
    what to call it and its label. None for any other file.

    A case is never taken for headings: the first column, which numbers the
    people, has something in every row but the second. A table made to be
    read may have them the other way up: 2024 and 2025 over Men and Women,
    and nothing over the first column (_grouped)."""
    def words(c) -> str:
        return "" if c is None or c != c else " ".join(str(c).split())
    if len(rows) < 3:
        return None
    top, under = [words(c) for c in rows[0]], [words(c) for c in rows[1]]
    width = max(len(top), len(under))
    top += [""] * (width - len(top))
    under += [""] * (width - len(under))
    if not top[0] and _grouped(top, under, rows[2:]):
        return _joined(top, under)
    if _same_under_each(top, under, rows[2:]):
        return _joined(["", *top[1:]], under)
    if not top[0] or under[0] or not any(under) or not (all(r and words(r[0]) for r in rows[2:]) or _once_for_several(under, rows[2:])):
        return None
    bare = [j for j in range(width) if not top[j]]
    told = any(c.casefold() in ONE_ANSWER for c in under)
    if not (told or bare) or any(not under[j] or not (top[j - 1] or not top[j - 1] and under[j - 1]) for j in bare) or any(top[j - 1] and not under[j - 1] for j in bare):
        return None
    return _joined(top, under)


def _once_for_several(under: list[str], rows: list[list]) -> bool:
    """Whether the first column names each region once, over the rows of its
    reps: every column with a word in the second row has only numbers under
    it, so that row is no case, and each row is named in one of the others."""
    told = [j for j, c in enumerate(under) if c]
    named = [j for j, c in enumerate(under) if not c]
    return (_said(rows[0][0] if rows[0] else None) != "" and all(_number(under[j]) is None and under[j] not in (*BLANKS, *NONE) for j in told)
            and all(any(j < len(r) and _said(r[j]) for j in named) for r in rows)
            and all(_number(r[j]) is not None or _said(r[j]) in ("", *BLANKS, *NONE, "-") for r in rows for j in told if j < len(r))
            and all(any(j < len(r) and _number(r[j]) is not None for r in rows) for j in told))


def _grouped(top: list[str], under: list[str], rows: list[list]) -> bool:
    """Whether the first row names groups of the columns named in the
    second: two or more, one at least over several columns, each column with
    numbers under it, and nothing over the columns in front, which name the
    rows."""
    at = [j for j, c in enumerate(top) if c]
    if len(at) < 2 or not all(under) or at[-1] - at[0] + 1 == len(at) and at[-1] == len(top) - 1 or any(_number(c) is not None for c in under[:at[0]]):
        return False
    ends = [*at[1:], len(top)]
    return (all(len({c.casefold() for c in under[a:b]}) == b - a for a, b in zip(at, ends))
            and not any(_is_word(r[j]) and _said(r[j]) not in (*BLANKS, *NONE, "-") for r in rows for j in range(at[0], min(len(r), len(top))))
            and (all(_number(c) is None for c in under[at[0]:]) or len({tuple(under[a:b]) for a, b in zip(at, ends)}) == 1))         # 1, 2 and 3 under each: a case would seldom say the same twice


def _same_under_each(top: list[str], under: list[str], rows: list[list]) -> bool:
    """Whether the first row names groups of columns that all go by the same
    words: Reading and Maths, each over Autumn, Spring and Summer. The
    answers may be words as well, as those headings are no answer of any case.
    A title may stand over the names of the rows: Class 6B."""
    at = [j for j, c in enumerate(top) if c and j]
    if len(at) < 2 or at[0] < 2 and top[0] or len(rows) < 3 or not all(under) or any(_number(c) is not None for c in under):
        return False
    parts = {tuple(c.casefold() for c in under[a:b]) for a, b in zip(at, [*at[1:], len(top)])}
    heads = next(iter(parts))
    return (len(parts) == 1 and len(heads) == len(set(heads)) > 1 and not set(heads) & {c.casefold() for c in under[:at[0]]}
            and not any(_said(r[j]).casefold() in heads for r in rows for j in range(at[0], min(len(r), len(top)))))


def _joined(top: list[str], under: list[str]) -> list[tuple[str, str]]:
    """What to call each column under two rows of headings, and its label."""
    out, question, used = [], "", set()
    for j in range(len(top)):
        question = top[j] or question
        if not question:                    # a column in front of the groups
            used.add(under[j])
            out.append((under[j], under[j]))
            continue
        alone = bool(top[j]) and (j + 1 == len(top) or bool(top[j + 1]))
        one = not under[j] or under[j].casefold() in ONE_ANSWER or alone and bool(_BOTH_ENDS.fullmatch(under[j]))
        label = question if one else f"{question.rstrip(' .:')}: {under[j]}"
        name = question if one else f"{_start(under[j], 26)} {question}" if question.isdigit() else f"{_start(question, 32)} {_start(under[j], 26)}"
        k, free = 2, name
        while free in used:
            free, k = f"{name} {k}", k + 1
        used.add(free)
        out.append((free, label))
    return out


def _start(text: str, most: int) -> str:
    """As many of the first words as fit."""
    if len(text) <= most:
        return text
    cut = text[: most + 1].rsplit(" ", 1)[0]
    return cut[:most]


@dataclass
class Table:
    """A text file whose shape is settled. read(names) gives those columns
    with every case, the same however few are asked for at a time."""
    open_: Callable
    sep: str
    header: list[str]                   # as pandas names them: a repeated heading is Q1.1, an empty one Unnamed: 3
    columns: list[str]                  # those to offer, without any that only a comma at the end of each row made
    skip: int = 0
    headed: bool = True                 # whether the first row is the headings, or a case
    under: list[int] = field(default_factory=list)       # rows under the headings that hold no case
    known: dict = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    mended: bool = False

    def _pass(self, names: list[str] | None, **more) -> pd.DataFrame:
        with self.open_() as f:
            for _ in range(self.skip):
                f.readline()
            try:
                return pd.read_csv(f, sep=self.sep, engine="c", names=self.header, header=0 if self.headed else None, skiprows=self.under or None,
                                   usecols=names, keep_default_na=False, na_values=NEVER, **more)
            except pd.errors.ParserError as e:
                said = _uneven(str(e), self.skip)
        if self.mended or (made := self._mend()) is None:
            raise ReadError(said)
        self.mended, self.open_ = True, lambda: io.StringIO(made)
        return self._pass(names, **more)

    def _mend(self) -> str | None:
        """The file with each row that has a value too many put right, where
        a comma in an answer without quotation marks is all it can be: only
        one way of joining the values leaves a number under every number, a
        date under every date and one of the few answers under the rest.
        None where one row or more could be read two ways."""
        with self.open_() as f:
            above = [f.readline() for _ in range(self.skip)]
            rows = list(csv.reader(f, delimiter=self.sep))
        want, first = len(self.header), int(self.headed) + len(self.under)
        long = [i for i in range(first, len(rows)) if len(rows[i]) > want]
        good = [r for r in rows[first:] if len(r) == want]
        if not long or len(long) > len(good) or self.headed and rows and len(rows[0]) < want - 1:            # most columns have no heading: nothing says what belongs where
            return None
        kinds = [_what_fits([r[j].strip() for r in good[:2000]]) for j in range(want)]
        a_word = [fits is None or isinstance(fits, _Few) for fits in kinds]
        rest_fits = lambda row: all(fits is None or not c.strip() or fits(c.strip()) for fits, c in zip(kinds, row))
        joined: dict[int, list[str]] = {}
        for i in long:
            row, more = rows[i], len(rows[i]) - want
            whole = lambda j: self.sep.join(row[j:j + more + 1])
            thousands = lambda j: self.sep == "," and bool(_WITH_COMMAS.fullmatch(whole(j).strip()))
            ways = [j for j in range(want) if all(c.strip() for c in row[j:j + more + 1]) and (thousands(j) or a_word[j] and all(c[:1] == " " or _number(c) is None for c in row[j + 1:j + more + 1])) and rest_fits([*row[:j], "", *row[j + more + 1:]])]
            ways = [j for j in ways if not isinstance(kinds[j], _Few)] or ways          # a sentence, and not Yes or No
            if len(ways) > 1:                   # Smith, John or 1,200: a comma in a sentence has a space after it, and one between values has none
                spaced = not any(c[:1] == " " for r in good[:200] for c in r[1:])
                ways = [j for j in ways if thousands(j) or spaced and all(c[:1] == " " for c in row[j + 1:j + more + 1])]
            sure = len(ways) == 1 and all(c[:1] == " " for c in row[ways[0] + 1:ways[0] + more + 1])
            if not sure and not any(c.strip() for c in row[want:]):          # commas at the end, and nothing after them
                rows[i] = row[:want]
                continue
            if len(ways) != 1:
                return None
            j = ways[0]
            one = whole(j).replace(",", "") if not a_word[j] and whole(j).strip()[0].isdigit() else whole(j)
            rows[i] = [*row[:j], one, *row[j + more + 1:]]
            joined.setdefault(j, []).append(whole(j).strip())
        if joined:
            j = max(joined, key=lambda j: len(joined[j]))
            many = sum(map(len, joined.values()))
            self.notes.append(f"{many:,} row{'s' if many != 1 else ''} had a comma in an answer with no quotation marks round it. Everything else in {'those rows' if many != 1 else 'that row'} fits only if it was one answer, "
                              f"so it was put back together, such as “{_start(joined[j][0], 60)}” in “{self.header[j]}”.")
        out = io.StringIO()
        out.writelines(above)
        csv.writer(out, delimiter=self.sep, lineterminator="\n").writerows(rows)
        return out.getvalue()

    def _names_like_figures(self, read: pd.DataFrame, among: list[str]) -> list[str]:
        """Those of these columns whose first rows may be codes that happen to be numbers too."""
        among = [c for c in among if read[c].min() >= 0]
        may = lambda c, said: _NUMBERED_PARTS.search(str(c)) or any("e" in v or "E" in v or v[:1] == "+" or v[:1] == "0" and v[1:2].isdigit() for v in said if isinstance(v, str))
        return [c for c, t in self._pass(among, dtype=str, nrows=LOOK).items() if may(c, t.tolist()) and no_figures(t[~t.isin(BLANKS + NONE)].dropna().str.strip(), c, first=True)] if among else []

    def _padded(self, read: pd.DataFrame) -> list[str]:
        """Those of these columns of numbers that may be codes with noughts
        in front. The first rows give the length they are all written to, and
        a number too small for it, on any row, has a nought in front."""
        whole = [c for c in read if read[c].notna().any() and read[c].min() >= 0 and (read[c].max() >= 10 or _A_CODE.search(str(c)))]
        if not whole:
            return []
        first, out = self._pass(whole, dtype=str, nrows=PEEK), []
        for c in whole:
            one = next((v for v in first[c].dropna() if v.strip() and v not in BLANKS + NONE), "0000")
            least = 2 if _A_CODE.search(str(c)) else 4
            if len(one.strip()) < least:
                continue
            said = first[c][~first[c].isin(BLANKS + NONE)].dropna().str.strip()
            long = said[said.ne("")].str.len().unique()
            if len(long) == 0 or len(long) == 1 and long[0] >= least and read[c].max() < 10.0 ** long[0] and read[c].min() < 10.0 ** (long[0] - 1):
                out.append(c)
        return out

    def every_row_fits(self) -> None:
        """Refuse a file with a row that has more values than there are
        columns, as reading it whole does. For a file read a few columns at
        a time (read), which would leave the rest of that row out."""
        with self.open_() as f:
            for _ in range(self.skip):
                f.readline()
            rows = csv.reader(f, delimiter=self.sep)
            for row in rows:
                if len(row) > len(self.header):
                    raise ReadError(_too_long(rows.line_num + self.skip, len(row), len(self.header)))

    def read(self, names: list[str] | None = None) -> pd.DataFrame:
        # Asked for some columns only, pandas says nothing of a row with too many values, so all are read when all are wanted.
        whole = names is None
        names = list(self.columns if whole else names)
        df = self._pass(None if whole else names)[names]
        again, long, noughts, nobody = [], [], [], []
        for col in names:
            s = settle(col, df[col], noughts=nobody)
            if s is not None and pd.api.types.is_float_dtype(s.dtype) and not pd.api.types.is_numeric_dtype(df[col].dtype) and df[col].isin(DASHES[:4]).any():
                self.known.setdefault(col, {})["dashes"] = True
            if s is None:
                again.append(col)
            elif pd.api.types.is_numeric_dtype(s.dtype) and not pd.api.types.is_bool_dtype(s.dtype) and len(s) and s.abs().max() >= WHOLE:
                long.append(col)
            else:
                if s is not df[col] and not pd.api.types.is_numeric_dtype(s.dtype) and padded(s.dropna(), col):
                    noughts.append(col)
                    s = s.str.strip()
                df[col] = s
        coded = self._padded(df[[c for c in names if c not in again + long and pd.api.types.is_numeric_dtype(df[c].dtype) and not pd.api.types.is_bool_dtype(df[c].dtype)]])
        aged = [c for c in names if c not in again + long + coded and SCHOOL_AGE.search(str(c)) and pd.api.types.is_float_dtype(df[c].dtype)]
        named = self._names_like_figures(df, [c for c in names if c not in again + aged and (pd.api.types.is_float_dtype(df[c].dtype) or pd.api.types.is_integer_dtype(df[c].dtype) and len(df) and df[c].min() >= 1e8)])
        if again or long or coded or aged or named:
            text = self._pass(list(dict.fromkeys(again + long + coded + aged + named)), dtype=str)
            for col in named:
                said = text[col].mask(text[col].isin(BLANKS + NONE) | text[col].str.strip().eq("")).str.strip()
                if why := no_figures(said.dropna(), col):
                    df[col] = said
                    self.notes.append(f"“{col}” holds {why}, so it was kept as text.")
                    coded, long = [c for c in coded if c != col], [c for c in long if c != col]
            for col in aged:                    # 8.10 of a reading age is eight years and ten months, and as a number it would be 8.1
                if (said := text[col].dropna().str.strip()).str.fullmatch(r"\d{1,2}\.10").any() and said.str.fullmatch(r"\d{1,2}(\.(\d|10|11))?").all():
                    df[col] = text[col].str.strip()
            for col in coded:
                said = text[col].mask(text[col].isin(BLANKS + NONE) | text[col].str.strip().eq(""))
                if padded(said.dropna(), col):
                    df[col] = said.str.strip()
                    noughts.append(col)
            for col in again:
                df[col] = settle(col, text[col], noughts=nobody)
            for col in long:
                s = settle(col, text[col].mask(text[col].isin(BLANKS + NONE)))
                digits = text[col].dropna()
                digits = digits[~digits.isin(BLANKS + NONE) & digits.str.strip().ne("")]
                if digits.str.fullmatch(r"\s*-?\d+\s*").all():
                    df[col] = text[col].where(text[col].index.isin(digits.index)).str.strip()
                    self.notes.append(f"The numbers in “{col}” are too long to hold exactly, so it was kept as text and no two of them run together.")
                else:
                    df[col] = pd.to_numeric(s, errors="coerce")
        self.notes += none_note(nobody)
        self.notes += read_the_clock(df)
        if noughts := [n for n in noughts if not df[n].dropna().astype("str").str.contains(":", regex=False).any()]:
            noughts.sort(key=names.index)
            self.notes.append(codes_note(noughts, df[noughts[0]].dropna()[lambda x: x.str.startswith("0")].iloc[0]))
        for col in names:
            if pd.api.types.is_float_dtype(df[col].dtype):
                far = np.isinf(df[col].to_numpy(dtype="float64", na_value=np.nan))
                if far.any():
                    df[col] = df[col].mask(far)
                    self.notes.append(f"“{col}” holds infinity in {far.sum():,} case{'s' if far.sum() != 1 else ''}, which now count{'s' if far.sum() == 1 else ''} as missing.")
        self._as_written(df)
        self._signed(df)
        self._thousands(df)
        return df

    def _as_written(self, df: pd.DataFrame) -> None:
        """Has a price of 8.50 shown as 8.50, and not as 8.5 because no price
        in the file has odd pence. As a number the two are the same, so how
        many places there were is read from the first of the text."""
        some = [c for c in df.columns if pd.api.types.is_float_dtype(df[c].dtype) and _tenths(df[c]) and "decimals" not in (self.known.get(c) or {})]
        if not some:
            return
        for col, text in self._pass(some, dtype=str, nrows=2000).items():
            if _in_pence(text, df[col].iloc[:2000]):
                self.known.setdefault(col, {})["decimals"] = 2

    def _thousands(self, df: pd.DataFrame) -> None:
        """Puts right 6.822 customers beside 992, which read as numbers are
        under seven and nearly a thousand. Where another column has 170,6 the
        comma is the decimal point, so a point can only stand between
        thousands. With no such column, it takes figures that all have three
        after the point or are whole ones in the hundreds, five of the first and two of the second."""
        may = []
        for c in df.columns:
            if pd.api.types.is_float_dtype(df[c].dtype):
                x = df[c].dropna().to_numpy(dtype="float64")
                x = x[np.isfinite(x)]
                if len(x) and np.abs(x).max() < 1000 and np.any(x != np.round(x)) and np.all(np.abs(x * 1000 - np.round(x * 1000)) < 1e-6):
                    may.append(c)
        if not may:
            return
        fits, blank = re.compile(r"\s*(?:[-+]?[1-9]\d{0,2}(?:\.\d{3})?|0)\s*").fullmatch, {*BLANKS, *NONE, ""}
        few = self._pass(may, dtype=str, nrows=LOOK)                  # most are known by their first figures
        may = [c for c in may if all(fits(v) for v in few[c].tolist() if isinstance(v, str) and v.strip() not in blank)]
        if may:
            text = {c: t[~t.isin(BLANKS + NONE)].dropna().str.strip() for c, t in self._pass(may, dtype=str).items()}
            may = [c for c in may if text[c].str.fullmatch(r"[-+]?[1-9]\d{0,2}(?:\.\d{3})?|0").all()]
        if not may:
            return
        by, points = None, False
        for c, t in self._pass(None, dtype=str, nrows=2000).items():
            said = t[~t.isin(BLANKS + NONE)].dropna().str.strip()
            if by is None and len(said) and said.str.fullmatch(r"[-+]?(?:\d{1,3}(?:[.\s]\d{3})+|\d+)(?:,\d+)?(?:\s?[^\d,.;]{1,6})?").mean() > 0.95 and said.str.contains(r"\d,\d{1,2}(?!\d)").sum() >= min(3, len(said)):
                by = c
            points = points or bool(len(said)) and bool(said.str.fullmatch(r"[-+]?\d+\.(?:\d{1,2}|\d{4,})").mean() > 0.5)
        for c in may:
            parted, whole = text[c].str.contains(".", regex=False), text[c].str.fullmatch(r"[-+]?[1-9]\d\d")
            if points or by is None and (self.sep == "," or parted.sum() < 5 or whole.sum() < 2):
                continue
            such = text[c][parted].iloc[0]
            df[c] = np.round(df[c].where(~parted.reindex(df.index, fill_value=False), df[c] * 1000))
            self.notes.append(f"The points in “{c}” were taken to stand between thousands, so {such} is {float(such.replace('.', '')):,.0f}{f', as the comma is the decimal point in “{by}”' if by is not None else '. Where they stand before decimals, divide by 1,000 with Compute'}.")

    def _signed(self, df: pd.DataFrame) -> None:
        """Notes where the file has +1 and +2 beside -1 and -2, as a change
        has: there the figures below nought are answers, and no codes."""
        some = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c].dtype) and not pd.api.types.is_bool_dtype(df[c].dtype) and -10 < (least := df[c].min()) < 0 and float(least).is_integer()]
        for col, text in self._pass(some, dtype=str, nrows=2000).items() if some else ():
            if any(isinstance(v, str) and v.lstrip()[:1] == "+" for v in text.tolist()):
                self.known.setdefault(col, {})["signed"] = True


def _tenths(s: pd.Series) -> bool:
    """Whether every number would do with one place, and some need it."""
    x = s.dropna().to_numpy(dtype="float64")
    x = x[np.isfinite(x)] * 10
    return bool(len(x)) and bool(np.all(np.abs(x - np.round(x)) < 1e-6)) and bool(np.any(np.mod(np.round(x), 10)))


def _in_pence(text: pd.Series, numbers: pd.Series) -> bool:
    """Whether each of these was written with two places: 8.50 or £1,250.00."""
    have = text[numbers.notna()]
    return len(have) > 2 and bool(have.astype("string").str.contains(r"\.\d\d(?!\d)[^.]*$", na=False).all())


def again(said: list, names: list[str]) -> dict[str, dict]:
    """The second of two columns headed Distance is Distance.1 to pandas, and
    Distance (2) to a person. said: the headings as they are in the file,
    where Q1 and Q1.1 may be two questions."""
    out, seen = {}, collections.Counter()
    for a, name in zip(said, names):
        a = _as_heading(a) if a is not None and a == a else ""
        seen[a] += 1
        if a and name != a and name.startswith(f"{a}.") and name[len(a) + 1:].isdigit():
            out[name] = {"label": f"{' '.join(a.split())} ({seen[a]})"}
    return out


def again_note(df: pd.DataFrame, known: dict[str, dict]) -> list[str]:
    """What to say of columns with the same heading: whether they hold the
    same, or the same in another unit, as Strava has its kilometres and metres."""
    out, names = [], set(df.columns)
    for c in df.columns:
        first, _, k = str(c).rpartition(".")
        label = str((known.get(c) or {}).get("label") or "")
        if not k.isdigit() or first not in names or not label.startswith(f"{' '.join(first.split())} (") or not label.endswith(")"):
            continue
        a, b = df[first], df[c]
        what = "holds something else"
        if a.astype(object).where(a.notna(), None).equals(b.astype(object).where(b.notna(), None)):
            what = "holds the same, so use either"
        elif pd.api.types.is_numeric_dtype(a) and pd.api.types.is_numeric_dtype(b) and not pd.api.types.is_bool_dtype(a) and not pd.api.types.is_bool_dtype(b):
            both = pd.DataFrame({"a": a, "b": b}).astype("float64").dropna()
            both = both[(both["a"] != 0) & (both["b"] != 0)]
            by = both["b"] / both["a"]
            if len(both) > 2 and both["a"].nunique() > 2 and (by / by.median() - 1).abs().quantile(0.9) < 0.02 and abs(by.median() - 1) > 0.05:
                times = by.median() if by.median() > 1 else 1 / by.median()
                near = next((x for x in (10, 12, 60, 100, 1000, 3600) if abs(times / x - 1) < 0.01), None)
                what = f"is the same in another unit, {f'{near:,}' if near else f'{times:.3g}'} times as {'large' if by.median() > 1 else 'small'}"
        out.append(f"“{label}” {what}")
    if not out:
        return []
    return [f"Some headings are there more than once, and the later ones have a number after them. {'. '.join(out[:4])}{f', and {len(out) - 4:,} more' if len(out) > 4 else ''}."]


class _Few(frozenset):
    """The few answers of a column, called to ask whether another is one of them."""
    __call__ = frozenset.__contains__


_A_FIGURE = re.compile(r"[-+(]?[£$€]?\s?-?(?:\d[\d,]*)?\.?\d+(?:e[-+]?\d+)?\s?%?\)?", re.I)
_WITH_COMMAS = re.compile(r"-?[£$€]?\d{1,3}(?:,\d{3})+(?:\.\d+)?")


def _what_fits(cells: list[str]) -> Callable | None:
    """What a column's answers are like, as a test of another: numbers,
    dates, or one of a few. None where they are words that could be anything."""
    said = [c for c in cells if c and c not in BLANKS + NONE]
    if not said:
        return None
    for test in (lambda c: bool(_A_FIGURE.fullmatch(c)) or c in BLANKS + NONE, lambda c: bool(DATE.match(c)) or c in BLANKS + NONE):
        if sum(map(test, said)) >= 0.95 * len(said):
            return test
    few = set(said)
    return _Few(few) if 2 <= len(few) <= 12 and len(said) >= 5 * len(few) else None


def _uneven(said: str, above: int) -> str:
    """pandas' word on a row too long, in ours. above: the lines before the headings, which it was not shown."""
    at = re.search(r"Expected (\d+) fields in line (\d+), saw (\d+)", said)
    if not at:
        return f"That file could not be read as a table: {said[:200]}"
    want, line, saw = (int(x) for x in at.groups())
    return _too_long(line + above, saw, want)


def _too_long(line: int, saw: int, want: int) -> str:
    return (f"Line {line:,} of that file has {saw:,} values where the others have {want:,}, so it is not clear which column each belongs in. "
            "An answer with a comma in it needs quotation marks round it. Put that line right and open the file again.")


def _lines_before(open_: Callable, sep: str, skip: int, rows: int) -> int:
    """How many lines the first rows take up, with the empty ones among them."""
    with open_() as f:
        read = csv.reader(itertools.islice(f, skip, None), delimiter=sep)
        seen = before = 0
        for row in read:
            if row and row != [""]:
                if seen == rows:
                    return before
                seen += 1
            before = read.line_num
    return before


def _laid_out(open_: Callable, sep: str, skip: int, names: list[str] | None = None) -> tuple[Callable, list[str], set[int], dict[int, str]] | None:
    """The same table without what was put in it for people to read, as in a
    spreadsheet saved as CSV (layout.py): how to open it, what to say, and
    which columns have neither a heading nor anything in them, and the units
    of those that have a row of them. None when
    there is nothing of the kind, or it is too long to have been laid out
    by hand. names: what to call the columns of a table with no headings."""
    try:
        with open_() as f:
            read = csv.reader(itertools.islice(f, skip, None), delimiter=sep)
            rows = list(itertools.islice(read, 20))
            most = min(layout.MOST, layout.CELLS // max((len(r) for r in rows), default=1))
            rows += itertools.islice(read, most)
    except csv.Error:                       # nothing is written out again of a file not read to its end
        return None
    empty = next((i for i, r in enumerate(rows) if r and r != [""]), 0)
    rows, skip = rows[empty:], skip + empty
    if names:
        rows, skip = [names, *rows], skip - 1
    if not 1 < len(rows) <= most:
        return None
    leave, notes, units = layout.left_out(rows[0], rows[1:], skip + 2)
    if layout.stacked(rows[0], rows[1:]):
        with open_() as f:
            over = list(csv.reader(itertools.islice(f, skip), delimiter=sep))
        heading, each = layout.which_table(rows[0], rows[1:], over)
        wide = max(map(len, rows))
        rows = [[*r, *[""] * (wide - len(r)), x] for r, x in zip(rows, [heading, *each])]
    width = len(rows[0])
    if any(len(r) > width for r in rows):   # a value too many moves the rest along, and is said by its line in the file as it is
        return None
    bare = {j for j in range(width) if layout.blank(rows[0][j]) and all(j >= len(r) or layout.blank(r[j]) for r in rows[1:])}
    if not (leave or bare):
        return None
    leave = {i + 1 for i in leave}
    text = io.StringIO(newline="")
    csv.writer(text, delimiter=sep, lineterminator="\n").writerows(r for i, r in enumerate(rows) if i not in leave)
    return (lambda: io.StringIO(text.getvalue(), newline="")) if leave else open_, notes, bare, units


def _comma_in_heading(rows: list[list[str]]) -> list[str] | None:
    """The headings, where one with a comma in it was typed with no quotation
    marks: Rating (1 = poor, 10 = good). Every heading after it would sit
    over the column to its left. Only where each row is short by just as many
    cells as the headings have pieces to put back."""
    head, body = rows[0], rows[1:]
    short = len(head) - max(map(len, body), default=len(head))
    if short < 1 or len(body) < 2 or sum(len(r) == len(head) - short for r in body) < 0.9 * len(body):
        return None
    apart, inside = [], []
    for cell in head:
        if apart and re.match(r" [^\W\d_A-Z]", cell):                  # Would you like tea, or coffee?
            apart[-1] += "," + cell
        else:
            apart.append(cell)
        if inside and inside[-1].count("(") > inside[-1].count(")"):
            inside[-1] += "," + cell
        else:
            inside.append(cell)
    return next(([c.strip() for c in made] for made in (inside, apart) if len(made) == len(head) - short and len({c.strip() for c in made}) == len(made)), None)


_WIDTHS = re.compile(r"\d{1,3}[sdn]")                                                     # 5s, 15s, 20d under the headings: how wide each column is
_A_SERIES = re.compile(r"#\s+(\d+)\s+(\d{5})(?:\s+(\d{5}))?\s+(\S.*?)\s*$")               # 68478  00060  00003  Discharge, cubic feet per second (Mean)
MOST_REMARKED = 100_000_000


def _past_remarks(open_: Callable) -> tuple[Callable, int, dict[str, str]] | None:
    """The table under lines that begin with #, as a river gauge's, a
    sequencer's and many a scientist's file has them: how to open it without
    them, how many there were, and what they say of its columns. The last of
    them is the headings where it has as many as the rows have values. One
    line alone may be headings that begin with a #, and is left to the rest."""
    remarks, first = [], ""
    with open_() as f:
        for line in itertools.islice(f, 5_000):
            if line.startswith("#"):
                remarks.append(line.rstrip("\r\n"))
            elif line.strip():
                first = line.rstrip("\r\n")
                break
    if len(remarks) < 2 or not first:
        return None
    with open_() as f:
        text = f.read(MOST_REMARKED + 1)
    if len(text) > MOST_REMARKED:
        return None
    lines = text.splitlines(keepends=True)
    start = next(i for i, line in enumerate(lines) if line.strip() and not line.startswith("#"))
    body = lines[start:]
    sep = next((s for s in "\t,;|" if s in first), None)
    cells = first.split(sep)
    over = remarks[-1].lstrip("#").strip()
    if len(over.split(sep)) == len(cells) > 1 and any(_number(c) is not None for c in cells) and all(_number(c) is None for c in over.split(sep)):
        body.insert(0, (sep or " ").join(c.strip() for c in over.split(sep)) + "\n")
    if len(body) > 2 and all(_WIDTHS.fullmatch(c.strip()) for c in body[1].split(sep)):
        del body[1]
    said = {"_".join(x for x in m.groups()[:3] if x): m[4] for r in remarks if (m := _A_SERIES.match(r))}
    made = "".join(body)
    return (lambda: io.StringIO(made, newline="")), len(remarks), said


def look(open_: Callable, ext: str = "csv", laid_out: bool = True) -> Table:
    """The shape of a typed table, less any remarks over it."""
    under = _past_remarks(open_)
    if not under:
        return _look(open_, ext, laid_out)
    table = _look(under[0], ext, laid_out)
    table.notes.insert(0, f"The {under[1]:,} lines that begin with # are remarks about the data, so they are not cases.")
    for c in table.columns:
        code, held = c.removesuffix("_cd"), table.known.get(c, {}).get("label", c)
        if code in under[2] and held == c:
            table.known[c] = {**table.known.get(c, {}), "label": under[2][code] + (", how good the reading is" if code != c else "")}
    return table


def _look(open_: Callable, ext: str = "csv", laid_out: bool = True) -> Table:
    """The shape of a typed table. open_() opens it afresh as text.
    laid_out: whether it can have totals and notes in it."""
    with open_() as f:
        first = f.readline(16)
    told = re.match(r"^\s*sep=(.)\s*$", first.rstrip("\r\n") if first[:4] == "sep=" else "")
    skip = 1 if told else 0
    sep = told.group(1) if told else "\t" if ext == "tsv" else separator(open_, skip, " " if ext == "txt" else "")
    with open_() as f:
        rows = _rows(f, sep, skip)
    if not rows:
        raise ReadError("That file is empty.")
    apart = published.lined_up(open_) if sep in (ONE_COLUMN, " ") else published.several_in_first(open_, rows[0][0]) if sep == "\t" and not skip else None
    if apart:
        open_, sep = (lambda: io.StringIO(apart, newline="")), "\t"
        with open_() as f:
            rows = _rows(f, sep, skip)
    # Many answers under few questions leave a row of questions with little in it, like a title.
    above = 0 if two_rows(rows) else headings_at(rows)
    if above > 1 and two_rows(rows[above - 1:]):
        above -= 1                                               # the first of two rows of headings has little in it too
    if above:
        skip += _lines_before(open_, sep, skip, above)
        rows = rows[above:]
    title = skip - (1 if told else 0)
    names = [f"Unnamed: {j}" for j in range(len(rows[0]))] if laid_out and not above and no_headings(rows) else None
    found = _laid_out(open_, sep, skip, names) if laid_out and len(rows[0]) > 1 else None
    if found and found[0] is not open_:
        open_, skip = found[0], 0
        with open_() as f:
            rows = _rows(f, sep, 0)
        cased, names = bool(names), None                             # they are written in it now
    else:
        cased = bool(names)
    with open_() as f:
        for _ in range(skip):
            f.readline()
        header = [str(c) for c in pd.read_csv(f, sep=sep, engine="c", nrows=0).columns]
    if names:
        header = names
    whole = None if names or sep != "," or two_rows(rows) or len(rows) > 2 and is_qualtrics(rows[2]) else _comma_in_heading(rows)
    if whole:
        header, rows, skip = whole, [whole, *rows[1:]], skip + _lines_before(open_, sep, skip, 1)
    table = Table(open_, sep, header, list(header), skip, headed=not names and not whole)
    if cased:
        table.notes.append(NO_HEADINGS)
    if above:
        table.notes.append(title_note(title))
    if whole:
        table.notes.append(f"A heading has a comma in it and no quotation marks round it, so it was put back together: {next((f'“{c}”' for c in whole if ',' in c), '')}.")
    if found:
        table.notes += found[1]
        table.columns = [c for j, c in enumerate(header) if j not in found[2]]
        table.known = {header[j]: {"label": layout.with_unit(header[j], unit)} for j, unit in found[3].items()}
    if not names and not found:
        table.known = again(rows[0], header)
    if len(rows) > 2 and is_qualtrics(rows[2]):
        table.under = [1, 2]
        table.known = {c: {"label": qualtrics_label(words)} for c, words in zip(header, rows[1]) if words.strip() and words.strip() != c}
        table.notes.append(QUALTRICS)
        rows = [rows[0], *rows[3:]]
    elif both := two_rows(rows):
        table.header = [name for name, _ in both]
        header = table.header
        table.columns = list(header)
        table.under = [1]
        table.known = {name: {"label": label} for name, label in both if label != name}
        table.notes.append(TWO_ROWS)
        rows = [rows[0], *rows[2:]]
    over = max((len(r) for r in rows[1:2]), default=0) - len(header)
    if over > 0:
        # Rows longer than the headings. pandas would take the first columns for row names and move
        # every heading along, which is right only of a table R wrote with its row names.
        body = rows[1:]
        if over == 1 and header[0] != "Unnamed: 0" and all(len(r) == len(header) + 1 and r[-1].strip() for r in body) and len({r[0] for r in body}) == len(body):
            table.header = ["Unnamed: 0", *header]
            table.columns = list(table.header)
        elif (made := table._mend()) is not None:
            table.mended, table.open_ = True, lambda: io.StringIO(made)
        else:
            extra = [f"Unnamed: {len(header) + i}" for i in range(over)]
            table.header = header + extra
            filled = table._pass(extra).notna().any()
            held = [c for c in extra if filled[c]]
            table.columns = header + held
            if held:
                table.notes.append(f"Some rows have more values than there are headings. The extra ones are in {'a column' if len(held) == 1 else f'{len(held)} columns'} with no heading, at the end. An answer with a comma in it and no quotation marks round it does this, and moves the answers after it along by one.")
    return table


def look_at_file(path: str, ext: str) -> Table:
    enc, guess = encoding(path)
    table = look(lambda: open(path, encoding=enc, newline=""), ext)
    if guess:
        table.notes.append("This file does not say how its accented letters are written, so some may be wrong. If they are, save it as CSV UTF-8 and open that.")
    return table


def look_at_text(text: str, laid_out: bool = True) -> Table:
    return look(lambda: io.StringIO(text, newline=""), "txt", laid_out)


# ---------------------------------------------------------------- dates

# 01/06/26 0600 and 01/06/26 06:00 hrs too, as nurses, police and factories write the time
_TIME = r"(?:(?:,?\s+(?:at\s+)?|T|:)(\d{1,2})(?:[:.]|(?<=[\sT](?:[01]\d|2[0-3]))(?=[0-5]\d\s?(?:h|hrs|hours|Z)?\s*$))(\d{2})(?::(\d{2})(?:\.\d+)?)?\s*([AaPp][Mm])?\s*(?:h|hrs|hours|Z|(?:UTC|GMT)(?:[+-]\d{1,2}(?::?\d{2})?)?|[+-]\d{2}:?\d{2})?)?"
# Sun 05 Jul 2026 and w/c 06/01/2025: the day of the week in front adds nothing, and neither does what the date is of
_WEEKDAY = r"^\s*(?:(?:w/?[cebs]|wk|week)\.?(?: ?(?:commencing|beginning|starting|start|ending|end|com|comm|beg|of))?\.?:?\s+)?(?:(?:mon|tues?|wed(?:nes)?|thu(?:rs?)?|fri|sat(?:ur)?|sun)(?:day)?\.?,?\s+)?"
_YEAR_FIRST = rf"{_WEEKDAY}(\d{{4}})(?=[-/]|\.\d\d\.\d\d(?!\d))([-/.])(\d{{1,2}})\2(\d{{1,2}}){_TIME}\s*$"
_YEAR_LAST = rf"{_WEEKDAY}(\d{{1,2}})([/.-])(\d{{1,2}})\2(\d{{4}}|\d{{2}}),?{_TIME}\s*$"
MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_MONTH = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
# 17APR2025 as SAS writes it, and 17. April 2025, beside 17 April 2025 and 17-Apr-25
_IN_WORDS = rf"{_WEEKDAY}(\d{{1,2}})(?:st|nd|rd|th)?(?:[-/ ]|\.\s?)?{_MONTH}[-/,. ]*(\d{{4}}|\d{{2}}){_TIME}\s*$"
_AS_A_LOG = rf"{_WEEKDAY}{_MONTH}\s+(\d{{1,2}})\s+(\d{{1,2}}):(\d{{2}}):(\d{{2}})(?:\s+(?:[A-Z]{{3,4}}|[-+]\d{{4}}))?\s+(\d{{4}})\s*$"               # Thu Apr 17 13:48:41 2025, as a log has it
_MONTH_FIRST = rf"{_WEEKDAY}{_MONTH}\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(\d{{4}}),?{_TIME}(?:\s*\([A-Za-z ]+\))?\s*$"
DATE = re.compile(f"{_YEAR_FIRST.replace(chr(92) + '2', '[-/.]')}|{_YEAR_LAST.replace(chr(92) + '2', '[/.-]')}|{_IN_WORDS}|{_MONTH_FIRST}|{_AS_A_LOG}", re.I)


def whole_year(said: str) -> int:
    """A year in two figures, as Excel reads it: 29 is 2029 and 30 is 1930."""
    return int(said) if len(said) == 4 else int(said) + (2000 if int(said) < 30 else 1900)


def _made(y, m, d, clock: pd.DataFrame) -> pd.Series:
    """Dates out of their parts; one there never was (31 February) is missing."""
    day = pd.to_datetime(y.str.zfill(4) + "-" + m.str.zfill(2) + "-" + d.str.zfill(2), format="%Y-%m-%d", errors="coerce")
    hour, minute, second = (pd.to_numeric(clock[i], errors="coerce").fillna(0).astype("float64") for i in range(3))
    half = clock[3].str.lower()
    hour = hour.where(half.isna(), hour % 12) + 12 * half.eq("pm").fillna(False).astype("float64")
    real = (hour < 24) & (minute < 60) & (second < 60)
    return (day + pd.to_timedelta(hour * 3600 + minute * 60 + second, unit="s")).where(real)


def _years_last(got: pd.DataFrame, way: str) -> bool:
    """Whether 13/03/24 and the like are dates with the year at the end. They
    may have it first (24/03/13), and then it is the last figures that go
    through the days of the month; and 1.2.10 is a heading's number as soon
    as a date, unless one of the others has a day past the 12th."""
    first, last = pd.to_numeric(got[0]), pd.to_numeric(got[3])
    if last.max() <= 31:
        few, many = first.nunique(), last.nunique()
        if few < many or few == many and got[1].eq("-").all():
            return False
        # A figure for each month or quarter is on the same day of every one: 23-01-01, 23-02-01.
        if many == 1 and len(got) >= 3 * few and (last.iloc[0] == 1 or got[1].eq("-").all()):
            return False
    return way != "either" or bool(got[1].eq("/").all())


def _closest(ways: list[pd.Series]) -> pd.Series | None:
    """Of the ways that the same figures can be read as dates, the one that
    puts them together: 240313 to 250417 are thirteen months as 2024 to 2025,
    and thirty years with the day first. None where another would do too:
    25-12-19, 25-12-20 and 25-12-21 are three days or three Christmases."""
    this = pd.Timestamp(dt.date.today()) + pd.Timedelta(days=730)
    ways = [w for w in ways if w.notna().all() and w.nunique() >= 3]
    if len(ways) > 1 and sum(w.max() <= this for w in ways) != 1:           # only one of them may keep out of the years to come
        return None
    ways = [w.where(w <= this, w - pd.DateOffset(years=100)) if w.max() > this else w for w in ways]
    spans = sorted(((w.max() - w.min()).days, i) for i, w in enumerate(ways))
    return ways[spans[0][1]] if len(spans) == 1 or len(spans) > 1 and 3 * spans[0][0] < spans[1][0] else None


def _year_in_front(got: pd.DataFrame, clock: pd.DataFrame) -> pd.Series | None:
    """24-03-13 and 25-04-17, where they are plainly March 2024 and April 2025. 1.2.10 is a heading's number."""
    if got[1].eq(".").any() or not got[0].str.len().eq(2).all():
        return None
    year = lambda x: x.map(lambda y: str(int(y) + (2000 if int(y) < 70 else 1900)) if len(y) == 2 else y)          # 30 is a year to come, and so no year
    front = _made(year(got[0]), got[2], got[3], clock)
    found = _closest([front, _made(year(got[3]), got[2], got[0], clock), _made(year(got[3]), got[0], got[2], clock)])
    return found if found is not None and front.notna().all() and (found.dt.day == front.dt.day).all() else None


def in_six_or_eight(have: pd.Series) -> pd.Series | None:
    """17042025, 04172025, 250417 and 170425 under Date, whole numbers with
    no nought in front, where only one way of reading them will do."""
    low, high = have.min(), have.max()
    if not (1_01_1900 <= low and high <= 31_12_2099 or 1_01_00 <= low and 54_789 < high <= 99_12_31):
        return None
    long = high > 99_12_31
    said = have.astype("int64").astype("str").str.zfill(8 if long else 6)
    return _closest([pd.to_datetime(said, format=f, errors="coerce") for f in (("%d%m%Y", "%m%d%Y") if long else ("%y%m%d", "%d%m%y", "%m%d%y"))])


_WHEN = re.compile(r"(?<![a-z])(?:date[sd]?|dob|when|day|born|birth)(?![a-z])", re.I)
_OF_BIRTH = re.compile(r"(?<![a-z])(?:dob|born|birth)(?![a-z])", re.I)
_TWO_BY_TWO = re.compile(r"\s*(\d{1,2})([-/. ]?)(\d{1,2})\2(\d{2})\s*")
_ORDERS = {"day": ("%d%m%y", "%d%m%Y"), "month": ("%m%d%y", "%m%d%Y"), "year": ("%y%m%d", "%Y%m%d")}          # which part comes first


def _side_by_side(have: pd.Series) -> pd.Series:
    """25/12/19, 251219 and the number 251219 as the same six figures, and
    05042025 as eight. Missing for an answer that is neither."""
    if pd.api.types.is_numeric_dtype(have.dtype):
        whole = have[(have % 1 == 0) & have.between(1_01_00, 31_12_2099)]
        return whole.astype("int64").astype("str").str.zfill(8 if len(whole) and whole.max() > 99_12_31 else 6).reindex(have.index)
    said = {}
    for a in have.unique():
        if isinstance(a, str) and (m := _TWO_BY_TWO.fullmatch(a)) and (m[2] or len(m[1] + m[3]) == 4):
            said[a] = m[1].zfill(2) + m[3].zfill(2) + m[4]
        elif isinstance(a, str) and re.fullmatch(r"\s*\d{8}\s*", a):
            said[a] = a.strip()
    return have.map(said)


def dates_in_order(s: pd.Series, first: str, heading="") -> pd.Series:
    """Those figures as dates, with the day, the month or the year first. One
    that would be years ahead is a hundred years ago under a heading of births."""
    said = _side_by_side(s.dropna())
    got = pd.Series(pd.NaT, index=said.index, dtype="datetime64[ns]")
    for size, form in zip((6, 8), _ORDERS[first]):
        some = said[said.str.len().eq(size).fillna(False).astype(bool)] if len(said.dropna()) else said.dropna()
        got[some.index] = pd.to_datetime(some, format=form, errors="coerce")
    if _OF_BIRTH.search(str(heading).replace("_", " ")):
        got = got.where(~(got > pd.Timestamp(dt.date.today())), got - pd.DateOffset(years=100))
    return got.reindex(s.index)


def says_when(heading) -> bool:
    return bool(_WHEN.search(str(heading).replace("_", " ")))


def dates_two_ways(s: pd.Series, heading) -> dict[str, pd.Series]:
    """The ways that 25/12/19 or 251219 can be read, where more than one
    would do for every answer under a heading that says when: by which part
    comes first (day, month or year), each with its dates. {} for any other."""
    have = s.dropna()
    if len(have) < 3 or not (at := _WHEN.search(str(heading).replace("_", " "))) or _side_by_side(have.iloc[:LOOK]).isna().any() or len(set(_side_by_side(have).str.len())) != 1:
        return {}
    if at[0].lower() in ("day", "birth") and (pd.api.types.is_numeric_dtype(have.dtype) or str(have.iloc[0]).strip().isdigit()):           # a birth weight, and what a day took
        return {}
    ways = {first: dates_in_order(have, first, heading) for first in _ORDERS}
    likely = pd.Timestamp(1900, 1, 1), pd.Timestamp(dt.date.today()) + pd.Timedelta(days=730)
    ways = {first: got.reindex(s.index) for first, got in ways.items() if got.notna().all() and got.between(*likely).all()}
    return ways if len(ways) > 1 else {}


_AND_AGE = re.compile(r"(?<=\d)\s*\((?:aged? )?\d{1,3}\s?(?:y|yo|yrs?|years?)?(?: old)?\)\s*$", re.I)


def dates(s: pd.Series) -> tuple[pd.Series | None, str, list[str]]:
    """A text column that is plainly dates, as dates: (the dates or None,
    which way round they were written, the answers that were not dates).

    The way round is one for the whole column, "day" or "month", settled by
    any date that can be read only one way; "either" when none can (read as
    day first; "mixed" if others in the column have the year first or the
    month in words, so that the column cannot be swapped whole), "both" when some can be read only one way and some only the
    other, and then nothing is changed. Reading each date by itself, as
    pandas does, makes 25 December of 12/25/2026 and 3 April of 03/04/2026
    in the same column."""
    have = s.dropna()
    if not len(have):
        return None, "", []
    if sum(bool(_AND_AGE.search(str(x))) for x in have.iloc[:LOOK]) > min(len(have), LOOK) / 2:             # 28/09/1971 (54), under DOB (Age)
        s = s.map(lambda x: _AND_AGE.sub("", x) if isinstance(x, str) else x)
        have = s.dropna()
    # Plainly not dates: no need to go through them all. Each different one is held against the pattern by itself,
    # as pandas works the pattern out afresh for every column, which was a third of the time to open 3,000 of them.
    first = collections.Counter(have.iloc[:LOOK].tolist())
    if sum(n for v, n in first.items() if DATE.match(str(v))) < first.total() / 2:
        return None, "", []
    seen = pd.Series(have.unique()).astype("str")
    weight = seen.map(have.astype("str").value_counts())
    out = pd.Series(pd.NaT, index=seen.index, dtype="datetime64[ns]")
    way, left = "", pd.Series(True, index=seen.index)

    def parts(shape: str) -> pd.DataFrame | None:
        """The parts of those not read yet that have this shape."""
        got = seen[left].str.extract(shape, flags=re.I)
        got = got[got[0].notna()]
        left[got.index] = False
        return got if len(got) else None

    def clock(got: pd.DataFrame, at: int) -> pd.DataFrame:
        return got[[at, at + 1, at + 2, at + 3]].set_axis(range(4), axis=1)

    if (got := parts(_YEAR_FIRST)) is not None:
        out[got.index] = _made(got[0], got[2], got[3], clock(got, 4))
    got_last = []
    if left.any() and (got := parts(_YEAR_LAST)) is not None:
        got_last = got.index
        first, second = pd.to_numeric(got[0]), pd.to_numeric(got[2])
        by_day, by_month = bool(((first > 12) & (first <= 31) & (second <= 12)).any()), bool(((second > 12) & (second <= 31) & (first <= 12)).any())
        if by_day and by_month:
            return None, "both", []
        way = "month" if by_month else "day" if by_day else "either"
        if (short := got[got[3].str.len() == 2]).shape[0] and not _years_last(short, way):
            if len(short) < len(got) or (made := _year_in_front(got, clock(got, 4))) is None:
                return None, "", []
            out[got.index] = made
            return (pd.to_datetime(s.astype("object").map(dict(zip(seen, out)))), "", []) if out.notna().all() else (None, "", [])
        day, month = (got[2], got[0]) if by_month else (got[0], got[2])
        out[got.index] = _made(got[3].map(lambda y: str(whole_year(y))), month, day, clock(got, 4))
    if left.any() and (got := parts(_IN_WORDS)) is not None:
        month = got[1].str.lower().map({m: str(i + 1) for i, m in enumerate(MONTHS)})
        # Excel writes 3-Jan-20, and reads it back as 2020 (and 3-Jan-30 as 1930).
        out[got.index] = _made(got[2].map(lambda y: str(whole_year(y))), month, got[0], clock(got, 3))
    if left.any() and (got := parts(_MONTH_FIRST)) is not None:
        month = got[0].str.lower().map({m: str(i + 1) for i, m in enumerate(MONTHS)})
        out[got.index] = _made(got[2], month, got[1], clock(got, 3))
    if left.any() and (got := parts(_AS_A_LOG)) is not None:
        month = got[0].str.lower().map({m: str(i + 1) for i, m in enumerate(MONTHS)})
        out[got.index] = _made(got[5], month, got[1], pd.DataFrame({0: got[2], 1: got[3], 2: got[4], 3: pd.Series(None, index=got.index, dtype="str")}))
    if way == "either" and out[got_last].notna().sum() < out.notna().sum():
        way = "mixed"
    lost = seen[out.isna()].tolist()
    if weight[out.notna()].sum() < 0.95 * len(have):
        return None, "", []
    if way == "either" and (settled := _by_the_clock(out.dropna(), len(have))):
        way = settled
        if way == "month":
            out = swap_day_and_month(out)
    made = s.astype("object").map(dict(zip(seen, out)))
    return pd.to_datetime(made), way, lost


_DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
_NAMED = r"^\s*(mon|tue|wed|thu|fri|sat|sun)[a-z]*\.?,?\s+"
_NO_YEAR = tuple(re.compile(f"{_NAMED}{x},?{_TIME}\\s*$", re.I) for x in (rf"(?P<d>\d{{1,2}})(?:st|nd|rd|th)?[- ]{_MONTH[:1]}?P<m>{_MONTH[1:]}", rf"{_MONTH[:1]}?P<m>{_MONTH[1:]}\s+(?P<d>\d{{1,2}})(?:st|nd|rd|th)?"))


_IN_FIGURES = (r"(?P<d>\d{1,2})[/.](?P<m>\d{1,2})", r"(?P<m>\d{1,2})[/.](?P<d>\d{1,2})")                # Fri 03/01


def dates_with_no_year(s: pd.Series, today: dt.date | None = None) -> tuple[pd.Series, str] | None:
    """Tue 2 Sep 07:00 and the like, as a booking system writes them, with
    the year that the days of the week settle: 2 September was a Tuesday in
    2025 and will not be one again until 2031. The dates, and the year or
    years; None where they are not such dates, or no one year fits them all.
    A list that runs from one year into the next has both."""
    return _with_the_year(s, False, today) or _with_the_year(s, True, today)


def _with_the_year(s: pd.Series, month_first: bool, today: dt.date | None):
    have, shapes = s.dropna(), [*([] if month_first else _NO_YEAR), re.compile(f"{_NAMED}{_IN_FIGURES[month_first]},?{_TIME}\\s*$", re.I)]
    if not len(have) or not any(x.match(str(have.iloc[0])) for x in shapes):
        return None
    read = {}
    for said in have.unique():
        got = next((m for x in shapes if (m := x.match(str(said)))), None)
        if not got:
            return None
        hour, minute, second, half = got.groups()[-4:]
        hour = int(hour or 0) % 12 + 12 * (half.lower() == "pm") if half else int(hour or 0)
        if hour > 23 or int(minute or 0) > 59 or int(second or 0) > 59:
            return None
        read[said] = (_DAYS.index(got[1].lower()), int(got["m"]) if got["m"].isdigit() else MONTHS.index(got["m"].lower()) + 1, int(got["d"]), dt.timedelta(hours=hour, minutes=int(minute or 0), seconds=int(second or 0)))
    if len({x[:3] for x in read.values()}) < 3:
        return None

    def on(year: int, day: tuple) -> dt.date | None:
        try:
            at = dt.date(year, day[1], day[2])
        except ValueError:
            return None
        return at if at.weekday() == day[0] else None
    last = (today or dt.date.today()).year + 1
    for year in range(last, last - 12, -1):
        made = {said: on(year, x) or on(year - 1, x) for said, x in read.items()}
        found = [d for d in made.values() if d]
        if len(found) == len(made) and max(found).year == year and (max(found) - min(found)).days <= (366 if min(found).year == year else 300):       # a day of the week typed wrong fits the year before as soon as not
            both = min(found).year != year
            return pd.to_datetime(s.astype("object").map({said: dt.datetime.combine(made[said], dt.time()) + x[3] for said, x in read.items()})), f"{year - 1} and {year}" if both else str(year)
    return None


_DAY_AND_MONTH = re.compile(rf"\s*(\d{{1,2}})(?:st|nd|rd|th)?[- ]{_MONTH}\s*", re.I)
_MONTH_AND_DAY = re.compile(rf"\s*{_MONTH}[- ](\d{{1,2}})(?:st|nd|rd|th)?\s*", re.I)
_SURELY_A_DAY = re.compile(r"(?<!\d)[1-9](?!\d)|\d(?:st|nd|rd|th)\b", re.I)         # 3 May and 21st May: a year would be 03, and is never 21st
_DAY_SLASH_MONTH = re.compile(r"\s*(\d{1,2})[/.](\d{1,2})\s*")                 # 01/03, and only under a heading that says it is a date: marks are written so too
_AND_THE_TIME = re.compile(r"^\s*(\S.*?),?\s+(?:at\s+)?([01]?\d|2[0-3]):([0-5]\d)(?::([0-5]\d))?\s*$")
_SAYS_WHEN_IT_WAS = re.compile(r"(?<![a-z])(?:date|day|when|on|visited|seen|dob)(?![a-z])", re.I)
_A_DAY_IN_FULL = re.compile(r"(0[1-9]|[12]\d|3[01])/(0[1-9]|1[0-2])")
_LONG_GAP = 60          # days with nothing in them, after which a list of dates may be said to begin


def _as_a_day(answers) -> bool:
    """25/03 and 02/04, each part of two figures and a month such as 03 among
    them, whatever the heading: marks are not written so. 08/09 and 09/10 are
    years that run from one to the next."""
    said = [_A_DAY_IN_FULL.fullmatch(str(a).strip()) for a in answers]
    return len(said) >= 5 and all(said) and any(m[2] < "10" for m in said) and any(m[1] > "12" for m in said) and not all(int(m[2]) == int(m[1]) + 1 for m in said)


def span_of(when: pd.Series) -> str:
    """5 October 2025 to 3 March 2026."""
    said = lambda d: f"{d.day} {d:%B %Y}"
    return f"{said(when.min())} to {said(when.max())}"


def day_of_no_year(said: str) -> tuple[int, int] | None:
    """The month and the day of 5 May, May 5 or 5/6, the day first in figures."""
    for form in (_DAY_AND_MONTH, _MONTH_AND_DAY, _DAY_SLASH_MONTH):
        if m := form.fullmatch(said):
            month, day = m.groups() if form is _MONTH_AND_DAY else m.groups()[::-1]
            return (int(month) if month.isdigit() else MONTHS.index(month.lower()) + 1), int(day)
    return None


def days_of_no_year(s: pd.Series, latest: int | None = None, today: dt.date | None = None, timed: bool = False) -> tuple[pd.Series, int] | None:
    """23-Apr, as Excel shows a date typed with no year: the dates, and the
    year of the last of them. Nothing says which it is, so it is the latest
    that puts none of them after today, or the one given. Where they run from
    October to March, with a long gap in the summer, they are over two years.
    timed: a time of day was beside each, so 23-Apr is no month of 2023."""
    have = s.dropna()
    if len(have) >= 3 and _AND_THE_TIME.match(str(have.iloc[0])):                       # 02/03 06:12
        parts = {x: _AND_THE_TIME.match(str(x)) for x in have.unique()}
        if not all(parts.values()) or len({m[1] for m in parts.values()}) < 2:
            return None
        found = days_of_no_year(pd.Series([m[1] for m in parts.values()], name="date"), latest, today, timed=True)
        if not found or not found[0].notna().all():
            return None
        made = {x: day + pd.Timedelta(hours=int(m[2]), minutes=int(m[3]), seconds=int(m[4] or 0)) for (x, m), day in zip(parts.items(), found[0])}
        return pd.to_datetime(s.astype("object").map(made)), found[1]
    if len(have) < 3:
        return None
    first, called = str(have.iloc[0]), str(s.name or "").replace("_", " ")
    form = next((x for x in (_DAY_AND_MONTH, _MONTH_AND_DAY) if x.fullmatch(first)), None)
    if form is None and _DAY_SLASH_MONTH.fullmatch(first) and (_SAYS_WHEN_IT_WAS.search(called) or _as_a_day(have.unique())):
        form = _DAY_SLASH_MONTH
    if form is None:
        return None
    read, turned = {}, form is _DAY_SLASH_MONTH and any((m := form.fullmatch(str(x))) and int(m[2]) > 12 for x in have.unique())          # 01/13 has its month first
    for said in have.unique():
        got = form.fullmatch(str(said))
        if not got:
            return None
        month, day = got.groups() if form is _MONTH_AND_DAY or turned else got.groups()[::-1]
        month, day = int(month) if month.isdigit() else MONTHS.index(month.lower()) + 1, int(day)
        if not 1 <= month <= 12 or not 1 <= day <= (31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)[month - 1]:
            return None
        read[said] = (month, day)
    days = {d for _, d in read.values()}
    sure = form is not _DAY_SLASH_MONTH and len(days) > 1 and any(_SURELY_A_DAY.search(str(x)) for x in read)
    if not timed and not sure and (len(days) < 5 or not any(d < 13 for d in days)):           # 23-Apr, 24-Apr and 25-May may be months of 2023 to 2025
        return None
    at = sorted({(dt.date(2000, *x) - dt.date(2000, 1, 1)).days for x in read.values()})
    gap, start = max(((b - a) % 366 or 366, b) for a, b in zip(at, [*at[1:], at[0]]))
    over = gap >= _LONG_GAP and start != at[0]
    before = lambda x: over and (dt.date(2000, *x) - dt.date(2000, 1, 1)).days >= start
    today = today or dt.date.today()
    for year in [latest] if latest else range(today.year, today.year - 8, -1):
        try:
            made = {said: dt.datetime(year - before(x), *x) for said, x in read.items()}
        except ValueError:                      # 29 February, in a year with none
            continue
        if latest or max(made.values()).date() <= today:
            return pd.to_datetime(s.astype("object").map(made)), year
    return None


_A_YEAR = re.compile(r"(?<!\d)(1[0-9]{3}|20\d\d)(?!\d)(?:/\d{1,2}(?![\d/]))?")
_YEAR_AT_END = re.compile(r"\d{1,2}([/.-])\d{1,2}\1(\d{2})")
_BESIDE_A_YEAR = re.compile(r"(?:(?<![a-z])(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)(?![a-z])|(?<!\d)\d{1,2}(?:st|nd|rd|th)?(?!\d)|spring|summer|autumn|fall|winter|christmas|easter|q[1-4]|early|mid|late|start|end|beginning|middle|about|abt|approx(?:imately)?|around|roughly|circa|ca|c|bef(?:ore)?|aft(?:er)?|since|in|of|the|or so|ish|probably|maybe|think|i|bapt?|born|est|s|[\s.,?~/()'\u2019-])", re.I)


def years_typed(answers) -> dict[str, float] | None:
    """Sept 2019, 01/09/2019, Spring 2022, 2018 and c. 1845 under one
    heading: the year is all that each of them says. None where they are all
    written alike, or where most have more to them than when it was."""
    answers = [a for a in answers if isinstance(a, str) and a.strip()]
    if len(answers) < 3 or not any(_A_YEAR.search(a) for a in answers[:10]):
        return None
    out, ways = {}, set()
    for a in answers:
        said = a.strip()
        if m := _YEAR_AT_END.fullmatch(said):
            year, rest = whole_year(m[2]), ""
        elif len(years := _A_YEAR.findall(said)) == 1:
            year, rest = int(years[0]), _A_YEAR.sub("", said)
        else:
            continue
        if not _BESIDE_A_YEAR.sub("", rest):
            out[a] = float(year)
            ways.add(re.sub(r"[a-z]+", "a", re.sub(r"\d+", "9", said.lower())))
    return out if len(out) >= 0.8 * len(answers) and len(ways) > 1 and len(set(out.values())) > 2 else None


MOST_WORDS = 5          # different things written where a date would be, before the column is one of remarks


def dates_beside_words(s: pd.Series) -> tuple[pd.Series, str, list[str]] | None:
    """Dates with a few words where some of them would be: when each book came
    back, or On loan. (The dates, which way round they were written as dates()
    says it, and the words, the commonest first.)"""
    have = s.dropna()
    first = [str(x) for x in have.iloc[:LOOK]]
    if len(have) < 6 or sum(bool(DATE.match(x)) for x in first) < 0.3 * len(first):
        return None
    have = have[have.map(lambda x: isinstance(x, str) and bool(x.strip()))]
    dated = have.map(lambda x: any(c.isdigit() for c in x)).astype(bool)
    words = have[~dated].map(lambda x: " ".join(x.split())).value_counts().index.tolist()
    if not 1 <= len(words) <= MOST_WORDS or dated.sum() < 5:
        return None
    made, way, lost = dates(have[dated])
    return None if made is None or lost else (made.reindex(s.index), way, words)


def _by_the_clock(when: pd.Series, n: int) -> str:
    """Which way round readings through the day were written, where nothing
    past the 12th says: one way they are a run of days, and the other the
    11th of every month and nothing between."""
    if n < 20 or (when == when.dt.normalize()).all():
        return ""

    def gaps(days: pd.Series) -> pd.Series:
        return pd.Series(days.dt.normalize().unique()).sort_values().diff().dropna().dt.days

    as_day, as_month = gaps(when), gaps(swap_day_and_month(when))
    if len(as_day) < 2 or len(as_month) < 2 or n < 3 * (len(as_day) + 1):
        return ""
    return "day" if as_day.max() <= 7 and as_month.min() >= 27 else "month" if as_month.max() <= 7 and as_day.min() >= 27 else ""


FIRST_DAY = pd.Timestamp(1899, 12, 30)      # what Excel counts its days from
_A_MOMENT = re.compile(r"(^|[^a-z])(time ?stamps?|date ?time|dates?|time|epoch|unix|created|updated|modified|submitted|started|ended|recorded|ts)($|[^a-z])", re.I)
_A_MONTH = re.compile(r"(^|[^a-z])(months?|yyyy ?mm|yr ?mo|year ?month|periods?|time ?period|dates?)($|[^a-z])", re.I)
_A_DATE = re.compile(r"(^|[^a-z])(dates?|dob)($|[^a-z])", re.I)


_FROM_ONE_TO = re.compile(r"^(\S.*?)(?:\s+(?:-|\u2013|\u2014|to|until|till)\s+|(?<=\d)\s?[\u2013-]\s?(?=\d{1,2}\s?(?:st|nd|rd|th)?\s[A-Za-z]|\d{1,2}/\d{1,2}/))(\S.*)$", re.I)
_MONTH_AND_YEAR = re.compile(r"^([A-Za-z]{3,9})\.?[\s'\u2019-]+(\d{4}|\d{2})$")
_DAY_AND_REST = re.compile(r"^(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?([A-Za-z]{3,9})\.?,?\s+(\d{4}|\d{2})$")


def two_dates(answers) -> dict[str, tuple[pd.Timestamp, pd.Timestamp]] | None:
    """Jan 22 - Feb 22, 01/03/2024 to 31/03/2024 and 3-9 March 2025: when each
    period began and ended. What the first leaves out is as in the second.
    One date alone among them, 4 Jan 2025, is a period of a day. None unless
    all are written so, and none ends before it begins."""
    answers = [a for a in answers if isinstance(a, str) and a.strip()]
    if len(answers) < 3 or not any(_FROM_ONE_TO.match(a.strip()) for a in answers[:20]):
        return None
    alone = lambda a: re.match(r"^((\S.*))$", a) if _DAY_AND_REST.match(a) else None
    parts = [_FROM_ONE_TO.match(a.strip()) or alone(a.strip()) for a in answers]
    if not all(parts) or 4 * sum(bool(_FROM_ONE_TO.match(a.strip())) for a in answers) < len(answers):
        return None

    def whole(said: str) -> str:
        m = _MONTH_AND_YEAR.match(said)
        return f"1 {m[1]} {whole_year(m[2])}" if m else said
    ends = [whole(m[2]) for m in parts]
    starts, borrowed = [], []
    for m, end in zip(parts, ends):
        start, after = m[1].strip(), _DAY_AND_REST.match(end)
        lent = bool(after) and not re.search(r"\d{4}|[a-z]\W+\d+$", start, re.I)
        if lent and (day := re.fullmatch(r"(\d{1,2})(?:st|nd|rd|th)?", start, re.I)):
            start = f"{day[1]} {after[2]} {after[3]}"
        elif lent and re.fullmatch(r"[A-Za-z]{3,9}\.?", start):
            start = f"1 {start.rstrip('.')} {after[3]}"
        elif lent:
            start = f"{start} {after[3]}"
        starts.append(whole(start))
        borrowed.append(lent)
    read, _, _ = dates(pd.Series([*starts, *ends]))
    if read is None or read.isna().any():
        return None
    out = {}
    for a, start, end, lent in zip(answers, read.iloc[:len(answers)], read.iloc[len(answers):], borrowed):
        if start > end and lent:                # 29 Dec - 4 Jan 2026
            start -= pd.DateOffset(years=1)
        if start > end:
            return None
        out[a] = (start, end)
    return out


def sheet_dates(s: pd.Series) -> tuple[pd.Series | None, str, list[str], bool]:
    """A sheet's column where only some of the cells are dates, as dates():
    the rest typed as text, left as the day's number, or a word such as TBC.
    None unless four in five of them are dates.

    The last says whether the cells that are dates had the day and month
    the wrong way round and were turned. Excel set to American dates takes
    05/03/2026 for 3 May and leaves 13/03/2026 as text, and so does Excel
    set to British ones the other way about. What is left behind is a column
    whose dates all have a day up to the 12th and whose text never does."""
    have = s.dropna()
    real = have[have.map(lambda v: isinstance(v, dt.date))]           # a datetime is one too
    typed = have[have.map(lambda v: isinstance(v, str))]
    days = have[have.map(lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and 10_000 <= v < 60_000)].astype("float64")
    if not len(real) or not len(typed) and not len(days):
        return None, "", [], False
    out = pd.Series(pd.NaT, index=s.index, dtype="datetime64[ns]")
    out[real.index] = pd.to_datetime(real, errors="coerce").astype("datetime64[ns]")
    out[days.index] = (FIRST_DAY + pd.to_timedelta(days, unit="D")).dt.round("s")
    way, turned = "", False
    if len(like := typed[typed.str.match(DATE)]):
        read, way, _ = dates(like)
        if read is None:
            return None, way, [], False
        out[like.index] = read
        at = out[real.index].dropna()
        turned = way in ("day", "month") and len(at) >= 6 and bool((at.dt.day <= 12).all()) and at.dt.day.nunique() >= 4 and bool((read.dropna().dt.day > 12).all())
        if turned:
            out[at.index] = swap_day_and_month(at)
        way = "mixed" if way == "either" else way
    if out.notna().sum() < 0.8 * len(have):
        return None, "", [], False
    return out, way, list(dict.fromkeys(str(v) for v in have[out[have.index].isna()])), turned


_BAND = re.compile(r"^\s*(\d+\s*(-|–|to)\s*\d+|\d+\s*\+|(under|over|less than|more than|up to|<|>|≤|≥)\s*\d+|\d+ (or|and) (more|over|under|less|above|below))\s*$", re.I)
_DAY_MONTH = re.compile(rf"^\s*(?:(\d{{1,2}})[- ]{_MONTH}|{_MONTH}[- ](\d{{1,2}}))\s*$", re.I)


def _may_be(day: int, month: int, year: int | None) -> list[tuple[int, int]]:
    """The bands a date may have been. 11-50 has no day 50, so Excel makes it
    November 1950: the first of a month may be a month and a year."""
    out = [(min(day, month), max(day, month))] if day <= 31 else []
    return [*out, (month, year)] if year is not None and year > month and (month, year) not in out else out


def _ends(band: str) -> tuple[float, float]:
    """The lowest and highest a band as written takes in."""
    at = [int(n) for n in re.findall(r"\d+", band)]
    if len(at) == 2:
        return at[0], at[1]
    return (-np.inf, at[0]) if re.search(r"under|less|up to|below|<|≤", band, re.I) else (at[0], np.inf)


def _in_a_row(bands: list[tuple[float, float]]) -> bool:
    """Whether no two bands take in the same number, unless one ends where the next begins."""
    bands = sorted(bands)
    return all(low <= high for low, high in bands) and all(a[1] <= b[0] and a != b for a, b in zip(bands, bands[1:]))


def bands_back(s: pd.Series) -> tuple[pd.Series, list[str]] | None:
    """Bands that Excel took for dates, as they were: 6-10 beside 11-20 and
    21+ comes as 6 October of this year, or as 06-Oct in a file it saved. A
    band goes up, so its lower end is the smaller of the two whichever way
    round Excel read them. Only where all of the rest are bands."""
    ways, bands, years = {}, [], {}             # what each may have been
    one = next((v for v in s if isinstance(v, (str, dt.date))), None)
    if one is None or isinstance(one, str) and not _DAY_MONTH.match(one) and not _BAND.match(one):          # most columns, told by one answer
        return None
    each = s.dropna().unique()
    if len(each) > 500:                 # no variable has so many bands: these are numbers to be known by, such as 7382-38
        return None
    for v in each:
        if isinstance(v, dt.datetime) and v.time() == dt.time() or type(v) is dt.date:
            ways[v] = _may_be(v.day, v.month, v.year % 100 if v.day == 1 else None)
            years[v] = v.year
        elif isinstance(v, str) and (m := _DAY_MONTH.match(v)):
            ways[v] = _may_be(int(m[1] or m[4]), MONTHS.index((m[2] or m[3]).lower()) + 1, int(m[4]) if m[4] else None)
        elif isinstance(v, str) and _BAND.match(v):
            bands.append(_ends(v))
        else:
            return None
    if not ways or not bands or len(ways) > 12 or np.prod([len(w) for w in ways.values()]) > 256:
        return None
    # Only the one reading that leaves no two bands over one another will do.
    fit = []
    for pairs in itertools.product(*ways.values()):
        typed = {years[v] for v, pair in zip(ways, pairs) if v in years and pair == ways[v][0]}         # a day and a month get the year they were typed in
        if len(typed) <= 1 and _in_a_row([*bands, *set(pairs)]):
            fit.append(pairs)
    if len(fit) != 1:
        return None
    back = {v: f"{low}-{high}" for v, (low, high) in zip(ways, fit[0])}
    return s.map(lambda v: back.get(v, v), na_action="ignore"), list(dict.fromkeys(back.values()))


def numbered_dates(name, s: pd.Series) -> pd.Series | None:
    """Dates held as numbers: 20260513, and Excel's own 46155 where the
    heading says that it is a date."""
    have = s.dropna()
    if len(have) and have.iloc[0] >= 9.4e8 and _A_MOMENT.search(str(name).replace("_", " ")) and (have % 1 == 0).all():          # what a sensor or a website counts: seconds since 1970, or thousandths of one
        parts = next((n for n in (1, 1_000, 1_000_000) if 9.4e8 * n <= have.min() and have.max() <= 2.3e9 * n), None)          # 1999 to 2042
        return pd.to_datetime((have // parts).astype("int64"), unit="s").astype("datetime64[ns]").reindex(s.index) if parts and have.nunique() >= 3 else None
    if not len(have) or have.iloc[0] < 7_306 or not (have % 1 == 0).all():           # most columns, told by one answer
        return None
    low, high = have.min(), have.max()
    if 1900_01 <= low and high <= 2099_12 and _A_MONTH.search(str(name).replace("_", " ")):          # 202203
        year, month = have // 100, have % 100
        if not month.between(1, 12).all() or have.nunique() < 3 or (month == (year + 1) % 100).all():          # 201011 and 201112 may be years, 2010/11 and 2011/12
            return None
        return pd.to_datetime(pd.DataFrame({"year": year, "month": month, "day": 1})).reindex(s.index)
    said = bool(_A_DATE.search(str(name).replace("_", " "))) and "to date" not in str(name).replace("_", " ").lower()
    if low >= 1900_01_01 and high <= 2099_12_31 and (said or have.nunique() >= 10):
        got = pd.to_datetime(have.astype("int64").astype("str"), format="%Y%m%d", errors="coerce")
        if got.notna().all():
            return got.reindex(s.index)
    if said and (got := in_six_or_eight(have)) is not None:
        return got.astype("datetime64[ns]").reindex(s.index)
    if low >= 1900_01_01 and high <= 2099_12_31 and (said or have.nunique() >= 10):
        return None
    return (FIRST_DAY + pd.to_timedelta(have, unit="D")).reindex(s.index) if said and low >= 7_306 and high <= 54_789 else None      # 1920 to 2049


def swap_day_and_month(s: pd.Series) -> pd.Series:
    """Every date with its day and month the other way round. Only for a
    column in which every day could be a month."""
    when = pd.to_datetime(s)
    turned = pd.to_datetime(pd.DataFrame({"year": when.dt.year, "month": when.dt.day, "day": when.dt.month}), errors="coerce")
    return turned + (when - when.dt.normalize())


def could_be_swapped(s: pd.Series) -> bool:
    have = pd.to_datetime(s).dropna()
    return bool(len(have)) and bool((have.dt.day <= 12).all()) and bool((have.dt.day != have.dt.month).any())


def _some(words: list[str], most: int = 3) -> str:
    shown = [f"“{w}”" for w in words[:most]]
    return ", ".join(shown) + (" and more" if len(words) > most else "")


def date_notes(told: dict[str, dict]) -> list[str]:
    """What to say of the columns of dates, from datasets.maybe_dates: each
    {"way": as dates() gives it, "lost": [...], "swap": could be swapped,
    "turned": read month first because the file's other dates are}."""
    out = []
    ways = {way: [f"“{n}”" for n, d in told.items() if d["way"] == way and (way != "either" or d["swap"] and not d.get("turned"))] for way in ("both", "month", "either", "mixed")}
    turned = [f"“{n}”" for n, d in told.items() if d.get("turned")]

    def names(some: list[str]) -> str:
        return ", ".join(some[:4]) + (f" and {len(some) - 4} more" if len(some) > 4 else "")

    if ways["both"]:
        out.append(f"Some dates in {names(ways['both'])} have the day first and some the month first, so they were left as text: a date such as 03/04/2026 could be either.")
    if ways["month"] or turned:
        out.append(f"Dates in {names(ways['month'] + turned)} have the month first, as American dates do, and were read that way.")
    if ways["either"]:
        out.append(f"Nothing in {names(ways['either'])} says whether the day or the month comes first. The dates were read as day first; Data check can swap them.")
    if ways["mixed"]:
        out.append(f"Some dates in {names(ways['mixed'])} do not say whether the day or the month comes first, and were read as day first. If that is wrong, put them right in the file and open it again.")
    if some := [f"“{n}”" for n, d in told.items() if d.get("excel")]:
        out.append(f"{names(some)} mixed dates with dates left as text, all of those with a day past the 12th. That is what Excel leaves when it takes the day for the month: 05/03/2026 becomes 3 May where it can, and 13/03/2026 stays text. The ones it had turned were turned back.")
    if some := [f"“{n}”" for n, d in told.items() if d.get("numbered")]:
        out.append(f"{names(some)} held {'its' if len(some) == 1 else 'their'} dates as numbers, such as {next(d['numbered'] for d in told.values() if d.get('numbered'))}, and {'was' if len(some) == 1 else 'were'} read as dates.")
    for n, d in told.items():
        if d.get("year"):
            out.append(f"The dates in “{n}” have no year. Their days of the week fit {d['year']}, so they were read as of then.")
        if d.get("bands"):
            one = len(d["bands"]) == 1
            out.append(f"{_some(d['bands'])} in “{n}” had become {'a date' if one else 'dates'}, as Excel makes of a band such as 6-10. {'It was' if one else 'They were'} put back.")
        if d["lost"]:
            one = len(d["lost"]) == 1
            out.append(f"{_some(d['lost'])} in “{n}” {'is not a date' if one else 'are not dates'}, so {'it counts' if one else 'they count'} as missing.")
    return out
