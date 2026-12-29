# SPDX-License-Identifier: Apache-2.0
"""Questions where people choose all that apply, made into a tick for each
answer: the form Multiple response, Tables and every other analysis can use.

Survey tools write such a question in other ways. Microsoft Forms and
Google Forms put everything one person chose in one cell ("Email;Phone;" or
"Email, Phone"), so each mix of answers looks like an answer of its own.
SurveyMonkey and Typeform give each answer a column that holds its words, or
nothing. REDCap, KoboToolbox and LimeSurvey give each a column that says yes
or no, and only the question is lost. Whichever it was, the result here is a variable for each answer, 1 where the person
chose it and 0 where they answered and did not, and a multiple response set
of them. Someone who left the whole question blank is missing in all: nothing
says whether they saw it. The variables it came from stay as they were, and
columns of 0 and 1 are kept together as they are.
"""

from __future__ import annotations

import collections
import itertools
import json
import os
import re

import pandas as pd

from . import placed
from .amounts import _FEET, _STONES, TOLD_IN_YEARS, a_unit, multiplied
from .datasets import Problem, clean_name, code_key, missing_mask, plain_letters, safe_var_name, text_key

SEPARATORS = {";": "semicolons", "|": "bars", "\n": "new lines", ",": "commas", "/": "slashes"}
_NOT_A_THING = re.compile(r"\d|^.?$|^(yes|no|n/?a|none|other|and|or|he|she|they|him|her|them|male|female)$", re.I)
MOST = 60                       # answers to one question
ENOUGH = 2_000                  # different cells looked at to see whether they hold several answers
REST = "Another answer"
BETWEEN = (": ", " - ")         # what stands between a question and one of its answers in a label
_WHOLE = re.compile(r"^\d+$")
YES_NO = {"yes": "no", "checked": "unchecked", "selected": "not selected", "true": "false", "y": "n", "1": "0"}
# How a heading holds a question and one of its answers: LimeSurvey's "Question [answer]", REDCap's "Question (choice=answer)"
# and question___1, and KoboToolbox's question/answer.
_ASKED = tuple(re.compile(p) for p in (r"^(.+?)\s*\[([^\[\]]+)\]$", r"^(.+?)\s*\(choice=(.+)\)$", r"^(.+\?)\s*/\s*(.+)$", r"^(\S+)/([^\s/]+)$", r"^(\S+?)___(\w+)$"))
_GROUPED = re.compile(r"^[^\s?]+/[^\s/]+$")      # KoboToolbox also puts a group's name before each of its questions so
_KOBO = ({"1", "0"}, {"true", "false"})         # and writes a tick this way, but a question's answer in words


def heading_of(v: dict) -> str:
    return " ".join((v.get("label") or v["name"]).split())


def asked_in(v: dict) -> tuple[str, str] | None:
    """The question and the answer in a column's heading, or None."""
    return next((m.groups() for m in (p.match(heading_of(v)) for p in _ASKED) if m), None)


def plain_question(text: str) -> str:
    """Without what Qualtrics adds to it."""
    return re.sub(r"\s*-\s*Selected Choice$", "", text)


def named_by(answers: list[str]) -> str:
    """For a question the file does not give, as Typeform's does not."""
    return f"{', '.join(answers[:-1])} or {answers[-1]}" if len(answers) < 5 else f"{', '.join(answers[:3])} and {len(answers) - 3} more"


def says_yes(held: list[set[str]]) -> str | None:
    """The word for yes, where the columns hold nothing but it and its no,
    and somebody said no. held: what each column holds, by text_key."""
    every = set().union(*held)
    return next((yes for yes, no in YES_NO.items() if no in every and every <= {yes, no}), None)


