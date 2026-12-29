# SPDX-License-Identifier: Apache-2.0
"""The same questions asked before and after: "Start: I feel useful" and "End:
I feel useful", q1_pre and q1_post. apart() tells the question from the time,
and a_score_each() offers one score for each time, which is what a course or a
clinic asks whether it moved."""
from __future__ import annotations

import re

import pandas as pd

from .ratings import asked_twice, by_when, text_key

_THING = r"(?:[ -]?(?:(?:the|your|our|this) )?(?:test|survey|course|intervention|programme|program|training|workshop|treatment|session|op|questionnaire|assessment))?"
# How a time is written, and its place among the others.
_WORDS = [(rf"pre{_THING}|before{_THING}|baseline|base ?line|start|beginning|initial|entry|intake|admission|first|then", -1.0),
          (rf"mid{_THING}|middle|midpoint|midway|midline|during|halfway|interim", 0.5e6),
          (rf"post{_THING}|after{_THING}|end|endline|final|exit|discharge|last|now", 1e6),
          (r"follow[ -]?up|fu|later", 2e6)]
_IN_WORDS = {w: i for i, w in enumerate(("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"), 1)}
_COUNTED = r"(?P<unit>t|w|time|wave|week|wk|month|mth|day|session|visit|year|yr|round|occasion|follow[ -]?up)[ -]?(?P<n>\d{1,3})|(?P<n2>\d{1,3}|" + "|".join(_IN_WORDS) + r")[ -]?(?P<unit2>week|wk|month|mth|day|year|yr)s?(?: (?:follow[ -]?up|later|on|after))?"
_AT = "|".join(f"(?:{w})" for w, _ in _WORDS) + "|" + re.sub(r"\?P<\w+>", "?:", _COUNTED)
_FIRST = re.compile(rf"(?P<at>{_AT})(?:\s*[:;,.\-–—)\]]\s*|\s+)(?P<of>.*\w.*)", re.I)
_LAST = re.compile(rf"(?P<of>.*?\w.*?)(?:\s*[:;,.\-–—(\[]\s*|\s+)(?P<at>{_AT})[)\]]?", re.I)
_MIDDLE = re.compile(rf"(?P<of>.*\w.*?)(?:\s*[:;,.\-–—(\[]\s*|\s+)(?P<at>{_AT})(?:\s*[:;,.\-–—)\]]\s*|\s+)(?P<rest>.*\w.*)", re.I)          # BP week 4 systolic


def _place(at: str) -> tuple[str, float]:
    """The kind of time it is, and where it comes."""
    if m := re.fullmatch(_COUNTED, at, re.I):
        unit = (m["unit"] or m["unit2"]).lower()
        return {"wk": "week", "w": "week", "mth": "month", "yr": "year", "t": "time"}.get(unit, unit), float(m["n"] or _IN_WORDS.get(m["n2"].lower(), m["n2"]))
    return "", next(turn for word, turn in _WORDS if re.fullmatch(word, at, re.I))


_SAID = (lambda v: str(v.get("label") or v["name"]), lambda v: v["name"])


def _parts(v: dict, said, shape) -> tuple[str, str, str, str] | None:
    """The time and then the question, each as a key and as it is written."""
    m = shape.fullmatch(" ".join(said(v).replace("_", " ").split()))
    if not m:
        return None
    asked = " ".join([m["of"], *([m["rest"]] if shape is _MIDDLE else [])])
    return text_key(m["at"]), m["at"][:1].upper() + m["at"][1:], text_key(asked), asked


def _ways(variables: list[dict]):
    """Each way of reading all of them as a question and a time."""
    for said in _SAID:
        for shape in (_FIRST, _LAST, _MIDDLE):
            if variables and all(found := [_parts(v, said, shape) for v in variables]):
                yield said, shape, found


