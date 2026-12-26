"""Control charts. The wafers and the flow rates are the worked examples of
the NIST/SEMATECH e-Handbook of Statistical Methods (6.3.2 and 6.3.3), and
the limits are the ones it gives."""

import numpy as np
import pandas as pd
import pytest
from conftest import data, run_shown

from tally_engine import chooser
from tally_engine.procedures.control import changed_at, limits, signals

FLOW = [49.6, 47.6, 49.9, 51.3, 47.8, 51.2, 52.6, 52.4, 53.6, 52.1]
DEFECTS = [16, 14, 28, 16, 12, 20, 10, 12, 10, 17, 19, 17, 14, 16, 15, 13, 14, 16, 11, 20, 11, 19, 16, 31, 13]
FAILED = [12, 15, 8, 10, 4, 7, 16, 9, 14, 10, 5, 6, 17, 12, 22, 8, 10, 5, 13, 11, 20, 18, 24, 15, 9, 12, 7, 13, 9, 6]


@pytest.fixture
def chart(study):
    def of(y, options=None, base=None, months=True):
        data = {"Month": pd.date_range("2023-01-01", periods=len(y), freq="MS").strftime("%b-%y"), "Falls": y, **({} if base is None else {base[0]: base[1]})}
        s = study(pd.DataFrame(data).sample(frac=1, random_state=2) if months else pd.DataFrame(data))
        slots = {"series": ["Falls"], **({"time": ["Month"]} if months else {}), **({} if base is None else {"base": [base[0]]})}
        out = s.run("control_chart", options or {}, **slots)
        out.shown = lambda: run_shown(out.result["code"], s.files.read_frame(s.meta))
        return out
    return of


def told(out) -> str:
    return next(b["text"] for b in out.result["blocks"] if b.get("plain"))


def test_single_figures_have_the_limits_the_handbook_gives(chart):
    out = chart(FLOW)
    row = out.tables()[0]["rows"][0]
    np.testing.assert_allclose([row["mid"], row["lo"], row["hi"]], [50.81, 45.8159, 55.8041], atol=2e-4)
    assert "make no pattern" in told(out)
    assert "only 10 points" in out.notices()[0]
    shown = out.shown()
    np.testing.assert_allclose([shown["mean"], shown["low"][0], shown["high"][0]], [row["mid"], row["lo"], row["hi"]])


def test_counts_have_the_limits_the_handbook_gives(chart):
    out = chart(DEFECTS, {"kind": "c"}, months=False)
    row = out.tables()[0]["rows"][0]
    assert (row["mid"], row["lo"], row["hi"]) == (16, 4, 28)
    assert "Point 24 (31) is above the upper limit of 28.0" in told(out)
    assert "Falls was out of the ordinary at point 24 (31)" in next(c for c in out.charts())["headline"]


def test_shares_have_the_limits_the_handbook_gives_until_they_vary_more_than_chance():
    y, n = np.array(FAILED, float), np.full(30, 50.0)
    mid, lo, hi, wider = limits("p", y, n, 30)
    np.testing.assert_allclose([mid[0], mid[0] + (hi[0] - mid[0]) / wider], [0.2313, 0.4102], atol=2e-4)
    assert lo[0] == 0
    z = (y / n - mid) / np.sqrt(mid * (1 - mid) / n)
    assert wider == pytest.approx(np.abs(np.diff(z)).mean() / 1.128)


def test_a_share_is_told_from_a_rate_by_what_it_is_out_of(chart):
    seen = np.tile([200, 240, 180, 220], 6)
    share = chart(np.tile([20, 25, 18, 21], 6), base=("Patients", seen))
    assert share.tables()[0]["title"] == "Shares: Falls as a share of Patients"
    rate = chart(np.tile([20, 25, 18, 21], 6), base=("Bed_days", seen * 30))
    assert rate.tables()[0]["title"] == "Rates: Falls per 1,000 Bed_days"
    np.testing.assert_allclose(rate.tables()[0]["rows"][0]["mid"], 1000 * 84 / (840 * 30))
    np.testing.assert_allclose(rate.shown()["high"] * 1000, rate.charts()[0]["series"][1]["hi"][-24:])