def columns_of_yes_and_no(variables: list[dict], held: dict[str, set[str]]) -> list[tuple[str, list[str]]]:
    """Runs of variables that say yes or no to each answer of one question,
    with the question. held: what is in each variable that holds one or two
    different things, by text_key."""
    out, at = [], 0
    while at < len(variables):
        first, run = asked_in(variables[at]), []
        for v in variables[at:] if first else []:
            if (asked := asked_in(v)) is None or asked[0] != first[0]:
                break
            run.append(v)
        if run and all(_GROUPED.match(heading_of(v)) for v in run) and not any(set().union(*(held.get(v["name"]) or {"?"} for v in run[:-1] or run)) <= k for k in _KOBO):
            run = []
        names: list[str] = []
        for v in run:
            if not any(held.get(v["name"]) and set().union(*(held[n] for n in [*names, v["name"]])) <= {yes, no} for yes, no in YES_NO.items()):
                break
            names.append(v["name"])
        if len(names) > 1 and says_yes([held[n] for n in names]):
            # the words typed for Other, at the end
            out.append((first[0], names + [v["name"] for v in run[len(names):] if len(run) == len(names) + 1 and v["type"] == "text"]))
        at += max(1, len(run))
    return out


def parts_of(cell: str, sep: str) -> list[str]:
    """The answers in one cell, each once and in their order. A separator
    inside brackets belongs to the answer: "Other (bus, tram)" is one."""
    text = str(cell).strip()
    if text[:2] == '["' and text[-1:] == "]":           # as Power Automate passes on a form's answers
        try:
            found = [str(x) for x in json.loads(text)]
        except ValueError:
            found = [text]
    elif "(" not in text or text.count("(") != text.count(")"):
        found = text.split(sep)
    else:
        found, start, deep = [], 0, 0
        for at, c in enumerate(text):
            if c in "()":
                deep += 1 if c == "(" else -1
            elif c == sep and deep <= 0:
                found.append(text[start:at])
                start = at + 1
        found.append(text[start:])
    out: dict[str, str] = {}
    for x in found:
        x = " ".join(x.split())
        if x:
            out.setdefault(text_key(x), x)
    return list(out.values())


def split_cells(cells: list[str], sep: str) -> list[list[str]]:
    """Every cell's answers. Google Forms does not mark a comma that is part
    of an answer, so where one piece starts with a small letter and is never
    seen but straight after the same other piece, which is never seen
    without such a piece after it, the two are one answer: "Yes, often" and
    "Yes, sometimes". So are two capitals that are never one without the
    other in six different mixes: "Tableau, Power BI or similar"."""
    rows = [parts_of(c, sep) for c in cells]
    if sep != ",":
        return rows
    while True:
        after, before, seen = {}, {}, collections.Counter()
        for r in rows:
            keys = [text_key(x) for x in r]
            seen.update(keys)
            for i, k in enumerate(keys):
                after.setdefault(k, set()).add(keys[i + 1] if i + 1 < len(keys) else None)
                before.setdefault(k, set()).add(keys[i - 1] if i else None)
        small = {text_key(x) for r in rows for x in r if x[:1].islower()}
        big = any(x[:1].isupper() for r in rows for x in r)
        pairs = {a: to for a, to in after.items() if to <= small and all(before[b] == {a} for b in to)} if big else {}
        pairs |= {a: to for a, to in after.items() if big and len(to) == 1 and None not in to and seen[a] >= 6 and all(before[b] == {a} and seen[b] == seen[a] for b in to)}
        pairs = {a: to for a, to in pairs.items() if not to & set(pairs)}       # the last two of three first, then the first with them
        if not pairs:
            return rows
        joined = []
        for r in rows:
            out: list[str] = []
            for x in r:
                if out and text_key(x) in pairs.get(text_key(out[-1]), ()):
                    out[-1] = f"{out[-1]}, {x}"
                else:
                    out.append(x)
            joined.append(out)
        rows = joined


def _all_alone(rows: list[list[str]]) -> bool:
    """Cost; Trust where Cost and Trust are answers too, though no other two were ever given together."""
    alone = {text_key(r[0]) for r in rows if len(r) == 1}
    return len(alone) > 1 and all(text_key(x) in alone for r in rows for x in r)


