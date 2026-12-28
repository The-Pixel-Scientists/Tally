"""An order with a row for each thing in it, and a second table lower down in a file."""
import numpy as np
import pandas as pd
import pytest

from tally_engine import quality, transforms
from tally_engine.datasets import read_upload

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
