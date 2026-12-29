"""A data file as Tally keeps it: one Parquet file of the data and a
meta.json that says what each variable is.

meta.json:
  id, name, created_at, opened_at, changed_at, rows, bytes
  source      {"kind": "upload" | "copy" | "made", "file_name": ...}
  variables   [{name, label, type: number | text | date,
                measure: nominal | ordinal | scale,
                values: {"1": "Yes", ...}, missing: [98, 99],
                missing_range: [lo, hi] | null, decimals,
                stats: {valid, distinct, min, max}}]
  weight      a variable's name, or null
  filter      {"expr": "Age >= 18"} or null
  split       [variable names]
  sets        multiple response sets [{name, label, kind, vars, counted}]

The data itself never changes type behind the reader's back: a number column
is float64, a text column is text, a date column is datetime64. Codes that
stand for "missing" stay in the data as they were typed, and are set aside
only when an analysis reads the file (Dataset.frame).
"""

from __future__ import annotations

import csv
import hashlib
from collections import deque
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor
import datetime as dt
import io
import json
import keyword
import math
import mmap
import os
import re
import unicodedata
import secrets
import tempfile
import traceback
import zipfile
from dataclasses import dataclass, field
from typing import Callable
from pathlib import Path

import numpy as np
import pandas as pd

from . import amounts, layout, legend, memory, parted, published, readers, same_words, sheets, shown, textfiles
from .storage import Busy, now

UPLOAD_LIMIT = memory.upload_limit()     # set from this computer's memory (memory.py)
# Cases to a block in the stored file. The Data view shows a hundred cases at
# a time, and read_window opens only the blocks those cases are in, so a look
# at the data costs the same in a file of a million cases as in one of a
# thousand.
ROW_GROUP = 20_000
MAX_VARIABLES = 5000
MOST_MISSING = readers.MOST_MISSING     # codes a variable can have for "missing"
OPENS = ("Tally opens CSV, Excel (.xlsx, .xls), OpenDocument (.ods), SPSS (.sav, .zsav, .por), jamovi (.omv), Stata (.dta), "
         "SAS (.sas7bdat, .xpt), R (.rds, .RData), Parquet, JSON and SQLite (.sqlite, .db) files, a .zip file holding one of these, and Fairfold's warehouse snapshot (.sql).")
ID_RE = re.compile(r"^[A-Za-z0-9_-]{22}$")
TAG_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
UNDO_RE = re.compile(r"^\d{6}\.json$")
UNDO_LEVELS = 20                    # changes Undo can take back
UNDO_BYTES = 2 * 1024 ** 3          # and at most this much earlier data kept on disk for it
NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
SPSS_WORDS = {"ALL", "AND", "BY", "EQ", "GE", "GT", "LE", "LT", "NE", "NOT", "OR", "TO", "WITH"}          # no name in SPSS: a variable called To is To_ there (spss.py)
MEASURES = ("nominal", "ordinal", "scale")
FILE_TYPES = {
    "csv": "CSV", "tsv": "tab-separated text", "txt": "text", "xlsx": "Excel", "xlsm": "Excel", "xls": "Excel", "xlsb": "Excel",
    "sav": "SPSS", "zsav": "SPSS", "por": "SPSS portable", "omv": "jamovi", "dta": "Stata",
    "sas7bdat": "SAS", "xpt": "SAS transport", "parquet": "Parquet",
    "ods": "OpenDocument spreadsheet", "json": "JSON", "jsonl": "JSON Lines", "ndjson": "JSON Lines",
    "sql": "Fairfold snapshot", "rds": "R", "rdata": "R", "rda": "R",
    "sqlite": "SQLite database", "sqlite3": "SQLite database", "db": "SQLite database", "db3": "SQLite database",
    "zip": "zip",
}


def raised_at(e: BaseException) -> str:
    """Where an error came from: the last few steps inside this code, as
    file:line (function), innermost first."""
    frames = traceback.extract_tb(e.__traceback__)
    ours = [f for f in frames if "/engine/" in f.filename.replace("\\", "/")] or list(frames)
    return " < ".join(f"{os.path.basename(f.filename)}:{f.lineno} ({f.name})" for f in reversed(ours[-4:])) or "an unknown place"


class Problem(Exception):
    """Something the person can put right; the message is shown as it is."""

    def __init__(self, message: str, status: int = 400, **extra):
        super().__init__(message)
        self.status = status
        self.extra = extra


def iso(t: dt.datetime | None = None) -> str:
    return (t or now()).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(s: str) -> dt.datetime:
    return dt.datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)


def new_id() -> str:
    return secrets.token_urlsafe(16)


def clean_name(text: str, limit: int = 120) -> str:
    text = re.sub(r"[\x00-\x1f\x7f]+", " ", str(text or ""))
    return re.sub(r"\s+", " ", text).strip()[:limit]


# Letters that do not come apart into a plain letter and an accent, and the plain letters that stand for them.
PLAIN_LETTERS = str.maketrans({"ø": "o", "Ø": "O", "ł": "l", "Ł": "L", "ß": "ss", "æ": "ae", "Æ": "AE", "œ": "oe", "Œ": "OE",
                               "đ": "d", "Đ": "D", "ð": "d", "Ð": "D", "þ": "th", "Þ": "Th", "ı": "i"})


def plain_letters(text: str) -> str:
    """Accents taken off: Région is Region, Ålesund is Alesund, Øre is Ore."""
    folded = unicodedata.normalize("NFKD", str(text).translate(PLAIN_LETTERS))
    return "".join(c for c in folded if not unicodedata.combining(c))


def safe_var_name(raw: str, taken: set[str]) -> str:
    """A name an expression can use: letters, digits and underscores, with
    accented letters given without their accents. A name that ends in an
    underscore already is one, so q1_ stays apart from q1; To_ is To, back
    from SPSS."""
    raw = str(raw).strip()
    name = (raw.lstrip("_") if NAME_RE.match(raw) and raw[:-1].upper() not in SPSS_WORDS else re.sub(r"[^A-Za-z0-9_]+", "_", plain_letters(raw)).strip("_")) or "var"
    if name[0].isdigit():
        name = "v" + name
    if keyword.iskeyword(name) or name.lower() in ("and", "or", "not", "if", "in", "true", "false", "missing"):
        name += "_"
    name = name[:60]
    base, n = name, 2
    while name.lower() in taken:
        name = f"{base}_{n}"
        n += 1
    taken.add(name.lower())
    return name


# ---------------------------------------------------------------- values

def read_sent(raw: bytes | str):
    """JSON sent by the page or an assistant. Half a character, which text
    cut in the middle of an emoji leaves (\\ud83d), can be written nowhere,
    so it is read as a question mark."""
    text = raw.decode("utf-8-sig") if isinstance(raw, bytes) else raw
    got = json.loads(text)
    if "\\ud" in text or "\\uD" in text:
        got = json.loads(json.dumps(got, ensure_ascii=False).encode("utf-8", "replace"))
    return got


def json_value(v):
    """One cell as JSON: a number, a string or null."""
    if v is None or v is pd.NaT:
        return None
    if isinstance(v, (float, np.floating)):
        return None if (math.isnan(v) or math.isinf(v)) else float(v)
    if isinstance(v, (bool, np.bool_)):
        return bool(v)
    if isinstance(v, (int, np.integer)):
        return int(v)
    if isinstance(v, (pd.Timestamp, dt.datetime, np.datetime64)):
        t = pd.Timestamp(v)
        return None if pd.isna(t) else (t.strftime("%Y-%m-%d") if t == t.normalize() else t.strftime("%Y-%m-%d %H:%M:%S"))
    if isinstance(v, dt.date):
        return v.isoformat()
    try:
        if pd.isna(v):
            return None
    except (TypeError, ValueError):
        pass
    return str(v)


def text_key(value) -> str:
    """How two spellings of one answer are matched: "Male", "male " and
    " MALE" are the same answer."""
    return " ".join(str(value).split()).casefold()


# A letter for a word, beside the word itself: a column with M, F and Female in it.
_IN_SHORT = ({"m": "male", "f": "female"}, {"y": "yes", "n": "no"}, {"t": "true", "f": "false"}, {"n": "north", "s": "south", "e": "east", "w": "west"},
             {"s": "small", "m": "medium", "l": "large"}, {"l": "low", "m": "medium", "h": "high"})
_MARKS = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"'})
_JOINED = re.compile(r"(?<=[^\W\d_])\s*[-‐‑–]\s*(?=[^\W\d_])")


_ABBREVIATED = re.compile(r"(?<=[^\W\d_])\.(?=\s)")


_LETTERS = re.compile(r"^(?:[^\W\d_]\. ?)+[^\W\d_]$")                 # h.r, once the last point is off
_COMPANY = re.compile(r"^(.*\S),? (ltd|limited|plc|p\.l\.c|llp|llc|inc|incorporated)$")
_SAME_COMPANY = {"limited": "ltd", "p.l.c": "plc", "incorporated": "inc"}
_INITIALS = re.compile(r"^[A-Z]{2,5}$")
_NO_INITIALS = {"no", "ok", "na", "none", "yes", "high", "low", "true", "mixed", "other", "male"}          # words in capitals


# Words cut short, which are the whole word only where some other answer spells it out: High St beside High Street.
_CUT_SHORT = {
    "v": "very", "str": "strongly", "s": "strongly", "dissat": "dissatisfied", "sat": "satisfied", "ext": "extremely", "st": "street", "rd": "road", "ave": "avenue", "dept": "department", "univ": "university", "uni": "university",
    "mgr": "manager", "mgmt": "management", "asst": "assistant", "sr": "senior", "snr": "senior", "jr": "junior", "jnr": "junior", "govt": "government", "gov't": "government", "admin": "administration", "intl": "international", "hosp": "hospital",
    "sch": "school", "coll": "college", "eng": "engineering", "tech": "technology", "approx": "approximately", "temp": "temporary", "perm": "permanent", "max": "maximum", "min": "minimum",
}


def _spelt_out(k: str) -> str:
    return " ".join(_CUT_SHORT.get(w, w) for w in k.split())


_APART = re.compile(r"^(\d+(?:\.\d+)?) ([a-z°%]{1,5})$")               # 23 L beside 23L


def _same_in_short(out: dict[str, str]) -> dict[str, str]:
    """Acme beside Acme Ltd, Red Lion beside The Red Lion, and HR beside
    Human Resources, where only one of the answers can be meant."""
    held, same = set(out.values()), {}
    same |= {k: shut for k in held if (m := _APART.match(k)) and (shut := m[1] + m[2]) in held}
    same |= {k: calm for k in held if k[-1:] == "!" and (calm := k.rstrip(" !")) in held}              # Yes! beside yes
    companies: dict[str, set[str]] = {}
    for k in held:
        if m := _COMPANY.match(k):
            companies.setdefault(m[1], set()).add(k)
        if k.startswith("the ") and k[4:] in held:
            same[k] = k[4:]
    if any(w in _CUT_SHORT for k in held for w in k.split()):
        same |= {k: whole for k in held if (whole := _spelt_out(k)) != k and whole in held}
    same |= {bare: next(iter(full)) for bare, full in companies.items() if bare in held and len(full) == 1}
    short = {k for a, k in out.items() if _INITIALS.match(str(a).strip().replace(".", "")) and k not in _NO_INITIALS}
    if short:
        stand: dict[str, set[str]] = {}
        for k in held:
            words = re.findall(r"[^\W\d_]+", k)
            if len(words) > 1:
                for said in {"".join(w[0] for w in words), "".join(w[0] for w in words if w not in ("and", "of", "the", "for", "in"))}:
                    stand.setdefault(said, set()).add(k)
        same |= {k: next(iter(stand[k])) for k in short if k not in same and len(stand.get(k, ())) == 1}
    return same


_A_WHOLE_POSTCODE = re.compile(r"[a-z]{1,2}\d[a-z\d]? ?\d[a-z]{2}$")


def one_answer(answers) -> dict[str, str]:
    """What each spelling of an answer is an instance of, by which those that
    are one answer are brought together: "Male" and " MALE", "part-time" and
    "Part time", "Yes." and "yes", "Health & Safety" and "Health and
    Safety", and M beside Male, where no other letter stands for a word.
    So are Acme and Acme Ltd, High St and High Street, or HR and Human
    Resources (_same_in_short), and Tues and Tuesday (same_words.py)."""
    out = {}
    for a in answers:
        key = text_key(a)
        plain = _JOINED.sub(" ", key.translate(_MARKS).replace("&", " and ")) if not key.isalnum() else key
        plain = " ".join(_ABBREVIATED.sub("", plain).split())           # J. Smith and J Smith, St. Mary's and St Mary's
        plain = plain.rstrip(".,;")
        if _LETTERS.match(plain):
            plain = re.sub(r"[. ]", "", plain)
        if m := _COMPANY.match(plain):
            plain = f"{m[1].rstrip(',')} {_SAME_COMPANY.get(m[2], m[2])}"
        if _A_WHOLE_POSTCODE.match(plain):              # LS62AB and ls6 2ab
            plain = plain.replace(" ", "")
        out[a] = plain or key
    same = _same_in_short(out)
    out = {a: same.get(same.get(k, k), same.get(k, k)) for a, k in out.items()} if same else out
    if same := same_words.meant(set(out.values())):
        out = {a: same.get(k, k) for a, k in out.items()}
    held = set(out.values())
    letters = {k for k in held if len(k) == 1 and k.isalpha()}
    for short in _IN_SHORT:
        if letters and letters <= short.keys() and any(short[x] in held for x in letters):
            return {a: short.get(k, k) for a, k in out.items()}
    return out


def best_spelling(cases: dict[str, int]) -> dict[str, str]:
    """The spelling to keep for each, given how many cases have each: the
    commonest, or the words where some have only their first letters. Of two as common,
    the first in the alphabet. Beside Priya and Jo, Sam is kept and not sam,
    whichever is the commonest."""
    keys = one_answer(cases)
    times: dict[str, dict[str, int]] = {}
    for a, n in cases.items():
        neat = " ".join(str(a).split())
        by = times.setdefault(keys[a], {})
        by[neat] = by.get(neat, 0) + int(n)
    usual = {k: max(by, key=by.get) for k, by in times.items()}
    apart = {k for k, x in usual.items() if x[:1].isupper() and not x.isupper()}
    small = {k for k, x in usual.items() if x[:1].islower()}
    named = lambda k: len(apart - {k}) > 1 and not small - {k}                 # every other answer begins with a capital
    best = {k: min(by, key=lambda x: (named(k) and x[:1].islower() and any(o != x and o.casefold() == x.casefold() for o in by), x[-1:] == "!" and k[-1:] != "!", len(x) == 1 and len(k) > 1 or len(k) - len(x) > 2, x.lower() in same_words.IN_WORDS and x.lower() != k, -by[x], x)) for k, by in times.items()}
    best = same_words.all_in_full(best, cases)
    return {a: best[k] for a, k in keys.items()}


def code_key(v) -> str:
    """How a value is written as a key of a variable's value labels."""
    if isinstance(v, (float, np.floating)) and float(v).is_integer():
        return str(int(v))
    if isinstance(v, (int, np.integer)):
        return str(int(v))
    return str(v)


def var_type(series: pd.Series) -> str:
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
        return "number"
    return "text"


def tidy_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Every column as one of the three kinds the engine keeps, with the
    rows numbered from 0 again (a frame that has lost rows keeps its old
    row numbers, and they must not line the columns up wrongly)."""
    df = df.reset_index(drop=True)
    out = {}
    for col in df.columns:
        s = df[col]
        if pd.api.types.is_bool_dtype(s):
            s = s.astype("float64")
        elif pd.api.types.is_datetime64_any_dtype(s):
            s = pd.to_datetime(s).dt.tz_localize(None) if getattr(s.dt, "tz", None) is not None else s
        elif pd.api.types.is_integer_dtype(s) and len(s) and s.notna().any() and max(abs(int(s.min())), abs(int(s.max()))) > textfiles.WHOLE:
            # An ID too long to hold as a number: two of them would become the same one.
            s = s.astype("Int64" if int(s.max()) < 2 ** 63 else "UInt64").astype("str").where(s.notna(), None)
        elif pd.api.types.is_numeric_dtype(s):
            s = pd.to_numeric(s, errors="coerce").astype("float64")
            s = s.mask(np.isinf(s)) if np.isinf(s.to_numpy()).any() else s
        elif isinstance(s.dtype, pd.CategoricalDtype):
            s = s.astype("str").where(s.notna(), None)
        elif (kinds := pd.api.types.infer_dtype(s, skipna=True)) == "string":
            # Text and nothing else, the usual case: the same as the general
            # way below, done on the whole column at once (a million cases
            # took seconds a column the other way).
            # Kept as pandas' own text type, as the stored file reads back,
            # not as one Python object a value: a column of a million
            # answers takes tens of megabytes rather than hundreds.
            s = s.astype("str")
            if (bare := s.str.strip().eq("").fillna(False).to_numpy(dtype=bool)).any():
                s = s.where(~bare)
        else:
            if kinds == "boolean" and s.notna().any():          # yes and no with a gap, as one without a gap is read above
                s = s.astype("float64")
            elif s.map(lambda v: isinstance(v, (dt.date, dt.datetime, pd.Timestamp)) or v is None or (isinstance(v, float) and math.isnan(v))).all() and s.notna().any():
                s = pd.to_datetime(s, errors="coerce")
            else:
                s = s.map(lambda v: None if v is None or (isinstance(v, float) and math.isnan(v)) else str(v)).astype("object")
                s = s.where(s.map(lambda v: isinstance(v, str) and v.strip() != ""), None)
        out[col] = s
    return pd.DataFrame(out, index=pd.RangeIndex(len(df)))


def without_codes(series: pd.Series, known: dict) -> pd.Series:
    """A number column less its missing codes, so that "9 = Refused" does not
    make a yes or no question look like one with three answers."""
    out = series
    codes = [c for c in (known.get("missing") or []) if isinstance(c, (int, float))]
    if codes:
        out = out[~out.isin(codes)]
    span = known.get("missing_range")
    if span and len(span) == 2:
        lo, hi = span
        gone = pd.Series(True, index=out.index)
        if lo is not None:
            gone &= out >= lo
        if hi is not None:
            gone &= out <= hi
        if lo is not None or hi is not None:
            out = out[~gone]
    return out


def answers_named(var: dict) -> int:
    """How many of a number variable's labels name an answer, not a reason for having none."""
    codes = pd.to_numeric(pd.Series(list(var.get("values") or {}), dtype="object"), errors="coerce").dropna()
    return len(without_codes(codes, var)) if len(codes) else 0


_CODED = re.compile(r"(^|[^a-z])(ids?|codes?|no|nr|num|number|ref|year|yr|date|class|grade|level|group|type|category|zone|sic|soc)([^a-z]|$)", re.I)


