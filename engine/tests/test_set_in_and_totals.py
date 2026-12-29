# SPDX-License-Identifier: Apache-2.0
"""Names set in under a heading, totals that do not add up, and a column of totals."""
from __future__ import annotations

import pandas as pd
import pytest

from tally_engine import chooser, datasets, quality, transforms


@pytest.mark.parametrize("said, read", [
    (["NORTH", "  North 1", "  North 2 "], ["NORTH", "North 1", "North 2"]), (["\u00a0x", "y"], ["x", "y"]),
    (["Yes", "Yes ", "No"], None), (["a", "b"], None), (["a", "  "], None),
])
def test_the_spaces_that_set_a_name_in_are_no_part_of_it(said, read):
    level = datasets.without_indents(pd.Series(said, dtype="str"))
    assert (None if level is None else level.tolist()) == read


def test_an_answer_with_a_space_too_many_is_still_asked_about(files):
    meta = files.adopt("a.csv", pd.DataFrame({"Came": ["Yes", "Yes ", "No", "Yes", "No "] * 8}), {}, {"kind": "upload"}, dates=True)
    assert files.read_frame(meta)["Came"].nunique() == 4
    assert any("spelt more than one way" in f["title"] for f in quality.check(meta, files.read_frame(meta))["findings"])


def sales(last: str, rep) -> pd.DataFrame:
    return pd.DataFrame({"Region": ["North"] * 6 + ["South"] * 6 + ["East"] * 6 + [last], "Rep": [f"Rep {i}" for i in range(18)] + [rep], "Sold": [*range(20, 38), 9]})


@pytest.mark.parametrize("last, rep, told", [("Grand total", None, True), ("Total", None, True), ("Totals:", None, True), ("Total", "Rep 18", False), ("West", None, False)])
def test_a_total_that_does_not_add_up_is_told_of(files, last, rep, told):
    """Left from an older month, it is not taken out when the file is opened."""
    meta = files.adopt("sales.csv", sales(last, rep), {}, {"kind": "upload"}, dates=True)
    found = [f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "for_everybody"]
    assert bool(found) == told
    if told:
        assert found[0]["fix"]["args"]["expr"] == f'Region <> "{last}"'


def test_a_column_of_totals_is_a_number(files):
    came = [5, 6, 7, 8, 8, 9, 9, 9, 10, 10] * 4
    meta = files.adopt("register.csv", pd.DataFrame({"Name": [f"S {i}" for i in range(40)], "Total": came, "Overall total": came, "Total satisfaction": [1, 2, 3, 4, 5] * 8}), {}, {"kind": "upload"}, dates=True)
    assert [v["measure"] for v in meta["variables"]][1:] == ["scale", "scale", "ordinal"]


def wards() -> pd.DataFrame:
    rows = [(part.upper(), None, None) if not i else (f"  {part} ward {i}", 1000 + 37 * i, 40 + i + j) for j, part in enumerate(("North", "South", "East")) for i in range(7)]
    return pd.DataFrame(rows, columns=["Area", "Households", "Owned"])


def test_the_guide_offers_the_parts_of_a_table_to_compare(files):
    """Area holds NORTH and its wards: nobody shares a ward, and the part is the group."""
    meta = files.adopt("wards.csv", wards(), {}, {"kind": "upload"}, dates=True)
    (told,) = [c for c in chooser.cautions(files, meta, "groups", {"outcome": ["Owned"], "groups": ["Area"]}) if c.get("variable") == "Area"]
    assert told["kind"] == "parts_of_a_table" and "“NORTH”, “SOUTH” and “EAST” head the rows below them" in told["text"]
    fix = dict(told["fix"])
    after = transforms.apply(files, meta["id"], fix.pop("op"), fix)["meta"]
    assert files.read_frame(after)[told["becomes"]].value_counts().to_dict() == {"NORTH": 6, "SOUTH": 6, "EAST": 6}
    assert not [c for c in chooser.cautions(files, after, "groups", {"outcome": ["Owned"], "groups": ["Section"]}) if c["kind"] == "parts_of_a_table"]
