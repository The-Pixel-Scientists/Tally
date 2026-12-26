# SPDX-License-Identifier: Apache-2.0
"""A question with one answer each, spread over a variable for each answer:
a form where people tick one box, typed up with a column a box, or a file
made for a model, with region_north and region_south of 0 and 1.

It is told from "choose all that apply" by what is in it: nobody has two,
and all but a few have one. Put together it is one variable of words, which
a table can count and a test can compare groups by. The variables it came
from stay as they were.
"""

from __future__ import annotations

import itertools
import re

import numpy as np
import pandas as pd

from .datasets import Problem, clean_name, code_key, missing_mask, safe_var_name, text_key
from .ticks import BETWEEN, YES_NO, named_by, asked_in, heading_of, plain_question

LEAST = 10                      # cases, from which it is no accident that nobody has two
NEARLY = 0.95                   # of the cases, how many have to have one
MOST = 60
HEAD = 200                      # cases looked at first
_MARKS = {"x", "✓", "✔", "☑", "☒", "✗", "✘", "tick", "ticked", "checked", "selected", "•", "●", "/", "*", *YES_NO}
_KNOWN = {"Sex": ({"male", "female", "other"}, {"m", "f"}, {"men", "women"}, {"boy", "girl"}), "Result": ({"w", "d", "l"}, {"win", "draw", "loss"}, {"won", "drawn", "lost"})}
_APART = re.compile(r"[_.]+")


def question_and_answer(v: dict) -> tuple[str, str]:
    """What a heading asks and which answer the column is for, where it says
    both. The question is empty where the heading is the answer alone, or a
    name such as region_north, which says where it divides only beside others."""
    if both := asked_in(v):
        return both
    said = heading_of(v)
    for mark in BETWEEN:
        if mark in said:
            asked, answer = said.rsplit(mark, 1)
            return plain_question(asked), answer
    return "", said


def _begins(v: dict) -> str:
    """region, for region_north and region_south_east."""
    said = heading_of(v)
    return _APART.split(said)[0].lower() if " " not in said and _APART.search(said.strip("_.")) else ""


def what_it_is(answers: list[str]) -> str:
    """A name for a question that the file does not give."""
    said = {text_key(a) for a in answers}
    for name, known in _KNOWN.items():
        if any(said <= k for k in known):
            return name
    return named_by(answers)


def told_apart(variables: list[dict]) -> tuple[str, list[str]]:
    """The question that these variables share, and the answer each is for."""
    both = [question_and_answer(v) for v in variables]
    if both[0][0] and len({q for q, _ in both}) == 1:
        return both[0][0], [a for _, a in both]
    said = [heading_of(v) for v in variables]
    if all(map(_begins, variables)):
        parts = [_APART.split(s) for s in said]
        same = 0
        while all(len(p) > same + 1 for p in parts) and len({p[same].lower() for p in parts}) == 1:
            same += 1
        if same:
            return "_".join(parts[0][:same]), [" ".join(p[same:]).strip() for p in parts]
    return "", said


def chosen(s: pd.Series, v: dict) -> pd.Series | None:
    """Where a column says that its answer was chosen, or None for a column
    that is no tick: it holds a mark or its own answer and gaps, or a yes and
    a no."""
    if v.get("missing") or v.get("missing_range"):
        s = s.mask(missing_mask(s, v))
    if v["type"] == "number" and (some := s.to_numpy(dtype="float64", na_value=np.nan)) is not None and np.isin(some[~np.isnan(some)], (0.0, 1.0)).all():
        return pd.Series(some == 1, index=s.index)
    held = [x for x in s.dropna().unique()]
    if not held:                                # a box that nobody ticked
        return pd.Series(False, index=s.index)
    if len(held) > 2:
        return None
    key = {x: text_key(code_key(x) if v["type"] == "number" else str(x)) for x in held}
    said = set(key.values()) - {""}
    if len(said) == 1:
        one = next(iter(said))
        if one in YES_NO.values():              # an answer that nobody gave
            return pd.Series(False, index=s.index)
        if one not in _MARKS and one not in (text_key(question_and_answer(v)[1]), text_key(heading_of(v))):
            return None
        return s.isin([x for x, k in key.items() if k == one])
    yes = next((yes for yes, no in YES_NO.items() if said == {yes, no}), None)
    return None if yes is None else s.isin([x for x, k in key.items() if k == yes])


def glance(s: pd.Series, v: dict) -> tuple[int, np.ndarray] | None:
    """How many cases chose this answer and which of the first ones did, kept
    of every variable in turn: enough to pass over nearly all of them
    without reading any again."""
    got = chosen(s, v)
    if got is None:
        return None
    got = got.to_numpy()
    return int(got.sum()), got[:HEAD].copy()


