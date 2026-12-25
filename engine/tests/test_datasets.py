# SPDX-License-Identifier: Apache-2.0
"""What a file's variables are told to be as it opens."""

import numpy as np
import pandas as pd
import pytest

from tally_engine import datasets


@pytest.mark.parametrize("values, places", [
    ([5000.25, 12.5], 2),                           # was shown as 5000.2, as a fraction of a large number seems small
    ([31038478.83, 29795082.07], 2),
    ([51.507351, -0.127758], 6),                    # a map reference
    ([0.1 + 0.2, 0.5], 1),
    (np.array([3.3, 2.45], dtype="float32"), 2),    # as Stata keeps them
    ([1 / 3, 2.0], 3),
    ([0.0023104587, 0.0019745231], 5),
    ([1.0, 2.0], 0),
])
def test_numbers_are_shown_with_the_places_they_were_written_with(values, places):
    assert datasets.guess_decimals(pd.Series(values).astype("float64")) == places


@pytest.mark.parametrize("first, label", [
    ([1, 2, 3, 4], "Row number"), ([0, 1, 2, 3], "Row number"), ([1, 2, 4, 5], "Column 1 (no heading)"),
    (["Mazda RX4", "Datsun 710", "Fiat 128", "Volvo 142E"], "Row name"), (["North", "South", "North", "South"], "Column 1 (no heading)"),
])
def test_a_first_column_that_counts_or_names_the_rows_says_so(files, tmp_path, first, label):
    """As R's write.csv and pandas' to_csv leave it, with no heading."""
    path = tmp_path / "from_r.csv"
    pd.DataFrame({"mpg": [21.0, 22.8, 32.4, 21.4]}, index=first).to_csv(path)
    df, known, _ = datasets.read_upload(str(path), path.name)
    by_name, variables = datasets.adopt_frame(df.copy(), known)
    assert (variables[0]["name"], variables[0]["label"]) == ("column_1", label)
    assert files.adopt("from_r", df, known, {"kind": "upload"})["variables"][0]["label"] == label


def test_a_sort_code_is_no_date_and_loses_the_mark_excel_puts_before_it(tmp_path):
    p = tmp_path / "bank.csv"
    p.write_text("Date,Sort Code,Said\n01/02/2025,'30-12-45,'tis\n13/02/2025,'20-11-10,'twas\n")
    df, known, details = datasets.read_upload(str(p), "bank.csv")
    assert df["Sort Code"].tolist() == ["30-12-45", "20-11-10"] and df["Said"].tolist() == ["'tis", "'twas"]
    assert details["notes"] == ["The apostrophe in front of every value of “Sort Code”, which Excel uses to say that a cell holds text, was taken off."]
    out = datasets.maybe_dates(df)
    assert out["Sort Code"].tolist() == ["30-12-45", "20-11-10"] and str(out["Date"].dtype).startswith("datetime")


def test_a_tick_box_is_read_in_the_words_it_was_typed_in(files, tmp_path):
    """TRUE and FALSE, from a sheet's tick boxes, with a gap or without."""
    for held in ("TRUE\nFALSE\nTRUE\n", "TRUE\nFALSE\n\"\"\n"):
        (tmp_path / "t.csv").write_text("done,n\n" + "\n".join(f"{x},{i}" for i, x in enumerate(held.split("\n")[:3])))
        df, known, details = datasets.read_upload(str(tmp_path / "t.csv"), "t.csv")
        v = files.adopt("t", df, known, {"kind": "upload", **details})["variables"][0]
        assert v["type"] == "number" and v["values"] == {"1": "True", "0": "False"} and v["measure"] == "nominal"
    pd.DataFrame({"done": [True, False, None] * 3, "n": range(9), "both": [1, 0, None] * 3}).to_excel(tmp_path / "t.xlsx", index=False)
    df, known, details = datasets.read_upload(str(tmp_path / "t.xlsx"), "t.xlsx")
    v, _, both = files.adopt("t", df, known, {"kind": "upload", **details})["variables"]
    assert v["values"] == {"1": "True", "0": "False"} and v["stats"]["valid"] == 6 and not both["values"]


@pytest.mark.parametrize("said, values, measure", [
    ("Before", [12, 9, 14, 8, 11, 10, 7], "scale"),
    ("GD", [16, 9, 2, -3, -24], "scale"),
    ("Year", [2019, 2020, 2021, 2022, 2023], "ordinal"),
    ("Week", list(range(4, 14)), "ordinal"),
    ("Rating", [1, 2, 3, 4, 5], "ordinal"),
    ("Region code", [11, 25, 37, 42, 58], "ordinal"),
])
def test_a_few_amounts_all_different_are_numbers(said, values, measure):
    from tally_engine.datasets import guess_measure

    got = guess_measure(pd.Series(values), "number", 0, said=said)
    assert (got == "scale") == (measure == "scale")
