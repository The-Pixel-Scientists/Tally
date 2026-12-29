"""One figure written on several rows.

Each grant application is marked by three people, a row for each, and what it
asked for is on all three. Or an order has a row for each thing in it, and
the order's total is on every one. Added up as they stand, the application's
money is counted three times over. What is wanted is the figure once for
each.

It is only said of things that have one figure of their own, such as an
order or an application. A member who pays £20 each month, or a product sold
ten times at one price, has the same amount on many rows and every one of
them counts."""

from __future__ import annotations

import re

import pandas as pd

A_THING = re.compile(r"\b(applications?|orders?|invoices?|proposals?|bids?|tenders?|contracts?|grants?|projects?|bookings?|reservations?|claims?|quotes?|quotations?|receipts?|baskets?|checkouts?|purchase orders?|po|awards?)\b", re.I)
_A_FACT_OF_IT = re.compile(r"\b(date|day|month|year|time|type|kind|status|stage|source|method|value|amount|total|count|size|rate|channel|lines?|manager|owner|officer)\b", re.I)
# Each of these is money of its own, the same as the last or not.
_IN_PARTS = re.compile(r"\b(instal?lments?|payments?|paid|months?|quarters?|years?|weeks?|days?|dates?|periods?|phases?|milestones?|splits?|shares?|parts?|tranches?)\b", re.I)
ENOUGH = 5


def _called(v: dict) -> str:
    return re.sub(r"([a-z])([A-Z])", r"\1 \2", f"{v['name']} {v.get('label') or ''}".replace("_", " "))


def the_same_again(variables: list[dict], amount: str, read) -> tuple[str, int, int, float, float] | None:
    """Whose figure an amount is, where it is written on every row of each:
    the variable that says so, the rows, how many there are, what the rows
    add up to and what they come to once each. read gives a data frame of
    the variables named."""
    could = [v["name"] for v in variables if v["name"] != amount and v["type"] in ("text", "number") and A_THING.search(_called(v)) and not _A_FACT_OF_IT.search(_called(v))
             and (v.get("stats") or {}).get("distinct", 0) >= ENOUGH][:4]
    if not could:
        return None
    for of in could:
        df = read([of, amount])
        d = df[df[of].notna() & df[amount].notna()]
        by = d.groupby(of, observed=True)
        size = by.size()
        again = size[size > 1]
        if len(again) < ENOUGH or len(again) < 0.05 * len(size) or int(by[amount].nunique().max()) > 1:
            continue
        one = by[amount].first()
        if one[again.index].nunique() < 3:           # £10 for every one of them says nothing of whose it is
            continue
        df = read([v["name"] for v in variables])                # few files come this far
        by = df[df[of].notna() & df[amount].notna()].groupby(of, observed=True)
        moves = [v for v in variables if v["name"] not in (of, amount) and bool((by[v["name"]].nunique(dropna=False) > 1).any())]
        if not moves or any(v["type"] == "date" or _IN_PARTS.search(_called(v)) for v in moves):         # the same row twice is for the data check to say
            continue
        return of, len(d), len(size), float(d[amount].sum()), float(one.sum())
    return None


def once_each(x: pd.Series, of: pd.Series) -> pd.Series:
    """The figure on the first row of each that has one, and empty on the rest. A row that does not say whose it is keeps its own."""
    known = x.notna() & of.notna()
    return x.where(~(known & of.where(known).duplicated()))
