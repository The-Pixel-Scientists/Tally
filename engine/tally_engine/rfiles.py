"""Data files saved by R: one object (.rds, from saveRDS) or several
(.RData and .rda, from save), read without R.

R writes an object as a tree of items, each a whole number that says its
kind and whether attributes follow, then its values, in the byte order of
the network (R Internals, "Serialization Formats"). Only what a data frame
is made of is kept. A function or an environment beside it is stepped over:
nothing in the file is ever run."""

from __future__ import annotations

import bz2
import datetime as dt
import lzma
import re
import struct
import time
import zlib
from dataclasses import dataclass, field
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from . import memory
from .readers import MOST_MISSING, ReadError, _code

SAVE_AGAIN = "In R, save it with saveRDS(your_data, \"your_data.rds\") and open that."
DAMAGED = "That R file is damaged, or is not one R saved."
NA_INT = -2147483648
MOST_LEVELS = 200               # a factor with more is a column of words, such as names, and not a question with answers
DEEPEST = 400                   # items inside items

# R's kinds of item.
SYMBOL, PAIRS, CLOSURE, ENVIRONMENT, PROMISE, CALL, SPECIAL, BUILTIN, CHARS = range(1, 10)
LOGICAL, INTEGER, REAL, COMPLEX, STRINGS, DOTS = 10, 13, 14, 15, 16, 17
LIST, EXPRESSION, BYTECODE, POINTER, WEAK, RAW, S4 = 19, 20, 21, 22, 23, 24, 25
ALTREP, ATTR_PAIRS, ATTR_CALL, BC_REF, BC_DEF = 238, 239, 240, 243, 244
PERSISTENT, PACKAGE, NAMESPACE, REFERENCE = 247, 248, 249, 255
NOTHING = {254, 253, 252, 251, 250, 242, 241}       # NULL, and the environments and marks that hold nothing of their own
NUMBERS = {LOGICAL: ">i4", INTEGER: ">i4", REAL: ">f8", COMPLEX: ">c16", RAW: "u1"}


@dataclass
class Item:
    """A vector or a list of R's, with its attributes. values: an array, a
    list of str or None, or a list of items."""
    kind: int
    values: object
    attrs: dict = field(default_factory=dict)

    @property
    def classes(self) -> list[str]:
        c = self.attrs.get("class")
        return [x for x in c.values if x] if isinstance(c, Item) and c.kind == STRINGS else []

    def words(self, name: str) -> list:
        """An attribute that is a vector of words, or nothing."""
        a = self.attrs.get(name)
        return a.values if isinstance(a, Item) and a.kind == STRINGS else []


