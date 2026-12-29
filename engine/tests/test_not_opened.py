# SPDX-License-Identifier: Apache-2.0
"""A file that Tally does not open is answered with what to do about it."""
from __future__ import annotations

import openpyxl
import pytest

from tally_engine import datasets, readers


@pytest.mark.parametrize("name, says", [
    ("budget.numbers", "In Numbers, choose File, Export To, Excel"), ("survey.gsheet", "only a link to a Google Sheet"), ("report.PDF", "Data, Get Data, From File, From PDF"),
    ("minutes.docx", "Copy the table out of it"), ("page.html", "Copy the table out of it"), ("scan.jpg", "Open the file it was made from"), ("results.spv", "ends in .sav"),
    ("code.sps", "Change, Use SPSS syntax"), ("trial.jasp", "Export Data"), ("notes.xyz", "Tally opens CSV"), ("notes", "Tally opens CSV"),
])
def test_what_to_do_with_it(tmp_path, name, says):
    (tmp_path / name).write_bytes(b"anything")
    with pytest.raises(datasets.Problem, match=".") as told:
        datasets.read_upload(str(tmp_path / name), name)
    assert says in str(told.value)


def test_none_of_them_is_a_kind_tally_opens():
    assert not set(readers._NOT_OPENED) & set(datasets.FILE_TYPES)


@pytest.mark.parametrize("ending, what", [("xlsx", "That workbook is damaged"), ("omv", "damaged")])
def test_half_a_download(tmp_path, ending, what):
    book = openpyxl.Workbook()
    for i in range(500):
        book.active.append([i, i * 2.5, f"row {i}"])
    book.save(tmp_path / "whole.xlsx")
    (tmp_path / f"half.{ending}").write_bytes((tmp_path / "whole.xlsx").read_bytes()[:3000])
    with pytest.raises(datasets.Problem) as told:
        datasets.read_upload(str(tmp_path / f"half.{ending}"), f"half.{ending}")
    assert what in str(told.value) and "zip" not in str(told.value)
