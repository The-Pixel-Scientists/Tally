"""Readers for the formats pandas and pyreadstat do not cover with a library
Tally may ship: OpenDocument spreadsheets (.ods), jamovi files (.omv), JSON,
and a table pasted from the clipboard.

The usual library for .ods, odfpy, is LGPL, and the engine takes permissive
libraries only (licence-policy.json), so an .ods file is read here with the
standard library: it is a zip holding content.xml, whose tables are rows of
cells. Each reader returns (data, details) for datasets.read_upload.
"""

from __future__ import annotations

import csv
import io
import itertools
import json
import math
import re
import shutil
import struct
import zipfile
import zlib
import xml.etree.ElementTree as ET

import numpy as np
import pandas as pd

from . import layout, memory, textfiles

MOST_XML = 512 * 1024 * 1024      # content.xml unpacked; the data file's own limit is checked before
MOST_CELLS = 50_000_000            # cells in one sheet, empties included
MOST_MISSING = 1000                # codes a variable can have for "missing", past which their values are made blank instead
TRAILING = 10_000                  # repeated empty rows or columns stood for, at most, before content resumes

T = "urn:oasis:names:tc:opendocument:xmlns:table:1.0"
O = "urn:oasis:names:tc:opendocument:xmlns:office:1.0"
X = "urn:oasis:names:tc:opendocument:xmlns:text:1.0"


ReadError = textfiles.ReadError         # a file that cannot be read as what it says it is, in words for the person

# What Python raises for a zip whose bytes were changed: its checksum, its
# packing, or a field that now asks for a password or an unknown method.
UNREADABLE = (zipfile.BadZipFile, zlib.error, struct.error, EOFError, NotImplementedError, RuntimeError, ValueError, OSError)


# ---------------------------------------------------------------- what a file is, whatever its name says

BOOKS = ("xlsx", "xlsm", "xls", "xlsb", "ods")
OLD_OFFICE = bytes.fromhex("d0cf11e0a1b11ae1")
LOCKED = "EncryptedPackage".encode("utf-16-le")
AS_EXCEL = "This file has an Excel name and is not a workbook, as the downloads of some websites are. It was read as the {kind} it is."


def really(path: str, ext: str) -> str:
    """The kind of a workbook or a text file, from what is in it: a website's
    .xls is often a web page or tab-separated text, and a workbook may have
    been named .csv. Any other file is what its name says."""
    if ext not in BOOKS and ext not in ("csv", "tsv", "txt"):
        return ext
    with open(path, "rb") as f:
        head = f.read(8192)
        if head.startswith(OLD_OFFICE):
            f.seek(0)
            held = b""
            while more := f.read(1 << 20):
                if LOCKED in held[-len(LOCKED):] + more:
                    raise ReadError("That workbook has a password, so Tally cannot read it. Open it in the program it was made in, save a copy with no password, and open that.")
                held = more
            return "xls"
    if head.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(path) as z:
                names = set(z.namelist())
        except UNREADABLE:
            return ext
        for part, kind in (("xl/workbook.bin", "xlsb"), ("xl/workbook.xml", "xlsx"), ("content.xml", "ods")):
            if part in names:
                return ext if (kind, ext) == ("xlsx", "xlsm") else kind
        return ext
    if ext not in BOOKS or ext == "ods":
        return ext
    words = head.lstrip(b"\xef\xbb\xbf \t\r\n").lower()
    if words.startswith(b"<"):
        if b"schemas-microsoft-com:office:spreadsheet" in words and b"<html" not in words:
            raise ReadError("That workbook is in an old form that Tally cannot read (XML Spreadsheet 2003). Open it in Excel or LibreOffice, save it as .xlsx, and open that.")
        return "html"
    if not head or head[:2] not in (b"\xff\xfe", b"\xfe\xff") and re.search(rb"[\x00-\x08\x0e-\x1f]", head):         # no text, whatever it is
        return ext
    return "txt"


