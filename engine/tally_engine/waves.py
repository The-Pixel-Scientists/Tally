# SPDX-License-Identifier: Apache-2.0
"""Lining up two files before one is added to the other ("merge" in
transforms.py), such as a new wave of a survey under the last.

Two waves seldom hold a question in quite the same way. The codes may run
the other way round, one file may hold words where the other holds codes, 99
may be no answer in one and an age in the other, and q5 may be another
question altogether. Stacked by name and code alone, such files give a table
that looks right and is wrong. So answers are matched by what they mean
(their labels), and what the labels cannot settle is asked, never guessed.

line_up() works it all out from the two descriptions, reading a column only
where the description does not say enough. look() is the same in words, for
the dialog. The change itself is done by transforms.merge or duck.merge from
the same plan, so they cannot differ.
"""

from __future__ import annotations

import itertools
import re
from collections import Counter
from dataclasses import dataclass, field

import pandas as pd

from . import opentext, ratings
from .datasets import NAME_RE, Problem, code_key, missing_mask, once_trimmed, safe_var_name
from .results import in_a_line

NAMED = 5               # how many variables a sentence names before "and 3 more"
MOST_WORDS = 60         # different answers in a text variable that may stand for codes
ANSWERS = ("same", "different", "apart")
NO_ANSWER = (99, 999, 9999, 99999, 999999)


@dataclass
class Column:
    """One of the other file's variables as it goes into this file."""
    name: str                               # what it is called here
    there: str                              # what it is called in the other file
    change: dict = field(default_factory=dict)      # its codes or words that become others
    numbers: bool = False                   # text there, and numbers here


@dataclass
class Plan:
    shared: list[Column]
    new: list[Column]
    known: dict                             # the descriptions that change, by name here
    asks: list[dict]                        # what a person must settle, or may want to
    notes: list[str]
    mark: dict | None = None                # the variable that says which file a case came from


def key(text) -> str:
    """An answer's or a question's words without what does not change them:
    capitals, spaces and the marks around words. "<5" and ">5" stay apart."""
    return " ".join(re.sub(r"[.,;:!?\"'“”‘’()\[\]_]+", " ", str(text)).casefold().split())


def same_words(a, b) -> bool:
    """"Strongly agree" and "Agree strongly"."""
    return sorted(key(a).split()) == sorted(key(b).split())


def named(names: list[str]) -> str:
    return ", ".join(names[:NAMED]) + (f" and {len(names) - NAMED} more" if len(names) > NAMED else "")


def held(var: dict, code):
    """A code of a variable, from the key its label is kept under, as the
    data holds it."""
    return float(code) if var["type"] == "number" else str(code)


def _labels(var: dict) -> dict:
    out = {}
    for code, label in (var.get("values") or {}).items():
        if not str(label).strip():
            continue
        try:
            out[held(var, code)] = str(label)
        except ValueError:                  # a label on something that is not one of its codes
            continue
    return out


def _only(labels: dict) -> dict:
    """Each label's code, where no other code has the same label."""
    found: dict = {}
    for code, label in labels.items():
        found.setdefault(key(label), []).append(code)
    return {k: codes[0] for k, codes in found.items() if len(codes) == 1}


def _marked(var: dict, code) -> bool:
    """Whether a code means no answer in this file."""
    return bool(missing_mask(pd.Series([code]), var).iloc[0])


def _number(word: str) -> float | None:
    try:
        return float(word)
    except ValueError:
        return None


def _free(taken: set, var: dict, there: dict, label: str, missing: bool):
    """A code nothing in either file uses, and, for an answer, one that
    means no answer in neither."""
    if var["type"] != "number":
        code, k = label, 2
        while code in taken:
            code, k = f"{label} ({k})", k + 1
        return code
    if missing:
        for code in NO_ANSWER:
            if all(abs(t) < code for t in taken):
                return float(code)
    top = int(max(taken, default=0)) + 1
    numbers = [v for v in (var, there) if v["type"] == "number"]
    return next(float(c) for c in itertools.chain(range(top, top + 100), range(1, 100_000), itertools.count(-1, -1))
                if c not in taken and (missing or not any(_marked(v, float(c)) for v in numbers)))


