# SPDX-License-Identifier: Apache-2.0
"""Data files R saved (rfiles.py), made by reference/make_r_files.R."""

import gzip
import struct
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from tally_engine import rfiles
from tally_engine.datasets import Problem, read_upload

HERE = Path(__file__).parent / "data"


@pytest.fixture(scope="module")
def answers():
    df, known, details = read_upload(str(HERE / "answers.rds"), "answers.rds")
    return df, known, details


def test_each_kind_of_column_arrives_as_it_was(answers):
    df, known, details = answers
    assert details["format"] == "R" and "table" not in details and len(df) == 12
    assert df["age"].isna().tolist() == [True] + [False] * 11 and known["age"]["label"] == "Age in years"
    assert df["income"].iloc[0] == 18000.5 and np.isnan(df["income"].iloc[-1])
    assert df["town"].tolist()[:4] == ["Ålesund", "Leeds", None, "York"]
    assert df["born"].iloc[0] == pd.Timestamp("1999-12-31") and df["at"].iloc[0] == pd.Timestamp("2026-07-01 10:30")      # as the clock in London said
    assert df["began"].iloc[1] == pd.Timestamp("2025-03-04 05:06:09")
    assert df["took"].iloc[:2].tolist() == [0.5, 1.0] and known["took"]["label"] == "In mins"
    assert str(df["long"].iloc[0]) == "9007199254740994", "an ID too long for a number keeps its last figure"
    assert df["seen"].tolist()[:4] == ["TV", "TV; Web", "TV; Web; Poster", None]
    assert df["at_place.x"].iloc[0] == 0.25 and df["at_place.y"].iloc[0] == 3.25


def test_answers_keep_their_order_and_their_words(answers):
    df, known, _ = answers
    assert df["sex"].tolist()[:2] == [1, 2] and np.isnan(df["sex"].iloc[2])
    assert known["sex"] == {"measure": "nominal", "values": {"1": "Woman", "2": "Man"}}
    assert known["agree"] == {"measure": "ordinal", "values": {"1": "Disagree", "2": "Neither", "3": "Agree"}} and df["agree"].iloc[0] == 2
    assert df["voted"].tolist()[:2] == [1, 0] and known["voted"]["values"] == {"0": "FALSE", "1": "TRUE"}
    assert known["trust"] == {"label": "Trust", "values": {"1": "Low", "3": "High", "9": "Refused"}, "missing": [9.0]}
    assert known["score"]["missing_range"] == [97.0, None]


def test_what_is_not_one_value_a_case_is_left_out_and_said(answers):
    df, _, details = answers
    assert "shape" not in df and details["notes"] == ["shape was left out: it holds something other than one value for each case, such as shapes on a map."]


def test_a_saved_workspace_offers_its_data_frames():
    path = str(HERE / "workspace.RData")
    with pytest.raises(Problem) as asked:
        read_upload(path, "workspace.RData")
    offer = asked.value.extra["choose_table"]
    assert asked.value.status == 409 and offer["kind"] == "frame"
    assert [(t["name"], t["rows"]) for t in offer["tables"]] == [("towns", 3), ("model$model", 3), ("counts", 5), ("survey$variables", 2)]
    df, known, details = read_upload(path, "workspace.RData", table="towns")
    assert df["row_name"].tolist() == ["Leeds", "York", "Hull"] and known["row_name"]["label"] == "Row name in R" and details["table"] == "towns"
    df, _, _ = read_upload(path, "workspace.RData", table="counts")
    assert df["n"].tolist() == [1, 2, 3, 4, 5] and df["as_words"].tolist() == ["1", "2", "3", "4", "5"]


def written(tmp_path, body: bytes) -> str:
    path = tmp_path / "x.rds"
    path.write_bytes(body)
    return str(path)


def test_what_cannot_be_read_says_what_to_do(tmp_path):
    whole = (HERE / "answers.rds").read_bytes()
    plain = gzip.decompress(whole)
    head = b"X\n" + struct.pack(">iii", 2, 0x040000, 0x020300)
    for body, words in [(b"a,b\n1,2\n", "not a data file R saved"), (whole[:600], "stops part of the way"), (b"A\n2\n", "saved as text"),
                        (head + struct.pack(">iiii", 13, 2, 1, 2), "holds numbers and no data frame"), (b"\x28\xb5\x2f\xfd" + bytes(20), "zstd"),
                        (head + struct.pack(">i", 19) + struct.pack(">i", 2 ** 30), "damaged"), (head + struct.pack(">ii", 19, 1) * 5000, "nested too deeply")]:
        with pytest.raises(Problem, match=words):
            read_upload(written(tmp_path, body), "x.rds")
    # Cut anywhere, or with a byte changed, it is refused in words or read, and never anything else.
    for at in range(20, len(plain), 97):
        for body in (plain[:at], plain[:at] + bytes([plain[at] ^ 0xFF]) + plain[at + 1:]):
            try:
                read_upload(written(tmp_path, body), "x.rds")
            except Problem as e:
                assert "could not be read as" not in str(e), (at, str(e))


def test_a_file_that_unpacks_past_the_limit_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(rfiles.memory, "upload_limit", lambda: 100_000)
    with pytest.raises(Problem, match="larger than Tally can open"):
        read_upload(written(tmp_path, gzip.compress(b"X\n" + bytes(200_000))), "x.rds")
