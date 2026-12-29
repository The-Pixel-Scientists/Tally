# SPDX-License-Identifier: Apache-2.0
"""Money that a list has the parts of and not the sum: how many tickets and
the price of each, hours and the rate for one, what an event took and what it
cost. The averages of the parts are of little use, and nobody adds up prices."""

from __future__ import annotations

import re

from .textfiles import amounts_to_add

_MONEY = re.compile(r"\((£|\$|€|gbp|usd|eur)\)|[£$€]", re.I)
_PRICE = re.compile(r"\b(unit (price|cost|value|rate)|(price|cost|charge|fee) (each|per (unit|item|ticket|head|person|place|copy|box|pack))|(ticket|item|sale|selling|purchase|cost) price|price|per head|per person)\b", re.I)
_HOW_MANY = re.compile(r"^\W*(?:(?:no|num|number|count)\.? (?:of )?)?(qty|quantity|quantity (sold|ordered|bought|in stock)|(units|items|tickets|copies|places|boxes|packs|seats)( (sold|ordered|bought|booked|issued))?|sold|ordered|(in stock|on hand|stock( (level|on hand|held|count|quantity))?|(quantity|qty) (in stock|on hand)))\W*$", re.I)
_IN_STOCK = re.compile(r"\b(stock|on hand)\b", re.I)
_RATES = [(re.compile(r"\b(hourly (rate|pay|wage|charge|cost)|(rate|pay|cost|charge)( \([£$€]\))? (per|an|each) hour|hour rate)\b", re.I), re.compile(r"^\W*(total )?(hours|hrs)( (worked|volunteered|claimed|billed|logged|spent|taught|done))?\W*$", re.I)),
          (re.compile(r"\b((daily|day) (rate|charge|fee)|(rate|cost|charge|fee)( \([£$€]\))? (per|a|each) day)\b", re.I), re.compile(r"^\W*(total |number of |no\.? of )?days( (worked|claimed|billed|hired|booked|spent))?\W*$", re.I)),
          (re.compile(r"\b((rate|cost|price|charge|fee)( \([£$€]\))? (per|a|each) night|nightly rate)\b", re.I), re.compile(r"^\W*(number of |no\.? of )?nights( (booked|stayed))?\W*$", re.I))]
_CAME_IN = re.compile(r"^\W*(total |gross |event |ticket )?(income|revenue|takings|turnover|sales|proceeds|raised|amount raised|money raised|funds raised)\W*$", re.I)
_WENT_OUT = re.compile(r"^\W*(total |running |direct |event )?(costs?|expenses|expenditure|spend|spent|outgoings|cost of sales|money spent)\W*$", re.I)
_WHAT_IS_LEFT = re.compile(r"\b(profit|surplus|deficit|net( income| raised| total)?|margin|balance|left|less|roi)\b", re.I)


# What a list of money is a list of. A survey has incomes and prices too, of people and of years, that are no parts of a sum.
_A_LIST_OF = re.compile(r"^\W*(events?|projects?|activit(y|ies)|programmes?|programs?|shops?|stores?|branch(es)?|departments?|teams?|clubs?|campaigns?|months?|quarters?|items?|products?|orders?|sku|part( no| number)?|description|customers?|clients?|invoices?|tickets?|employees?|staff|volunteers?|contractors?|suppliers?|bookings?|stalls?|courses?|classes|venues?|sites?)( (name|no|number|id|ref|type|code|title))?\W*$", re.I)


def said(v: dict) -> str:
    return re.sub(r"[_\s]+", " ", str(v.get("label") or v["name"])).strip()


def bare(v: dict) -> str:
    return re.sub(r"\s*\([^()]*\)\s*$", "", said(v)).strip()


def unit(v: dict) -> str:
    """The sign its money is in: £ of Unit price (£), and nothing where it does not say."""
    return m[0] if (m := re.search(r"[£$€]", said(v))) else ""


def _numbers(variables: list[dict]) -> list[dict]:
    return [v for v in variables if v["type"] == "number" and not v.get("values")]


def _a_list_of_money(variables: list[dict], *parts: dict) -> bool:
    return all(unit(v) for v in parts) or any(v["type"] in ("text", "date") and _A_LIST_OF.search(bare(v)) for v in variables)


def so_many_at_so_much(variables: list[dict]) -> dict | None:
    """{"many", "price", "label"}: the one quantity and the one price of each,
    where no other column has what they come to."""
    number = _numbers(variables)
    rates = [(many, price, "pay") for price_at, many_at in _RATES for price in number if price_at.search(said(price)) for many in number if many_at.search(bare(many))]
    if not rates:
        a_rate = lambda v: any(p.search(said(v)) for p, _ in _RATES)
        prices = [v for v in number if _PRICE.search(bare(v)) and not a_rate(v) and not re.search(r"\b(total|index|band|range|change|old|previous|original)\b", said(v), re.I)]
        rates = [(many, price, "stock" if _IN_STOCK.search(said(many)) else "amount") for price in prices for many in number if _HOW_MANY.search(bare(many)) and many is not price]
    if len(rates) != 1:
        return None
    many, price, kind = rates[0]
    if not _a_list_of_money(variables, price):
        return None
    if any(v is not many and v is not price and (_MONEY.search(said(v)) or re.search(r"\b(total|amount|value|pay|cost|revenue|sales)\b", said(v), re.I)) and (amounts_to_add(said(v)) or re.search(r"\b(total|value|pay|wages?)\b", said(v), re.I)) for v in number):
        return None                 # it is there already
    sign = unit(price)
    return {"many": many["name"], "price": price["name"], "label": {"pay": "Cost of the hours" if re.search(r"\bhour|hrs\b", said(many), re.I) else "Amount", "stock": "Stock value", "amount": "Amount"}[kind] + (f" ({sign})" if sign else "")}


def in_and_out(variables: list[dict]) -> dict | None:
    """{"in", "out", "label"}: what each took and what it cost, in the same money."""
    number = _numbers(variables)
    came, went = [v for v in number if _CAME_IN.search(bare(v))], [v for v in number if _WENT_OUT.search(bare(v))]
    if len(came) != 1 or len(went) != 1 or unit(came[0]) != unit(went[0]) or not _a_list_of_money(variables, came[0], went[0]) or any(_WHAT_IS_LEFT.search(said(v)) for v in number):
        return None
    a, b = came[0], went[0]
    after = bare(b)
    return {"in": a["name"], "out": b["name"], "label": f"{bare(a)} less {after[:1].lower() + after[1:]}" + (f" ({unit(a)})" if unit(a) else "")}
