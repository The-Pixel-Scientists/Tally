"""A till's refunds are not codes for no answer, and no growth on a plate is nought."""
import numpy as np
import pandas as pd
import pytest

from tally_engine import quality


def found(files, frame, what):
    meta = files.adopt("f", frame.copy(), {}, {"kind": "upload"}, dates=True)
    return next((f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == what), None)


def till(total):
    qty = np.array([1, 2, 1, 3, 1, -1, 2, 1, -3, 1] * 6)
    return pd.DataFrame({"Qty": qty, "Total": total(qty)})


def test_goods_brought_back_are_not_no_answer(files):
    assert found(files, till(lambda q: (q * 3.4).round(2)), "no_answer_codes") is None


@pytest.mark.parametrize("beside", [lambda q: np.abs(q) * 3.4, lambda q: np.where(q < 0, -1, q * 3)])
def test_the_same_beside_no_loss_or_a_code_still_is(files, beside):
    assert "Qty" in {v["name"] for v in found(files, till(beside), "no_answer_codes")["vars"]}


def test_no_growth_is_nought_beside_too_many_to_count(files):
    plate = [*map(str, range(20, 60)), "TNTC", "TNTC", "NG", "ng", "No growth"]
    note = found(files, pd.DataFrame({"Plate 1 (CFU)": plate}), "past_limits")["vars"][0]["note"]
    assert "“TNTC” read as 59" in note and "read as 0" in note and "missing" not in note


def test_ng_elsewhere_is_no_figure(files):
    seen = found(files, pd.DataFrame({"Score": [*map(str, range(20, 60)), "NG", "NG"]}), "numbers_as_text")
    assert "read as 0" not in str(seen)
