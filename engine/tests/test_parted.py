"""Reports as other programs write them: several tables in a file, totals
over what they sum up, race times, and dates with slashes round a month."""
import pandas as pd
import pytest

from tally_engine import amounts, layout, parted, quality, textfiles, transforms
from tally_engine.datasets import Files, Problem, read_upload
from tally_engine.storage import LocalStore


@pytest.fixture()
def opened(tmp_path):
    files = Files(LocalStore(str(tmp_path / "kept")))

    def one(text: str, name: str, table=None, encoding="utf-8"):
        path = tmp_path / name
        path.write_text(text, encoding=encoding)
        df, known, details = read_upload(str(path), name, table=table)
        return files, files.adopt(name, df, known, {"kind": "upload", **details}, dates=True)
    return one


def notes(meta) -> str:
    return " ".join(meta["source"].get("notes") or [])


ZOOM = ("Meeting ID,Topic,Start Time,Duration (Minutes),Participants\n845 1234 5678,Team catch up,12/01/2025 09:58:11 AM,51,14\n\nName (Original Name),User Email,Join Time,Duration (Minutes),Guest\n"
        + "".join(f"Person {i},p{i}@example.org,12/13/2025 10:0{i}:11 AM,{20 + i},{'Yes' if i % 2 else 'No'}\n" for i in range(9)))
TEAMS = ("1. Summary\nMeeting title\tCatch up\nAttended participants\t6\nMeeting duration\t49m 42s\n\n2. Participants\nName\tFirst Join\tLast Leave\tEmail\tRole\n"
         + "".join(f"Person {i}\t11/13/2025, 9:5{i}:10 AM\t11/13/2025, 10:4{i}:12 AM\tp{i}@example.org\tPresenter\n" for i in range(6)) + "\n3. In-Meeting Activities\nName\tJoin Time\tLeave Time\tEmail\n"
         + "".join(f"Person {i % 6}\t11/13/2025, 9:5{i % 6}:10 AM\t11/13/2025, 10:4{i}:12 AM\tp{i % 6}@example.org\n" for i in range(9)))


def test_a_report_with_a_line_about_the_meeting_first(opened):
    _, meta = opened(ZOOM, "participants.csv")
    assert meta["rows"] == 9 and [v["label"] or v["name"] for v in meta["variables"]] == ["Name (Original Name)", "User Email", "Join Time", "Duration (Minutes)", "Guest"]
    assert meta["variables"][2]["type"] == "date" and "This file holds 2 tables" in notes(meta) and "Meeting ID, Topic, Start Time and more" in notes(meta)


def test_two_tables_to_choose_from(opened):
    with pytest.raises(Problem) as asked:
        opened(TEAMS, "attendance.csv", encoding="utf-16")
    assert [(t["name"], t["rows"]) for t in asked.value.extra["choose_table"]["tables"]] == [("2. Participants", 6), ("3. In-Meeting Activities", 9)]
    _, meta = opened(TEAMS, "attendance.csv", "3. In-Meeting Activities", "utf-16")
    assert meta["rows"] == 9 and meta["source"]["table"] == "3. In-Meeting Activities" and "Left out: “2. Participants” (6 rows" in notes(meta)


@pytest.mark.parametrize("text", [
    "Name,Score,Town\nAnn,5,Leeds\nBo,6,York\n\nDan,absent,Hull\nEve,7,Leeds\nFay,3,York\n",                  # a gap among cases
    "Name,Score\nAnn,5\nBo,6\n\n\nCy,4\n", "Q1,Q2,Q3\nYes,No,Yes\nNo,No,Yes\n\nYes,Yes,No\nNo,Yes,No\n",
    "Month,Sales,Orders\nJan,5,3\nFeb,6,2\n\nMonth,Sales,Orders\nJan,7,1\nFeb,8,2\n",                             # the same headings again, which is one table
    "Name,Score,Town\nAnn,5,Leeds\n\nNotes: Ann was late\n",
    "Name,Score\nAnn,5\nBo,6\n\nDan,Absent\nEve,7\nFay,3\n", "Name,Score,Town\nAnn,5,Leeds\nBo,6,York\n\nCy,4,\nDi,3,\n",
])
def test_what_is_one_table(text):
    assert parted.tables([line.split(",") if line else [] for line in text.split("\n")]) == []


MANY = "Name,Score,City\n" + "".join(f"P{i},{i},Leeds\n" for i in range(12))