_OUT_OF = re.compile(r"(?:(?<!\d)/|\bout of )\s*(?:[2-9]\d|\d{3})\s*[)\]]?\s*$", re.I)         # a mark: Pre-test /20, Score (out of 100)
_A_QUESTIONS_MARK = re.compile(r"^\W*(?:q|qu|question|part|section|task|item|paper|test|quiz|homework|hw|assignment|exercise|essay)s?[ .]*\d.*(?:(?<!\d)/|\bout of )\s*\d+\s*[)\]]?\s*$", re.I | re.M)       # Q1a (out of 2)
_SO_FAR = re.compile(r"\b(travel(led)?|trip|journey|driven|claimed)\b.*\b(miles|km|kilomet(re|er)s)\b|\b(miles|km|kilomet(re|er)s) (travel(led)?|driven|claimed)\b", re.I)
_ADDED = re.compile(r"\b(grand |sub ?)?totals?\b|\b(sum|score)\b", re.I)
_HOW_MANY_LIVE = re.compile(r"\bpopulation\b|\b(?:person|patient|bed)[- _]*(?:years?|days?)\b", re.I)          # however few places there are, and however round the figures


# What a number under it can only be the name of, once the same one comes back
_WHICH_ONE = re.compile(r"(?:the )?(?:hospital|clinic|cent(?:re|er)|site|region|county|country|district|province|village|teacher|doctor|surgeon|interviewer|rater|judge|operator|machine|litter|store|shop|branch|department|dept|depot|warehouse|supplier|vendor|route|(?:cost|profit) cent(?:re|er)|(?:(?:gl|g/l|general ledger|ledger|nominal) )?account|nominal|cluster|psu|strat(?:um|a)|cohort|team|lab|laboratory|study|trial|(?:polling )?station|(?:record|event|transaction|entry|row|message|vehicle|sensor|species|test|account|product|property) type|ward|constituency|(?:(?:state|county|country|region|area) )?fips)(?: ?(?:code|id|no|number))?", re.I)
_OR_HOW_MANY = re.compile(r"(?:the )?(?:school|family)(?: ?(?:code|id|no|number))?", re.I)              # 12 years at school, and a family of five


_PLACED = re.compile(r"(?:(?:overall|final|finishing|finish|league|race) )?(?:place|position|rank|ranking)", re.I)


def is_a_place(var: dict) -> bool:
    """Whether a variable says who came first, second and third, so that the lowest is the best."""
    ends = var.get("stats") or {}
    return var["type"] == "number" and ends.get("min") == 1 and ends.get("distinct", 0) > 10 and not var.get("values") and bool(_PLACED.fullmatch(str(var.get("label") or var["name"]).replace("_", " ").strip()))


_SO_MANY_CASES = re.compile(r"(?<!per )\b(cases|near misses|infections|errors|incidents|complaints|deaths|falls|admissions|referrals|absences|accidents|breaches|rejects|failures|defects)\s*$", re.I | re.M)


def _steps(valid: pd.Series) -> bool:
    """Whether numbers go up in even steps or by doubling, as doses and the
    tens of an age do: 10, 20 and 40, or 1, 2, 4 and 8."""
    at = np.unique(valid.to_numpy(dtype="float64"))
    return int(np.gcd.reduce(at.astype("int64"))) >= 5 and at.max() <= 1000 or bool(at[0] > 0 and np.allclose(at[1:] / at[:-1], at[1] / at[0]))


_WAS_PAID = re.compile(r"[£$€]|(?<![a-z])(?:charged?|fees?|fares?|prices?|costs?|paid|payments?|amount|total|spen[dt]|bill|invoiced?|wages?|earned|takings?)(?![a-z])", re.I)


def a_questions_mark(said: str) -> bool:
    """Whether this is what a question of a test was marked at: Q1a (out of 2). said: its name and label."""
    return bool(_A_QUESTIONS_MARK.search(said.replace("_", " ")))


def guess_measure(series: pd.Series, kind: str, labelled: int, distinct: int | None = None, said: str = "") -> str:
    """labelled: how many answers have a label. An income with a word for its
    top code alone, or an age with "90 or over", is still a number.
    distinct: the series' number of different values, when already
    counted (column_stats does), so a large file is not counted twice.
    said: its name and label. £5, £10 and £20 are few, and money all the same, as 5% and 20% are shares;
    1 to 6 under a heading that says money are the codes of its bands.
    Nights and Number of children are counts, however few there are."""
    if kind == "text":
        return "nominal"
    if kind == "date":
        return "scale"
    valid = series.dropna()
    distinct = valid.nunique() if distinct is None else distinct
    if distinct >= 2 and not labelled and a_questions_mark(said):
        return "scale"
    if distinct > 2 and not labelled and (_OUT_OF.search(said) and valid.max() > 5 or _HOW_MANY_LIVE.search(said) and valid.max() > 100):
        return "scale"
    whole = bool(len(valid)) and bool(np.all(np.mod(valid.to_numpy(dtype="float64"), 1) == 0))
    apart = distinct == len(valid) == 2 and not labelled and (valid.abs().max() > 10 or not whole) and not (whole and valid.max() - valid.min() == 1) and not (whole and valid.min() >= 1900 and valid.max() <= 2100)
    if distinct == 2 and not labelled and not whole and valid.min() >= 1 and _WAS_PAID.search(said.replace("_", " ")):
        return "scale"                  # 27.50 for the morning and 55.00 for the day, which are to be added up
    if 1 <= distinct <= 2 and not labelled and whole and valid.min() > 1 and valid.max() >= 10 and valid.max() - valid.min() != 1 and textfiles.amounts_to_add(said) and not _CODED.search(said.replace("_", " ")):
        return "scale"                  # parking fines of 50 and 70, and a wage of 2,100 every month
    if distinct <= 2 and not (apart and not _CODED.search(said.replace("_", " "))):               # the visitors of version A and of version B are numbers
        return "nominal"
    if whole and (valid.min() > 0 or valid.min() == 0 and re.search(r"[ _]type\s*$", said, re.I | re.M)) and any(_WHICH_ONE.fullmatch(line.strip()) or valid.max() > 25 and _OR_HOW_MANY.fullmatch(line.strip()) for line in said.replace("_", " ").splitlines()) \
            and (labelled >= distinct / 2 or len(valid) >= (2 if valid.max() - valid.min() < 3 * distinct else 5) * distinct):
        if not labelled and distinct > 2 and re.search(r"\btrial\b", said.replace("_", " "), re.I) and (valid.diff().iloc[1:] == 1).mean() > 0.8:
            return "scale" if distinct > 10 else "ordinal"          # trial 1 to 30 of each person in turn: how far in it was, and not which study
        return "nominal"                # school 1 to 65, each with its pupils, or 1 for North: a name, however it is written
    if labelled and distinct <= 12:
        return "ordinal"
    if labelled >= distinct / 2:
        return "nominal"
    if whole and distinct > 10 and valid.min() == 1 and valid.max() <= len(valid) and any(_PLACED.fullmatch(line.strip()) for line in said.replace("_", " ").splitlines()):
        return "ordinal"                # 1st, 2nd and 3rd say who beat whom, and not by how much
    if whole and not labelled and distinct > (2 if re.search(r"\bvariance\b", said, re.I) else 5) and valid.min() < 0 < valid.max() and re.search(r"\b(?:points|variance|differences?|diff|discrepanc(?:y|ies)|adjustments?|over/short)\b", said.replace("_", " "), re.I):
        return "scale"                  # given and taken away, and to be added up
    in_a_row = whole and valid.max() - valid.min() + 1 <= distinct * (1.5 if valid.min() in (0, 1) else 1) or whole and valid.min() >= 1900 and valid.max() <= 2100
    if whole and valid.max() > 10 and distinct >= 0.7 * len(valid) and not in_a_row and not _CODED.search(said.replace("_", " ")):
        return "scale"                  # what ten things cost, or how many live in five towns: hardly two the same, and no codes
    if whole and valid.max() > 10 and distinct >= max(5, 0.4 * len(valid)) and not labelled and not in_a_row and not (valid.min() >= 1900 and valid.max() <= 2100) and not _CODED.search(said.replace("_", " ")) and not _steps(valid):
        return "scale"                  # cars in each of sixteen hours: 21, 24, 24, 25, 32
    if whole and valid.max() > 10 and distinct >= 5 and not labelled and _SO_MANY_CASES.search(said.replace("_", " ")):
        return "scale"                  # C. diff cases and near misses, a row for each quarter
    if whole and valid.max() > 20 and distinct >= 5 and not in_a_row and _ADDED.search(said.replace("_", " ")):
        return "scale"                  # the totals of fourteen teams in a quiz
    if distinct >= 4 and not labelled and _SO_FAR.search(said.replace("_", " ")):
        return "scale"                  # the miles of each trip, a few of them again and again
    if whole and distinct <= 10 and not textfiles.a_count(said) and (valid.max() <= 10 or not re.search("[£$€%]", said) and not textfiles.amounts_to_add(said)):
        return "ordinal"
    return "scale"


FEW = 40        # a number column with no more different values than this has them kept, to count its answers


def count_answers(var: dict) -> None:
    """Note how many different answers a number variable has: its different
    values less the ones that stand for no answer. The values are kept from
    when the column was saved, so this holds when only the description
    changes and the data is not read."""
    stats = var.get("stats") or {}
    stats.pop("answers", None)
    stats.pop("said", None)             # what it had to say of other codes (Files.count_said)
    if "few" in stats:
        stats["answers"] = len(without_codes(pd.Series(stats["few"], dtype="float64"), var))


def says(var: dict, series: pd.Series) -> None:
    """Note a variable's counts less every case it sets as missing, which is
    what people are shown and what every analysis uses (#393). The plain
    counts stay beside them, for the checks that ask what is in the file."""
    if var.get("stats") is not None and (var.get("missing") or var.get("missing_range")):
        told = column_stats(series[~missing_mask(series, var)], var["type"])
        var["stats"]["said"] = {k: v for k, v in told.items() if k != "few"}


def column_stats(series: pd.Series, kind: str) -> dict:
    valid = series.dropna()
    different = valid.unique()
    out = {"valid": int(len(valid)), "distinct": len(different)}
    if kind == "number" and len(valid):
        out["min"] = json_value(different.min())
        out["max"] = json_value(different.max())
        if out["distinct"] <= FEW:
            out["few"] = [json_value(x) for x in sorted(different)]
    elif kind == "date" and len(valid):
        out["min"] = json_value(valid.min())
        out["max"] = json_value(valid.max())
    return out


MOST_PLACES = 6         # as a map reference has them; past that, figures are cut to what tells them apart


def guess_decimals(series: pd.Series) -> int:
    """How many decimal places a number is shown with: all that it was
    written with, so 5,000.25 is not shown as 5,000.2. One worked out to
    sixteen places gets three, or what a small share needs (0.00231)."""
    valid = series.dropna()
    if not len(valid):
        return 0
    sample = valid.iloc[: 2000].to_numpy(dtype="float64")
    sample = sample[np.isfinite(sample)]
    if np.all(np.mod(sample, 1) == 0):
        return 0
    size = np.abs(sample)
    near = size * (1e-7 if single_precision(sample) else 1e-12) + 1e-12
    for d in range(1, MOST_PLACES + 1):
        if np.all(np.abs(sample - np.round(sample, d)) <= near):
            return d
    usual = float(np.median(size[size > 0]))
    return max(3, min(10, 2 - math.floor(math.log10(usual))))


def single_precision(x: np.ndarray) -> bool:
    """Whether every number is one that single precision can hold, as Stata's
    float does and an average or a measurement kept in full does not. Written
    out to 15 figures by R they are off by as much as that, and no more."""
    with np.errstate(over="ignore", invalid="ignore"):
        return bool(np.all(np.abs(x.astype("float32").astype("float64") - x) <= 1e-14 * np.abs(x)))


def shown_short(s: pd.Series, known: dict) -> pd.Series:
    """0.1 where a file that keeps numbers in single precision has
    0.10000000149011612. Nothing is lost, as either is held as the same
    number there, and a filter for 0.1 or a group of that name then works."""
    if s.dtype != "float64" or any("." in str(c) for c in [*(known.get("values") or {}), *(known.get("missing") or []), *(known.get("missing_range") or [])] if not str(c).endswith(".0")):
        return s
    x = s.to_numpy()
    few = x[:200][np.isfinite(x[:200])]
    if not single_precision(few):
        return s
    held = x[np.isfinite(x)]
    if not len(held) or np.all(held == np.trunc(held)) or np.abs(held).max() >= 1e6 or not single_precision(held):
        return s
    for d in range(1, MOST_PLACES + 1):
        if 10.0 ** -d < 1e-6 * np.abs(held).max():          # so many places would give back any number at all
            return s
        short = np.round(held, d)
        if np.array_equal(short.astype("float32"), held.astype("float32")):
            if np.array_equal(short, held):
                return s
            out = x.copy()
            out[np.isfinite(x)] = short
            return pd.Series(out, index=s.index, name=s.name)
    return s


def without_noise(df: pd.DataFrame, info: dict) -> pd.DataFrame:
    for n in df.columns:
        s = df[n]
        if (short := shown_short(s, info[n])) is not s:
            df[n] = short
    return df


_ITS_FIGURE = re.compile(r"\d[\d.,]*(?:\s?(?:-|\u2013|to)\s?\d[\d.,]*)?\+?")


def _as_the_rest_of_them(variables: list[dict]) -> None:
    """R 250 Hz, with nine different answers, is a number as much as R 4000 Hz
    is, with twenty: what is headed alike but for its figure is measured alike,
    where most of it is plainly numbers, or some and it goes past 10, as no rating does."""
    alike: dict[str, list[dict]] = {}
    for v in variables:
        if v["type"] == "number" and not v["values"] and (kind := _ITS_FIGURE.sub("#", said := (v["label"] or v["name"]).replace("_", " "))) != said and sum(c.isalpha() for c in kind) > 1:           # X1 to X5 may be five unlike things
            alike.setdefault(kind, []).append(v)
    for them in alike.values():
        sure = sum(v["measure"] == "scale" for v in them)
        for v in them:
            if len(them) >= 3 and v["measure"] == "ordinal" and (sure > len(them) / 2 or sure >= len(them) / 4 and (v["stats"].get("max") or 0) > 10):
                v["measure"] = "scale"
    # Inherent score from 1 to 25, and Residual score of which there are but eight different ones: one is no more a set of groups than the other
    plain = [v for v in variables if v["type"] == "number" and not v["values"]]
    amounts = {less for v in plain if v["measure"] == "scale" for less in _less_a_word(v)}
    for v in plain:
        if v["measure"] == "ordinal" and (v["stats"].get("max") or 0) > 5 and not amounts.isdisjoint(_less_a_word(v)):
            v["measure"] = "scale"


def _less_a_word(v: dict) -> set[tuple]:
    """A name of two words or more, with each of them left out in turn: Inherent score is "... score" and "inherent ..."."""
    words = re.findall(r"\w+", re.sub(r"(?<=[a-z])(?=[A-Z])", " ", v.get("label") or v["name"]).replace("_", " ").lower())
    return {(*words[:i], None, *words[i + 1:]) for i in range(len(words))} if len(words) > 1 else set()


def but_one_word(a: dict, b: dict) -> bool:
    """Whether two names are alike but for one word: Inherent score and Residual score, Score before and Score after."""
    return len(_less_a_word(a) & _less_a_word(b)) == 1


def _seen_together(variables: list[dict], known: dict, read: Callable) -> None:
    """What only the whole file can say of a variable, once all of it is
    described: that it is measured as others named like it are, or says which
    of them. A file is described a few columns at a time, and those alike may
    lie either side of the join. read(name) gives a variable's values."""
    free = [v for v in variables if known.get(v["name"], {}).get("measure") not in MEASURES]
    _named_by_its_number(variables, free, read)
    _as_the_rest_of_them(free)


def _named_by_its_number(variables: list[dict], asked: list[dict], read: Callable) -> None:
    """Preferred: 507, beside Sample 214, Sample 507 and Sample 839. It says
    which of those columns, by the number that a taster is given to go by."""
    for v in asked:
        if v["type"] != "number" or v["values"] or not 2 <= (v["stats"].get("distinct") or 0) <= 12 or not 100 <= (v["stats"].get("min") or 0) <= (v["stats"].get("max") or 0) < 1900:
            continue
        found = {}
        for x in sorted(read(v["name"]).dropna().unique()):
            said = [w["label"] or w["name"] for w in variables if w is not v and re.search(rf"(?<!\d){x:g}(?!\d)", w["label"] or w["name"])]
            if x % 1 or len(said) != 1:
                break
            found[code_key(x)] = said[0]
        else:
            if len({_ITS_FIGURE.sub("#", said) for said in found.values()}) == 1:
                v["measure"], v["values"] = "nominal", found


def build_variables(df: pd.DataFrame, known: dict[str, dict] | None = None, *, part: bool = False) -> list[dict]:
    """The variables list for a frame, keeping what is already known about
    each (label, value labels, missing codes, measure) and filling the rest.
    With `part` the frame is some columns of a file, and _seen_together is for whoever holds them all."""
    known = known or {}
    out = []
    for col in df.columns:
        s = df[col]
        kind = var_type(s)
        k = dict(known.get(col) or {})
        values = {code_key(a): clean_name(b, 200) for a, b in (k.get("values") or {}).items()} if kind != "date" else {}
        stats = column_stats(s, kind)
        coded = kind == "number" and (any(isinstance(c, (int, float)) for c in k.get("missing") or []) or k.get("missing_range"))
        v = {
            "name": col,
            "label": clean_name(k.get("label") or "", 400),
            "type": kind,
            "measure": k.get("measure") if k.get("measure") in MEASURES and not (kind == "text" and k.get("measure") == "scale") else guess_measure(without_codes(s, k) if coded else s, kind, answers_named({**k, "values": values}) if kind == "number" else 0, None if coded else stats["distinct"], f"{col}\n{k.get('label') or ''}"),
            "values": values,
            "missing": list(k.get("missing") or []) if kind != "date" else [],
            "missing_range": k.get("missing_range") if kind == "number" else None,
            "decimals": int(k["decimals"]) if isinstance(k.get("decimals"), int) and kind == "number" else (guess_decimals(s) if kind == "number" else 0),
            "stats": stats,
        }
        count_answers(v)
        says(v, s)
        if kind == "date" and k.get("either_way") is True:       # nothing in the file said whether its day or its month came first
            v["either_way"] = True
        if kind == "number" and k.get("signed") is True:         # the file has +1 beside -1, so -1 is an answer
            v["signed"] = True
        if called := clean_called(k.get("called"), col):
            v["called"] = called
        matched = clean_matched(k.get("matched")) if kind == "number" else None
        if matched:
            v["matched"] = matched
        folder = clean_folder(k.get("folder"))
        if folder:
            v["folder"] = folder
        made = clean_sorted(k.get("sorted_from")) if kind == "number" else None
        if made:
            v["sorted_from"] = made
        if kind == "number":            # what autorecode and bins went by when they made it, to go by again on a later download (later.py)
            if numbered := clean_numbered(k.get("numbered")):
                v["numbered"] = numbered
            if isinstance(k.get("cuts"), list) and 0 < len(k["cuts"]) < 100 and all(isinstance(c, (int, float)) and np.isfinite(c) for c in k["cuts"]):
                v["cuts"] = [float(c) for c in k["cuts"]]
        out.append(v)
    if not part:
        _seen_together(out, known, lambda n: df[n])
    return out


