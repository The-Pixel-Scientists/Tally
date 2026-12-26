"""The guide's page on what is read in a column (docs/guide/what-tally-reads.md): every example in it, tried."""

from pathlib import Path

import pandas as pd
import pytest

from tally_engine import amounts, textfiles

PAGE = (Path(__file__).parents[2] / "docs" / "guide" / "what-tally-reads.md").read_text(encoding="utf-8")


def rows(section: str) -> list[list[str]]:
    table = PAGE.split(f"## {section}\n")[1].split("\n## ")[0]
    found = [[c.strip() for c in line.strip().strip("|").split(" | ")] for line in table.splitlines() if line.startswith("|")]
    return found[2:]


@pytest.mark.parametrize("row", rows("Amounts"), ids=lambda r: r[0])
def test_every_amount_on_the_page_is_read_as_it_says(row):
    heading, answers, numbers, *unit = row
    answers = answers.split(", ")
    held, found = amounts.read(answers, heading)
    assert [round(held[a], 3 if held[a] < 0.1 else 2) for a in answers] == [float(n) for n in numbers.split(", ")]
    unit = unit[0].strip("| ") if unit else ""
    assert (found or ("£" if "£" in row[1] else "")) == unit


@pytest.mark.parametrize("row", rows("Dates"), ids=lambda r: r[0][:12])
def test_every_date_on_the_page_is_read_as_it_says(row):
    when = textfiles.dates(pd.Series(row[0].split(", ")))[0]
    assert when.notna().all() and f"{when[0].day} {when[0]:%B %Y}" == row[1]


@pytest.mark.parametrize("row", rows("Two things in one answer"), ids=lambda r: r[0])
def test_every_pair_on_the_page_is_two_numbers(row):
    answers = row[1].split(", ")
    assert amounts.two_readings(answers, row[0]) and " and ".join(amounts.two_names(row[0], (), answers)) == row[2]


@pytest.mark.parametrize("heading, kind", [("Reading 1 Jan", "date"), ("Height wk4 (cm)", "week"), ("sales_2024", "year"), ("Q1: Gas", "quarter")])
def test_every_heading_on_the_page_says_what_and_when(heading, kind):
    from tally_engine import spans

    later = {"date": ("1 Apr", "1 Jul"), "week": ("wk5", "wk6"), "year": ("2025", "2026"), "quarter": ("Q2", "Q3")}[kind]
    first = {"date": "1 Jan", "week": "wk4", "year": "2024", "quarter": "Q1"}[kind]
    found = spans.held([{"name": f"c{i}", "label": h, "type": "number", "measure": "scale"} for i, h in enumerate((heading, *(heading.replace(first, x) for x in later)))])
    assert f"`{heading}`" in PAGE and found["kind"].lower() == kind and len(found["times"]) == 3
