"""The analyses, and the one way each is described and run.

An analysis is a function decorated with @procedure. The decorator's
arguments are everything the page needs to draw its dialog: the slots that
take variables (and which measure levels each accepts) and the options.
The function takes a Ctx (the file, read the way an analysis should read
it) and the person's choices, and returns a Result (engine/results.py).

Adding an analysis is therefore one function in the family's module, a test
of its numbers in tests/, and nothing on the page.

WEIGHTS. Each analysis says what it does when the file has a weight on:
  "survey"   the weight is treated as a survey weight: weighted estimates,
             with standard errors that allow for the weighting, and for the
             file's strata and clusters when it names them
  "ignored"  the analysis has no accepted weighted form; it runs unweighted
             and says so on the result
  "none"     weights do not apply (power analysis, meta-analysis)

A file's weight is one of two KINDS (meta["design"]["kind"]):
  "survey"     the above. The design may add strata and clusters, which
               only the "survey" analyses use (engine/survey.py).
  "frequency"  each case counts as that many identical cases, as SPSS's
               Weight Cases does. Ctx repeats each case that many times
               and hands every analysis an unweighted file, so all of them
               honour it, the "ignored" ones too, and the figures are the
               ones the written-out file would give.

THE BASE. A file says what its percentages are out of (datasets.base_of_file):
the cases with an answer, or everyone asked. Under the second, the analyses
that count categories (Frequencies, Crosstabs, Tables) ask for their
variables with the marked codes left in: ctx.frame(names,
codes=ctx.counted_codes(names)). Nothing else does, so an average or a model
never meets a "don't know" code.
"""

from __future__ import annotations

import datetime as dt
import importlib
import logging
import re
from dataclasses import dataclass, field
from typing import Callable, Iterable

import numpy as np
import pandas as pd

from .. import chosen, survey
from ..asked import Only, only_where
from ..datasets import Problem, apply_missing, base_of_file, code_key, json_value, missing_mask
from ..expressions import FormulaError, mask as formula_mask, names_used
from ..ratings import asked_again, in_order, no_answer, of_one_thing, one_question, sort_words
from ..results import ENOUGH, Result, resting, stamp_charts, years

FAMILIES = [
    ("describe", "Describe"),
    ("compare", "Compare groups"),
    ("relate", "Relationships"),
    ("predict", "Predict"),
    ("nonparametric", "Non-parametric tests"),
    ("bayes", "Bayesian tests"),
    ("scale", "Scales and structure"),
    ("classify", "Classify"),
    ("survival", "Time to event"),
    ("series", "Time series"),
    ("missing", "Missing data"),
    ("plan", "Planning and synthesis"),
]

MODULES = ["describe", "overview", "chart", "grid", "standard", "listing", "net", "change", "careless", "compare", "rate", "equivalence", "relate", "predict", "drivers", "nonparametric", "bayes", "scale", "agree", "classify", "latent", "survival", "series", "stock", "control", "missing", "plan", "weighting", "replies", "confirm", "paths"]

NUMERIC = ["scale", "ordinal", "nominal"]
WEIGHT_COL = "__w__"
STILL_MET = 1e-4                # how far a weight's shares may be from the figures it was matched to (raking stops within 5e-5)
AHEAD = 1_000_000       # values read before they are asked for, at most
MOST_COUNTED = 3_000_000        # cases a frequency weight may stand for


def plain_code(v):
    """A category's code as it is typed: 3, not 3.0 or np.float64(3.0)."""
    return v if isinstance(v, str) else int(v) if float(v).is_integer() else float(v)


def design_of_file(meta: dict | None) -> dict:
    """A file's weight and sampling design as analyses read them: the kind
    of weight, and the strata and clusters (only with a survey weight)."""
    weight = (meta or {}).get("weight") or None
    d = (meta or {}).get("design") or {}
    kind = "frequency" if weight and d.get("kind") == "frequency" else "survey"
    known = {v["name"] for v in (meta or {}).get("variables", [])}
    on = bool(weight) and kind == "survey"
    return {"weight": weight, "kind": kind,
            "strata": d.get("strata") if on and d.get("strata") in known else None,
            "cluster": d.get("cluster") if on and d.get("cluster") in known else None}


def _two_answers(var: dict) -> bool:
    """Whether a number variable has at most two different answers, those
    that stand for no answer set aside (datasets.count_answers)."""
    stats = var.get("stats") or {}
    if "answers" in stats:
        return stats["answers"] <= 2
    # a file saved before the answers were counted
    return not var.get("missing") and not var.get("missing_range") and stats.get("distinct", 3) <= 2


@dataclass
class Slot:
    id: str
    label: str
    measures: tuple = ("nominal", "ordinal", "scale")
    types: tuple = ("number",)          # number, text, date
    min: int = 1
    max: int | None = 1                 # None: any number
    hint: str = ""
    two: bool = False                   # a nominal number with two different answers fits as well: two are always in order
    most: int | None = None             # the most groups a variable here may have: the analysis refuses more (chooser.refusal says so first)
    among: tuple = ()                   # the slots whose variables this one picks from; the dialog shows it once they hold enough

    def to_dict(self):
        return {"id": self.id, "label": self.label, "measures": list(self.measures), "types": list(self.types), "min": self.min, "max": self.max, "hint": self.hint, **({"two": True} if self.two else {}), **({"among": list(self.among)} if self.among else {})}

    def takes(self, var: dict) -> bool:
        """Whether a variable is at a level of measurement this is meant for."""
        measure = var.get("measure")
        return not self.measures or not measure or measure in self.measures or self.two and measure == "nominal" and var.get("type") == "number" and _two_answers(var)


@dataclass
class Opt:
    id: str
    label: str
    type: str = "check"                 # check, select, number, text, checks, targets, groups, paths
    default: object = None
    choices: tuple = ()                 # (value, label) pairs for select and checks
    hint: str = ""
    min: float | None = None
    max: float | None = None
    show_if: dict | None = None         # {"option": id, "equals": value}, or {id: value or values}, to show it only then
    levels_of: str = ""                 # a text option that names a category: the slot whose variable has them
    # a targets option (a figure for every category, clean_targets): the slot whose variables have the categories,
    # the options under which it is their combinations that are asked for, and the slot with the weight to start from
    of: str = ""
    # (and of a groups option, which sorts that slot's variables into named groups, clean_groups)
    # (and of a paths option, which says what leads to what among that slot's variables, clean_paths; with_: the groups
    # option whose groups can be led to and from as well)
    with_: str = ""
    crossed_when: dict | None = None
    start_from: str = ""
    required: str = ""                  # for a number the person has to decide on: what to say while its box is empty, where others go back to the default
    above: float | None = None          # and the number it must be more than
    share: bool = False                 # a share, which people give as a percentage as often: 8 is 0.08

    def to_dict(self):
        more = {"of": self.of, "crossed_when": {k: [v] for k, v in (self.crossed_when or {}).items()}, "start_from": self.start_from} if self.type == "targets" else {"of": self.of} if self.type == "groups" else {"of": self.of, "with": self.with_} if self.type == "paths" else {}
        return {"id": self.id, "label": self.label, "type": self.type, "default": self.default,
                "choices": [{"value": v, "label": l} for v, l in self.choices], "hint": self.hint, "min": self.min, "max": self.max,
                "show_if": self.shown_when(), "levels_of": self.levels_of, **({"required": self.required, "above": self.above} if self.required else {}), **more}

    def shown_when(self) -> dict | None:
        """show_if in the one form the page reads: {option id: [values]},
        every one of which must hold."""
        s = self.show_if
        if not s:
            return None
        if "option" in s and "equals" in s:
            s = {s["option"]: s["equals"]}
        return {k: (list(v) if isinstance(v, (list, tuple)) else [v]) for k, v in s.items()}


@dataclass
class Procedure:
    id: str
    family: str
    title: str
    question: str                       # what it answers, in a line a non-statistician reads
    fn: Callable
    slots: list = field(default_factory=list)
    options: list = field(default_factory=list)
    weights: str = "survey"
    margins: bool = True                # it gives margins of error, so a weighted result says what they follow
    needs_file: bool = True
    split: bool = True                  # may be run once per split-file group
    about: str = ""
    one_of: list = field(default_factory=list)   # [(slot ids, message)]: at least one of these slots must be filled

    def to_dict(self):
        return {"id": self.id, "family": self.family, "title": self.title, "question": self.question, "about": self.about,
                "slots": [s.to_dict() for s in self.slots], "options": [o.to_dict() for o in self.options], "weights": self.weights, "needs_file": self.needs_file,
                "one_of": [{"slots": list(ids), "message": message} for ids, message in self.one_of]}


ONE_PREDICTOR = [(("covariates", "factors"), "Add at least one predictor.")]


REGISTRY: dict[str, Procedure] = {}


def procedure(id: str, family: str, title: str, question: str, *, slots=(), options=(), weights="survey", margins=True, needs_file=True, split=True, about="", one_of=()):
    def wrap(fn):
        REGISTRY[id] = Procedure(id=id, family=family, title=title, question=question, fn=fn, slots=list(slots), options=list(options),
                                 weights=weights, margins=margins, needs_file=needs_file, split=split, about=about, one_of=list(one_of))
        return fn
    return wrap