class _Pair:
    """One variable that both files have."""

    def __init__(self, here: dict, there: dict, values_here, values_there, answer: str | None):
        self.here, self.there, self.answer = here, there, answer
        self._values_here, self._values_there = values_here, values_there
        self.column = Column(here["name"], there["name"])
        self.known = dict(here)
        self.apart = False
        self.why = ""                       # why it cannot be lined up, where that is so
        self.ask: dict | None = None
        self.recoded = False
        self.lost: list = []                # answers there that count as no answer here
        self.moved: list = []               # missing codes there that are answers here
        self.emptied: list = []             # answers here that will count as no answer from now on
        self.unlabelled = False
        self.scales = ""
        self.spelt: list = []               # words there that are words here in another spelling, each with its own
        self._line_up()

    # each column is read once, and only when it is needed
    def values(self, which: str) -> list:
        kept = f"_{which}"
        if not hasattr(self, kept):
            setattr(self, kept, (self._values_here if which == "here" else self._values_there)())
        return getattr(self, kept)

    def _line_up(self) -> None:
        h, t = self.here, self.there
        if h["type"] != t["type"]:
            self._other_type()
        else:
            self._codes()
            self._spellings()
        if self.apart:
            self.ask = None
            return
        words_here, words_there = (h.get("label") or "").strip(), (t.get("label") or "").strip()
        reworded = bool(words_here and words_there and key(words_here) != key(words_there) and key(TIME_SAID.sub("", words_here)) != key(words_there))
        if reworded or self.ask:
            ask = self.ask or {"must": False, "options": ["same", "apart"], "answers": []}
            self.ask = {"var": h["name"], "here": words_here, "there": words_there, "reworded": reworded, **ask}
            if self.answer == "apart":
                self.apart = True

    def _other_type(self) -> None:
        """Codes in one file and words in the other, or numbers held as text."""
        h, t = self.here, self.there
        labels = _labels(h)
        if h["type"] == "number" and t["type"] == "text":
            if (t.get("stats") or {}).get("distinct", 0) > MOST_WORDS and labels:
                return self._cannot("holds codes here and many different answers in words there")
            words = [v for v in self.values("there") if isinstance(v, str) and not missing_mask(pd.Series([v]), t).iloc[0]]
            by_label, by_code = _only(labels), {code_key(c): c for c in labels}
            change = {w: by_label.get(key(w), by_code.get(w.strip())) for w in words}
            held_here = set(self.values("here")) if labels else set()
            for w in [w for w in words if change[w] is None]:      # 2 and 3, on a scale with only its ends in words
                n = _number(w)
                if n is not None and labels and (n in held_here or min(labels) <= n <= max(labels)):
                    change[w] = n
                elif n is not None and labels:
                    return self._cannot("holds numbers there that are not among the codes here")
            unknown = [w for w in words if change[w] is None]
            if words and labels and len(unknown) * 2 <= len(words):
                taken = set(labels) | {v for v in self.values("here")}
                for w in unknown:
                    change[w] = _free(taken, h, t, w, False)
                    taken.add(change[w])
                    self.known["values"] = {**(self.known.get("values") or {}), code_key(change[w]): w}
                self.column.change, self.column.numbers, self.recoded = change, True, True
                return None
            if words and not labels and pd.to_numeric(pd.Series(words), errors="coerce").notna().all():
                self.column.numbers = True
                return None
        if h["type"] == "text" and t["type"] == "number":
            theirs = _labels(t)
            if theirs and (h.get("stats") or {}).get("distinct", 0) <= MOST_WORDS:
                spelled = {key(v): v for v in self.values("here") if isinstance(v, str)}
                present = [v for v in self.values("there")]
                met = [c for c in theirs if key(theirs[c]) in spelled]
                if all(v in theirs for v in present) and len(met) * 2 >= len(theirs):
                    self.column.change = {c: spelled.get(key(label), label) for c, label in theirs.items()}
                    self.recoded = True
                    gone = [c for c in theirs if _marked(t, c)]
                    self.emptied = [self.column.change[c] for c in gone if self.column.change[c] in spelled.values() and not _marked(h, self.column.change[c])]
                    if gone:
                        self.known["missing"] = [*(self.known.get("missing") or []), *(self.column.change[c] for c in gone if self.column.change[c] not in (self.known.get("missing") or []))]
                    return None
        kinds = {"number": "numbers", "text": "words", "date": "dates"}
        return self._cannot(f"holds {kinds[h['type']]} here and {kinds[t['type']]} there")

    def _cannot(self, why: str) -> None:
        self.apart, self.why = True, why

    def _codes(self) -> None:
        h, t = self.here, self.there
        ours, theirs = _labels(h), _labels(t)
        if ours == theirs and (h.get("missing") or []) == (t.get("missing") or []) and (h.get("missing_range") or None) == (t.get("missing_range") or None):
            return self._same_scale(ours, theirs)           # as most are, and nothing in the data need be read
        change: dict = {}
        added: dict = {}
        clashes = []
        by_label, met = _only(ours), set()
        unique_there = _only(theirs)
        gone_there = {c: _marked(t, c) for c in theirs}
        gone_here = {c: _marked(h, c) for c in ours}
        for code, label in theirs.items():
            if code in ours and (key(ours[code]) == key(label)):
                met.add(code)
            elif key(label) in by_label and key(label) in unique_there:
                change[code] = by_label[key(label)]
                met.add(change[code])
        for code, label in theirs.items():
            if code in change or (code in ours and key(ours[code]) == key(label)):
                continue
            if code not in ours:
                added[code] = label
            elif code not in met and same_words(ours[code], label):
                met.add(code)
            else:
                clashes.append(code)
        if change:
            self.recoded = True
            self._between(change, ours, theirs)
            if self.apart:
                return
        if clashes:
            both_gone = [c for c in clashes if gone_there.get(c) and gone_here.get(c)]
            open_ = [c for c in clashes if c not in both_gone]
            if open_:
                can_be_same = all(c not in met for c in open_)
                self.ask = {"must": True, "options": ["same", "different", "apart"] if can_be_same else ["different", "apart"],
                            "answers": [{"code": code_key(c), "here": ours[c], "there": theirs[c]} for c in open_]}
            different = both_gone + (open_ if self.answer == "different" else [])
            if different:
                taken = {*ours, *theirs, *change.values(), *self._numbers("here"), *self._numbers("there")}
                for c in different:
                    change[c] = _free(taken, h, t, theirs[c], gone_there.get(c, False))
                    taken.add(change[c])
                    added[change[c]] = theirs[c]
                    if gone_there.get(c):
                        self._now_missing(change[c])
                self.recoded = self.recoded or bool(open_ and self.answer == "different")
        if added:
            self.known["values"] = {**(h.get("values") or {}), **{code_key(c): label for c, label in added.items()}}
        self._missing(change, ours, theirs)
        self.column.change = {a: b for a, b in change.items() if a != b}
        self.unlabelled = bool(ours) and not theirs and self.answer != "apart"
        self._same_scale(ours, theirs)

    def _between(self, change: dict, ours: dict, theirs: dict) -> None:
        """Codes with no label of their own, between two that have moved. On
        a scale with only its ends labelled the ends say how the rest move:
        1 to 5 the other way round, or 0 to 4 against 1 to 5. Where they do
        not say, the variable is kept apart."""
        loose = [v for v in self.values("there") if v not in theirs and not missing_mask(pd.Series([v]), self.there).iloc[0]]
        if not loose or not any(a != b and not _marked(self.there, a) and not _marked(self.here, b) for a, b in change.items()):
            return                          # nothing moves but what means no answer, so the rest stay as they are
        if self.here["type"] == "number":
            pairs = {c: change.get(c, c) for c in theirs if (c in change or c in ours) and not missing_mask(pd.Series([c]), self.there).iloc[0]}
            for slope in (1, -1):
                moves = {b - slope * a for a, b in pairs.items()}
                if len(pairs) >= 2 and len(moves) == 1:
                    by = moves.pop()
                    change.update({v: slope * v + by for v in loose})
                    return
        self._cannot("has the same labels on other codes there, and codes between them with no label")

    def _spellings(self) -> None:
        """Words in both files that differ in no more than capitals, spaces
        and marks: "female" there and "Female" here. They are taken as one
        answer, which is shown and may be refused, as for two labels."""
        h, t = self.here, self.there
        if self.apart or h["type"] != "text" or t["type"] != "text" or any((v.get("stats") or {}).get("distinct", 0) > MOST_WORDS for v in (h, t)):
            return
        ours, theirs = ([v for v in self.values(which) if isinstance(v, str) and v.strip() and not _marked(var, v)] for which, var in (("here", h), ("there", t)))
        same, known = set(ours), {}
        for v in sorted(ours):
            known.setdefault(key(v), v)
        self.spelt = [(v, known[key(v)]) for v in sorted(theirs) if v not in same and v not in self.column.change and key(v) in known]
        if not self.spelt:
            return
        if self.answer != "different":
            self.column.change.update(self.spelt)
        if self.ask is None:
            self.ask = {"must": False, "spelling": True, "options": ["same", "different", "apart"], "answers": [{"code": "", "here": b, "there": a} for a, b in self.spelt]}

    def _numbers(self, which: str) -> list:
        return self.values(which) if (self.here if which == "here" else self.there)["type"] != "date" else []

    def _now_missing(self, code) -> None:
        kept = self.known.get("missing") or []
        code = int(code) if isinstance(code, float) and code.is_integer() else code
        if code not in kept:
            self.known["missing"] = [*kept, code]

    def _missing(self, change: dict, ours: dict, theirs: dict) -> None:
        """What counts as no answer in one file and not in the other."""
        h, t = self.here, self.there
        if h["type"] == "date" or not any(v.get("missing") or v.get("missing_range") for v in (h, t)):
            return
        if (h.get("missing") or []) == (t.get("missing") or []) and (h.get("missing_range") or None) == (t.get("missing_range") or None) and not change:
            return
        present = pd.Series(self.values("there"))
        if not len(present):
            return
        gone = missing_mask(present, t)
        for v in present[gone]:
            to = change.get(v, v)
            if missing_mask(pd.Series([to]), self.known).iloc[0]:
                continue
            real = [x for x in self.values("here") if h["type"] == "number"]
            on_scale = bool(real) and min(real) <= to <= max(real)
            is_answer = on_scale or to in self.values("here") or (to in ours and v not in change and key(ours[to]) != key(theirs.get(v, "")))
            if is_answer and key(theirs.get(v, "\0")) != key(ours.get(to, "\1")):
                taken = {*ours, *theirs, *change.values(), *self.values("here"), *self.values("there")}
                new = _free(taken, h, t, theirs.get(v) or "No answer", True)
                change[v] = new
                labels = {k: x for k, x in (self.known.get("values") or {}).items() if k != code_key(v) or k in (h.get("values") or {})}     # 9 is not "Refused" for those who said 9 here
                self.known["values"] = {**labels, code_key(new): theirs.get(v) or "No answer"}
                self.moved.append((v, new))
                to = new
            elif to in self.values("here"):
                self.emptied.append(to)
            self._now_missing(to)
        for v in present[~gone]:
            to = change.get(v, v)
            if missing_mask(pd.Series([to]), h).iloc[0]:
                self.lost.append(v)

    def _same_scale(self, ours: dict, theirs: dict) -> None:
        """0 to 10 in one wave and 1 to 5 in the other, with no labels to say so."""
        if self.here["type"] != "number" or (ours and theirs):
            return
        few = [(v.get("stats") or {}) for v in (self.here, self.there)]
        if any(s.get("max") is None or s.get("distinct", 99) > 11 or s.get("distinct", 0) < 3 for s in few):
            return
        ends = []
        for which, var in (("here", self.here), ("there", self.there)):
            vals = pd.Series(self.values(which))
            vals = vals[~missing_mask(vals, var)]
            if not len(vals):
                return
            ends.append((float(vals.min()), float(vals.max())))
        spans = sorted(hi - lo for lo, hi in ends)
        if spans[0] > 0 and spans[1] >= 1.5 * spans[0]:
            self.scales = f"{self.here['name']} ({code_key(ends[0][0])} to {code_key(ends[0][1])} here, {code_key(ends[1][0])} to {code_key(ends[1][1])} there)"