def spread(variables: list[dict], seen: dict[str, tuple[int, np.ndarray] | None], rows: int, read) -> list[tuple[str, list[str]]]:
    """Runs of variables that are one answer each to a question with one
    answer, with the question. seen: the glance at each variable that may be
    a tick. read: gives the values of one."""
    out, at = [], 0
    ticks: dict[str, np.ndarray] = {}

    def tick(v: dict) -> np.ndarray:
        if v["name"] not in ticks:
            ticks[v["name"]] = chosen(read(v["name"]), v).to_numpy()
        return ticks[v["name"]]

    def may_be(v: dict) -> bool:
        there = seen.get(v["name"])
        return there is not None and there[0] < rows and (there[0] > 0 or bool(_begins(v) or question_and_answer(v)[0]))

    while at < len(variables):
        first = variables[at]
        if not all(map(may_be, variables[at : at + 2])) or at + 1 == len(variables):
            at += 1                             # nothing beside it to go with
            continue
        asked, begins = question_and_answer(first)[0], _begins(first)
        # Two headings by themselves, such as Car and Bus, could be each other's opposite by chance in a short file
        enough = lambda run: sum(seen[v["name"]][0] > 0 for v in run) > 1 and rows >= max(3 * len(run), LEAST if asked or begins or len(run) > 2 else 2 * LEAST)  # noqa: B023 (used in this turn only)
        if asked:                               # the headings say where the question ends
            of = [*itertools.takewhile(lambda v: question_and_answer(v)[0] == asked, variables[at:])]
            run = [v for v in of if may_be(v)]
            if len(of) > MOST or len(run) < len(of) - 1 or not enough(run) or not NEARLY <= sum(seen[v["name"]][0] for v in run) / rows <= 2 - NEARLY:
                run = []
        else:                                   # and here it ends where everybody has an answer, or somebody would have two
            of, run, total, head = [first], [], 0, None
            for v in variables[at : at + MOST]:
                if question_and_answer(v)[0] or _begins(v) != begins or not may_be(v):
                    break
                here, some = seen[v["name"]]
                if total + here > rows or head is not None and (head & some).any():
                    break
                run.append(v)
                total, head = total + here, some if head is None else head | some
                if total == rows:
                    break
            if total < NEARLY * rows:
                run = []
            count = None
            for k, v in enumerate(run):         # looked at in every case, now that it may be one
                if count is not None and (count & tick(v)).any():
                    run = run[:k]
                    break
                count = tick(v) if count is None else count | tick(v)
        if run and enough(run) and (sum(tick(v).astype("int64") for v in run) == 1).mean() >= NEARLY:
            out.append((told_apart(run)[0], [v["name"] for v in run]))
            at += len(of if asked else run)
        else:
            at += len(of) if asked else 1
    return out


def with_two(variables: list[dict], names: list[str], read) -> int:
    """How many cases have more than one of these answers."""
    info = {v["name"]: v for v in variables}
    return int((sum(chosen(read(n), info[n]).astype("int64") for n in names) > 1).sum())


def said_already(variables: list[dict], names: list[str], read) -> str | None:
    """The variable that says the same, if one does: what the ticks were
    made from, or what was made from them."""
    info = {v["name"]: v for v in variables}
    answers = {text_key(a) for n, a in zip(names, told_apart([info[n] for n in names])[1]) if (got := chosen(read(n), info[n])) is not None and got.any()}
    for v in variables:
        if v["name"] in names or v["type"] == "date" or v.get("measure") == "scale":
            continue
        labels = {text_key(x) for x in (v.get("values") or {}).values()}
        if answers <= labels:
            return v["name"]
        s = read(v["name"])
        if s.nunique() <= 2 * len(names) and answers <= {text_key(code_key(x) if v["type"] == "number" else str(x)) for x in s.dropna().unique()}:
            return v["name"]
    return None


def one_choice(meta: dict, df: pd.DataFrame, o: dict) -> dict:
    """Put each group of ticks together as one variable. o: groups, lists of
    variables that are the answers to one question each, or vars, one such
    list; and into, a name for the variable made from vars."""
    info = {v["name"]: v for v in meta["variables"]}
    groups = o.get("groups") if isinstance(o.get("groups"), list) else [o.get("vars")]
    groups = [list(dict.fromkeys(n for n in g if isinstance(n, str))) for g in groups if isinstance(g, list)]
    if not groups or any(len(g) < 2 for g in groups):
        raise Problem("Choose the variables that are the answers to one question, two or more of them.")
    if gone := next((n for g in groups for n in g if n not in info or n not in df.columns), None):
        raise Problem(f"There is no variable called {gone}.")
    out, known, said = df.copy(), {}, []
    taken = {n.lower() for n in info}
    for names in groups:
        asked, answers = told_apart([info[n] for n in names])
        answers = [clean_name(a, 200) for a in answers]
        marks = []
        for n in names:
            got = chosen(df[n], info[n])
            if got is None:
                raise Problem(f"{n} does not say only whether an answer was chosen, with a tick, 1 and 0 or yes and no.")
            marks.append(got.to_numpy())
        grid = np.column_stack(marks)
        how_many = grid.sum(axis=1)
        if (how_many > 1).mean() > 1 - NEARLY:
            raise Problem(f"{int((how_many > 1).sum()):,} cases have more than one of these answers, so one variable cannot hold them. Keep them as a question with several answers instead.")
        made = pd.Series(pd.NA, index=df.index, dtype="str")
        for answer, got in zip(answers, marks):
            made[got & (how_many == 1)] = answer
        given = str(o.get("into") or "").strip() if len(groups) == 1 else ""
        new = safe_var_name(given or asked or what_it_is(answers), taken)
        out.insert(list(out.columns).index(names[-1]) + 1, new, made)
        known[new] = {"label": clean_name(asked or what_it_is(answers), 400), "measure": "nominal"}
        none, several = int((how_many == 0).sum()), int((how_many > 1).sum())
        said.append(f"{new} says which of the {len(names):,} answers each case has."
                    + (f" {none:,} with none {'is' if none == 1 else 'are'} missing." if none else "")
                    + (f" {several:,} with more than one {'is' if several == 1 else 'are'} missing{' too' if none else ''}." if several else ""))
    return {"df": out, "known": known, "say": " ".join(said)}