def _on_their_own(rows: list[list[str]], times: list[int]) -> bool:
    """Driver/Cook where Driver and Cook are answers too: two roles, and not
    one thing with a stroke in its name, as Asian/Asian British is."""
    alone = {text_key(r[0]) for r in rows if len(r) == 1}
    pieces = collections.Counter()
    for r, n in zip(rows, times):
        for x in r if len(r) > 1 else ():
            pieces[text_key(x)] += n
    return not any(_NOT_A_THING.search(p) for p in pieces) and len(alone & set(pieces)) > 1 and sum(n for p, n in pieces.items() if p in alone) >= 0.7 * pieces.total()


def separator_in(cells: list[str], times: list[int]) -> str | None:
    if len(cells) > 2 and all(TOLD_IN_YEARS.fullmatch(c.strip()) for c in cells) and any(re.search(r";\s?0", c) for c in cells):          # 5;09 is a child of five years and nine months
        return None
    return _separator_in(cells, times)


def _separator_in(cells: list[str], times: list[int]) -> str | None:
    """What stands between the answers when these cells hold several each, or
    None when they do not. cells: the different ones; times: how many cases
    gave each. Several answers are told from a sentence, a list of places or
    a date by this: a few answers come again and again, in different mixes."""
    all_of_them = "\0".join(cells)
    if not any(s in all_of_them for s in SEPARATORS):
        return None
    if len(cells) > ENOUGH:
        best = sorted(range(len(cells)), key=lambda i: -times[i])[:ENOUGH]
        cells, times = [cells[i] for i in best], [times[i] for i in best]
    total = sum(times)
    for sep in SEPARATORS:
        rows = split_cells(cells, sep)
        several = [(r, n) for r, n in zip(rows, times) if len(r) > 1]
        if sum(n for _, n in several) < max(3, 0.1 * total):
            continue
        mixes, uses, words = collections.Counter(), collections.Counter(), {}
        for r, n in zip(rows, times):
            for x in r:
                k = text_key(x)
                mixes[k] += 1                                # the different cells it is in
                uses[k] += n
                words[k] = x
        common = [k for k in mixes if mixes[k] > 1]
        by_themselves = sep in ";|\n" and _all_alone(rows)               # then it matters less that Illness was never given with another
        if not 2 <= len(common) <= MOST or not by_themselves and sum(uses[k] for k in common) < 0.8 * sum(uses.values()):
            continue
        few = 1 if by_themselves else 2 if sep in ";|" and all(len(w.split()) <= 3 for w in words.values()) else 3
        if len({frozenset(text_key(x) for x in r) for r, _ in several}) < few or sum(len(words[k]) for k in common) > 80 * len(common):
            continue
        if sep == "/" and not _on_their_own(rows, times):
            continue
        if sep == "," and all(_WHOLE.match(words[k]) for k in mixes):
            # Codes, such as 1,3,4, and not 1,250 or 3,5 for three and a half.
            if not any(len(r) > 2 and any(len(x) < 3 for x in r[1:]) for r in rows):
                continue
        return sep
    return None


