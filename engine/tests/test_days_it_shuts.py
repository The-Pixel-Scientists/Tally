"""A shop that shuts on Mondays: its week is six days, and a Monday is no gap."""
import numpy as np
import pandas as pd
import pytest

from tally_engine import chooser
from tally_engine.procedures.series import future_labels, left_out, open_on, season_by, shut_on

DAYS = pd.Series(pd.date_range("2025-01-02", "2025-06-29"))
SHOP = DAYS[DAYS.dt.day_of_week != 0].reset_index(drop=True)


def test_the_days_it_is_open_are_its_week():
    assert open_on(SHOP) == [1, 2, 3, 4, 5, 6] and shut_on(SHOP) == "Mondays"
    assert open_on(DAYS) == list(range(7)) and shut_on(DAYS) == ""
    assert shut_on(pd.Series(pd.bdate_range("2025-01-02", periods=10))) == "weekends"
    two = DAYS[~DAYS.dt.day_of_week.isin([0, 1])]
    assert shut_on(two) == "Mondays and Tuesdays" and season_by(two, "date") == ("day", 5)
    # Two bank holidays on a Monday do not make it a day that it opens, and three weeks are too few to tell.
    holidays = pd.concat([SHOP, pd.Series(pd.to_datetime(["2025-05-05", "2025-05-26"]))]).sort_values()
    assert shut_on(holidays) == "Mondays"
    assert shut_on(SHOP[:15]) == ""


def test_only_the_days_it_should_have_opened_are_left_out():
    unit, gone = left_out(SHOP.drop([40, 41]).reset_index(drop=True))
    assert unit == "day" and gone == [SHOP[40], SHOP[41]]
    assert left_out(SHOP) == ("day", [])
    ahead = future_labels(list(SHOP.dt.strftime("%Y-%m-%d")), 3)
    assert ahead == ["2025-07-01", "2025-07-02", "2025-07-03"], "from Sunday 29 June to Tuesday"


@pytest.fixture
def shop(files):
    rng = np.random.default_rng(3)
    takings = 500 + 150 * (SHOP.dt.day_of_week == 5) + rng.normal(0, 10, len(SHOP))
    return pd.DataFrame({"day": SHOP, "takings": takings.round(2)})


def test_the_guide_and_the_decomposition_go_by_it(files, shop):
    from tally_engine.procedures import run

    meta = files.adopt("shop", shop.drop([40, 41]), {}, {"kind": "upload"}, dates=True)
    said = [c for c in chooser.cautions(files, meta, "series", {"series": ["takings"], "time": ["day"]}) if c["kind"] == "periods_left_out"]
    assert len(said) == 1 and said[0]["text"].startswith("Leaving out Mondays, there is a figure for every day but 2, ")
    meta = files.adopt("whole", shop, {}, {"kind": "upload"}, dates=True)
    out = run("decomposition", {"slots": {"series": ["takings"], "time": ["day"]}, "options": {}}, files, meta)
    assert any("6 periods, which is a week without Mondays" in b["text"] for b in out["blocks"] if b["type"] == "notice")
    pattern = next(b for b in out["blocks"] if b["type"] == "table")["rows"]
    assert [r["pos"] for r in pattern] == ["Thursday", "Friday", "Saturday", "Sunday", "Tuesday", "Wednesday"]
    assert max(pattern, key=lambda r: r["effect"])["pos"] == "Saturday"
    ahead = next(b for b in run("smoothing", {"slots": {"series": ["takings"], "time": ["day"]}, "options": {"horizon": 2}}, files, meta)["blocks"] if b.get("title") == "Forecast")
    assert [r["period"] for r in ahead["rows"]] == ["Tuesday 1 July 2025", "Wednesday 2 July 2025"]
    assert any("highest on a Saturday" in b.get("text", "") for b in out["blocks"])