def packed(path: str, kinds) -> dict[str, zipfile.ZipInfo]:
    """The data files in a .zip, as survey tools send their downloads, by
    name. kinds: the endings that are data."""
    try:
        with zipfile.ZipFile(path) as z:
            held = [i for i in z.infolist() if not i.is_dir() and i.file_size]
    except UNREADABLE:
        raise ReadError("That .zip file is damaged, or not a .zip file. Download it again.")
    out = {}
    for i in held:
        place, _, name = i.filename.replace("\\", "/").rpartition("/")
        if not name.startswith((".", "~$")) and "__MACOSX" not in place and name.rpartition(".")[2].lower() in kinds:
            out[name if name not in out else i.filename] = i
    if not out:
        raise ReadError("There is no data file in that .zip file. If it holds another .zip file, take that out first.")
    if any(i.flag_bits & 1 for i in out.values()):
        raise ReadError("That .zip file has a password. Take the data file out of it first, and open that.")
    return out


def unpack(path: str, part: zipfile.ZipInfo, to: str) -> None:
    try:
        with zipfile.ZipFile(path) as z, z.open(part) as f, open(to, "wb") as out:
            shutil.copyfileobj(f, out, 1 << 22)
    except UNREADABLE:
        raise ReadError("That .zip file is damaged. Download it again.")


def web_tables(path: str) -> dict[str, str]:
    """The tables of a web page, each as comma-separated text, by a name:
    a cell over several columns or rows is given in each of them."""
    from lxml import html

    with open(path, "rb") as f:
        page = html.fromstring(f.read() or b"<p>")
    out = {}
    for table in page.iter("table"):
        if table.find(".//table") is not None:              # one that lays the page out
            continue
        rows, below = [], {}
        for r, tr in enumerate(table.iter("tr")):
            row, cells = [], [c for c in tr if c.tag in ("td", "th")]
            while cells or (r, len(row)) in below:
                if (r, len(row)) in below:
                    row.append(below.pop((r, len(row))))
                    continue
                cell = cells.pop(0)
                said = " ".join(cell.text_content().split())
                across, down = (min(int(n), 1000) if (n := cell.get(k) or "").isdigit() and int(n) else 1 for k in ("colspan", "rowspan"))
                for _ in range(across):
                    below.update({(r + d, len(row)): said for d in range(1, down)})
                    row.append(said)
            if any(row):
                rows.append(row)
        if len(rows) > 1:
            text = io.StringIO()
            csv.writer(text).writerows(rows)
            out[f"Table {len(out) + 1}"] = text.getvalue()
    if not out:
        raise ReadError("That file is a web page with an Excel name, and there is no table in it. Download it again as .xlsx or CSV, and open that.")
    return out


# ---------------------------------------------------------------- OpenDocument spreadsheets

def _cell_value(cell: ET.Element):
    kind = cell.get(f"{{{O}}}value-type")
    if kind in ("float", "percentage", "currency"):
        try:
            return float(cell.get(f"{{{O}}}value"))
        except (TypeError, ValueError):
            return None
    if kind == "boolean":
        return cell.get(f"{{{O}}}boolean-value") == "true"
    if kind == "date":
        return pd.Timestamp(cell.get(f"{{{O}}}date-value"))
    if kind == "time":
        return cell.get(f"{{{O}}}time-value")
    text = "\n".join("".join(p.itertext()) for p in cell.iter(f"{{{X}}}p"))
    return text if text != "" else None


def _rows(table: ET.Element):
    """Each row of a sheet as a list of values, repeats written out, with the
    trailing empty cells a sheet pads every row with left off."""
    for row in table.iter(f"{{{T}}}table-row"):
        values: list = []
        for cell in row:
            if cell.tag not in (f"{{{T}}}table-cell", f"{{{T}}}covered-table-cell"):
                continue
            repeat = int(cell.get(f"{{{T}}}number-columns-repeated") or 1)
            value = _cell_value(cell)
            if value is None and repeat > TRAILING:
                repeat = TRAILING          # padding to the sheet's edge; trimmed below if nothing follows
            values.extend([value] * repeat)
        while values and values[-1] is None:
            values.pop()
        yield values, int(row.get(f"{{{T}}}number-rows-repeated") or 1)