def columns_of_ticks(variables: list[dict], only: dict[str, object], full: set[str]) -> list[tuple[str, list[str]]]:
    """Runs of variables that are the answers to one question, a column
    each, with the question: they stand together, are labelled "Question:
    answer" (or "Question - answer", as Qualtrics has it), and each holds
    nothing but its own answer, or one code. A last one may hold what people
    typed for "Other". Typeform heads each column with the answer alone, so
    the question has no words but theirs. only: the one value of each variable that has just
    one, None for a variable with none. full: the variables every case has a
    value for, which boxes to tick are not."""
    def question(v: dict) -> str | None:
        label, value = v.get("label") or "", only.get(v["name"])
        for mark in BETWEEN:
            if isinstance(value, str):
                tail = f"{mark}{value}"
                if len(label) > len(tail) and text_key(label).endswith(text_key(tail)):
                    return label[: label.rstrip().casefold().rindex(mark + " ".join(value.split()[:1]).casefold())]
            elif mark in label:
                return label.rsplit(mark, 1)[0]
        return None

    def alone(v: dict) -> bool:
        return isinstance(value := only.get(v["name"]), str) and v["type"] == "text" and text_key(value) == text_key(heading_of(v))

    out, at = [], 0
    while at < len(variables):
        bare = [*itertools.takewhile(alone, variables[at:])]
        if len(bare) > 1 and not full.issuperset(v["name"] for v in bare):
            other = [v for v in variables[at + len(bare):][:1] if v["type"] == "text" and text_key(heading_of(v)).startswith("other")]
            out.append((named_by([heading_of(v) for v in bare + other]), [v["name"] for v in bare + other]))
            at += len(bare + other)
            continue
        asked, run = question(variables[at]) if variables[at]["name"] in only else None, []
        for v in variables[at:] if asked else []:
            if not any((v.get("label") or "").startswith(asked + mark) for mark in BETWEEN):
                break
            if v["name"] in only and (only[v["name"]] is None or question(v) == asked):
                run.append(v)
                continue
            if v["type"] == "text":                          # the words typed for Other, at the end
                run.append(v)
            break
        names = [v["name"] for v in run]
        if sum(only.get(n) is not None for n in names) > 1 and not full.issuperset(names):
            out.append((plain_question(asked), names))
        at += max(1, len(run) if out and out[-1][1] == names else 1)
    return out


def _in_order(rows: list[list[str]], times: list[int], uses: collections.Counter) -> list[str]:
    """The answers in the order of the question, which most survey tools
    keep within a cell; the commonest first where cells do not agree."""
    ahead: collections.Counter = collections.Counter()
    for keys, n in zip(rows, times):
        for i, a in enumerate(keys):
            for b in keys[i + 1:]:
                ahead[(a, b)] += n
    commonest = [k for k, _ in sorted(uses.items(), key=lambda x: (-x[1], x[0]))]
    against = sum(min(n, ahead[(b, a)]) for (a, b), n in ahead.items()) / 2
    if against > 0.05 * sum(ahead.values()):
        return commonest
    left, out = list(commonest), []
    while left:
        nxt = next((k for k in left if not any(ahead[(o, k)] > ahead[(k, o)] for o in left if o != k)), left[0])
        left.remove(nxt)
        out.append(nxt)
    return out


def _short(text: str, most: int) -> str:
    """The first words of a question, to begin its answers' names with."""
    words = re.sub(r"[^A-Za-z0-9]+", " ", plain_letters(str(text))).split()
    out = ""
    for w in words:
        if out and len(out) + 1 + len(w) > most:
            break
        out = f"{out}_{w}" if out else w[:most]
    return out or str(text)[:most]


# 2 adults, 3 x Tea and 1x Tea; Adult x2; Tea (2)
_SO_MANY = (re.compile(r"^(\d{1,3})\s*(?:[x×*]\s*|\s)([^\W\d].*)$", re.I), re.compile(r"^([^\W\d].*?)\s*(?:(?<=\s)[x×*]\s?|×\s?|:\s?)(\d{1,3})$", re.I), re.compile(r"^([^\W\d].*?)\s*\((\d{1,3})\)$"))
_AND = re.compile(r"\s+(?:and|[&+])\s+(?=\d)|(?<=[\d)])\s*(?:\band\b|[&+])\s+|(?<=[a-z])\s+(?=\d{1,2}\s+[a-z])", re.I)         # 2 adults and 1 child, 2 adults 1 child
_NO_THING = re.compile(r"(jan|feb|mar|apr|may|june?|july?|aug|sept?|oct|nov|dec)[a-z]*(\s.*)?|(st|nd|rd|th|am|pm|to|or)\b.*", re.I)
_MOST_THINGS = 40


def _one_of(thing: str) -> str:
    """adult for Adults, child for children: what a thing counted is known by."""
    k = text_key(thing)
    k = re.sub(r"(?<![a-z])children(?![a-z])", "child", re.sub(r"(?<![a-z])people(?![a-z])", "person", k))
    return re.sub(r"(?<=[a-z]{2}[^s\W])s$", "", re.sub(r"(?<=[a-z]{2})(ies)$", "y", k))