def clean_called(raw, name: str) -> list[str]:
    """What a variable was called before, the last name first: a result made
    then is still about it (fresh.py)."""
    return list(dict.fromkeys(n for n in raw if isinstance(n, str) and n and n != name))[:20] if isinstance(raw, list) else []


def clean_folder(raw) -> str:
    """The folder a variable is listed in. Folders have no list of their own:
    one is there while a variable names it."""
    return clean_name(raw, 60) if isinstance(raw, str) else ""


def clean_sorted(raw) -> dict | None:
    """What a variable says of the answers it was sorted from."""
    if not isinstance(raw, dict) or not isinstance(raw.get("var"), str) or not isinstance(raw.get("into"), str):
        return None
    out = {"var": raw["var"][:64], "into": raw["into"][:64], "many": raw.get("many") is True}
    if out["many"]:
        if not isinstance(raw.get("code"), int) or isinstance(raw["code"], bool):
            return None
        out["code"] = raw["code"]
    return out


def clean_numbered(raw) -> dict | None:
    """The words a variable's codes were first given for, by code."""
    if not isinstance(raw, dict) or not raw:
        return None
    try:
        return {code_key(float(c)): clean_name(str(w), 200) for c, w in raw.items()}
    except (TypeError, ValueError):
        return None


def numbers_for(now: dict, was: dict) -> dict[float, float]:
    """The number each of these codes had where its words were numbered
    first (both by code, was: as they were then); words not seen then take
    the next."""
    number = {clean_name(str(label), 200): float(code) for code, label in was.items()}
    free, change = max(number.values(), default=0.0), {}
    for code, label in sorted(now.items(), key=lambda x: float(x[0])):
        word = clean_name(str(label), 200)
        if word not in number:
            free += 1
            number[word] = free
        change[float(code)] = number[word]
    return change


def clean_matched(raw) -> dict | None:
    """What a weight says of the population figures it was matched to, when
    they are known for certain (#296, procedures/weighting.py):
    {"margins": [{"vars": ["gender"], "cells": [{"at": ["1"], "share": 0.51}]}],
    "start": the weight it started from, or None}. The shares are of all the
    cases with a weight, so those with no answer are the rest. It can come
    from a project someone else made, so anything else is dropped."""
    if not isinstance(raw, dict) or not isinstance(raw.get("margins"), list) or not 0 < len(raw["margins"]) <= 12 or not isinstance(raw.get("start"), (str, type(None))):
        return None
    margins = []
    for m in raw["margins"]:
        if not isinstance(m, dict) or not isinstance(m.get("vars"), list) or not isinstance(m.get("cells"), list) or not 0 < len(m["cells"]) <= 400:
            return None
        names, cells = m["vars"], []
        if not 0 < len(names) <= 12 or not all(isinstance(n, str) for n in names):
            return None
        for c in m["cells"]:
            if not (isinstance(c, dict) and isinstance(c.get("at"), list) and len(c["at"]) == len(names) and all(isinstance(a, str) for a in c["at"])
                    and isinstance(c.get("share"), (int, float)) and 0 < c["share"] <= 1):
                return None
            cells.append({"at": list(c["at"]), "share": float(c["share"])})
        margins.append({"vars": list(names), "cells": cells})
    return {"margins": margins, "start": raw.get("start")}


# ---------------------------------------------------------------- reading a file someone uploads

PORTABLE = "A portable SPSS file is read with its missing codes as blanks. Percentages are right, but “Refused” and “Don't know” cannot be told apart if both were marked as missing. A .sav file keeps them."
STATS_READERS = ("sav", "zsav", "por", "dta", "sas7bdat", "xpt")


def _stats_reader(ext: str):
    import pyreadstat

    reader = {"sav": pyreadstat.read_sav, "zsav": pyreadstat.read_sav, "por": pyreadstat.read_por, "dta": pyreadstat.read_dta,
              "sas7bdat": pyreadstat.read_sas7bdat, "xpt": pyreadstat.read_xport}[ext]
    # read_por cannot keep the codes marked as no answer, as the others do: they come as blanks (PORTABLE says so).
    kwargs: dict = {"user_missing": True} if ext in ("sav", "zsav", "dta") else {}
    if ext not in ("sas7bdat", "xpt"):          # SAS keeps the words for its codes in a file of their own, so its readers have no such choice
        kwargs["apply_value_formats"] = False
    return reader, kwargs


NO_END = 1.79e308       # an end of a range this far out is SPSS's "lowest" or "highest"


def _described(m) -> dict[str, dict]:
    """What an SPSS, Stata or SAS file says of each variable: its label,
    value labels, measure and missing codes, by its own name."""
    known: dict[str, dict] = {}
    labels = dict(zip(m.column_names, m.column_labels or []))
    measures = getattr(m, "variable_measure", None) or {}
    ranges = getattr(m, "missing_ranges", None) or {}
    value_labels = getattr(m, "variable_value_labels", None) or {}
    for col in m.column_names:
        k: dict = {"label": labels.get(col) or ""}
        if col in value_labels:
            k["values"] = {code_key(a): str(b) for a, b in value_labels[col].items()}
        if measures.get(col) in MEASURES:
            k["measure"] = measures[col]
        discrete, span = [], None
        for r in ranges.get(col, []):
            lo, hi = r.get("lo"), r.get("hi")
            if lo == hi:
                discrete.append(lo)
            else:
                # "99 and above" has no end: SPSS writes the largest number there is, or infinity, which JSON cannot hold.
                span = [None if isinstance(x, float) and abs(x) >= NO_END else x for x in (lo, hi)]
        if discrete:
            k["missing"] = discrete
        if span:
            k["missing_range"] = span
        known[col] = k
    return known


DAY = 86_400
REASONS = "Stata's own codes for no answer, .a to .z, are kept as numbers marked as no answer: .a as {a}, .b as {b} and so on."


def _as_held(path: str, reader: Callable, kwargs: dict, df: pd.DataFrame, m, known: dict[str, dict], notes: list) -> pd.DataFrame:
    """What the reader makes of two things put back as the file holds them,
    and known with it."""
    if kwargs.get("user_missing") and getattr(m, "file_format", "") == "dta":
        _numbers_with_gaps(df, m, known, notes)
    return _past_a_day(path, reader, kwargs, df, m, known)


def _numbers_with_gaps(df: pd.DataFrame, m, known: dict[str, dict], notes: list) -> None:
    """A whole number of Stata's with a gap in it comes as a column of
    objects, which would be text; and .a to .z, which say why there is no
    answer, as letters among the numbers. Each letter becomes a number
    below any in the column, marked as no answer and labelled as it was."""
    for c in df.columns:
        kind = (getattr(m, "readstat_variable_types", None) or {}).get(c)
        if kind == "string" or df[c].dtype != object:
            continue
        letters = df[c].map(lambda v: isinstance(v, str))
        if _holds(df[c], (dt.date, dt.time), but=letters):
            df[c] = df[c].mask(letters, None)
            continue
        numbers = pd.to_numeric(df[c].mask(letters), errors="coerce").astype("float64")
        said = known.setdefault(c, {})
        labels = said.get("values") or {}
        used = sorted({*df[c][letters], *(k for k in labels if len(k) == 1 and k.isalpha())})
        if used:
            taken = {*numbers[numbers < 0], *(float(k) for k in labels if k.startswith("-"))}
            below = next(b for b in (0, 1_000, 1_000_000, 10 ** 12) if not any(-b - 26 <= t < -b for t in taken))
            code = {a: -below - (ord(a.lower()) - ord("a") + 1) for a in used}
            numbers = numbers.where(~letters, df[c].where(letters).map(code)).astype("float64")
            said["values"] = {str(code.get(k, k)): v for k, v in labels.items()} | {str(code[a]): f"No answer (.{a})" for a in used if a not in labels}
            said["missing"] = [float(v) for v in code.values()]
            if not any(n.startswith(REASONS[:20]) for n in notes):
                notes.append(REASONS.format(a=-below - 1, b=-below - 2))
        df[c] = numbers


def _holds(s: pd.Series, kinds: tuple, but: pd.Series | None = None) -> bool:
    """Whether the first value there is one of these kinds."""
    s = s if but is None else s[~but]
    at = s.first_valid_index() if s.dtype == object else None
    return at is not None and isinstance(s[at], kinds)


def _past_a_day(path: str, reader: Callable, kwargs: dict, df: pd.DataFrame, m, known: dict[str, dict]) -> pd.DataFrame:
    """SPSS and SAS hold a time as seconds, and it may be a length of time:
    30:01:01, or two days. The reader gives each as a time of day, 06:01:01.
    So a column of times is read again as its seconds, and is lengths of
    time where any of them could not be a time of day. The codes it marks
    as no answer are blanks: 99:59:59 is not a length either."""
    kinds = getattr(m, "original_variable_types", None) or {}
    lasting = {c for c in df.columns if str(kinds.get(c, "")).upper().startswith("DTIME")}
    times = [c for c in df.columns if c in lasting or _holds(df[c], (dt.time,))]
    if not times:
        return df
    raw = reader(path, usecols=times, disable_datetime_conversion=True, **kwargs)[0]
    for c in times:
        seconds, said = pd.to_numeric(raw[c], errors="coerce"), known.setdefault(c, {})
        none = missing_mask(seconds, {"type": "number", **said})
        said.pop("missing", None)
        said.pop("missing_range", None)
        seconds = seconds.mask(none)
        if c in lasting or (seconds < 0).any() or (seconds >= DAY).any():
            df[c] = pd.to_timedelta(seconds, unit="s")
        elif none.any():
            df[c] = df[c].mask(none)
    return df


