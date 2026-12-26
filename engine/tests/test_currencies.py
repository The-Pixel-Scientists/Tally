"""Money typed in more than one currency, in pence, and with a minus before its sign."""
import pandas as pd
import pytest

from tally_engine import amounts, chooser, quality, transforms


def gifts():
    return pd.DataFrame({"Gift": ["£10.00", "€20.00", "£5.50", "-€4", "£1,000.00", "25"] * 5, "Way": ["Card", "Cash"] * 15})


def test_two_currencies_are_kept_apart_when_read_as_numbers(study):
    s = study(gifts())
    found = next(f for f in quality.check(s.meta, gifts())["findings"] if f["id"] == "numbers_as_text")
    assert found["vars"][0]["note"].startswith("in £ and €")
    (caution,) = chooser.cautions(s.files, s.meta, "describe", {"vars": ["Gift"]})
    assert "one currency at a time" in caution["text"]
    said = transforms.apply(s.files, s.meta["id"], "as_numbers", {"vars": ["Gift"]})["say"]
    out = s.files.read_frame(s.files.read_meta(s.meta["id"]))
    assert out["Gift"].tolist()[:6] == [10, 20, 5.5, -4, 1000, 25] and out["Gift_currency"].fillna("").tolist()[:6] == ["£", "€", "£", "€", "£", ""]
    assert "Nothing was exchanged" in said and [v["name"] for v in s.files.read_meta(s.meta["id"])["variables"]] == ["Gift", "Way", "Gift_currency"]


def test_an_average_is_of_one_currency(study):
    s = study(gifts())
    transforms.apply(s.files, s.meta["id"], "as_numbers", {"vars": ["Gift"]})
    meta = s.files.read_meta(s.meta["id"])
    (caution,) = chooser.cautions(s.files, meta, "groups", {"outcome": ["Gift"], "groups": ["Way"]})
    assert caution["kind"] == "two_currencies" and "£ for 15 and € for 10" in caution["text"] and caution["fix_label"] == "Keep only those in £"
    meta = transforms.apply(s.files, meta["id"], "select", {"expr": caution["fix"]["expr"]})["meta"]
    assert meta.get("filter")
    assert not [c for c in chooser.cautions(s.files, meta, "groups", {"outcome": ["Gift"], "groups": ["Way"]}) if c["kind"] == "two_currencies"]
    assert not [c for c in chooser.cautions(s.files, s.files.read_meta(s.meta["id"]) | {"filter": None}, "groups", {"outcome": ["Gift"], "groups": ["Gift_currency"]}) if c["kind"] == "two_currencies"]


def test_one_currency_makes_no_second_variable(study):
    s = study(pd.DataFrame({"Fee": ["£10.00", "£5", "n/k", "-£7"] * 5}))
    transforms.apply(s.files, s.meta["id"], "as_numbers", {"vars": ["Fee"]})
    out = s.files.read_frame(s.files.read_meta(s.meta["id"]))
    assert list(out.columns) == ["Fee"] and out["Fee"].dropna().tolist()[:3] == [10, 5, -7]


@pytest.mark.parametrize("said,label,unit,first", [
    (["22p", "81p", "7p", "105p"], "Cost", "pence", 22), (["80p", "£1.20", "£3", "65p"], "Snack", "£", 0.8),
    (["5y 8m", "7y 9m", "1y 0m"], "Tenancy length", "months", 68), (["1h 5m", "2h 9m", "50m"], "Taken", "minutes", 65)])
def test_pence_and_years_and_months(said, label, unit, first):
    table, inn = amounts.read(said, label)
    assert inn == unit and table[said[0]] == pytest.approx(first)


def test_what_is_no_money_in_pence_is_left():
    assert amounts.read(["120p", "300p", "80p", "90p"], "Pages") is None
    assert not amounts.currencies(["£5", "£6", "7"])


@pytest.mark.parametrize("said,is_", [("-£5.00", -5), ("(£5.00)", -5), ("£-5", -5), ("$1,200.50", 1200.5), ("££5", None)])
def test_a_minus_may_come_before_the_sign(said, is_):
    assert quality._as_number(said) == is_
