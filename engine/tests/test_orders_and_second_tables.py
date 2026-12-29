"""An order with a row for each thing in it, and a second table lower down in a file."""
import numpy as np
import pandas as pd
import pytest

from tally_engine import chooser, quality, transforms
from tally_engine.datasets import build_variables, read_upload
from tally_engine.procedures import run

RNG = np.random.default_rng(71)


def orders(files, together=True):
    rows = []
    for i in range(60):
        for j in range(1 + i % 3):
            rows.append({"Name": f"#{1000 + i}", "Status": ("paid" if i % 9 else "refunded") if not j else None, "Created at": pd.Timestamp("2026-04-01") + pd.Timedelta(hours=7 * i) if not j else pd.NaT, "Total": 20.5 + i if not j else np.nan,
                         "Code": "WELCOME10" if not j and i == 6 else None, "Item": "Mug" if j else "Tee", "Quantity": 1})
    f = pd.DataFrame(rows)
    return files.adopt("orders", f if together else f.sample(frac=1, random_state=3), {}, {"kind": "upload"})


def test_what_is_on_the_first_row_of_an_order_is_given_to_the_rest(files):
    meta = orders(files)
    found = {f["id"]: f for f in quality.check(meta, files.read_frame(meta))["findings"]}
    assert "duplicate_cases" not in found                           # two mugs in one order are two mugs
    one = found["named_once"]
    assert one["fix"]["args"] == {"vars": ["Status", "Created_at", "Code"], "by": "Name"} and "Total is left on the first row" in one["detail"]
    transforms.apply(files, meta["id"], one["fix"]["op"], one["fix"]["args"])
    d = files.read_frame(files.read_meta(meta["id"]))
    assert d["Status"].notna().all() and d["Total"].isna().sum() == 60 and d.groupby("Name")["Created_at"].nunique().eq(1).all()
    assert set(d.loc[d["Code"].notna(), "Name"]) == {"#1006"}                # one order's code is not the next one's
    assert not [f for f in quality.check(files.read_meta(meta["id"]), d)["findings"] if f["id"] == "named_once"]


def test_blanks_that_go_by_nothing_are_left(files):
    meta = orders(files, together=False)
    assert not [f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "named_once"]


@pytest.mark.parametrize("days, second", [(20, True), (1, False)])
def test_a_table_of_days_under_a_table_of_pages(tmp_path, days, second):
    p = tmp_path / "web.csv"
    p.write_text("# Pages\n\nPage,Page Views,Unique Views,Entrances\n" + "".join(f"/p{i},\"1,{200 + i}\",{900 + i},{i}\n" for i in range(12)) + "\n\nDay Index,Page Views\n" + "".join(f"{1 + i:02d}/03/2026,\"1,{100 + i}\"\n" for i in range(days)))
    df, _, about = read_upload(str(p), "web.csv")
    assert any("A second table starts in row" in n and "Day Index" in n for n in about["notes"]) == second
    assert len(df) == 12 or not second


def test_three_mugs_are_not_out_of_what_the_order_came_to(files):
    meta = orders(files)
    assert not chooser.set_against(files, meta, "groups", {"outcome": ["Quantity"], "groups": ["Item"]})
    whole = files.adopt("calls", pd.DataFrame({"Falls": RNG.integers(0, 9, 40), "Total": RNG.integers(60, 200, 40), "Ward": list("ABCD") * 10}), {}, {"kind": "upload"})
    assert chooser.set_against(files, whole, "groups", {"outcome": ["Falls"], "groups": ["Ward"]})["base"] == ["Total"]


def reviews(files, minutes):
    at = pd.Timestamp("2025-06-01 08:10") + pd.to_timedelta(np.sort(minutes), unit="min")
    return files.adopt("reviews", pd.DataFrame({"Created": at, "Rating": RNG.choice([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12], len(at)) / 2}), {}, {"kind": "upload"})


def test_reviews_come_when_they_come(files):
    said = lambda m: [c for c in chooser.cautions(files, m, "series", {"series": ["Rating"], "time": ["Created"]}) if c["kind"] == "several_a_period"]
    one = said(reviews(files, RNG.choice(500_000, 180, replace=False)))[0]
    assert one["fix"]["every"] == "month" and one["fix"]["measures"][0]["fn"] == "mean"
    assert not said(reviews(files, 1440 * np.arange(180) + RNG.integers(0, 50, 180)))           # one each morning is a series as it is