_loaded = False


def load_all() -> dict[str, Procedure]:
    global _loaded
    if not _loaded:
        for m in MODULES:
            # Only the names in MODULES, written out in this file.
            # nosemgrep: python.lang.security.audit.non-literal-import.non-literal-import
            importlib.import_module(f"{__name__}.{m}")
        # In the order of MODULES, whichever of them something else had already imported.
        inside = {f"{__name__}.{m}": i for i, m in enumerate(MODULES)}
        for id_, p in sorted(REGISTRY.items(), key=lambda x: inside.get(x[1].fn.__module__, len(inside))):
            REGISTRY[id_] = REGISTRY.pop(id_)
        _loaded = True
    return REGISTRY


# ---------------------------------------------------------------- the file, as an analysis reads it

def short_decimal(value) -> str:
    """1.07599997520447, a group told by its price index, as 1.076; anything
    but a long decimal as it is."""
    if not isinstance(value, (float, np.floating)) or not np.isfinite(value):
        return code_key(value)
    whole = len(str(int(abs(value))))
    return min(code_key(value), f"{value:.{max(7, whole + 3)}g}", key=len)


def cut_short(text: str, limit: int) -> str:
    """Words cut to `limit` characters, after a whole word: "How likely are
    you to…", not "How likely are you to recomme…". One that is long itself
    is cut inside, as leaving it out would leave little to know it by."""
    if len(text) <= limit:
        return text
    kept = text[: limit - 1]
    if text[limit - 1] != " ":
        whole = kept.rfind(" ")
        kept = kept[:whole] if whole >= limit * 0.6 else kept
    return kept.rstrip(" ,;:([") + "…"


# What a survey question opens with before it asks anything: "On a scale of 0 to 10, where 0 is never,", "To what extent do you agree or disagree that".
_BEFORE_IT_ASKS = re.compile(
    r"((?:[A-Za-z]{0,4}\d{1,3}[a-z]?[.:)]?\s+)?)"
    r"(?:(?:please )?(?:on|using|from) a scale (?:of|from) \w+ ?(?:to|-|\u2013) ?\w+(?: \([^()]{1,80}\))?(?:,? (?:where|with) [^?]{1,120}?)?,"
    r"(?= (?:how|what|to what|do|does|did|would|will|are|is|please|rate|overall|thinking|when|which)\b)"
    r"|to what extent do you (?:dis)?agree(?: or disagree)?(?: that| with the following(?: statements?)?:))\s+(?=\S)", re.IGNORECASE)


def as_asked(text: str) -> str:
    """A question without what it opens with, which says how to answer and
    not what is asked: "Q9. How likely are you to stay?"."""
    opening = _BEFORE_IT_ASKS.match(text)
    return opening[1] + text[opening.end()].upper() + text[opening.end() + 1:] if opening else text