class _Stream:
    def __init__(self, data: bytes, at: int):
        self.data, self.at, self.seen, self.codes = data, at, [], []
        self.spread = 0             # numbers written out from sequences R kept in short

    def int(self) -> int:
        v = _INT.unpack_from(self.data, self.at)[0]
        self.at += 4
        return v

    def take(self, n: int) -> memoryview:
        if n < 0 or self.at + n > len(self.data):
            raise ReadError(DAMAGED)
        out = memoryview(self.data)[self.at:self.at + n]
        self.at += n
        return out

    def length(self) -> int:
        n = self.int()
        if n == -1:                                 # past two thousand million, in two halves
            n = (self.int() << 32) + (self.int() & 0xFFFFFFFF)
        if n < 0 or n > len(self.data):
            raise ReadError(DAMAGED)
        return n

    def words(self, n: int) -> list:
        """n strings, each an item of its own."""
        data, at, out = self.data, self.at, []
        for _ in range(n):
            flags, size = _TWO.unpack_from(data, at)
            at += 8
            if flags & 0xFF != CHARS:
                raise ReadError(DAMAGED)
            if size < 0:
                out.append(None)
                continue
            raw = data[at:at + size]
            at += size
            if len(raw) != size:
                raise ReadError(DAMAGED)
            try:
                out.append(raw.decode("latin-1" if flags & 0x4000 else "utf-8"))
            except UnicodeDecodeError:
                out.append(raw.decode("cp1252", "replace"))
        self.at = at
        return out

    def item(self, depth: int = 0):
        """The next item: an Item, a str for a symbol, a list of (name,
        value) for a pair list, or None for what is stepped over."""
        if depth > DEEPEST:
            raise ReadError("That R file is nested too deeply for Tally to read. " + SAVE_AGAIN)
        flags = self.int()
        kind, has_attrs, has_tag = flags & 0xFF, bool(flags & 0x200), bool(flags & 0x400)
        if kind in NOTHING:
            return None
        if kind == REFERENCE:
            i = (flags >> 8 or self.int()) - 1
            if not 0 <= i < len(self.seen):
                raise ReadError(DAMAGED)
            return self.seen[i]
        if kind == SYMBOL:
            word = self.words(1)[0]
            self.seen.append(word)
            return word
        if kind in (PERSISTENT, PACKAGE, NAMESPACE):
            self.int()
            self.words(self.int())
            self.seen.append(None)
            return None
        if kind == ENVIRONMENT:
            self.int()
            self.seen.append(None)
            for _ in range(4):
                self.item(depth + 1)
            return None
        if kind in (PAIRS, CALL, CLOSURE, PROMISE, DOTS):
            out = []
            while True:                             # a pair list goes on in its own tail, so a long one is not a deep one
                if has_attrs:
                    self.item(depth + 1)
                tag = self.item(depth + 1) if has_tag else None
                out.append((tag if isinstance(tag, str) else "", self.item(depth + 1)))
                flags = _INT.unpack_from(self.data, self.at)[0]
                if flags & 0xFF not in (PAIRS, CALL, CLOSURE, PROMISE, DOTS):
                    self.item(depth + 1)
                    return out
                self.at += 4
                has_attrs, has_tag = bool(flags & 0x200), bool(flags & 0x400)
        if kind == CHARS:
            self.at -= 4
            return self.words(1)[0]
        if kind in (SPECIAL, BUILTIN):
            self.take(self.int())
            return None
        if kind == ALTREP:
            return self._stand_in(depth)
        if kind == BYTECODE:
            self.int()
            self._bytecode(depth + 1)
            made = None
        elif kind == POINTER:
            self.seen.append(None)
            self.item(depth + 1)
            self.item(depth + 1)
            made = None
        elif kind == WEAK:
            self.seen.append(None)
            made = None
        elif kind == S4:
            made = Item(S4, [])
        elif kind in NUMBERS:
            n, plain = self.length(), np.dtype(NUMBERS[kind])
            made = Item(kind, np.frombuffer(self.take(n * plain.itemsize), dtype=plain).astype(plain.newbyteorder("=")))
        elif kind == STRINGS:
            made = Item(kind, self.words(self.length()))
        elif kind in (LIST, EXPRESSION):
            made = Item(kind, [self.item(depth + 1) for _ in range(self.length())])
        else:
            raise ReadError(DAMAGED)
        if has_attrs:
            attrs = self.item(depth + 1)
            if made is not None and isinstance(attrs, list):
                made.attrs = dict(attrs)
        return made

    def _stand_in(self, depth: int):
        """A vector R kept in short: 1 to a million as its two ends, or words
        not yet made from their numbers."""
        info, state, attrs = (self.item(depth + 1) for _ in range(3))
        name = info[0][1] if isinstance(info, list) and info else None
        if name in ("compact_intseq", "compact_realseq") and isinstance(state, Item) and len(state.values) == 3:
            n, first, step = (float(x) for x in state.values)
            if not 0 <= n <= 1e15:
                raise ReadError(DAMAGED)
            self.spread += int(n)
            if self.spread * 8 > memory.upload_limit():         # a few bytes in the file can stand for more than the computer holds
                raise ReadError(f"That R file holds a sequence of {int(n):,} numbers, which is more than this computer has the memory for. " + SAVE_AGAIN)
            made = Item(INTEGER if name == "compact_intseq" else REAL, first + step * np.arange(int(n), dtype="float64"))
            if made.kind == INTEGER:
                made.values = made.values.astype("int32")
        elif name == "deferred_string" and isinstance(state, list) and isinstance(state[0][1], Item):
            of = state[0][1]
            made = Item(STRINGS, [None if x == NA_INT and of.kind == INTEGER or x != x else f"{x:.15g}" for x in of.values.tolist()])
        elif isinstance(name, str) and name.startswith("wrap_"):
            inner = state[0][1] if isinstance(state, list) else state.values[0] if isinstance(state, Item) and state.values else None
            if not isinstance(inner, Item):
                raise ReadError(DAMAGED)
            made = Item(inner.kind, inner.values, dict(inner.attrs))
        else:
            raise ReadError("That R file keeps part of its data in a way Tally does not know. " + SAVE_AGAIN)
        if isinstance(attrs, list):
            made.attrs.update(attrs)
        return made

    def _bytecode(self, depth: int) -> None:
        """A compiled function, stepped over."""
        if depth > DEEPEST:
            raise ReadError(DAMAGED)
        self.item(depth)
        for _ in range(self.int()):
            kind = self.int()
            if kind == BYTECODE:
                self._bytecode(depth + 1)
            else:
                self._part(kind, depth)

    def _part(self, kind: int, depth: int) -> None:
        if depth > DEEPEST:
            raise ReadError(DAMAGED)
        if kind == BC_REF:
            self.int()
        elif kind in (PAIRS, CALL, ATTR_PAIRS, ATTR_CALL, BC_DEF):
            if kind == BC_DEF:
                self.int()
                kind = self.int()
            if kind in (ATTR_PAIRS, ATTR_CALL):
                self.item(depth + 1)
            self.item(depth + 1)
            self._part(self.int(), depth + 1)
            self._part(self.int(), depth + 1)
        else:
            self.item(depth + 1)


