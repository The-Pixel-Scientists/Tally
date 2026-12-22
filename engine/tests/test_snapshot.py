"""Fairfold's warehouse snapshot (tally_engine/snapshot.py). The file in
data/ was written by Fairfold's own snapshot code from made-up rows, and the
figures here are PostgreSQL 16's for the same file, loaded and queried as
Fairfold's guide says."""

from __future__ import annotations

import math
import re

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from conftest import DATA
from tally_engine import snapshot
from tally_engine.app import create_app
from tally_engine.readers import ReadError

SNAPSHOT = DATA / "northfield-warehouse-snapshot.sql"


@pytest.fixture()
def client(store):
    return TestClient(create_app(store))


def table(name, history=False):
    return snapshot.read_table(str(SNAPSHOT), name, history)


def total(df, by, what="amount"):
    return {k: (int(n), round(float(s), 2)) for k, n, s in df.groupby(by)[what].agg(["size", "sum"]).itertuples()}


def test_the_tables_are_offered_with_plain_names_and_counts():
    offer = snapshot.look(str(SNAPSHOT)).offer()
    assert offer["created"] == "2026-12-01T10:30:00.000Z" and offer["model_version"] == 10
    assert len(offer["tables"]) == 38
    first = offer["tables"][0]
    assert (first["name"], first["label"], first["rows"], first["current"], first["history"]) == ("fct_commitment", "Awards", 42, 38, True)
    assert all(t["about"] and t["group"] != snapshot.OTHER for t in offer["tables"])
    dates = next(t for t in offer["tables"] if t["name"] == "dim_date")
    assert dates["history"] is False and dates["rows"] == dates["current"] == 183


def test_awards_as_they_stand_match_postgresql():
    df, known, details = table("fct_commitment")
    assert len(df) == 38 and round(df["amount"].sum(), 2) == 704679.50
    assert (df["committed_on"].min(), df["committed_on"].max()) == (pd.Timestamp("2025-12-05"), pd.Timestamp("2026-06-05"))
    assert total(df, "programme_title") == {"Community spaces": (16, 317823.50), "Small grants": (13, 246348.50), "Youth work": (9, 140507.50)}
    # The round comes through the award's application, which the award itself does not name.
    assert total(df, "round_title") == {"Autumn 2025": (9, 186313.00), "Small grants 2025": (13, 246348.50), "Spring 2025": (7, 131510.50), "Youth 2026": (9, 140507.50)}
    assert total(df, ["fiscal_year", "fiscal_quarter"]) == {(2025, 3): (8, 147680.00), (2025, 4): (17, 291073.00), (2026, 1): (13, 265926.50)}
    assert df["organisation_name"].str.contains("(renamed)", regex=False).sum() == 2
    assert known["amount"]["label"] == "Amount (GBP)"
    assert known["organisation_legal_form"]["values"]["registered_charity"] == "Registered charity"
    assert details["table"] == "fct_commitment" and details["history"] is False
    assert not [c for c in df.columns if c.endswith("_sk") or c in snapshot.HISTORY]
    ids = [c.endswith("_id") for c in df.columns]
    assert ids == sorted(ids)                       # ids last


def test_every_version_points_at_the_names_of_its_time():
    df, _, details = table("fct_commitment", history=True)
    assert len(df) == 42 and round(df["amount"].sum(), 2) == 751913.00
    assert df["is_current"].sum() == 38 and details["history"] is True
    assert not df["organisation_name"].str.contains("(renamed)", regex=False).any()


def test_an_outcome_in_money_is_in_pounds_and_the_rest_as_recorded():
    df, known, _ = table("fct_result")
    assert total(df, "indicator_name", "value") == {"Home visits": (8, 102.00), "Money raised": (8, 20000.92), "People helped": (8, 86.00)}
    assert known["value"]["label"] == "Value (in the indicator’s unit)"
    assert "organisation_name" not in df.columns    # nothing there points to one


def test_a_table_without_a_currency_takes_the_rounds():
    df, known, _ = table("fct_closeout")
    assert set(df["underspend"]) == {123.45} and known["underspend"]["label"] == "Underspend (GBP)"


def test_words_nobody_planned_for_come_back_exactly():
    df, _, _ = table("dim_organisation")
    names = set(df["name"])
    for name in ("Tab\there Trust", "Back\\slash Society", "Line one\nLine two CIC", "\\.", "\\N", "O'Hara; DROP TABLE \"dim_person\"; --",
                 "=SUM(A1:A9)", "Cymdeithas Tŷ Gwyn £5 €6 日本", "  spaced  ", "Carriage\rReturn"):
        assert name in names
    assert df["org_id"].isna().sum() == 12


