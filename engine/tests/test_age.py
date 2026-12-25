"""Ages worked out from dates of birth, and the guide's offer to do it."""
import datetime as dt

import numpy as np
import pandas as pd
import pytest

from tally_engine import later
from tally_engine.chooser import cautions
from tally_engine.datasets import Problem
from tally_engine.transforms import apply

BORN = pd.to_datetime(["1990-06-30", "1990-07-01", "2004-02-29", "2024-12-25", None])


@pytest.fixture()
def people(study):
    return study(pd.DataFrame({"dob": BORN, "seen": pd.to_datetime(["2025-06-30", "2025-06-30", "2025-02-28", "2025-12-24", "2025-01-01"]), "bmi": [20.0, 21, 22, 23, 24]})).meta


def ages(files, meta, name="Age"):
    return files.read_frame(meta, [name])[name].tolist()


def test_a_year_is_counted_on_the_birthday(files, people):
    on = apply(files, people["id"], "age", {"start": "dob", "on": "2025-06-30"})
    assert ages(files, on["meta"])[:4] == [35, 34, 21, 0] and np.isnan(ages(files, on["meta"])[4])
    assert on["meta"]["variables"][-1]["label"] == "Age on 30 Jun 2025"
    at = apply(files, people["id"], "age", {"start": "dob", "end": "seen", "into": "age_seen"})
    assert ages(files, at["meta"], "age_seen")[:4] == [35, 34, 20, 0]          # the day before a 29 February birthday
    assert at["say"].startswith("age_seen made: ages at seen, 0 to 35.")


def test_today_is_kept_with_the_change(files, people):
    meta = apply(files, people["id"], "age", {"start": "dob"})["meta"]
    assert meta["steps"][-1]["o"]["on"] == dt.date.today().isoformat()
    assert later.told("age", {"start": "dob", "on": "2020-01-01"}, None, {}) == {"start": "dob", "on": "2020-01-01"}


def test_dates_that_give_no_age_are_said(files, study, people):
    said = apply(files, people["id"], "age", {"start": "dob", "on": "2010-01-01"})["say"]
    assert "1 case has no age, because dob is after 1 Jan 2010: check that date." in said
    old = study(pd.DataFrame({"dob": pd.to_datetime(["1880-01-01", "1990-01-01"]), "n": [1.0, 2]})).meta
    assert "over 120" in apply(files, old["id"], "age", {"start": "dob", "on": "2025-01-01"})["say"]
    for o, words in (({"start": "bmi"}, "dates of birth"), ({"start": "dob", "end": "dob"}, "two different dates"), ({"start": "dob", "end": "bmi"}, "Choose a date"),
                     ({"start": "dob", "on": "soon"}, "as a date"), ({"start": "dob", "on": "1900-01-01"}, "None of the dates")):
        with pytest.raises(Problem, match=words):
            apply(files, people["id"], "age", o)


def offered(files, meta, goal="describe", slots=None):
    return [c["fix"] for c in cautions(files, meta, goal, slots or {"vars": ["dob"]}) if c["kind"] in ("dates_apart", "date_of_birth")]


def test_the_guide_offers_ages_for_dates_of_birth(files, study):
    days = pd.date_range("1950-03-01", "2001-05-01", periods=40).normalize()
    alone = study(pd.DataFrame({"dob": days, "bmi": np.arange(40.0)})).meta
    (fix,) = offered(files, alone)
    assert fix == {"op": "age", "start": "dob", "into": "Age", "on": dt.date.today().isoformat()}
    seen = study(pd.DataFrame({"Date_of_birth": days, "visit": pd.date_range("2025-01-01", periods=40), "Age": np.arange(40.0)})).meta
    (fix,) = offered(files, seen, "groups", {"outcome": ["Age"], "groups": ["Date_of_birth"]})
    assert fix == {"op": "age", "start": "Date_of_birth", "into": "Date_of_birth_age", "end": "visit"}
    babies = study(pd.DataFrame({"dob": pd.date_range(dt.date.today() - dt.timedelta(days=100), periods=40), "g": np.arange(40.0)})).meta
    assert [f["op"] for f in offered(files, babies)] == ["date_groups"]
