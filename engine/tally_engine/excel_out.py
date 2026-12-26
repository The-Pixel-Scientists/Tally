# SPDX-License-Identifier: Apache-2.0
"""A person's data as a sheet of an Excel workbook.

openpyxl makes a cell of its own for every value, which took 19 seconds and
a gigabyte for 100,000 cases of 19 variables. Here the workbook around the
data (its styles, its headings, the sheet about the variables) is still
openpyxl's, and the rows of data are written straight out of Arrow, a
variable at a time, and put in where they belong. The cells are the same:
numbers in full, text as text whatever it begins with, dates as dates, and
nothing where there is no answer."""

from __future__ import annotations

import datetime as dt
import io
import re
import zipfile

import numpy as np
import pandas as pd

LONGEST = 32_767                # characters in a cell of Excel's
CELLS = 1_000_000               # written at a time
SHEET = "xl/worksheets/sheet1.xml"
_SAID = (("&", "&amp;"), ("<", "&lt;"), (">", "&gt;"), ("\r", "&#13;"))
_DAY = 86_400_000_000_000       # nanoseconds


def letters(column: int) -> str:
    """0 is A, 26 is AA."""
    out, n = "", column + 1
    while n:
        n, left = divmod(n - 1, 26)
        out = chr(65 + left) + out
    return out


def _text(said: str) -> str:
    for a, b in _SAID:
        said = said.replace(a, b)
    return said


def _days(s: pd.Series) -> np.ndarray:
    """Dates as Excel counts them: days since the end of 1899, one fewer
    before March 1900, as it takes that year for a leap year."""
    if s.dt.tz is not None:
        s = s.dt.tz_localize(None)
    ns = s.astype("datetime64[ns]").to_numpy().astype("int64") - pd.Timestamp("1899-12-30").value
    days = np.floor_divide(ns, _DAY)
    whole = np.where((days > 0) & (days <= 60), days - 1, days)
    return whole + (ns - days * _DAY) / _DAY


def _one(v, style: str) -> str:
    """What follows the cell's place, for a value among others not of its kind."""
    if isinstance(v, (bool, np.bool_)):
        return f'" t="b"><v>{int(v)}</v></c>'
    if isinstance(v, (int, float, np.integer, np.floating)) and np.isfinite(v):
        return f'"><v>{int(v) if float(v).is_integer() and abs(v) < 2**53 else repr(float(v)) if isinstance(v, (float, np.floating)) else v}</v></c>'
    if isinstance(v, (dt.datetime, dt.date)):
        return f'"{style}><v>{float(_days(pd.Series(pd.to_datetime([v])))[0])!r}</v></c>'
    return f'" t="inlineStr"><is><t xml:space="preserve">{_text(str(v)[:LONGEST])}</t></is></c>'


def _column(s: pd.Series, letter: str, rows, style: str):
    """One variable's cells for these rows, as Arrow text: nothing at all where there is no answer."""
    import pyarrow as pa
    import pyarrow.compute as pc

    def cells(values, before: str, after: str):
        return pc.fill_null(pc.binary_join_element_wise(f'<c r="{letter}', rows, before, values, after, ""), "")

    if pd.api.types.is_datetime64_any_dtype(s):
        days = pa.array(_days(s), mask=s.isna().to_numpy())
        return cells(days.cast(pa.string()), f'"{style}><v>', "</v></c>")
    if pd.api.types.is_bool_dtype(s):
        return cells(pa.array(s.astype("Int64"), type=pa.int64()).cast(pa.string()), '" t="b"><v>', "</v></c>")
    if pd.api.types.is_integer_dtype(s):
        return cells(pa.array(s).cast(pa.string()), '"><v>', "</v></c>")
    if pd.api.types.is_float_dtype(s):
        v = s.to_numpy(dtype="float64", na_value=np.nan)
        if not np.isinf(v).any():
            blank = np.isnan(v)
            if ((v == np.floor(v)) & (np.abs(v) < 2**53) | blank).all():
                return cells(pa.array(np.where(blank, 0, v).astype("int64"), mask=blank).cast(pa.string()), '"><v>', "</v></c>")
            return cells(pa.array(v, mask=blank).cast(pa.string()), '"><v>', "</v></c>")
    # Text, or more than one kind of thing: each different one is made ready once.
    code, different = pd.factorize(s.astype(object), use_na_sentinel=True)
    ready = pa.array([_one(v, style) for v in different], type=pa.string())
    return cells(ready.take(pa.array(code, mask=code < 0)), "", "")


def rows_of(df: pd.DataFrame, style: str):
    """The data's rows, from the second row of the sheet, a batch at a time."""
    import pyarrow as pa
    import pyarrow.compute as pc

    names = [letters(i) for i in range(len(df.columns))]
    size = max(1, CELLS // max(1, len(df.columns)))
    for start in range(0, len(df), size):
        part = df.iloc[start:start + size]
        rows = pa.array(np.arange(start + 2, start + 2 + len(part))).cast(pa.string())
        cells = [_column(part.iloc[:, i], letter, rows, style) for i, letter in enumerate(names)]
        for row in pc.binary_join_element_wise('<row r="', rows, '">', *cells, "</row>", "").to_pylist():
            yield row


def put_in(book: bytes, df: pd.DataFrame) -> bytes:
    """The workbook with df's rows on its first sheet, which so far has the
    headings, and a row with a date under each variable of dates."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(book)) as old, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as new:
        for name in old.namelist():
            if name != SHEET:
                new.writestr(name, old.read(name))
        page = old.read(SHEET).decode("utf-8")
        top = page.index("</row>") + len("</row>")
        end = page.index("</sheetData>")
        styled = re.search(r' s="\d+"', page[top:end])
        head = re.sub(r'<dimension ref="[^"]*"', f'<dimension ref="A1:{letters(max(0, len(df.columns) - 1))}{len(df) + 1}"', page[:top], count=1)
        with new.open(SHEET, "w", force_zip64=len(df) * len(df.columns) > 25_000_000) as sheet:
            sheet.write(head.encode("utf-8"))
            held, size = [], 0
            for row in rows_of(df, styled[0] if styled else ""):
                held.append(row)
                size += len(row)
                if size > 4_000_000:
                    sheet.write("".join(held).encode("utf-8"))
                    held, size = [], 0
            sheet.write(("".join(held) + page[end:]).encode("utf-8"))
    return out.getvalue()
