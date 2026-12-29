# SPDX-License-Identifier: Apache-2.0
"""What Excel shows of a number and its cell does not hold: £12.50 is the
number 12.5 with a format, 68.4% is 0.684, and the code 00123 is 123. The
readers of a workbook give the number alone, so the formats are read here.
"""

from __future__ import annotations

import collections
import re
import xml.etree.ElementTree as ET
import zipfile

import numpy as np
import pandas as pd

from . import textfiles

_CELL = re.compile(rb'<(?:\w+:)?c r="([A-Z]+)\d+" s="(\d+)"(?: t="n")?>(?:<(?:\w+:)?f(?:\s[^>]*)?/>|<(?:\w+:)?f(?:\s[^>]*)?>[^<]*</(?:\w+:)?f>)?<(?:\w+:)?v>')
_PLAIN = re.compile(rb'<(?:\w+:)?c r="([A-Z]+)\d+"(?: t="n")?>(?:<(?:\w+:)?f(?:\s[^>]*)?/>|<(?:\w+:)?f(?:\s[^>]*)?>[^<]*</(?:\w+:)?f>)?<(?:\w+:)?v>')
_BUILT_IN = {9: "0%", 10: "0.00%"}                  # the ones Excel keeps by number alone; its own money is that of the computer
_A_UNIT = re.compile(r"[^\W\d_]{1,8}(?:/[^\W\d_]{1,6})?[²³]?|°[CF]?|%")


def _and(words: list[str]) -> str:
    return " and ".join([", ".join(words[:-1]), words[-1]]) if len(words) > 1 else words[0]


def _named(names: list[str]) -> str:
    return _and([f"“{c}”" for c in names]) if len(names) <= 3 else ", ".join(f"“{c}”" for c in names[:3]) + f" and {len(names) - 3} more"


def what_it_shows(code: str) -> tuple[str, str | int] | None:
    """A number format as what it adds: ("unit", "£"), ("share", "%") for a
    share of 1 shown out of 100, or ("code", 5) for five figures with noughts
    in front. None where it only says how many decimals, or is a date."""
    said, before, after, rest, seen = "", "", "", "", False
    for m in re.finditer(r'"([^"]*)"|\\(.)|\[\$([^\]-]*)[^\]]*\]|\[[^\]]*\]|_.|\*.|(;)|(.)', code.replace("General", "0")):
        if m[4]:
            break                                   # what follows is how it shows one below nought
        words = next((w for w in m.groups()[:3] if w is not None), None)
        if words is None and m[5] is None:
            continue
        if words is None and m[5] in "£$€¥₹₦₪₩₺₱₫₽₴₵฿":
            words = m[5]
        if words is not None:
            before, after = (before, after + words) if seen else (before + words, after)
            continue
        rest += m[5]
        seen = seen or m[5] in "0#?"
    rest = rest.strip()
    before, after = before.strip(), after.strip()
    if not seen or re.search(r"[a-df-z]", rest, re.I):          # E is of 1.00E+06
        return None
    if "%" in rest:
        return ("share", "%") if not before and not after else None
    if re.fullmatch(r"0{2,}", rest) and not before and not after:
        return "code", len(rest)
    if before and after or not (said := before or after):
        return None
    if (sign := textfiles.a_currency(said)):
        return "unit", sign
    return ("unit", said) if after and _A_UNIT.fullmatch(after) else None


def _styles(z: zipfile.ZipFile) -> list[tuple[str, str | int] | None]:
    """What each style of a workbook shows, in the order that its cells name them by."""
    root = ET.fromstring(z.read("xl/styles.xml"))
    of = root.tag.partition("}")[0] + "}" if root.tag.startswith("{") else ""
    codes = _BUILT_IN | {int(f.get("numFmtId")): f.get("formatCode") or "" for f in root.iter(f"{of}numFmt")}
    held = root.find(f"{of}cellXfs")
    shows = {k: what_it_shows(code) for k, code in codes.items()}
    return [shows.get(int(x.get("numFmtId") or 0)) for x in (held if held is not None else ())]