@pytest.mark.parametrize(("text", "sizes"), [
    (MANY + "\nSite,Count\nLeeds,4\nYork,5\nHull,7\n", [12, 3]),                         # two columns under three, with nothing over them
    ("Site,Count\nLeeds,4\nYork,5\n\n" + MANY, [2, 12]),
    ("Report,\n\nName,Score\nAnn,5\nBo,6\n\nSite,Count\nLeeds,4\nYork,5\n", [2, 2]),
])
def test_small_tables_of_two_columns(opened, text, sizes):
    with pytest.raises(Problem) as asked:
        opened(text, "report.csv")
    assert [t["rows"] for t in asked.value.extra["choose_table"]["tables"]] == sizes


def test_a_list_over_the_table_or_totals_under_it(opened):
    files, meta = opened("Course,Algebra\nTutor,Ann\nRoom,14\n\n" + MANY + "\nMean,5.5\nTotal,66\nMaximum,11\n", "marks.csv")
    assert meta["rows"] == 12 and files.read_frame(meta)["Score"].sum() == 66
    assert "Course, Tutor, Room" in notes(meta) and "Mean, Total, Maximum" in notes(meta)


def test_a_profit_and_loss_account(opened):
    text = ('Example Ltd,,,\nProfit and Loss,,,\nFor the 2 months ended 28 February 2025,,,\n,,,\nAccount,Jan 2025,Feb 2025,Total\nTurnover,,,\nSales,"3,794.50","6,897.50","10,692.00"\nGrants,"1,000.00",500.00,"1,500.00"\n'
            'Total Turnover,"4,794.50","7,397.50","12,192.00"\nOverheads,,,\nRent,900.00,900.00,"1,800.00"\nTotal Overheads,900.00,900.00,"1,800.00"\nPremises,,,\nHeat,80.00,95.00,175.00\nLight,20.00,25.00,45.00\nTotal Premises,100.00,120.00,220.00\n')
    files, meta = opened(text, "pl.csv")
    assert [v["label"] or v["name"] for v in meta["variables"]] == ["Account", "Jan 2025", "Feb 2025", "Total"] and all(v["type"] == "number" for v in meta["variables"][1:])
    assert not files.read_frame(meta)["Account"].str.startswith("Total").any(), "one item under a heading is its total too"


def pivot(grand=True) -> str:
    rows, total = [], [0, 0]
    for at, r in enumerate(("North", "South", "East")):
        under = [(100 + 37 * q + 11 * at, 3 + q * (at + 1)) for q in range(4)]
        rows += [f"{r},{sum(a for a, _ in under)},{sum(b for _, b in under)},{8.5 + at}", *(f"Q{q + 1},{a},{b},{9.25 - q}" for q, (a, b) in enumerate(under))]
        total = [total[0] + sum(a for a, _ in under), total[1] + sum(b for _, b in under)]
    return "\n".join(["Row Labels,Sum of Sales,Count of Orders,Average of Price", *rows, *([f"Grand Total,{total[0]},{total[1]},8.9"] if grand else [])]) + "\n"


@pytest.mark.parametrize("grand", [True, False])
def test_a_pivot_table_with_its_totals_on_top(opened, grand):
    files, meta = opened(pivot(grand), "pivot.csv")
    assert meta["rows"] == 15
    found = next(f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["title"] == "Totals among the cases")
    said = transforms.apply(files, meta["id"], found["fix"]["op"], found["fix"]["args"])["say"]
    df = files.read_frame(files.read_meta(meta["id"]))
    assert said.startswith("3 group totals taken out") and df["Section"].tolist() == ["North"] * 4 + ["South"] * 4 + ["East"] * 4 and df["Row_Labels"].tolist() == ["Q1", "Q2", "Q3", "Q4"] * 3


def test_figures_that_happen_to_add_up_are_no_pivot():
    d = pd.DataFrame({"name": list("abcdefghij"), "x": [3, 1, 2, 9, 4, 4, 7, 8, 1, 2]})
    assert layout.parts_above(lambda n: d[n], ["name", "x"], 10) == []


@pytest.mark.parametrize("typed, read, unit", [
    (["1:04.23", "56.93", "1:10.40", "58.10"], [64.23, 56.93, 70.4, 58.1], "seconds"), (["59:32", "1:04:12", "1:20:30", "48:15"], [59 + 32 / 60, 64.2, 80.5, 48.25], "minutes"),
])
def test_race_times(typed, read, unit):
    table, held = amounts.read(typed, "Final")
    assert held == unit and [round(table[t], 6) for t in typed] == [pytest.approx(x, abs=1e-5) for x in read]
    s = pd.Series([*typed * 3, "DQ", "DNS", "dnf"])
    made, _ = quality.as_amounts(s, "Final")
    assert made.isna().sum() == 3
    assert amounts.read(["10:30", "11:15", "9:45", "14:20"], "Final") is None, "times of day are left alone"


