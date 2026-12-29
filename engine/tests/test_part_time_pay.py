# SPDX-License-Identifier: Apache-2.0
"""A payroll: more of the women work part time, so the gap in what is paid is
not the gap in the rate of pay."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from conftest import Study

from tally_engine import chooser, transforms


def payroll(hours=None, name="FTE", **more) -> pd.DataFrame:
    """Everybody on much the same rate, and half of the women on three days a week."""
    fte = np.array([0.6 if i % 4 == 0 else 1.0 for i in range(80)])
    rate = 30_000 + 100.0 * (np.arange(80) // 2)
    return pd.DataFrame({"Gender": ["Female", "Male"] * 40, name: fte if hours is None else fte * hours, "Annual salary (£)": rate * fte}).assign(**more)


def told(s: Study, goal="groups", **slots) -> list[dict]:
    pay = next(v["name"] for v in s.meta["variables"] if "alary" in v["name"])
    return [c for c in chooser.cautions(s.files, s.meta, goal, slots or {"outcome": [pay], "groups": ["Gender"]}) if c["kind"] == "part_time_pay"]


@pytest.mark.parametrize("hours, name", [(None, "FTE"), (37.5, "Contracted hours"), (100, "FTE (%)")])
def test_pay_is_compared_as_if_everybody_were_full_time(files, hours, name):
    s = Study(files, payroll(hours, name))
    (said,) = told(s)
    assert said["text"].startswith("20 of these 80 work less than full time by")
    s.meta = transforms.apply(files, s.meta["id"], "compute", {k: v for k, v in said["fix"].items() if k != "op"})["meta"]
    d = files.read_frame(s.meta)
    assert np.allclose(d[said["becomes"]], 30_000 + 100.0 * (np.arange(80) // 2))
    assert s.meta["variables"][-1]["label"] == "Annual salary, as if full time (£)"
    assert "could easily be chance" in s.run("ttest_independent", vars=[said["becomes"]], by=["Gender"]).plain()[0]
    assert not told(s) and not told(s, outcome=[said["becomes"]], groups=["Gender"])


@pytest.mark.parametrize("d", [
    payroll(**{"Annual salary (£)": lambda d: d["Annual salary (£)"] / d["FTE"]}),              # the rate for the year, whatever the hours
    payroll().rename(columns={"Annual salary (£)": "FTE salary (£)"}),
    payroll(FTE=1.0),
    payroll().drop(columns="FTE"),
    payroll().rename(columns={"FTE": "Overtime hours"})], ids=["a rate already", "said to be", "all full time", "no hours", "other hours"])
def test_where_pay_is_a_rate_already_or_nothing_says(files, d):
    assert not told(Study(files, d))


def test_what_was_paid_out_in_all_is_another_question(files):
    s = Study(files, payroll())
    assert not told(s, "describe", vars=[s.meta["variables"][2]["name"]])