def test_a_lasting_change_is_said_first_and_new_limits_are_offered(chart):
    y = [50, 53, 49, 51, 52, 48, 50, 51, 49, 52, 50, 48, 60, 62, 59, 61, 60, 63, 61, 59, 62, 60]
    out = chart(y)
    assert told(out).startswith("Falls has done more than go up and down as chance would have it. Every figure from Jan-24 on, 10 in all, is above the average")
    assert out.charts()[0]["headline"] == "Falls rose at about Jan-24, from an average of 50.2 to 60.7"
    assert "The change seems to have come at about Jan-24: the average was 50.2 until then and 60.7 since." in told(out)
    assert any("with new ones from Jan-24" in n for n in out.notices())
    for said in ("Jan-24", "jan-24"):
        again = chart(y, {"since": said})
        np.testing.assert_allclose([r["mid"] for r in again.tables()[0]["rows"]], [np.mean(y[:12]), np.mean(y[12:])])
        assert told(again) == "The average of Falls was 50.2 until Dec-23, then 60.7 from Jan-24. That is a bigger step than its usual ups and downs would make. Within each of those times nothing else stands out."
    same = chart([50, 53, 49, 51, 52, 48, 50, 51, 49, 52, 50, 48, 51, 50, 52, 49], {"since": "Sep-23"})
    assert "could easily come of its usual ups and downs" in told(same) and same.charts()[0]["headline"] == "Falls was much the same before and after Sep-23"
    assert out.result["next"][0]["options"] == {"since": "Jan-24"}
    before = chart(y, {"first": 12})
    np.testing.assert_allclose(before.tables()[0]["rows"][0]["mid"], np.mean(y[:12]))
    assert not any("with new ones from" in n for n in before.notices())


@pytest.mark.parametrize("v, what", [
    ([5, 5.1, 4.9, 5, 5.2, 9.5, 4.8, 5], ["above"]),
    ([4, 6, 6, 6, 6, 5, 6, 6, 6, 6, 4], ["high"]),                  # one on the average itself does not break the run
    ([4.6, 4.7, 4.8, 4.9, 5.1, 5.2, 5.3], ["rose"]),
    ([4.6, 4.7, 4.8, 4.9, 4.9, 5.1, 5.2], []),                      # two alike break the climb
    ([5, 7.2, 5.1, 7.3, 4.9, 5, 4.8], ["near the upper"]),
])
def test_what_stands_out(v, what):
    one = np.ones(len(v))
    assert [s["what"] for s in signals(np.array(v, float), 5 * one, 2 * one, 8 * one, 8)] == what


@pytest.mark.parametrize("options, base, said", [
    ({"kind": "p"}, None, "what the counts are out of"),
    ({"since": "June"}, None, "There is no period called “June”"),
    ({"since": "Mar-23"}, None, "There are only 2 points before Mar-23"),
    ({"kind": "c"}, None, "not whole counts"),
    ({"first": 3}, None, "at least 5 points"),
    ({}, ("Patients", [0] * 10), "0 or below"),
])
def test_what_it_cannot_do_is_said(chart, options, base, said):
    with pytest.raises(Exception, match=said):
        chart(FLOW, options, base)


def test_the_guide_offers_it_and_first_where_the_file_says_out_of_how_many(study):
    rng, when = np.random.default_rng(5), pd.date_range("2023-01-01", periods=24, freq="MS")
    days = rng.integers(2400, 3300, 24)
    s = study(pd.DataFrame({"Month": when, "Falls": rng.poisson(days * 0.006), "Bed_days": days, "Average_wait": rng.normal(40, 4, 24)}))
    given = lambda y: chooser.suggest_tried(s.files, s.meta, "series", {"series": [y], "time": ["Month"]})
    first = given("Falls")[0]
    assert first["procedure"] == "control_chart" and first["slots"]["base"] == ["Bed_days"]
    assert s.run("control_chart", first["options"], **first["slots"]).tables()[0]["title"] == "Rates: Falls per 1,000 Bed_days"
    assert [x["procedure"] for x in given("Average_wait")][:2] == ["smoothing", "control_chart"]
    assert next(x for x in given("Average_wait") if x["procedure"] == "control_chart")["slots"]["base"] == []