def _values(read, meta: dict, name: str):
    def work() -> list:
        return read(meta, [name])[name].dropna().drop_duplicates().tolist()
    return work


def _mark(meta: dict, other_meta: dict, o: dict, read) -> tuple[dict | None, dict]:
    """The variable that says which file each case came from, made or, when
    a third wave comes, added to."""
    name = str(o.get("mark") or "").strip()
    if not name:
        return None, {}
    here = {v["name"].lower(): v for v in meta["variables"]}
    there = {v["name"].lower() for v in other_meta["variables"]}
    label_there = str(o.get("there") or "").strip()[:120] or other_meta["name"]
    if name.lower() in there:
        raise Problem(f"{other_meta['name']} already has a variable called {name}. Give the one that says which file a case came from another name" + (", or leave it empty." if name.lower() in here else "."))
    var = here.get(name.lower())
    if var is None:
        if not NAME_RE.match(name) or safe_var_name(name, set()) != name:
            raise Problem("The name of the variable that says which file a case came from starts with a letter and holds only letters, numbers and underscores.")
        label_here = str(o.get("here") or "").strip()[:120] or meta["name"]
        if key(label_here) == key(label_there):
            raise Problem("Give these cases and the added ones different names, so that they can be told apart.")
        turn = ratings.by_when([label_here, label_there]) or [label_here, label_there]          # October first, though November was open and October is added to it
        return ({"name": name, "here": 1.0 + turn.index(label_here), "there": 1.0 + turn.index(label_there), "said": [label_here, label_there]},
                {name: {"label": name[:1].upper() + name[1:].replace("_", " "), "measure": "ordinal", "values": {"1": turn[0], "2": turn[1]}}})
    if var["type"] == "date":
        raise Problem(f"{var['name']} holds dates, so it cannot say which file a case came from. Give another name.")
    values = _values(read, meta, var["name"])()
    labels = _labels(var)
    if key(label_there) in {key(x) for x in labels.values()} | {key(v) for v in values if isinstance(v, str)}:
        raise Problem(f"{var['name']} already has cases called “{label_there}”. Give the added cases another name.")
    if var["type"] == "text":
        return {"name": var["name"], "here": None, "there": label_there, "said": [label_there]}, {}
    if labels:
        code = float(int(max([*labels, *values], default=0)) + 1)
        return ({"name": var["name"], "here": None, "there": code, "said": [label_there]},
                {var["name"]: {**var, "values": {**var["values"], code_key(code): label_there}}})
    try:
        code = float(label_there)
    except ValueError:
        raise Problem(f"{var['name']} holds numbers here, so give the number for the added cases, such as {code_key(max(values, default=0) + 1)}.") from None
    if code in values:
        raise Problem(f"{var['name']} already has cases with {label_there}. Give the added cases another number.")
    return {"name": var["name"], "here": None, "there": code, "said": [label_there]}, {}