def in_sheet(z: zipfile.ZipFile, part: str) -> dict[int, collections.Counter]:
    """For each column of a sheet, from 0, how many of its numbers show what.
    Of a long sheet it is of the first megabyte, unless there are shares or codes in that."""
    styles = _styles(z)
    if not any(styles):
        return {}
    found: dict[int, collections.Counter] = {}
    with z.open(part) as f:
        held = b""
        while True:
            more = f.read(1 << 20)
            text = held + more
            cut = len(text) if not more else text.rfind(b"</") if b"</" in text else 0
            piece, held = text[:cut], text[cut:]
            for (letters, style), n in collections.Counter(_CELL.findall(piece)).items():
                found.setdefault(_column(letters), collections.Counter())[styles[int(style)] if int(style) < len(styles) else None] += n
            for letters, n in collections.Counter(_PLAIN.findall(piece)).items():
                found.setdefault(_column(letters), collections.Counter())[None] += n
            if not more:
                return {j: c for j, c in found.items() if any(c)}
            if piece and not any(k and k[0] != "unit" for c in found.values() for k in c):          # a unit is told by the first of them; only a share or a code must be all through
                return {j: c for j, c in found.items() if any(c)}


def _column(letters: bytes) -> int:
    n = 0
    for c in letters:
        n = n * 26 + c - 64
    return n - 1


def put(df: pd.DataFrame, formats: dict[int, collections.Counter]) -> tuple[dict[str, str], set[str], list[str]]:
    """Reads the numbers of a sheet's columns as Excel shows them: (the unit
    to add to each heading, those that were shares of 1, and what to say)."""
    units, shares, codes, mixed = {}, set(), [], []
    for j, shows in formats.items():
        if j >= df.shape[1] or not pd.api.types.is_numeric_dtype(df.dtypes.iloc[j]) or pd.api.types.is_bool_dtype(df.dtypes.iloc[j]):
            continue
        s, name = df.iloc[:, j], df.columns[j]
        have, total = int(s.notna().sum()), shows.total()
        kinds = [k for k in shows if k]
        if not have:
            continue
        if len(kinds) > 1:
            if all(k[0] == "unit" for k in kinds):
                mixed.append(f"“{name}” holds amounts in {_and([str(k[1]) for k in kinds])}, which Excel shows beside each and a number does not say. They are not put into one unit.")
            continue
        (kind, what), n = kinds[0], shows[kinds[0]]
        if kind == "unit" and n >= 0.8 * total:
            units[name] = what
        elif kind == "share" and n == total >= have:             # every one of them, or 0.5 and 50 would be in one column
            df.isetitem(j, np.round(s.astype("float64") * 100, 10))
            units[name] = "%"
            shares.add(name)
        elif kind == "code" and n == total >= have and (what > 2 or textfiles.names_a_code(name)) and not textfiles.says_when(name):
            whole = s.dropna()
            if (whole >= 0).all() and (whole % 1 == 0).all() and (whole < 10 ** (what - 1)).any() and (whole < 10 ** 15).all():
                df.isetitem(j, s.map(lambda v, what=what: f"{int(v):0{what}d}", na_action="ignore").astype("object"))
                if what < 4:                    # textfiles.codes_note tells of the longer ones
                    codes.append(name)
    notes = list(mixed)
    if shares:
        some = [c for c in df.columns if c in shares]
        such = next(v for v in df[some[0]].dropna())
        notes.append(f"{_named(some)} {'is' if len(some) == 1 else 'are'} read as Excel shows {'it' if len(some) == 1 else 'them'}, so {such:,.10g}% is {such:,.10g} and not {such / 100:.10g}.")
    if codes:
        notes.append(f"{_named(codes)} {'holds' if len(codes) == 1 else 'hold'} codes that Excel shows with noughts in front, such as {df[codes[0]].dropna().sort_values().iloc[0]}, so {'it was' if len(codes) == 1 else 'they were'} kept as text with the noughts.")
    return units, shares, notes