def _transported(path: str) -> dict[str, tuple[int, int, int]]:
    """The data sets in a SAS transport file, which may hold several, one
    after another: {name: (where the first begins, where it begins, where it
    ends)}. The reader takes the rest of the file for cases of the first."""
    mark, at, starts = b"HEADER RECORD*******MEMB", 0, []
    with open(path, "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as whole:
        while (at := whole.find(mark, at)) >= 0:
            if at % 80 == 0:
                starts.append(at)
            at += 1
        out: dict[str, tuple[int, int, int]] = {}
        for start, end in zip(starts, [*starts[1:], len(whole)]):
            wide = 32 if whole[start + 20:start + 26] == b"MEMBV8" else 8
            name = whole[start + 168:start + 168 + wide].decode("ascii", "replace").strip() or "DATA"
            n = 2
            while name in out:
                name, n = f"{name.split(' (')[0]} ({n})", n + 1
            out[name] = (starts[0], start, end)
    return out


def _alone(path: str, spans: tuple[int, int, int], to: str) -> str:
    """One data set of a SAS transport file, as a file of its own."""
    top, start, end = spans
    with open(path, "rb") as f, open(to, "wb") as out:
        out.write(f.read(top))
        f.seek(start)
        left = end - start
        while left and (part := f.read(min(left, 1 << 22))):
            out.write(part)
            left -= len(part)
    return to


def _asked_as_one(m) -> list[dict]:
    """The multiple response sets an SPSS file holds, with the file's own
    variable names. One counted by a word is left out, because the reader
    does not say which word."""
    sets = []
    for name, s in (getattr(m, "mr_sets", None) or {}).items():
        names = list(dict.fromkeys(v for v in s.get("variable_list") or [] if v in m.column_names))
        ticks = bool(s.get("is_dichotomy"))
        if len(names) >= 2 and not (ticks and s.get("counted_value") is None):
            sets.append({"name": name, "label": s.get("label") or "", "kind": "dichotomy" if ticks else "category", "vars": names, "counted": s["counted_value"] if ticks else None})
    return sets


@dataclass
class Pieces:
    """A data file read a batch of columns at a time, for a file too large
    to read whole in the memory free (Files.adopt). take(names) gives those
    columns with every case, read exactly as reading the whole file would
    read them."""
    columns: list
    take: Callable
    known: dict
    details: dict
    notes: list = field(default_factory=list)       # sentences for the person, some of them only once the columns are read


def read_in_pieces(path: str, file_name: str) -> Pieces | None:
    """A file to read a batch of columns at a time: CSV and tab-separated
    text, Parquet, SPSS, Stata and SAS, whose readers can pick columns.
    None for any other kind, or one whose column names repeat; read_upload
    reads those whole. Each batch costs another pass over the file, so it
    is used only when the whole would not fit (app.take_in)."""
    ext = file_name.rsplit(".", 1)[-1].lower() if "." in file_name else ""
    details: dict = {"format": FILE_TYPES.get(ext, "")}
    notes: list = []
    try:
        named, ext = ext, readers.really(path, ext)
        if ext in ("csv", "tsv", "txt"):
            table = textfiles.look_at_file(path, ext)
            table.every_row_fits()
            columns, known, notes = table.columns, table.known, table.notes

            def take(names):
                got = table.read(names)
                notes.extend(n for n in textfiles.read_figures(got, known, table.sep) if n not in notes)
                return got
            if named in readers.BOOKS:
                notes.insert(0, readers.AS_EXCEL.format(kind="text"))
        elif ext == "parquet":
            import pyarrow.parquet as pq

            schema = pq.read_schema(path)
            index = set()
            if schema.pandas_metadata:
                index = {c for c in schema.pandas_metadata.get("index_columns", []) if isinstance(c, str)}
            columns = [n for n in schema.names if n not in index]

            def take(names):
                return pd.read_parquet(path, columns=list(names)).reset_index(drop=True)[list(names)]
            known = {}
        elif ext in STATS_READERS and not (ext == "xpt" and len(_transported(path)) > 1):
            reader, kwargs = _stats_reader(ext)
            _, m = reader(path, metadataonly=True, **kwargs)
            columns = list(m.column_names)
            known = _described(m)
            details["sets"] = _asked_as_one(m)
            notes = [PORTABLE] if ext == "por" else []

            def take(names):
                got, held = reader(path, usecols=list(names), **kwargs)
                return _as_held(path, reader, kwargs, got[list(names)], held, known, notes)
        else:
            return None
    except Exception:            # noqa: BLE001  (read_upload will read it whole and say what is wrong)
        return None
    if not columns or len(set(columns)) != len(columns) or len(columns) > MAX_VARIABLES:
        return None
    return Pieces(columns, take, known, details, notes)


def _settled(df: pd.DataFrame, notes: list[str] | None = None) -> pd.DataFrame:
    """A sheet's columns with the words that mean "no answer" made missing
    (textfiles.settle)."""
    nobody: list[str] = []
    for i, col in enumerate(df.columns):
        s = textfiles.settle(col, df.iloc[:, i], typed=True, noughts=nobody)
        if s is not df.iloc[:, i]:
            df.isetitem(i, s)
    if notes is not None:
        notes += textfiles.none_note(nobody)
    return df


def _hidden_rows(book, sheet: str) -> list[tuple[int, int]]:
    """The hidden rows of a sheet, where the workbook is one of Excel's new kind."""
    return readers.xlsx_hidden(book.path, sheet) if getattr(book, "path", None) else []


def _said_hidden(hidden: list[tuple[int, int]], first: int, rows: int, leave: set[int]) -> list[str]:
    """That some cases are rows the workbook hides. first: the row above the
    first case; rows: how many there are, with those left out (leave)."""
    spans = [(max(a, first + 1), min(b, first + rows)) for a, b in hidden]
    n = sum(b - a + 1 for a, b in spans if a <= b) - sum(any(a <= first + 1 + i <= b for a, b in spans) for i in leave)
    if not n:
        return []
    return [f"{n:,} row{' is' if n == 1 else 's are'} hidden in the workbook, as a filter leaves {'it' if n == 1 else 'them'}, and {'is a case' if n == 1 else 'are cases'} here like the rest. For only the rows that show, copy them to a new sheet and open that."]


def _as_shown(book, sheet: str, df: pd.DataFrame, known: dict[str, dict] | None, *rows) -> list[str]:
    """Puts the £, % and noughts in front that a workbook shows, and its cells
    do not hold, in the headings and the figures (shown.py), and says so."""
    tables = getattr(book, "tables", None)
    if known is None or not (tables or getattr(book, "path", None)) or getattr(book, "unshown", False) or not df.columns.is_unique:
        return []
    units, shares, notes = shown.put(df, readers.ods_shown(tables, sheet, *rows) if tables else readers.xlsx_shown(book.path, sheet, *rows))
    for name, unit in units.items():
        said = (known.get(name) or {}).get("label") or str(name)
        if (label := layout.with_unit(said, unit)) != said:
            known.setdefault(name, {})["label"] = label
    book.shares = {**getattr(book, "shares", {}), sheet: {sheets._plain(c) for c in shares}}
    return notes


def _alike_in_shares(book, parts: list[tuple]) -> bool:
    """Whether what one sheet shows as a percentage every sheet does."""
    held = getattr(book, "shares", {})
    every = set().union(*held.values()) if held else set()
    return all(c not in every or c in held.get(name, ()) or not df.iloc[:, j].notna().any() for name, df, _, _ in parts for j, c in enumerate(map(sheets._plain, df.columns)))


def _laid_out(book, how: dict, above: list[int], df: pd.DataFrame, known: dict[str, dict] | None = None) -> tuple[pd.DataFrame, list[str]]:
    """A sheet as read, without what was put in it for people to read
    (layout.py). above: the rows of the sheet left out so far, from 0. known:
    takes the units of its columns, where a row of the sheet gives them."""
    first = next(i for i in range(len(above) + 1) if i not in above) + 1            # where the cases begin: under the headings, and what is left out under those
    if "header" in how:                    # a sheet with none
        first = 0
    while first in above:
        first += 1
    if not 0 < len(df) <= layout.MOST or df.size > layout.CELLS:
        looks = _as_shown(book, how["sheet_name"], df, known, first)
        hidden = book.merged.get(how["sheet_name"], ([], []))[1] if hasattr(book, "merged") else _hidden_rows(book, how["sheet_name"])
        return _settled(df, notes := _said_hidden(hidden, first, len(df), set())), [*looks, *notes]
    if hasattr(book, "merged"):             # an OpenDocument sheet
        (merged, hidden), unanswered, wrong = book.merged.get(how["sheet_name"], ([], [])), [], []
    elif book.engine == "calamine":
        merged = [(top + 1, bottom + 1, left + 1, right + 1) for (top, left), (bottom, right) in book.book.get_sheet_by_name(how["sheet_name"]).merged_cell_ranges or [] if bottom > top]
        unanswered, hidden, wrong = [], _hidden_rows(book, how["sheet_name"]), []
    else:
        with book.book[how["sheet_name"]]._get_source() as f:
            merged, unanswered, hidden, wrong = layout.looks_in_sheet(f)
    rows = df.astype(object).where(df.notna(), None).to_numpy(dtype=object).tolist()
    filled = layout.fill_merged(rows, merged, first + 1)
    names = list(df.columns)
    heads = [None if NO_HEADING.match(str(c)) else c for c in names]
    leave, notes, units = layout.left_out(heads, rows, first + 1)
    if layout.stacked(heads, rows):
        over = pd.read_excel(book, sheet_name=how["sheet_name"], header=None, nrows=first, dtype=object)
        parts = layout.which_table(heads, rows, over.astype(object).where(over.notna(), None).to_numpy(dtype=object).tolist())
    else:
        parts = None
    if known is not None:
        known.update({names[j]: {"label": layout.with_unit((known.get(names[j]) or {}).get("label") or str(names[j]), unit)} for j, unit in units.items()})
    if leave:
        df = _cells(book, skiprows=[*above, *(first + i for i in leave)], **how).iloc[:len(rows) - len(leave)].reset_index(drop=True)
        df.columns = names
        rows = [r for i, r in enumerate(rows) if i not in leave]
    for j in filled:
        df.isetitem(j, pd.Series([r[j] for r in rows], dtype=object).infer_objects())
    if filled:
        notes.append(f"Cells merged down the sheet, in {_some_names([str(names[j]) for j in filled])}, are given in every row they cover.")
    unanswered = sum(row > first and row - first - 1 not in leave for row in unanswered)
    if unanswered:
        notes.append(f"{unanswered:,} formula{' has' if unanswered == 1 else 's have'} no answer saved in the file, so {'its cell is' if unanswered == 1 else 'their cells are'} empty here. Open it in the program it was made in, save it, and open it here again.")
    if wrong := [what for row, what in wrong if first < row <= first + len(rows) + len(leave) and row - first - 1 not in leave]:
        kinds = " and ".join(list(dict.fromkeys(wrong))[:3])
        notes.append(f"{len(wrong):,} cell{' holds' if len(wrong) == 1 else 's hold'} an error from the spreadsheet ({kinds}), so {'it is' if len(wrong) == 1 else 'they are'} empty here.")
    notes += _said_hidden(hidden, first, len(rows) + len(leave), leave)
    notes += _as_shown(book, how["sheet_name"], df, known, first, frozenset(first + 1 + i for i in leave))
    if parts:
        df[parts[0]] = [x for i, x in enumerate(parts[1]) if i not in leave]
        names = list(df.columns)
    held = [j for j, c in enumerate(names) if not NO_HEADING.match(str(c)) or df.iloc[:, j].notna().any()]          # a gap between columns is not a variable
    return _settled(df.iloc[:, held] if held else df, notes), notes


def _some_names(names: list[str]) -> str:
    return ", ".join(names[:3]) + f" and {len(names) - 3} more" if len(names) > 4 else " and ".join([", ".join(names[:-1]), names[-1]]) if len(names) > 1 else names[0]


LONG_BOOK = 1_000_000            # bytes past which a workbook may hold a long sheet, which calamine reads three times as fast


def _days_in_words(cells: list) -> list:
    """Headings that are dates to Excel, as people read them: Jan 2025 where
    each is the first of a month, and 2025-01-06 otherwise."""
    at = [j for j, c in enumerate(cells) if isinstance(c, dt.datetime) and c.time() == dt.time() and c == c]
    monthly = len(at) > 1 and all(cells[j].day == 1 for j in at)
    return [(f"{c:%b %Y}" if monthly else f"{c:%Y-%m-%d}") if j in at else c for j, c in enumerate(cells)]


def _headed_by_days(rows: list[list]) -> list[list]:
    """The top of a sheet, with the days in a row of headings in words: three
    or more, each later than the one before, with no days under them."""
    out = list(rows)
    for i, (r, under) in enumerate(zip(rows, rows[1:])):
        at = [j for j, c in enumerate(r) if isinstance(c, dt.datetime) and c == c]
        if len(at) > 2 and all(r[a] < r[b] for a, b in zip(at, at[1:])) and not any(isinstance(under[j], dt.datetime) and under[j] == under[j] for j in at):
            out[i] = _days_in_words(r)
    return out


def _cells(book, **how) -> pd.DataFrame:
    """A sheet as pandas reads it, which makes a number of a cell of text
    where it can. Columns of codes are put back as they were typed."""
    df = pd.read_excel(book, **how)
    if any(isinstance(c, dt.datetime) for c in df.columns) and len(set(said := _days_in_words(list(df.columns)))) == df.shape[1]:
        df.columns = said
    whole = [i for i in range(df.shape[1]) if pd.api.types.is_numeric_dtype(df.dtypes.iloc[i]) and not pd.api.types.is_bool_dtype(df.dtypes.iloc[i]) and df.iloc[:, i].min() >= 0]
    if whole:                                                                   # the top of the sheet says which of them are typed as text
        top = pd.read_excel(book, **how, usecols=whole, dtype=object, nrows=textfiles.TITLE_ROWS)
        for j, i in enumerate(whole):                    # tick boxes with a gap among them, which pandas makes 1, 0 and nothing
            if any(isinstance(v, bool) for v in top.iloc[:, j]) and df.iloc[:, i].dropna().isin([0, 1]).all():
                df.isetitem(i, df.iloc[:, i].astype("boolean"))
        in_words = [[v.strip() for v in top.iloc[:, j] if isinstance(v, str) and v.strip()] for j in range(len(whole))]
        whole = [i for i, said in zip(whole, in_words) if any(v.isdigit() for v in said) or said and textfiles.no_figures(pd.Series(said), df.columns[i], first=True)]
    if whole:
        typed = pd.read_excel(book, **how, usecols=whole, dtype=object)
        for j, i in enumerate(whole):
            s = typed.iloc[:, j]
            s = s.mask(s.isin([*textfiles.BLANKS, *textfiles.NONE]) | s.map(lambda v: isinstance(v, str) and not v.strip()))
            if textfiles.typed_codes(s.dropna()):
                df.isetitem(i, s.str.strip())
            elif (said := s.dropna()).map(type).eq(str).all() and textfiles.no_figures(said.str.strip(), df.columns[i]):          # 3.10 typed as text
                df.isetitem(i, s.str.strip())
    return df


def _read_sheet(book, sheet: str) -> tuple[pd.DataFrame, dict[str, dict], list[str]]:
    how = {"sheet_name": sheet, "keep_default_na": False, "na_values": textfiles.NEVER}
    first = _headed_by_days(pd.read_excel(book, header=None, nrows=textfiles.TITLE_ROWS + 10, dtype=object, **how).to_numpy(dtype=object).tolist())
    above = 0 if textfiles.two_rows(first) else textfiles.headings_at(first)
    if above > 1 and (both := textfiles.two_rows(first[above - 1:])):
        df = _cells(book, skiprows=above, **how)
        if len(both) == df.shape[1]:
            df.columns = [name for name, _ in both]
            df, notes = _laid_out(book, how, list(range(above)), df, known := {name: {"label": label} for name, label in both if label != name})
            return df, known, [textfiles.title_note(above - 1), textfiles.TWO_ROWS, *notes]
    if above:
        df = _cells(book, skiprows=above, **how)
        df, notes = _laid_out(book, how, list(range(above)), df, known := textfiles.again(first[above], list(map(str, df.columns))))
        return df, known, [textfiles.title_note(above), *notes]
    if first and textfiles.no_headings([r for r in first if any(textfiles._said(c) for c in r)]):
        how["header"] = None
        df = _cells(book, **how)
        df.columns = [f"Unnamed: {j}" for j in range(df.shape[1])]
        df, notes = _laid_out(book, how, [], df)
        return df, {}, [textfiles.NO_HEADINGS, *notes]
    df = _cells(book, **how)
    if len(df) > 1 and textfiles.is_qualtrics(df.iloc[1]):
        known = {c: {"label": textfiles.qualtrics_label(words)} for c, words in df.iloc[0].items() if words == words and str(words) != str(c)}
        return _settled(_cells(book, skiprows=[1, 2], **how), notes := []), known, [textfiles.QUALTRICS, *notes]
    if len(df) > 1 and any(NO_HEADING.match(str(c)) or str(df.iat[0, i]).strip().casefold() in textfiles.ONE_ANSWER for i, c in enumerate(df.columns)):
        top = [None if NO_HEADING.match(str(c)) else c for c in df.columns]
        both = textfiles.two_rows([top, *df.iloc[:textfiles.LOOK].to_numpy(dtype=object).tolist()])
        if both:
            df = _cells(book, skiprows=[1], **how)
            df.columns = [name for name, _ in both]
            df, notes = _laid_out(book, how, [1], df, known := {name: {"label": label} for name, label in both if label != name})
            return df, known, [textfiles.TWO_ROWS, *notes]
    df, notes = _laid_out(book, how, [], df, known := textfiles.again(first[0], list(map(str, df.columns))) if first else {})
    return df, known, notes


def _on_the_sheet(book, sheet: str) -> dict[str, tuple[list[list], list[str], int]] | None:
    """The tables on a sheet that has several, one under another: (its rows,
    its headings, how many rows are under them) by the name of the sheet and its own."""
    if book.engine == "calamine":
        one = book.book.get_sheet_by_name(sheet)
        if one.total_height > layout.MOST or one.total_height * one.total_width > layout.CELLS:
            return None
        rows = one.to_python()
    else:
        one = book.book[sheet]
        if one.max_row > layout.MOST or one.max_row * one.max_column > layout.CELLS:
            return None
        rows = [list(r) for r in one.iter_rows(values_only=True)]
    if len(found := parted.apart(rows)) < 2 or not any(len(held) > 2 for _, held in found):
        return None
    names = parted.names([t for t, _ in found])
    return {f"{sheet}{parted.ON}{n}": (held, [c for c in held[0] if not layout.blank(c)], len(held) - 1) for n, (_, held) in zip(names, found)}


def _read_part(rows: list[list]) -> tuple[pd.DataFrame, dict[str, dict], list[str]]:
    """Some rows of a sheet, read as a sheet of their own."""
    import openpyxl

    alone, out = openpyxl.Workbook(), io.BytesIO()
    for r in rows:
        alone.active.append([None if layout.blank(c) else c for c in r])
    alone.save(out)
    with pd.ExcelFile(out, engine="openpyxl") as book:
        book.path = None
        return _read_sheet(book, book.sheet_names[0])


def _read_book(path: str, new: bool, merged, table: str | None, sheet: str | None) -> tuple[pd.DataFrame, dict[str, dict], dict]:
    """A sheet of a workbook, and what is said of the file. calamine reads
    every kind and is three times as fast on a long sheet. openpyxl says more
    of a new one (new: .xlsx), such as which formulas have no answer, so a
    sheet somebody may have laid out by hand is read by that. Each opens a
    few files the other will not."""
    def by(engine: str):
        with pd.ExcelFile(path, engine=engine) as book:             # held open, it could not be moved or deleted on Windows
            if merged is not None:
                book.merged, book.tables = merged
            book.path = path if new else None
            of, _, part = (table or "").partition(parted.ON)               # a table on a sheet of several
            on_sheet, wanted = (of, part) if part and of in book.sheet_names else (table, None)
            held = _sheets(_tops(book)) if on_sheet or not sheet else []
            use, asked = _which(on_sheet or sheet, held, "sheet") if held else (sheet, False)
            if use == sheets.TOGETHER:
                held = held[0]["sheets"]
                more = {"sheets": list(book.sheet_names), "sheet": None, "table": use}
                parts = [(n, *_read_sheet(book, n)) for n in held]
                if not _alike_in_shares(book, parts):              # 68.4% on one sheet and 0.684 on another would be one variable
                    book.unshown = True
                    parts = [(n, *_read_sheet(book, n)) for n in held]
                df, known, more["notes"] = sheets.together(parts, [n for n in book.sheet_names if n not in held])
            else:
                use = use if use in book.sheet_names else book.sheet_names[0]
                more = {"sheets": list(book.sheet_names), "sheet": use, **({"table": use} if asked else {})}
                if on := _on_the_sheet(book, use):
                    name, asked = _which(f"{use}{parted.ON}{wanted}" if wanted else None, [_offered(n, heads, rows) for n, (_, heads, rows) in on.items() if rows > 1], "table")
                    if asked:
                        more["table"] = name
                    df, known, more["notes"] = _read_part(on[name][0])
                    more["notes"] = [parted.note(name, on), *more["notes"]]
                else:
                    df, known, more["notes"] = _read_sheet(book, use)
            if more.get("sheet") and not asked and (others := [name for name, shows, rows in _tops(book) if shows and rows and name != more["sheet"] and name not in {h["name"] for h in held} and name != "Variables"]):
                named = [f"“{clean_name(n, 40)}”" for n in others]
                more["notes"] = [*more["notes"], f"This is the sheet “{clean_name(more['sheet'], 40)}”. The workbook also has {_some_names(named)}, with no table of data in {'it' if len(named) == 1 else 'them'}."]
            more["notes"] = [*more["notes"], *textfiles.read_the_clock(df)]
            coded = [i for i in range(df.shape[1]) if not pd.api.types.is_numeric_dtype(df.dtypes.iloc[i]) and textfiles.typed_codes(df.iloc[:, i].dropna())]
            if coded:
                more["notes"] = [*more["notes"], textfiles.codes_note([str(df.columns[i]) for i in coded], next(v for v in df.iloc[:, coded[0]].dropna() if v.startswith("0") and len(v) > 3))]
        return df, known, more

    if not new:
        return by("calamine")
    if os.path.getsize(path) > LONG_BOOK:
        try:
            got = by("calamine")
        except Problem:
            raise
        except Exception:       # noqa: BLE001 — the other may read it
            got = None
        if got and (len(got[0]) > layout.MOST or got[0].size > layout.CELLS):
            return got
    try:
        return by("openpyxl")
    except Problem:
        raise
    except Exception as e:      # noqa: BLE001 — a style no program should write is enough for openpyxl to refuse a whole file
        try:
            return by("calamine")
        except Problem:
            raise
        except Exception:       # noqa: BLE001
            raise e


def _offered(name: str, headings: list, rows: int | None = None, about: str = "") -> dict:
    """One table a person can choose, told by its first few headings."""
    said = [str(h).strip() for h in headings if h is not None and str(h).strip()]
    first = ", ".join(clean_name(h, 30) for h in said[:5]) + (f" and {len(said) - 5:,} more" if len(said) > 5 else "")
    return {"name": name, "group": "", "label": name, "about": f"{about}{first}", "rows": rows, "current": rows, "history": False}


ABOUT_VARIABLES = ["Variable", "Label", "Measure", "Value labels", "Missing"]     # the headings of the second sheet of a workbook Tally makes


def _tops(book) -> list[tuple[str, bool, list[list]]]:
    """Each sheet of a workbook as _sheets takes them."""
    if book.engine == "calamine":
        from python_calamine import SheetTypeEnum, SheetVisibleEnum

        found = [(s.name, s.visible == SheetVisibleEnum.Visible, book.book.get_sheet_by_name(s.name).to_python(nrows=50)) for s in book.book.sheets_metadata if s.typ == SheetTypeEnum.WorkSheet]
    else:
        found = [(s.title, s.sheet_state == "visible", s.iter_rows(max_row=50, values_only=True)) for s in book.book.worksheets]
    return [(name, shows, [[None if v == "" else v for v in r] for r in rows if any(v not in (None, "") for v in r)]) for name, shows, rows in found]


def _only_words(rows: list[list]) -> bool:
    """Whether a sheet holds sentences for somebody to read, one under another, and no table."""
    said = [c for r in rows for c in r if c is not None]
    return bool(said) and all(sum(c is not None for c in r) <= 1 for r in rows) and all(isinstance(c, str) for c in said) and sum(len(c) for c in said) / len(said) >= 20


def _sheets(tops: list[tuple[str, bool, list[list]]]) -> list[dict]:
    """The sheets a person can choose from, all those alike first, each given as (name, whether it
    shows, its first rows with something in them). One with no row under its
    headings holds no data, as a "Read me" does, and a hidden one is only
    offered beside another. The list of variables in a workbook Tally made
    is not data."""
    tops = [t for t in tops if not (t[0] == "Variables" and t[2] and [h for h in t[2][0] if h is not None] == ABOUT_VARIABLES and any(o[0] == "Data" for o in tops))]
    full = [t for t in tops if len(t[2]) > 1] or [t for t in tops if t[2]]
    if any(any(sum(c is not None for c in r) > 1 for r in rows) for _, _, rows in full):          # sentences in one column, beside a sheet with a table
        full = [t for t in full if not _only_words(t[2])]
    seen, hidden = ([_offered(name, rows[textfiles.headings_at(rows)], about="" if shows else "Hidden in the workbook. ") for name, shows, rows in full if shows is want] for want in (True, False))
    if len(seen) == 1:
        return seen
    if same := sheets.alike([(name, rows[textfiles.headings_at(rows)]) for name, shows, rows in full if shows]):
        every = len(same) == len(seen)
        seen.insert(0, {**_offered(sheets.TOGETHER, []), "label": "Both sheets together" if every and len(same) == 2 else f"{'All ' if every else ''}{len(same):,} sheets together", "sheets": same,
                        "about": f"{sheets._some(same)} have the same headings, so they can be one file, with a variable that says which sheet each row is from."})
    return seen + hidden


MOST_TOGETHER, MOST_ROWS_TOGETHER = 200, 3_000_000          # files with the same headings that are offered as one


def as_written(s: pd.Series) -> pd.Series:
    """A column's values as words, dates and whole numbers as a person writes them."""
    return s.map(lambda x: None if pd.isna(x) else x.date().isoformat() if isinstance(x, dt.datetime) and x.time() == dt.time() else str(x) if isinstance(x, (str, dt.datetime)) else str(code_key(x))).astype(object)


def _which(table: str | None, held: list[dict], kind: str) -> tuple[str | None, bool]:
    """The table to open of those a file holds, and whether there was a
    choice to make. With one there is nothing to ask."""
    if table and any(h["name"] == table for h in held):
        return table, len(held) > 1
    if len(held) < 2:
        return (held[0]["name"] if held else None), False
    raise Problem("Choose what to open: that file holds more than one table.", 409, choose_table={"kind": kind, "tables": held})


def read_upload(path: str, file_name: str, sheet: str | None = None, table: str | None = None, history: bool = False) -> tuple[pd.DataFrame, dict[str, dict], dict]:
    """A data file in any format Tally opens, as (data, what is known
    of each variable by its original name, details for the file's source).
    A file that holds several tables (a workbook's sheets, the data frames
    in an .RData, a database, a Fairfold snapshot), read without one named, stops with
    409 and what there is to choose from: the first is not opened as if it
    were all there is."""
    ext = file_name.rsplit(".", 1)[-1].lower() if "." in file_name else ""
    if ext not in FILE_TYPES:
        raise Problem(readers.not_opened(ext) or OPENS)
    known: dict[str, dict] = {}
    details: dict = {"format": FILE_TYPES[ext]}
    sep = ""                                 # what parts its columns, in a text file
    if ext == "zip":                    # app.take_in takes the data file out of one; a script is given that file itself
        raise Problem("Take the data file out of the .zip file, and use that.")
    named = ext
    try:
        ext = readers.really(path, ext)
        if ext == "html":
            pages = readers.web_tables(path)
            use, asked = _which(table, [_offered(n, next(csv.reader(io.StringIO(text)))) for n, text in pages.items()], "table")
            if asked:
                details["table"] = use
            read = textfiles.look_at_text(pages[use])
            df, known, details["notes"] = read.read(), read.known, [readers.AS_EXCEL.format(kind="web page"), *read.notes]
        elif ext in ("csv", "tsv", "txt"):
            if (series := published.ons_file(path)) is not None:
                use, asked = _which(table, [_offered(n, list(d.columns), len(d)) for n, (d, _, _) in series.items()][::-1], "table")
                df, known, said = series[use]
                return df, known, {**details, "notes": [said], **({"table": use} if asked else {})}
            if held := parted.in_text(path, textfiles.encoding):
                long = {n: x for n, x in held.items() if x[2] > 1} or held          # a table of one row says what the report is of
                use, asked = _which(table, [_offered(n, heads, rows) for n, (_, heads, rows) in long.items()], "table")
                if asked:
                    details["table"] = use
                read = textfiles.look_at_text(held[use][0])
                read.notes.append(parted.note(use, held))
            else:
                read = textfiles.look_at_file(path, ext)
            df, known, details["notes"], sep = read.read(), read.known, read.notes, read.sep
            if named in readers.BOOKS:
                details["notes"] = [readers.AS_EXCEL.format(kind="text"), *read.notes]
        elif ext in readers.BOOKS:
            details["format"] = FILE_TYPES[ext]
            tables = readers.ods_tables(path) if ext == "ods" else None
            merged = tables and (readers.ods_looks(tables), tables)         # first, as it refuses what is not safe to read
            df, known, more = _read_book(path, ext in ("xlsx", "xlsm"), merged, table, sheet)
            details.update(more)
            if merged is not None:
                df = _open_times(df)
        elif ext == "parquet":
            df = pd.read_parquet(path)
        elif ext in ("rds", "rdata", "rda"):
            from . import rfiles                    # as the snapshot's reader, below: not carried into a downloaded script

            held = rfiles.frames(path)
            use, asked = _which(table, [_offered(n, x.words("names"), rfiles.size(x)) for n, x in held.items()], "frame")
            df, known, details["notes"] = rfiles.to_frame(held[use])
            if asked:
                details["table"] = use
        elif FILE_TYPES[ext] == "SQLite database":
            from .databases import Database         # nor this

            with Database(path) as db:
                use, asked = _which(table, [_offered(n, cols, rows, about) for n, cols, rows, about in db.holds()], "table")
                if use is None:
                    raise Problem("That database has no tables.")
                df, details["notes"] = db.read(use)
            if asked:
                details["table"] = use
        elif ext in ("json", "jsonl", "ndjson"):
            value = readers.read_json(path, lines=ext != "json")
            use, asked = _which(table, [_offered(n, readers.keys_of(rows), len(rows)) for n, rows in readers.lists_of(value).items()], "table")
            if asked:
                details["table"] = use
            df = readers.from_json(value, use)
        elif ext == "omv":
            df, known, more = readers.read_jamovi(path)
            details.update(more)
        elif ext == "sql":
            from . import snapshot              # only here: a downloaded script's engine never opens one, so does not carry it

            if not table:
                raise Problem("Choose a table to open.", 409, choose_table=snapshot.look(path).offer())
            df, known, details = snapshot.read_table(path, table, history)
        else:
            reader, kwargs = _stats_reader(ext)
            with tempfile.TemporaryDirectory() as place:
                if ext == "xpt" and len(held := _transported(path)) > 1:
                    alone = {n: _alone(path, spans, f"{place}/{i}.xpt") for i, (n, spans) in enumerate(held.items())}
                    use, asked = _which(table, [_offered(n, reader(p, metadataonly=True)[1].column_names) for n, p in alone.items()], "table")
                    path = alone[use]
                    if asked:
                        details["table"] = use
                df, m = reader(path, **kwargs)
                known = _described(m)
                details["sets"] = _asked_as_one(m)
                details["notes"] = [PORTABLE] if ext == "por" else []
                df = _as_held(path, reader, kwargs, df, m, known, details["notes"])
    except Problem:
        raise
    except readers.ReadError as e:
        raise Problem(str(e))
    except zipfile.BadZipFile:
        raise Problem(f"That {'workbook' if named in readers.BOOKS else 'file'} is damaged, or only part of it was copied or downloaded. Fetch it again. If it opens in the program it was made in, save a copy there and open that.")
    except Exception as e:  # a damaged or mislabelled file
        raise Problem(f"That file could not be read as {FILE_TYPES[named]}: {str(e)[:200]}")
    if df.shape[1] == 0:
        raise Problem("That file is empty: there are no columns in it.")
    if df.shape[1] > MAX_VARIABLES:
        raise Problem(f"That file has {df.shape[1]:,} columns; Tally takes up to {MAX_VARIABLES:,}.")
    if (ext in ("html", "csv", "tsv", "txt") or ext in readers.BOOKS) and (figures := textfiles.read_figures(df, known, sep)):
        details["notes"] = [*(details.get("notes") or []), *figures]
    df, legends = legend.read(df, known)
    if legends:
        details["notes"] = [*(details.get("notes") or []), *legends]
    if known and (twice := textfiles.again_note(df, known)):
        details["notes"] = [*(details.get("notes") or []), *twice]
    return df, known, details


NO_DATE = re.compile(r"\b(sort ?codes?|account (no|number)|sku|isbn|(part|serial|phone|telephone|mobile) (no|number)|version)\b", re.I)         # 30-12-45 is a branch of a bank


def without_indents(s: pd.Series) -> pd.Series | None:
    """The answers without the spaces that set some of them in under a heading,
    as a table made to be read does with its wards. None where nothing is set
    in, or where two answers differ in nothing else: the data check asks."""
    words = s.astype("str")
    if not words.str.contains(r"^\s|\s$").any():
        return None
    level = words.str.strip()
    return level if level.nunique() == words.nunique() and not (level == "").any() else None


def maybe_dates(df: pd.DataFrame, told: dict[str, dict] | None = None) -> pd.DataFrame:
    """Text columns that are plainly dates (2026-12-08, 08/12/2026) become
    dates. Only for typed files (CSV, Excel), which carry no types of their
    own. told: filled with what each column of dates settled (textfiles.
    date_notes)."""
    out = df.copy()
    for col in out.columns:
        s = out[col]
        kind = var_type(s)
        if kind == "text" and (s.dtype != object or pd.api.types.infer_dtype(s, skipna=True) == "string") and (level := without_indents(s)) is not None:
            s = out[col] = level
        if kind == "date" or NO_DATE.search(str(col).replace("_", " ")):
            continue
        if kind == "number":
            if (parsed := textfiles.numbered_dates(col, s)) is not None:
                out[col] = parsed
                if told is not None:
                    told[col] = {"way": "", "lost": [], "swap": False, "numbered": f"{s.dropna().iloc[0]:.0f}"}
            continue
        inside = pd.api.types.infer_dtype(s, skipna=True) if s.dtype == object else "string"
        if inside in ("datetime", "date", "datetime64"):
            continue
        if inside != "string":              # cells of more than one kind
            parsed, way, lost, turned = textfiles.sheet_dates(s)
            if parsed is not None:
                out[col] = parsed
            elif (bands := textfiles.bands_back(s)) is not None:
                out[col] = bands[0]
                if told is not None:
                    told[col] = {"way": "", "lost": [], "swap": False, "bands": bands[1]}
                continue
            else:                           # kept as text, and a date with no time to it is not given one
                out[col] = s.map(lambda v: v.date().isoformat() if isinstance(v, dt.datetime) and v.time() == dt.time() else v, na_action="ignore")
            if told is not None and (way or lost or turned):
                told[col] = {"way": way, "lost": lost, "swap": False, "excel": turned}
            continue
        parsed, way, lost = textfiles.dates(s)
        if parsed is not None:
            out[col] = parsed
        elif not way and (found := textfiles.dates_with_no_year(s)) is not None:
            out[col] = found[0]
            if told is not None:
                told[col] = {"way": "", "lost": [], "swap": False, "year": found[1]}
        elif not way and (bands := textfiles.bands_back(s)) is not None:
            out[col] = bands[0]
            if told is not None:
                told[col] = {"way": "", "lost": [], "swap": False, "bands": bands[1]}
        if told is not None and (way or lost):
            told[col] = {"way": way, "lost": lost, "swap": way == "either" and textfiles.could_be_swapped(parsed)}
    return out


LENGTH = re.compile(r"PT(\d+)H(\d+)M(\d+(?:[.,]\d+)?)S")           # how an OpenDocument sheet writes a time


def _open_times(df: pd.DataFrame) -> pd.DataFrame:
    """The times of an OpenDocument sheet. Its reader gives those under a day
    as times of day and the rest as they are written, PT26H07M00S, so a
    column with any of the second is one of lengths of time."""
    for i in range(df.shape[1]):
        s = df.iloc[:, i]
        if pd.api.types.is_numeric_dtype(s) or not (there := s.dropna()).map(lambda v: isinstance(v, str) and LENGTH.fullmatch(v) is not None).any():
            continue

        def long(v):
            if isinstance(v, dt.time):
                return dt.timedelta(hours=v.hour, minutes=v.minute, seconds=v.second, microseconds=v.microsecond)
            found = LENGTH.fullmatch(v) if isinstance(v, str) else None
            return dt.timedelta(hours=int(found[1]), minutes=int(found[2]), seconds=float(found[3].replace(",", "."))) if found else v

        if there.map(lambda v: isinstance(v := long(v), dt.timedelta)).all():
            df.isetitem(i, pd.to_timedelta(s.map(long, na_action="ignore")))
    return df


TICK_BOX = {"1": "True", "0": "False"}


def measured(s: pd.Series, name: str, info: dict) -> pd.Series:
    """Lengths of time, as Excel's [h]:mm:ss and Parquet hold them, as
    numbers: whole days where all of them are, and minutes where not. The
    label then says which. TRUE and FALSE, as a tick box in a sheet comes
    out, are kept as 1 and 0 and go on being read in those words, and so are
    t and f, as a database writes them. Any other column as it is."""
    if not pd.api.types.is_timedelta64_dtype(s):
        if not info.get("values") and (s.dtype == bool or s.dtype == "boolean" or s.dtype == object and pd.api.types.infer_dtype(s, skipna=True) == "boolean"):
            info["values"] = dict(TICK_BOX)
        elif not info.get("values") and len(s) and s.iloc[0] in ("t", "f") and set(s.dropna().unique()) == {"t", "f"} and not re.search(r"sex|gender", f"{name} {info.get('label') or ''}", re.I):
            info["values"] = {"t": "True", "f": "False"}            # as a database writes them out
        return s
    days = s / pd.Timedelta(days=1)
    whole = days.notna().any() and bool((days.dropna() % 1 == 0).all())
    info["label"] = amounts.named(info.get("label") or name, "days" if whole else "minutes")
    return days if whole else (s / pd.Timedelta(minutes=1)).round(6)


NO_HEADING = re.compile(r"^Unnamed: (\d+)(?:_level_\d+)?$")       # what pandas calls a column whose heading was blank


def once_trimmed(a: dict, b: dict) -> bool:
    """Whether two variables of two files are the same heading, q1_, opened
    by a Tally that trimmed it to q1 and by one that keeps it. The label of
    the first still says it."""
    return any(x["name"] == y["name"].rstrip("_") != y["name"] == x.get("label") for x, y in ((a, b), (b, a)))


# "Employment rate (%) [note 1]": where to look for a note, as official statistics write it, and no part of what was measured.
_SEE_NOTE = re.compile(r"\s*\[notes? \d{1,3}(?:(?:, ?| and | & )(?:note )?\d{1,3})*\]", re.I)


def name_and_label(col, taken: set[str]) -> tuple[str, str]:
    """A column's variable name, and the label to keep when the name is not
    the heading as it was. A column with no heading is column_8, labelled
    "Column 8 (no heading)", counted as a person counts. The number of a note
    is left out, unless it is all that tells two columns apart."""
    bare = _SEE_NOTE.sub("", str(col)).strip()
    if bare != str(col) and bare and safe_var_name(bare, set()).lower() not in taken:
        col = bare
    blank = NO_HEADING.match(str(col))
    if blank:
        k = int(blank.group(1)) + 1
        return safe_var_name(f"column_{k}", taken), f"Column {k} (no heading)"
    name = safe_var_name(col, taken)
    return name, (str(col) if str(col) != name else "")


# As LimeSurvey heads a column by its code and its question both: G01Q02[SQ001]. Which do you use? [Bus]
_CODE_THEN_WORDS = re.compile(r"([A-Za-z]\w*(?:\[\w+\])*)\.\s+(\S.*)", re.S)
_ITS_OWN = {"id", "submitdate", "lastpage", "startlanguage", "seed", "startdate", "datestamp", "ipaddr", "token"}


# As KoboToolbox heads one by the groups it is in: household/water_source/well, where water_source is a question and well an answer to it.
_IN_GROUPS = re.compile(r"[\w.-]+(?:/[\w.-]+)*")
_NO_NAME_OF_ITS_OWN = re.compile(r"group_[a-z0-9]{7}", re.I)


def _in_words(path: str, every: set[str]) -> str:
    """The label of a KoboToolbox heading: Household water source [well], as LimeSurvey has it."""
    *parts, last = path.split("/")
    above = "/".join(parts)
    said = lambda parts: " ".join(p.replace("_", " ").strip() for p in parts if not _NO_NAME_OF_ITS_OWN.fullmatch(p))
    words = f"{said(parts)} [{said([last])}]" if above in every else said([*parts, last])
    return words[:1].upper() + words[1:]


def names_and_labels(columns, taken: set[str]) -> list[tuple[str, str]]:
    """name_and_label of each column in turn. The codes are the names, and the
    questions the labels, in a survey program's file that heads it by both."""
    columns = list(columns)
    both = [_CODE_THEN_WORDS.fullmatch(str(c).strip()) for c in columns]
    if all(both) and len({m[1] for m in both} & _ITS_OWN) >= 2:
        return [(safe_var_name(m[1], taken), " ".join(m[2].split())) for m in both]
    every = {str(c).strip() for c in columns}
    if {"_uuid", "_submission_time"} <= every and any("/" in c for c in every) and all(map(_IN_GROUPS.fullmatch, every)):
        return [(safe_var_name(c, taken), _in_words(str(c).strip(), every) if "/" in str(c) else name_and_label(c, set())[1]) for c in columns]
    return [name_and_label(c, taken) for c in columns]


def said_of_blank(col, label: str, s: pd.Series) -> str:
    """The label of a column with no heading, once it is read. R and pandas
    write a first one that counts the rows, or names them, and "Row number"
    says more of it in a result than "Column 1 (no heading)". 5, 6 and 9 are
    what a filter left of one, and 1950, 1951 and 1953 are years."""
    blank = NO_HEADING.match(str(col))
    if not blank or blank.group(1) != "0" or len(s) < 2 or s.isna().any():
        return label
    if pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s):
        x = s.to_numpy(dtype="float64")
        counts = len(x) >= 10 and x[0] >= 0 and (x == np.round(x)).all() and (np.diff(x) > 0).all() and not (x[0] >= 1500 and x[-1] <= 2100)
        return "Row number" if counts or x[0] in (0, 1) and np.array_equal(x, np.arange(len(x)) + x[0]) else label
    return "Row name" if pd.api.types.is_string_dtype(s) and s.is_unique else label


