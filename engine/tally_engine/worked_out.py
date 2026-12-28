"""Figures the owner of a file would work out before anything else, from two
or three columns that each say only a part: money in and money out as one
amount, and the colonies on a diluted plate as colonies in each ml."""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

from .datasets import Problem, clean_name

_IN = re.compile(r"(?<![a-z])(paid in|money in|credits?|receipts?|received|deposits?|deposited|income|incomings?|in)(?![a-z])", re.I)
_OUT = re.compile(r"(?<![a-z])(paid out|money out|debits?|payments?|spent|withdrawn|withdrawals?|expenditure|expenses?|outgoings?|out)(?![a-z])", re.I)
_DILUTED = re.compile(r"(?<![a-z])(dilutions?|diluted|dilution factor|df)(?![a-z])", re.I)
_COLONIES = re.compile(r"(?<![a-z])(colony|colonies|c\.?f\.?u\.?|plate counts?)(?![a-z])", re.I)
_BY_VOLUME = re.compile(r"(per|/)\s?(ml|millilit|g(?![a-z])|gram)", re.I)
_VOLUME = re.compile(r"(?<![a-z])(vol|volume|plated|inoculum)(?![a-z])", re.I)
_TOO_MANY = re.compile(r"tntc|tmtc|too (numerous|many)( to count)?|confluent( growth)?|lawn", re.I)
COUNTABLE = (30, 300)           # colonies on a plate that can be counted, and are enough to go by


def _said(v: dict) -> str:
    return re.sub(r"[_\s]+", " ", f"{v.get('label') or ''} {v['name']}")


def _heading(v: dict) -> str:
    return str(v.get("label") or v["name"].replace("_", " "))


def money_in_and_out(read, variables: list[dict], made_already: bool = False) -> dict | None:
    """A bank statement's two columns, of which each row fills one:
    {"in", "out", "net"}. read(names) gives the frame of those variables."""
    numbers = [v for v in variables if v["type"] == "number"]
    came, went = ([v for v in numbers if way.search(_said(v)) and not other.search(_said(v))] for way, other in ((_IN, _OUT), (_OUT, _IN)))
    if len(came) != 1 or len(went) != 1:
        return None
    a, b = came[0]["name"], went[0]["name"]
    d = read([a, b])
    x, y = (pd.to_numeric(d[n], errors="coerce").replace(0, np.nan) for n in (a, b))            # a statement may print 0.00 in the other
    if min(x.notna().sum(), y.notna().sum()) < 3 or (x.notna() & y.notna()).any() or (x.notna() | y.notna()).mean() < 0.95 or (x < 0).any():
        return None
    taken = {v["name"].lower() for v in variables}
    if "in_less_out" in taken and not made_already or ((y < 0).any() and (y > 0).any()):
        return None
    return {"in": a, "out": b, "expr": f"sum({a}, {b})" if (y < 0).any() else f"sum({a}, -1 * {b})", "target": "In_less_out", "label": clean_name(f"{_heading(came[0])} less {_heading(went[0])}", 400)}


