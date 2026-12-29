# SPDX-License-Identifier: Apache-2.0
"""A table pasted from an assistant's answer, a wiki or a report."""
from __future__ import annotations

import pytest

from tally_engine import readers


@pytest.mark.parametrize("text, first", [
    ("| Name | Age |\n|---|---|\n| Ann | 31 |\n| Bob | 44 |\n", {"Name": "Ann", "Age": 31}),
    ("Name | Age\n:--- | ---:\n**Ann** | 31\nBob | 44", {"Name": "Ann", "Age": 31}),
    ("| Region | Sales (£) | Note |\n|:--|--:|---|\n| North | £1,200 | a \\| b |\n| South | £900 |  |\n", {"Region": "North", "Sales (£)": 1200, "Note": "a | b"}),
    ("Region  Units  Value\nNorth East  12  100\nSouth  14  90\nYorkshire and Humber  9  80\n", {"Region": "North East", "Units": 12, "Value": 100}),
])
def test_a_table_with_bars_or_spaces_between_its_cells(text, first):
    assert readers.read_pasted(text)[0].iloc[0].to_dict() == first


def test_other_text_with_bars_in_it_is_left_as_it_is():
    for text in ("a|b\nc|d\ne|f", "Name\tPick\nAnn\tx | y\nBob\ty | z"):
        assert readers._without_bars(text) == text
