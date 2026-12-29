# SPDX-License-Identifier: Apache-2.0
"""School results: a percentage for each school, and how many pupils it has.
The average of the percentages takes a school of 12 for as much as one of 120."""

from __future__ import annotations

import pandas as pd
import pytest
from conftest import Study

from tally_engine import chooser, transforms


def schools(**more) -> pd.DataFrame:
    """The larger the school the lower the share: about 80% of 12 pupils, and 50% of 120."""
    small = [i % 4 < 2 for i in range(40)]
    return pd.DataFrame({"School": [f"School {i}" for i in range(40)], "Council": ["East", "West"] * 20, "Pupils": [(12 if s else 120) + i % 8 for i, s in enumerate(small)],
                         "% reaching the standard": [(80.0 if s else 50.0) + i % 7 for i, s in enumerate(small)]}).assign(**more)


def told(s: Study, goal="describe", **slots) -> list[dict]:
    return [c for c in chooser.cautions(s.files, s.meta, goal, slots or {"vars": [s.meta["variables"][3]["name"]]}) if c["kind"] == "large_and_small_alike"]


def test_both_averages_are_given_and_the_schools_can_be_counted_by_their_pupils(files):
    d, s = schools(), Study(files, schools())
    share, n = d["% reaching the standard"], d["Pupils"]
    even, sized = share.mean(), (share * n).sum() / n.sum()
    (said,) = told(s)
    assert f"{even:.1f}% as the rows stand, and {sized:.1f}% with each counted by its Pupils" in said["text"] and "one with 12 Pupils for as much as one with 127" in said["text"]
    of = s.meta["variables"][3]["name"]
    assert told(s, "groups", outcome=[of], groups=["Council"])
    s.meta = transforms.apply(files, s.meta["id"], "weight", {k: v for k, v in said["fix"].items() if k != "op"})["meta"]
    assert f"{sized:.2f}%, over 40 cases" in s.run("descriptives", vars=[of]).plain()[0], "forty schools still, and not all their pupils"
    assert not told(s, vars=[of])


@pytest.mark.parametrize("d, slots", [
    (schools(Pupils=[30 + i % 9 for i in range(40)]), None),                                                                      # all much of a size
    (schools(**{"% reaching the standard": [60.0 + i % 7 for i in range(40)]}), None),                                             # the same either way
    (schools(Reached=lambda d: (d["Pupils"] * d["% reaching the standard"] / 100).round()).assign(**{"% reaching the standard": lambda d: 100 * d["Reached"] / d["Pupils"]}), None),       # the rate itself is compared
    (schools(), {"vars": ["Pupils"]})], ids=["alike in size", "the same either way", "with the counts", "how many pupils"])
def test_where_nothing_need_be_said(files, d, slots):
    assert not told(Study(files, d), **(slots or {}))
