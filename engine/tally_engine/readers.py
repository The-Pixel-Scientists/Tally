"""Readers for the formats pandas and pyreadstat do not cover with a library
Tally may ship: OpenDocument spreadsheets (.ods), JSON, and a table pasted
from the clipboard.

The usual library for .ods, odfpy, is LGPL, and the engine takes permissive
libraries only (licence-policy.json), so an .ods file is read here with the
standard library: it is a zip holding content.xml, whose tables are rows of
cells. Each reader returns (data, details) for datasets.read_upload.
"""

from __future__ import annotations

import io
import json
import zipfile
import xml.etree.ElementTree as ET

import pandas as pd

MOST_XML = 512 * 1024 * 1024      # content.xml unpacked; the data file's own limit is checked before
MOST_CELLS = 50_000_000            # cells in one sheet, empties included
TRAILING = 10_000                  # repeated empty rows or columns stood for, at most, before content resumes

T = "urn:oasis:names:tc:opendocument:xmlns:table:1.0"
O = "urn:oasis:names:tc:opendocument:xmlns:office:1.0"
X = "urn:oasis:names:tc:opendocument:xmlns:text:1.0"


class ReadError(ValueError):
    """A file that cannot be read as what it says it is. The words are for
    the person."""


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


def read_ods(path: str, sheet: str | None) -> tuple[pd.DataFrame, dict]:
    try:
        with zipfile.ZipFile(path) as z:
            if z.read("mimetype").strip() != b"application/vnd.oasis.opendocument.spreadsheet":
                raise ReadError("That is not an OpenDocument spreadsheet.")
            info = z.getinfo("content.xml")
            if info.file_size > MOST_XML:
                raise ReadError("That spreadsheet is larger than Tally can open.")
            content = z.read(info)
    except (zipfile.BadZipFile, KeyError, OSError):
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
    names = [t.get(f"{{{T}}}name") or f"Sheet{i + 1}" for i, t in enumerate(tables)]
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
    width = max(len(r) for r in rows)
    header = [("" if v is None else str(v)) for v in rows[0]] + [""] * (width - len(rows[0]))
    header = [h if h.strip() else f"V{i + 1}" for i, h in enumerate(header)]
    body = [r + [None] * (width - len(r)) for r in rows[1:]]
    df = pd.DataFrame(body, columns=header)
    df = df.dropna(how="all").reset_index(drop=True)
    for col in df.columns:            # a column of numbers arrives as numbers, not objects
        s = df[col]
        if s.map(lambda v: v is None or isinstance(v, (int, float)) and not isinstance(v, bool)).all():
            df[col] = pd.to_numeric(s)
    return df, {"sheets": names, "sheet": use}


# ---------------------------------------------------------------- JSON

def _from_json(value) -> pd.DataFrame:
    if isinstance(value, dict):
        lists = {k: v for k, v in value.items() if isinstance(v, list)}
        if len(lists) == 1 and all(isinstance(r, dict) for r in next(iter(lists.values()))):
            value = next(iter(lists.values()))                 # {"data": [{...}, ...]}
        elif lists and len(lists) == len(value) and len({len(v) for v in lists.values()}) == 1:
            return pd.DataFrame(value)                           # {"a": [...], "b": [...]}
        else:
            raise ReadError("That JSON is not a table: Tally reads a list of records, or an object of equal-length lists.")
    if not isinstance(value, list) or not value:
        raise ReadError("That JSON has no records in it.")
    if all(isinstance(r, dict) for r in value):
        df = pd.json_normalize(value, max_level=1)
    elif all(isinstance(r, list) for r in value):
        df = pd.DataFrame(value[1:], columns=[str(c) for c in value[0]]) if all(isinstance(c, str) for c in value[0]) else pd.DataFrame(value)
    else:
        raise ReadError("That JSON is not a table: Tally reads a list of records, or an object of equal-length lists.")
    for col in df.columns:            # what is still a list or an object is kept as its text
        if df[col].map(lambda v: isinstance(v, (list, dict))).any():
            df[col] = df[col].map(lambda v: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v)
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

def read_pasted(text: str) -> pd.DataFrame:
    """A table copied from a spreadsheet arrives as tab-separated text, one
    row to a line; from elsewhere it may be commas. The first row names the
    columns."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip("\n")
    if not text.strip():
        raise ReadError("There is nothing on the clipboard to make a table from.")
    first = text.split("\n", 1)[0]
    sep = next((c for c in ("\t", ",", ";") if c in first), None)
    try:
        if sep is None:
            df = pd.read_csv(io.StringIO(text), sep=None, engine="python")
        else:
            df = pd.read_csv(io.StringIO(text), sep=sep, engine="python" if sep != "\t" else "c")
    except (pd.errors.ParserError, pd.errors.EmptyDataError, ValueError) as e:
        raise ReadError(f"That text could not be read as a table: {str(e)[:120]}") from None
    if df.shape[1] == 1 and df.shape[0] == 0:
        raise ReadError("That text has only one line: copy the column names and at least one row.")
    return df