def line_up(meta: dict, other_meta: dict, o: dict, read) -> Plan:
    """How the other file's cases go into this one. read(meta, names) gives
    those columns of a file."""
    answers = o.get("answers") if isinstance(o.get("answers"), dict) else {}
    here = {v["name"].lower(): v for v in meta["variables"]}
    taken = {*here, *(v["name"].lower() for v in other_meta["variables"])}
    mark, known = _mark(meta, other_meta, o, read)
    if mark:
        taken.add(mark["name"].lower())
    plan = Plan([], [], known, [], [], mark)
    apart, recoded, lost, moved, emptied, unlabelled, scales, spelt = [], [], [], [], [], [], [], []
    theirs = {v["name"].lower() for v in other_meta["variables"]}
    for there in other_meta["variables"]:
        var = here.get(there["name"].lower()) or next((v for n, v in here.items() if n not in theirs and once_trimmed(v, there)), None)
        if var is None:
            plan.new.append(Column(there["name"], there["name"]))
            plan.known[there["name"]] = there
            continue
        answer = answers.get(var["name"])
        pair = _Pair(var, there, _values(read, meta, var["name"]), _values(read, other_meta, there["name"]), answer if answer in ANSWERS else None)
        if pair.ask:
            plan.asks.append(pair.ask)
        if pair.apart:
            name = safe_var_name(f"{there['name']}_2", taken)
            plan.new.append(Column(name, there["name"]))
            plan.known[name] = {**there, "name": name}
            if pair.why:
                apart.append((var["name"], name, pair.why))
            continue
        plan.shared.append(pair.column)
        if pair.known != var:
            plan.known[var["name"]] = pair.known
        recoded += [var["name"]] if pair.recoded else []
        lost += [(var["name"], pair.lost)] if pair.lost else []
        moved += [(var["name"], *m) for m in pair.moved]
        emptied += [(var["name"], pair.emptied)] if pair.emptied else []
        unlabelled += [var["name"]] if pair.unlabelled else []
        scales += [pair.scales] if pair.scales else []
        spelt += [(var["name"], pair.spelt, pair.answer == "different")] if pair.spelt else []
    names = {c.there: c.name for c in [*plan.shared, *plan.new]}
    for c in plan.new:
        plan.known[c.name] = opentext.came_with(plan.known[c.name], names, meta)
    _say(plan, meta, other_meta, apart, recoded, lost, moved, emptied, unlabelled, scales, spelt, read)
    return plan