def _pieces(cell: str) -> list[str]:
    """What a cell lists, apart: a comma inside brackets belongs to its answer."""
    parts = re.split(r"[,;|\n](?![^()]*\))", cell)
    return [x for p in parts for q in (_AND.split(p) if "(" not in p or _SO_MANY[0].match(p.strip()) else [p]) if (x := " ".join(q.split()).strip(" ."))]


def so_many(cells: list[str]) -> tuple[dict[str, dict[str, int]], dict[str, str]] | None:
    """How many of each thing every cell says, where cells say how many of
    several things: "2 adults, 1 child", "Adult x2, Child x1" or "1x Tea +
    2x Cake". By cell, then by thing; and what each thing is called. None
    where they do not, or where nothing is ever there in two amounts."""
    if not any(c.isdigit() for cell in cells[:50] for c in cell) or multiplied(cells) or sum(bool(_FEET.match(c.strip()) or _STONES.match(c.strip())) for c in cells[:50]) > len(cells[:50]) / 2:          # 30 x 40 x 15cm is one parcel, and 5 ft, 10 in one height
        return None
    held: dict[str, dict[str, int]] = {}
    called: dict[str, collections.Counter] = {}
    counted = bare = several = times = 0
    for cell in cells[:ENOUGH]:
        here: dict[str, int] = {}
        for piece in _pieces(cell):
            m = next((m for way in _SO_MANY if (m := way.match(piece))), None)
            n, thing = (int(m[1]), m[2]) if m and m[1].isdigit() else (int(m[2]), m[1]) if m else (1, piece)
            if _NO_THING.fullmatch(thing) or m and a_unit(thing):                # 3 March; 2 years, 3 months
                return None
            counted, bare, times = counted + bool(m), bare + (not m), times + bool(re.search(r"[x×*(]\s?\d|\d\s?[x×*]", piece))
            k = _one_of(thing)
            here[k] = here.get(k, 0) + n
            called.setdefault(k, collections.Counter())[" ".join(thing.split())] += 1 + (n > 1) * len(cells)        # as it is written of more than one
        held[cell] = here
        several += len(here) > 1
    if not 2 <= len(called) <= _MOST_THINGS or several < (1 if times >= counted else 2) or counted < 2 * bare:
        return None
    amounts = {k: {h[k] for h in held.values() if k in h} for k in called}
    uses = [sum(k in h for h in held.values()) for k in called]
    if (all(len(a) == 1 for a in amounts.values())
            or times < counted and sum(n for n in uses if n > 1) < 0.7 * sum(uses)):
        return None
    return held, {k: c.most_common(1)[0][0] for k, c in called.items()}


def _count_each(name: str, v: dict, text: pd.Series, found, taken: set[str], out: pd.DataFrame, known: dict) -> str:
    """A number for each thing the cells count, nought where a cell says nothing of it, and one for all of them."""
    held, called = found
    asked = str(v.get("label") or name).rstrip(" :.")
    given = text.map({c: bool(h) for c, h in held.items()}).eq(True)
    most = sorted(called, key=lambda k: -sum(k in h for h in held.values()))
    for k in most:
        new = safe_var_name(f"{_short(name, 32)}_{_short(called[k], 26)}", taken)
        out[new] = text.map({c: float(h.get(k, 0)) for c, h in held.items()}).astype("float64").where(given)
        known[new] = {"label": clean_name(f"{asked}: {called[k]}", 400), "measure": "scale"}
    new = safe_var_name(f"{_short(name, 32)}_in_all", taken)
    out[new] = text.map({c: float(sum(h.values())) for c, h in held.items()}).astype("float64").where(given)
    known[new] = {"label": clean_name(f"{asked}: in all", 400), "measure": "scale"}
    blank = int((~given).sum())
    return (f"“{clean_name(asked, 80)}” now has {len(most):,} numbers, for {' and '.join([', '.join(called[k] for k in most[:-1]), called[most[-1]]]) if len(most) <= 6 else ', '.join(called[k] for k in most[:6]) + ' and more'}, and one for all of them together."
            + (f" {blank:,} {'case' if blank == 1 else 'cases'} with no answer {'is' if blank == 1 else 'are'} missing in all of them." if blank else ""))