def test_yen_have_no_pence(tmp_path):
    text = SNAPSHOT.read_text(encoding="utf-8")
    yen = tmp_path / "yen.sql"
    yen.write_text(text.replace("\tGBP\t", "\tJPY\t"), encoding="utf-8", newline="")
    df, known, _ = snapshot.read_table(str(yen), "fct_commitment")
    assert round(df["amount"].sum()) == 70467950 and known["amount"]["label"] == "Amount (JPY)"


# ---------------------------------------------------------------- opening one

def test_opening_asks_which_table_then_opens_it(client):
    asked = client.post("/files/open", json={"path": str(SNAPSHOT)})
    assert asked.status_code == 409 and len(asked.json()["choose_table"]["tables"]) == 38
    assert client.get("/files").json()["files"] == []

    got = client.post("/files/open", json={"path": str(SNAPSHOT), "table": "fct_commitment"})
    assert got.status_code == 200, got.text
    f = got.json()["file"]
    assert f["name"] == "Awards (northfield)" and f["rows"] == 38
    assert f["source"]["format"] == "Fairfold snapshot"
    full = client.get(f"/files/{f['id']}").json()["file"]
    kinds = {v["name"]: (v["type"], v["label"]) for v in full["variables"]}
    assert kinds["committed_on"] == ("date", "Awarded on") and kinds["amount"] == ("number", "Amount (GBP)")

    ran = client.post(f"/files/{f['id']}/run", json={"procedure": "means", "spec": {"slots": {"vars": ["amount"], "by": ["programme_title"]}}})
    assert ran.status_code == 200, ran.text


def test_each_table_is_a_file_of_its_own_and_opens_once(client):
    def open_(**more):
        return client.post("/files/open", json={"path": str(SNAPSHOT), **more}).json()
    awards = open_(table="fct_commitment")
    assert open_(table="fct_commitment")["already_open"] and open_(table="fct_commitment")["file"]["id"] == awards["file"]["id"]
    every = open_(table="fct_commitment", history=True)
    assert "already_open" not in every and every["file"]["name"] == "Awards, every version (northfield)"
    assert open_(table="dim_round")["file"]["name"] == "Rounds (northfield)"
    assert "choose_table" in open_()               # and the person can always choose another


def test_an_upload_asks_too(client):
    data = SNAPSHOT.read_bytes()
    def upload(**more):
        about = {"fileName": SNAPSHOT.name, "size": len(data)}
        up = client.post("/uploads", json=about).json()["id"]
        client.put(f"/uploads/{up}/chunk", content=data, headers={"Content-Range": f"bytes 0-{len(data) - 1}/{len(data)}"})
        return client.post(f"/uploads/{up}/finish", json={**about, **more})
    assert upload().status_code == 409
    assert upload(table="dim_programme").json()["file"]["rows"] == 3


def test_an_empty_or_missing_table_is_said_plainly(client):
    for name, says in (("fct_agreement", "Agreements is empty"), ("dim_nothing", "not in this snapshot")):
        got = client.post("/files/open", json={"path": str(SNAPSHOT), "table": name})
        assert got.status_code == 400 and says in got.json()["error"]


# ---------------------------------------------------------------- files that are not one, or were changed

def refuse(tmp_path, change) -> str:
    text = SNAPSHOT.read_text(encoding="utf-8")
    changed = change(text)
    assert changed != text
    path = tmp_path / "changed.sql"
    path.write_text(changed, encoding="utf-8", newline="")
    with pytest.raises(ReadError) as e:
        snapshot.look(str(path))
    return str(e.value)