def cut_apart(text: str, others: list[str], limit: int = 60) -> str:
    """A label cut to `limit` characters. Survey questions often differ only
    at the end, so where the plain cut would lose or break the word that
    tells this one from another, the middle goes instead: "How confident do
    you feel BEFORE the workshop?" and "...AFTER..." become "How confident…
    BEFORE the workshop?" and "How confident… AFTER the workshop?"."""
    if len(text) > limit and as_asked(text) not in (bare := [as_asked(o) for o in others]):
        text, others = as_asked(text), bare
    plain = cut_short(text, limit)
    if plain == text:
        return text

    def word_end(words: str, start: int) -> int:
        end = words.find(" ", start)
        return len(words) if end < 0 else end

    # Where the first word that differs from each of the others begins, and whether the plain cut shows that word whole in both.
    starts, lost = {}, False
    for other in others:
        same = 0
        while same < min(len(text), len(other)) and text[same] == other[same]:
            same += 1
        if other == text or same == len(text):
            continue
        at = text.rfind(" ", 0, same + 1) + 1
        starts[at] = max(starts.get(at, 0), len(other))
        lost = lost or max(word_end(text, at), word_end(other, at)) > limit - 1
    if not lost:
        return plain
    head = text[: max(limit // 3, 8)]
    head = (head[: head.rfind(" ")] if " " in head else head).rstrip(" ,;:")
    apart = sorted(at for at in starts if at > len(head))
    if not apart:
        return plain
    # As much of the beginning as fits, and the same amount for the longest of those that begin alike, so that they differ only where they differ.
    longest = max(len(text), *(starts[at] for at in apart))
    room = min(limit - 2 - (longest - apart[0]), apart[0] - 1)
    if room > len(head) and " " in text[: room + 1]:
        head = max(head, text[: text.rfind(" ", 0, room + 1)].rstrip(" ,;:"), key=len)
    whole = f"{head}… {text[apart[0]:]}"
    if len(whole) > limit and len(apart) > 1:       # only the words that differ, and what follows the last of them
        whole = "… ".join([head, *(text[at:word_end(text, at)] for at in apart[:-1]), text[apart[-1]:]])
    return cut_short(whole, limit)


NUMBER_THEM = "If its answers run from low to high, give them numbers first (Data, Change, Number the categories)."

GROUP_DATES = "Group its dates first (Data, Change, Dates and times, Group dates), such as by month."


# The label transforms.py gives a score, unless the person types one.
_A_SCORE = re.compile(r"(.+) \((mean of \d+ questions|total of \d+ questions|0 to 100, from \d+ questions)\)")


class Ctx:
    """One file, read for analysis: the variables' own missing codes set
    aside, the filter applied and the weight alongside."""

    def __init__(self, files, meta: dict, extra_mask: pd.Series | None = None, group_note: str = "", used: set | None = None, shared: dict | None = None,
                 group: dict | None = None):
        self.files = files
        self.meta = meta
        # what the contexts of one run share (the groups of a split file): the sample's strata and clusters, read once
        self.called: dict[str, str] = {}            # what each line of one question asks (asked_of)
        self.asked_when = False                     # or when it was asked: Before the course
        self.shared: dict = shared if shared is not None else {}
        # every variable read for this analysis: what a script needs to know to run it again (reading_of)
        self.used: set = used if used is not None else set()
        self.vars = {v["name"]: v for v in meta["variables"]} if meta else {}
        design = design_of_file(meta)
        self.weight = design["weight"]
        self.kind = design["kind"]                    # survey, or frequency (counts of identical cases)
        self.strata, self.cluster = design["strata"], design["cluster"]
        self.filter = (meta.get("filter") or {}).get("expr") if meta else None
        # {"var", "value"}: the one group a report is being made for (bygroup.py), whose cases are the only ones analysed.
        # It is read from meta, as the filter is, so that every context an analysis makes for itself has it too.
        self.within = meta.get("within") if meta else None
        self.season = 0                               # the periods in a season an analysis over time took, where the options left it to the dates
        self.base = base_of_file(meta)               # valid (cases with an answer) or asked (marked codes count)
        self._extra = extra_mask
        self.group_note = group_note
        self.group = group                            # one group of a split file: the split variables and their values here
        self.against: dict = {}                       # the group a model compares a factor's others with, where it is not the first (models.build_design)
        self.worded: dict[str, list] = {}             # text whose answers were put in the order they run in (levels)
        self._alike: set[str] = set()                # variables with two decimals that short_decimal would write alike
        self._met: dict[str, set] = {}                # every answer levels() was given of such a variable, a layer or a group at a time
        self._cache: dict[tuple, pd.DataFrame] = {}

    @property
    def beside(self) -> list[str]:
        """Every variable the person chose for this analysis (run)."""
        return self.shared.get("beside") or []

    # -- variables
    def var(self, name: str) -> dict:
        if name not in self.vars:
            raise Problem(f"There is no variable called {name} in this file.")
        return self.vars[name]

    def asked_of(self, names: list[str]) -> str:
        """The question that all of these are a line of, or "". From here on
        each is called by what it asks alone, so say the question once."""
        said = [self.label(n) for n in names]
        stem, parts = one_question(said)
        if not stem:
            stem, parts = asked_again(said)
            self.asked_when = bool(stem)
        self.called |= dict(zip(names, parts)) if stem else {}
        return stem

    def scores_among(self, names: list[str]) -> list[str]:
        """A score made here is labelled “engagement (mean of 8 questions)”.
        From here on it is called engagement; this says what each is, to be
        told once."""
        found = [(n, m) for n in names if n in self.vars and n not in self.called and (m := _A_SCORE.fullmatch(self.label(n)))]
        others = {self.label(n) for n in names}
        found = [(n, m) for n, m in found if m[1] not in others]
        self.called |= {n: m[1] for n, m in found}
        return [f"{m[1]} {'runs from' if m[2][0] == '0' else 'is the'} {m[2]}." for _, m in found]

    def label(self, name: str) -> str:
        if name in self.called:
            return self.called[name]
        v = self.var(name)
        return v.get("label") or name

    def short(self, name: str, limit: int = 60) -> str:
        """A label cut to fit. Beside another variable of this analysis whose
        label reads the same as far as the cut, it keeps the part that tells
        them apart (issue #320)."""
        said = cut_apart(self.label(name), [self.label(n) for n in self.beside if n != name], limit)
        if a_question(said) or a_question(self.label(name)) or self.asked_when and name in self.called:             # “After the course” was higher
            self.shared.setdefault("questions", set()).add(said)
        return said

    def short_pair(self, a: str, b: str, limit: int = 60) -> tuple[str, str]:
        """Two labels cut to fit, each telling itself from the other (#277)."""
        la, lb = self.label(a), self.label(b)
        return cut_apart(la, [lb], limit), cut_apart(lb, [la], limit)

    def vlabel(self, name: str, value) -> str:
        if value is None or (isinstance(value, float) and value != value):
            return "Missing"
        values = self.vars.get(name, {}).get("values") or {}
        key = str(json_value(value)) if isinstance(value, (dt.date, np.datetime64)) else code_key(value)       # a day, and not the midnight it began at
        return values[key] if key in values else short_decimal(value) if len(key) > 10 and name not in self._alike else key

    def group_named(self, name: str, value, said: str = "") -> str:
        """A group as the key of a chart has it, away from its variable's
        name: arm 1, where 1 alone could be anything."""
        said = said or self.vlabel(name, value)
        return f"{self.short(name, 24)} {said}" if re.fullmatch(r"-?\d{1,3}", said) else said

    def words(self, *names: str) -> dict:
        """What the points of a rating say, for a chart's value axis to name
        them ({"1": "Never", ...}), where these variables all say the same."""
        said = []
        for n in names:
            v = self.vars.get(n) or {}
            gone = {code_key(m) for m in v.get("missing") or []}
            said.append({k: w for k, w in (v.get("values") or {}).items() if k not in gone and w != k})
        return said[0] if said and all(s == said[0] for s in said) else {}

    def levels(self, name: str, series: pd.Series, most: int = 120) -> list:
        """The distinct values of a variable, in order: words in the order
        they run in where they say it ("Never" before "Always"), and in the
        order of the alphabet where they do not."""
        vals = list(pd.unique(series.dropna()))
        if vals and len(vals) <= most and all(isinstance(v, str) for v in vals):
            met = self._met.setdefault(name, set())
            met.update(vals)
            every = sort_words(list(met))           # the lines of Python name every answer: one left out would be read as blank
            if every != sorted(met):
                self.worded[name] = every
            else:
                self.worded.pop(name, None)
            return sort_words(vals)
        if any(isinstance(v, float) for v in vals) and len({short_decimal(v) for v in vals}) < len(vals):
            self._alike.add(name)               # each group keeps a name of its own
        try:
            return sorted(vals)
        except TypeError:
            return sorted(vals, key=str)

    def told_apart(self, name: str, levels: list, what: str = "value") -> None:
        """Refuse a variable with no two different values among the cases used, and say what else left cases out. The group is
        not named: a report made for each group says this once, of them all (bygroup.py)."""
        if len(levels) > 1:
            return
        if not levels:
            raise Problem(f"No case in use has a value for {self.short(name)}.")
        why = [*(["the filter"] if self.filter else []), *([f"having no {self.short(self.weight)}, which is the weight,"] if self.weight else [])]
        raise Problem(f"{self.short(name)} has only one {what} among the cases used{'' if what == 'group' else f', “{self.vlabel(name, levels[0])}”'}, so there is nothing to tell apart."
                      + (f" Look at which cases are left out by {' or by '.join(why).rstrip(',')}." if why else ""))

    def parts(self, df: pd.DataFrame, by) -> list[tuple]:
        """The cases of each group, as df.groupby(by) gives them, with the
        groups in the order of levels()."""
        names = [by] if isinstance(by, str) else list(by)
        at = [{v: i for i, v in enumerate(self.levels(n, df[n]))} for n in names]
        return sorted(df.groupby(by, sort=True), key=lambda part: [place[k] for place, k in zip(at, part[0] if isinstance(part[0], tuple) else (part[0],))])

    def level_labels(self, name: str, levels: list) -> list[str]:
        return [self.vlabel(name, v) for v in levels]

    @property
    def weighted(self) -> bool:
        """A survey weight is on. (A frequency weight is not "weighted" to
        an analysis: its cases arrive already repeated.)"""
        return bool(self.weight) and self.kind == "survey"

    @property
    def counted(self) -> bool:
        return bool(self.weight) and self.kind == "frequency"

    @property
    def complex(self) -> bool:
        return self.weighted and bool(self.strata or self.cluster)

    def weight_words(self) -> str:
        """The weight as a result names it: "wt", or "wt (strata region, clusters clinic)"."""
        parts = ([f"strata {self.strata}"] if self.strata else []) + ([f"clusters {self.cluster}"] if self.cluster else [])
        return str(self.weight) + (f" ({', '.join(parts)})" if self.weighted and parts else "")

    # -- the base of percentages
    def counted_codes(self, names: list[str]) -> list[str]:
        """Of these variables, the ones whose marked codes count as answers:
        with the file's base set to everyone asked, each that has any."""
        self.shared["percentages"] = True          # so a change of base changes this result (fresh.py)
        if self.base != "asked":
            return []
        return [n for n in dict.fromkeys(names) if n and n in self.vars and (self.vars[n].get("missing") or self.vars[n].get("missing_range"))]

    def whole_scale(self, name: str) -> list[float]:
        """The answers a number question has in the whole file, whoever is in
        use, where they could be points of one scale: a filter or a group in
        which nobody gave the lowest answer does not make the scale shorter.
        None when the filter is on the question itself: what it leaves out
        was meant to go."""
        kept = self.shared.setdefault("whole_scales", {})
        if name not in kept:
            try:
                chosen = bool(self.filter) and name in names_used(self.filter)
            except FormulaError:
                chosen = False
            df = pd.DataFrame() if chosen else apply_missing(self.files.read_frame(self.meta, [name]), self.meta)
            kept[name] = [] if chosen else [float(c) for c in np.sort(df[name].dropna().unique())]
        return kept[name]

    def is_marked(self, name: str, values) -> np.ndarray:
        """True where a value is one of the variable's marked codes."""
        s = values if isinstance(values, pd.Series) else pd.Series(list(values), dtype="float64" if self.var(name)["type"] == "number" else "object")
        return missing_mask(s, self.var(name)).to_numpy(dtype=bool)

    def base_note(self, names: list[str]) -> str:
        """What a table says when marked codes were counted in its base."""
        kept = self.counted_codes(names)
        if not kept:
            return ""
        words = []
        for n in kept:
            v = self.vars[n]
            for c in v.get("missing") or []:
                w = (v.get("values") or {}).get(code_key(c))
                if w and w not in words:
                    words.append(w)
        named = (" (" + ", ".join(f"“{w}”" for w in words[:3]) + ")") if 0 < len(words) <= 3 else ""
        return (f"Percentages are of everyone asked: values marked as missing{named} count as answers, and only blanks are left out. "
                "To leave them out, change the base under Data, Base for percentages.")

    # -- the sampling design
    def sample(self, cluster: str | None = None) -> dict | None:
        """The whole sample's strata and clusters on a weighted file: every
        case with a usable weight, whatever the filter. The cases an analysis
        uses are a domain of it (engine/survey.py). A weight alone is one
        stratum with each case its own cluster, so a group, a filter or a
        missing value is a domain of the whole sample there too, as R's
        survey package has it on a subset (#176).
        cluster: a model's own cluster, used in place of the file's."""
        cluster = cluster or self.cluster
        if not self.weighted:
            return None
        key = ("sample", self.strata, cluster)
        if key not in self.shared:
            names = list(dict.fromkeys(n for n in (self.weight, self.strata, cluster) if n))
            self.var(cluster) if cluster else None
            self.used.update(names)
            df = apply_missing(self.files.read_frame(self.meta, names), self.meta)
            w = pd.to_numeric(df[self.weight], errors="coerce")
            ok = w.notna() & (w > 0)
            for n in (self.strata, cluster):
                if n:
                    ok &= df[n].notna()
            part = df[ok]
            if not len(part):
                raise Problem("No case has a weight" + (", a stratum" if self.strata else "") + (" and a cluster" if cluster else "") + ". Check the design under Data, Weight cases.")
            stratum = pd.factorize(part[self.strata], sort=True)[0] if self.strata else np.zeros(len(part), dtype="int64")
            # A cluster's number can repeat from one stratum to the next (cluster 1 of each region), so
            # clusters are told apart within their stratum (nest = TRUE in R). No clusters named: each case is its own.
            codes = pd.factorize(pd.MultiIndex.from_arrays([stratum, part[cluster].to_numpy()]))[0] if cluster else np.arange(len(part), dtype="int64")
            if cluster:
                clusters_in = pd.Series(codes).groupby(stratum).nunique().reindex(range(int(stratum.max()) + 1), fill_value=0).to_numpy()
            else:                       # each case its own cluster: a stratum has as many as it has cases
                clusters_in = np.bincount(stratum, minlength=int(stratum.max()) + 1)
            # A model's own clusters that are no finer than the file's strata (a survey with countries as
            # strata, and its pooled models are clustered by country) leave one cluster to a stratum and
            # nothing to measure the spread by. The strata are then set aside for that model, which is the
            # design the model was asked for: svydesign(ids = ~country, weights = ~w).
            set_aside = bool(self.strata and cluster and cluster != self.cluster and len(np.unique(codes)) <= len(clusters_in))
            if set_aside:
                stratum = np.zeros(len(part), dtype="int64")
                codes = pd.factorize(part[cluster])[0]
                clusters_in = np.array([len(np.unique(codes))])
            self.shared[key] = {"ok": ok, "stratum": pd.Series(stratum, index=part.index), "cluster": pd.Series(codes, index=part.index),
                                "clusters_in": clusters_in, "strata": int(len(clusters_in)), "clusters": int(len(np.unique(codes))) if cluster else len(codes),
                                "lonely": int(np.sum(clusters_in == 1)), "by": cluster, "set_aside": set_aside}
            whole = survey.Design(stratum, codes, clusters_in, own=not cluster)
            known = self._known(ok, w[ok].to_numpy(dtype="float64"), whole)
            if known is not None:
                self.shared[key].update(known=known, place=pd.Series(np.arange(len(part)), index=part.index))
        return self.shared[key]

    @property
    def matched(self) -> dict | None:
        """What the weight says it was matched to, when the figures are known for certain (#296)."""
        return (self.vars.get(self.weight) or {}).get("matched") if self.weighted else None

    def _known(self, ok: pd.Series, w: np.ndarray, whole: "survey.Design") -> "survey.Known | None":
        """The population figures the weight was matched to, as long as the
        cases still give them. Once a category is recoded, cases are taken
        out or a stratum is missing they no longer do, and the weight is
        then like any other: its standard errors take no credit."""
        matched = self.matched
        if not matched:
            return None
        start, margins = matched["start"], matched["margins"]
        names = list(dict.fromkeys([n for m in margins for n in m["vars"]] + ([start] if start else [])))
        if any(n not in self.vars for n in names):
            return None
        df = apply_missing(self.files.read_frame(self.meta, names), self.meta)[ok]
        base = pd.to_numeric(df[start], errors="coerce").to_numpy(dtype="float64") if start else np.ones(len(df))
        if not np.all(np.isfinite(base) & (base > 0)):
            return None
        codes, blanks, total = [], [], w.sum()
        for m in margins:
            keys = [df[n].map(code_key, na_action="ignore") for n in m["vars"]]
            blank = np.any([k.isna().to_numpy() for k in keys], axis=0)
            place = {tuple(c["at"]): i for i, c in enumerate(m["cells"])}
            at = np.array([len(place) if gone else place.get(cell, -1) for gone, cell in zip(blank, zip(*keys))], dtype="int64")
            if np.any(at < 0) or len(place) != len(m["cells"]):
                return None
            shares = np.array([c["share"] for c in m["cells"]])
            if np.abs(np.bincount(at, weights=w, minlength=len(place) + 1)[: len(place)] / total - shares).max() > STILL_MET:
                return None
            codes.append(at)
            blanks.append(len(place) if blank.any() else None)
        self.used.update(names)
        return survey.Known(w, base, codes, whole, blanks)

    def known_note(self) -> str:
        """What a result says when its standard errors allow for known figures."""
        if not self.matched:
            return ""
        taken = self.shared.get("known_taken") or [bool(self.sample().get("known"))]
        on = list(dict.fromkeys(self.short(n, 40) for m in self.matched["margins"] for n in m["vars"] if n in self.vars))
        if not all(taken):
            return (f"{self.weight} was made to match known population figures, but the cases used here no longer do: some have been changed or taken out since, or have no stratum or cluster. "
                    "Margins of error take no credit for the figures. If the data have changed, make the weight again to put that right.")
        return f"Margins of error allow for the population figures being known ({', '.join(on)}), which narrows those of anything related to them."

    def w(self, frame: pd.DataFrame, cluster: str | None = None) -> np.ndarray:
        """The weights of a frame's cases (a frame from .frame(), or some of
        its rows). With strata or clusters on they carry the cases' design,
        which is how a standard error comes to follow it.
        cluster: a model's own cluster, used in place of the file's."""
        w = frame[WEIGHT_COL].to_numpy(dtype="float64")
        s = self.sample(cluster)
        if s is None:
            return w
        if self.matched:            # a model with clusters of its own may not have what the file's design has: say what was used
            self.shared.setdefault("known_taken", []).append(bool(s.get("known")))
        try:
            return survey.Weights(w, survey.Design(s["stratum"].loc[frame.index].to_numpy(), s["cluster"].loc[frame.index].to_numpy(), s["clusters_in"], own=not s["by"],
                                                         known=s.get("known"), rows=s["place"].loc[frame.index].to_numpy() if s.get("known") else None))
        except KeyError:
            raise RuntimeError("an analysis renumbered its cases, or kept one with no cluster, so their strata and clusters cannot be found")

    def design_note(self, cluster: str | None = None) -> str:
        """What a result says of the design its standard errors followed.
        An analysis that words this itself (a model with its own cluster)
        calls it, and the line is then not added a second time."""
        s = self.sample(cluster)
        if s is None or not (self.strata or s["by"]):
            return ""
        self.shared["said_design"] = True
        bits = ([f"{s['strata']:,} strata ({self.strata})"] if self.strata and not s["set_aside"] else []) + ([f"{s['clusters']:,} clusters ({s['by']})"] if s["by"] else [])
        note = "Standard errors follow the sampling design: " + " and ".join(bits) + "."
        if s["set_aside"]:
            note += f" The file's strata ({self.strata}) are set aside for this model: its clusters are no finer than they are, which would leave nothing to measure the spread by."
        if s["lonely"]:
            note += f" {s['lonely']:,} {'stratum has' if s['lonely'] == 1 else 'strata have'} a single cluster, so {'its' if s['lonely'] == 1 else 'their'} spread is measured about nought, which errs on the cautious side."
        return note

    # -- data
    def _read(self, names: list[str]) -> pd.DataFrame:
        """These variables from the file. Many analyses take theirs one at a
        time, so in all but a long file the next ones are read with them:
        the file is opened once for hundreds, and not once for each."""
        held, room = self.shared.get("read") or {}, AHEAD // max(1, self.n_total())
        if not all(n in held for n in names):
            if len(names) >= room:
                return self.files.read_frame(self.meta, names)
            first = next(n for n in names if n not in held)
            rest = self.beside[self.beside.index(first):] if first in self.beside else self.beside
            some = [n for n in dict.fromkeys([*names, *rest]) if n in self.vars][:room]
            held = self.shared["read"] = dict(self.files.read_frame(self.meta, some).items())
        return pd.DataFrame({n: held[n] for n in names})

    def _base(self, names: list[str], codes: tuple = ()) -> pd.DataFrame:
        for n in names:
            self.var(n)
        need = list(dict.fromkeys(names))
        codes = tuple(n for n in need if n in set(codes))
        extra = []
        for n in (self.weight, self.strata, self.cluster):
            if n and n not in need and n not in extra:
                extra.append(n)
        if self.filter:
            try:
                extra += [n for n in names_used(self.filter) if n in self.vars and n not in need and n not in extra]
            except FormulaError:
                pass
        if self.within and self.within["var"] not in need + extra:
            extra.append(self.within["var"])
        self.used.update(need + extra)
        key = (tuple(need + extra), codes)
        if codes:
            self.shared.setdefault("codes_counted", set()).update(codes)
        if key not in self._cache:
            raw = self._read(need + extra)
            df = apply_missing(raw, self.meta)
            keep = pd.Series(True, index=df.index)
            if self.filter:
                try:
                    keep &= formula_mask(self.filter, df)
                except FormulaError as e:
                    raise Problem(f"The filter on this file no longer works ({e}). Change it or turn it off under Data, Select cases.")
            if self.within:
                keep &= df[self.within["var"]] == self.within["value"]
            if self._extra is not None:
                keep &= self._extra.reindex(df.index, fill_value=False)
            if self.weight:
                w = pd.to_numeric(df[self.weight], errors="coerce")
                without = keep & ~(w > 0) & ~((w == 0) & self.counted)      # a count of nought is nobody, not a slip
                self.shared.setdefault("no_weight", {})[self.group_note] = (int(without.sum()), int(keep.sum()))
                keep &= w > 0
                df = df.assign(**{WEIGHT_COL: w})
            else:
                df = df.assign(**{WEIGHT_COL: 1.0})
            if self.complex:
                keep &= self.sample()["ok"].reindex(df.index, fill_value=False)
            # The filter, the weight and the design read the file with its marked codes set aside, as ever.
            # Only then do the variables whose codes count get them back.
            for n in codes:
                if n not in extra:
                    df[n] = raw[n]
            df = df[keep]
            if self.counted:
                df = self._repeated(df)
            self._cache[key] = df
        df = self._cache[key]
        return df[need + [WEIGHT_COL]]

    def _repeated(self, df: pd.DataFrame) -> pd.DataFrame:
        """A frequency weight: each case as many times as its weight says,
        and a weight of 1 on every row. The rows keep their case's label,
        so a label can now repeat."""
        w = df[WEIGHT_COL].to_numpy(dtype="float64")
        if np.any(np.abs(w - np.round(w)) > 1e-9):
            raise Problem(f"{self.weight} is set as a frequency weight, where 3 means three identical cases, but it holds fractions. "
                          "Choose “Survey weight” under Data, Weight cases, or round it first.")
        counts = np.round(w).astype("int64")
        if counts.sum() > MOST_COUNTED:
            raise Problem(f"The frequency weight stands for {int(counts.sum()):,} cases, which is more than can be analysed here ({MOST_COUNTED:,}). If it is a survey weight, choose that under Data, Weight cases.")
        return df.loc[df.index.repeat(counts)].assign(**{WEIGHT_COL: 1.0})

    def frame(self, names: list[str], *, drop: bool = True, numeric: list[str] | None = None, codes: list[str] | None = None) -> pd.DataFrame:
        """The named variables for the cases an analysis uses, with the
        weight in WEIGHT_COL (1 for every case when no weight is on).
        drop: leave out cases missing any of them (listwise).
        numeric: variables that must be numbers; a text one is refused.
        codes: variables that keep their marked codes as values (from
        counted_codes; only the analyses that count categories pass it)."""
        df = self._base(names, tuple(codes or ())).copy()
        for n in numeric or []:
            if self.var(n)["type"] != "number":
                raise Problem(f"{n} is {'a date' if self.var(n)['type'] == 'date' else 'text'}, and this needs a number.")
        if drop:
            whole, asked = df, list(dict.fromkeys(names))
            df = df.dropna(subset=asked)
            if len(asked) > max(2, len(self.shared.get("gaps", {}).get("names", ()))) and len(df) < 0.5 * len(whole):
                self._gaps(whole, asked, len(df))
        if self.shared.get("weighs") and len(df) >= self.shared.get("rests", {}).get("cases", 1):
            w = df[WEIGHT_COL].to_numpy(dtype="float64")
            self.shared["rests"] = {"cases": len(df), "worth": survey.kish_n(w), "top": float(w.max() / w.sum())}
            resting.set(self.shared["rests"])
        return df

    def only_where(self, names: Iterable[str]) -> dict[str, Only]:
        """Those of the variables that were only for some of the cases, and
        which cases (asked.py). Only the variable that decides counts as one
        the result was made from, and not those looked at beside it."""
        used = set(self.used)
        found = only_where(self._base, self.vars, names)
        self.used.clear()
        self.used.update(used, (o.by for o in found.values()))
        return found

    def _gaps(self, df: pd.DataFrame, names: list[str], kept: int) -> None:
        """Notes that most cases lack an answer to one of several variables,
        which one is the most to blame, and how many there would be without it."""
        gone = df[names].isna()
        some = int((~gone.all(axis=1)).sum())
        if kept < 0.5 * some:
            without = {n: int((gone[n] & (gone.sum(axis=1) == 1)).sum()) for n in names}
            most = max(names, key=lambda n: (without[n], int(gone[n].sum())))
            self.shared["gaps"] = {"names": names, "kept": kept, "of": some, "most": most, "gaps": int(gone[most].sum()), "without": kept + without[most]}

    def n_total(self) -> int:
        return int(self.meta.get("rows", 0))

    def code_intro(self, names: list[str], codes: list[str] | None = None, respelt: dict[str, dict] | None = None) -> str:
        """The opening lines of the sketch (sketch.py): reading the file and
        applying its missing codes, filter and weight.
        codes: the variables whose marked codes the analysis counted as
        answers (counted_codes), which the sketch must then leave in.
        respelt: for a variable, each spelling the analysis read as another."""
        from .sketch import literal, weight_lines

        lines = ["import numpy as np", "import pandas as pd", "", "# Download this file from Tally as CSV (codes, not labels), then:",
                 'df = pd.read_csv("your-file.csv")']
        kept = set(codes or [])
        for n in dict.fromkeys(names):
            v = self.vars.get(n) or {}
            if n in kept:
                lines.append(f"# {n}: its marked codes stay in, because the file's percentages are of everyone asked")
                continue
            if v.get("missing"):
                lines.append(f"df[{n!r}] = df[{n!r}].mask(df[{n!r}].isin({list(v['missing'])!r}))  # its missing codes")
            if v.get("missing_range"):
                lo, hi = v["missing_range"]
                lines.append(f"df[{n!r}] = df[{n!r}].mask(df[{n!r}].between({'-np.inf' if lo is None else repr(lo)}, {'np.inf' if hi is None else repr(hi)}))  # its missing range")
            if (respelt or {}).get(n):
                lines += ["# One spelling for each answer", f"df[{n!r}] = df[{n!r}].replace({dict(sorted(respelt[n].items()))!r})"]
            if n in self.worded:
                lines.append(f"df[{n!r}] = pd.Categorical(df[{n!r}], categories={self.worded[n]!r}, ordered=True)  # the order its words run in")
        if self.filter:
            lines.append(f"# Select cases first, which these lines do not do: {' '.join(str(self.filter).split())}")
        if self.within:
            lines.append(f"df = df[df[{self.within['var']!r}] == {literal(self.within['value'])}]  # one group: {within_words(self)}")
        for n, k in (self.group or {}).items():
            lines.append(f"df = df[df[{n!r}] == {literal(k)}]  # the first group; the file is split by {n}")
        lines += weight_lines(self)
        opening = "\n".join(lines) + "\n"
        self.shared.setdefault("openings", []).append(opening)
        return opening


def reading_of(meta: dict, used: set, named: set | None = None) -> dict:
    """How the file was being read when an analysis ran: its weight, filter
    and split, and what was known of each variable the analysis read. With
    the data, the analysis's name and the person's choices, this is all it
    takes to run the analysis again and get the same figures
    (engine/replay.py writes it into the script a person can download).
    named: the variables the person's choices name, where the caller knows
    them; left out, every variable read keeps its value labels."""
    design = design_of_file(meta)
    by_design = {n for n in [design["weight"], design["strata"], design["cluster"]] if n}
    # The weight, the strata and the clusters are read for their codes alone. Their value labels are in no
    # result, and on a file of several pooled survey waves the strata can have one for each country in each wave (545 lines of
    # a script). So a variable that is read only for the design goes without them; one the person also put
    # in the analysis, or split the file by, keeps them.
    codes_only = set() if named is None else by_design - set(named) - set(meta.get("split") or [])
    used = set(used) | by_design | set(meta.get("split") or [])
    variables = {}
    for v in meta["variables"]:
        if v["name"] not in used:
            continue
        d = {"type": v["type"], "measure": v["measure"]}
        if v.get("label"):
            d["label"] = v["label"]
        if v.get("values") and v["name"] not in codes_only:
            d["values"] = dict(v["values"])
        if v.get("missing"):
            d["missing"] = list(v["missing"])
        if v.get("missing_range"):
            d["missing_range"] = list(v["missing_range"])
        if v["type"] == "number":
            d["decimals"] = int(v.get("decimals") or 0)
        if v.get("matched") and v["name"] == design["weight"]:
            d["matched"] = v["matched"]
        variables[v["name"]] = d
    out = {"weight": design["weight"], "filter": (meta.get("filter") or {}).get("expr") or None,
           "split": list(meta.get("split") or []), "variables": variables}
    if base_of_file(meta) == "asked":
        out["base"] = "asked"
    asked = [{"label": s.get("label") or s["name"], "vars": list(s["vars"]), **({"kind": "dichotomy", "counted": s.get("counted", 1)} if s.get("kind") == "dichotomy" else {})} for s in meta.get("sets") or [] if set(s.get("vars") or []) & set(used if named is None else named)]
    if asked:
        out["sets"] = asked                         # the questions these variables are answers to, which a result is named after
    if design["weight"] and (design["kind"] != "survey" or design["strata"] or design["cluster"]):
        out["design"] = {"kind": design["kind"], "strata": design["strata"], "cluster": design["cluster"]}
    return out


def within_words(ctx: Ctx) -> str:
    """The one group a report is being made for, as a reader sees it: "Region: North"."""
    return f"{ctx.short(ctx.within['var'])}: {ctx.vlabel(ctx.within['var'], ctx.within['value'])}"


# ---------------------------------------------------------------- running one

def clean_targets(label: str, raw) -> list[dict] | None:
    """A targets option as it is kept: for each variable, or set of crossed
    variables, a figure for each category, by the category's code:
    [{"vars": ["gender"], "cells": [{"at": ["1"], "share": 51.0}, ...]}].
    A figure not typed yet is None."""
    out = []
    for item in raw if isinstance(raw, list) else []:
        names = [n for n in (item.get("vars") or []) if isinstance(n, str)] if isinstance(item, dict) else []
        if not names or len(out) >= 50:
            continue
        cells = []
        for c in (item.get("cells") or [])[:5000]:
            at = [str(a) for a in c.get("at") or []] if isinstance(c, dict) else []
            if len(at) != len(names):
                continue
            share = c.get("share")
            if share in ("", None):
                share = None
            else:
                try:
                    share = float(share)
                except (TypeError, ValueError):
                    raise Problem(f"“{label}” needs a number for each category.")
                if not 0 <= share < 1e15:
                    raise Problem(f"“{label}” needs a number of nought or more for each category.")
            cells.append({"at": at, "share": share})
        out.append({"vars": names, "cells": cells})
    return out or None


# What an option that is more than one value takes, for a program that asks (assistant.py).
FORMS = {
    "groups": '[{"name": "Trust", "items": ["q1", "q2", "q3"]}, {"name": "Worry", "items": ["q4", "q5"]}]: every variable in the slot, by name, in at least one group',
    "paths": '[{"to": "Support", "from": ["Trust", "age"]}]: one entry for each thing that something leads to, by name: a variable in the slot, or a group named in the groups option (Factor 1, Factor 2 and so on where it was given no name)',
    "targets": '[{"vars": ["gender"], "cells": [{"at": ["1"], "share": 51}, {"at": ["2"], "share": 49}]}]: one entry for each variable in the slot (one for them all when it asks for combinations), and in it a figure for each category, by its code as text',
}


def clean_groups(label: str, raw, names: list[str]) -> list[dict] | None:
    """A groups option as it is kept: the slot's variables sorted into named
    groups, [{"name": "Trust", "items": ["q1", "q2"]}, ...]. A variable may
    be in several. Anything else is refused and never passed over, because
    the analysis would then fit something that was not asked for."""
    if not raw:
        return None
    if not isinstance(raw, list) or len(raw) > 50 or not all(isinstance(g, dict) and isinstance(g.get("items"), list) and all(isinstance(n, str) for n in g["items"]) for g in raw):
        raise Problem(f"“{label}” takes a list of up to 50 groups, such as {FORMS['groups'].split(']: ')[0]}].")
    out = [{"name": " ".join(str(g.get("name") or "").split())[:60], "items": list(dict.fromkeys(g["items"]))} for g in raw]
    strange = next(((g["name"], n) for g in out for n in g["items"] if n not in names), None)
    if strange:
        raise Problem(f"{strange[1]} is under {f'“{strange[0]}”' if strange[0] else 'a group'} in “{label}”, but is not one of the variables chosen.")
    return out


def clean_paths(label: str, raw, names: list[str]) -> list[dict]:
    """A paths option as it is kept: [{"to": "Support", "from": ["Trust",
    "age"]}, ...], each thing led to once. names: what there is to choose
    from. Anything else is refused, as a groups option's is."""
    if not raw:
        return []
    if not isinstance(raw, list) or len(raw) > 200 or not all(isinstance(g, dict) and isinstance(g.get("to"), str) and isinstance(g.get("from"), list) and all(isinstance(n, str) for n in g["from"]) for g in raw):
        raise Problem(f"“{label}” takes a list such as {FORMS['paths'].split(']: ')[0]}].")
    out: dict[str, list[str]] = {}
    for g in raw:
        to = " ".join(g["to"].split())
        for n in [to, *g["from"]]:
            if " ".join(n.split()) not in names:
                raise Problem(f"{n or 'Something with no name'} is in “{label}”, but is not one of the variables or factors in the model.")
        held = out.setdefault(to, [])
        held += [x for n in g["from"] if (x := " ".join(n.split())) not in held]
        if to in held:
            raise Problem(f"{to} cannot lead to itself.")
    return [{"to": to, "from": by} for to, by in out.items() if by]


def group_names(groups: list[dict] | None, items: list[str]) -> list[str]:
    """What a groups option's groups are called: a name of their own, or their number."""
    return [g["name"] or f"Factor {j + 1}" for j, g in enumerate(groups or [{"name": ""}])] if items else []


def clean_spec(proc: Procedure, spec: dict, ctx: Ctx | None) -> dict:
    """The person's choices, checked against what the analysis accepts."""
    spec = spec if isinstance(spec, dict) else {}
    slots_in = spec.get("slots") if isinstance(spec.get("slots"), dict) else {}
    opts_in = spec.get("options") if isinstance(spec.get("options"), dict) else {}
    slots = {}
    for s in proc.slots:
        names = slots_in.get(s.id) or []
        if isinstance(names, str):
            names = [names]
        names = [n for n in dict.fromkeys(names) if isinstance(n, str)]
        if len(names) < s.min:
            need = "a variable" if s.min == 1 else f"at least {s.min} variables"
            raise Problem(f"Put {need} in “{s.label}”.")
        if s.max is not None and len(names) > s.max:
            raise Problem(f"“{s.label}” takes {'one variable' if s.max == 1 else f'up to {s.max} variables'}.")
        if ctx is not None:
            for n in names:
                v = ctx.var(n)
                if v["type"] not in s.types:
                    kind = {"number": "a number", "text": "text", "date": "a date"}[v["type"]]
                    raise Problem(f"{n} is {kind}, which “{s.label}” cannot take." + (f" {NUMBER_THEM}" if v["type"] == "text" and "number" in s.types else f" {GROUP_DATES}" if v["type"] == "date" and set(s.measures) & {"nominal", "ordinal"} else ""))
        slots[s.id] = names
    options = {}
    for o in proc.options:
        v = opts_in.get(o.id, o.default)
        if o.type == "check":
            v = bool(v)
        elif o.type == "number":
            if v in ("", None):
                if o.required:
                    raise Problem(o.required)
                v = o.default
            if v is not None:
                try:
                    v = float(v)
                except (TypeError, ValueError):
                    raise Problem(f"“{o.label}” needs a number.")
                if o.above is not None and not v > o.above:
                    raise Problem(o.required)
                if o.min is not None and v < o.min or o.max is not None and v > o.max:
                    raise Problem(f"“{o.label}” must be between {o.min:g} and {o.max:g}." if o.min is not None and o.max is not None else f"“{o.label}” is out of range.")
                if o.share and v >= 1:
                    v /= 100
        elif o.type == "select":
            allowed = [c[0] for c in o.choices]
            if v not in allowed:
                v = o.default
        elif o.type == "checks":
            allowed = [c[0] for c in o.choices]
            v = [x for x in (v if isinstance(v, list) else o.default or []) if x in allowed]
        elif o.type == "targets":
            v = clean_targets(o.label, v)
        elif o.type == "groups":
            v = clean_groups(o.label, v, slots.get(o.of) or [])
        elif o.type == "paths":
            grouped = next((x for x in proc.options if x.id == o.with_), None)
            v = clean_paths(o.label, v, (group_names(options.get(o.with_), slots.get(grouped.of) or []) if grouped else []) + (slots.get(o.of) or []))
        else:
            v = "" if v is None else str(v)[:2000]
        options[o.id] = v
    for ids, message in proc.one_of:
        if not any(slots.get(i) for i in ids):
            raise Problem(message)
    return {"slots": slots, "options": options}


def keep_effects(files, meta: dict, result: Result) -> dict:
    """Add the variables an analysis asked to save to the file, and make the
    new file it asked for. Returns what was done, for the result."""
    done: dict = {}
    if result.save:
        with files.changing(meta["id"]):
            # A long analysis leaves time to change the file. What was changed about it is built on; if its
            # cases were, the values worked out may belong to others by now, so they are not saved.
            now = files.read_meta(meta["id"])
            if now.get("tag") == meta.get("tag"):
                # meta stays as the analysis was given it: what the result says about its filter, weight and base,
                # and its script, are about that and not about what was changed meanwhile.
                done.update(save_variables(files, now, result.save))
            else:
                done["not_saved"] = [item["name"] for item in result.save]
    if result.new_file:
        made = files.create(result.new_file["name"], result.new_file["frame"], result.new_file.get("known"), {"kind": "analysis", "from": meta.get("id")})
        done["new_file"] = {"id": made["id"], "name": made["name"]}
    return done


def save_variables(files, meta: dict, items: list[dict]) -> dict:
    """The variables an analysis worked out, at the end of the file."""
    from ..datasets import safe_var_name

    done: dict = {}
    df = files.read_frame(meta)
    taken = {c.lower() for c in df.columns}
    known, names = {}, []
    for item in items:
        name = safe_var_name(item["name"], taken)
        values = item["values"]
        df[name] = values[~values.index.duplicated()].reindex(df.index)       # a frequency weight repeats a case's label
        known[name] = {"label": item.get("label") or "", "measure": item.get("measure") or "scale", **({"values": item["value_labels"]} if item.get("value_labels") else {}),
                       **({"matched": item["matched"]} if item.get("matched") else {})}
        names.append(name)
        if item.get("weight"):              # a weight, to be used from now on; the sample's strata and clusters still hold
            design = design_of_file(meta)
            meta["weight"] = done["weight"] = name
            meta["design"] = {"kind": "survey", "strata": design["strata"], "cluster": design["cluster"]} if design["strata"] or design["cluster"] else None
    files.save(meta, df, known=known, step={"op": "save_from_analysis", "say": f"{', '.join(names)} saved from an analysis." + (f" Cases are weighted by {done['weight']}." if done.get("weight") else "")})
    done["saved"] = names
    done["without"] = int((~df.index.isin(items[0]["values"].index)).sum())       # cases the analysis did not use
    return done


# "How stressed are you (1 to 10)", "On a scale of 1 to 10, how likely are you to ...": asked, though its mark has gone. "Is in work" and "What if score" are names.
_ASKED = re.compile(r"(?:.*[,:.]\s+)?(?:(?:how|what|which|who|where|when|why)\b(?:\s+\S+){0,6}?\s+(?:is|are|was|were|do|does|did|have|has|would|will|can|could|should)\s+(?:you|your|the|this|there|they|it|we)\b"
                    r"|(?:is|are|was|were|do|does|did|have|has|would|will|can|could|should)\s+(?:you|your|there|they|we)\b)", re.I | re.S)

# "Please say how far you agree [The course was clear]", "I feel valued at work", "My manager listens to me", "The pace was right": what people were
# asked to do, or a statement they were asked about. "The rest" and "My score" are names.
_PUT_TO_THEM = re.compile(r"(?:(?:Overall|In general|Generally),?\s+)?(?:[Pp]lease\s+\w+\s+\S|[Tt]o what extent\b|(?:[Hh]ow|[Tt]hinking)\s+(?:satisfied|likely|often|much|far|important|easy|about)\b(?:\s+\S+){2}"
                          r"|I(?:['’](?:m|ve|d|ll))?\s+[a-z]\S*\s+\S|(?:We|You|They)\s+[a-z]\S*\s+\S|(?:[Mm]y|[Oo]ur|Your|People)\s+(?:[a-z]\S*\s+){1,3}(?:[a-z]+[^s\W]s|have|are|can|do|will)\s+\S"
                          r"|(?:[Tt]he|[Tt]his|[Ii]t|[Tt]here)\s+(?:[a-z]\S*\s+){0,4}(?:(?:is|are|was|were|has|have|does|did|should|made|helped|met)\s+\S|[a-z]+ed\s+(?:to\s+(?:me|us|my|our|what)|me|my|us|our|that|[a-z]+ly)\b))")


def a_question(said: str) -> bool:
    """Whether a label is a question somebody was asked, or a statement put to them, which needs quotation marks in a sentence."""
    return "?" in said or bool(_ASKED.match(said)) or bool(_PUT_TO_THEM.match(said))


def quoted(text: str, questions) -> str:
    """A question named in the middle of a sentence goes in quotation marks:
    "match on “How old are you?”." and not "match on How old are you?.".
    What a form exports has a question for every variable's label."""
    if not questions:
        return text
    named = "|".join(re.escape(q) for q in sorted(questions, key=lambda q: (-len(q), q)))
    return re.sub(rf"(?<![“\w])(?:{named})(?![”\w])", lambda m: f"“{m.group()}”", text)


def quote_questions(blocks: list[dict], questions) -> None:
    """The same in all of a result's sentences; a table's or a chart's title is no sentence."""
    for b in blocks:
        where, keys = (b, ("text",)) if b.get("type") in ("sentence", "notice") else (b["chart"], ("headline", "description")) if b.get("type") == "chart" else ({}, ())
        for key in keys:
            if where.get(key):
                where[key] = quoted(where[key], questions)


def weight_warning(ctx: Ctx, lost_only: bool = False) -> list[str]:
    """What a weighted result has to say of the weight before anything else:
    that cases were left out for want of one, and that so few cases carry it
    that a test means nothing."""
    out = []
    lost, asked = (ctx.shared.get("no_weight") or {}).get(ctx.group_note, (0, 0))
    if lost:
        out.append(f"{lost:,} of {asked:,} cases {'has' if lost == 1 else 'have'} no weight above zero ({ctx.weight}), so {'it is' if lost == 1 else 'they are'} not in this result.")
    rests = ctx.shared.get("rests") if not lost_only else None
    if rests and rests["worth"] < ENOUGH and rests["worth"] < 0.5 * rests["cases"]:
        out.append(f"Do not rely on this result. The weight is so uneven that {rests['cases']:,} cases are worth about {max(1, round(rests['worth'])):,}"
                   + (f", and one case carries {100 * rests['top']:.0f}% of it" if rests["top"] >= 0.1 else "") + ". Check the weight for a slip, or trim it, before you use any figure or test here.")
    return out


def few_warning(ctx: Ctx, blocks: list[dict]) -> list[str]:
    """The groups of a model with too few cases to say much of (models._few),
    unless the result says so already (describe.small_base_notice)."""
    said = [b["text"] for b in blocks if b["type"] == "notice"]
    return [f"{ctx.short(name)} has fewer than 10 cases in {', '.join(few[:5])}{f' and {len(few) - 5} more' if len(few) > 5 else ''}. What the model says of {'that group' if len(few) == 1 else 'those groups'} is too uncertain to rely on, however small its p."
            for name, few in (ctx.shared.get("few") or {}).items() if not any(re.match(rf"\d+ groups? of {re.escape(ctx.short(name))} ha(s|ve) fewer than", t) for t in said)]


def gaps_warning(ctx: Ctx, blocks: list[dict]) -> list[str]:
    """Where an analysis of several variables uses fewer than half of the
    cases, for want of an answer to one or another of them. Each may look
    well answered by itself, so nothing else would show it."""
    g = ctx.shared.get("gaps")
    if not g or any("left out for lack" in b.get("text", "") for b in blocks):
        return []
    kept, of, without = g["kept"], g["of"], g["without"]
    return [f"Only {kept:,} of {of:,} cases {'has' if kept == 1 else 'have'} an answer to all {len(g['names'])} of the variables here, so the rest are left out. "
            + (f"{ctx.short(g['most'], 40)} is given only where {only}, so this is about those cases." if (only := ctx.only_where([g["most"]]).get(g["most"])) else
               f"Without {ctx.short(g['most'], 40)}, {without:,} could be used." if without >= max(1.25 * kept, kept + 5) else "They are missing here and there, so no single variable is to blame.")]


def of_years(meta: dict, names: list[str]) -> tuple[float, float] | None:
    """The first and the last year among the variables an analysis is of,
    where any of them holds years: whole numbers, every one from 1600 to 2199."""
    ends = []
    for v in meta["variables"]:
        st = v.get("stats") or {}
        low, high = ((st.get("said") or st).get(k) for k in ("min", "max"))        # said: without the codes for no answer, such as 9999
        if v["name"] in names and v["type"] == "number" and not v.get("decimals") and low is not None and high is not None and 1600 <= low <= high < 2200:
            ends.append((low, high))
    return (min(low for low, _ in ends), max(high for _, high in ends)) if ends else None


_HOW_FAR = re.compile(r"\b(high(er|est)?|low(er|est)?|averages?|mean|medians?|middle|rises?|falls?|goes up|more|less)\b", re.I)


def back_to_front(ctx: Ctx, res: Result, names: list[str]) -> None:
    """Where 1 is Strongly agree and 5 Strongly disagree, the group with the
    highest average agrees the least. Said once, under the plain answer."""
    plain = [b["text"] for b in res.blocks if b.get("plain")]
    if not any(_HOW_FAR.search(t) for t in plain):
        return
    found: dict[tuple, list[str]] = {}
    for n in dict.fromkeys(names):
        v = ctx.vars.get(n) or {}
        if v.get("type") != "number" or v.get("measure") == "nominal" or not v.get("values") or not any(ctx.short(n) in t for t in plain):
            continue
        gone = {code_key(c) for c in v.get("missing") or []}
        named = sorted((float(c), str(w)) for c, w in v["values"].items() if c not in gone and re.fullmatch(r"-?\d+(\.\d+)?", c) and not no_answer(w))
        turn = in_order(tuple(w for _, w in named)) if len(named) > 1 else None
        if turn is not None and not turn.beside and turn.steps == tuple(w for _, w in reversed(named)):
            found.setdefault((named[0], named[-1]), []).append(n)
    if not found:
        return
    ((low, best), (high, worst)), those = max(found.items(), key=lambda x: len(x[1]))
    these = f"On {ctx.short(those[0])}," if len(those) == 1 else "On these questions," if len(those) > 2 else f"On {ctx.short(those[0])} and {ctx.short(those[1])},"
    res.plain(f"{these} {high:g} is “{worst}” and {low:g} is “{best}”, so a higher figure is nearer “{worst}”.")


# Where several lines of one question go in together, the box they go in. Each is then called by what it asks, and the question is told once.
ONE_QUESTION = {"descriptives": ("vars",), "explore": ("vars",), "means": ("vars",), "correlations": ("vars",), "net_score": ("vars",), "yes_share": ("vars",), "reliability": ("items",), "factor": ("vars",), "friedman": ("measures",), "cochran_q": ("measures",),
                "anova_repeated": ("measures",), "ttest_paired": ("first", "second"), "paired_change": ("first", "second"), "wilcoxon": ("first", "second"),
                **dict.fromkeys(("summary_table", "ttest_independent", "mann_whitney", "kruskal_wallis", "median_test", "anova_oneway"), ("vars",))}


def _say_the_question(blocks: list[dict], stem: str, when: bool = False) -> None:
    """The question that all of them ask, under the first table and over each chart."""
    if table := next((b for b in blocks if b["type"] == "table"), None):
        table["footnotes"] = [*(table.get("footnotes") or []), f"Each of these is {'when people were asked' if when else 'a line of'} “{stem}”."]
    for b in blocks:
        if b["type"] == "chart":
            b["chart"]["title"] = f"{stem}{'' if stem[-1] in '.?!:' else ':'} {b['chart']['title']}" if b["chart"].get("title") else stem


def run(proc_id: str, spec: dict, files=None, meta: dict | None = None, keep: bool = False, offers: list | None = None) -> dict:
    """Run one analysis and return its result as JSON-ready data. With a
    split on the file, it runs once per group and the results follow one
    another under a heading each. keep: also save the new variables or the
    new file the analysis offers (never with a split on). offers: a list
    that is given what the analysis had to save, when keep is off."""
    from . import rsketch
    from .sketch import finish

    procs = load_all()
    if proc_id not in procs:
        raise Problem("There is no analysis by that name.", 404)
    proc = procs[proc_id]
    if proc.needs_file and meta is None:
        raise Problem("Open a file first.")
    if not proc.needs_file:             # nothing in it is of the file that happens to be open: no source, no filter, and never out of date
        meta = None
    used: set = set()
    shared: dict = {}
    ctx = Ctx(files, meta, used=used, shared=shared) if meta is not None else None
    spec = clean_spec(proc, spec, ctx if proc.needs_file else None)
    shared["beside"] = list(dict.fromkeys(n for box in spec["slots"].values() for n in box))

    def one(c):
        dated = years.set(of_years(c.meta, shared["beside"]) if c is not None else None)
        # With strata, clusters or known population figures on, an estimate made without them stops the analysis (engine/survey.py).
        rests = resting.set(None)
        for said in ("rests", "few", "gaps"):               # what the last group of a split file had to say
            shared.pop(said, None)
        shared["weighs"] = c is not None and c.weighted and proc.weights == "survey"
        guard = survey.expects_design.set(bool(c is not None and proc.weights == "survey" and (c.complex or (c.matched and c.sample().get("known")))))
        try:
            lines = [n for box in ONE_QUESTION.get(proc.id, ()) for n in spec["slots"].get(box) or []]
            stem = c.asked_of(lines) if c is not None and len(lines) > 1 and not of_one_thing([c.label(n) for n in lines])[0] else ""
            scores = c.scores_among(shared["beside"]) if c is not None else []
            r = proc.fn(c, spec["slots"], spec["options"])
            if table := next((b for b in r.blocks if b["type"] == "table"), None) if scores else None:
                table["footnotes"] = [*(table.get("footnotes") or []), *scores]
            if stem:
                _say_the_question(r.blocks, stem, c.asked_when)
            warned = [] if c is None else [*gaps_warning(c, r.blocks), *few_warning(c, r.blocks), *(weight_warning(c) if c.weight and proc.weights != "none" else [])]
            try:
                r.r = rsketch.write(proc, c, spec["slots"], spec["options"])
            except Exception:                       # a result is worth more than the lines beside it
                if rsketch.strict:
                    raise
                logging.getLogger(__name__).exception("the R for %s could not be written", proc.id)
            if c is not None:
                back_to_front(c, r, shared["beside"])
            if c is not None:                       # first, before any figure they bear on
                r.blocks[:0] = [{"type": "notice", "level": "warn", "text": t} for t in warned]
            return r
        except Problem as e:
            if e.args and isinstance(e.args[0], str):
                e.args = (quoted(e.args[0], shared.get("questions")), *e.args[1:])
            raise
        except FormulaError as e:
            raise Problem(str(e))
        except (np.linalg.LinAlgError, ZeroDivisionError, FloatingPointError):
            raise Problem("The sums could not be done on these data: there is too little variation, or some variables repeat one another exactly.")
        except MemoryError:
            raise Problem("This analysis needs more memory than this computer has free for it. Try fewer variables or a sample of cases.", 413)
        finally:
            survey.expects_design.reset(guard)
            resting.reset(rests)
            years.reset(dated)

    split = [s for s in (meta.get("split") or [])] if (meta and proc.split and proc.needs_file) else []
    if not split:
        result = one(ctx)
    else:
        base = Ctx(files, meta, used=used, shared=shared)
        groups_df = base.frame(split, drop=True)
        result = None
        seen = 0
        for key, part in base.parts(groups_df, split):
            key = key if isinstance(key, tuple) else (key,)
            seen += 1
            if seen > 50:
                raise Problem("The split on this file makes more than 50 groups. Split by fewer variables, or turn the split off.")
            note = ", ".join(f"{base.short(n, 40)} = {base.vlabel(n, k)}" for n, k in zip(split, key))
            sub = Ctx(files, meta, extra_mask=pd.Series(True, index=part.index[~part.index.duplicated()]), group_note=note, used=used, shared=shared, group=dict(zip(split, key)))
            try:
                r = one(sub)
            except Problem as e:
                r = Result(proc.title, proc.id).notice(f"Not run for this group: {e}", "warn")
            if result is None:
                result = Result(r.title, proc.id)
            if not result.code:             # the first group there is a result for
                result.code, result.unsaid, result.r = r.code, r.unsaid, r.r
            for block in r.blocks:
                if block.get("type") == "chart":
                    block["chart"]["group"] = note           # for its subtitle (results.stamp_charts)
            result.heading(note)
            result.extend(r)
        if result is None:
            raise Problem("No cases are left once the split variables' missing values are set aside.")
        if base.weight and proc.weights != "none":              # a case with no weight is in none of the groups
            result.blocks[:0] = [{"type": "notice", "level": "warn", "text": t} for t in weight_warning(base, lost_only=True)]
    result.procedure = proc.id
    result.code = finish(proc, ctx, spec["slots"], result.unsaid, result.code) if proc.needs_file else result.code
    # Every variable the person's choices name: in a box, or as the value of an option. How the file was read is
    # noted before the result adds to it, or a script of it would ask for the variables it made.
    named = {n for box in (spec.get("slots") or {}).values() for n in box} | {v for v in (spec.get("options") or {}).values() if isinstance(v, str)}
    reading = reading_of(meta, used, named) if meta is not None else None
    counts = ctx is not None and ctx.counted and proc.weights != "none"       # "none": it read the file with its weight set aside
    effects = {}
    if offers is not None and (result.save or result.new_file):
        offers.append("variables" if result.save else "file")
    if keep and meta is not None and (result.save or result.new_file):
        if split:
            result.notice("Nothing was saved, because the file is split into groups. Turn the split off under Data to save.", "warn")
        else:
            effects = keep_effects(files, meta, result)
            if effects.get("saved"):
                without = effects.pop("without")
                left = f" {without:,} of the file's {files.read_meta(meta['id'])['rows']:,} cases {'was' if without == 1 else 'were'} not in the analysis and {'is' if without == 1 else 'are'} missing there." if without else ""
                result.notice("Saved to the file as " + ", ".join(effects["saved"]) + "." + left + (f" The file is now weighted by {effects['weight']}." if effects.get("weight") else ""))
            if effects.pop("not_saved", None):
                result.notice("Nothing was saved to the file, because its data changed while this was running. Run it again to save.", "warn")
            if effects.get("new_file"):
                result.notice(f"A new file, “{effects['new_file']['name']}”, is in your files.")
    if ctx is not None and proc.weights == "ignored" and ctx.weighted:
        result.blocks.insert(0, {"type": "notice", "level": "warn", "text": f"This analysis has no weighted form, so the weight ({ctx.weight}) was not used here" + (", nor the strata and clusters." if ctx.complex else ".")})
    margins = proc.margins and not shared.get("no_margins")       # an analysis that gives them only when asked says when it gave none
    if counts and proc.needs_file:
        result.blocks.insert(0, {"type": "notice", "level": "info", "text": f"Each case is counted as many times as {ctx.weight} says (a frequency weight), so N is the number of cases counted."})
    elif ctx is not None and ctx.complex and proc.weights == "survey" and margins and not shared.get("said_design"):
        result.notice(ctx.design_note())
    if ctx is not None and ctx.matched and proc.weights == "survey" and margins:
        result.notice(ctx.known_note())
    for step in result.next:                # a variable just saved goes by the name it was given
        if (effects.get("saved") or [None])[0] and "apply" in step:
            step["apply"] = {k: v.replace("{saved}", effects["saved"][0]) if isinstance(v, str) else v for k, v in step["apply"].items()}
    result.next = [step for step in result.next if "{saved}" not in str(step)]
    out = result.to_dict()
    quote_questions(out["blocks"], shared.get("questions"))
    out["spec"] = spec
    out.update(effects)
    if meta is not None:
        out["context"] = {"weight": ctx.weight if (proc.weights == "survey" or counts) else None, "filter": (meta.get("filter") or {}).get("expr"), "split": split}
        if words := chosen.in_words(out["context"]["filter"], meta.get("variables") or []):
            out["context"]["filter_words"] = words
        if out["context"]["weight"] and counts:
            out["context"]["kind"] = "frequency"
        if out["context"]["weight"] and ctx.complex:
            out["context"].update({k: v for k, v in (("strata", ctx.strata), ("cluster", ctx.cluster)) if v})
        if shared.get("codes_counted"):
            out["context"]["base"] = "asked"
        if ctx.within:
            out["context"]["within"] = within_words(ctx)
        out["reading"] = reading
        if shared.get("percentages"):
            out["percentages"] = True
    stamp_charts(out["blocks"], out.get("context"), meta.get("name") if meta is not None else None)
    return out