def _say(plan: Plan, meta, other_meta, apart, recoded, lost, moved, emptied, unlabelled, scales, spelt, read) -> None:
    say = plan.notes.append
    if not plan.shared:
        say("The two files have no variable that lines up, so nothing in them can be compared.")
    if recoded:
        say(f"The codes differ, so answers are matched by their labels: {named(recoded)}.")
    for as_one in (True, False):
        found = [(name, words) for name, words, apart_ in spelt if apart_ != as_one]
        if found:
            say(("Spelt differently there, and taken as the same answers: " if as_one else "Spelt differently there, and counted as other answers: ")
                + "; ".join(f"{name} (" + named([f"“{a}” as “{b}”" if as_one else f"“{a}” beside “{b}”" for a, b in words]) + ")" for name, words in found[:NAMED])
                + (f"; and {len(found) - NAMED} more variables" if len(found) > NAMED else "") + ".")
    for name, new, why in apart[:NAMED]:
        say(f"{name} {why}, so the added one is kept as {new}.")
    if len(apart) > NAMED:
        say(f"{len(apart) - NAMED} more variables are kept apart in the same way: {named([a[1] for a in apart[NAMED:]])}.")
    for name, codes in lost[:NAMED]:
        say(f"In {name}, {named([code_key(c) for c in codes])} is no answer here and an answer there. It will be no answer for the added cases too.")
    if len(lost) > NAMED:
        say(f"The same goes for {named([n for n, _ in lost[NAMED:]])}.")
    for name, codes in emptied[:NAMED]:
        words = named([f"{code_key(c)} ({label})" if (label := _label(meta, name, c)) else f"“{c}”" if isinstance(c, str) else code_key(c) for c in codes])
        say(f"In {name}, {words} is an answer here and no answer there. It will be no answer for the cases here too, so their percentages change.")
    if len(emptied) > NAMED:
        say(f"The same goes for {named([n for n, _ in emptied[NAMED:]])}, where an answer here becomes no answer.")
    for name, was, now in moved[:NAMED]:
        say(f"In {name}, {code_key(was)} is no answer there and an answer here, so for the added cases it becomes {code_key(now)}.")
    if len(moved) > NAMED:
        say(f"The same is done in {named(list(dict.fromkeys(m[0] for m in moved[NAMED:])))}.")
    if scales:
        say(f"Check that these use the same scale: {named(scales)}.")
    if unlabelled:
        say(f"There are no labels there for {named(unlabelled)}, so the codes are taken to mean what they mean here.")
    gone = {c.name for c in plan.shared}
    only_here = [v["name"] for v in meta["variables"] if v["name"] not in gone and not (plan.mark and plan.mark["name"] == v["name"])]
    if only_here:
        say(f"Only in this file, so missing for the added cases: {named(only_here)}.")
    only_there = [c.name for c in plan.new if c.name == c.there]
    if only_there:
        say(f"Only in the added file, so missing for the cases here: {named(only_there)}.")
    waiting = sorted({v["sorted_from"]["into"] for v in meta["variables"] if v.get("sorted_from") and v["name"] not in gone})
    if waiting:
        say(f"Sorted by hand here, so the added answers are still to be sorted: {named(waiting)}. Open Sort answers again afterwards.")
    weight = meta.get("weight")
    if weight and weight not in gone:
        theirs = f" It is weighted by {other_meta['weight']} there." if other_meta.get("weight") else ""
        say(f"This file is weighted by {weight}, which the added cases do not have. Weighted results will leave them out.{theirs}")
    same_id = _same_people(plan, meta, other_meta, read)
    if same_id:
        say(f"Most values of {same_id} {SAME_PEOPLE} If these are the same people asked again, tests between the files will treat them as different people. To compare each person with themselves, add the variables beside these instead.")


def _label(meta: dict, name: str, code) -> str:
    return next(((v.get("values") or {}).get(code_key(code), "") for v in meta["variables"] if v["name"] == name), "")


SAME_PEOPLE = "are in both files."


def _same_people(plan: Plan, meta: dict, other_meta: dict, read) -> str | None:
    """An ID that is one to a case in both files and mostly the same ones."""
    here, there = ({v["name"]: v for v in m["variables"]} for m in (meta, other_meta))
    for c in plan.shared:
        a, b = here[c.name], there[c.there]
        if c.change or a["type"] != b["type"] or not re.search(r"(^|_)(id|uid|uuid|respondent|respid|caseid|serial|person)(_|$)|id$", c.name, re.I):
            continue
        if any((v.get("stats") or {}).get("distinct", 0) < 0.98 * int(m.get("rows") or 0) or not m.get("rows") for v, m in ((a, meta), (b, other_meta))):
            continue
        mine = set(_values(read, meta, c.name)())
        theirs = _values(read, other_meta, c.there)()
        if theirs and sum(v in mine for v in theirs) >= 0.5 * min(len(theirs), len(mine)):
            return c.name
    return None


def unsettled(plan: Plan, answers: dict | None) -> list[str]:
    return [a["var"] for a in plan.asks if a["must"] and (answers or {}).get(a["var"]) not in a["options"]]


def shaped(df: pd.DataFrame, plan: Plan) -> pd.DataFrame:
    """The other file's columns named and coded as they go into this one."""
    out = {}
    for c in [*plan.shared, *plan.new]:
        s = df[c.there]
        if c.numbers:
            changed = s.map(lambda v, change=c.change: change.get(v) if v in change else v, na_action="ignore")
            s = pd.to_numeric(changed, errors="coerce").astype("float64")
        elif c.change:
            to = pd.Series(list(c.change.values()), index=list(c.change), dtype=object)
            found = s.map(to)
            s = found.where(found.notna(), s.astype(object))
            s = s.astype("float64") if all(isinstance(v, float) for v in c.change.values()) and pd.api.types.is_numeric_dtype(df[c.there]) else s
        out[c.name] = s
    if plan.mark:
        out[plan.mark["name"]] = plan.mark["there"]
    return pd.DataFrame(out, index=df.index)


DIGITS = re.compile(r"0*(\d+)(?:\.0+)?")


def written(value) -> str:
    """A key as it is however it was written: 1234, "001234" and "1234 " are
    one student, and so are "Ann Lee" and "ann  lee"."""
    text = code_key(value) if isinstance(value, float) else " ".join(str(value).split()).casefold()
    found = DIGITS.fullmatch(text)
    return found[1] if found else text


def key_pairs(meta: dict, other_meta: dict, o: dict) -> tuple[dict[str, str], list[str]]:
    """The keys, each with what it is called in the other file, and those
    with no name there yet."""
    info, theirs = {v["name"] for v in meta["variables"]}, {v["name"] for v in other_meta["variables"]}
    named, pairs, unnamed = o.get("named") if isinstance(o.get("named"), dict) else {}, {}, []
    for k in dict.fromkeys(o.get("keys") or []):
        if not isinstance(k, str) or k not in info:
            raise Problem(f"There is no variable called {k} in this file.")
        there = named.get(k) or k
        if there in theirs:
            pairs[k] = there
        else:
            unnamed.append(k)
    if len(set(pairs.values())) < len(pairs):
        raise Problem(f"Two of the keys are matched to the same variable in {other_meta['name']}. Choose another for one of them.")
    return pairs, unnamed


