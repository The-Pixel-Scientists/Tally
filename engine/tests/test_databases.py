"""Tables out of an SQLite database (databases.py)."""

import os
import sqlite3
import threading

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from tally_engine import databases
from tally_engine.app import create_app
from tally_engine.datasets import Problem, read_upload


def made(path, *lines, wal=False):
    with sqlite3.connect(path) as db:
        if wal:
            db.execute("PRAGMA journal_mode = WAL")
        for line in lines:
            db.execute(line) if isinstance(line, str) else db.executemany(*line)
    db.close()
    return str(path)


@pytest.fixture
def client(store):
    return TestClient(create_app(store))


@pytest.fixture
def survey(tmp_path):
    return made(tmp_path / "survey.db",
                "CREATE TABLE people (id INTEGER PRIMARY KEY, age INTEGER, income REAL, town TEXT, postcode TEXT, filled DATE, photo BLOB, long INTEGER)",
                ("INSERT INTO people VALUES (?, ?, ?, ?, ?, ?, ?, ?)", [(1, 34, 18000.5, "Ålesund", "01234", "2026-03-04", b"\x89PNG", 9007199254740993),
                                                                       (2, None, None, "Leeds", "00077", "2026-03-15", None, None), (3, 51, 23000, None, "04410", None, None, 5)]),
                'CREATE TABLE "visits, 2026" (person INTEGER, "how ""long""" INTEGER)', ('INSERT INTO "visits, 2026" VALUES (?, ?)', [(1, 5), (1, 7), (3, 2)]),
                "CREATE VIEW older AS SELECT id, age FROM people WHERE age > 40", "CREATE TABLE empty (x)")


def test_a_database_asks_which_of_its_tables(survey):
    with pytest.raises(Problem) as asked:
        read_upload(survey, "survey.db")
    offer = asked.value.extra["choose_table"]
    assert asked.value.status == 409 and offer["kind"] == "table"
    assert [(t["name"], t["rows"]) for t in offer["tables"]] == [("empty", 0), ("people", 3), ("visits, 2026", 3), ("older", None)]
    assert offer["tables"][1]["about"] == "id, age, income, town, postcode and 3 more" and offer["tables"][3]["about"] == "A saved query. id, age"


def test_a_table_opens_with_each_column_as_it_was(survey):
    df, known, details = read_upload(survey, "survey.db", table="people")
    assert details == {"format": "SQLite database", "table": "people", "notes": ["photo holds pictures or other files and not answers, so it is left out."]}
    assert df["age"].iloc[0] == 34 and pd.isna(df["age"].iloc[1]) and df["income"].iloc[0] == 18000.5
    assert df["town"].tolist()[:2] == ["Ålesund", "Leeds"] and pd.isna(df["town"].iloc[2])
    assert df["postcode"].tolist() == ["01234", "00077", "04410"], "a code with a nought in front stays as it is"
    assert read_upload(survey, "survey.db", table="visits, 2026")[0].iloc[:, 1].tolist() == [5, 7, 2]
    assert read_upload(survey, "survey.db", table="older")[0]["id"].tolist() == [3]


def test_opened_in_tally_dates_are_dates_and_long_ids_whole(client, survey):
    got = client.post("/files/open", json={"path": survey, "table": "people"})
    assert got.status_code == 200, got.text
    f = got.json()["file"]
    assert f["name"] == "survey (people)" and f["rows"] == 3
    meta = client.get(f"/files/{f['id']}").json()["file"]
    kinds = {v["name"]: v["type"] for v in meta["variables"]}
    assert kinds["filled"] == "date" and kinds["age"] == kinds["income"] == "number" and kinds["postcode"] == "text"
    rows = client.get(f"/files/{f['id']}/rows").json()
    assert "9007199254740993" in str(rows)


def test_a_database_with_one_table_opens_it(tmp_path):
    path = made(tmp_path / "one.sqlite", "CREATE TABLE answers (q1, q2)", ("INSERT INTO answers VALUES (?, ?)", [(1, "n/a"), (2, "yes")]))
    df, _, details = read_upload(path, "one.sqlite")
    assert df["q1"].tolist() == [1, 2] and "table" not in details and details["notes"] == []


def test_the_database_and_its_folder_are_left_as_they_were(tmp_path):
    path = made(tmp_path / "log.db", "CREATE TABLE a (x)", "INSERT INTO a VALUES (1)", wal=True)
    before, was = open(path, "rb").read(), sorted(os.listdir(tmp_path))
    read_upload(path, "log.db")
    assert open(path, "rb").read() == before and sorted(os.listdir(tmp_path)) == was