@pytest.mark.parametrize("word, measure", [("Gross", "scale"), ("Net", "scale"), ("Net promoter group", "ordinal")])
def test_money_by_its_short_name(files, word, measure):
    meta = files.adopt("pay", pd.DataFrame({word: RNG.choice([5, 10, 20, 25, 50, 100], 90)}), {}, {"kind": "upload"})
    assert meta["variables"][0]["measure"] == measure


@pytest.mark.parametrize("trials, measure", [(list(range(1, 31)) * 8, "scale"), (list(range(1, 7)) * 8, "ordinal"), (np.repeat(range(1, 13), 20), "nominal")])
def test_the_trials_of_an_experiment_are_in_turn_and_the_trials_pooled_are_not(files, trials, measure):
    assert files.adopt("t", pd.DataFrame({"Trial": trials}), {}, {"kind": "upload"})["variables"][0]["measure"] == measure


@pytest.mark.parametrize("heading, low, high", [("Rating (stars)", 1, 5), ("Score out of 10", 0, 10), ("Mood (1 to 7)", 1, 7), ("Takings", 0, None)])
def test_a_forecast_of_a_rating_stays_on_its_scale(files, heading, low, high):
    y = RNG.choice([low or 1, (high or 9) - 1, high or 9], 60, p=[.3, .3, .4]).astype(float) - RNG.random(60) * (0 if high else .5)
    meta = files.adopt("r", pd.DataFrame({"Day": pd.date_range("2026-01-01", periods=60), heading: y}), {}, {"kind": "upload"})
    out = run("smoothing", {"slots": {"series": [meta["variables"][1]["name"]], "time": ["Day"]}}, files, meta)
    t = next(b for b in out["blocks"] if b["type"] == "table" and "orecast" in b["title"])
    ends = [r[k] for r in t["rows"] for k in ("lo", "hi")]
    assert min(ends) >= low and (max(ends) <= high if high else max(ends) > 9)


@pytest.mark.parametrize("written, places", [(["46.00", "8.50", "", "112.00", "17.90"], 2), (["46.00", "8.5", "", "112.0", "17.90"], 1),
                                             (["46", "8", "", "112", "17"], 0), (["46.00", "8.55", "", "112.00", "17.90"], 2),
                                             (['"£1,146.00"', "£8.50", "", "£112.00", "£17.90"], 2), (["£46", "£8.5", "", "£112", "£17.9"], 1)])
def test_a_price_keeps_its_pence(tmp_path, written, places):
    (tmp_path / "p.csv").write_text("Item,Price\n" + "".join(f"mug {k},{x}\n" for k, x in zip("abcde", written)))
    df, known, _ = read_upload(str(tmp_path / "p.csv"), "p.csv")
    assert df["Price"].sum() == pytest.approx(sum(float(x.strip('"£').replace(',', '') or 0) for x in written))
    assert build_variables(df, known)[1]["decimals"] == places


def till(n=300, count=True):
    """A row for each thing sold, with the order's number and time on each."""
    rng, rows = np.random.default_rng(2), []
    for order in range(n):
        for _ in range(int(rng.integers(1, 4))):
            item = int(rng.integers(5))
            rows.append({"Order No.": f"#{1000 + order}", "Time": f"{8 + order % 9:02d}:{order % 60:02d}", "Item": ["Tea", "Latte", "Cake", "Soup", "Mug"][item], **({"Qty": 1} if count else {}), "Price": [2.4, 3.5, 3.8, 5.9, 9.5][item]})
    return pd.DataFrame(rows)


@pytest.mark.parametrize("count", [True, False])
def test_two_of_one_thing_in_an_order_are_no_mistake(files, count):
    d = till(count=count)
    assert d.duplicated().sum() > 20
    meta = files.adopt("till", d, {}, {"kind": "upload"})
    found = [f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "duplicate_cases"]
    if count:
        assert "two of the same thing in one order" in found[0]["detail"] and not found[0].get("fix")
    else:
        assert not found


def test_an_export_with_its_orders_twice_over_is_still_told_of(files):
    d = till().drop_duplicates()
    meta = files.adopt("till", pd.concat([d, d.iloc[:60]], ignore_index=True), {}, {"kind": "upload"})
    found = next(f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "duplicate_cases")
    assert found["cases"] == 60 and "may have been entered or exported twice" in found["detail"]