def _power(raised: str) -> int:
    return int(raised.translate(str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻−", "0123456789--")))


def is_a_plate_count(v: dict) -> bool:
    return bool(_COLONIES.search(_said(v)) and not _DILUTED.search(_said(v)) and not _BY_VOLUME.search(_heading(v)) and v["type"] != "date")


def times_diluted(answers) -> dict | None:
    """How many times over each answer says a sample was diluted: 1,000 for
    10^-3, 1:1000, 1/1000, 0.001, -3 and 1000. None unless all can be read."""
    out, numbers = {}, []
    for a in answers:
        said = str(a).strip().replace(",", "").replace(" ", "").lower()
        if said in ("neat", "undiluted", "none"):
            out[a] = 1.0
        elif m := re.fullmatch(r"(?:1x)?10(?:\^|\*\*|e)?\(?([-−]\d{1,2}|⁻[⁰¹²³⁴-⁹]{1,2})\)?", said):
            out[a] = 10.0 ** -_power(m[1])
        elif (m := re.fullmatch(r"1(?::|/|in)(\d+(?:\.\d+)?)", said)) and float(m[1]) >= 1:
            out[a] = float(m[1])
        else:
            try:
                numbers.append((a, float(said)))
            except ValueError:
                return None
    if numbers:
        found = [x for _, x in numbers]
        if all(0 < x <= 1 for x in found):
            out |= {a: 1 / x for a, x in numbers}
        elif all(x <= 0 and x == int(x) and x >= -12 for x in found):
            out |= {a: 10.0 ** -x for a, x in numbers}
        elif all(x >= 1 for x in found) and max(found) >= 10:
            out |= {a: x for a, x in numbers}
        else:                               # 1, 2 and 3 may be steps of ten, or of two
            return None
    return {a: float(np.round(x, 6)) for a, x in out.items()} or None


def diluted_counts(read, variables: list[dict]) -> dict | None:
    """Colonies counted on plates of samples diluted by different amounts:
    {"count", "dilution", "volume"}, volume where a variable gives it in ml or µl."""
    dilutions = [v for v in variables if _DILUTED.search(_said(v)) and v["type"] != "date"]
    counts = [v for v in variables if is_a_plate_count(v)]
    if len(dilutions) != 1 or len(counts) != 1 or any(v["name"].lower().startswith("cfu_per_ml") for v in variables):
        return None
    d = read([dilutions[0]["name"], counts[0]["name"]])
    times = times_diluted(d[dilutions[0]["name"]].dropna().unique())
    if times is None or len(set(times.values())) < 2 or colonies(d[counts[0]["name"]])[0].notna().sum() < 3:
        return None
    volumes = [v for v in variables if v["type"] == "number" and _VOLUME.search(_said(v)) and _in_ml(v)]
    return {"count": counts[0]["name"], "dilution": dilutions[0]["name"], **({"volume": volumes[0]["name"]} if len(volumes) == 1 else {})}


def _in_ml(v: dict) -> float | None:
    m = re.search(r"(?<![a-zµμ])(ml|µl|μl|ul|microlit\w+|millilit\w+)(?![a-z])", _said(v), re.I)
    return None if not m else 1.0 if m[1].lower().startswith(("ml", "milli")) else 0.001


def colonies(s: pd.Series) -> tuple[pd.Series, pd.Series]:
    """The colonies counted, and which plates had too many to count."""
    many = s.map(lambda a: isinstance(a, str) and bool(_TOO_MANY.fullmatch(a.strip()) or re.fullmatch(r"[>≥]\s?\d+", a.strip())))
    n = pd.to_numeric(s.map(lambda a: 0 if isinstance(a, str) and re.fullmatch(r"ng|n/g|(no|nil|zero) (growth|colonies)", a.strip(), re.I) else a.replace(",", "") if isinstance(a, str) else a), errors="coerce").astype("float64")
    return n.where(n >= 0), many.fillna(False).astype(bool)


def undilute(meta: dict, df: pd.DataFrame, o: dict) -> dict:
    """Colonies in each ml of the sample, from the colonies on each plate, how
    many times over it was diluted and the volume spread on it. Only plates
    with 30 to 300 are used, where there are three or more of those: fewer say
    little, and more cannot be counted well."""
    info = {v["name"]: v for v in meta["variables"]}
    count, dilution, volume = o.get("count"), o.get("dilution"), o.get("volume") or None
    if not all(isinstance(n, str) and n in info for n in (count, dilution, *([volume] if volume else []))):
        raise Problem("Choose the colonies counted, and the variable that says how each plate was diluted.")
    times = times_diluted(df[dilution].dropna().unique())
    if times is None:
        raise Problem(f"{dilution} does not say how much each sample was diluted in a way that can be read, such as 10^-3, 1:1000 or 0.001.")
    n, many = colonies(df[count])
    if not n.notna().any():
        raise Problem(f"{count} has no counts in it.")
    low, high = COUNTABLE
    within = n.between(low, high) & ~many
    ruled = bool(within.sum() >= 3)
    per = n.where(within if ruled else ~many) * df[dilution].map(times).astype("float64")
    if volume:
        ml = pd.to_numeric(df[volume], errors="coerce") * (_in_ml(info[volume]) or 1.0)
        per = per / ml.where(ml > 0)
    name = str(o.get("into") or "CFU_per_ml")
    taken = {str(c).lower() for c in df.columns}
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,59}", name) or name.lower() in taken:
        name = next(x for x in ("CFU_per_ml", *(f"CFU_per_ml{i}" for i in range(2, 10_000))) if x.lower() not in taken)
    out = df.copy()
    out.insert(list(out.columns).index(count) + 1, name, per.astype("float64").round(6))
    left = int((n.notna() | many).sum() - per.notna().sum())
    label = ("Colonies per ml" if volume else "Colonies before dilution") + (f", from plates with {low} to {high}" if ruled else "")
    say = f"{name} made from {count}{',' if volume else ' and'} {dilution}" + (f" and {volume}." if volume else ". No variable gives the volume on each plate, so it is for that volume and not for 1 ml.")
    if left:
        say += f" {left:,} plate{'s' if left != 1 else ''} with {f'fewer than {low} colonies or more than {high}' if ruled else 'too many to count'} {'has' if left == 1 else 'have'} no value in it."
    return {"df": out, "known": {name: {"label": label, "measure": "scale"}}, "say": say}