def ods_tables(path: str) -> list[ET.Element]:
    """The sheets of an OpenDocument spreadsheet, as they stand in it."""
    try:
        with zipfile.ZipFile(path) as z:
            if z.read("mimetype").strip() != b"application/vnd.oasis.opendocument.spreadsheet":
                raise ReadError("That is not an OpenDocument spreadsheet.")
            info = z.getinfo("content.xml")
            if info.file_size > MOST_XML:
                raise ReadError("That spreadsheet is larger than Tally can open.")
            content = z.read(info)
    except (KeyError, *UNREADABLE) as e:
        if isinstance(e, ReadError):
            raise
        raise ReadError("That is not an OpenDocument spreadsheet, or it is damaged.") from None
    head = content[:4096]
    if b"<!DOCTYPE" in head or b"<!ENTITY" in content:
        raise ReadError("That spreadsheet holds something Tally will not read.")
    try:
        root = ET.fromstring(content)
    except ET.ParseError:
        raise ReadError("That spreadsheet is damaged.") from None
    tables = list(root.iter(f"{{{T}}}table"))
    if not tables:
        raise ReadError("That spreadsheet has no sheets.")
    return tables


def _ods_name(table: ET.Element, i: int) -> str:
    return table.get(f"{{{T}}}name") or f"Sheet{i + 1}"


def ods_tops(tables: list[ET.Element]) -> list[tuple[str, list[list]]]:
    """Each sheet with something in it, by name, and its first rows."""
    out = []
    for i, table in enumerate(tables):
        rows = [values for values, _ in itertools.islice(_rows(table), 60) if values][:50]
        if rows:
            out.append((_ods_name(table, i), rows))
    return out


def read_ods(tables: list[ET.Element], sheet: str | None) -> tuple[pd.DataFrame, dict]:
    names = [_ods_name(t, i) for i, t in enumerate(tables)]
    use = sheet if sheet in names else names[0]
    table = tables[names.index(use)]
    rows: list[list] = []
    pending_empty = 0
    cells = 0
    for values, repeat in _rows(table):
        if not values:
            pending_empty += repeat
            continue
        if rows:
            rows.extend([[]] * min(pending_empty, TRAILING))
        pending_empty = 0
        for _ in range(min(repeat, TRAILING)):
            rows.append(values)
            cells += len(values)
        if cells > MOST_CELLS:
            raise ReadError("That sheet is larger than Tally can open.")
    if not rows:
        raise ReadError("That sheet is empty.")
    above = textfiles.headings_at(rows)
    rows = rows[above:]
    width = max(len(r) for r in rows)
    header = [("" if v is None else str(v)) for v in rows[0]] + [""] * (width - len(rows[0]))
    header = [h if h.strip() else f"V{i + 1}" for i, h in enumerate(header)]
    body = [r + [None] * (width - len(r)) for r in rows[1:]]
    totals, under, said = layout.not_cases(body)
    notes = ([textfiles.title_note(above)] if above else []) + layout.said_of(totals, said, above + 2)
    body = [r for i, r in enumerate(body) if i not in {*totals, *under}]
    df = pd.DataFrame(body, columns=header)
    df = df.dropna(how="all").reset_index(drop=True)
    for col in df.columns:            # a column of numbers arrives as numbers, not objects
        s = df[col]
        if s.map(lambda v: v is None or isinstance(v, (int, float)) and not isinstance(v, bool)).all():
            df[col] = pd.to_numeric(s)
    return df, {"sheets": names, "sheet": use, **({"notes": notes} if notes else {})}


# ---------------------------------------------------------------- jamovi files

# From jamovi's own description of the format:
# https://docs.jamovi.org/_pages/info_file-format.html
NO_ANSWER = -2147483648             # an empty cell of a column of whole numbers
WIDTH = {"integer": np.dtype("<i4"), "number": np.dtype("<f8"), "string": np.dtype("<i4")}
JAMOVI_MEASURES = {"Nominal": "nominal", "NominalText": "nominal", "ID": "nominal", "Ordinal": "ordinal", "Continuous": "scale"}
CONDITION = re.compile(r"""^\s*(==|!=|<=|>=|<|>)\s*(?:'(.*)'|"(.*)"|(.*?))\s*$""", re.S)


