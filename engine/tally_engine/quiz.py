"""A quiz or a test kept as the answers given, with the right ones in a row
of their own: a first line whose student is KEY, as most marking programs
write it."""

import re

import pandas as pd

_KEY = re.compile(r"\W*(the )?((answer|marking|mark|test|quiz|exam|correct|scoring) ?key|key|(correct|right|model) answers?|answers|mark(ing)? scheme|solutions?)\W*", re.I)
OPTIONS = 10        # the most different answers a question to be marked has


def _plain(x) -> str:
    """An answer as it is compared: "b " is B, and 3.0 is 3."""
    if pd.isna(x):
        return ""
    if isinstance(x, float) and x.is_integer():
        x = int(x)
    return " ".join(str(x).split()).casefold()


def key_row(read, variables: list[dict], n: int) -> tuple[int, str] | None:
    """Where the key is, and the variable that says so. read(name) gives a
    variable's answers. It is looked for at the top and at the foot, in the
    variables that come first."""
    if n < 6:
        return None
    for v in variables[:6]:
        if v["type"] != "text":
            continue
        col = read(v["name"])
        for at in (0, 1, n - 1):
            if isinstance(x := col.iloc[at], str) and _KEY.fullmatch(x):
                return at, v["name"]
    return None


def questions(read, variables: list[dict], at: int, said: str) -> list[str]:
    """The variables that the key marks: a few different answers, the right
    one among them. A score, whose key is full marks, is not one. Once three
    are sure, one that everybody got right, or nobody did, is known by its
    answers being the letters the others use."""
    out, doubtful, letters = [], [], set()
    for v in variables:
        if v["name"] == said or v["type"] not in ("text", "number") or v["type"] == "text" and (v.get("stats") or {}).get("distinct", 0) > OPTIONS + 1:
            continue
        col = read(v["name"])
        right = _plain(col.iloc[at])
        if not right:
            continue
        given = col.drop(col.index[at]).dropna()
        kinds = {_plain(x) for x in given.unique()}
        if not 1 <= len(kinds) <= OPTIONS or v["type"] == "number" and not all(re.fullmatch(r"\d", k) for k in kinds | {right}):
            continue
        if len(kinds) == 1 or right not in kinds:
            doubtful.append((v["name"], kinds | {right}))
            continue
        out.append(v["name"])
        letters |= kinds
    if len(out) < 3:
        return []
    also = {n for n, kinds in doubtful if kinds <= letters}
    return [v["name"] for v in variables if v["name"] in also or v["name"] in out]


def mark(col: pd.Series, at: int) -> pd.Series:
    """1 where the answer is the key's, and 0 where it is not or there is none."""
    right = _plain(col.iloc[at])
    same = {x: float(_plain(x) == right) for x in col.dropna().unique()}
    return col.map(same).astype("float64").fillna(0.0)