_INT, _TWO = struct.Struct(">i"), struct.Struct(">ii")


def _whole(path: str) -> bytes:
    """The file with its compression undone, and never more than Tally opens."""
    with open(path, "rb") as f:
        data = f.read()
    most = memory.upload_limit()
    if data[:2] == b"\x1f\x8b":
        undo = zlib.decompressobj(31)
    elif data[:3] == b"BZh":
        undo = bz2.BZ2Decompressor()
    elif data[:6] == b"\xfd7zXZ\x00":
        undo = lzma.LZMADecompressor()
    elif data[:4] == b"\x28\xb5\x2f\xfd":
        raise ReadError("That R file was saved with zstd compression, which Tally does not read. " + SAVE_AGAIN)
    else:
        return data
    try:
        out = undo.decompress(data, most + 1)
    except (zlib.error, OSError, lzma.LZMAError, EOFError):
        raise ReadError(DAMAGED) from None
    if len(out) > most:
        raise ReadError("That R file is larger than Tally can open.")
    if not undo.eof:
        raise ReadError("That R file stops part of the way through. Copy or download it again.")
    return out


def read_objects(path: str) -> dict[str, object]:
    """Every object in the file, by name; one saved alone has the name ""."""
    data = _whole(path)
    at = 5 if data[:5] in (b"RDX2\n", b"RDX3\n") else 0
    if data[:3] == b"RDA" or data[at:at + 2] in (b"A\n", b"B\n"):
        raise ReadError("That R file was saved as text or in one computer's own layout, which Tally does not read. " + SAVE_AGAIN)
    if data[at:at + 2] != b"X\n":
        raise ReadError("That is not a data file R saved.")
    try:
        s = _Stream(data, at + 2)
        version = s.int()
        s.at += 8
        if version not in (2, 3):
            raise ReadError(DAMAGED)
        if version == 3:
            s.take(s.int())
        got = s.item()
    except ReadError:
        raise
    except (struct.error, IndexError, ValueError, RecursionError, MemoryError):
        raise ReadError(DAMAGED) from None
    if not at:
        return {"": got}
    return {name: value for name, value in got if name} if isinstance(got, list) else {}


