"""A workbook with a sheet for each month, opened as one file."""
import zipfile

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from tally_engine import later, sheets, transforms
from tally_engine.app import create_app
from tally_engine.datasets import Files, Problem, read_upload
from tally_engine.storage import LocalStore


def month(n, seed):
    r = np.random.default_rng(seed)
    return pd.DataFrame({"Day": pd.date_range("2025-01-06", periods=n), "Shop": r.choice(["Leeds", "York"], n), "Sales": r.normal(400, 60, n).round(2)})


@pytest.fixture()
def book(tmp_path):
    def made(parts: dict[str, pd.DataFrame]) -> str:
        path = str(tmp_path / "shop.xlsx")
        with pd.ExcelWriter(path) as w:
            for name, df in parts.items():
                df.to_excel(w, sheet_name=name, index=False)
        return path
    return made


def offered(path) -> list[dict]:
    with pytest.raises(Problem) as e:
        read_upload(path, path)
    return e.value.extra["choose_table"]["tables"]


def test_a_sheet_for_each_month_opens_as_one_file(book):
    parts = {"Jan": month(8, 1), "Feb": month(5, 2), "Mar": month(7, 3)}
    path = book({"Read me": pd.DataFrame({"About": ["Made by", "Checked by"], "Who": ["Sam", "Ali"]}), **parts})
    first = offered(path)[0]
    assert first["label"] == "3 sheets together" and "“Jan”, “Feb” and “Mar” have the same headings" in first["about"]
    df, known, details = read_upload(path, path, table=first["name"])
    assert list(df.columns) == ["Month", "Day", "Shop", "Sales"] and df["Month"].tolist() == ["Jan"] * 8 + ["Feb"] * 5 + ["Mar"] * 7
    assert df["Sales"].tolist() == [x for p in parts.values() for x in p["Sales"]] and df["Day"].dtype.kind == "M"
    assert "Not among them: “Read me”." in details["notes"][0]
    assert len(read_upload(path, path, table="Feb")[0]) == 5, "one sheet can still be opened by itself"


def test_headings_in_another_order_or_case_and_one_more_column(book):
    may = month(6, 4).rename(columns={"Sales": "SALES "})[["Shop", "SALES ", "Day"]].assign(Promo="Yes")
    path = book({"April": month(4, 1), "May": may})
    assert offered(path)[0]["label"] == "Both sheets together"
    df, _, details = read_upload(path, path, table="*")
    assert list(df.columns) == ["Month", "Day", "Shop", "Sales", "Promo"] and df["Sales"].notna().all() and df["Promo"].isna().sum() == 4
    assert "“Promo” is only on “May”, so it is empty for the rest." in details["notes"]


def test_a_total_of_the_others_would_count_everything_twice(book):
    parts = {"2023": month(8, 1), "2024": month(5, 2)}
    path = book({"All data": pd.concat(parts.values()), **parts})
    first = offered(path)[0]
    assert first["label"] == "2 sheets together"
    df = read_upload(path, path, table="*")[0]
    assert len(df) == 13 and df["Year"].unique().tolist() == [2023, 2024]


def test_sheets_that_differ_are_not_put_together(book):
    path = book({"People": pd.DataFrame({"Name": ["A", "B"], "Age": [3, 4]}), "Visits": pd.DataFrame({"Name": ["A", "B"], "Date": ["x", "y"], "Seen by": ["C", "D"]})})
    assert [t["name"] for t in offered(path)] == ["People", "Visits"]


def test_what_says_which_sheet_has_a_name_of_its_own():
    assert sheets.called(["January", "Feb 25"], []) == "Month" and sheets.called(["January", "Feb"], ["month"]) == "Sheet"
    assert sheets.called(["Leeds", "York"], ["Sheet"]) == "From sheet" and sheets.called(["Week 1", "Week 2"], []) == "Week"


@pytest.fixture()
def files(tmp_path):
    return Files(LocalStore(str(tmp_path)))


def opened(files, parts: dict[str, pd.DataFrame]) -> list[str]:
    return [files.adopt(name, df, {}, {"kind": "upload"}, dates=True)["id"] for name, df in parts.items()]


def test_files_opened_at_once_are_put_together(files):
    parts = {"sales-feb": month(5, 2), "sales-jan": month(8, 1), "sales-mar": month(4, 3).assign(Sales=["n/k", "1", "2.5", "3"])}
    ids = opened(files, {n: p.copy() for n, p in parts.items()})
    assert files.together(ids, look=True) == {"files": list(parts)}
    meta = files.together(ids)
    df = files.read_frame(meta)
    assert meta["name"] == "sales" and df["Month"].tolist() == ["jan"] * 8 + ["feb"] * 5 + ["mar"] * 4, "by the calendar, whatever order they were opened in"
    assert [float(x) for x in df["Sales"][:8]] == parts["sales-jan"]["Sales"].tolist() and df["Sales"].tolist()[-4:] == ["n/k", "1", "2.5", "3"]
    assert df["Day"].dtype.kind == "M" and "3 files with the same headings" in meta["source"]["notes"][0]


def test_files_that_differ_or_have_labels_stay_apart(files):
    ids = opened(files, {"a": month(5, 2), "b": pd.DataFrame({"Name": ["x", "y"], "Age": [1, 2]})})
    assert files.together(ids) is None and files.together(ids[:1]) is None and files.together([ids[0], ids[0]]) is None
    coded = files.adopt("c", month(5, 3).assign(Shop=1.0), {"Shop": {"values": {"1": "Leeds"}}}, {"kind": "upload"})
    assert files.together([ids[0], coded["id"]]) is None, "Add cases lines labelled answers up"