def loosely(meta: dict, other_meta: dict, pairs: dict[str, str], read) -> dict[str, tuple[str, str]]:
    """The keys to be matched however they are written, each with how one
    value is written in the two files. Only where that finds cases that would
    be missed, and never where it would make one of two keys in a file."""
    info, theirs = {v["name"]: v for v in meta["variables"]}, {v["name"]: v for v in other_meta["variables"]}
    out = {}
    for k, there in pairs.items():
        kinds = {info[k]["type"], theirs[there]["type"]}
        apart = len(kinds) > 1
        if "date" in kinds:
            if apart:
                raise Problem(f"{k} is a date in one file and not in the other, so nothing in it can match.")
            continue
        if kinds == {"number"}:
            continue
        mine, others = (_values(read, m, n)() for m, n in ((meta, k), (other_meta, there)))
        a, b = {written(v): v for v in mine}, {written(v): v for v in others}
        both = [w for w in a if w in b]
        if len(a) < len(mine) or len(b) < len(others):
            if apart:
                raise Problem(f"{k} is {info[k]['type']} in one file and {theirs[there]['type']} in the other, and some of its values differ only in how they are written, such as 007 and 7. Make them the same kind in both files first.")
            continue
        if apart and not both:
            raise Problem(f"{k} is {info[k]['type']} in one file and {theirs[there]['type']} in the other, and no value is in both.")
        if apart or len(both) > len(set(mine) & set(others)):
            at = next((w for w in both if str(a[w]) != str(b[w])), None)
            out[k] = (code_key(a[at]), code_key(b[at])) if at is not None else ("", "")
    return out


_WORDS_OF_A_NAME = re.compile(r"[^\W\d_]+")
MOST_NEAR = 300                 # keys with no match in a file, beyond which none is looked at one by one


def _nearly(a: str, b: str) -> bool:
    """Whether two names could be one person's: Smith, John and John Smith;
    Jon Smith; J Smith; John Paul Smith; or a letter out. Never where the
    figures in them differ, as P101 and P102 are two people."""
    if re.findall(r"\d+", a) != re.findall(r"\d+", b):
        return False
    one, two = _WORDS_OF_A_NAME.findall(a), _WORDS_OF_A_NAME.findall(b)
    if min(len(one), len(two)) > 1 and "@" not in a + b:
        if sorted(one) == sorted(two) or set(one) < set(two) or set(two) < set(one):
            return True
        if one[-1] == two[-1] and (one[0].startswith(two[0]) or two[0].startswith(one[0])):
            return True
        same = sum(x == y for x, y in zip(one, two))
        if len(one) == len(two) and same == len(one) - 1:                # one of the names a letter or two out
            return any(x != y and min(len(x), len(y)) > 2 and _letters_out(x, y) <= (1 if min(len(x), len(y)) < 6 else 2) for x, y in zip(one, two))
        return False
    return min(len(a), len(b)) >= 6 and _letters_out(a, b) == 1


def _letters_out(a: str, b: str) -> int:
    """How many letters are put in, left out, changed or swapped with the next between two words."""
    rows = [list(range(len(b) + 1))]
    for i, x in enumerate(a, 1):
        row = [i]
        for j, y in enumerate(b, 1):
            row.append(min(rows[-1][j] + 1, row[-1] + 1, rows[-1][j - 1] + (x != y)))
            if i > 1 and j > 1 and x == b[j - 2] and a[i - 2] == y:
                row[-1] = min(row[-1], rows[-2][j - 2] + 1)
        rows.append(row)
    return rows[-1][-1]


def near(mine, theirs) -> list[dict]:
    """The names with no match in the other file that may be the same person
    written another way: [{"here", "there"}]. Only where each is like one
    other and no more. For the person to say, never taken as so."""
    a, b = {written(v): str(v) for v in mine}, {written(v): str(v) for v in theirs}
    a, b = {k: v for k, v in a.items() if k not in b}, {k: v for k, v in b.items() if k not in a}
    if not a or not b or max(len(a), len(b)) > MOST_NEAR:
        return []
    like = [(x, y) for y in b for x in a if _nearly(x, y)]
    here, there = Counter(x for x, _ in like), Counter(y for _, y in like)
    return [{"here": a[x], "there": b[y]} for x, y in like if here[x] == there[y] == 1]


def said_the_same(o: dict) -> dict[str, str]:
    """The keys there that a person said are a key here, written another way."""
    same = o.get("same")
    return {str(k): str(v) for k, v in same.items()} if isinstance(same, dict) else {}


def keyed(df: pd.DataFrame, names: list[str], loose: list[bool], same: dict[str, str] | None = None) -> pd.DataFrame:
    """A file's keys as they are matched, numbered from the first."""
    if same and len(names) == 1:
        df = df[names].assign(**{names[0]: df[names[0]].map(lambda v: same.get(v, v), na_action="ignore").astype(df[names[0]].dtype)})
    return pd.DataFrame({f"__key{i}": df[n].map(written, na_action="ignore").astype(object) if free else df[n] for i, (n, free) in enumerate(zip(names, loose))}, index=df.index)


TIME_SAID = re.compile(r"\s*\([^()]+\)$")          # what beside() ends a label with