def is_frame(x) -> bool:
    return isinstance(x, Item) and x.kind == LIST and "data.frame" in x.classes


def frames(path: str) -> dict[str, Item]:
    """The data frames in the file, by name, and those one step inside a
    list, as a survey design holds its data ("design$variables")."""
    out: dict[str, Item] = {}
    objects = read_objects(path)
    for name, x in objects.items():
        if is_frame(x):
            out[name] = x
        elif isinstance(x, Item) and x.kind == LIST:
            for k, (part, y) in enumerate(zip(x.words("names") or [""] * len(x.values), x.values)):
                if is_frame(y):
                    out[f"{name}${part or k + 1}" if name else part or str(k + 1)] = y
    if not out:
        kinds = {LIST: "a list", STRINGS: "words", REAL: "numbers", INTEGER: "numbers", LOGICAL: "TRUE and FALSE"}
        only = next(iter(objects.values()), None)
        what = f"holds {kinds[only.kind]} and no data frame" if len(objects) == 1 and isinstance(only, Item) and only.kind in kinds else "holds no data frame"
        raise ReadError(f"That R file {what}, and Tally opens data frames. {SAVE_AGAIN}")
    return out


def size(frame: Item) -> int:
    """How many cases a data frame has."""
    names = frame.attrs.get("row.names")
    if isinstance(names, Item):
        if names.kind == INTEGER and len(names.values) == 2 and names.values[0] == NA_INT:
            return abs(int(names.values[1]))
        return len(names.values)
    first = next((c for c in frame.values if isinstance(c, Item)), None)
    return len(first.values) if first else 0


def to_frame(frame: Item) -> tuple[pd.DataFrame, dict[str, dict], list[str]]:
    """A data frame as Tally keeps one: (data, what R said of each variable,
    sentences for the person)."""
    n = size(frame)
    columns: list[tuple[str, pd.Series]] = []
    known: dict[str, dict] = {}
    left: list[str] = []
    told = dict(zip(_names(frame.attrs.get("variable.labels")), frame.words("variable.labels")))     # as the foreign package keeps them
    rows = frame.attrs.get("row.names")
    if isinstance(rows, Item) and rows.kind == STRINGS and not all((w or "").isdigit() for w in rows.values):
        columns.append(("row_name", pd.Series(rows.values, dtype=object)))
        known["row_name"] = {"label": "Row name in R"}

    clock: list[str] = []

    def add(name: str, x) -> None:
        if isinstance(x, Item) and is_frame(x):                             # a data frame kept as one column of another
            for part, y in zip(x.words("names"), x.values):
                add(f"{name}.{part}", y)
            return
        dim = x.attrs.get("dim") if isinstance(x, Item) else None
        if isinstance(dim, Item) and len(dim.values) == 2 and dim.values[1] != 1 and isinstance(x.values, np.ndarray) and len(x.values) == n * int(dim.values[1]):
            inside = x.attrs.get("dimnames")
            parts = inside.values[1].values if isinstance(inside, Item) and len(inside.values) == 2 and isinstance(inside.values[1], Item) else [str(j + 1) for j in range(int(dim.values[1]))]
            for j, part in enumerate(parts):
                add(f"{name}.{part}", Item(x.kind, x.values[j * n:(j + 1) * n]))
            return
        got = _column(x, n)
        if got is None:
            left.append(name)
            return
        if "POSIXct" in x.classes and not any(x.words("tzone")):
            clock.append(name)
        s, about = got
        if not about.get("label") and told.get(name):
            about["label"] = str(told[name])
        known[name] = about
        columns.append((name, s))

    for name, x in zip(frame.words("names"), frame.values):
        add(name or f"V{len(columns) + 1}", x)
    if not columns:
        raise ReadError("That data frame has no columns Tally can read.")
    df = pd.DataFrame(dict(columns)) if len(known) == len(columns) else pd.concat([s.rename(name) for name, s in columns], axis=1)
    notes = []
    if left:
        named = ", ".join(left[:3]) + (f" and {len(left) - 3} more" if len(left) > 3 else "")
        notes.append(f"{named} {'was' if len(left) == 1 else 'were'} left out: {'it holds' if len(left) == 1 else 'they hold'} something other than one value for each case, such as shapes on a map.")
    if clock:
        notes.append(f"{', '.join(clock[:3])}{f' and {len(clock) - 3} more' if len(clock) > 3 else ''}: R kept no time zone with {'this' if len(clock) == 1 else 'these'}, so the times are by this computer's clock, as R would show them.")
    return df, known, notes


