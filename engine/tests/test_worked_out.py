"""What the owner of a file would work out first: money in less money out, colonies per ml, and counts that end in "4+"."""
import numpy as np
import pandas as pd
import pytest

from tally_engine import chooser, quality, transforms, worked_out

RNG = np.random.default_rng(66)


def ids(files, meta):
    return {f["id"]: f for f in quality.check(meta, files.read_frame(meta))["findings"]}


def fixed(files, meta, finding):
    out = transforms.apply(files, meta["id"], finding["fix"]["op"], finding["fix"]["args"])
    meta = files.read_meta(meta["id"])
    return meta, files.read_frame(meta), out["say"]


def statement(files):
    rows, day = [], pd.Timestamp("2026-06-01")
    for i in range(60):
        rows.append((day + pd.Timedelta(days=3 * i), "BACS SALARY", np.nan, 2150.0) if i % 10 == 9 else (day + pd.Timedelta(days=3 * i), "REFUND", np.nan, 5.0 + i) if i % 4 == 0 else (day + pd.Timedelta(days=3 * i), f"SHOP {i % 5}", 10.0 + i / 7, np.nan))
    return files.adopt("bank", pd.DataFrame(rows, columns=["Date", "Description", "Paid out", "Paid in"]), {}, {"kind": "upload"})


def test_money_in_and_out_is_one_amount(files):
    meta = statement(files)
    found = ids(files, meta)
    assert found["in_and_out"]["level"] == "note" and "mostly_missing" not in found
    assert "one_far_value" not in found                 # the salary is always BACS SALARY, and no code for a gap
    was = files.read_frame(meta)
    meta, df, _ = fixed(files, meta, found["in_and_out"])
    assert df["In_less_out"].tolist() == was["Paid_in"].fillna(0).sub(was["Paid_out"].fillna(0)).tolist()
    assert "in_and_out" not in ids(files, meta) and "mostly_missing" not in ids(files, meta)


def test_a_sensor_that_says_fault_is_still_asked_about(files):
    x = [*RNG.normal(20, 1, 80).round(1), *[-127.0] * 6]
    beside = [*["ok", "warm"] * 40, *["sensor fault"] * 6]
    meta = files.adopt("s", pd.DataFrame({"temp": x, "state": beside}), {}, {"kind": "upload"})
    assert "one_far_value" in ids(files, meta)


def test_income_and_spending_in_the_same_row_are_two_amounts(files):
    meta = files.adopt("b", pd.DataFrame({"Income": np.arange(100.0, 130), "Expenditure": np.arange(90.0, 120)}), {}, {"kind": "upload"})
    assert "in_and_out" not in ids(files, meta)


@pytest.mark.parametrize("answers, times", [
    (["10^-3", "10^-4"], [1e3, 1e4]), (["10-3", "10⁻⁴", "neat"], [1e3, 1e4, 1]), (["1:1000", "1/10,000", "1 in 10"], [1e3, 1e4, 10]),
    ([0.001, 0.0001], [1e3, 1e4]), ([-3.0, -4.0], [1e3, 1e4]), ([10.0, 100.0, 1.0], [10, 100, 1]), (["1x10^-5", "1e-6"], [1e5, 1e6])])
def test_a_dilution_is_read_however_it_was_written(answers, times):
    assert list(worked_out.times_diluted(answers).values()) == times


@pytest.mark.parametrize("answers", [[1.0, 2.0, 3.0], ["low", "high"], ["10^-3", "strong"], []])
def test_a_dilution_that_could_be_two_things_is_left(answers):
    assert worked_out.times_diluted(answers) is None


def plates(files, volume=True):
    rows = [(f"Milk {s}", "Raw" if s % 2 else "Pasteurised", f"10^-{d}", 0.1, "TNTC" if n > 300 else str(n)) for s in range(1, 9) for d, n in ((2, 4000), (3, 180 + s), (4, 18), (5, 1))]
    df = pd.DataFrame(rows, columns=["Sample", "Type", "Dilution", "Volume plated (ml)", "Colonies"])
    return files.adopt("milk", df if volume else df.drop(columns="Volume plated (ml)"), {}, {"kind": "upload"})


def test_colonies_are_multiplied_up_by_their_dilution(files):
    meta = plates(files)
    found = ids(files, meta)
    assert found["diluted_counts"]["fix"]["args"] == {"count": "Colonies", "dilution": "Dilution", "volume": "Volume_plated_ml"}
    assert "past_limits" not in found                   # too many to count is no 183 colonies
    one = next(c for c in chooser.cautions(files, meta, "groups", {"outcome": ["Colonies"], "groups": ["Type"]}) if c["kind"] == "diluted_counts")
    assert one["fills"] == {"outcome": ["CFU_per_ml"]}
    meta, df, say = fixed(files, meta, found["diluted_counts"])
    assert df["CFU_per_ml"].dropna().tolist() == [(180 + s) * 1000 / 0.1 for s in range(1, 9)]
    assert "24 plates with fewer than 30 colonies or more than 300 have no value" in say
    assert "diluted_counts" not in ids(files, meta)
    assert not [c for c in chooser.cautions(files, meta, "groups", {"outcome": ["CFU_per_ml"], "groups": ["Type"]}) if c["kind"] == "diluted_counts"]


def test_with_no_volume_the_label_does_not_claim_a_ml(files):
    meta = plates(files, volume=False)
    meta, df, say = fixed(files, meta, ids(files, meta)["diluted_counts"])
    assert df["CFU_per_ml"].max() == 188_000 and "No variable gives the volume" in say
    assert "per ml" not in next(v["label"] for v in meta["variables"] if v["name"] == "CFU_per_ml")


@pytest.mark.parametrize("last, top", [("4+", 4), ("4 or more", 4), ("More than 3", 4), (">3", 4)])
def test_the_highest_answer_is_kept_as_a_number(files, last, top):
    x = [*["1"] * 30, *["2"] * 40, *["3"] * 12, *[last] * 5]
    meta = files.adopt("s", pd.DataFrame({"children": x}), {}, {"kind": "upload"})
    found = ids(files, meta)
    assert "numbers_as_text" not in found
    meta, df, _ = fixed(files, meta, found["or_more"])
    v = meta["variables"][0]
    assert df["children"].tolist() == [*[1] * 30, *[2] * 40, *[3] * 12, *[top] * 5] and v["values"] == {str(top): last} and v["measure"] == "ordinal"
    assert "unlabelled_values" not in ids(files, meta)


@pytest.mark.parametrize("answers", [["1", "2", "3", "3+"], ["10", "20", "30", "40+"], ["1", "2", "5+", "9+"], ["1", "2", "3+", "blue"], ["1", "2", "<3"]])
def test_what_is_no_count_with_an_open_end(answers):
    assert quality.or_more(answers) is None
