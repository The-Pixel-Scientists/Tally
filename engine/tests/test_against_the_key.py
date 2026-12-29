# SPDX-License-Identifier: Apache-2.0
"""A quiz with the answer given beside the right one, where the guide counted
how many said B; and two averages of different cases told as if of the same."""

from __future__ import annotations

import pandas as pd
import pytest
from conftest import Study

from tally_engine import chooser, transforms
from tally_engine.procedures import run


def quiz(key="Correct answer", given="Given answer") -> pd.DataFrame:
    return pd.DataFrame({"Question": [f"Q{i // 8 + 1}" for i in range(48)], key: [None if i == 5 else "ABCD"[i // 8 % 4] for i in range(48)], given: ["ABCD"[(i // 8 + (i % 3 == 0)) % 4] for i in range(48)]})


def told(s: Study, goal="describe", **slots) -> list[dict]:
    return [c for c in chooser.cautions(s.files, s.meta, goal, slots) if c["kind"] == "against_the_key"]


def test_how_many_were_right(files):
    s = Study(files, quiz())
    (said,) = told(s, "groups", outcome=["Given_answer"], groups=["Question"])
    assert said["text"].startswith("Correct answer is beside Given answer, and the two are the same in 31 of 47.") and said["fills"] == {"outcome": ["answered_right"]}
    meta = transforms.apply(files, s.meta["id"], "compute", {k: v for k, v in said["fix"].items() if k != "op"})["meta"]
    made = files.read_frame(meta)["answered_right"]
    assert made.sum() == 31 and made.isna().sum() == 1 and meta["variables"][-1]["values"] == {"1": "Yes", "0": "No"} and meta["variables"][-1]["label"] == "Given answer was right"
    assert told(s, vars=["Correct_answer", "Given_answer"])[0]["fills"] == {"vars": ["answered_right"]}


@pytest.mark.parametrize("d", [quiz("Question answered"), quiz(given="Region"), quiz().assign(**{"Given answer": "Z"}), quiz().assign(**{"Correct answer": range(48)})], ids=["no key", "no answer", "nothing alike", "figures beside words"])
def test_where_it_is_not_the_question(files, d):
    s = Study(files, d)
    assert not told(s, vars=[s.meta["variables"][2]["name"]])


def test_two_averages_of_different_cases_are_said_to_be(files):
    asked = [200_000 + 5_000 * i for i in range(40)]
    s = Study(files, pd.DataFrame({"Asking price (£)": asked, "Sold price (£)": [x - 4_000 if i < 25 else None for i, x in enumerate(asked)]}))
    plain = lambda **o: next(b["text"] for b in run("descriptives", {"slots": {"vars": [v["name"] for v in s.meta["variables"]]}, "options": o}, files, s.meta)["blocks"] if b.get("plain"))
    assert plain().endswith("Sold price was £256,000, over 25. Those are not all the same cases: of the 25 with both, the averages were £260,000 and £256,000."), plain()
    s = Study(files, pd.DataFrame({"Asking price (£)": asked, "Sold price (£)": [x - 4_000 for x in asked]}))
    assert plain().endswith("Sold price was £293,500.")