def _own_clock(when: pd.Series) -> pd.Series:
    """Moments in UTC as this computer's clock had them, which is how R shows
    a time kept without a zone. The clock is asked once for each quarter of
    an hour, the finest step a zone moves by."""
    quarter = when.dt.floor("15min")
    ahead = {q: pd.Timedelta(seconds=_ahead(q)) for q in quarter.dropna().unique()}
    return (when + pd.to_timedelta(quarter.map(ahead))).dt.tz_localize(None)


def _ahead(moment: pd.Timestamp) -> int:
    """How many seconds this computer's clock was ahead of UTC then."""
    try:
        return time.localtime(moment.timestamp()).tm_gmtoff
    except (OSError, OverflowError, ValueError):                # Windows has no local time before 1970: go by the same day in a year it has
        same = dt.datetime(1972 + moment.year % 4, moment.month, moment.day, moment.hour, moment.minute, tzinfo=dt.timezone.utc)
        return time.localtime(same.timestamp()).tm_gmtoff


def _names(x) -> list:
    return x.words("names") if isinstance(x, Item) else []


def _floats(x: Item) -> np.ndarray:
    values = x.values.astype("float64")
    return np.where(x.values == NA_INT, np.nan, values) if x.kind in (INTEGER, LOGICAL) else values