def beside(meta: dict, other_meta: dict, o: dict, read) -> dict:
    """What "add its variables" brings, from the descriptions: the keys, the
    variables added and what each is called here. Those both files have are
    left as they are, or, given an ending, brought in under another name.
    called: what the answers here and there are, "before" and "after" the
    course, for the labels of the questions that both files have."""
    info, theirs = {v["name"]: v for v in meta["variables"]}, {v["name"]: v for v in other_meta["variables"]}
    pairs, unnamed = key_pairs(meta, other_meta, o)
    if unnamed:
        raise Problem(f"{other_meta['name']} has no variable called {unnamed[0]}.")
    keys = list(pairs)
    if not keys:
        raise Problem("Choose the key variable that matches cases in the two files.")
    ending = str(o.get("ending") or "").strip()
    if ending and not re.fullmatch(r"[A-Za-z0-9_]{1,20}", ending):
        raise Problem("The ending holds only letters, numbers and underscores, such as _w2.")
    here = {n.lower() for n in info}
    taken = {*here, *(n.lower() for n in theirs)}
    says = o.get("called") if ending and isinstance(o.get("called"), dict) else None
    add, both, idle = [], [], []
    for n in theirs:
        if n in pairs.values():
            continue
        if says and n.lower() in here and (theirs[n].get("stats") or {}).get("distinct", 2) < 2:          # nothing in it, or the same for everybody
            idle.append(n)
            continue
        if n.lower() not in here:
            add.append(Column(n, n))
        else:
            both.append(n)
            if ending:
                add.append(Column(safe_var_name(f"{n}{ending}", taken), n))
    names = {c.there: c.name for c in add}
    if not add:
        raise Problem("The other file has no variables this one lacks. To bring in the ones both have, give them an ending such as _2." if both else "The other file has no variables this one lacks.")
    known = {c.name: {**opentext.came_with(theirs[c.there], names, meta), "name": c.name} for c in add}
    if ending:                              # the same question twice in a list, with nothing to say which is which
        lower = {n.lower(): n for n in info}
        this, that = (str((says or {}).get(k) or "").strip()[:60] for k in ("here", "there"))
        for c in add:
            mine = info.get(lower.get(c.there.lower(), "")) if c.name != c.there else None
            label, asked = ((v.get("label") or "").strip() for v in (mine or {}, known[c.name]))
            timed = says and key(TIME_SAID.sub("", label)) == key(asked) != key(label)              # beside its answers from another time already
            if label and (key(label) == key(asked) or timed):
                known[c.name]["label"] = f"{asked} ({that or ending.strip('_') or ending})"
                if this and not timed:
                    known[mine["name"]] = {**mine, "label": f"{label} ({this})"}
    return {"keys": keys, "there": list(pairs.values()), "loose": loosely(meta, other_meta, pairs, read), "add": add, "both": both, "idle": idle, "ending": ending, "known": known}


WHO = {"id", "uid", "uuid", "guid", "no", "nr", "num", "number", "code", "key", "ref", "reference", "serial", "the", "your", "what", "is", "of"}
PERSON = re.compile(r"\b(e ?mail|resp(ondent)?|respid|case|caseid|participant|person|people|student|pupil|patient|customer|client|member|employee|staff|user|subject|record|name|id|uuid)\b", re.I)
OF_A_PERSON = {"email", "mail", "participant", "person", "student", "pupil", "learner", "patient", "customer", "client", "member", "employee", "staff", "user", "subject", "name", "surname", "respondent", "unique", "personal"}
MOST_LOOKED = 300_000   # cases in the two files together, beyond which the dialog does not look for the key itself
FEWEST_KEYS = 5


def _words(var: dict) -> set[str]:
    """What a variable is about: "Student number", StudentID and student_no are all about a student."""
    out = set()
    for text in (var["name"], var.get("label") or ""):
        out |= {w.casefold() for w in re.findall(r"[^\W\d_]+", re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text))}
    return out


def _called_alike(a: dict, b: dict) -> bool:
    if a["name"].casefold() == b["name"].casefold():
        return True
    one, two = _words(a), _words(b)
    if one - WHO and two - WHO:
        return bool((one - WHO) & (two - WHO)) and (one - WHO <= two - WHO or two - WHO <= one - WHO)
    return bool(one & WHO and two & WHO)


def more_about(files, meta: dict, other: dict, plan: Plan) -> dict | None:
    """The other file has more about the same cases, and not more of them:
    {"key": here, "there": what it is called there, "matched": cases}. Said
    only where hardly any other question is in both files, and a key that is
    one to a case in at least one of them finds half of the smaller."""
    rows = int(meta.get("rows") or 0), int(other.get("rows") or 0)
    if not all(rows) or sum(rows) > MOST_LOOKED:
        return None
    fewer = min(len(meta["variables"]), len(other["variables"]))
    if len(plan.shared) - 1 > 0.3 * (fewer - 1):
        return None

    def could(v: dict, n: int) -> tuple[bool, bool]:
        distinct, valid = (v.get("stats") or {}).get("distinct", 0), (v.get("stats") or {}).get("valid", 0) or n
        return v["type"] in ("number", "text") and distinct >= FEWEST_KEYS, distinct >= 0.98 * valid

    best = None
    for a in meta["variables"]:
        fits, single = could(a, rows[0])
        if not fits:
            continue
        for b in other["variables"]:
            also, one = could(b, rows[1])
            if not also or not (single or one) or not _called_alike(a, b) or not (PERSON.search(" ".join(_words(a))) or a["type"] == b["type"] == "text"):
                continue
            mine, theirs = ({written(v) for v in _values(files.read_frame, m, n)()} for m, n in ((meta, a["name"]), (other, b["name"])))
            both = mine & theirs
            if len(both) >= max(FEWEST_KEYS, 0.5 * min(len(mine), len(theirs))) and (best is None or (single and one, len(both)) > best[0]):
                best = ((single and one, len(both)), {"key": a["name"], "there": b["name"]})
    return best[1] if best else None


def asked_twice(read, meta: dict, other: dict, plan: Plan) -> dict | None:
    """The same people asked the same questions again, as before and after a
    course: {"key": here, "there": what it is called there, "matched": how
    many are in both, "of": cases there}. Below each other they would be
    taken for different people. Told by a name, an email or a person's own
    number, never by a number that may only count the answers of each file."""
    rows = int(meta.get("rows") or 0), int(other.get("rows") or 0)
    if not all(rows) or sum(rows) > MOST_LOOKED or len(plan.shared) < 2:
        return None
    here, there = ({v["name"]: v for v in m["variables"]} for m in (meta, other))
    best = None
    for c in plan.shared:
        a, b = here[c.name], there[c.there]
        if a["type"] != b["type"] or a["type"] not in ("number", "text") or not (_words(a) | _words(b)) & OF_A_PERSON or min((v.get("stats") or {}).get("distinct", 0) for v in (a, b)) < FEWEST_KEYS:
            continue
        mine, theirs = ([written(v) for v in read(m, [n])[n].dropna()] for m, n in ((meta, c.name), (other, c.there)))
        one, two = set(mine), set(theirs)
        if len(one) < 0.98 * len(mine) or len(two) < 0.98 * len(theirs) or min(len(mine) / rows[0], len(theirs) / rows[1]) < 0.5:
            continue
        both = len(one & two)
        if both >= max(FEWEST_KEYS, 0.5 * min(len(one), len(two))) and (best is None or both > best["matched"]):
            best = {"key": c.name, "there": c.there, "matched": both, "of": rows[1]}
    return best