def _code(value) -> str:
    """A code as value labels are keyed: 1 rather than 1.0."""
    return str(int(value)) if isinstance(value, float) and value.is_integer() else str(value)


def _jamovi_missing(conditions: list, s: pd.Series) -> dict:
    """What jamovi counts as missing (== 99, < 0, == 'N/A') as Tally says it:
    single codes and one range. A condition that is neither, such as != 1,
    becomes the values in the column that meet it."""
    number = pd.api.types.is_numeric_dtype(s)
    codes: list = []
    ends = {}
    for told in conditions:
        m = CONDITION.match(str(told))
        if not m:
            continue
        sign, value = m[1], next(x for x in m.groups()[1:] if x is not None)
        if number:
            try:
                value = float(value)
            except ValueError:
                continue
            if not math.isfinite(value):
                continue
        if sign == "==":
            codes.append(value)
        elif number and sign in ("<", "<=") and not ends:
            ends = {"missing_range": [None, value if sign == "<=" else float(np.nextafter(value, -np.inf))]}
        elif number and sign in (">", ">=") and not ends:
            ends = {"missing_range": [value if sign == ">=" else float(np.nextafter(value, np.inf)), None]}
        else:
            held = pd.Series(s.dropna().unique())
            meets = {"!=": held.ne, "<": held.lt, "<=": held.le, ">": held.gt, ">=": held.ge}[sign](value)
            codes += [float(x) if number else x for x in held[meets]]
    return {**({"missing": list(dict.fromkeys(codes))} if codes else {}), **ends}


def _jamovi_words(z: zipfile.ZipFile, rows: int, columns: int) -> list[str]:
    """The answers of the columns that keep their text whole (an ID), one
    column after another, each ended by a zero byte."""
    try:
        words = z.read("strings.bin").split(b"\0")[:-1]
    except KeyError:
        words = []
    if len(words) != rows * columns:
        raise ReadError("Tally could not read the text in that jamovi file. In jamovi, export it as CSV or SPSS (.sav) and open that.")
    return [w.decode("utf-8", "replace") for w in words]


def read_jamovi(path: str) -> tuple[pd.DataFrame, dict[str, dict], dict]:
    """A jamovi file: (data, what it says of each variable, details). The
    data and its description come across; the analyses in it do not.
    details["filter_columns"]: where the filters switched on stand among the
    columns. A case is used when each of them is 1."""
    try:
        with zipfile.ZipFile(path) as z:
            for name, most in (("metadata.json", MOST_XML), ("xdata.json", MOST_XML), ("strings.bin", memory.upload_limit()), ("data.bin", memory.upload_limit())):
                if name in z.namelist() and z.getinfo(name).file_size > most:
                    raise ReadError("That jamovi file is larger than Tally can open.")
            told = json.loads(z.read("metadata.json").decode("utf-8"))["dataSet"]
            labelled = json.loads(z.read("xdata.json").decode("utf-8")) if "xdata.json" in z.namelist() else {}
            fields, rows = told["fields"], int(told["rowCount"])
            if rows < 0 or any(f.get("type") not in WIDTH for f in fields) or z.getinfo("data.bin").file_size != rows * sum(WIDTH[f["type"]].itemsize for f in fields):
                raise ReadError("That jamovi file is damaged, or from a version of jamovi Tally does not know. In jamovi, export it as CSV or SPSS (.sav) and open that.")
            whole = [f for f in fields if f["type"] == "string"]
            words = _jamovi_words(z, rows, len(whole)) if whole else []
            columns, known, filters = [], {}, []
            cases = np.zeros(rows, dtype=bool)      # the rows with something in them, whatever a filter says of them
            with z.open("data.bin") as data:
                for f in fields:
                    kind = WIDTH[f["type"]]
                    raw = np.frombuffer(data.read(rows * kind.itemsize), dtype=kind)
                    name = str(f.get("name") or f.get("importName") or f"Column {len(columns) + 1}")
                    if f["type"] == "string":
                        s = pd.Series([w or None for w in words[:rows]], dtype=object)
                        del words[:rows]
                    else:
                        s, values = _jamovi_column(f, raw, (labelled.get(name) or {}).get("labels") or [])
                    if f.get("columnType") == "None" or (not f.get("name") and s.isna().all()):
                        continue                    # a column of the sheet nobody has used
                    if f.get("columnType") != "Filter":
                        cases |= s.notna().to_numpy()
                    elif f.get("active"):
                        filters.append(len(columns))
                    about = {"label": str(f.get("description") or ""), "measure": JAMOVI_MEASURES.get(f.get("measureType")), **_jamovi_missing(f.get("missingValues") or [], s)}
                    if len(about.get("missing") or []) > MOST_MISSING:
                        s = s.mask(s.isin(about.pop("missing")), None)
                    if f["type"] != "string" and f.get("dataType") == "Text" and about["measure"] == "ordinal":
                        s, values, about = _in_order(s, values, about, [_answer(e) for e in (labelled.get(name) or {}).get("labels") or []])
                    if f["type"] != "string" and values:
                        about["values"] = values
                    known[name] = about
                    columns.append((name, s))
    except (KeyError, TypeError, AttributeError, *UNREADABLE) as e:
        if isinstance(e, ReadError):
            raise
        raise ReadError("That jamovi file is damaged, or is not a jamovi file.")
    df = pd.DataFrame(dict(columns)) if len(known) == len(columns) else pd.concat([s.rename(n) for n, s in columns], axis=1)
    return df[cases].reset_index(drop=True), known, {"filter_columns": filters} if filters else {}