def adopt_frame(df: pd.DataFrame, known: dict[str, dict] | None = None) -> tuple[pd.DataFrame, list[dict]]:
    """Rename the columns to names an expression can use, keep the original
    as the label where there is none, and describe every variable."""
    known = known or {}
    taken: set[str] = set()
    renamed, info = {}, {}
    for col, (name, label) in zip(df.columns, names_and_labels(df.columns, taken)):
        renamed[col] = name
        k = dict(known.get(col) or {})
        if not k.get("label") and label:
            k["label"] = said_of_blank(col, label, df[col])
        info[name] = k
    df = df.rename(columns=renamed)
    df = tidy_frame(pd.DataFrame({n: measured(df[n], n, info[n]) for n in df.columns}, index=df.index))
    df = without_noise(df, info)
    return df, build_variables(df, info)


# ---------------------------------------------------------------- the stored file

@dataclass
class Paths:
    base: str

    def data_for(self, tag: str | None) -> str:
        """The data, under a name of its own for each save (the file's tag);
        "data.parquet" for a file saved before names carried the tag."""
        return f"{self.base}/data-{tag}.parquet" if tag and TAG_RE.match(tag) else f"{self.base}/data.parquet"
    @property
    def meta(self): return f"{self.base}/meta.json"
    @property
    def output(self): return f"{self.base}/output.json"
    @property
    def removed(self): return f"{self.base}/removed.json"
    @property
    def rerun(self): return f"{self.base}/rerun.json"
    @property
    def check(self): return f"{self.base}/check.json"

    def order(self, tag: str | None, name: str, desc: bool) -> str:
        """The cases in order of one variable (Files.case_order), kept for
        this save of the data only. The variable is named by a hash, so no
        name from someone's data is part of a file name."""
        h = hashlib.sha256(name.encode("utf-8")).hexdigest()[:16]
        return f"{self.base}/order-{tag if tag and TAG_RE.match(tag) else '0'}-{h}-{'d' if desc else 'a'}.npy"


MOST_EARLIER = 1000                 # changes still listed that Undo can no longer take back


def undoable(meta: dict, n: int) -> None:
    """Keep the newest n changes in meta's steps, which Undo can take back.
    Those before them stay on record in meta["earlier"] (#331)."""
    steps = list(meta.get("steps") or [])
    past = steps[:max(0, len(steps) - n)]
    meta["steps"] = steps[len(past):]
    if past:
        meta["earlier"] = [*(meta.get("earlier") or []), *past][-MOST_EARLIER:]