@pytest.mark.parametrize("change, says", [
    (lambda t: "CREATE TABLE people (id int);\n", "not a Fairfold warehouse snapshot"),
    (lambda t: "", "not a Fairfold warehouse snapshot"),
    (lambda t: t[: len(t) // 2].rsplit("\n", 1)[0] + "\n", "stops before its end"),
    (lambda t: t.replace("\nCOMMIT;\n", "\n"), "stops before its end"),
    (lambda t: t.replace("BEGIN;\n", "BEGIN;\nDROP TABLE x;\n"), "changed since it was downloaded (line 8)"),
    (lambda t: t + "SELECT 1;\n", "changed since it was downloaded"),
    (lambda t: t.replace("\n", "\r\n"), "not a Fairfold warehouse snapshot"),
    (lambda t: t.replace("\tGBP\t", "\tGBP\textra\t", 1), "changed since it was downloaded"),
    (lambda t: t.replace("COPY \"dim_person\"", "\\! touch pwned\nCOPY \"dim_person\""), "changed since it was downloaded"),
], ids=["another sql file", "empty", "cut short", "no commit", "a statement added", "something after the end", "line ends changed", "a value added", "a shell command added"])
def test_anything_else_is_refused(tmp_path, change, says):
    assert says in refuse(tmp_path, change)


def test_a_value_of_the_wrong_kind_stops_the_table_and_does_not_quote_it(tmp_path):
    text = re.sub(r"\t2025-12-05\t", "\tnot a day\t", SNAPSHOT.read_text(encoding="utf-8"))
    path = tmp_path / "wrong.sql"
    path.write_text(text, encoding="utf-8", newline="")
    with pytest.raises(ReadError, match="fct_commitment.committed_on") as e:
        snapshot.read_table(str(path), "fct_commitment")
    assert "not a day" not in str(e.value)


def test_a_table_from_a_newer_fairfold_is_offered_under_its_own_name(tmp_path):
    text = SNAPSHOT.read_text(encoding="utf-8")
    new = ('CREATE TABLE "fct_site_visit" (\n  "site_visit_id" uuid NOT NULL,\n  "score" integer,\n  PRIMARY KEY ("site_visit_id")\n);\n\n'
           'COPY "fct_site_visit" ("site_visit_id", "score") FROM stdin;\n11111111-1111-4111-8111-111111111111\t4\n\\.\n\n')
    path = tmp_path / "newer.sql"
    path.write_text(text.replace("\nCOMMIT;\n", "\n" + new + "COMMIT;\n").replace("Model version: 10", "Model version: 11"), encoding="utf-8", newline="")
    last = snapshot.look(str(path)).offer()["tables"][-1]
    assert (last["label"], last["group"], last["rows"]) == ("Site visit", "Other tables", 1)
    df, known, _ = snapshot.read_table(str(path), "fct_site_visit")
    assert math.isclose(df["score"].iloc[0], 4) and known["score"]["label"] == "Score"


def in_two_currencies(tmp_path):
    """The snapshot with the round behind the first closed award in yen."""
    lines = SNAPSHOT.read_text(encoding="utf-8").split("\n")
    def row_of(table, column, value):
        start = next(i for i, x in enumerate(lines) if x.startswith(f'COPY "{table}" '))
        columns = re.findall(r'"([a-z_]+)"', lines[start])[1:]
        end = lines.index("\\.", start)
        i = next(i for i in range(start + 1, end) if value is None or lines[i].split("\t")[columns.index(column)] == value)
        return i, dict(zip(columns, lines[i].split("\t")))
    _, closed = row_of("fct_closeout", None, None)
    _, application = row_of("fct_application", "application_id", closed["application_id"])
    i, _ = row_of("dim_round", "round_id", application["round_id"])
    lines[i] = lines[i].replace("\tGBP\t", "\tJPY\t")
    path = tmp_path / "two.sql"
    path.write_text("\n".join(lines), encoding="utf-8", newline="")
    return str(path)


def test_amounts_say_their_currency_when_rounds_differ(tmp_path):
    path = in_two_currencies(tmp_path)
    df, known, _ = snapshot.read_table(path, "fct_closeout")
    assert dict(zip(df["currency"], df["underspend"])) == {"JPY": 12345, "GBP": 123.45}
    assert known["underspend"]["label"] == "Underspend (in the currency’s own unit)" and known["currency"]["label"] == "Currency"
    assert "currency" not in table("fct_closeout")[0].columns           # with one, the label says it
    # An outcome's money never says its currency, so it stays as recorded.
    df, known, _ = snapshot.read_table(path, "fct_result")
    assert total(df, "indicator_name", "value")["Money raised"] == (8, 2000092.0)
    assert known["value"]["label"] == "Value (in the indicator’s unit, money in its smallest unit such as pence)"


def test_an_outcome_in_yen_has_no_pence(tmp_path):
    yen = tmp_path / "yen.sql"
    yen.write_text(SNAPSHOT.read_text(encoding="utf-8").replace("\tGBP\t", "\tJPY\t"), encoding="utf-8", newline="")
    df, _, _ = snapshot.read_table(str(yen), "fct_result")
    assert total(df, "indicator_name", "value")["Money raised"] == (8, 2000092.0)
