"""The short Python shown under a result: the method in a few lines of
pandas, SciPy and statsmodels, for someone reading along. It is not the
script that repeats a result exactly (../replay.py), so whatever a sketch
leaves out it has to say. Each analysis writes its own lines in res.code;
what every analysis shares is done here."""

from __future__ import annotations

import re

from . import plain_code

EXACT = '# "Copy script" on the result has the full script, which repeats it exactly.'


def literal(v) -> str:
    """A category's code as it is written in the sketch."""
    return repr(v.strftime("%Y-%m-%d") if hasattr(v, "strftime") else plain_code(v))


def target(values, chosen) -> str:
    """The code of the category an analysis counted as the event. chosen: which cases had it."""
    return literal(values[chosen].iloc[0])


def terms(covs: list[str], factors: list[str]) -> str:
    """The predictors of a model as a formula has them."""
    return " + ".join(covs + [f"C({x})" for x in factors])


def clustered(cluster: str | None) -> str:
    """What .fit() takes for standard errors clustered by a variable."""
    return f"cov_type='cluster', cov_kwds={{'groups': pd.factorize(d[{cluster!r}])[0]}}" if cluster else ""


def weight_lines(ctx) -> list[str]:
    """The weight, as every analysis reads it: cases without one are set
    aside, and a frequency weight repeats a case."""
    if not ctx.weight:
        return []
    keep = f"df = df[df[{ctx.weight!r}] > 0]  # cases without a weight are left out"
    if ctx.counted:
        return [keep, f"df = df.loc[df.index.repeat(df[{ctx.weight!r}].astype(int))].reset_index(drop=True)  # each case as many times as its weight says"]
    return [keep, f"w = df[{ctx.weight!r}]  # the weight"]


def finish(proc, ctx, slots: dict, without: list[str], code: str) -> str:
    """The sketch as it is shown: the weight's line only where the weight is
    used, and a note of what the lines leave out. without: what the analysis
    itself says it left out."""
    if ctx is None or not code:
        return code
    shared = weight_lines(ctx)
    own = code
    for opening in ctx.shared.get("openings", []):           # the analysis's own lines are those after code_intro's
        if code.startswith(opening):
            own = code[len(opening):]
            break
    bare = re.sub(r"#.*|'[^'\n]*'", "", own)               # without its comments and names
    missing = list(without)
    uses_w = re.search(r"\bw\b", bare) and not re.search(r"^\s*w = ", own, re.M)
    if ctx.weighted and not (uses_w or re.search(rf"\b{re.escape(ctx.weight)}\b", own)):
        code = code.replace(shared[-1] + "\n", "")
        if proc.weights == "survey":
            missing.insert(0, f"the weight ({ctx.weight})")
    if ctx.complex and proc.weights == "survey":
        missing.append("the sample's strata and clusters")
    named = set(re.findall(r"[A-Za-z_]\w*", own))
    left = [n for n in dict.fromkeys(n for box in slots.values() for n in box) if n not in named]
    if left:
        missing.append(", ".join(left[:6]) + (f" and {len(left) - 6} more" if len(left) > 6 else ""))
    if missing:
        code = code.rstrip("\n") + f"\n\n# Not in these lines: {'; '.join(missing)}.\n{EXACT}\n"
    return code
