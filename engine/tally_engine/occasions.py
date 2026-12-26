# SPDX-License-Identifier: Apache-2.0
"""The same questions asked before and after: "Start: I feel useful" and "End:
I feel useful", q1_pre and q1_post. apart() tells the question from the time,
and a_score_each() offers one score for each time, which is what a course or a
clinic asks whether it moved."""
from __future__ import annotations

import re

import pandas as pd

from .ratings import text_key

_THING = r"(?:[ -]?(?:test|survey|course|intervention|programme|program|training|workshop|treatment|session|op|questionnaire|assessment))?"
# How a time is written, and its place among the others.
_WORDS = [(rf"pre{_THING}|before{_THING}|baseline|base ?line|start|beginning|initial|entry|intake|admission|first|then", -1.0),
          (rf"mid{_THING}|middle|midpoint|midway|midline|during|halfway|interim", 0.5e6),
          (rf"post{_THING}|after{_THING}|end|endline|final|exit|discharge|last|now", 1e6),
          (r"follow[ -]?up|fu", 2e6)]
_COUNTED = r"(?P<unit>t|w|time|wave|week|wk|month|mth|day|session|visit|year|yr|round|occasion|follow[ -]?up)[ -]?(?P<n>\d{1,3})|(?P<n2>\d{1,3})[ -]?(?P<unit2>week|wk|month|mth|day|year|yr)s?(?: follow[ -]?up)?"
_AT = "|".join(f"(?:{w})" for w, _ in _WORDS) + "|" + re.sub(r"\?P<\w+>", "?:", _COUNTED)
_FIRST = re.compile(rf"(?P<at>{_AT})(?:\s*[:;,.\-–—)\]]\s*|\s+)(?P<of>.*\w.*)", re.I)
_LAST = re.compile(rf"(?P<of>.*\w.*?)(?:\s*[:;,.\-–—(\[]\s*|\s+)(?P<at>{_AT})[)\]]?", re.I)


def _place(at: str) -> tuple[str, float]:
    """The kind of time it is, and where it comes."""
    if m := re.fullmatch(_COUNTED, at, re.I):
        unit = (m["unit"] or m["unit2"]).lower()
        return {"wk": "week", "w": "week", "mth": "month", "yr": "year", "t": "time"}.get(unit, unit), float(m["n"] or m["n2"])
    return "", next(turn for word, turn in _WORDS if re.fullmatch(word, at, re.I))


def apart(variables: list[dict]) -> dict | None:
    """{"times": [Start, End], "of": {I feel useful: [name, name]}} for two or
    more questions, each asked at every one of the times, and else None."""
    for said in (lambda v: str(v.get("label") or v["name"]), lambda v: v["name"]):
        words = [" ".join(said(v).replace("_", " ").split()) for v in variables]
        for shape in (_FIRST, _LAST):
            found = [shape.fullmatch(w) for w in words]
            if not found or not all(found):
                continue
            as_written, turn, of = {}, {}, {}
            for v, m in zip(variables, found):
                key, question = text_key(m["at"]), text_key(m["of"])
                as_written.setdefault(key, m["at"][:1].upper() + m["at"][1:])
                turn[key] = _place(m["at"])
                if key in of.setdefault(question, {}):
                    break
                of[question][key] = v["name"]
            else:
                units = {u for u, _ in turn.values()} - {""}
                if len(turn) >= 2 and len(of) >= 2 and len(units) <= 1 and len({at for _, at in turn.values()}) == len(turn) and all(len(x) == len(turn) for x in of.values()):
                    times = sorted(turn, key=lambda k: turn[k][1])
                    return {"times": [as_written[k] for k in times], "of": {q: [x[k] for k in times] for q, x in of.items()}}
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
    asked = f"These are {len(questions)} questions, each asked {'twice' if len(times) == 2 else f'{len(times)} times'}: {in_a_line(times)}."
    if goal == "scale":
        return {"kind": "asked_each_time", "text": f"{asked} Whether answers hang together is asked of one time by itself, as the same question asked twice is bound to go with itself.",
                "fills": {"items": [q[0] for q in questions]}, "fix_label": f"Look at {times[0]} by itself"}
    if not _one_set_of_answers(these):                                    # height and weight, each taken twice
        return None
    frame = files.read_frame(meta, [v["name"] for v in these])
    X = pd.DataFrame({v["name"]: frame[v["name"]].mask(missing_mask(frame[v["name"]], v)).astype("float64") for v in these})
    turned = [set(_against(X[[q[t] for q in questions]])) for t in range(len(times))] if len(questions) > 2 else []
    against = [i for i, q in enumerate(questions) if turned and all(n in some for n, some in zip(q, turned))]            # at every one of the times
    called = [variables[questions[i][0]].get("label") or questions[i][0] for i in against]
    taken, each = {v["name"].lower() for v in meta["variables"]}, []
    for t, time in enumerate(times):
        into = safe_var_name(f"{time} score", taken)
        taken.add(into.lower())
        each.append({"into": into, "label": f"{time}, average of {len(questions)} answers", "vars": [q[t] for q in questions], **({"reverse": [questions[i][t] for i in against]} if against else {})})
    return {"kind": "asked_each_time", "text": f"{asked} As they are, the test would take all {len(these)} for times of one thing. Averaging each person's answers gives one score for each time, and those can be compared."
            + (f" {in_a_line(called)} {'runs' if len(called) == 1 else 'run'} against the rest, and would be turned round for the score." if called else "")
            + " To compare one question by itself, choose just that one, at each time.",
            "fix": {"op": "scale", "vars": [n for e in each for n in e["vars"]], "each": each}, "fix_label": "Make a score for each time", "fills": {"measures": [e["into"] for e in each]}}