def _column(x, n: int) -> tuple[pd.Series, dict] | None:
    """One column and what R said of it, or None for one Tally cannot hold."""
    if not isinstance(x, Item):
        return None
    label = next(iter(x.words("label")), None)
    about: dict = {"label": str(label)} if label else {}
    classes = x.classes
    if "POSIXlt" in classes and x.kind == LIST:
        parts = dict(zip(x.words("names"), x.values))
        try:
            y, mo, d, h, mi, s = (_floats(parts[k]) for k in ("year", "mon", "mday", "hour", "min", "sec"))
        except (KeyError, AttributeError):
            return None
        if len(y) != n:
            return None
        return pd.to_datetime(pd.DataFrame({"year": y + 1900, "month": mo + 1, "day": d, "hour": h, "minute": mi, "second": s}), errors="coerce"), about
    if x.kind == LIST:
        if len(x.values) != n or not all(v is None or isinstance(v, Item) and not v.attrs.get("dim") and v.kind in (LOGICAL, INTEGER, REAL, STRINGS) for v in x.values):
            return None
        # Several answers to one question, kept as a vector for each case.
        said = ["" if v is None else "; ".join(w for w in (v.values if v.kind == STRINGS else [None if f != f else f"{f:.15g}" for f in _floats(v).tolist()]) if w is not None) for v in x.values]
        return pd.Series([w or None for w in said], dtype=object), about
    if x.kind not in (LOGICAL, INTEGER, REAL, STRINGS, COMPLEX, RAW) or len(x.values) != n:
        return None
    if x.kind == STRINGS:
        s = pd.Series(x.values, dtype=object)
        labels = x.attrs.get("labels")
        if isinstance(labels, Item) and labels.kind == STRINGS:
            about["values"] = {str(v): str(w) for v, w in zip(labels.values, _names(labels)) if v is not None and str(v) != str(w)}
        return s, about
    if x.kind == COMPLEX:
        return pd.Series([None if v != v else str(v).strip("()") for v in x.values.tolist()], dtype=object), about
    if "integer64" in classes and x.kind == REAL:
        whole = x.values.view("int64")
        s = pd.Series(whole)
        return (s.astype("Int64").mask(whole == np.iinfo("int64").min) if (whole == np.iinfo("int64").min).any() else s), about
    values = _floats(x)
    if "factor" in classes:
        levels = [str(w) for w in x.words("levels")]
        if levels and all(re.fullmatch(r"-?(0|[1-9]\d*)(\.\d+)?", w) for w in levels):          # groups that are numbers, 4, 6 and 8 cylinders, and not 1, 2 and 3 called that
            held = dict(enumerate(map(float, levels), 1))
            return pd.Series([held.get(v, np.nan) for v in values.tolist()], dtype="float64"), {**about, "measure": "ordinal" if "ordered" in classes else "nominal"}
        if len(levels) > MOST_LEVELS and "ordered" not in classes:
            return pd.Series([None if v != v or not 0 < v <= len(levels) else levels[int(v) - 1] for v in values.tolist()], dtype=object), about
        # The answers keep the order R had them in, which a column of words would lose.
        return pd.Series(values), {**about, "measure": "ordinal" if "ordered" in classes else "nominal", "values": {str(i + 1): w for i, w in enumerate(levels)}}
    if "Date" in classes:
        days = pd.Series(np.floor(values))
        return pd.to_datetime(days.where(days.abs() < 100_000), unit="D", errors="coerce"), about
    if "POSIXct" in classes:
        when = pd.Series(pd.to_datetime(pd.Series(values).where(pd.Series(values).abs() < 8.64e9), unit="s", errors="coerce", utc=True)).dt.round("ms")
        zone = next((w for w in x.words("tzone") if w), None)
        if not zone:
            return _own_clock(when), about
        try:                                        # the hour in the zone it was kept with, as R prints it
            when = when.dt.tz_convert(ZoneInfo(zone))
        except Exception:                           # noqa: BLE001  (a zone this computer does not know: the time stays in UTC)
            pass
        return when.dt.tz_localize(None), about
    if "difftime" in classes:
        unit = next(iter(x.words("units")), None)
        if unit and not about:
            about["label"] = f"In {unit}"
        return pd.Series(values), about
    if x.kind == LOGICAL:
        return pd.Series(values), {**about, "measure": "nominal", "values": {"0": "FALSE", "1": "TRUE"}}
    labels = x.attrs.get("labels") or x.attrs.get("value.labels")
    if isinstance(labels, Item) and _names(labels):
        codes = _floats(labels).tolist() if isinstance(labels.values, np.ndarray) else [_number(w) for w in labels.values]
        about["values"] = {_code(c): str(w) for c, w in zip(codes, _names(labels)) if c is not None and c == c and w}
    marked = x.attrs.get("na_values")
    if isinstance(marked, Item) and isinstance(marked.values, np.ndarray):
        codes = [c for c in _floats(marked).tolist() if c == c]
        if 0 < len(codes) <= MOST_MISSING:
            about["missing"] = codes
        elif codes:
            values = np.where(np.isin(values, codes), np.nan, values)
    span = x.attrs.get("na_range")
    if isinstance(span, Item) and isinstance(span.values, np.ndarray) and len(span.values) == 2:
        about["missing_range"] = [float(v) if np.isfinite(v) else None for v in _floats(span)]
    return pd.Series(values), about


def _number(word) -> float | None:
    try:
        return float(word)
    except (TypeError, ValueError):
        return None
