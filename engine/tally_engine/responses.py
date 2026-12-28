"""Which rows of a survey's own export are not somebody's whole answers: the
ones its maker left while trying it out, and those that stopped part way."""

from __future__ import annotations

import re

import pandas as pd

from .datasets import apply_missing
from .expressions import FormulaError, mask, names_used
from .published import only

# What Qualtrics, SmartSurvey, Alchemer, Typeform, LimeSurvey and Prolific put beside the questions
_OF_A_SURVEY = re.compile(r"response ?(?:id|type|status)|respondent ?(?:id)?|user ?id|duration \(in seconds\)|time taken.*|progress|finished|recorded ?date|(?:start|end|submit|submitted|started|completed) ?(?:date|time|at)(?: \(utc\))?|"
                          r"date (?:submitted|started)|time started|ip ?address|network id|submission ?id|participant ?id|completion ?code|total ?approvals|(?:reviewed|archived) ?at|distribution ?channel|collector(?: ?id)?|last ?page|start ?language|survey ?(?:id|link)", re.I)
_HOW_IT_CAME = re.compile(r"(?:response )?(?:status|type)|distribution ?channel|completion(?: status)?", re.I)
_A_TRIAL = re.compile(r"survey (?:preview|test)|preview|test(?: data| response)?|spam(?: status)?", re.I)
_PART_WAY = re.compile(r"partial(?:ly complete[d]?)?|in ?complete|unfinished|not (?:finished|completed?)|abandoned|started|in progress|dropped out|returned|timed[- ]?out|rejected|screened out", re.I)
_ALL_OF_IT = re.compile(r"(?:fully )?complete[d]?|finished|submitted|approved|awaiting review", re.I)


# LimeSurvey heads a column by its code and the words both: submitdate. Date submitted
_CODE_AND_WORDS = re.compile(r"[a-z]\w*\.\s+(\S.*)", re.I)
_SENT_IN = re.compile(r"(?:date )?submitted|submit ?date|date submitted", re.I)


def said(v: dict) -> str:
    words = " ".join(str(v.get("label") or v["name"]).replace("_", " ").split())
    return m[1] if (m := _CODE_AND_WORDS.fullmatch(words)) else words


def not_whole(df, meta: dict, variables: list[dict]) -> dict:
    """The rows left while trying a survey out ("trial") and those that stopped
    part way ("part"): the variable that says so, how many, and the condition
    that leaves them out."""
    if sum(bool(_OF_A_SURVEY.fullmatch(h)) for v in variables for h in {said(v), v["name"].replace("_", " ")}) < 3:
        return {}
    now, found = (meta.get("filter") or {}).get("expr"), {}
    left = pd.Series(True, index=range(len(df)))
    if now:
        try:
            left = mask(now, apply_missing(pd.DataFrame({n: df.one(n) for n in names_used(now)}), meta))
        except (FormulaError, KeyError):            # a filter that names what has gone is told of elsewhere
            return {}

    def told(kind: str, v: dict, these, keep: str, how: str) -> None:
        rows = int((these.to_numpy(bool) & left.to_numpy(bool)).sum())              # of those not left out already
        if rows and rows < len(df) / 2 and kind not in found:
            found[kind] = {"name": v["name"], "cases": rows, "note": how, "expr": f"({now}) and {keep}" if now else keep}

    for v in variables:
        few = (v.get("stats") or {}).get("distinct", 0) <= 12
        if v["type"] == "text" and few and _HOW_IT_CAME.fullmatch(said(v)):
            counts = df.one(v["name"]).value_counts()
            for kind, words in (("trial", _A_TRIAL), ("part", _PART_WAY)):
                these = {str(w) for w in counts.index if words.fullmatch(str(w).strip())}
                if these and (kind == "trial" or any(_ALL_OF_IT.fullmatch(str(w).strip()) for w in counts.index)):
                    told(kind, v, df.one(v["name"]).isin(list(these)), only({v["name"]: these}, False), ", ".join(f"“{w}”" for w in sorted(these)))
        elif v["type"] == "number" and said(v).casefold() == "finished" and set(df.one(v["name"]).dropna().unique()) == {0, 1}:
            told("part", v, df.one(v["name"]) == 0, f"{v['name']} = 1", "not finished")
    if "part" not in found and (v := next((v for v in variables if v["type"] == "date" and _SENT_IN.fullmatch(said(v))), None)) and any(re.fullmatch("last ?page", said(w), re.I) for w in variables):
        told("part", v, df.one(v["name"]).isna(), f"not missing({v['name']})", "never sent in")
    if "part" not in found and (v := next((v for v in variables if v["type"] == "number" and said(v).casefold() == "progress"), None)):
        far = df.one(v["name"]).dropna()
        if len(far) and far.max() == 100 and far.min() >= 0:
            told("part", v, df.one(v["name"]) < 100, f"{v['name']} = 100", "below 100")
    return found