def add_step(meta: dict, step: dict | None) -> None:
    """A change, as the file's list of steps shows it: newest last, as many
    as Undo can take back."""
    step = step or {}
    meta["steps"] = (list(meta.get("steps") or []) + [{
        "id": new_id()[:12], "op": str(step.get("op") or "change"), "say": str(step.get("say") or "Data changed."), "at": iso(),
        **({"by": str(step["by"])} if step.get("by") else {}),     # "assistant": a change a connected assistant made (assistant.py)
        **({"o": step["o"]} if step.get("o") is not None else {}),         # its settings, to make it again on a later download (later.py)
    }])
    undoable(meta, UNDO_LEVELS)


_abouts: dict[tuple, tuple] = {}         # what the last few data files say of themselves


def _about(path: str) -> tuple:
    """A data file's own account of its columns, and how pandas is to hold
    each. Kept for the next read: with 3,000 variables this took most of the
    time to read one of them, and a data file is never written over."""
    import pyarrow.parquet as pq

    at = os.stat(path)
    key = (path, at.st_mtime_ns, at.st_size)
    if (held := _abouts.get(key)) is None:
        about = pq.read_metadata(path)
        said = json.loads((about.metadata or {}).get(b"pandas") or b"null")
        held = about, said and {**said, "columns": {c["name"]: c for c in said["columns"]}}
        while len(_abouts) >= 8:
            _abouts.pop(next(iter(_abouts)), None)
        _abouts[key] = held
    return held


def _as_frame(table, types: dict | None) -> pd.DataFrame:
    """An Arrow table in pandas, told only of the columns it has."""
    if types and all(c in types["columns"] for c in table.column_names):
        table = table.replace_schema_metadata({b"pandas": json.dumps({**types, "columns": [types["columns"][c] for c in table.column_names]}).encode()})
    return table.to_pandas()