def made_already(meta: dict, v: dict) -> list[str]:
    """The ticks made from its cells before."""
    asked, here = clean_name(v.get("label") or v["name"], 200), {x["name"] for x in meta["variables"]}
    return next((there for s in meta.get("sets") or [] if s.get("label") == asked and v["name"] not in s["vars"] and (there := [n for n in s["vars"] if n in here])), [])


def split_answers(meta: dict, df: pd.DataFrame, o: dict) -> dict:
    """Make the ticks. o: vars, text variables with several answers in a
    cell, and sep, what stands between them (worked out when not said);
    or groups, lists of variables that are the answers to one question each;
    and rare, false to give an answer only one person gave a variable of its
    own rather than putting all of those together."""
    info = {v["name"]: v for v in meta["variables"]}

    def there(names) -> list[str]:
        names = [n for n in names if isinstance(n, str)] if isinstance(names, list) else []
        gone = next((n for n in names if n not in info or n not in df.columns), None)
        if gone:
            raise Problem(f"There is no variable called {gone}.")
        return list(dict.fromkeys(names))
    jobs = [(g, None) for g in (there(g) for g in (o.get("groups") if isinstance(o.get("groups"), list) else [])) if g]
    jobs += [([n], n) for n in there(o.get("vars"))]
    if not jobs:
        raise Problem("Choose a question where people could choose several answers.")
    sep = o.get("sep") if o.get("sep") in SEPARATORS else None
    out, known, sets, said = df.copy(), {}, list(meta.get("sets") or []), []
    taken = {n.lower() for n in info} | {s["name"].lower() for s in sets}
    for names, cell in jobs:
        if cell:
            v = info[cell]
            if v["type"] != "text":
                raise Problem(f"{cell} does not hold text, so there is no more than one answer in a cell.")
            text = df[cell].mask(missing_mask(df[cell], v)).map(lambda x: str(x).strip(), na_action="ignore")
            text = text.where(text != "")
            counts = text.value_counts()
            cells, times = list(counts.index), [int(n) for n in counts]
            if o.get("sep") in (None, "auto") and (order := placed.in_an_order(cells, times)):
                said.append(placed.place_each(cell, v, text, order, _short, taken, out, known))
                continue
            if o.get("sep") in (None, "auto") and len(cells) <= ENOUGH and (found := so_many(cells)):
                said.append(_count_each(cell, v, text, found, taken, out, known))
                continue
            by = sep or separator_in(cells, times)
            if by is None and any(c[:2] == '["' for c in cells):
                by = ","
            if by is None:
                raise Problem(f"The answers to {cell} do not look like several in one cell. If they are, say what stands between them.")
            rows = split_cells(cells, by)
            if not any(len(r) > 1 for r in rows):
                raise Problem(f"No answer to {cell} has {SEPARATORS[by]} in it.")
            question, base = v.get("label") or cell, cell
            spelt: dict[str, collections.Counter] = {}
            for r, n in zip(rows, times):
                for x in r:
                    spelt.setdefault(text_key(x), collections.Counter())[x] += n
            uses = collections.Counter({k: sum(c.values()) for k, c in spelt.items()})
            keyed = [[text_key(x) for x in r] for r in rows]
            once = {k for k, n in uses.items() if n == 1}
            put_together = once if o.get("rare") is not False and len(once) > 1 and len(once) < len(uses) else set()
            order = [k for k in _in_order(keyed, times, uses) if k not in put_together]
            if len(order) > MOST:
                raise Problem(f"{cell} holds {len(order):,} different answers, and a tick is made for up to {MOST}. If people typed their own words, sort them into categories instead (Data, Change, Sort answers).")
            has = {c: set(k) for c, k in zip(cells, keyed)}
            answered = text.map({c: bool(k) for c, k in has.items()}).eq(True)
            ticks = [(spelt[k].most_common(1)[0][0], text.map({c: k in s for c, s in has.items()}).eq(True)) for k in order]
            if put_together:
                ticks.append((REST, text.map({c: bool(s & put_together) for c, s in has.items()}).eq(True)))
        else:
            clean = {n: df[n].mask(missing_mask(df[n], info[n])) for n in names}
            columns = {n: s.notna() & (s.map(lambda x: str(x).strip(), na_action="ignore") != "") for n, s in clean.items()}
            answered = pd.concat(columns, axis=1).any(axis=1)
            keyed = {n: s.map(lambda x: text_key(code_key(x) if info[n]["type"] == "number" else str(x)), na_action="ignore") for n, s in clean.items()}
            asked = [asked_in(info[n]) for n in names]
            labels = [heading_of(info[n]) for n in names]
            if all(asked) and len({a[0] for a in asked}) == 1:
                question, answers = asked[0][0], [a[1] for a in asked]
            else:
                start = os.path.commonprefix(labels) if len(labels) > 1 else ""
                mark = max(BETWEEN, key=start.rfind)
                question = start[: start.rfind(mark)] if mark in start else ""
                answers = [label[len(question) + len(mark):] if question else label for label in labels]
            held = [set(k.dropna().unique()) - {""} for k in keyed.values()]
            own = all(h <= {text_key(a)} for h, a in zip(held[:-1], answers))       # "Yes", "No" and "Not sure" can be the answers themselves
            yes = None if own or len(names) < 2 else says_yes(held) or (says_yes(held[:-1]) if len(names) > 2 else None)
            said_so = {n: answered for n in names}
            if yes:                         # each says yes or no; the last may hold words typed for Other
                for h, (n, k) in zip(held, keyed.items()):
                    if h <= {yes, YES_NO[yes]}:
                        said_so[n] = columns[n]                 # left empty is no answer to this one
                        columns[n] = k.eq(yes).fillna(False)
                    else:
                        columns[n] = columns[n] & ~k.eq(YES_NO[yes]).fillna(False)
            question = plain_question(question) or named_by(answers)
            ticks = [(label, columns[n]) for n, label in zip(names, answers)]
            base, put_together = names[0], set()
            if yes and all(info[n]["type"] == "number" for n in names):
                for n, label in zip(names, answers):
                    v = info[n]
                    known[n] = {**v, "label": v.get("label") if label.isdigit() else clean_name(label, 400), "values": v.get("values") or {"0": "Not chosen", "1": "Chosen"}, "measure": "nominal"}
                sets.append({"name": safe_var_name(f"{_short(names[0], 32)}_ticks", taken), "label": clean_name(question, 200), "kind": "dichotomy", "vars": names, "counted": 1})
                said.append(f"“{clean_name(question, 80)}” is kept together as one question with {len(names):,} answers, ready for Multiple response.")
                continue
        short = _short(base, 32)
        made = []
        for at, (label, ticked) in enumerate(ticks):
            name = safe_var_name(f"{short}_{_short(label, 26)}" if cell else f"{names[at][:52]}_tick", taken)
            out[name] = ticked.astype("float64").where(answered if cell else said_so[names[at]])
            known[name] = {"label": clean_name(label, 400), "values": {"0": "Not chosen", "1": "Chosen"}, "measure": "nominal"}
            made.append(name)
        if len(made) > 1:
            sets.append({"name": safe_var_name(f"{short}_ticks", taken), "label": clean_name(question, 200), "kind": "dichotomy", "vars": made, "counted": 1})
        blank = int((~answered).sum())
        said.append(f"“{clean_name(question, 80)}” now has a tick for each of {len(made):,} answers, ready for Multiple response."
                    + (f" {len(put_together):,} answers that one person each gave are together as “{REST}”." if put_together else "")
                    + (f" {blank:,} {'case' if blank == 1 else 'cases'} with no answer {'is' if blank == 1 else 'are'} missing in all of them." if blank else ""))
    meta["sets"] = sets
    return {"df": out, "known": known, "say": " ".join(said)}
