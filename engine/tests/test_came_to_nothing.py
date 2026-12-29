# SPDX-License-Identifier: Apache-2.0
"""A holiday let's bookings: the money of those cancelled is still on their
rows, and was added into the takings without a word."""

from __future__ import annotations

import pandas as pd
import pytest
from conftest import Study

from tally_engine import chooser, transforms


def bookings(status: list, amount=lambda i, s: 100 + i, **more) -> pd.DataFrame:
    said = [status[i % len(status)] for i in range(60)]
    return pd.DataFrame({"Property": ["Barn", "Cottage"] * 30, "Total (£)": [amount(i, s) for i, s in enumerate(said)], "Status": said, **more})


def told(s: Study, goal="describe", **slots) -> list[dict]:
    slots = slots or {"vars": [s.meta["variables"][1]["name"]], "by": ["Property"]}
    return [c for c in chooser.cautions(s.files, s.meta, goal, slots) if c["kind"] == "counted_though_off"]


def test_cancelled_bookings_are_left_out_at_one_press(files):
    s = Study(files, bookings(["Confirmed", "Confirmed", "Cancelled", None, "Cancelled by guest"]))
    total, d = s.meta["variables"][1]["name"], files.read_frame(s.meta)
    (said,) = told(s)
    off = d["Status"].isin(["Cancelled", "Cancelled by guest"])
    assert said["text"].startswith(f"24 of the 60 rows are “Cancelled” and “Cancelled by guest” under Status, and their Total (£{d[total][off].sum():,.0f} in all) would be counted")
    s.meta = transforms.apply(files, s.meta["id"], "select", said["fix"])["meta"]
    assert s.run("means", {"total": True}, vars=[total], by=["Property"]).plain()[0].startswith(f"Added together, Total comes to £{d[total][~off].sum():,.0f} over 36 cases"), "a row with nothing said of it stays"
    assert not told(s)


@pytest.mark.parametrize("status, amount", [
    (["Paid", "Partly refunded", "Not cancelled", "Awaiting refund"], lambda i, s: 100 + i),           # none of these came to nothing
    (["Paid", "Refunded"], lambda i, s: 100 + i if s == "Paid" else 0.0),                              # nothing in the total already
    (["Paid", "Refunded"], lambda i, s: 100 + i if s == "Paid" else -100.0 - i),                       # and here taken away
    (["Cancelled", "Refunded", "Paid"], lambda i, s: 100 + i)])                                        # a list of cancellations
def test_what_is_no_cancelled_booking(files, status, amount):
    assert not told(Study(files, bookings(status, amount)))


def test_it_is_asked_of_amounts_alone_and_not_of_the_status_itself(files):
    s = Study(files, bookings(["Confirmed", "Confirmed", "Cancelled"], Age=[20 + i for i in range(60)]))
    total = s.meta["variables"][1]["name"]
    assert not told(s, vars=["Age"], by=["Property"])
    assert not told(s, vars=[total], by=["Status"])
    assert told(s, "groups", outcome=[total], groups=["Property"])


def test_statuses_held_as_numbers(files):
    d = bookings(["Confirmed", "Confirmed", "Cancelled"]).assign(Status=[1.0, 1.0, 2.0] * 20)
    s = Study(files, d, known={"Status": {"values": {"1": "Confirmed", "2": "Cancelled"}, "measure": "nominal"}})
    (said,) = told(s)
    assert said["fix"]["expr"] == "Status <> 2"


def test_a_wide_survey_is_not_read_a_question_at_a_time(files, monkeypatch):
    """1,000 questions beside the amount took over three seconds, a file read for each."""
    s = Study(files, bookings(["Confirmed", "Confirmed", "Cancelled"], **{f"Q{i}": ["Yes", "No", "Not sure"] * 20 for i in range(120)}))
    reads, read = [], files.read_frame
    monkeypatch.setattr(files, "read_frame", lambda *a, **k: (reads.append(a[1:]), read(*a, **k))[1])
    assert told(s) and len(reads) < 30, len(reads)