def test_a_time_that_came_and_went_is_not_called_one_change(chart):
    out = chart([50, 53, 49, 51, 52, 48, 50, 51, 49, 60, 62, 59, 61, 60, 63, 61, 59, 62, 60, 50, 48, 51, 52, 49, 50, 53, 48, 51, 50])
    assert "Every figure from Aug-24 on, 10 in all, is below the average" in told(out)
    assert "seems to have come" not in told(out) and not out.notices()


def test_a_change_is_dated_by_the_whole_series_and_not_by_where_a_run_starts():
    v = np.array([52, 50, 53, 51, 52, 54, 50, 51, 53, 47, 52, 51, 45, 46, 44, 49, 45, 46, 44, 45, 46.])
    assert changed_at(v, np.full(len(v), v.mean()), None) == 12


def test_a_stock_that_drifts_has_limits_too_narrow_and_a_change_of_level_does_not(chart):
    drift = 100 + np.cumsum(np.random.default_rng(3).normal(0, 2, 36)).round(1)
    assert any("much like the one before it" in n for n in chart(drift).notices())
    assert not any("much like" in n for n in chart([50, 53, 49, 51, 52, 48, 50, 51, 49, 52, 50, 48, 60, 62, 59, 61, 60, 63, 61, 59, 62, 60]).notices())


def test_a_month_out_of_the_ordinary_after_a_change_is_still_said(chart):
    late = [12, 10, 13, 11, 12, 13, 14, 12, 14, 11, 11, 13, 18, 17, 18, 16, 16, 15, 17, 14, 28, 15]
    assert "The change seems to have come at about Jan-24: the average was 12.1% until then and 17.3% since. Even so, Sep-24 (28.0%) stands out." in told(chart(late, base=("Calls_taken", [100 + i % 2 for i in range(22)])))


def test_the_nile_fell_when_everybody_says_it_did(study):
    """Cobb (1978) and others since: a drop of about 250 after 1898."""
    from statsmodels.datasets import nile

    out = study(nile.load_pandas().data).run("control_chart", series=["volume"], time=["year"])
    assert "The change seems to have come at about 1899: the average was 1,097.8 until then and 850.0 since. Even so, 1913 (456) stands out." in told(out)


def test_what_climbs_the_whole_way_is_no_change_with_a_date(chart):
    out = chart([round(20 * 1.06 ** i, 1) for i in range(24)])
    assert told(out).startswith("Falls goes up over the whole time, from 20.00 in Jan-23 to 76.40 in Dec-24.")
    assert out.charts()[0]["headline"] == "Falls goes up over the whole time" and not out.notices()


def test_a_rare_thing_is_told_for_every_ten_thousand_and_none_of_it_is_not_near_a_limit(chart):
    out = chart([0, 1, 0, 0, 2, 1, 0, 3, 1, 0, 0, 1, 2, 0, 1, 0, 1, 1, 0, 2], base=("Items_dispensed", [9000 + 50 * i for i in range(20)]))
    assert out.tables()[0]["title"] == "Shares: Falls per 100,000 Items_dispensed"
    assert "Nothing stands out" in told(out)


def test_a_series_of_sales_by_month(study):
    """The limits lie 3 over 1.128 of the average step from one month to the next either side of the average."""
    out = study(data("series")).run("control_chart", {}, series=["sales"], time=["month"])
    sales = data("series")["sales"]
    row, = out.table("Individual figures")["rows"]
    reach = 3 * sales.diff().abs().mean() / 1.128
    assert row["n"] == 144 and row["mid"] == pytest.approx(sales.mean())
    assert row["lo"] == pytest.approx(sales.mean() - reach, abs=1e-3) and row["hi"] == pytest.approx(sales.mean() + reach, abs=1e-3)
