"""A till gives each sale the minute it was rung up. What goes up and down is a day of them."""
import numpy as np
import pandas as pd

from tally_engine import chooser, transforms

RNG = np.random.default_rng(6)


def till(files, days, closed=6, a_day=15):
    open_on = [d for d in pd.date_range("2026-11-02", periods=days) if d.dayofweek != closed]
    when = sorted(d + pd.Timedelta(minutes=int(m)) for d in open_on for m in RNG.integers(480, 1020, a_day))
    f = pd.DataFrame({"When": when, "Total": RNG.uniform(2, 20, len(when)).round(2)})
    return files.adopt("till", f, {}, {"kind": "upload"}, dates=True)


def told(files, meta, series="Total"):
    return next((c for c in chooser.cautions(files, meta, "series", {"series": [series], "time": ["When"]}) if c["kind"] == "several_a_period"), None)


def made(files, meta, fix):
    return transforms.aggregate(meta, files.read_frame(meta), fix)


def test_sales_by_the_minute_are_added_up_by_the_day(files):
    meta = till(files, 28)
    one = told(files, meta)
    assert one["fix"]["every"] == "day" and one["fix_label"] == "Add up Total for each day" and "different times, and a series has one figure for each day." in one["text"]
    out = made(files, meta, one["fix"])["new_file"]["df"]
    assert len(out) == 24 and out["Total_sum"].min() > 0            # no row of nought for a Sunday, when it is shut


def test_a_few_days_go_by_the_hour(files):
    assert told(files, till(files, 3, a_day=60))["fix"]["every"] == "hour"


def test_a_day_with_no_sale_among_the_open_ones_is_nought(files):
    meta = till(files, 28)
    df = files.read_frame(meta)
    out = transforms.aggregate(meta, df[df["When"].dt.normalize() != "2026-11-11"], {"by": ["When"], "measures": [{"var": "Total", "fn": "sum"}], "every": "day"})["new_file"]["df"]
    assert len(out) == 24 and out.loc[out["When"] == "2026-11-11", "Total_sum"].tolist() == [0.0]


def test_readings_on_the_hour_are_left_as_they_are(files):
    hours = pd.date_range("2026-11-02", periods=24 * 20, freq="h")
    one = files.adopt("one", pd.DataFrame({"When": hours, "Total": RNG.normal(20, 2, len(hours))}), {}, {"kind": "upload"}, dates=True)
    assert told(files, one) is None
    three = files.adopt("three", pd.DataFrame({"When": np.tile(hours, 3), "Total": RNG.normal(20, 2, 3 * len(hours))}), {}, {"kind": "upload"}, dates=True)
    assert "every" not in told(files, three)["fix"]