def test_files_with_the_same_labels_keep_them(files):
    labelled = {"Shop": {"values": {"1": "Leeds", "2": "York"}, "missing": [9.0]}}
    ids = [files.adopt(n, month(5, i).assign(Shop=[1.0, 2.0, 1.0, 9.0, 2.0]), labelled, {"kind": "upload"})["id"] for i, n in enumerate(("jan", "feb"))]
    shop = next(v for v in files.together(ids)["variables"] if v["name"] == "Shop")
    assert shop["values"] == {"1": "Leeds", "2": "York"} and shop["missing"] == [9.0]


@pytest.mark.parametrize("names,short", [
    (["sales-jan", "sales-feb"], ["jan", "feb"]), (["2025-01", "2025-02"], ["2025-01", "2025-02"]), (["Leeds survey", "York survey"], ["Leeds", "York"]),
    (["sales-2025-01", "sales-2025-02"], ["2025-01", "2025-02"]), (["till week 9 (1)", "till week 10 (1)"], ["week 9", "week 10"]),
    (["survey", "survey (2)"], ["survey", "survey (2)"]), (["export 2023 final", "export 2024 final"], ["2023", "2024"]), (["a", "b"], ["a", "b"]),
])
def test_what_tells_files_apart(names, short):
    assert sheets.told_apart(names) == short


def test_months_and_weeks_go_in_turn():
    assert sorted(["Mar 24", "Jan 25", "Dec 24"], key=sheets.in_turn) == ["Mar 24", "Dec 24", "Jan 25"]
    assert sorted(["Week 10", "Week 9"], key=sheets.in_turn) == ["Week 9", "Week 10"]
    assert sorted(["Q1 2025", "Q4 2024"], key=sheets.in_turn) == ["Q4 2024", "Q1 2025"]


@pytest.mark.parametrize("names,kind", [
    (["2023-01", "2024-12"], "Month"), (["2023-24", "2024-25"], "Year"), (["2011-12", "2012-13"], "Year"), (["2025-01-06", "2025-01-13"], "Date"), (["Q1 2025", "Q2 2025"], "Quarter"),
])
def test_a_year_and_a_month_in_figures(names, kind):
    assert sheets.called(names, []) == kind


@pytest.fixture()
def client(tmp_path):
    return TestClient(create_app(LocalStore(str(tmp_path / "kept"))))


@pytest.fixture()
def packed(tmp_path):
    def made(parts: dict[str, pd.DataFrame]) -> str:
        path = tmp_path / "Shop 2025.zip"
        with zipfile.ZipFile(path, "w") as z:
            for name, df in parts.items():
                if name.endswith("xlsx"):
                    df.to_excel(tmp_path / "one.xlsx", index=False)
                    z.write(tmp_path / "one.xlsx", name)
                else:
                    z.writestr(name, df.to_csv(index=False))
        return str(path)
    return made


def test_a_zip_with_an_export_for_each_month_opens_as_one_file(client, packed):
    feb = month(5, 2).assign(Sales=["n/k", "1", "2.5", "3", "4"])
    path = packed({"sales-feb.csv": feb, "sales-jan.csv": month(8, 1), "sales-mar.xlsx": month(4, 3), "staff.csv": pd.DataFrame({"Name": ["Sam", "Ali"], "Role": ["Till", "Stock"]})})
    asked = client.post("/files/open", json={"path": path})
    offered = asked.json()["choose_table"]["tables"]
    assert asked.status_code == 409 and [t["name"] for t in offered] == ["*", "sales-feb.csv", "sales-jan.csv", "sales-mar.xlsx", "staff.csv"] and offered[0]["label"] == "3 files together"
    got = client.post("/files/open", json={"path": path, "table": "*"}).json()["file"]
    got = client.get(f"/files/{got['id']}").json()["file"]
    assert got["name"] == "Shop 2025" and got["rows"] == 17 and [v["name"] for v in got["variables"]] == ["Month", "Day", "Shop", "Sales"]
    assert got["variables"][1]["type"] == "date" and "Not among them: “staff.csv”." in got["source"]["notes"][0]
    assert client.post("/files/open", json={"path": path, "table": "*"}).json()["already_open"]


def test_a_zip_of_files_that_differ_offers_each(client, packed):
    path = packed({"people.csv": month(4, 1), "visits.csv": pd.DataFrame({"Name": ["x", "y"], "Age": [1, 2]}), "total.csv": month(4, 1)})
    assert [t["name"] for t in client.post("/files/open", json={"path": path}).json()["choose_table"]["tables"]] == ["people.csv", "visits.csv", "total.csv"], "a total of the others would count twice"
    assert client.post("/files/open", json={"path": path, "table": "*"}).status_code == 409


def test_the_workbook_with_one_month_more_brings_in_that_month(book, files):
    def taken(parts):
        df, known, details = read_upload(book(parts), "shop.xlsx", table="*")
        return files.adopt("shop", df, known, {"kind": "upload", **details}, dates=True)
    first = {"Jan": month(8, 1), "Feb": month(5, 2)}
    old = taken(first)
    transforms.apply(files, old["id"], "compute", {"target": "Pence", "expr": "Sales * 100"})
    assert later.of(files, taken({**first, "Mar": month(7, 3)})) == {"id": old["id"], "name": "shop", "here": 13, "new": 7}