def _answer(label: list) -> str:
    """The answer a label of a text column stands for. Each is
    [code, label, the answer as it was typed or imported]."""
    return str(label[2]) if len(label) > 2 and label[2] not in (None, "") else str(label[1])


def _in_order(s: pd.Series, values: dict, about: dict, answers: list[str]) -> tuple[pd.Series, dict, dict]:
    """Answers in words that have an order (Low, Medium, High) as the codes
    1, 2, 3 in that order, with the words as their labels. Text has no order
    in Tally but the alphabet's, which would turn a rank correlation round."""
    order = {a: float(i + 1) for i, a in enumerate(dict.fromkeys([*answers, *s.dropna().unique()]))}
    if "missing" in about:
        about = {**about, "missing": [order[a] for a in about["missing"] if a in order]}
    return s.map(order).astype("float64"), {_code(n): values.get(a, a) for a, n in order.items()}, about


def _jamovi_column(f: dict, raw: np.ndarray, labels: list) -> tuple[pd.Series, dict]:
    """A column's values and their labels. Text is held as codes, whose
    labels are the answers; a number's labels are kept only where they say
    more than the number."""
    if f.get("dataType") == "Text":
        answers = {int(e[0]): _answer(e) for e in labels}
        if len(set(answers.values())) != len(answers):
            answers = {int(e[0]): str(e[1]) for e in labels}
        for code in set(np.unique(raw).tolist()) - set(answers) - {NO_ANSWER}:      # never lost without a word
            answers[code] = str(code)
        s = pd.Series(raw).map(answers).astype(object)
        return s.where(s.notna(), None), {answers[int(e[0])]: str(e[1]) for e in labels if str(e[1]) not in ("", answers[int(e[0])])}
    s = pd.Series(raw.astype("float64"))
    if f["type"] == "integer":
        s = s.mask(raw == NO_ANSWER)
    return s, {_code(float(e[0])): str(e[1]) for e in labels if str(e[1]) not in ("", _code(float(e[0])))}


# ---------------------------------------------------------------- JSON

NOT_A_TABLE = "That JSON is not a table: Tally reads a list of records, or an object of equal-length lists."
DEEPEST = 5             # objects in objects, each a column of its own, as home.city is


