# SPDX-License-Identifier: Apache-2.0
"""The three terms of a school year run from autumn, in headings, answers and the names of sheets."""
from __future__ import annotations

import pandas as pd
import pytest

from tally_engine import quality, ratings, sheets, transforms


@pytest.mark.parametrize("words", [
    ["Autumn", "Spring", "Summer"], ["Fall", "Spring", "Summer"], ["Aut", "Spr", "Sum"], ["Autumn term", "Spring term", "Summer term"], ["Michaelmas", "Lent", "Easter"],
    ["Aut 1", "Aut 2", "Spr 1", "Spr 2", "Sum 1", "Sum 2"], ["Spring", "Summer", "Autumn", "Winter"], ["Spring", "Autumn"],
])
def test_terms_run_from_autumn_and_seasons_from_spring(words):
    assert list(ratings.in_order(tuple(sorted(words))).steps) == words


@pytest.mark.parametrize("words", [["Aut", "Spr"], ["Autumn", "Spring", "Summer", "Winter"], ["Aut 1", "Spr", "Sum"], ["Aut", "Autumn", "Spr", "Sum"], ["Mean", "Sum", "Spring"], []])
def test_what_is_no_school_year(words):
    assert ratings.terms(words) is None


def marks(times, measures=("Reading", "Maths")) -> pd.DataFrame:
    return pd.DataFrame({"Pupil": [f"P{i}" for i in range(20)], **{f"{m}: {t}" if m else t: [90.0 + 3 * k + i for i in range(20)] for m in measures for k, t in enumerate(times)}})


@pytest.mark.parametrize("times, measures, word", [(["Aut", "Spr", "Sum"], ("Reading", "Maths"), "term"), (["Autumn", "Spring", "Summer"], ("",), "term"), (["Spring", "Summer", "Autumn", "Winter"], ("Rain", "Sun"), "season")])
def test_a_column_for_each_term_becomes_a_row_for_each(files, times, measures, word):
    df = marks(times, measures)
    meta = files.adopt("marks.csv", df[[df.columns[0], *df.columns[:0:-1]]], {}, {"kind": "upload"}, dates=True)          # the columns the other way round
    (found,) = [f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["title"] == f"A column for each {word}"]
    long = files.read_meta(transforms.apply(files, meta["id"], found["fix"]["op"], found["fix"]["args"])["new_file"]["id"])
    when = next(v for v in long["variables"] if v["name"] == word.capitalize())
    got = files.read_frame(long)
    assert list(when["values"].values()) == times and when["measure"] == "ordinal" and len(got) == 20 * len(times)
    assert got.groupby(when["name"])[long["variables"][-1]["name"]].min().tolist() == [90 + 3 * k for k in range(len(times))]


def test_sheets_named_after_terms_make_a_term():
    assert sheets.called(["Autumn", "Spring", "Summer"], []) == "Term" and sheets.called(["Spring", "Summer"], []) == "Sheet"
