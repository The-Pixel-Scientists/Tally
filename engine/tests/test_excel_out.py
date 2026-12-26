# SPDX-License-Identifier: Apache-2.0
"""Data saved as Excel, written straight out rather than a cell at a time
(excel_out.py), and variables read a few together (Files.each_column)."""

from __future__ import annotations

import io

import numpy as np
import pandas as pd
import pytest
from openpyxl import load_workbook

from tally_engine import find
from tally_engine.datasets import Files, adopt_frame, export_frame, formulas_as_text, read_upload, with_labels
from tally_engine.excel_out import CELLS, letters

ODD = pd.DataFrame({
    "words": ["=1+1", " x\r\n<&>\"'", "#N/A", "", "Ünï 👋", None],
    "n": [1, 2.5, 1e300, -0.1, 1 / 3, np.nan],
    "whole": [1, 2, 3, 4, 5, 6],
    "endless": [np.inf, 1, 2, 3, 4.5, -np.inf],
    "id": [2**53 - 1, 10**15, 123456789, 0, -1, None],
    "when": pd.to_datetime(["1850-01-01", "1900-01-20", "1900-03-01", "2020-02-29 13:05:09", None, "2100-12-31 23:59:59.5"], format="mixed"),
    "coded": [1, 2, 3, None, 1, 2],
    "nothing": [None] * 6,
})
KNOWN = {"coded": {"values": {"1": "=Yes", "2": "No & <b>"}}, "when": {"values": {"1900-03-01": "The first"}}}


def as_openpyxl_writes(df, meta, labels):
    by_name = {v["name"]: v for v in meta["variables"]}
    df = df.copy()
    for c in df.columns:
        if labels and by_name[c].get("values"):
            df[c] = with_labels(df[c], by_name[c]["values"])
    out = io.BytesIO()
    with pd.ExcelWriter(out, engine="openpyxl") as w:
        df.to_excel(w, index=False, sheet_name="Data")
        formulas_as_text(w.book)
    return load_workbook(io.BytesIO(out.getvalue()))["Data"]


@pytest.mark.parametrize("labels", [False, True])
def test_every_cell_is_the_one_openpyxl_would_write(labels):
    df, variables = adopt_frame(ODD.copy(), KNOWN)
    meta = {"variables": variables, "rows": len(df)}
    book = load_workbook(io.BytesIO(export_frame(df, meta, "xlsx", labels)[0]))
    assert book.sheetnames == ["Data"] + ([] if labels else ["Variables"])
    new, old = book["Data"], as_openpyxl_writes(df, meta, labels)
    assert new.dimensions == old.dimensions == "A1:H7"
    for a, b in zip(new.iter_rows(), old.iter_rows()):
        for x, y in zip(a, b):
            assert (x.value, type(x.value), x.number_format) == (y.value, type(y.value), y.number_format), x.coordinate


def test_a_long_answer_is_cut_where_excel_stops_and_numbers_are_in_full(tmp_path):
    df, variables = adopt_frame(pd.DataFrame({"said": ["y" * 40_000, "z"], "n": [0.1 + 0.2, 1 / 3]}), None)
    path = tmp_path / "long.xlsx"
    path.write_bytes(export_frame(df, {"variables": variables, "rows": 2}, "xlsx", False)[0])
    back = read_upload(str(path), "long.xlsx")[0]
    assert len(back["said"].iloc[0]) == 32_767
    assert back["n"].tolist() == [0.1 + 0.2, 1 / 3]


def test_more_cells_than_are_written_at_a_time(tmp_path, monkeypatch):
    from tally_engine import excel_out

    monkeypatch.setattr(excel_out, "CELLS", 100)
    df, variables = adopt_frame(pd.DataFrame({f"v{i}": np.arange(95) * i for i in range(30)}), None)
    path = tmp_path / "wide.xlsx"
    path.write_bytes(export_frame(df, {"variables": variables, "rows": 95}, "xlsx", False)[0])
    pd.testing.assert_frame_equal(read_upload(str(path), "wide.xlsx")[0], df, check_dtype=False)
    assert CELLS > 100
    assert [letters(i) for i in (0, 25, 26, 701, 702, 16_383)] == ["A", "Z", "AA", "ZZ", "AAA", "XFD"]


def test_a_wide_file_is_not_opened_again_for_every_variable(files: Files, monkeypatch):
    df = pd.DataFrame({f"q{i}": ["Agree", "Disagree", "Neither"] for i in range(300)} | {"n": [1, 2, 3]})
    meta = files.create("wide", *[adopt_frame(df, None)[0]])
    opened = []
    real = Files.read_frame
    monkeypatch.setattr(Files, "read_frame", lambda self, m, columns=None: (opened.append(columns), real(self, m, columns))[1])
    assert find.find(files, meta, {"text": "neither"})["total"] == 300
    assert find.find(files, meta, {"text": "neither"})["row"] == 2
    assert len(opened) <= 6
    opened.clear()
    names = [v["name"] for v in meta["variables"]]
    got = dict(files.each_column(meta, names))
    assert list(got) == names and got["n"].tolist() == [1, 2, 3]