def _in_full(names: list[str], found: list[tuple[str, str, str, str]], fewest: int = 2) -> dict | None:
    turn, of = {key: _place(at) for key, at, _, _ in found}, {}
    for n, (key, _, question, _) in zip(names, found):
        if of.setdefault(question, {}).setdefault(key, n) != n:
            return None
    units = {u for u, _ in turn.values()} - {""}
    if any(key[0].isdigit() or key.split()[0] in _IN_WORDS for key in turn):           # after, and then 3 months later
        turn = {key: (u, 0.0 if re.fullmatch(_WORDS[2][0], key, re.I) and key.startswith(("post", "after")) else at) for key, (u, at) in turn.items()}
    if len(turn) < 2 or len(of) < fewest or len(units) > 1 or len({at for _, at in turn.values()}) < len(turn) or any(len(x) < len(turn) for x in of.values()):
        return None
    times, written = sorted(turn, key=lambda k: turn[k][1]), {key: at for key, at, _, _ in reversed(found)}
    return {"times": [written[k] for k in times], "of": {q: [x[k] for k in times] for q, x in of.items()}, "called": {q: asked for _, _, q, asked in reversed(found)}}


_IN_BRACKETS = re.compile(r"(.*\S)\s*\(([^()]+)\)")


def _dated(variables: list[dict], fewest: int) -> dict | None:
    """As apart(), for questions that end with a day, a month or a year in
    brackets, as each file put beside another is told by its name."""
    found = [_IN_BRACKETS.fullmatch(_SAID[0](v).strip()) for v in variables]
    if not found or not all(found):
        return None
    called, of = {}, {}
    for v, m in zip(variables, found):
        called.setdefault(text_key(m[1]), m[1])
        if of.setdefault(text_key(m[1]), {}).setdefault(m[2], v["name"]) != v["name"]:
            return None
    times = by_when(list(dict.fromkeys(m[2] for m in found)))
    if not times or len(of) < fewest or any(len(x) < len(times) for x in of.values()):
        return None
    return {"times": times, "of": {q: [x[t] for t in times] for q, x in of.items()}, "called": called}


def apart(variables: list[dict], fewest: int = 2) -> dict | None:
    """{"times": [Start, End], "of": {I feel useful: [name, name]}} for two or
    more questions, each asked at every one of the times, and else None. fewest: 1
    where it is known to be one thing at several times."""
    return next((whole for _, _, found in _ways(variables) if (whole := _in_full([v["name"] for v in variables], found, fewest))), None) or _dated(variables, fewest)


def again_and_again(variables: list[dict]) -> list[list[str]] | None:
    """Questions that were each asked at the same times, two or more: the
    names for each time, the earliest first."""
    if whole := apart(variables):
        return [list(names) for names in zip(*whole["of"].values())]
    if found := twice(variables):
        return [[a for a, _ in found[0]], [b for _, b in found[0]]]
    return None


def twice(variables: list[dict]) -> tuple[list[tuple[str, str]], list[str], list[str]] | None:
    """Questions that were each asked at the same two times: the names of
    each pair, the earlier first, what each question is, and what the two
    times are called."""
    if (whole := apart(variables)) and len(whole["times"]) == 2:
        return [tuple(pair) for pair in whole["of"].values()], [whole["called"][q] for q in whole["of"]], whole["times"]
    names = [v["name"] for v in variables]
    for words in ([_SAID[0](v) for v in variables], names):
        if len(set(words)) == len(words) and (found := asked_twice(words)):
            pairs, stems, times = found
            return [(names[i], names[j]) for i, j in pairs], stems, times
    return None


