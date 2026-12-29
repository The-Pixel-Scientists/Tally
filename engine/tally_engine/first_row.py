"""Headings typed into the first row of a file started empty, as they are in
a spreadsheet: told from a first case, and made the names of the variables."""

from __future__ import annotations

import re

import pandas as pd

from . import cells, textfiles
from .datasets import Problem, name_and_label, text_key

_A_FIGURE = re.compile(r"\d")


def headings_typed(one, variables: list[dict], rows: int) -> list[str]:
    """The variables whose first case is a heading. All are still called
    var1, var2 and so on, the first row is words found nowhere under them, and
    what is under them is figures or dates, or answers given again and again.
    None where the row may well be a case. one: a variable's column by name."""
    from .quality import NO_ANSWER_TEXT

    if rows < 3 or not all(cells.OWN_NAME.match(v["name"]) for v in variables):
        return []
    filled = [v for v in variables if (v.get("stats") or {}).get("distinct")]
    if not filled or not all(v["type"] == "text" and not v.get("values") for v in filled):
        return []
    said = {v["name"]: [x.strip() if isinstance(x, str) else "" for x in one(v["name"])] for v in filled}
    heads = [typed[0] for typed in said.values()]
    if not all(textfiles._is_word(h) and text_key(h) not in NO_ANSWER_TEXT for h in heads) or len({h.casefold() for h in heads}) < len(heads):
        return []
    figures = repeated = 0
    for typed in said.values():
        under = [x for x in typed[1:] if x]
        if typed[0] in under:
            return []
        figures += not _A_FIGURE.search(typed[0]) and len(under) >= 2 and sum(bool(_A_FIGURE.search(x)) for x in under) >= 0.8 * len(under)
        repeated += len(under) >= 5 and len(set(under)) <= len(under) / 2
    return list(said) if figures or repeated >= max(1, len(said) / 2) else []


def first_row_names(meta: dict, df: pd.DataFrame, o: dict) -> dict:
    """The first case, taken out and made the names. What was under it is
    read again: with a heading among them, numbers were all taken for words."""
    from .transforms import _plural

    names = headings_typed(lambda n: df[n], meta["variables"], len(df))
    if not names:
        raise Problem("The first row does not look like headings. Double-click a heading to name its variable.")
    out, known, renamed = df.iloc[1:].reset_index(drop=True), {}, {}
    taken = {c.lower() for c in df.columns if c not in names}
    for name in names:
        out[name], told = cells._read([x if isinstance(x, str) else "" for x in out[name]])
        renamed[name], label = name_and_label(str(df[name].iloc[0]).strip(), taken)
        known[renamed[name]] = {**told, **({"label": label} if label else {})}
    return {"df": out.rename(columns=renamed), "known": known, "say": f"The first row now names the {_plural(len(names), 'variable')}, and is no longer a case."}