def test_changes_another_program_has_not_put_in_the_file_yet_are_told_of(tmp_path):
    path = made(tmp_path / "busy.db", "CREATE TABLE a (x)", "INSERT INTO a VALUES (1)", wal=True)
    other = sqlite3.connect(path)
    other.execute("INSERT INTO a VALUES (2)")
    other.commit()
    try:
        df, _, details = read_upload(path, "busy.db")
    finally:
        other.close()
    assert len(df) == 1 and "latest changes are not in the file yet" in details["notes"][0]


def test_a_file_that_is_no_database_says_so(tmp_path):
    (tmp_path / "x.db").write_bytes(b"Paradox or something" * 50)
    with pytest.raises(Problem, match="not an SQLite database, or it is encrypted"):
        read_upload(str(tmp_path / "x.db"), "x.db")
    path = made(tmp_path / "cut.db", "CREATE TABLE a (x)", ("INSERT INTO a VALUES (?)", [("word" * 50,)] * 2000))
    whole = open(path, "rb").read()
    open(path, "wb").write(whole[:4096 * 3] + bytes(len(whole) - 4096 * 3))
    with pytest.raises(Problem, match="damaged"):
        read_upload(path, "cut.db")
    with pytest.raises(Problem, match="has no tables"):
        read_upload(made(tmp_path / "none.db", "CREATE TABLE a (x)", "DROP TABLE a"), "none.db")


def test_a_saved_query_that_never_ends_is_stopped(tmp_path, monkeypatch):
    monkeypatch.setattr(databases, "LONGEST", 1)
    path = made(tmp_path / "loop.db", "CREATE TABLE a (x)", "INSERT INTO a VALUES (1)", "CREATE VIEW v AS WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM n) SELECT max(i) AS m FROM n")
    with pytest.raises(Problem, match="saved query that took more than"):
        read_upload(path, "loop.db", table="v")


def test_a_saved_query_with_endless_rows_is_stopped(tmp_path, monkeypatch):
    path = made(tmp_path / "loop.db", "CREATE VIEW v AS WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM n) SELECT i, 'word' AS w FROM n")
    monkeypatch.setattr(databases.memory, "available", lambda: 60_000_000)
    with pytest.raises(Problem, match="more rows than this computer has the memory for: it was stopped after"):
        read_upload(path, "loop.db", table="v")
    monkeypatch.setattr(databases.memory, "available", lambda: 10 ** 12)
    monkeypatch.setattr(databases, "LONGEST", 1)
    with pytest.raises(Problem, match="saved query that took more than"):
        read_upload(path, "loop.db", table="v")


def test_codes_stay_codes_beside_an_empty_answer(tmp_path):
    path = made(tmp_path / "codes.db", "CREATE TABLE a (postcode TEXT, long TEXT, age TEXT, score, town TEXT, none TEXT)",
                ("INSERT INTO a VALUES (?, ?, ?, ?, ?, ?)", [("01234", "9007199254740993", "34", 1, "Leeds", ""), ("", "N/A", "", "", " ", ""), ("00077", "12", "51.5", 2.5, "York", None)]))
    df = read_upload(path, "codes.db")[0]
    assert df["postcode"].dropna().tolist() == ["01234", "00077"] and df["long"].dropna().tolist() == ["9007199254740993", "12"]
    assert df["age"].dropna().tolist() == [34, 51.5] and df["score"].dropna().tolist() == [1, 2.5]
    assert df["town"].dropna().tolist() == ["Leeds", "York"] and df["none"].isna().all()


def test_a_long_table_comes_whole_whatever_its_columns_turn_into_on_the_way(tmp_path, monkeypatch):
    monkeypatch.setattr(databases, "ROWS", 2)
    path = made(tmp_path / "long.db", "CREATE TABLE a (n, id, said, none, late)",
                ("INSERT INTO a VALUES (?, ?, ?, ?, ?)", [(1, 7, 1, None, None), (2, None, 2, None, None), (3.5, 9007199254740993, "three", None, b"x"), (None, 8, 9007199254740995, None, None), (5, 9, float("inf"), None, 1)]))
    df, _, details = read_upload(path, "long.db")
    assert df["n"].tolist()[:3] == [1, 2, 3.5] and np.isnan(df["n"].iloc[3])
    assert df["id"].dropna().tolist() == ["7", "9007199254740993", "8", "9"] and pd.isna(df["id"].iloc[1])
    assert df["said"].dropna().tolist() == ["1", "2", "three", "9007199254740995", "inf"]
    assert df["none"].isna().all() and "late" not in df and details["notes"][0].startswith("late holds pictures")


def test_it_can_be_read_away_from_the_thread_that_opened_it(survey):
    got = []
    with databases.Database(survey) as db:
        t = threading.Thread(target=lambda: got.append(db.read("people")[0]))
        t.start()
        t.join()
    assert len(got[0]) == 3 and np.isnan(float(got[0]["age"].iloc[1] or np.nan))
