# SPDX-License-Identifier: Apache-2.0
"""Groups of a person's own, each put together from conditions."""

import numpy as np
import pandas as pd
import pytest
from conftest import Study

from tally_engine import chosen, transforms
from tally_engine.datasets import Problem


def people() -> pd.DataFrame:
    return pd.DataFrame({"Age": [18.0, 30, None, 70, 22, 45, None, 80], "Town": ["Leeds", "York", "Leeds", "Hull", "Hull", None, "York", "Leeds"], "Spend": [5.0, 10, 15, 20, 25, 30, 35, 40]})


def made(files, **o):
    s = Study(files, people())
    out = transforms.apply(files, s.meta["id"], "make_groups", o)
    v = out["meta"]["variables"][-1]
    return v, [None if x != x else v["values"][str(int(x))] for x in files.read_frame(out["meta"])[v["name"]]], out["say"]


def test_a_group_and_everyone_else(files):
    v, who, say = made(files, label="Young in Leeds?", groups=[{"name": "Young", "expr": "Age < 25"}], rest="Everyone else")
    assert (v["name"], v["label"], v["measure"], v["values"]) == ("young_in_leeds", "Young in Leeds?", "nominal", {"1": "Young", "2": "Everyone else"})
    # No age is neither young nor everyone else
    assert who == ["Young", "Everyone else", None, "Everyone else", "Young", "Everyone else", None, "Everyone else"]
    assert say == "young_in_leeds made: 2 in “Young”, 4 in “Everyone else”. 2 cases are in no group, for want of an answer."


def test_the_first_that_fits_is_the_one(files):
    v, who, say = made(files, label="Kind", groups=[{"name": "Older", "expr": "Age >= 65"}, {"name": "Leeds", "expr": 'Town = "Leeds"'}])
    # The third has no age, and so may be Older: it is not put in Leeds
    assert who == ["Leeds", None, None, "Older", None, None, None, "Older"]
    assert say == "kind made: 2 in “Older”, 1 in “Leeds”. 5 cases are in no group. 1 case fits more than one, and is in the first."


def test_one_known_to_be_out_by_another_answer_is_out(files):
    # Not from Leeds is enough, whatever the age
    _, who, _ = made(files, label="Kind", groups=[{"name": "Young in Leeds", "expr": 'Age < 25 and Town = "Leeds"'}], rest="The rest")
    assert who == ["Young in Leeds", "The rest", None, "The rest", "The rest", "The rest", "The rest", "The rest"]


def test_a_group_with_no_name_is_called_what_it_is(files):
    v, _, _ = made(files, groups=[{"expr": "Age < 25"}, {"name": " ", "expr": "Spend * 2 > 60"}])
    assert v["values"] == {"1": "Age is under 25", "2": "Spend * 2 > 60"} and v["label"] == "Groups made of Age and Spend" and v["name"] == "groups_made_of_age_and_spend"


@pytest.mark.parametrize("o, why", [
    ({}, "first group"), ({"groups": [{"name": "A"}]}, "first group"), ({"groups": [{"name": "A", "expr": "Age <"}]}, "A: "), ({"groups": [{"name": "A", "expr": "Age > 200"}]}, "No case is in “A”"),
    ({"groups": [{"name": "A", "expr": "Age > 20"}, {"name": "a", "expr": "Age > 1"}]}, "Two groups are called “a”"), ({"groups": [{"name": "A", "expr": "Age > 20"}], "rest": "A"}, "Two groups"),
    ({"groups": [{"name": "A", "expr": "Age > 20"}], "into": "Town"}, "already"), ({"groups": [{"name": "A", "expr": "Age > 20"}] * 21}, "up to 20"),
])
def test_what_cannot_be_made_is_said(files, o, why):
    with pytest.raises(Problem, match=why):
        made(files, **o)


def test_the_groups_stand_beside_each_other_in_an_analysis_and_in_a_later_file(files):
    from tally_engine import later

    s = Study(files, pd.DataFrame({"Age": np.arange(20, 80), "Score": np.arange(60) * 1.5}))
    s.meta = transforms.apply(files, s.meta["id"], "make_groups", {"label": "Life stage", "groups": [{"name": "Younger", "expr": "Age < 40"}], "rest": "Older"})["meta"]
    r = s.run("means", {}, vars=["Score"], by=["life_stage"])
    assert "“Older”" in " ".join(r.plain())
    assert chosen.in_words("life_stage = 1", s.meta["variables"]) == "Life stage is “Younger”"
    assert later.told("make_groups", {"groups": [{"name": "Younger", "expr": "Age < 40"}]}, None, {}) == {"groups": [{"name": "Younger", "expr": "Age < 40"}]}