def _records(value, depth: int = 0) -> list | None:
    """The longest list of records in an object, however it is wrapped:
    {"payload": {"responses": [{...}, ...]}}."""
    if isinstance(value, list):
        return value if value and all(isinstance(r, dict) for r in value) else None
    found = [r for v in value.values() if (r := _records(v, depth + 1))] if isinstance(value, dict) and depth < DEEPEST else []
    return max(found, key=len, default=None)


def _from_json(value) -> pd.DataFrame:
    if isinstance(value, dict):
        lists = {k: v for k, v in value.items() if isinstance(v, list)}
        heads, rows = value.get("columns"), value.get("data")
        if heads and isinstance(heads, list) and isinstance(rows, list) and rows and all(isinstance(r, list) and len(r) == len(heads) for r in rows):
            return _flat(pd.DataFrame(rows, columns=[str(c) for c in heads]))                   # {"columns": ["a", "b"], "data": [[1, 2], ...]}
        if lists and len(lists) == len(value) and len({len(v) for v in lists.values()}) == 1 and (len(lists) > 1 or not _records(value)):
            return _flat(pd.DataFrame(value))                           # {"a": [...], "b": [...]}
        records = _records(value)                               # {"data": [{...}, ...]}
        if records is None and len(value) > 1 and all(isinstance(v, dict) for v in value.values()) and len({frozenset(v) for v in value.values()}) == 1:
            key = next(k for k in ("id", "key", "record") if k not in next(iter(value.values())))
            records = [{key: k, **v} for k, v in value.items()]             # {"p1": {...}, "p2": {...}}
        if records is None:
            raise ReadError(NOT_A_TABLE)
        value = records
    if not isinstance(value, list) or not value:
        raise ReadError("That JSON has no records in it.")
    if all(isinstance(r, dict) for r in value):
        df = pd.json_normalize(value, max_level=DEEPEST)
        parents = {c.rsplit(".", n)[0] for c in df.columns if isinstance(c, str) for n in range(1, c.count(".") + 1)}
        df = df.drop(columns=[c for c in df.columns if c in parents and df[c].isna().all()])            # "home": null for someone, where others have home.city
    elif all(isinstance(r, list) for r in value):
        df = pd.DataFrame(value[1:], columns=[str(c) for c in value[0]]) if all(isinstance(c, str) for c in value[0]) else pd.DataFrame(value)
    else:
        raise ReadError(NOT_A_TABLE)
    return _flat(df)


def _flat(df: pd.DataFrame) -> pd.DataFrame:
    """What is still a list or an object made text: the answers a person
    ticked as "Bus; Train", for Data check to give each a column, and
    anything else as it was written."""
    def said(v):
        if isinstance(v, list) and all(isinstance(x, (str, int, float)) for x in v):
            return "; ".join(str(x) for x in v) or None
        return json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v

    for i in range(df.shape[1]):
        if df.iloc[:, i].map(lambda v: isinstance(v, (list, dict))).any():
            df.isetitem(i, df.iloc[:, i].map(said))
    return df


def read_json(path: str, lines: bool) -> pd.DataFrame:
    try:
        with open(path, "rb") as f:
            raw = f.read()
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ReadError("That JSON is not in UTF-8 text.") from None
    try:
        if lines:
            value = [json.loads(line) for line in text.splitlines() if line.strip()]
        else:
            value = json.loads(text)
    except ValueError as e:
        raise ReadError(f"That JSON could not be read: {str(e)[:120]}") from None
    return _from_json(value)


# ---------------------------------------------------------------- pasted from the clipboard

def read_pasted(text: str) -> tuple[pd.DataFrame, dict[str, dict], list[str]]:
    """A table copied from a spreadsheet arrives as tab-separated text, one
    row to a line; from elsewhere it may be commas. The first row names the
    columns. Returns (data, what is known of each column, notes)."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip("\n")
    if not text.strip():
        raise ReadError("There is nothing on the clipboard to make a table from.")
    table = textfiles.look_at_text(text)
    df = table.read()
    if df.shape[1] == 1 and df.shape[0] == 0:
        raise ReadError("That text has only one line: copy the column names and at least one row.")
    return df, table.known, table.notes