def beside_said(plan: dict, other_name: str, cases: int, matched: int, rows: int) -> str:
    n = len(plan["add"])
    say = f"{n:,} variable{'' if n == 1 else 's'} added from {other_name}; {matched:,} of {cases:,} cases found a match."
    if rows > cases:
        say += f" Some matched more than one case there, so the file now has {rows:,} cases."
    for k, (mine, theirs) in plan["loose"].items():
        say += f" {k} was matched however it was written" + (f", such as {mine} and {theirs}." if mine else ".")
    if plan["both"] and not plan["ending"]:
        say += f" In both files, and kept as they are here: {named(plan['both'])}."
    if plan["idle"]:
        say += f" Left out, as every answer there is the same or blank: {named(plan['idle'])}."
    return say


def in_words(meta: dict, other: dict, plan: dict) -> bool:
    """Whether cases are matched by one thing written in words in both files, such as a name."""
    kinds = [next(v["type"] for v in m["variables"] if v["name"] == n) for m, names in ((meta, plan["keys"]), (other, plan["there"])) for n in names]
    return kinds == ["text", "text"]


def look(files, meta: dict, o: dict) -> dict:
    """What adding the other file would do, for the dialog. Nothing changes."""
    from . import later

    other = files.read_meta(str(o.get("other") or ""))
    if o.get("how") == "later":
        found = later.look(files, meta, other)
        if not found:
            raise Problem(f"{other['name']} does not look like a later download of this file.")
        return {"shared": 0, "asks": [], "notes": found["notes"], "rows": found["rows"], "later": found}
    if (o.get("how") or "add_cases") == "add_cases":
        same = later.look(files, meta, other)        # it may be these cases again, with more
        both = None if same else later.with_this_work(files, meta, other)
        if both:
            meta, other = both.meta, both.other
        plan = line_up(meta, other, o, both.read if both else files.read_frame)
        rows = int(meta.get("rows") or 0) + int(other.get("rows") or 0)
        twice = None if same else asked_twice(both.read if both else files.read_frame, meta, other, plan)
        if twice:                       # said better, with a button for it
            plan.notes = [n for n in plan.notes if SAME_PEOPLE not in n]
        if both:
            return {"shared": len(plan.shared), "asks": plan.asks, "notes": [both.note, *plan.notes], "rows": rows, **({"twice": twice} if twice else {})}
        also = None if same else more_about(files, meta, other, plan)
        return {"shared": len(plan.shared), "asks": plan.asks, "notes": plan.notes, "rows": rows, **({"later": same} if same else {}), **({"beside": also} if also else {}), **({"twice": twice} if twice and not also else {})}
    names = [{"name": v["name"], "label": v.get("label") or ""} for v in other["variables"]]
    unnamed = key_pairs(meta, other, o)[1]
    if unnamed:                         # called something else there, or not in it: the person says which
        return {"shared": 0, "asks": [], "notes": [], "rows": int(meta.get("rows") or 0), "names": names, "unnamed": unnamed}
    both = later.with_this_work(files, meta, other) if isinstance(o.get("called"), dict) else None
    if both:
        meta, other = both.meta, both.other
    read = both.read if both else files.read_frame
    plan = beside(meta, other, o, read)
    keys, loose = plan["keys"], [k in plan["loose"] for k in plan["keys"]]
    mine, theirs = keyed(read(meta, keys), keys, loose), keyed(read(other, plan["there"]), plan["there"], loose, said_the_same(o))
    alike = near(*(read(m, [n])[n].dropna().unique() for m, n in ((meta, keys[0]), (other, plan["there"][0])))) if in_words(meta, other, plan) else []
    on = list(mine)
    blank = int(mine.isna().any(axis=1).sum())
    mine, theirs = mine.dropna(), theirs.dropna()
    if mine.duplicated().any() and theirs.duplicated().any():
        raise Problem("Both files have more than one case with the same key, so cases cannot be matched one to one or one to many.")
    counts = theirs.groupby(on, sort=False).size().rename("n").reset_index()
    found = mine.merge(counts, on=on, how="left")["n"]
    cases = int(meta.get("rows") or 0)
    rows = cases + int((found.fillna(1) - 1).sum())
    notes = [beside_said(plan, other["name"], cases, int(found.notna().sum()), rows).replace(" added from ", " to add from ", 1).replace("the file now has", "the file will have")]
    if blank:
        notes.append(f"{blank:,} case{' has' if blank == 1 else 's have'} no {named(keys)}, so nothing is matched to {'it' if blank == 1 else 'them'}.")
    if not found.notna().any():
        notes.append("No case found a match. Check that the key is written the same way in both files.")
    elif in_words(meta, other, plan) and 0 < len(left := theirs[~theirs[on[0]].isin(mine[on[0]])]) <= NAMED:
        who = in_a_line([str(v) for v in read(other, plan["there"]).loc[left.index, plan["there"][0]]])
        notes.append(f"{who} {'has' if len(left) == 1 else 'have'} no match here, so {'that case is' if len(left) == 1 else 'they are'} left out.")
    elif alone := int((~theirs.assign(_=True).merge(mine.drop_duplicates(), on=on, how="left", indicator=True)["_merge"].eq("both")).sum()):
        notes.append(f"{alone:,} case{' there has' if alone == 1 else 's there have'} no match here, so {'it is' if alone == 1 else 'they are'} left out.")
    if both:
        notes.append(both.beside_note)
    return {"shared": len(plan["both"]), "asks": [], "notes": notes, "rows": rows, "names": names, **({"near": alike} if alike else {})}