@pytest.mark.parametrize("typed", ["04/Mar/25 10:00 AM", "04/Mar/2025:10:00:00 +0000", "04.Mar.2025 10:00", "4-Mar-25 10:00"])
def test_dates_with_a_month_in_words_between_marks(typed):
    assert textfiles.dates(pd.Series([typed] * 3))[0].tolist() == [pd.Timestamp("2025-03-04 10:00")] * 3


def book(path, sheets):
    import openpyxl
    made = openpyxl.Workbook()
    made.remove(made.active)
    for name, rows in sheets.items():
        sheet = made.create_sheet(name)
        for r in rows:
            sheet.append(r)
    made.save(path)
    return str(path)


UNDER = [["Sales by region"], ["Region", "Sales", "Orders"], *[[r, 100 + i, 5 + i] for i, r in enumerate("NSEW")], [], ["Sales by month"], ["Month", "Total", "When"],
         *[[m, 90 + i, pd.Timestamp(2025, i + 1, 1).to_pydatetime()] for i, m in enumerate(["Jan", "Feb", "Mar"])]]
BESIDE = [["Region", "Sales", None, "Month", "Total"], *[[r, 100 + i, None, m, 90 + i] for i, (r, m) in enumerate(zip("NSEW", ["Jan", "Feb", "Mar", "Apr"]))], [None, None, None, "May", 77]]


def test_tables_on_a_sheet_are_offered_and_after_the_sheet_where_there_are_several(tmp_path):
    path = book(tmp_path / "one.xlsx", {"Dash": UNDER})
    with pytest.raises(Problem) as asked:
        read_upload(path, "one.xlsx")
    assert [t["name"] for t in asked.value.extra["choose_table"]["tables"]] == ["Dash › Sales by region", "Dash › Sales by month"]
    df, _, details = read_upload(path, "one.xlsx", table="Dash › Sales by month")
    assert list(df) == ["Month", "Total", "When"] and len(df) == 3 and df["When"].iloc[1] == pd.Timestamp("2025-02-01") and details["sheet"] == "Dash"
    path = book(tmp_path / "two.xlsx", {"Dash": UNDER, "Raw": [["a", "b"], [1, 2], [3, 4]]})
    for pick, kind in ((None, "sheet"), ("Dash", "table")):
        with pytest.raises(Problem) as asked:
            read_upload(path, "two.xlsx", table=pick)
        assert asked.value.extra["choose_table"]["kind"] == kind
    assert len(read_upload(path, "two.xlsx", table="Raw")[0]) == 2 and len(read_upload(path, "two.xlsx", table="Dash › Sales by region")[0]) == 4


def test_tables_side_by_side(tmp_path):
    for name in ("beside.xlsx", "beside.csv"):
        path = str(tmp_path / name)
        if name.endswith("xlsx"):
            book(path, {"S": BESIDE})
        else:
            pd.DataFrame(BESIDE).to_csv(path, header=False, index=False)
        with pytest.raises(Problem) as asked:
            read_upload(path, name)
        second = asked.value.extra["choose_table"]["tables"][1]
        df, _, details = read_upload(path, name, table=second["name"])
        assert list(df) == ["Month", "Total"] and df["Total"].tolist() == [90, 91, 92, 93, 77] and any("holds 2 tables" in n for n in details["notes"])


@pytest.mark.parametrize("rows", [
    [["Name", "Age", None, "Score", "Rank"], ["A", 1, None, 2, 3], ["B", 1, None, 2, 3], ["C", 4, None, 5, 6]],              # one table with a gap down it
    [["Name", "Age", None, "Score", "Rank"], ["A", 1, None, 2, 3], ["B", 1, None, 4, 3], ["C", 4, None, None, None]],         # and nothing from the last of them
    [["Name", "Age", None, "Note"], ["A", 1, None, "x"], ["B", 1, None, None], ["C", 4, None, None]],                        # a remark beside it
    [["Q1", "Q2", None, "Q3", "Q4"], ["Yes", "No", None, "Yes", "No"], ["Yes", "No", None, "Yes", "No"], ["Yes", "No", None, None, None]],
])
def test_a_gap_down_one_table(rows):
    assert parted.apart(rows) == []
