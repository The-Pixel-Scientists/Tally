"""The counts people are shown leave out what a variable sets as missing (#393)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from test_engine import ME, client, upload  # noqa: F401 (client is a fixture)

from tally_engine import datasets


def said(client, file_id: str, name: str) -> dict:  # noqa: F811
    v = next(v for v in client.get(f"/files/{file_id}", headers=ME).json()["file"]["variables"] if v["name"] == name)
    return v["stats"].get("said", {k: x for k, x in v["stats"].items() if k in ("valid", "distinct", "min", "max")})


def change(client, file_id: str, **o) -> dict:  # noqa: F811
    got = client.post(f"/files/{file_id}/transform", json=o, headers=ME)
    assert got.status_code == 200, got.text
    return got.json()


@pytest.fixture()
def answers() -> pd.DataFrame:
    return pd.DataFrame({"score": [1, 5, 10, 99, 120, np.nan, 3, 98], "hours": [-9.0, 0, 7.5, 18, 2, 3, np.nan, 4], "why": ["cost", "n/a", "time", None, "cost", "n/a", "far", "far"], "id": range(8)})


def test_a_range_set_as_missing_is_left_out_of_every_count(client, answers):  # noqa: F811
    f = upload(client, answers)
    assert said(client, f["id"], "score") == {"valid": 7, "distinct": 7, "min": 1, "max": 120}
    change(client, f["id"], op="variable", name="score", missing_range=[98, None])
    assert said(client, f["id"], "score") == {"valid": 4, "distinct": 4, "min": 1, "max": 10}
    change(client, f["id"], op="variable", name="hours", missing_range=[None, 0], missing=[18])
    assert said(client, f["id"], "hours") == {"valid": 4, "distinct": 4, "min": 2, "max": 7.5}
    change(client, f["id"], op="variable", name="why", missing=["n/a"])
    assert said(client, f["id"], "why") == {"valid": 5, "distinct": 3}
    # what an analysis uses agrees
    result = client.post(f"/files/{f['id']}/run", json={"procedure": "descriptives", "spec": {"slots": {"vars": ["score"]}}}, headers=ME).json()["result"]
    row = next(b for b in result["blocks"] if b["type"] == "table")["rows"][0]
    assert 4 in row.values()


def test_the_counts_follow_the_data_the_codes_and_undo(client, answers):  # noqa: F811
    f = upload(client, answers)
    change(client, f["id"], op="syntax", text="MISSING VALUES score (98 THRU HI).")
    assert said(client, f["id"], "score")["valid"] == 4
    change(client, f["id"], op="recode", vars=["score"], rules=[{"from": 5, "to": 99}])
    assert said(client, f["id"], "score") == {"valid": 3, "distinct": 3, "min": 1, "max": 10}
    change(client, f["id"], op="variable", name="score", rename="rating")
    assert said(client, f["id"], "rating")["valid"] == 3
    change(client, f["id"], op="variable", name="rating", label="How was it?", missing_range=None)
    assert said(client, f["id"], "rating")["valid"] == 7, "with no codes there is nothing to leave out"
    back = client.post(f"/files/{f['id']}/undo", headers=ME).json()
    assert back["say"].startswith("Undone: ") and said(client, f["id"], "rating")["valid"] == 3


def test_a_file_described_before_these_were_counted_is_counted_when_opened(files):
    df = pd.DataFrame({"a": [1.0, 2, 99, 99], "b": [1.0, 2, 3, 4]})
    meta = files.create("old", df, {"a": {"missing": [99]}}, {"kind": "made"})
    assert meta["variables"][0]["stats"]["said"] == {"valid": 2, "distinct": 2, "min": 1, "max": 2} and "said" not in meta["variables"][1]["stats"]
    del meta["variables"][0]["stats"]["said"]
    files.write_meta({**meta, "opened_at": "2026-01-01T00:00:00Z"})
    assert files.opened(files.read_meta(meta["id"]))["variables"][0]["stats"]["said"]["valid"] == 2
    assert not files.count_said(files.read_meta(meta["id"])), "and only once"
    assert datasets.column_stats(df["a"], "number")["valid"] == 4