def write_parquet(df: pd.DataFrame, path: str) -> None:
    """The data as the store keeps it, written straight to a file."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    write_table(pa.Table.from_pandas(df, preserve_index=False), path)


def write_table(table, path: str) -> None:
    """An Arrow table as the store keeps it: every write of the data comes
    through here."""
    import pyarrow.parquet as pq

    pq.write_table(table, path, compression="zstd", row_group_size=ROW_GROUP, use_dictionary=dictionary_columns(table))


FEW_VALUES = 1000   # a column with no more different values than this in its first row group is stored as a dictionary


def dictionary_columns(table) -> list[str]:
    """The columns worth storing as a dictionary of their values: text, and
    numbers or dates with few different values (answer codes). A measure
    with a different value for nearly every case gains nothing from one, and
    Parquet builds it anyway before giving up, which took a third of the
    time of writing a large file. Judged on the first row group; it decides
    only how a column is stored, never what it holds."""
    import pyarrow as pa
    import pyarrow.compute as pc

    out = []
    for i, field in enumerate(table.schema):
        t = field.type
        if pa.types.is_string(t) or pa.types.is_large_string(t) or pa.types.is_dictionary(t):
            out.append(field.name)
        elif (pa.types.is_integer(t) or pa.types.is_floating(t) or pa.types.is_temporal(t)) and pc.count_distinct(table.column(i).slice(0, ROW_GROUP)).as_py() <= FEW_VALUES:
            out.append(field.name)
    return out


def to_parquet_bytes(df: pd.DataFrame) -> bytes:
    import pyarrow as pa
    import pyarrow.parquet as pq

    buf = io.BytesIO()
    table = pa.Table.from_pandas(df, preserve_index=False)
    pq.write_table(table, buf, compression="zstd", row_group_size=ROW_GROUP, use_dictionary=dictionary_columns(table))
    return buf.getvalue()


REMOVED, KEPT_DAYS = "removed", 7   # where a removed file is kept, and how long


class Files:
    """The person's files in the store. Tally runs for one person on their
    own computer, so there is one set of files and no owner to check."""

    def __init__(self, store):
        self.store = store
        self.root = "files"
        self.unnoted: dict[tuple[str, str], str] = {}         # when a project was last saved, where a full disk kept that out of its description

    def paths(self, file_id: str) -> Paths:
        if not ID_RE.match(file_id or ""):
            raise Problem("That file is not here.", 404)
        return Paths(f"{self.root}/{file_id}")

    # -- taking turns
    @contextmanager
    def changing(self, file_id: str, wait: float = 600):
        """Held while a file's data or description is changed, from reading
        it to writing it back, so that a change made meanwhile is built on
        and not lost. The assistant's server is a process of its own and
        takes its turn too. An analysis is never run inside one."""
        base = self.paths(file_id).base
        try:
            with self.store.hold(base, wait):
                yield
        except Busy:
            raise Problem("Another change to this file is still under way. Try again when it has finished.", 409) from None

    @contextmanager
    def changing_output(self, file_id: str):
        """The same for the results kept on it, which are changed quickly
        and never wait for a change to the data."""
        with self.store.hold(self.paths(file_id).output, quick=True):
            yield

    # -- meta
    def read_meta(self, file_id: str) -> dict:
        raw = self.store.read(self.paths(file_id).meta)
        if raw is None:
            raise Problem("That file is not here.", 404)
        try:
            return _description(raw)
        except ValueError:
            return self._mend(file_id)

    def _mend(self, file_id: str) -> dict:
        """The description of a file whose own cannot be read, because the
        disk damaged it. The damaged one is set aside, and in its place goes
        the one kept for Undo from before the last change. With none, the
        file is described afresh from its data, which costs it its labels
        but not a single case. The Report says which it was."""
        p = self.paths(file_id)
        with self.changing(file_id):
            raw = self.store.read(p.meta)
            if raw is None:
                raise Problem("That file is not here.", 404)
            try:
                return _description(raw)        # someone else has mended it since
            except ValueError:
                pass
            meta, kept = None, self._snapshots(file_id)
            while kept and meta is None:
                key = kept.pop()
                try:
                    before = _description(self.store.read(key) or b"")
                    with self._reading():
                        pq_rows(self.local_parquet(before))
                    meta, said = {**before, "id": file_id}, "Tally has gone back to how it was before the last change."
                except (ValueError, Problem):
                    continue                        # damaged too: it goes with the other steps below
            if meta is None:
                meta, said = self._described_afresh(file_id), "Tally has described the file afresh from its data. Every case is here, but the labels, missing codes and weight are lost. If you saved the file as a project, open that instead."
            else:
                undoable(meta, len(kept))
            try:
                # The damaged one stays in its place until the new one takes it, so a full disk leaves it to be mended next time.
                self.store.keep_copy(p.meta, f"{p.base}/meta-damaged-{hashlib.sha256(raw).hexdigest()[:12]}.json")
                self.write_meta(meta)
                for key in self._snapshots(file_id)[len(kept):]:
                    self.store.delete_prefix(key)
                with self.changing_output(file_id):
                    self.write_output(file_id, [{"id": secrets.token_hex(6), "kind": "note", "at": iso(),
                                                 "text": f"The description kept with this file (its variables, labels and settings) was damaged and could not be read. {said}"}, *self.read_output(file_id)])
            except OSError:
                pass                    # the file can be used meanwhile
            return meta

    def _described_afresh(self, file_id: str) -> dict:
        import pyarrow.parquet as pq

        base, best = self.paths(file_id).base, None
        undone = set()                  # newer than the data as it is, and not what the person left
        for key in self._undone(file_id):
            try:
                undone.add(json.loads(self.store.read(key) or b"").get("tag"))
            except (ValueError, AttributeError):
                continue
        for key in self.store.list(base + "/"):
            m = re.fullmatch(r"data(?:-([A-Za-z0-9_-]+))?\.parquet", key[len(base) + 1:])
            if not m:
                continue
            path = self.store.local_path(key)
            rank = (m.group(1) not in undone, path.stat().st_mtime)
            if best is None or rank > best[0]:
                best = (rank, path, m.group(1))
        if best is None:
            raise Problem("That file's description was damaged and its data is not here, so it cannot be opened. Open the original again.", 404)
        with self._reading():
            df = pq.read_table(str(best[1])).to_pandas()
        t = iso()
        return {"id": file_id, "name": "Recovered file", "created_at": t, "opened_at": t, "changed_at": t, "source": {"kind": "made"}, "variables": build_variables(df),
                "weight": None, "design": None, "filter": None, "split": [], "sets": [], "rows": len(df), "bytes": best[1].stat().st_size, "steps": [], **({"tag": best[2]} if best[2] else {})}

    def write_meta(self, meta: dict) -> None:
        self.store.write(self.paths(meta["id"]).meta, json.dumps(meta, ensure_ascii=False).encode("utf-8"), "application/json")

    def list(self) -> list[dict]:
        out = []
        for key in self.store.list(self.root + "/"):
            m = re.match(rf"^{re.escape(self.root)}/([A-Za-z0-9_-]{{22}})/meta\.json$", key)
            if not m:
                continue
            try:
                out.append(summary(self.read_meta(m.group(1))))
            except (Problem, OSError):      # gone as the list was being made, or past mending
                continue
        out.sort(key=lambda f: f["opened_at"], reverse=True)
        return out

    # -- data
    def data_key(self, meta: dict) -> str:
        return self.paths(meta["id"]).data_for(meta.get("tag"))

    def local_parquet(self, meta: dict) -> str:
        """The data file itself, read where it is kept. Each save writes the
        data under a new name (its tag) and the description then points at
        it, so a read that has the old file open is never in the way of a
        save, on Windows either, and never sees half of one."""
        path = self.store.local_path(self.data_key(meta))
        if path is None or not path.is_file():
            raise Problem("That file's data is not here.", 404)
        return str(path)

    @contextmanager
    def _reading(self):
        """Around every read of the data: what a damaged disk leaves is said
        as that, and not as an error in the analysis."""
        import pyarrow as pa

        try:
            yield
        except MemoryError:
            raise
        except (pa.ArrowException, OSError) as e:
            if getattr(e, "errno", None):       # the system's own refusal (too many files open, a drive that has gone), and nothing is known to be damaged
                raise
            raise Problem("This file's data is damaged on the disk and cannot be read. Open the original file, or a project you saved from it, again.") from e

    def check_data(self, meta: dict) -> None:
        """Raises Problem when the data is not there, or not all of it."""
        with self._reading():
            pq_rows(self.local_parquet(meta))

    def _sweep(self, meta: dict) -> None:
        """Data files no description points at any more: the one a save or
        an undo replaced, once nothing has it open (Windows will not delete
        an open file, so one that is busy is left for the next time)."""
        base = self.paths(meta["id"]).base
        keep = {self.data_key(meta).rsplit("/", 1)[-1]}
        for key in [*self._snapshots(meta["id"]), *self._undone(meta["id"])]:          # the data Undo or Redo would bring back
            kept = json.loads(self.store.read(key) or b"{}")
            keep.add(self.paths(meta["id"]).data_for(kept.get("tag")).rsplit("/", 1)[-1])
        for key in self.store.list(base + "/"):
            name = key.rsplit("/", 1)[-1]
            stale_order = name.startswith("order-") and not name.startswith(f"order-{meta.get('tag') if meta.get('tag') and TAG_RE.match(meta['tag']) else '0'}-")
            if key.count("/") == base.count("/") + 1 and (stale_order or name.startswith("data") and name.endswith(".parquet") and name not in keep):
                try:
                    self.store.delete_prefix(key)
                except OSError:
                    pass

    def read_frame(self, meta: dict, columns: list[str] | None = None) -> pd.DataFrame:
        import pyarrow.parquet as pq

        names = {v["name"]: None for v in meta["variables"]}
        cols = [c for c in (columns or names) if c in names]
        with self._reading():
            path = self.local_parquet(meta)
            about, types = _about(path)
            if about.num_row_groups > 1:            # read side by side
                table = pq.read_table(path, columns=cols)
            else:
                with pq.ParquetFile(path, metadata=about) as pf:
                    table = pf.read(columns=cols)
        return _as_frame(table, types)[cols]

    def each_column(self, meta: dict, columns: list[str]):
        """Each of these variables' values, as (name, values), read a few
        together: opening a file of thousands of variables afresh for every
        one of them takes longer than reading them. Never more than a few
        million cells are held at once."""
        few = max(1, min(64, 4_000_000 // max(1, int(meta["rows"]))))
        for i in range(0, len(columns), few):
            frame = self.read_frame(meta, columns[i:i + few])
            for name in columns[i:i + few]:
                yield name, frame[name]

    def batches(self, meta: dict, columns: list[str] | None = None, size: int = 100_000):
        """The data a batch of cases at a time, straight from the file, so
        the whole file is never held at once."""
        import pyarrow.parquet as pq

        names = [v["name"] for v in meta["variables"]]
        cols = [c for c in (columns or names) if c in names]
        with self._reading(), pq.ParquetFile(self.local_parquet(meta)) as pf:
            empty = True
            for batch in pf.iter_batches(batch_size=size, columns=cols):
                empty = False
                yield batch.to_pandas()[cols]
            if empty:
                yield pf.schema_arrow.empty_table().select(cols).to_pandas()[cols]

    def write_csv_to(self, meta: dict, labels: bool, out) -> None:
        """The file as CSV (write_csv) into out, read from disk a batch at a
        time: the same bytes as the whole file at once, in a fraction of the
        memory. How each column is written is found first, a column at a time."""
        labelled = {v["name"]: v for v in meta["variables"]} if labels else {}
        names = [v["name"] for v in meta["variables"]]
        plain = [v["name"] for v in meta["variables"] if v["type"] in ("number", "date") and not (labelled.get(v["name"]) or {}).get("values")]
        types = {name: csv_type(s) for name, s in self.each_column(meta, plain)}
        write_csv(out, names, self.batches(meta, names, CSV_BATCH), types, labelled)

    def read_window(self, meta: dict, columns: list[str], offset: int, limit: int) -> pd.DataFrame:
        """`limit` cases from `offset`, for these variables only, reading
        just the blocks of the file those cases are in."""
        import pyarrow.parquet as pq

        names = [v["name"] for v in meta["variables"]]
        cols = [c for c in columns if c in names]
        offset, limit = max(0, int(offset)), max(0, int(limit))
        with self._reading(), pq.ParquetFile(self.local_parquet(meta)) as pf:
            groups, skip, start = [], 0, 0
            for i in range(pf.metadata.num_row_groups):
                n = pf.metadata.row_group(i).num_rows
                if start + n > offset and start < offset + limit:
                    if not groups:
                        skip = offset - start
                    groups.append(i)
                start += n
                if start >= offset + limit:
                    break
            if not groups:
                return pf.schema_arrow.empty_table().select(cols).to_pandas()[cols]
            return pf.read_row_groups(groups, columns=cols).slice(skip, limit).to_pandas()[cols]

    def case_order(self, meta: dict, name: str, desc: bool = False) -> np.ndarray:
        """The positions of the cases sorted by one variable, for the Data
        view's sorted columns: missing values last whichever way it is
        sorted, and ties in file order (a stable sort both ways). Worked out
        once for each save of the data and kept beside it, so scrolling a
        sorted view sorts nothing. The order is a view only: the file and
        its steps are untouched."""
        key = self.paths(meta["id"]).order(meta.get("tag"), name, desc)
        raw = self.store.read(key)
        if raw:
            try:
                kept = np.load(io.BytesIO(raw), allow_pickle=False)
                if kept.shape == (int(meta.get("rows") or 0),):
                    return kept
            except ValueError:
                pass
        s = self.read_frame(meta, [name])[name]
        missing = s.isna().to_numpy()
        if s.dtype == object or pd.api.types.is_string_dtype(s):
            s = s.where(~missing, None).astype("object").map(lambda v: v if v is None else str(v))
            missing = missing | (s == "").to_numpy()
        rank = pd.Series(s).where(~missing).rank(method="dense").to_numpy()
        key_ = np.where(missing, np.inf, -rank if desc else rank)
        order = np.argsort(key_, kind="stable").astype(np.int64)
        buf = io.BytesIO()
        np.save(buf, order, allow_pickle=False)
        self.store.write(key, buf.getvalue(), "application/octet-stream")
        return order

    def read_cases(self, meta: dict, columns: list[str], positions: np.ndarray) -> pd.DataFrame:
        """These cases, by position and in this order, for these variables:
        only the blocks of the file the cases are in are read."""
        import pyarrow as pa
        import pyarrow.parquet as pq

        names = [v["name"] for v in meta["variables"]]
        cols = [c for c in columns if c in names]
        positions = np.asarray(positions, dtype=np.int64)
        with self._reading(), pq.ParquetFile(self.local_parquet(meta)) as pf:
            if not len(positions):
                return pf.schema_arrow.empty_table().select(cols).to_pandas()[cols]
            starts = np.cumsum([0] + [pf.metadata.row_group(i).num_rows for i in range(pf.metadata.num_row_groups)])
            group_of = np.searchsorted(starts, positions, side="right") - 1
            wanted = sorted(set(group_of.tolist()))
            table = pa.concat_tables([pf.read_row_group(g, columns=cols) for g in wanted])
            first = {g: int(sum(int(starts[w + 1] - starts[w]) for w in wanted[:k])) for k, g in enumerate(wanted)}
            at = np.array([first[g] + int(p - starts[g]) for g, p in zip(group_of.tolist(), positions.tolist())], dtype=np.int64)
            return table.take(pa.array(at)).to_pandas()[cols]

    # -- writing
    def save(self, meta: dict, df: pd.DataFrame, *, keep_undo: bool = True, known: dict | None = None, step: dict | None = None) -> dict:
        """Write the data and its description. Variables are described again
        from the data, keeping labels and the rest by name. keep_undo: the
        file as it was is kept for Undo, and step (what was done, in the
        person's words) is added to the file's steps."""
        df = tidy_frame(df)
        info = {v["name"]: v for v in meta.get("variables", [])}
        info.update(known or {})
        meta["variables"] = build_variables(df, info)
        return self._settle(meta, len(df), lambda path: write_parquet(df, path), keep_undo, step)

    def save_pieces(self, meta: dict, columns: list[str], take: Callable, rows: int, *, known: dict | None = None, step: dict | None = None, batch: int = 8) -> dict:
        """save() for data too big to hold whole in pandas, given as
        take(names), which gives those columns with every case (as a DuckDB
        step leaves them, duck.py). Each batch of columns is tidied,
        described and made a compact Arrow column, as Files.adopt does, so
        the same data gives the same file and description as save()."""
        import pyarrow as pa

        info = {v["name"]: v for v in meta.get("variables", [])}
        info.update(known or {})
        variables, arrays, empties = [], [], {}
        for i in range(0, len(columns), batch):
            got = take(columns[i:i + batch])
            if len(got) != rows:
                raise Problem("The data changed while it was being saved. Try again.")
            frame = tidy_frame(got.reset_index(drop=True))
            del got
            variables += build_variables(frame, info, part=True)
            arrays += pa.Table.from_pandas(frame, preserve_index=False, nthreads=None if len(frame) > 100_000 else 1).columns
            empties |= dict(frame.iloc[:0].items())
            del frame
        _seen_together(variables, info, lambda n: arrays[columns.index(n)].to_pandas())
        table = pa.Table.from_arrays(arrays, names=list(columns))
        table = table.replace_schema_metadata(pa.Table.from_pandas(pd.DataFrame(empties), preserve_index=False).schema.metadata)
        meta["variables"] = variables
        return self._settle(meta, rows, lambda path: write_table(table, path), True, step)

    def _settle(self, meta: dict, rows: int, write: Callable, keep_undo: bool, step: dict | None) -> dict:
        """The rest of a save, once the variables are described: what
        hangs on variables that have gone, then the data written under a new
        tag, the step, and the description."""
        p = self.paths(meta["id"])
        names = {v["name"] for v in meta["variables"]}
        if meta.get("weight") not in names:
            meta["weight"] = None
        design = meta.get("design") if meta.get("weight") else None
        if design:       # a stratum or cluster variable that has gone takes that part of the design with it
            design = {**design, **{k: (design.get(k) if design.get(k) in names else None) for k in ("strata", "cluster")}}
            if design.get("kind", "survey") == "survey" and not design["strata"] and not design["cluster"]:
                design = None
        meta["design"] = design
        meta["split"] = [s for s in meta.get("split") or [] if s in names]
        meta["sets"] = [s for s in meta.get("sets") or [] if all(v in names for v in s.get("vars", []))]
        meta["rows"] = int(rows)
        meta["changed_at"] = iso()
        meta["tag"] = new_id()[:12]
        meta["bytes"] = self.store.write_with(p.data_for(meta["tag"]), write)
        if keep_undo:               # only once the new data is safely written
            self.record_step(meta, step)
        else:
            meta["steps"] = []
            self.store.delete_prefix(f"{p.base}/redo/")
        self.write_meta(meta)
        self._sweep(meta)
        return meta

    def save_columns(self, meta: dict, cols: pd.DataFrame, *, known: dict | None = None, step: dict | None = None) -> dict:
        """Write a change that touched only these columns (each replaced, or
        added at the end): the rest of the file is copied across by Arrow
        from the stored file, never through pandas, and only these
        variables are described again. The same file and description as
        save() with the whole data, in the memory of the columns changed."""
        import pyarrow as pa
        import pyarrow.parquet as pq

        p = self.paths(meta["id"])
        if len(cols) != int(meta.get("rows", -1)):
            raise ValueError("save_columns needs every case")
        with self._reading():
            table = pq.read_table(self.local_parquet(meta))
        cols = tidy_frame(cols)
        info = {v["name"]: v for v in meta.get("variables", [])}
        info.update(known or {})
        described = {v["name"]: v for v in build_variables(cols, info)}
        empty = table.schema.empty_table().to_pandas()
        for name in cols.columns:
            column = pa.Table.from_pandas(cols[[name]], preserve_index=False).column(0)
            if name in table.column_names:
                table = table.set_column(table.column_names.index(name), name, column)
                empty[name] = cols[name].iloc[:0]
            else:
                table = table.append_column(name, column)
                empty[name] = cols[name].iloc[:0]
        # The pandas description stored with the data, as save() would write it for the whole frame.
        table = table.replace_schema_metadata(pa.Table.from_pandas(empty, preserve_index=False).schema.metadata)
        had = {v["name"] for v in meta["variables"]}
        variables = [described.get(v["name"], v) for v in meta["variables"]]
        variables += [described[n] for n in cols.columns if n not in had]
        meta["variables"] = variables
        meta["changed_at"] = iso()
        meta["tag"] = new_id()[:12]

        meta["bytes"] = self.store.write_with(p.data_for(meta["tag"]), lambda path: write_table(table, path))
        self.record_step(meta, step)
        self.write_meta(meta)
        self._sweep(meta)
        return meta

    def adopt(self, name: str, df, known: dict[str, dict] | None = None, source: dict | None = None, batch: int = 8, dates: bool = False) -> dict:
        """A data file just read, made a new file of Tally's: the same file
        and description as create(name, *adopt_frame(maybe_dates(df) if dates
        else df, known)), worked a batch of columns at a time. Each batch is
        taken out of df (which is left empty), or read from the file when df
        is a Pieces (read_in_pieces), then tidied, described and turned into
        compact Arrow columns. So the whole file is never held twice over in
        pandas, or, read in pieces, never held whole at all; and each column
        is tidied and described once rather than twice."""
        import pyarrow as pa

        if isinstance(df, pd.DataFrame) and df.columns.has_duplicates:        # cannot be taken out a column at a time by name
            df, variables = adopt_frame(maybe_dates(df) if dates else df, known)
            return self.create(name, df, {v["name"]: v for v in variables}, source)
        told: dict[str, dict] = {}
        if isinstance(df, Pieces):
            original, take = list(df.columns), df.take
            rows = None
        else:
            original, rows = list(df.columns), len(df)
            # The columns are held by name and the frame emptied in one step: taking them out of the
            # frame one at a time rebuilds its list of blocks each time, which took 11 s on a file of
            # 1,000 columns (#32). Each column still goes as it is taken, as it did from the frame.
            held = {c: df[c] for c in original}
            df.drop(columns=original, inplace=True)

            def take(cols):
                return pd.DataFrame({c: held.pop(c) for c in cols})
        known = known or {}
        taken: set[str] = set()
        info: dict[str, dict] = {}
        named_as = names_and_labels(original, taken)
        names = [n for n, _ in named_as]
        variables, arrays, empties = [], [], {}
        for i in range(0, len(original), batch):
            got = take(original[i:i + batch])
            if dates:
                got = maybe_dates(got, told)
            if rows is None:
                rows = len(got)
                if not rows:
                    raise Problem("That file has column names but no rows of data.")
            if len(got) != rows:
                raise Problem("That file changed while it was being read. Open it again.")
            index = pd.RangeIndex(rows)
            for col, (n, label) in zip(original[i:i + batch], named_as[i:i + batch]):          # once read, as only then is all of it known
                info[n] = dict(known.get(col) or {})
                if not info[n].get("label") and label:
                    info[n]["label"] = said_of_blank(col, label, got[col])
            part, each = {}, dict(got.items())                  # by name, as a column taken out of a frame rebuilds it
            del got
            for col, n in zip(original[i:i + batch], names[i:i + batch]):
                s = each.pop(col)
                s.index = index
                part[n] = measured(s, n, info[n])
            frame = without_noise(tidy_frame(pd.DataFrame(part, index=index)), info)
            del part
            variables += build_variables(frame, info, part=True)
            arrays += pa.Table.from_pandas(frame, preserve_index=False, nthreads=None if len(frame) > 100_000 else 1).columns
            empties |= dict(frame.iloc[:0].items())
            del frame
        # Dates that could be read either way go by the file's others, when those are all American.
        unsure = [c for c in told if told[c]["swap"]]
        by_others = {d["way"] for d in told.values()} >= {"month"} and not any(d["way"] in ("day", "both") for d in told.values())
        for col in unsure:
            at = original.index(col)
            if by_others:
                told[col]["turned"] = True
                turned = pd.DataFrame({names[at]: textfiles.swap_day_and_month(arrays[at].to_pandas())})
                variables[at] = build_variables(turned, info)[0]
                arrays[at] = pa.Table.from_pandas(turned, preserve_index=False).column(0)
            else:
                variables[at]["either_way"] = True
        _seen_together(variables, info, lambda n: arrays[names.index(n)].to_pandas())
        notes = [*(df.notes if isinstance(df, Pieces) else (source or {}).get("notes") or []), *textfiles.date_notes(told)]
        named, held_sets, taken_sets = dict(zip(original, names)), [], set()
        for s in (source or {}).get("sets") or []:
            held_sets.append({**s, "name": safe_var_name(s["name"], taken_sets), "label": clean_name(s["label"] or s["name"], 200), "vars": [named[v] for v in s["vars"]]})
        source = {k: v for k, v in (source or {"kind": "made"}).items() if k not in ("notes", "sets")} | ({"notes": notes} if notes else {})
        table = pa.Table.from_arrays(arrays, names=names)
        table = table.replace_schema_metadata(pa.Table.from_pandas(pd.DataFrame(empties), preserve_index=False).schema.metadata)
        t = iso()
        meta = {
            "id": new_id(), "name": clean_name(name) or "Untitled",
            "created_at": t, "opened_at": t, "changed_at": t,
            "source": source, "variables": variables, "weight": None, "design": None, "filter": None, "split": [], "sets": held_sets,
            "rows": int(rows), "tag": new_id()[:12], "steps": [],
        }
        meta["bytes"] = self.store.write_with(self.paths(meta["id"]).data_for(meta["tag"]), lambda path: write_table(table, path))
        self.write_meta(meta)
        return meta

    def create(self, name: str, df: pd.DataFrame, variables_known: dict | None = None, source: dict | None = None, **extra) -> dict:
        t = iso()
        meta = {
            "id": new_id(), "name": clean_name(name) or "Untitled",
            "created_at": t, "opened_at": t, "changed_at": t,
            "source": source or {"kind": "made"}, "variables": [], "weight": None, "design": None, "filter": None, "split": [], "sets": [],
        }
        meta.update(extra)
        return self.save(meta, df, keep_undo=False, known=variables_known)

    # -- undo
    def _snapshots(self, file_id: str) -> list[str]:
        base = self.paths(file_id).base
        return sorted(k for k in self.store.list(f"{base}/undo/") if UNDO_RE.match(k.rsplit("/", 1)[-1]))

    def snapshot(self, file_id: str) -> None:
        """Before a change: keep the description as it stands, for Undo. Its
        data file stays where it is (each save writes a new one), and is
        kept while a kept description names it. The newest UNDO_LEVELS are
        kept, fewer when the data they hold would pass UNDO_BYTES; always
        at least the newest."""
        p = self.paths(file_id)
        old = self.store.read(p.meta)
        if old is None:
            return
        kept = self._snapshots(file_id)
        seq = int(kept[-1].rsplit("/", 1)[-1][:6]) + 1 if kept else 1
        self.store.write(f"{p.base}/undo/{seq:06d}.json", old, "application/json")
        kept = self._snapshots(file_id)
        current = json.loads(old).get("tag")
        while len(kept) > 1:
            sizes, seen = 0, {current}
            for key in kept:
                tag = (json.loads(self.store.read(key) or b"{}")).get("tag")
                if tag not in seen:
                    seen.add(tag)
                    sizes += self.store.size(p.data_for(tag)) or 0
            if len(kept) <= UNDO_LEVELS and sizes <= UNDO_BYTES:
                break
            self.store.delete_prefix(kept.pop(0))

    def record_step(self, meta: dict, step: dict | None) -> None:
        """A change is about to be written in meta: keep the file as it
        stands for Undo, and add the change to meta's steps. The steps are
        never more than the changes Undo can take back."""
        self.snapshot(meta["id"])
        if self._undone(meta["id"]):        # what was undone no longer follows from this, so neither is its data wanted
            self.store.delete_prefix(f"{self.paths(meta['id']).base}/redo/")
            self._sweep(meta)
        add_step(meta, step)
        undoable(meta, len(self._snapshots(meta["id"])))

    def undo(self, file_id: str, to: str | None = None) -> dict:
        """Take back the newest change; with to (a step's id), that step and
        every one after it. A rename, saving as a project and the report's
        theme are not changes to the data, and stay."""
        with self.changing(file_id):
            return self._undo(file_id, to)

    def _undo(self, file_id: str, to: str | None) -> dict:
        kept = self._snapshots(file_id)
        if not kept:
            raise Problem("There is nothing to undo.")
        current = self.read_meta(file_id)
        levels = 1
        if to is not None:
            ids = [s.get("id") for s in current.get("steps") or []]
            if to not in ids:
                raise Problem("That step is not there to undo.", 404)
            levels = len(ids) - ids.index(to)
            if levels > len(kept):
                raise Problem("That step is too far back to undo.")
        meta = self._as_now(json.loads(self.store.read(kept[-levels])), current)
        if self.store.size(self.data_key(meta)) is None:
            raise Problem("The data from before that change is no longer there, so it cannot be undone.")
        self._keep_undone(file_id, kept[-levels + 1:] if levels > 1 else [])
        left = len(kept) - levels
        undoable(meta, left)        # the steps the changes still kept can undo
        self.write_meta(meta)
        for key in kept[-levels:]:
            self.store.delete_prefix(key)
        self._sweep(meta)
        return meta

    def _as_now(self, meta: dict, current: dict) -> dict:
        """An earlier or a later state of the file, with what is no change to the data as it is now."""
        meta["name"] = current.get("name") or meta["name"]
        if current.get("project"):
            meta["project"] = current["project"]
        meta.pop("report", None)
        if "report" in current:
            meta["report"] = current["report"]
        meta["changed_at"] = meta["opened_at"] = iso()
        return meta

    # -- redo
    def _undone(self, file_id: str) -> list[str]:
        """The descriptions Redo would bring back, the next one last."""
        return sorted(k for k in self.store.list(f"{self.paths(file_id).base}/redo/") if UNDO_RE.match(k.rsplit("/", 1)[-1]))

    def _keep_undone(self, file_id: str, between: list[str]) -> None:
        """Before an undo: the file as it stands goes on Redo's pile, and on
        top of it the states between it and the one gone back to."""
        p = self.paths(file_id)
        there = self._undone(file_id)
        if there and not self._follows(file_id, self.read_meta(file_id)):
            self.store.delete_prefix(f"{p.base}/redo/")
            there = []
        seq = int(there[-1].rsplit("/", 1)[-1][:6]) if there else 0
        for key in [p.meta, *reversed(between)]:
            seq += 1
            self.store.write(f"{p.base}/redo/{seq:06d}.json", self.store.read(key), "application/json")

    def _follows(self, file_id: str, meta: dict) -> dict | None:
        """The step Redo would do again, when what is kept for it is one change on from the file as it is."""
        there = self._undone(file_id)
        if not there:
            return None
        try:
            after = json.loads(self.store.read(there[-1]) or b"")
        except ValueError:
            return None
        now, then = ([s.get("id") for s in [*(m.get("earlier") or []), *(m.get("steps") or [])]] for m in (meta, after))
        if not then or then[-2:-1] != now[-1:]:
            return None
        return after["steps"][-1] if after.get("steps") and self.store.size(self.data_key(after)) is not None else None

    def can_redo(self, meta: dict) -> str | None:
        """What the change Redo would do again said, or None when there is none."""
        step = self._follows(meta["id"], meta)
        return str(step.get("say") or "") if step else None

    def redo(self, file_id: str, times: int = 1) -> dict:
        """Do again the change undone last, or that many of them."""
        with self.changing(file_id):
            meta = self.read_meta(file_id)
            for done in range(max(1, times)):
                if not self._follows(file_id, meta):
                    if done:
                        break
                    raise Problem("There is nothing to redo.")
                key = self._undone(file_id)[-1]
                after = self._as_now(json.loads(self.store.read(key)), meta)
                self.snapshot(file_id)
                undoable(after, len(self._snapshots(file_id)))
                self.write_meta(after)
                self.store.delete_prefix(key)
                meta = after
            self._sweep(meta)
            return meta

    def can_undo(self, file_id: str) -> bool:
        return bool(self._snapshots(file_id))

    def count_said(self, meta: dict) -> bool:
        """Count what each variable's missing codes leave, where only the
        codes have changed since its data was read (says). True when there
        was something to count."""
        due = [v for v in meta["variables"] if (v.get("missing") or v.get("missing_range")) and "said" not in (v.get("stats") or {"said": None})]
        for v, (_, s) in zip(due, self.each_column(meta, [v["name"] for v in due])):         # so that a wide file is never all in memory
            says(v, s)
        return bool(due)

    def opened(self, meta: dict) -> dict:
        """Note when the file was last opened, for the list of recent files:
        at most once an hour, so reading a file does not rewrite it every
        time."""
        if (now() - parse_iso(meta["opened_at"])).total_seconds() > 3600:
            try:
                with self.changing(meta["id"], wait=0):
                    meta = {**self.read_meta(meta["id"]), "opened_at": iso()}
                    self.count_said(meta)       # a file described before this was counted
                    self.write_meta(meta)
            except (Problem, OSError):      # it is being changed, or the disk is full: neither should keep the person from reading it
                pass
        return meta

    # -- files the person has removed, kept a week in case they are wanted after all
    def remove(self, file_id: str) -> bool:
        """Out of the list, with its results and its undo steps, all of it
        kept as it is for KEPT_DAYS. False when the disk had no room even
        for the note of when, so that it went for good."""
        from .saving import kind

        # The results' turn too: one kept as the file goes would leave a folder that nothing lists.
        with self.changing(file_id), self.changing_output(file_id):
            base = self.paths(file_id).base
            try:
                self.store.write(f"{base}/gone.json", json.dumps({"at": iso()}).encode("utf-8"), "application/json")
            except OSError as e:
                if kind(e) != "full":   # held by another program, say: the file stays, and the person can try again
                    raise
                self.store.delete_prefix(base)      # removing it may be meant to make room
                return False
            self.store.delete_prefix(self._kept(file_id))
            self.store.move_folder(base, self._kept(file_id))
        self.forget_old()
        return True

    def _kept(self, file_id: str) -> str:
        self.paths(file_id)             # only an id is part of a path
        return f"{REMOVED}/{file_id}"

    def removed_files(self) -> list[dict]:
        """What can be brought back, the last removed first."""
        out = []
        for key in self.store.list(REMOVED + "/"):
            m = re.fullmatch(rf"{REMOVED}/([A-Za-z0-9_-]{{22}})/gone\.json", key)
            if not m:
                continue
            base = self._kept(m.group(1))
            try:
                at = json.loads(self.store.read(key) or b"")["at"]
                meta = _description(self.store.read(f"{base}/meta.json") or b"")
                parse_iso(at)
            except (ValueError, KeyError, TypeError, OSError):
                continue
            try:
                results = sum(isinstance(r, dict) and r.get("kind") not in ("note", "heading") for r in json.loads(self.store.read(f"{base}/output.json") or b"[]"))
            except (ValueError, TypeError, OSError):
                results = 0
            out.append({**summary(meta), "removed_at": at, "results": results, "size": sum(self.store.size(k) or 0 for k in self.store.list(base))})
        return sorted(out, key=lambda f: f["removed_at"], reverse=True)

    def bring_back(self, file_id: str) -> dict:
        with self.changing(file_id):
            if self.store.read(f"{self._kept(file_id)}/meta.json") is None:
                raise Problem("That file is not kept any more.", 404)
            if self.store.read(self.paths(file_id).meta) is None:
                self.store.delete_prefix(self.paths(file_id).base)          # what a run finishing late may have left there
                self.store.move_folder(self._kept(file_id), self.paths(file_id).base)
            self.store.delete_prefix(f"{self.paths(file_id).base}/gone.json")
            return self.read_meta(file_id)

    def forget(self, file_id: str) -> None:
        """A removed file, deleted for good."""
        with self.changing(file_id):
            self.store.delete_prefix(self._kept(file_id))

    def forget_old(self) -> None:
        """The removed files whose week is over. One too damaged to be on
        the list goes by the age of what is there."""
        when = {f["id"]: parse_iso(f["removed_at"]) for f in self.removed_files()}
        for file_id in {key.split("/")[1] for key in self.store.list(REMOVED + "/")}:
            if ID_RE.match(file_id) and (now() - (when.get(file_id) or self.store.changed(self._kept(file_id)))).days >= KEPT_DAYS:
                self.forget(file_id)

    def duplicate(self, file_id: str, name: str | None = None) -> dict:
        with self.changing(file_id):
            return self._duplicate(file_id, name)

    def together(self, ids: list[str], look: bool = False) -> dict | None:
        """Files with the same headings, such as an export for each month,
        put one under another as a new file. look: only whether they can be,
        and what to say; None where they cannot. Files whose answers are not
        labelled alike are for Add cases (waves.py), which lines those up."""
        metas = [self.read_meta(i) for i in dict.fromkeys(ids)]
        if not 2 <= len(metas) <= MOST_TOGETHER or sum(int(m.get("rows") or 0) for m in metas) > MOST_ROWS_TOGETHER:
            return None
        coded = [(v["name"].casefold(), json.dumps([v.get(k) for k in ("values", "missing", "missing_range")], sort_keys=True)) for m in metas for v in m["variables"]]
        if len(set(coded)) > len({name for name, _ in coded}):
            return None
        names = sheets.told_apart([m["name"] for m in metas])
        if len(set(names)) < len(names) or len(sheets.alike(list(zip(names, ([v["name"] for v in m["variables"]] for m in metas))), files=True)) < len(metas):
            return None
        if look:
            return {"files": [m["name"] for m in metas]}
        order = sorted(range(len(metas)), key=lambda i: sheets.in_turn(names[i]))
        kinds: dict[str, set[str]] = {}
        for m in metas:
            for v in m["variables"]:
                kinds.setdefault(v["name"].casefold(), set()).add(v["type"])
        parts = []
        for i in order:
            df = self.read_frame(metas[i])
            for v in metas[i]["variables"]:
                if len(kinds[v["name"].casefold()]) > 1:                # numbers here and words there: words, for the data check to speak of
                    df[v["name"]] = as_written(df[v["name"]])
            parts.append((names[i], df, {v["name"]: {k: v[k] for k in ("label", "either_way", "signed", "values", "missing", "missing_range") if v.get(k)} for v in metas[i]["variables"]}, []))
        df, known, notes = sheets.together(parts, [], "File")
        same = os.path.commonprefix([m["name"].casefold() for m in metas]).rstrip(" _-.(")
        title = clean_name(metas[0]["name"][:len(same)]) if len(same) >= 3 else f"{len(metas):,} files together"
        return self.adopt(title, df, known, {"kind": "together", "of": [metas[i]["name"] for i in order], "format": f"{len(metas):,} files", "notes": notes})

    def _duplicate(self, file_id: str, name: str | None) -> dict:
        meta = self.read_meta(file_id)
        new = dict(meta)
        new["id"] = new_id()
        new["name"] = clean_name(name or f"{meta['name']} (copy)")
        new["created_at"] = new["opened_at"] = new["changed_at"] = iso()
        new["source"] = {"kind": "copy", "of": meta["name"]}
        if new.pop("project", None):  # a copy is not the project it came from, but its report looks the same
            new.setdefault("report", {"theme": None})
        undoable(new, 0)              # nor has it anything to undo, though the changes behind it stay on record
        new["base"] = base_of_file(meta)
        src, dst = self.paths(file_id), self.paths(new["id"])
        if not self.store.keep_copy(self.data_key(meta), dst.data_for(new.get("tag"))):
            raise Problem("That file's data is not here.", 404)
        self.write_meta(new)
        return new

    # -- output (the results run on a file)
    def read_output(self, file_id: str) -> list[dict]:
        """The results kept on a file. Ones that cannot be read (two writes
        at once could mix them, before each had a file of its own) are set
        aside and not deleted, with a note saying so, because a damaged
        Report must not keep the person from their data."""
        try:
            return self._output(file_id)
        except ValueError:
            pass
        p = self.paths(file_id)
        with self.changing_output(file_id):
            try:
                return self._output(file_id)
            except ValueError:
                self.store.move(p.output, f"{p.base}/output-damaged-{new_id()[:12]}.json")
                items = [{"id": secrets.token_hex(6), "kind": "note", "at": iso(),
                          "text": "The Report kept with this file was damaged and could not be read, so it starts afresh here. The data is as it was. The damaged Report is still in Tally's data folder."}]
                self.write_output(file_id, items)
                return items

    def _output(self, file_id: str) -> list[dict]:
        raw = self.store.read(self.paths(file_id).output)
        return json.loads(raw) if raw else []

    def write_output(self, file_id: str, items: list[dict]) -> None:
        self.store.write(self.paths(file_id).output, json.dumps(items, ensure_ascii=False).encode("utf-8"), "application/json")

    def add_to_output(self, file_id: str, new: list[dict], room) -> None:
        """New results after those kept, which room(items) may refuse. What is
        there already is not written out afresh: in a Report of hundreds of
        results that took longer than the analysis."""
        key = self.paths(file_id).output
        with self.changing_output(file_id):
            kept = self.read_output(file_id)
            room(kept)
            raw = (self.store.read(key) or b"[]").rstrip()
            more = json.dumps(new, ensure_ascii=False).encode("utf-8")
            self.store.write(key, raw[:-1] + (b", " if kept else b"") + more[1:], "application/json")

    def read_removed(self, file_id: str) -> list[dict]:
        """What was last taken out of the Report, so that Undo can put it
        back even after the engine has restarted, as it does when a person
        stops an analysis: the oldest first, each {"item", "before": the ids
        that were above it}. Never part of a project or a copy."""
        raw = self.store.read(self.paths(file_id).removed)
        try:
            return json.loads(raw) if raw else []
        except ValueError:
            return []

    def write_removed(self, file_id: str, items: list[dict]) -> None:
        self.store.write(self.paths(file_id).removed, json.dumps(items, ensure_ascii=False).encode("utf-8"), "application/json")

    def read_rerun(self, file_id: str) -> list[dict]:
        """The results as they were before the last of them were run again,
        for its Undo, each {"item", "again": the mark of the one in its place}."""
        raw = self.store.read(self.paths(file_id).rerun)
        try:
            return json.loads(raw) if raw else []
        except ValueError:
            return []

    def write_rerun(self, file_id: str, items: list[dict]) -> None:
        self.store.write(self.paths(file_id).rerun, json.dumps(items, ensure_ascii=False).encode("utf-8"), "application/json")

    def read_check(self, file_id: str) -> dict | None:
        """The data check's last answer for this file, kept beside the data
        so that it is worked out once for each change and not at every
        opening. It names variables and quotes values, so it lives where the
        data does and goes when the data goes."""
        raw = self.store.read(self.paths(file_id).check)
        try:
            return json.loads(raw) if raw else None
        except ValueError:
            return None

    def write_check(self, file_id: str, answer: dict) -> None:
        try:
            self.store.write(self.paths(file_id).check, json.dumps(answer, ensure_ascii=False).encode("utf-8"), "application/json")
        except OSError:         # a full disk: the check is still an answer, and is worked out again next time
            pass


def _description(raw: bytes) -> dict:
    """A file's description as it is kept. ValueError when it is not one."""
    meta = json.loads(raw, parse_constant=lambda _: None)       # an open end was once kept as Infinity, which no answer can carry
    if not isinstance(meta, dict) or not isinstance(meta.get("variables"), list):
        raise ValueError("not a file's description")
    return meta


def pq_rows(path: str) -> int:
    """How many cases a data file says it holds: reads its last few bytes only."""
    import pyarrow.parquet as pq

    return pq.read_metadata(path).num_rows


def summary(meta: dict) -> dict:
    return {
        "id": meta["id"], "name": meta["name"], "rows": meta.get("rows", 0), "variables": len(meta.get("variables", [])),
        "bytes": meta.get("bytes", 0), "created_at": meta["created_at"], "opened_at": meta["opened_at"],
        "source": meta.get("source", {}), "weight": meta.get("weight"),
        "project_path": (meta.get("project") or {}).get("path"),
    }


# ---------------------------------------------------------------- what an analysis reads

BASES = ("valid", "asked")


def base_of_file(meta: dict | None) -> str:
    """What a file's percentages are out of.

      "valid"  the cases that gave an answer: values marked as missing are
               left out, as SPSS does unless told otherwise. The usual base.
      "asked"  everyone who was asked: values marked as missing ("don't
               know", "refused") count as answers in Frequencies, Crosstabs
               and Tables, and only blanks (not asked) are left out. Many
               published surveys report their figures this way.

    Averages, tests on averages and models leave marked values out whatever
    the base: a code of 98 is not a number to average."""
    meta = meta or {}
    if meta.get("base") in BASES:
        return meta["base"]
    return "valid"


def missing_codes(var: dict) -> list:
    """A variable's own "missing" codes as its column holds them. A code
    typed for a text variable may have been read as a number, so 99 is
    looked for as the text "99" and not only as "99.0"."""
    codes = var.get("missing") or []
    if var["type"] == "number":
        return [float(c) for c in codes if isinstance(c, (int, float)) or re.fullmatch(r"-?\d+(\.\d+)?", str(c))]
    if var["type"] == "date":
        days = (pd.to_datetime(c, errors="coerce") for c in codes if isinstance(c, str))
        return [d for d in days if not pd.isna(d)]
    return list(dict.fromkeys(t for c in codes for t in (code_key(c), str(c))))


def missing_mask(series: pd.Series, var: dict) -> pd.Series:
    """True where a value is one of the variable's own "missing" codes."""
    mask = pd.Series(False, index=series.index)
    codes = missing_codes(var)
    if codes:
        mask |= series.isin(codes)
    span = var.get("missing_range")
    if span and var["type"] == "number":
        lo = -np.inf if span[0] is None else float(span[0])
        hi = np.inf if span[1] is None else float(span[1])
        mask |= (series >= lo) & (series <= hi)
    return mask


def apply_missing(df: pd.DataFrame, meta: dict) -> pd.DataFrame:
    by_name = {v["name"]: v for v in meta["variables"]}
    out = df.copy()
    for col in out.columns:
        v = by_name.get(col)
        if v and (v.get("missing") or v.get("missing_range")):
            out[col] = out[col].mask(missing_mask(out[col], v))
    return out


# ---------------------------------------------------------------- writing a file out

def formulas_as_text(book) -> None:
    """Before an Excel workbook is saved. openpyxl writes text that begins
    with "=" as a formula, which Excel would work out when the download is
    opened. What a person's data holds is data, so every such cell goes back
    to being text, as it was typed."""
    for sheet in book.worksheets:
        for row in sheet.iter_rows():
            for c in row:
                if c.data_type == "f":
                    c.data_type = "s"


def with_labels(s: pd.Series, values: dict, as_text: bool = False) -> pd.Series:
    """Each code replaced by its label, looked up once a distinct value
    rather than once a case. A code with no label stays as it is, or, with
    as_text, is written as the number it is (3, not 3.0)."""
    dates = pd.api.types.is_datetime64_any_dtype(s)     # a date's key is the date as the page shows it
    key = json_value if dates else code_key

    def keep(v):
        if not as_text:
            return v
        return key(v) if dates or isinstance(v, (float, np.floating, int, np.integer)) else str(v)
    lookup = {v: values.get(key(v), keep(v)) for v in s.dropna().unique()}
    out = s.map(lookup)
    return out.astype(object).where(s.notna(), None) if as_text else out


CSV_BATCH = 100_000


def whole_numbers(s: pd.Series) -> bool:
    """A column of numbers that are all whole and exact as floats, so it is
    written 3 rather than 3.0, and an identifier in full."""
    if not pd.api.types.is_float_dtype(s):
        return False
    v = s.to_numpy(dtype="float64", na_value=np.nan)
    ok = v[~np.isnan(v)]
    return bool(len(ok)) and bool(np.all(np.isfinite(ok))) and bool(np.all(ok == np.floor(ok))) and bool(np.all(np.abs(ok) < 2**53))


def csv_type(s: pd.Series):
    """What a column is written to a CSV as, decided over all its cases so
    that every batch is written alike: whole numbers, days, or a date and
    time to as fine a part of a second as it holds. None: as it is."""
    import pyarrow as pa

    if whole_numbers(s):
        return pa.int64()
    if not pd.api.types.is_datetime64_any_dtype(s):
        return None
    held = s.dropna().dt.tz_localize(None)
    if (held == held.dt.normalize()).all():
        return pa.date32()
    return pa.timestamp(next((unit for unit in ("s", "ms", "us") if (held == held.dt.floor(unit)).all()), "ns"))


def write_csv(out, columns: list[str], batches, types: dict, labelled: dict) -> None:
    """The data as CSV into out (a binary file), from batches of cases (data
    frames), with a byte order mark so Excel reads it as UTF-8. pyarrow
    writes each batch, several times faster than pandas: text is always
    quoted, a missing value is left empty, a date is written as 2026-12-20,
    with its time only where the column has times, and a whole number with
    no ".0" (types: csv_type of each column, over all its cases). Numbers are
    written in full, so a column of identifiers stays readable."""
    import pyarrow.csv as pacsv

    out.write(b"\xef\xbb\xbf")
    head = io.StringIO()
    csv.writer(head, lineterminator="\n").writerow([str(c) for c in columns])
    out.write(head.getvalue().encode("utf-8"))
    options = pacsv.WriteOptions(include_header=False, quoting_style="needed")

    def text(table) -> bytes:
        buf = io.BytesIO()
        pacsv.write_csv(table, buf, write_options=options)
        return buf.getvalue()

    # Writing numbers out as text is most of the time, and Arrow lets go of Python while it does it, so a
    # few batches are written at once and their text put out in order: the same bytes, a few at a time held.
    ahead = max(1, min(4, os.cpu_count() or 1))
    pending: deque = deque()
    with ThreadPoolExecutor(max_workers=ahead) as pool:
        for table in _csv_tables(batches, columns, types, labelled):
            pending.append(pool.submit(text, table))
            if len(pending) > ahead:
                out.write(pending.popleft().result())
        while pending:
            out.write(pending.popleft().result())


def _csv_tables(batches, columns: list[str], types: dict, labelled: dict):
    """Each batch of cases as the Arrow table write_csv writes."""
    import pyarrow as pa

    for part in batches:
        if not len(part):
            continue
        arrays = []
        for col in columns:
            s = part[col]
            values = (labelled.get(col) or {}).get("values")
            if values:
                arrays.append(pa.array(with_labels(s, values, as_text=True), type=pa.string()))
            elif pd.api.types.is_datetime64_any_dtype(s):
                arrays.append(pa.array(s.dt.tz_localize(None) if s.dt.tz is not None else s).cast(types[col], safe=False))
            elif types.get(col):
                arrays.append(pa.array(s.astype("Int64"), type=pa.int64()))
            elif pd.api.types.is_numeric_dtype(s) or pd.api.types.is_bool_dtype(s):
                arrays.append(pa.array(s))
            else:
                try:
                    arrays.append(pa.array(s, type=pa.string(), from_pandas=True))
                except (pa.ArrowInvalid, pa.ArrowTypeError):     # not all text: written as Python writes each
                    arrays.append(pa.array(s.astype(object).where(s.notna(), None).map(lambda x: x if x is None else str(x)), type=pa.string()))
        yield pa.Table.from_arrays(arrays, names=[str(c) for c in columns])


def csv_bytes(df: pd.DataFrame, labelled: dict) -> bytes:
    """A data frame as CSV (write_csv), a batch of cases at a time."""
    types = {col: csv_type(df[col]) for col in df.columns if not (labelled.get(col) or {}).get("values")}
    out = io.BytesIO()
    write_csv(out, list(df.columns), (df.iloc[i:i + CSV_BATCH] for i in range(0, max(len(df), 1), CSV_BATCH)), types, labelled)
    return out.getvalue()


def export_frame(df: pd.DataFrame, meta: dict, fmt: str, labels: bool) -> tuple[bytes, str, str]:
    """The file as bytes for a download: (data, content type, extension)."""
    by_name = {v["name"]: v for v in meta["variables"]}
    if fmt == "parquet":
        labels = False
    if fmt == "xlsx":
        from .export import NOT_IN_XML

        df = df.copy()
        for col in df.columns:
            values = by_name[col].get("values") or {}
            if labels and values:       # first, by the answer as it is
                df[col] = with_labels(df[col], values)
            if by_name[col]["type"] == "text" or (labels and values):      # a character Excel cannot hold would stop the whole file
                df[col] = df[col].map(lambda x: NOT_IN_XML.sub(" ", x) if isinstance(x, str) else x)
    if fmt == "parquet":
        # An exact copy: every number, and which columns are text and which are dates. What a script that
        # runs an analysis again reads (replay.py).
        return to_parquet_bytes(df), "application/vnd.apache.parquet", "parquet"
    if fmt == "csv":
        return csv_bytes(df, by_name if labels else {}), "text/csv; charset=utf-8", "csv"
    if fmt == "xlsx":
        if len(df) > 1_048_575:
            raise Problem("That file has more rows than an Excel sheet can hold. Download it as CSV or SPSS.")
        if len(df.columns) > 16_384:
            raise Problem("That file has more variables than an Excel sheet can hold. Download it as CSV or SPSS.")
        from . import excel_out
        from .codebook import missing_words
        # The headings, and a date under each variable of dates for how one is shown: the rows go in after (excel_out).
        head = pd.DataFrame({c: [pd.Timestamp(2000, 1, 1) if by_name[c]["type"] == "date" else None] for c in df.columns})
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as w:
            head.to_excel(w, index=False, sheet_name="Data")
            if not labels:
                book = pd.DataFrame(
                    [[v["name"], v["label"], v["measure"], "; ".join(f"{a} = {b}" for a, b in (v.get("values") or {}).items()), missing_words(v)] for v in meta["variables"]],
                    columns=ABOUT_VARIABLES).map(lambda x: NOT_IN_XML.sub(" ", x) if isinstance(x, str) else x)
                book.to_excel(w, index=False, sheet_name="Variables")
            formulas_as_text(w.book)
        return excel_out.put_in(buf.getvalue(), df), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx"
    if fmt == "sav":
        from .spss import to_sav
        return to_sav(df, meta)[0], "application/octet-stream", "sav"
    raise Problem("Choose CSV, Excel, SPSS or Parquet.")