def one_time_only(meta: dict, variables: dict, names: list[str]) -> dict | None:
    """For the guide: every question of the start and none of the end, where a
    change is what was asked."""
    from .results import in_a_line

    these = [variables[n] for n in names if n in variables]
    if len(these) < 2:
        return None
    for said, shape, found in _ways(these):
        asked = {q for _, _, q, _ in found}
        if len({key for key, _, _, _ in found}) != 1 or len(asked) != len(these):
            continue
        every = [(v["name"], p) for v in meta["variables"] if v["type"] == these[0]["type"] and (p := _parts(v, said, shape)) and p[2] in asked]
        if whole := _in_full([n for n, _ in every], [p for _, p in every]):
            now, others = found[0][1], [t for t in whole["times"] if text_key(t) != found[0][0]]
            return {"kind": "asked_each_time", "text": f"These are {len(these)} different questions, all from one time: {now}. This compares the same question at different times, and the file has their answers from {in_a_line(others)} as well.",
                    "fills": {"measures": [q[t] for t in range(len(whole["times"])) for q in whole["of"].values()]}, "fix_label": f"Add the answers from {in_a_line(others)}"}
    return None


def _one_set_of_answers(these: list[dict]) -> bool:
    """Whether they could all be answers from the same few: 1 to 5, whoever chose which."""
    ends = []
    for v in these:
        stats, codes = v.get("stats") or {}, [float(k) for k in v.get("values") or {} if re.fullmatch(r"-?\d+(?:\.0)?", str(k)) and k not in (v.get("missing") or [])]
        if not isinstance(stats.get("min"), (int, float)):
            return False
        ends.append((min([stats["min"], *codes]), max([stats["max"], *codes])))
    low, high = min(a for a, _ in ends), max(b for _, b in ends)
    return 2 <= high - low <= 10 and all(b - a >= (high - low) / 2 for a, b in ends)


def a_score_each(files, meta: dict, goal: str, variables: dict, names: list[str]) -> dict | None:
    """For the guide: several questions at each of several times, given as if
    each were a time of its own, or as one scale."""
    from .datasets import safe_var_name
    from .results import in_a_line
    from .transforms import _against, missing_mask

    these = [variables[n] for n in names if n in variables]
    if len(these) < 4 or any(v["type"] != "number" for v in these) or not (found := apart(these)):
        return None
    times, questions = found["times"], list(found["of"].values())
    several = f"{'twice' if len(times) == 2 else f'{len(times)} times'}: {in_a_line(times)}."
    if goal == "repeated" and not _one_set_of_answers(these):
        return None                     # height and weight, each taken twice, have a line each: Change for each person
    asked = f"These are {len(questions)} questions, each asked {several}"
    if goal == "scale":
        return {"kind": "asked_each_time", "text": f"{asked} Whether answers hang together is asked of one time by itself, as the same question asked twice is bound to go with itself.",
                "fills": {"items": [q[0] for q in questions]}, "fix_label": f"Look at {times[0]} by itself"}
    frame = files.read_frame(meta, [v["name"] for v in these])
    X = pd.DataFrame({v["name"]: frame[v["name"]].mask(missing_mask(frame[v["name"]], v)).astype("float64") for v in these})
    turned = [set(_against(X[[q[t] for q in questions]])) for t in range(len(times))] if len(questions) > 2 else []
    against = [i for i, q in enumerate(questions) if turned and all(n in some for n, some in zip(q, turned))]            # at every one of the times
    called = [variables[questions[i][0]].get("label") or questions[i][0] for i in against]
    taken, each = {v["name"].lower() for v in meta["variables"]}, []
    for t, time in enumerate(times):
        into = safe_var_name(f"{time} score", taken)
        taken.add(into.lower())
        each.append({"into": into, "label": f"{time} score", "vars": [q[t] for q in questions], **({"reverse": [questions[i][t] for i in against]} if against else {})})
    return {"kind": "asked_each_time", "text": f"{asked} "
            + f"Change for each person looks at each of them by itself. If they are all about one thing, there is one figure for it as well: averaging each person's answers gives one score for each time, and those can be compared."
            + (f" {in_a_line(called)} {'runs' if len(called) == 1 else 'run'} against the rest, and would be turned round for the score." if called else "")
            + " To compare one question by itself, choose just that one, at each time.",
            "fix": {"op": "scale", "vars": [n for e in each for n in e["vars"]], "each": each}, "fix_label": "Make a score for each time", "fills": {"measures": [e["into"] for e in each]}}
