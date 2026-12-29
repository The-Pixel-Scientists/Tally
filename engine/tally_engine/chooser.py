"""The test chooser: from what someone wants to find out, and the variables
they put forward, to the analysis that fits, with the reason in plain words.

Nothing here is clever. It is the decision table from any statistics
textbook, written down: the kind of question, how each variable is measured
(nominal, ordinal or scale) and how many groups there are decide the test.
The page shows the first suggestion as the recommendation and the rest as
"or"; choosing one opens that analysis with the variables already in place.

Two rules sit on top of the table. What it recommends is an analysis that
runs: one that refuses these variables, because there are more groups than
it can take, say, is moved below those that run, with its reason (refusal,
suggest_tried). And on a file with a survey weight on, an
analysis that cannot use the weight describes the sample and not the
population, so it is never the recommendation while another suggestion can
use the weight: it moves below those, and says why. There, an outcome with a
few ordered answers ("very", "somewhat", "not at all") is first compared as
shares in a crosstab, whose test allows for the weight, before any test on
ranks, which does not.
"""

from __future__ import annotations

import copy
import datetime as dt
import itertools
import json
import numbers
import re
import threading
from collections import OrderedDict

from . import amounts, beginnings, counted, dated, made_of, studies, worked_out
from .textfiles import a_count, amounts_to_add
from .textfiles import two_dates as periods_from_to, years_typed
from .datasets import Problem, a_questions_mark, code_key, text_key
from .procedures import NUMBER_THEM, a_question, design_of_file, load_all, run
from .occasions import a_score_each, again_and_again, one_time_only
from .ratings import WOULD_RECOMMEND, as_asked, ends_in_words, grades, in_bands, in_order, in_steps_of_a_grade
from .ratings import months as ratings_months
from .ratings import one_question as said_of_one_question
from .worded import names_for, number_and_word, yes_and_how_many
from .results import as_said, fmt_num, in_a_line, in_step


def _from_to(unit: str, first: str, last: str) -> str:
    """What the button says. The words beside it name both, so long names are not said again."""
    label = f"Work out the {unit} from {first} to {last}"
    return label if len(label) <= 52 else f"Work out the {unit} between them"


def role(id, label, min=1, max=None, hint="", unless=""):
    """unless: another role that will do in its place, once something is in it."""
    return {"id": id, "label": label, "min": min, "max": max, "hint": hint, **({"unless": unless} if unless else {})}


GOALS = [
    {"id": "describe", "label": "Describe my data", "about": "Counts, averages, spread and charts.",
     "roles": [role("vars", "Variables to describe"), role("by", "Separately for each group of", 0, 2)]},
    {"id": "groups", "label": "Compare groups", "about": "Do men and women, or regions, differ on something?",
     "roles": [role("outcome", "What you measured"), role("groups", "The groups", 1, 3), role("allow", "Allowing for", 0, None, "What to hold steady, such as age or region")]},
    {"id": "repeated", "label": "Compare the same people at different times", "about": "Before and after, or several occasions or conditions.",
     "roles": [role("measures", "Each time or condition, in order", 2, None, "A column for each. If the file has a row for each time, choose what was measured and the column that says when"), role("groups", "Groups of people to compare", 0, 1)]},
    {"id": "value", "label": "Compare with a known value", "about": "Is the average, or a share, different from a figure you name?",
     "roles": [role("vars", "The variable", 1, 1)]},
    {"id": "relate", "label": "See whether things go together", "about": "Do two or more things rise and fall together, or occur together?",
     "roles": [role("vars", "The things", 2), role("allow", "Allowing for", 0, None, "What to hold steady, such as age or region")]},
    {"id": "predict", "label": "Predict an outcome", "about": "Which things predict an outcome, and by how much?",
     "roles": [role("outcome", "The outcome", 1, 1), role("predictors", "What might predict it"), role("cluster", "Cases come in clusters of", 0, 1, "Such as school, country or person")]},
    {"id": "scale", "label": "Check a set of questions", "about": "Do survey items hang together as one scale?",
     "roles": [role("items", "The items", 2)]},
    {"id": "agree", "label": "Check whether raters or readings agree", "about": "Do two people, or two ways of measuring, say the same of the same things?",
     "roles": [role("raters", "The raters or readings", 2, 30, "A column for each, with a row for each thing they judged or measured")]},
    {"id": "structure", "label": "Find groups or themes", "about": "Sort cases into clusters, or variables into underlying themes.",
     "roles": [role("vars", "Variables to use", 2)]},
    {"id": "survival", "label": "Time until something happens", "about": "How long until an event, when some cases have not got there yet?",
     "roles": [role("time", "Time", 1, 1), role("event", "Whether it happened", 1, 1), role("by", "Compared or predicted by", 0, None)]},
    {"id": "series", "label": "A series over time", "about": "Trend, season and forecasts for values in time order.",
     "roles": [role("series", "The series", 1, 6, "One to forecast, or several to compare on one chart. Leave it empty to count the rows in each month", "time"), role("time", "Time order", 0, 1)]},
    {"id": "missing", "label": "Look at what is missing", "about": "How much is missing, whether it is at random, and filling gaps.",
     "roles": [role("vars", "Variables to look at")]},
    {"id": "population", "label": "Weight my sample to a population", "about": "Make the sample match shares you know, such as census figures for age, gender and region.",
     "roles": [role("vars", "What you know about the population", 1, 12, "Categories whose shares you can look up")]},
    {"id": "plan", "label": "Plan or combine studies", "about": "Sample size and power, meta-analysis, and matching treated cases to untreated ones.", "roles": []},
]


WAVES = re.compile(r"(^|[^a-z])(waves?|rounds?|years?|quarters?|sweeps?)([^a-z]|$)", re.IGNORECASE)
WORDED_WAVES = re.compile(r"(^|[^a-z])(waves?|sweeps?|survey rounds?|time ?points?)([^a-z]|$)", re.IGNORECASE)


def waves(var: dict) -> bool:
    """A variable that says which wave of a survey a case is from, by its
    name or its label. Not a number of years, which has more values, nor
    words about years, such as "1 to 3 years" in a job."""
    named = WAVES if var["type"] == "number" else WORDED_WAVES
    return bool(named.search(f"{var['name'].replace('_', ' ')} {var.get('label') or ''}")) and 2 <= groups_in(var) <= 12 and var["type"] != "date"


BAYES = "The same question, answered by how strong the evidence is. Unlike the usual test, it can also find evidence of"


def goals() -> list[dict]:
    return GOALS


def suggest(meta: dict, goal: str, slots: dict) -> list[dict]:
    """Suggestions for a goal, best first: [{procedure, title, why, slots,
    options, best, refused?}], from the file's description alone. refused:
    why the analysis will not run on these variables; such a one comes last
    and is never the best."""
    return ranked(fitting(meta, goal, named_by(meta, goal, slots)))


SHORT_TABLE = 12


def named_by(meta: dict, goal: str, slots: dict) -> dict:
    """The names down the side of a short table are what its figures are for.
    Picked along with the figures, as “Add all” does, they would be counted,
    each once, and the figures averaged over a handful of unlike things."""
    names = list(dict.fromkeys(as_list((slots or {}).get("vars"))))
    rows = int((meta or {}).get("rows") or 0)
    if goal != "describe" or as_list(slots.get("by")) or not 3 <= rows <= SHORT_TABLE or design_of_file(meta)["weight"]:
        return slots
    of = {v["name"]: v for v in meta.get("variables", [])}
    words = [n for n in names if n in of and of[n]["type"] == "text"]
    if len(words) != 1 or (of[words[0]].get("stats") or {}).get("distinct") != rows or not all(n in of and of[n]["type"] in ("number", "text") and not of[n].get("values") for n in names) or len(names) < 2:
        return slots
    return {**slots, "vars": [n for n in names if n not in words], "by": words}


_SOMEBODY = re.compile(r"(^|[^a-z])((first|last|full|sur)? ?names?|who)([^a-z]|$)", re.I)


def row_for_each(meta: dict, variables: dict[str, dict], names: list[str], slots: dict) -> dict | None:
    """What to say of an average over a short table with a row for each thing,
    such as the steps of signing up or the costs of a trip. The names of
    people are another matter: the average of eight people is wanted."""
    from .quality import ID_NAME
    from .repeats import WHO

    rows = int(meta.get("rows") or 0)
    if as_list(slots.get("by")) or not 3 <= rows <= SHORT_TABLE or design_of_file(meta)["weight"] or not names or not all(variables[n]["type"] == "number" and not variables[n].get("values") for n in names):
        return None
    of = [v for v in variables.values() if v["type"] == "text" and (v.get("stats") or {}).get("distinct") == rows]
    if len(of) != 1 or any(p.search(f"{of[0]['name']} {of[0].get('label') or ''}".replace("_", " ")) for p in (_SOMEBODY, WHO)) or ID_NAME.search(of[0]["name"]):
        return None
    if of[0]["name"] != "Pair" and not all(a_count(h) or re.fullmatch(rf"\W*(?:{counted.COUNT_WORDS})\W*", h, re.I) for n in names for h in [(variables[n].get("label") or n).replace("_", " ")]):
        return None                             # an average price of eight things is worth having
    said = of[0].get("label") or of[0]["name"]
    return {"kind": "row_for_each", "variable": of[0]["name"], "fills": {"by": [of[0]["name"]]}, "fix_label": f"Show each {said} by itself",
            "text": f"This file has {rows} rows, one for each {said}, so an average of them all may say little. Tally can show them side by side instead."}


def ranked(found: list[dict]) -> list[dict]:
    """What runs before what refuses, each keeping its order, and the first that runs marked as best."""
    found = sorted(found, key=lambda s: "refused" in s)
    return [{**s, "best": i == 0 and "refused" not in s} for i, s in enumerate(found)]


def refusal(procedure: str, slots: dict, variables: dict, count=None) -> str:
    """Why this analysis will not run on these variables, as far as can be
    told without running it: the wrong kind of value, or more groups than it
    takes. Empty when it may well run. count: see crowded."""
    proc = load_all()[procedure]
    for slot in proc.slots:
        for n in slots.get(slot.id) or []:
            v = variables[n]
            if slot.types and v["type"] not in slot.types:
                return f"{v.get('label') or n} holds {'text' if v['type'] == 'text' else v['type'] + 's'}, and “{slot.label}” takes {' or '.join(t if t == 'text' else t + 's' for t in slot.types)}." + (f" {NUMBER_THEM}" if v["type"] == "text" and "number" in slot.types else "")
    said = next(crowded(proc, slots, variables, count), None)
    return f"{said[2]}. {COMBINE}" if said else ""


COMBINE = "Combine some of them first (Data, Change, Recode)."
_THE_REST = re.compile(r"\W*(?:(?:all |any )?others?|the rest|something else|somewhere else|elsewhere)\b(?: \(.*\)|[ ,:-]*(?:please )?(?:specify|say|write in|state).*|(?: reasons?| groups?| regions?| countr(?:y|ies)| places?| answers?))?\W*", re.I)
MOST_RULES = 400        # small groups put together in one press


def rest_together(meta: dict, v: dict, counts, few: int = 0, most: int = 0) -> dict:
    """The one press that puts a variable's small groups together as Other,
    in a new variable: those with fewer than `few` cases, or all but as many
    of the largest as an analysis takes. {} where that would not help: the
    groups have an order (a few people over 90 are not "Other"), what is
    left is one group or none, or most of the cases would be Other.

    counts: the cases in each group, as the analysis would have them."""
    import pandas as pd

    from . import ratings
    from .datasets import code_key, missing_mask
    from .quality import ID_NAME
    from .transforms import free_name

    counts = counts[counts > 0].sort_values(ascending=False, kind="stable")
    values = v.get("values") or {}
    if v["type"] not in ("text", "number") or v.get("measure") != "nominal" or v["type"] == "number" and not values or len(counts) < 3:
        return {}
    called = {g: str(values.get(code_key(g), g if isinstance(g, str) else code_key(g))).strip() for g in counts.index}
    figures = sum(bool(re.match(r"[^\w(]*\d", name)) for name in called.values())          # scores of 4-0, 36,8 and £300 + rider are not groups
    if ID_NAME.search(v["name"]) or figures > len(called) / 3 or ratings.in_order(list(dict.fromkeys(called.values()))):
        return {}
    rest = next((g for g in counts.index if _THE_REST.fullmatch(called[g])), None)
    named = [g for g in counts.index if g != rest]
    small = [g for g in named if counts[g] < few] if few else named[max(0, most - 1):]
    kept = [g for g in named if g not in set(small)]
    into = counts[small].sum() + (counts[rest] if rest is not None else 0)
    while small and few and into < few and len(kept) > 2:           # three cases in one group and one in another are still too few: the next smallest too
        small.insert(0, kept.pop())
        into += counts[small[0]]
    if len(kept) < 2 or len(small) + (rest is not None) < 2 or not small or len(small) > MOST_RULES or into < FEW_IN_GROUP or into > counts.sum() / 2:
        return {}
    if rest is not None:
        to = rest if isinstance(rest, str) else code_key(rest)
        label = called[rest]
    elif v["type"] == "text":
        to = label = "Other"
    else:
        codes = [float(k) for k in {*values, *(code_key(g) for g in counts.index)} if re.fullmatch(r"-?\d+(?:\.\d+)?", str(k))]
        label, to = "Other", next(c for c in range(int(max(codes)) + 1, int(max(codes)) + 10_000) if not missing_mask(pd.Series([float(c)]), v).any())
    what = v.get("label") or v["name"]
    name = free_name(f"{v['name'][:52]}_grouped", [x["name"] for x in meta["variables"]])
    fix = {"op": "recode", "vars": [v["name"]], "into": [name], "labels": [f"{what} (small groups together)"],
           "rules": [*({"from": g if isinstance(g, str) else float(g), "to": to} for g in small), {"from": "else", "to": "copy"}]}
    if v["type"] == "number":
        fix["value_labels"] = {str(to): label}
    names = [called[g] for g in small]
    each = f"the {len(small)} smaller ones" if len(names) > 3 or sum(map(len, names)) > 60 else " and ".join([", ".join(names[:-1]), names[-1]] if names[1:] else names)
    return {"fix": fix, "becomes": name, "fix_label": f"Put {each} in with {label}" if rest is not None else f"Put {each} together as Other"}


FEW_ENOUGH = 20         # groups that can still be told apart in a result, whatever the analysis would take


def largest_kept(files, meta: dict, proc, slot_id: str, n: str, slots: dict) -> dict:
    """rest_together for a variable with more groups than an analysis takes
    (crowded): the largest stay as they are, and the rest are Other."""
    from .procedures import Ctx

    most = next((s.most for s in proc.slots if s.id == slot_id), None) or FEW_ENOUGH
    if most == 2 or meta.get("split"):
        return {}
    try:
        names = list(dict.fromkeys(x for given in slots.values() for x in as_list(given)))
        counts = Ctx(files, meta)._base(names)[names].dropna()[n].value_counts()
    except Exception:       # noqa: BLE001 — a caution must never stop the guide
        return {}
    return rest_together(meta, next(v for v in meta["variables"] if v["name"] == n), counts, most=min(most, FEW_ENOUGH))


def crowded(proc, slots: dict, variables: dict, count=None):
    """Each variable with more groups than this analysis takes (Slot.most),
    and each table too large to read, as (slot, variable, what is wrong).

    count(names, n) gives the groups of n among the cases that answer all of
    names: an analysis counts those, not the groups in the whole file, so a
    filter or a question asked of some can leave few enough. Without it, the
    file's description has to do. It is only asked where the file as a whole
    has too many."""
    def many(n, these):
        return groups_in(variables[n]) if count is None else count(tuple(these), n)

    def whole(n):
        return groups_in(variables[n])

    def label(n):
        return variables[n].get("label") or n

    sets = read_together(proc.id, {k: v for k, v in slots.items() if v})
    for slot in proc.slots:
        for n in slots.get(slot.id) or []:
            if slot.most and whole(n) > slot.most:
                groups = max(many(n, s) for s in [s for s in sets if n in s] or [[n]])
                if groups > slot.most:
                    yield slot.id, n, (f"{label(n)} has {groups:,} different values, and it should have two, such as yes and no" if slot.most == 2
                                       else f"{label(n)} has {groups:,} groups, and this takes up to {slot.most}")
    if proc.id == "crosstabs":
        from .procedures.describe import too_large
        for r, c in itertools.product(slots.get("rows") or [], slots.get("cols") or []):
            if r != c and too_large(whole(r), whole(c)):
                together = [r, c, *(slots.get("layer") or [])]
                rows, cols = many(r, together), many(c, together)
                if too_large(rows, cols):
                    yield "rows" if rows > cols else "cols", r if rows > cols else c, f"{label(r)} by {label(c)} would be a table of {rows:,} by {cols:,}, too large to read"


def from_nought_to_ten(v: dict) -> bool:
    """A question answered from 0 to 10, by its labels or by its answers."""
    if v["type"] != "number" or v.get("measure") == "nominal":
        return False
    stats, labels = v.get("stats") or {}, v.get("values") or {}
    ends = {"0", "10"} <= set(labels) or ends_in_words(v.get("label") or "") == (0, 10) and stats.get("min", -1) >= 0 or stats.get("min") == 0 and stats.get("max") == 10 and stats.get("distinct", 0) >= 6
    return ends and stats.get("distinct", 12) <= 11 + len(v.get("missing") or []) and not v.get("decimals")


def maybe_nought_to_ten(v: dict) -> bool:
    """Whole numbers from somewhere above 0 up to 9 or 10, where nothing says
    what the ends are: from 0 to 10 with no 0 given, as in many a small
    survey, or from 1 to 10. Which it is, only the person knows."""
    few, labels = (v.get("stats") or {}).get("few") or [], set(v.get("values") or {})
    few = [x for x in few if x not in (v.get("missing") or [])]
    if from_nought_to_ten(v) or v["type"] != "number" or v.get("measure") == "nominal" or v.get("missing_range") or len(few) < 5 or ends_in_words(v.get("label") or ""):
        return False
    return few[0] >= 0 and 9 <= few[-1] <= 10 and all(float(x).is_integer() for x in few) and not labels & {"1", f"{few[0]:g}"}


_WHAT_CAME_IN = re.compile(r"\b(takings|revenue|turnover|box office|gross|receipts)\b", re.I)          # and the money comes of the tickets sold
_WHAT_FOLLOWS = re.compile(r"\b(prices?|takings|sales|sold|revenue|turnover|quantity|demand)\b", re.I)          # more often what is to be explained than what explains it


def would_recommend(v: dict) -> bool:
    """eNPS, or How likely are you to recommend us: a question made to be told as a Net Promoter Score."""
    return bool(WOULD_RECOMMEND.search(f"{v['name']} {v.get('label') or ''}".replace("_", " "))) and (from_nought_to_ten(v) or maybe_nought_to_ten(v))


def groups_in(v: dict) -> int:
    """How many different answers a variable has, without the codes marked as
    missing: Yes and No beside "Not known" are two groups. At the least, where
    a file described before these were counted has not been opened since."""
    stats = v.get("stats") or {}
    if "said" in stats:
        return (stats["said"] or stats).get("distinct", 0)
    return 0 if v.get("missing_range") else stats.get("distinct", 0) - len(v.get("missing") or [])


def counter(files, meta: dict):
    """The count that crowded asks for, read from the file: the filter, the
    weight and the missing codes applied, as an analysis reads it. On a
    split file it is the most in any one part, since each is analysed alone."""
    from .procedures import Ctx

    ctx, known, split = Ctx(files, meta), {}, list(meta.get("split") or [])

    def count(names: tuple, n: str) -> int:
        if (names, n) not in known:
            try:
                df = ctx._base(list(dict.fromkeys([*names, *split]))).dropna(subset=list(names))
                known[names, n] = int(df.groupby(split)[n].nunique().max() if split else df[n].nunique())
            except Exception:       # noqa: BLE001 — not known is not too many
                known[names, n] = 0
        return known[names, n]
    return count


TRY_CASES = 50_000      # the largest file on which each suggestion is tried before it is made: nearly all take under a second on that many
TRY_SECONDS = 2.5       # the guide waits this long for the trials, and offers the rest untried
NOT_TRIED = ("multiple_imputation", "mediation")        # they fill or draw the sample many times over: seconds of work, and never the first suggestion
_tried: OrderedDict[str, list[dict]] = OrderedDict()
_trials: dict[str, tuple[threading.Thread, list[dict], threading.Event]] = {}
_trying = threading.Lock()


def cases_worked_on(files, meta: dict) -> float:
    """How many cases an analysis would work on: a frequency weight stands for as many as it counts."""
    rows, design = meta.get("rows") or 0, design_of_file(meta)
    if design["kind"] != "frequency" or rows > TRY_CASES:
        return rows
    try:
        return max(rows, float(files.read_frame(meta, [design["weight"]])[design["weight"]].sum()))
    except Exception:       # noqa: BLE001 — a weight that cannot be added up is for the analysis to complain of
        return rows


class AsUsed:
    """The files, with the answers of one of them read as an analysis reads
    them: 999 for "refused" is no figure where it is marked as missing, and
    rows the filter leaves out are not there. Whatever the guide works out
    for itself is worked out from these."""

    def __init__(self, files):
        self._files = files

    def __getattr__(self, name):
        return getattr(self._files, name)

    def read_frame(self, meta: dict, columns: list[str] | None = None):
        from . import repeats
        from .datasets import apply_missing

        names = [v["name"] for v in meta["variables"]] if columns is None else [n for n in columns]
        try:
            frame = repeats.in_use(self._files, meta, names)
        except Problem:         # a filter that no longer works is said where the analysis runs
            frame = self._files.read_frame(meta, names)
        return apply_missing(frame[[n for n in names if n in frame.columns]], meta)


def as_used(files, meta: dict):
    plain = not ((meta or {}).get("filter") or {}).get("expr") and not any(v.get("missing") or v.get("missing_range") for v in (meta or {}).get("variables", []))
    return files if plain or isinstance(files, AsUsed) else AsUsed(files)


def as_in_use(files, meta: dict, slots: dict) -> dict:
    """The file's description, with what is said of the chosen variables
    counted on the cases in use. Once the rows for Persons are set aside, Sex
    has two groups and not three, and a different test fits. What is said of
    the others is still of the whole file, so rows_in_file goes with it."""
    if not ((meta or {}).get("filter") or {}).get("expr"):
        return meta
    from . import repeats
    from .datasets import column_stats, count_answers, says

    given = {n for r in (slots or {}).values() for n in as_list(r)}
    names = [v["name"] for v in meta["variables"] if v["name"] in given]
    try:
        frame = repeats.in_use(files, meta, names)
    except Exception:       # noqa: BLE001 — a filter that no longer works is said where the analysis runs
        return meta
    if not names or not len(frame):
        return meta
    out = []
    for v in meta["variables"]:
        if v["name"] in names:
            v = {**v, "stats": column_stats(frame[v["name"]], v["type"])}
            count_answers(v)
            says(v, frame[v["name"]])
        out.append(v)
    return {**meta, "variables": out, "rows": len(frame), "rows_in_file": meta.get("rows")}


def counts_in_use(files, meta: dict, names: list[str]) -> dict | None:
    """What the guide's look at the variables shows with a filter on: the
    cases left, and each variable's answers among them. None with no filter."""
    now = as_in_use(files, meta, {"vars": names})
    if now is meta:
        return None
    said = {v["name"]: v["stats"].get("said") or v["stats"] for v in now["variables"] if v["name"] in names}
    return {"rows": now["rows"], "variables": {n: {"valid": s["valid"], "distinct": s["distinct"]} for n, s in said.items()}}


def _asked_again(variables: dict, names: list[str]) -> list[list[str]] | None:
    """Several questions that were each answered at the same times, by what they are called: those of each time, the earliest first."""
    found = again_and_again([variables[n] for n in names]) if len(names) >= 4 else None
    return found if found and all(len({variables[n]["type"] for n in q}) == 1 for q in zip(*found)) else None


def suggest_tried(files, meta: dict, goal: str, slots: dict) -> list[dict]:
    """Suggestions, each tried on the file first when it is not a big one,
    so that Basic never recommends an analysis and then refuses to run it
    (issue #319). The guide asks at two steps, so the last few answers are
    kept.

    The trials have a thread of their own, because an analysis cannot be
    stopped half way: the answer waits TRY_SECONDS and no more, and one that
    is still running then ends by itself, with nothing started after it. Two
    sets of trials at most are under way at once."""
    key = json.dumps([meta, goal, slots], sort_keys=True, default=str)
    with _trying:
        if key in _tried:
            return [dict(s) for s in _tried[key]]
        trial = _trials.get(key)
    if trial is None:
        kept, meta = files, as_in_use(files, meta, slots)
        slots = named_by(meta, goal, slots)
        found = fitting(meta, goal, slots, counter(files, meta) if meta else None)
        files = as_used(files, meta)
        if goal == "series":
            in_seasons(found, files, meta, slots)
            out_of_so_many(found, files, meta, slots)
            a_line_for_each(found, files, meta, slots)
        if goal == "describe":
            parts_of_a_whole(found, files, meta, slots)
            same_choices(found, files, meta, slots)
            along_the_years(found, files, meta, slots)
            one_row_each(found, files, meta, slots)
        if goal in ("describe", "repeated"):
            put_in_order(found, files, meta, slots, "vars" if goal == "describe" else "measures")
        if goal == "repeated":
            if not as_list(slots.get("groups")) and not answers_in_columns(found, files, meta, list(dict.fromkeys(as_list(slots.get("measures"))))):
                each_added_up(found, meta, slots)
            who_stayed(found, files, meta)
        if goal in ("describe", "groups"):
            what_is_ticked(found, files, meta)
            yes_or_no_to_each(found, files, meta, goal, slots)
            which_ones(found, files, meta, goal, slots)
        if goal in ("groups", "relate"):
            by_rank_first(found, files, meta, goal, slots)
        if goal == "relate":
            share_of_yes(found, files, meta, slots)
        if goal == "predict":
            arms_over_visits(found, files, meta, slots)
            the_counts(found, files, meta, slots)
        if goal in ("relate", "groups", "describe"):
            as_rates(found, files, meta, goal, slots)
        if goal in ("relate", "repeated"):
            do_they_agree(found, files, meta, goal, slots)
        if not found or cases_worked_on(files, meta) > TRY_CASES:
            return ranked(found)
        enough = threading.Event()
        trial = threading.Thread(target=_try_each, args=(key, found, kept, meta, enough), name="tally-trial", daemon=True), found, enough
        with _trying:
            under_way = _trials.get(key)        # the guide's two questions can come at the same moment
            if under_way is None:
                if len(_trials) >= 2:
                    return ranked(found)
                trial[0].start()                # started before another question can find it and wait for it
                _trials[key] = trial
            else:
                trial = under_way
    trial[0].join(TRY_SECONDS)
    trial[2].set()              # said outright, as two threads' clocks need not agree on when the time is up
    with _trying:
        return [dict(s) for s in _tried.get(key) or ranked([dict(s) for s in trial[1]])]


_ON_RANKS = {"ttest_independent": "mann_whitney", "anova_oneway": "kruskal_wallis"}


def by_rank_first(found: list[dict], files, meta: dict, goal: str, slots: dict) -> None:
    """Hours to mend a fault, or a stay in hospital: most are short, and a few
    long ones carry the average. "Use it if the numbers bunch at one end" asks
    somebody to go and look, and Tally has the numbers: where they do, the
    test on ranks comes first and says why."""
    from .procedures import design_of_file

    if goal == "groups":
        first = next((s for s in found if s["procedure"] in _ON_RANKS), None)
        ranks = next((s for s in found if first and s["procedure"] == _ON_RANKS[first["procedure"]]), None)
    else:
        first, ranks = (next((s for s in found if s["procedure"] == "correlations" and s["options"].get("method") == how), None) for how in ("pearson", "spearman"))
    if not first or not ranks or found.index(first) > found.index(ranks) or design_of_file(meta)["weight"]:
        return
    names, by = first["slots"]["vars"], (first["slots"].get("by") or [None])[0]
    if len(names) > (1 if by else 2) or by in names or len(set(names)) < len(names):
        return
    df = files.read_frame(meta, [*names, *([by] if by else [])]).dropna()
    for name in names:
        y = df[name].astype(float)
        if len(y) < 20 or (y < 0).mean() > 0.05 or not y.median() > 0 or y.median() * 1.4 > y.mean() or not y.skew() > 2:
            continue
        if by:                  # one group far above the rest is a difference, and not a long tail
            each = y.groupby(df[by], observed=True).agg(["mean", "median", "size"])
            if (each["size"] * (each["mean"] > 1.25 * each["median"])).sum() < 0.6 * len(y):
                continue
        v = next(v for v in meta["variables"] if v["name"] == name)
        called, say = as_said(v.get("label") or name, in_step([float(y.std())]))
        ranks["why"] = (f"For {called}, half the cases are at {say(float(y.median()))} or less, and the average is {say(float(y.mean()))}, as a few high ones pull it up. "
                        + ("This compares the groups by rank, which those few do not sway." if by else "Spearman’s correlation goes by rank, which those few do not sway."))
        found.remove(ranks)
        found.insert(found.index(first), ranks)
        return


def the_counts(found: list[dict], files, meta: dict, slots: dict) -> None:
    """A count that varies more than a Poisson model allows, as sightings and
    falls do, is offered the one with extra spread. A count of a few, none in
    many cases, has the model for counts before a straight line, which would
    have some of them below nought."""
    given = next((s for s in found if s["procedure"] == "glm" and s["options"].get("family") == "poisson" or s["procedure"] == "mixed" and not s["options"]), None)
    outcome = as_list(slots.get("outcome"))
    v = next((v for v in meta["variables"] if v["name"] == (outcome or [""])[0]), None)
    if not given or not v or v["type"] != "number":
        return
    y = files.read_frame(meta, [v["name"]])[v["name"]].dropna()
    if len(y) < 20 or not float(y.mean()) > 0:
        return
    much, called = float(y.var()) / float(y.mean()), v.get("label") or v["name"]
    few = a_count(f"{v['name']}\n{called}") and float(y.min()) == 0 and (y % 1 == 0).all() and float(y.mean()) < 5 and float((y == 0).mean()) >= 0.1
    if given["procedure"] == "mixed":
        if few:
            given["options"] = {"family": "negbin" if much > 1.5 else "poisson"}
            given["why"] = f"{given['why'].rstrip('.')}. {called} is a count, so it is modelled as one."
        return
    if much > 1.5:
        given["options"] = {**given["options"], "family": "negbin"}
    if few:
        given["why"] = f"{called} is a count, and none in {100 * float((y == 0).mean()):.0f}% of the cases, so a model for counts fits it best: it says how many times as many go with each predictor."
        found.remove(given)
        found.insert(0, given)


def arms_over_visits(found: list[dict], files, meta: dict, slots: dict) -> None:
    """A trial's arm and its visit among the predictors of a mixed model: the
    question is whether the arms came apart, which is the two together."""
    from . import repeats

    first, who = found[0] if found else None, as_list(slots.get("cluster"))
    if not first or first["procedure"] != "mixed" or len(who) != 1:
        return
    variables = {v["name"]: v for v in meta.get("variables", [])}
    try:
        two = repeats.arm_and_visit(files, meta, variables, who[0], as_list(slots.get("predictors")))
    except Exception:       # noqa: BLE001 — the model without them is as true
        return
    if two:
        called = lambda n: variables[n].get("label") or n
        first["slots"] = {**first["slots"], "together": two}
        first["why"] = f"The same {called(who[0])} comes back, so a mixed model allows for that, keeps those with a gap, and asks whether the change over {called(two[1])} differs between the groups of {called(two[0])}."


def _try_each(key: str, found: list[dict], files, meta: dict, enough: threading.Event) -> None:
    procs = load_all()
    try:
        for s in found:
            p = procs[s["procedure"]]
            if "refused" in s or p.id in NOT_TRIED or any(o.type == "targets" for o in p.options):
                continue                # known already, slow, or it waits for figures only the person has
            if enough.is_set():
                break
            try:
                if s.get("ask", {}).get("option") == "margin":
                    s["ask"].update(starting_margin(run(p.id, {"slots": s["slots"], "options": {**s["options"], "margin": 0.5, "units": "sd"}}, files, meta), s))
                elif s.get("ask", {}).get("option") == "proportion":
                    counted_as_yes(s, _yes_said(files, meta, s), lambda category: run(p.id, {"slots": s["slots"], "options": {**s["options"], "category": category}}, files, meta))
                else:
                    run(p.id, {"slots": s["slots"], "options": s["options"]}, files, meta)
            except Problem as e:
                if e.extra.get("empty") and runs(p.id, {"slots": s["slots"], "options": s["options"] | {"interactions": False}}, files, meta):
                    s["options"] = s["options"] | {"interactions": False}
                    s["why"] = f"{str(e).split(', so how ')[0]}, so this tests each on its own, and not how they work together."
                else:
                    s["refused"] = str(e)
            except Exception:       # noqa: BLE001 — trying must never stop the guide; running it will say what went wrong
                pass
    finally:
        with _trying:
            _trials.pop(key, None)
            _tried[key] = ranked(found)
            while len(_tried) > 20:
                _tried.popitem(last=False)


def runs(proc: str, spec: dict, files, meta: dict) -> bool:
    try:
        run(proc, spec, files, meta)
    except Problem:
        return False
    return True


def starting_margin(result: dict, s: dict) -> dict:
    """For an equivalence test, a margin to start from: half a standard
    deviation, in the measure's own units when there is one measure. It is
    offered in words and never filled in, because the margin decides the
    answer and only the person knows what would matter (#346)."""
    if s["options"].get("units") != "raw":
        return {}
    half = next(b["rows"][0]["margin"] for b in result["blocks"] if b.get("title") == "Difference and margin")
    start = float(f"{half:.2g}")
    return {"start": start, "text": f"{MARGIN_ASKED} As a guide, {start:g} would be half the usual spread of {'the changes' if 'first' in s['slots'] else 'the answers'} (half a standard deviation), where people often start when they know nothing better."}


def _yes_said(files, meta: dict, s: dict) -> str:
    """The yes of the two answers a test of a share is of, as they are said: Y, or Cancer beside No cancer."""
    from .procedures.describe import the_yes

    names = s["slots"].get("vars") or []
    v = next((x for x in meta["variables"] if x["name"] in names[:1]), None)
    if not v or len(names) != 1:
        return ""
    said = {str(k): str(label) for k, label in (v.get("values") or {}).items()}
    answers = [said.get(code_key(x), code_key(x)) for x in files.read_frame(meta, names)[names[0]].dropna().unique()]
    yes = the_yes(answers)
    return "" if yes is None else answers[yes]


def counted_as_yes(s: dict, yes: str, tried) -> None:
    """For a test of a share, which of the two answers is counted: the yes of
    a yes and no, or the 1 of a 0 and 1, and the first otherwise. The words
    that ask for the share have to say which it is, or the person cannot know
    whose share to give. yes: what that answer is, if known. tried: runs the test counting an answer."""
    for category in dict.fromkeys((*([yes] if yes else []), "yes", "true", "1", "")):
        try:
            result = tried(category)
        except Problem:
            if not category:
                raise
            continue
        said = re.search(r"“(.+?)”", next((b["text"] for b in result["blocks"] if b.get("plain")), ""))
        if category:
            s["options"]["category"] = category
        s["ask"]["text"] = share_asked(said.group(1) if said else "")
        return


def share_asked(answer: str) -> str:
    return f"The share {f'who answered “{answer}”' if answer else 'who gave the first of the two answers'} to compare yours with: 0.08 and 8 both mean 8%. It might be a target, last year's share or a published one."


VALUE_ASKED = "The figure to compare your average with. It might be a target, last year's average or a published one."
NO_VALUE = "Give the figure to compare the average with. It can be nought."
NO_SHARE = "Give the share to compare with, as a number above 0 and below 1."
MARGIN_ASKED = "A gap no bigger than this counts as the same. It decides the answer, so choose it from what would matter in practice, before you see the result."


_TURNS = re.compile(r"\b(months?|weeks?|days?|weekdays?|quarters?|years?|terms?|dates?|times?|waves?|bands?|ages?)\b", re.I)


def adds_up(v: dict) -> bool:
    """Whether the numbers of a variable are plainly amounts to add together."""
    from .meters import is_a_reading, was_used

    return v["type"] == "number" and v.get("measure") == "scale" and was_used(v) or v["type"] == "number" and v.get("measure") == "scale" and amounts_to_add(f"{v['name']}\n{v.get('label') or ''}") and not is_a_reading(v)


# What stands beside a budget, or beside another year's: named so, it says nothing of being added up by itself.
_BESIDE_AN_AMOUNT = re.compile(r"\b(actuals?|outturn|forecast|target|plan(ned)?|received|collected|banked|invoiced|billed|last year|this year|prior year|ytd|variance|(19|20)\d\d)\b", re.I)


_A_VEHICLE = re.compile(r"\b(mot|registration|reg (no|number|plate)|(last|next) service|service (due|interval)|odometer|year of manufacture|mileage at|make|model|cylinders?|fuel type|engine size|doors|trim|hp|horsepower)\b", re.I)
_HOW_FAR = re.compile(r"(total )?distance( (run|ran|walked|cycled|swum|covered|travelled|driven|ridden))? ?\((km|kms|mi|miles|m|metres|meters|kilometres)\)", re.I)


_PAID_SO_FAR = re.compile(r"(amount |total )?(paid|received)( so far| to date)?", re.I)
_IT_COST = re.compile(r"(total |full )?(cost|price|fee|charge|amount due|total|due|invoiced?)", re.I)
_STILL_TO_PAY = re.compile(r"(balance|remaining|left|still)( (due|owed|owing|outstanding|remaining|left|to (pay|come)))?", re.I)


def all_that_add_up(variables: dict[str, dict], names: list[str], by: dict | None = None) -> list[str]:
    """Those of these that can be added together: Budget, and Actual in the same money beside it."""
    said = lambda n: f"{n} {variables[n].get('label') or ''}".replace("_", " ")
    unit = lambda n: m[1] if (m := re.search(r"\(([^()]*)\)\s*$", str(variables[n].get("label") or ""))) else ""
    plainly = {n for n in names if adds_up(variables[n]) or by and time_spent(variables[n], by) or by is None and a_timesheet(variables, variables[n])}
    quarters = [n for n in names if re.fullmatch(r"\W*(q|qtr|quarter ?)[1-4]( (actual|spend|spent))?\W*", re.sub(r"\([^()]*\)", "", str(variables[n].get("label") or n)), re.I)]
    if len(quarters) > 1 and all(variables[n].get("measure") == "scale" and (variables[n].get("stats") or {}).get("max", 0) > 10 for n in quarters) and any(re.search(r"\bbudget\b", said(n), re.I) and adds_up(variables[n]) for n in variables):
        plainly |= set(quarters)                    # what was spent in each quarter, beside the budget for the year; Q1 to Q4 are as often questions
    if (both := made_of.in_and_out(list(variables.values()))) and both["in"] in names:
        plainly.add(both["in"])                    # income beside what it cost is an event's, and not a person's
    if any(_A_VEHICLE.search(said(n)) for n in variables):
        plainly -= {n for n in plainly if re.fullmatch(r"\W*(current |total )?mileage\W*", str(variables[n].get("label") or n), re.I)}       # what is on the clock of each
    if any(v["type"] == "date" and re.fullmatch(r"\W*(date|day|when)\W*", str(v.get("label") or v["name"]), re.I) for v in variables.values()):
        plainly |= {n for n in names if variables[n]["type"] == "number" and variables[n].get("measure") == "scale" and _HOW_FAR.fullmatch(str(variables[n].get("label") or n).strip())}
    # What is still to pay, beside what it cost and what was paid, and not the balance of an account as each line left it
    bare = {n: re.sub(r"\([^()]*\)", "", str(v.get("label") or n)).replace("_", " ").strip() for n, v in variables.items()}
    if any(_PAID_SO_FAR.fullmatch(x) for x in bare.values()) and any(_IT_COST.fullmatch(x) for x in bare.values()) and not any(v["type"] == "date" for v in variables.values()):
        plainly |= {n for n in names if variables[n]["type"] == "number" and variables[n].get("measure") == "scale" and _STILL_TO_PAY.fullmatch(bare[n]) and unit(n) in ("£", "$", "€")}
    units = {unit(n) for n in plainly}
    # Actual picked by itself, in a file that has the Budget in the same money
    budgets = {unit(n) for n, v in variables.items() if v["type"] == "number" and re.search(r"\bbudget(ed)?\b", said(n), re.I) and adds_up(v)} & {"£", "$", "€"}
    plainly |= {n for n in names if variables[n]["type"] == "number" and variables[n].get("measure") == "scale" and unit(n) in budgets and re.fullmatch(r"\W*(actuals?|outturn|forecast)( (spend|spent|cost|costs|expenditure))?( to date)?\W*", bare[n], re.I)}
    return [n for n in names if n in plainly or variables[n].get("measure") == "scale" and unit(n) in units and "%" not in said(n) and _BESIDE_AN_AMOUNT.search(said(n))]


_SPENT = re.compile(r"\b(duration|time( spent)?|hours|hrs|minutes|mins|logged|tracked)\b", re.I)
_SPENT_ON = re.compile(r"\b(projects?|clients?|tasks?|activit(y|ies)|matters?|jobs?|work ?(package|type|stream)|cost cent(re|er)|budget code)\b", re.I)


def time_spent(v: dict, by: dict) -> bool:
    """Whether these are lengths of time by what they were spent on, as a
    timesheet has them: added up they say more than their average does."""
    said = lambda x: f"{x['name']} {x.get('label') or ''}".replace("_", " ")
    return v["type"] == "number" and v.get("measure") == "scale" and bool(re.search(r"\b(hours|hrs|minutes|mins)\b", said(v), re.I) and _SPENT.search(said(v)) and _SPENT_ON.search(said(by))
                                                                                    or re.fullmatch(r"\W*(total )?(hours|hrs)\W*", str(v.get("label") or v["name"]), re.I) and dated.who_worked([str(by.get("label") or by["name"])]))


def a_timesheet(variables: dict[str, dict], v: dict) -> bool:
    """Whether a column of hours is a log of them: dated, with several rows
    for each person or job. In a list of staff, a row each, Hours are those
    of a contract."""
    several = lambda w: 2 * (w.get("stats") or {}).get("distinct", 0) <= (w.get("stats") or {}).get("valid", 0)
    return any(w["type"] == "date" for w in variables.values()) and any(several(w) and time_spent(v, w) for w in variables.values() if w is not v)


A_CHART_FOR_EACH = 12            # past this many groups, one table of them all before a chart for each


def fitting(meta: dict, goal: str, slots: dict, count=None) -> list[dict]:
    """The decision table: the analyses that fit a goal and these variables,
    in the order a textbook gives them. count: see crowded."""
    procs = load_all()
    variables = {v["name"]: v for v in (meta or {}).get("variables", [])}
    rows = (meta or {}).get("rows", 0)
    design = design_of_file(meta)
    weighted = bool(design["weight"]) and design["kind"] == "survey"
    got = {}
    for g in GOALS:
        if g["id"] == goal:
            for r in g["roles"]:
                names = slots.get(r["id"]) or []
                names = [names] if isinstance(names, str) else names
                got[r["id"]] = [n for n in dict.fromkeys(names) if n in variables]
                if len(got[r["id"]]) < r["min"]:
                    return []
            break
    else:
        return []

    def kind(n):                       # scale, ordinal or nominal, for choosing a test
        v = variables[n]
        if v["type"] == "text":
            return "nominal"
        if v["type"] == "date":
            return "scale"
        return v.get("measure") or "scale"

    def levels(n):
        stats = variables[n].get("stats") or {}
        return (stats.get("said") or stats).get("distinct", 0)

    # Goals and falls are figures, and nobody's answers in order: three is one more than two of them
    picked = [n for r in ("outcome", "measures", "vars") for n in got.get(r, []) if kind(n) == "ordinal"]
    figures = bool(picked) and all(few_of_them(variables[n]) for n in picked)
    answers = "figures" if figures else "answers"
    as_numbers = "If an average says enough of them," if figures else "If you are content to treat the answers in order as numbers,"

    def label(n):
        said = variables[n].get("label") or n
        return f"“{said}”" if a_question(said) else said         # a question in the middle of a sentence

    out = []

    def add(proc, why, slots_, options=None):
        p = procs[proc]
        options = {**(options or {})}
        drawn = [o for o in p.options if o.id in ("chart", "plots") or re.search(r"chart|plot|graph|curve", o.label, re.IGNORECASE)]
        if drawn and not any(o.default not in (False, None, "none", [], "") for o in drawn):
            first = next((o for o in drawn if o.type == "check"), None)
            if first is not None:
                options.setdefault(first.id, True)        # a suggestion comes with a picture of its answer (#275)
        unweighted = weighted and p.weights == "ignored"
        if unweighted:
            why += f" It cannot use the weight ({design['weight']}), so on this file it describes the people in the sample, not the population."
        out.append({"procedure": proc, "title": p.title, "why": why, "slots": slots_, "options": options, "best": False, "_unweighted": unweighted})
        refused = refusal(proc, slots_, variables, count)
        if refused:
            out[-1]["refused"] = refused

    def ask_for(option, text, needs, **more):
        """The figure the last test added is against is the person's to name, so it is asked for before the test runs."""
        out[-1]["ask"] = {"option": option, "text": text, "needs": needs, **more}

    def held_steady(allow):
        """What is to be allowed for, as numbers and as groups: a block or a region is held steady as groups are."""
        numbers = [n for n in allow if variables[n]["type"] == "number" and kind(n) != "nominal" and not is_a_block(variables[n])]
        return numbers, [n for n in allow if n not in numbers and variables[n]["type"] != "date"]

    def one_question(names):
        """The question that these are the answers to, where people could choose several and the file knows it."""
        return next((s for s in (meta or {}).get("sets") or [] if len(names) > 1 and set(names) <= set(s.get("vars") or [])), None)

    def counted_as(one):               # what Multiple response has to be told of such a question
        return {"kind": one["kind"], **({"counted": str(one["counted"])} if one["kind"] == "dichotomy" and one.get("counted") is not None else {})}

    def by_group(vs, g):
        one = one_question(vs)
        if one and g not in one["vars"] and levels(g) <= 20:
            add("multiple_response", f"These are the answers to one question where people could choose several, “{one.get('label') or one.get('name')}”, so one table shows the share of each group of {label(g)} that chose each, and marks where the groups differ by more than chance would explain.",
                {"vars": vs, "by": [g]}, {**counted_as(one), "letters": "bonferroni"})

    def few(n):                        # few enough answers to read as shares in a table
        return 2 <= levels(n) <= 7

    if goal == "describe" and len(got["by"]) == 2:             # one down the side and one across the top, which few analyses take
        vs, by = got["vars"], got["by"]
        num = [n for n in vs if kind(n) == "scale" and variables[n]["type"] == "number"]
        sums = [] if weighted else all_that_add_up(variables, num, variables[by[0]])
        both = f"{label(by[0])} and {label(by[1])}"
        if sums:
            add("means", f"What {in_a_line([label(n) for n in sums])} {'adds' if len(sums) == 1 else 'add'} up to by {both}, with one down the side of the table, the other across the top, and the totals of each.",
                {"vars": sums, "by": by}, {"total": True, "order": "total" if variables[by[0]]["type"] == "text" else "coded"})
            out[-1]["title"] = "Totals and means"
        if rest := [n for n in num if n not in sums]:
            add("means", f"The average of {in_a_line([label(n) for n in rest])} by {both}, with one down the side of the table and the other across the top.", {"vars": rest, "by": by})
        if cat := [n for n in vs if kind(n) != "scale"]:
            add("crosstabs", f"A table of each answer by {label(by[0])} and another by {label(by[1])}, with percentages and a chi-square test.", {"rows": cat, "cols": by})
    elif goal == "describe":
        vs, by = got["vars"], got["by"]
        cat = [n for n in vs if kind(n) != "scale"]
        num = [n for n in vs if kind(n) == "scale" and variables[n]["type"] == "number"]
        if by and cat and 3 <= levels(by[0]) == int((meta or {}).get("rows") or 0) <= 60 and all(variables[n]["type"] == "number" and kind(n) in ("ordinal", "scale") and not variables[n].get("values") for n in vs):
            num, cat = vs, []               # a score for each round of a quiz, with a row for each: figures, and nothing to count
        # Wet wipes, 0 to 9 of them, picked beside bottles and cans, are so many things as those are.
        so_many = lambda n: (variables[n].get("stats") or {}).get("min") == 0 and not variables[n].get("decimals")
        if len(num) >= 2 and all(map(so_many, num)):
            few_of = [n for n in cat if variables[n]["type"] == "number" and kind(n) == "ordinal" and not variables[n].get("values") and levels(n) >= 6 and so_many(n)]
            num, cat = [n for n in vs if n in num or n in few_of], [n for n in cat if n not in few_of]
        # The answers to one question, where people could choose several, are counted together first of all.
        one = one_question(vs)
        if one:
            add("multiple_response", f"These are the answers to one question where people could choose several, “{one.get('label') or one.get('name')}”, so one table says how many chose each" + (f", for each group of {label(by[0])} too." if by else "."),
                {"vars": vs, "by": by}, counted_as(one))
        # Questions with the same labels on the same answers were asked as a set.
        rated = [n for n in vs if variables[n]["type"] == "number" and kind(n) == "ordinal"]
        same = {json.dumps(sorted((variables[n].get("values") or {}).items())) for n in rated}
        if len(rated) >= 3 and len(same) == 1 and same != {"[]"} and len(rated) == len(cat):
            add("question_grid", "These questions share the same answers, so one table and one chart can hold them all" + (f", with the groups of {label(by[0])} side by side." if by else "."), {"vars": rated, "by": by})
        if stay := began_and_ended([variables[n] for n in vs]):
            add("how_many_at_a_time", f"From the day each began and the day it ended, how many there were at the end of each month or year, and how many came and went{f', with the groups of {label(by[0])} side by side' if by and levels(by[0]) <= 8 else ''}.",
                {"start": stay[:1], "end": stay[1:], "by": by if by and levels(by[0]) <= 8 else []})
        likely = [n for n in vs if from_nought_to_ten(variables[n])]
        if likely and len(likely) == len(vs):
            add("net_score", "Answers from 0 to 10 are often told as one number: the percentage who said 9 or 10 less the percentage who said 6 or below, as in the Net Promoter Score" + (f", here for each group of {label(by[0])}." if by else "."), {"vars": likely, "by": by})
            if all(would_recommend(variables[n]) for n in vs):
                out.insert(0, out.pop())
        maybe = [n for n in vs if from_nought_to_ten(variables[n]) or maybe_nought_to_ten(variables[n])]
        if by and waves(variables[by[0]]) and levels(by[0]) < int((meta or {}).get("rows") or 0):
            add("wave_change", f"{label(by[0])} looks like the waves of a survey, so this sets them side by side and tests what changed since the one before.", {"vars": vs, "by": by})
            if not (likely and all(would_recommend(variables[n]) for n in vs)):
                out.insert(0, out.pop())
        alone = bool(by and num) and not weighted and 3 <= levels(by[0]) <= 60 and levels(by[0]) in (int((meta or {}).get("rows") or 0), max((variables[n].get("stats") or {}).get("valid") or 0 for n in num))
        if alone:                               # a row for each: a budget, a league table
            add("means", f"Each {label(by[0])} is one case, so this sets them side by side, from the most to the least.", {"vars": num, "by": by}, {"order": "mean"})
        # The answers to a tick all that apply question, among other things, are a line each there, and a table each as counts.
        among = any(len(set(s.get("vars") or []) & set(vs)) > 1 for s in (meta or {}).get("sets") or [])
        if len(vs) > 1 and (by or cat and num or among) and not one:
            add("summary_table", ("Everything you picked in one table, with a column for each group of " + label(by[0]) + " and a test of whether they differ." if by else
                                  "One table holds them all: the percentage giving each answer, with the answers to choose any of under their question." if not num else
                                  "You picked both groups and numbers, so one table holds them all: percentages for the groups, averages for the numbers."), {"vars": vs, "by": by})
        if by:
            if cat:
                add("crosstabs", f"A table of each answer by {label(by[0])}, with percentages and a chi-square test.", {"rows": cat, "cols": by})
            sums = [] if weighted else all_that_add_up(variables, num, variables[by[0]])
            if sums and alone:
                out[0]["options"].update(total=True, order="total")
                out[0]["title"] = "Totals and means"
            elif sums:
                when = _TURNS.search(f"{by[0]} {variables[by[0]].get('label') or ''}".replace("_", " ")) or variables[by[0]]["type"] != "text"
                add("means", f"What {label(sums[0])} adds up to for each group of {label(by[0])}, with each group's share of the whole and its average." if len(sums) == 1 else
                    f"What {in_a_line([label(n) for n in sums])} add up to for each group of {label(by[0])}, side by side{', and how far apart they are' if len(sums) == 2 else ''}.", {"vars": sums, "by": by}, {"total": True, "order": "coded" if when else "total"})
                out[-1]["title"] = "Totals and means"
                if 1 < len(sums) == len(vs):    # budget beside actual is asked about for what each comes to, and not for whether departments differ
                    out.insert(0, out.pop())
            many = num and not alone and not sums and len(by) == 1 and levels(by[0]) > A_CHART_FOR_EACH and levels(by[0]) != rows
            if many:            # a histogram for each of thirty applications is a long way to scroll for which did best
                ranked = kind(by[0]) == "nominal" and not _TURNS.search(f"{by[0]} {variables[by[0]].get('label') or ''}".replace("_", " "))
                add("means", f"The average for each of the {levels(by[0])} groups of {label(by[0])}{', highest first' if ranked else ''}.", {"vars": num, "by": by}, {"order": "mean"} if ranked else None)
            if num and not alone:
                add("explore", f"Averages, spread, box plots and histograms for each group of {label(by[0])}.", {"vars": num, "by": by})
                if not sums and not many:
                    add("means", "A compact table of means and standard deviations by group.", {"vars": num, "by": by})
        else:
            if cat:
                when = re.fullmatch(r".* \((month|week|quarter|year|month of the year|day of the week|hour of the day)\)", str(variables[cat[0]].get("label") or "")) if len(cat) == 1 else None
                add("frequencies", f"How many there were {'by' if 'of the' in when[1] else 'each'} {when[1]}, and which had the most." if when else "These are groups, so counts and percentages describe them best.", {"vars": cat},
                    {"order": "count"} if any(variables[n]["type"] == "text" and kind(n) == "nominal" and levels(n) > 20 for n in cat) else None)
            if num:
                sums = [] if weighted else all_that_add_up(variables, num)
                add("descriptives", "These are numbers, so the mean, spread and range describe them best." + (f" {in_a_line([label(n) for n in sums])} can be added up too, so {'its sum is' if len(sums) == 1 else 'their sums are'} there." if sums else ""), {"vars": num},
                    {"stats": ["n", "sum", "mean", "sd", "min", "max"]} if sums else None)
                add("explore", "A fuller look: medians, percentiles, box plots, histograms and a test of normality.", {"vars": num})
            if len(cat) >= 2 and not one:
                add("multiple_response", "If these are the tick-boxes of one “tick all that apply” question, this counts them together.", {"vars": cat})
            # Things put in order, and how likely to recommend, are not in a run of questions to tick straight down.
            straight = [n for n in rated if not _PUT_IN_ORDER.search(variables[n].get("label") or "") and not would_recommend(variables[n])]
            if len(straight) >= 6:
                add("careless", "Before you rely on the answers: did anyone give the same one all the way down, or leave most of them blank?", {"vars": straight, "time": []})
        if maybe and len(maybe) == len(vs) and len(likely) < len(vs) and all(would_recommend(variables[n]) for n in vs):
            add("net_score", "This is the question a Net Promoter Score is made from: the percentage who said 9 or 10 less the percentage who said 6 or below" + (f", here for each group of {label(by[0])}." if by else "."), {"vars": vs, "by": by}, {"count": "promoters"})
            out.insert(0, out.pop())
        elif maybe and len(maybe) == len(vs) and len(likely) < len(vs):
            add("net_score", "If people were asked for a number from 0 to 10, this gives it as a Net Promoter Score: the percentage who said 9 or 10 less the percentage who said 6 or below. It assumes the scale began at 0, which the answers do not show. From 1 to 10 is a different question, and has no such score.",
                {"vars": maybe, "by": by}, {"count": "promoters"})
    elif goal == "groups":
        ys, gs, allow = got["outcome"], got["groups"], got["allow"]
        cat = [n for n in ys if kind(n) == "nominal"]
        num = [n for n in ys if kind(n) == "scale" and variables[n]["type"] == "number"]
        ordi = [n for n in ys if kind(n) == "ordinal" and variables[n]["type"] == "number"]
        g = gs[0]
        k = levels(g)
        steady, steady_groups = held_steady(allow)
        if cat and allow:                        # a crosstab cannot hold anything steady, so a model comes first
            two = levels(cat[0]) == 2
            add("regression_logistic" if two else "regression_multinomial", f"Compares the groups with {in_a_line([label(n) for n in allow])} held steady, which a crosstab cannot do. "
                + ("It gives how much likelier one answer is in each group than in the first." if two else "It gives how much likelier each answer is in each group than in the first."),
                {"dependent": cat[:1], "covariates": steady, "factors": [*gs, *steady_groups]})
        if len(gs) == 1 and not allow:
            by_group(ys, g)
        if len(gs) == 1 and not allow and sum(map(bool, (cat, num, ordi))) > 1 and not one_question(ys):
            add("summary_table", f"You picked measures of different kinds, so one table holds them all: percentages or averages for each group of {label(g)}, each with a test of whether the groups differ.", {"vars": [n for n in ys if n in cat + num + ordi], "by": [g]})
        if cat:
            add("crosstabs", "Shows the share giving each answer in each group, and checks whether the groups differ by more than chance would give.", {"rows": cat, "cols": [g], **({"layer": [gs[1]]} if len(gs) > 1 else {})})
        if len(cat) >= 3 and len(cat) == len(ys) and len(gs) == 1 and not allow and levels(g) <= 20 and not one_question(ys) and all(levels(n) == 2 for n in cat) and said_of_one_question([variables[n].get("label") or n for n in cat])[0]:
            add("multiple_response", f"If these are the tick-boxes of one “tick all that apply” question, this sets the groups of {label(g)} side by side on all of them.", {"vars": cat, "by": [g]})          # what_is_ticked looks at what they hold
        measures = num + ordi
        if measures and (len(gs) > 1 or allow):
            how = ("There are two or more grouping factors, so a factorial ANOVA tests each one and how they combine." if not allow
                   else f"A factorial ANOVA tests each of the groups and how they combine, with {in_a_line([label(n) for n in allow])} held steady." if len(gs) > 1
                   else f"Compares the average across the groups with {in_a_line([label(n) for n in allow])} held steady (a factorial ANOVA{' with covariates, or ANCOVA' if steady else ''}).")
            add("anova_factorial", how, {"dependent": measures[:1], "factors": gs, "covariates": steady, **({"blocks": steady_groups} if steady_groups else {})})
        shares = [n for n in ordi if few(n)]
        alike = {json.dumps(sorted((variables[n].get("values") or {}).items())) for n in ordi}
        if len(ordi) == len(ys) >= 3 and len(alike) == 1 and alike != {"[]"} and len(gs) == 1 and not allow and 2 <= (k or 0) <= 12:
            add("question_grid", f"These questions share the same answers, so one table sets the groups of {label(g)} side by side on all of them, by the share giving the higher answers. Its tests allow for how many questions there are.", {"vars": ordi, "by": [g]})
        if shares and weighted and len(gs) == 1 and not allow:
            add("crosstabs", f"The answers are a few groups in order and the file is weighted, so compare the share giving each answer in each group of {label(g)}. The test allows for the weight.", {"rows": shares, "cols": [g]})
        if measures and len(gs) == 1 and not allow:
            if k == 2:
                if num:
                    add("ttest_independent", f"Compares the average of the two groups of {label(g)}, and checks whether the gap is bigger than chance would give.", {"vars": num, "by": [g]})
                    add("mann_whitney", "The same comparison on ranks. Use it if the numbers bunch at one end, a few are far from the rest, or the groups are small.", {"vars": num, "by": [g]})
                if ordi:
                    add("mann_whitney", f"Checks whether one group of {label(g)} {'tends to have' if figures else 'tends to give'} higher {answers} than the other, from the order of the {answers} rather than an average.", {"vars": ordi, "by": [g]})
                    add("ttest_independent", f"{as_numbers if figures else 'If the answers in order have five or more points and you are content to treat them as numbers,'} the t-test compares their means.", {"vars": ordi, "by": [g]})
            else:
                if num:
                    add("anova_oneway", f"Compares the average across the {k if (k or 0) > 1 else 'several'} groups of {label(g)}, checks whether they differ by more than chance would give, then shows which groups differ.", {"vars": num, "by": [g]})
                    add("kruskal_wallis", "The same comparison on ranks. Use it if the numbers bunch at one end, a few are far from the rest, or the groups are small.", {"vars": num, "by": [g]})
                if ordi:
                    add("kruskal_wallis", f"Checks whether some of the {k if (k or 0) > 1 else 'several'} groups of {label(g)} {'tend to have' if figures else 'tend to give'} higher {answers} than others, from the order of the {answers} rather than an average.", {"vars": ordi, "by": [g]})
                    add("anova_oneway", f"{as_numbers} one-way ANOVA compares their means.", {"vars": ordi, "by": [g]})
                if len(measures) == 1 and kind(g) == "ordinal" and variables[g]["type"] == "number" and k and 3 <= k <= 20:
                    add("correlations", f"The groups of {label(g)} are in order, so this checks whether {label(measures[0])} goes up or down along with them. It is likelier than the others here to notice a steady rise or fall.", {"vars": [g, measures[0]]}, {"method": "spearman"})
            add("means", f"Each {label(g)} is one case, so this sets them side by side." if k == int(meta.get("rows") or 0) > 2 else "Just the table of means by group, with no test.", {"vars": measures, "by": [g]})
            if num and k == 2:
                add("equivalence_independent", "Checks whether the two averages are close enough to count as the same, which finding no difference does not show. You say how close is close enough.", {"vars": num, "by": [g]}, {"units": "raw" if len(num) == 1 else "sd"})
                out[-1]["ask"] = {"option": "margin", "text": MARGIN_ASKED} if len(num) == 1 else {
                    "option": "margin", "start": 0.5, "text": f"{MARGIN_ASKED} It is in standard deviations, each one the usual spread of that measure's answers. As a guide, people often start from 0.5 when they know nothing better."}
            if num:
                add("bayes_ttest_independent" if k == 2 else "bayes_anova", f"{BAYES} no difference.", {"vars": num, "by": [g]})
            if shares and not weighted:
                add("crosstabs", f"Or compare {'how often each figure came up' if figures else 'the share giving each answer'} in each group of {label(g)}, with a chi-square test.", {"rows": shares, "cols": [g]})
        if cat and len(gs) == 1 and not allow:
            add("bayes_crosstab", f"{BAYES} no difference.", {"rows": cat, "cols": [g]})
        if len(gs) == 1 and not allow and waves(variables[g]):
            add("wave_change", f"{label(g)} looks like the waves of a survey. This has a line for each question, with the change since the wave before and whether it is more than chance would easily give.", {"vars": ys, "by": [g]})
        if len(gs) == 1 and not allow and all(from_nought_to_ten(variables[n]) or would_recommend(variables[n]) for n in ys):
            add("net_score", f"The Net Promoter Score in each group of {label(g)}: the percentage who said 9 or 10 less the percentage who said 6 or below.", {"vars": ys, "by": [g]}, {"count": "promoters"})
            if all(would_recommend(variables[n]) for n in ys):
                out.insert(0, out.pop())
        if len(measures) >= 2:
            add("manova", "Several numbers taken together: MANOVA tests the groups on all of them at once.", {"dependents": measures, "factors": [*gs, *steady_groups], "covariates": steady})
    elif goal == "repeated":
        ms, gs = got["measures"], got["groups"]
        binary = all(levels(n) == 2 for n in ms)
        scale = all(kind(n) == "scale" and variables[n]["type"] == "number" for n in ms)
        numeric = all(variables[n]["type"] == "number" for n in ms)
        both = _asked_again(variables, ms)
        if both:                               # several questions, and not one at several times
            add("paired_change", f"These look like {len(both[0])} questions, each answered {'twice' if len(both) == 2 else f'{len(both)} times'}. This has a line for each{'' if len(both) == 2 else ' later time'}, with the change {'' if len(both) == 2 else 'since the first '}for the same people, how many went up and down, and whether it is more than chance would easily give."
                + (f" The change is compared between the groups of {label(gs[0])}." if gs else ""), {"first": both[0], "second": both[1], **({"later": [n for t in both[2:] for n in t]} if both[2:] else {}), **({"by": gs} if gs else {})})
        elif binary:
            if len(ms) == 2:
                add("mcnemar", "Counts how many people changed from no to yes and from yes to no, and checks whether more changed one way than chance would give.", {"first": ms[:1], "second": ms[1:2]})
            else:
                add("cochran_q", "Compares the share saying yes each time, for the same people, and checks whether it changed by more than chance would give.", {"measures": ms})
        elif numeric and len(ms) == 2 and not gs:
            if scale:
                add("ttest_paired", "Works out how much each one changed, and checks whether the average change is bigger than chance would give.", {"first": ms[:1], "second": ms[1:2]})
                add("wilcoxon", "The same comparison on ranks. Use it if the differences bunch at one end or a few are far from the rest.", {"first": ms[:1], "second": ms[1:2]})
                add("equivalence_paired", "Checks whether the two averages are close enough to count as the same, which finding no change does not show. You say how close is close enough.", {"first": ms[:1], "second": ms[1:2]}, {"units": "raw"})
                out[-1]["ask"] = {"option": "margin", "text": MARGIN_ASKED}
                add("bayes_ttest_paired", f"{BAYES} no change.", {"first": ms[:1], "second": ms[1:2]})
            else:
                add("wilcoxon", f"Counts how many {'went up or down from the one to the other' if figures else 'people\'s answers went up or down'}, and checks whether that is more than chance would give.", {"first": ms[:1], "second": ms[1:2]})
                add("ttest_paired", f"{as_numbers} the paired t-test compares the means.", {"first": ms[:1], "second": ms[1:2]})
        elif numeric:
            if scale or gs:
                add("anova_repeated", ("Compares the average each time for the same people, checks whether it changed by more than chance would give, and whether the change differs between groups." if gs else "Compares the average each time for the same people, and checks whether it changed by more than chance would give."), {"measures": ms, "between": gs})
            if len(ms) >= 3 and not gs:
                add("friedman", "The same comparison on ranks: the Friedman test. Use it for answers in order, or numbers that bunch at one end." if scale else "Checks whether the same people tend to give higher answers some times than others, from the order of their answers.", {"measures": ms})
                if not scale:
                    add("anova_repeated", f"{as_numbers} repeated-measures ANOVA compares the means.", {"measures": ms, "between": []})
        elif len(ms) == 2 and not gs and all(kind(n) != "scale" for n in ms):
            add("crosstabs", "The answers are groups, so this sets each answer the first time against each answer the second: who stayed, and where the others went.", {"rows": ms[:1], "cols": ms[1:2]})
    elif goal == "value":
        n = got["vars"][0]
        if variables[n]["type"] == "number" and kind(n) == "scale":
            add("ttest_one", "Compares the average with a figure you name, and checks whether the gap is bigger than chance would give.", {"vars": [n]})
            ask_for("value", VALUE_ASKED, NO_VALUE)
            add("normality", "Or check whether it is spread like a bell curve.", {"vars": [n]})
            add("bayes_ttest_one", f"{BAYES} no difference.", {"vars": [n]})
            ask_for("value", VALUE_ASKED, NO_VALUE)
        elif levels(n) == 2:
            add("binomial_test", "Compares the share in one of the two answers with a share you name, and checks whether the gap is bigger than chance would give.", {"vars": [n]})
            ask_for("proportion", share_asked(""), NO_SHARE, start=0.5)
            add("bayes_proportion", f"{BAYES} no difference.", {"vars": [n]})
            ask_for("proportion", share_asked(""), NO_SHARE, start=0.5)
        else:
            add("chisquare_gof", "Compares how many gave each answer with how many you expect, and checks whether the gap is bigger than chance would give.", {"vars": [n]})
            if variables[n]["type"] == "number":
                add("ttest_one", "If you are content to treat it as a number, the one-sample t-test compares its mean with a figure.", {"vars": [n]})
                ask_for("value", VALUE_ASKED, NO_VALUE)
    elif goal == "relate":
        vs, allow = got["vars"], got["allow"]
        kinds = [kind(n) for n in vs]
        numeric = all(variables[n]["type"] == "number" for n in vs)
        steady, steady_groups = held_steady(allow)
        if not allow:                  # a question with several answers, and one other thing
            for g in vs:
                if len(vs) > 2 and kind(g) != "scale":
                    by_group([n for n in vs if n != g], g)
        if all(k == "nominal" for k in kinds):
            apart = bool(steady_groups) and few(steady_groups[0])
            add("crosstabs", f"Shows how often each pair of answers occurs together{f', in a table for each group of {label(steady_groups[0])}' if apart else ''}, and checks whether they go together more than chance would give.", {"rows": vs[:1], "cols": vs[1:], **({"layer": steady_groups[:1]} if apart else {})})
            if len(vs) == 2 and min(levels(vs[0]), levels(vs[1])) >= 3:
                add("correspondence", "A map of which groups of the two go together.", {"row": vs[:1], "column": vs[1:2]})
            if len(vs) == 2:
                add("bayes_crosstab", f"{BAYES} no link.", {"rows": vs[:1], "cols": vs[1:2]})
        elif numeric and "nominal" not in kinds:
            if steady_groups and len(vs) == 2:
                add("regression_linear", f"To say how much {label(vs[1])} changes for each unit of {label(vs[0])} with {in_a_line([label(n) for n in allow])} held steady, fit a regression line.", {"dependent": vs[1:2], "covariates": [vs[0], *steady], "factors": steady_groups})
            if allow and not steady_groups:
                add("partial_correlation", "Correlations between the numbers with the others' influence taken out.", {"vars": vs, "controls": allow})
            if "ordinal" in kinds:
                add("correlations", f"Checks whether higher {answers} on one go with higher {answers} on the other, from the order of the {answers}.", {"vars": vs}, {"method": "spearman"})
                add("correlations", "If you are content to treat them as numbers, Pearson's correlation.", {"vars": vs}, {"method": "pearson"})
            else:
                add("correlations", "Shows how closely the numbers rise and fall together, from -1 to 1, and whether that is more than chance would give.", {"vars": vs}, {"method": "pearson"})
                add("correlations", "Spearman's rank correlation, for numbers that bunch at one end, or a relationship that is not a straight line.", {"vars": vs}, {"method": "spearman"})
            if len(vs) == 2 and not steady_groups:
                follows = [2 if _WHAT_CAME_IN.search(label(n)) else 1 if _WHAT_FOLLOWS.search(label(n)) else 0 for n in vs]
                by, what = vs[::-1] if follows[0] > follows[1] else vs          # the price goes with the floor area, rather than the other way
                add("regression_linear", f"To say how much {label(what)} changes for each unit of {label(by)}, fit a regression line.", {"dependent": [what], "covariates": [by, *steady], "factors": []})
            if "ordinal" not in kinds and len(vs) <= 20:
                add("bayes_correlation", f"{BAYES} no relationship.", {"vars": vs})
        else:
            cats = [n for n in vs if kind(n) == "nominal"]
            nums = [n for n in vs if kind(n) != "nominal" and variables[n]["type"] == "number"]
            if cats and nums:
                if allow and len(cats) == 1:
                    add("anova_factorial", f"One is groups and the other{'s' if len(nums) > 1 else ''} numbers, so compare the average across the groups of {label(cats[0])} with {in_a_line([label(n) for n in allow])} held steady.", {"dependent": nums[:1], "factors": cats, "covariates": steady, **({"blocks": steady_groups} if steady_groups else {})})
                if len(cats) > 1:              # the averages say nothing of how the groups go together
                    add("summary_table", f"Some are groups and some numbers, so one table sets all of them against {label(cats[0])}, each with a test of whether they go together.", {"vars": [n for n in vs if n != cats[0]], "by": cats[:1]})
                if 3 <= levels(cats[0]) == int((meta or {}).get("rows") or 0) <= 60:           # nothing to compare between groups of one
                    add("means", f"Each {label(cats[0])} is one case, so this sets them side by side, from the most to the least.", {"vars": nums, "by": cats[:1]}, {"order": "mean"})
                else:
                    add("means", f"{'One is' if len(cats) == 1 else 'Some are'} groups and the other{'s' if len(nums) > 1 else ''} numbers, so compare the mean across the groups of {label(cats[0])}.", {"vars": nums, "by": cats[:1]}, {"anova": True})
                if len(vs) == 2 and all(groups_in(variables[n]) <= FEW_GROUPS for n in nums):
                    add("crosstabs", "Or treat both as groups in a crosstab.", {"rows": vs[:1], "cols": vs[1:2]})
                if len(cats) > 1:
                    add("crosstabs", "For the groups alone: how often each pair of answers occurs together, and whether that is more than chance would give.", {"rows": cats[:1], "cols": cats[1:]})
                if len(nums) > 1:
                    add("correlations", "For the numbers alone: how closely they rise and fall together, from -1 to 1.", {"vars": nums}, {"method": "spearman" if any(kind(n) == "ordinal" for n in nums) else "pearson"})
    elif goal == "predict":
        y, preds, cluster = got["outcome"][0], [n for n in got["predictors"] if n != got["outcome"][0]], got["cluster"]
        if not preds:
            return []
        covs = [n for n in preds if kind(n) != "nominal" and variables[n]["type"] == "number"]
        facs = [n for n in preds if n not in covs and variables[n]["type"] != "date"]
        base = {"covariates": covs, "factors": facs}
        ky, ly, numeric_y = kind(y), levels(y), variables[y]["type"] == "number"
        if cluster and numeric_y and ly > 2 and ky != "nominal":
            add("mixed", f"Cases in the same {label(cluster[0])} are alike, so a mixed model gives honest standard errors and shows how much the clusters differ.", {"dependent": [y], **base, "cluster": cluster, "slope": []})
            add("gee", "Or a population-averaged model with robust standard errors.", {"dependent": [y], **base, "cluster": cluster})
        if cluster and ly == 2:
            add("mixed", f"Cases in the same {label(cluster[0])} are alike, so a mixed model for a yes-or-no answer gives honest odds ratios and shows how much the clusters differ.", {"dependent": [y], **base, "cluster": cluster, "slope": []}, {"family": "logit"})
        if ly == 2:
            add("regression_logistic", "The outcome has two groups, so logistic regression gives each predictor's odds ratio.", {"dependent": [y], **base})
            add("tree", "A decision tree gives simple rules instead of odds ratios.", {"dependent": [y], **base})
        elif ky == "nominal" or not numeric_y:
            add("regression_multinomial", "The outcome is several groups with no order, so multinomial logistic regression compares each with a reference group.", {"dependent": [y], **base})
            if covs and not facs:
                add("discriminant", "Discriminant analysis finds the combinations of numbers that tell the groups apart.", {"group": [y], "vars": covs})
            add("tree", "A decision tree gives simple rules.", {"dependent": [y], **base})
        elif ky == "ordinal" and ly <= 8:             # from nine points up, such as 1 to 10, a line is as good and far simpler to read
            add("regression_ordinal", "The outcome is groups in order, so ordinal regression gives the odds of being in a higher one.", {"dependent": [y], **base})
            add("regression_linear", "If the answers in order have five or more points and you are content to treat them as numbers, linear regression is simpler to read.", {"dependent": [y], **base})
        elif not cluster or ly <= 2:
            add("regression_linear", f"The outcome {'has ' + str(ly) + ' points in order' if ky == 'ordinal' else 'is a number'}, so linear regression gives the change in it for each unit of a predictor.", {"dependent": [y], **base})
            if ky == "ordinal" and ly <= 11:
                add("regression_ordinal", "If the steps between the answers are not equal, ordinal regression goes by their order alone.", {"dependent": [y], **base})
            if 2 <= len(covs) + len(facs) <= 15:
                add("key_drivers", "Which of them go furthest to explain it? This shares out what they explain together, which coefficients cannot do when the predictors overlap.", {"dependent": [y], **base})
            st = variables[y].get("stats") or {}
            st = st.get("said") or st           # -9 for no answer does not make a count of visits negative
            if ky != "ordinal" and (variables[y].get("decimals") or 0) == 0 and isinstance(st.get("min"), (int, float)) and st["min"] >= 0 and not (amounts.FOR_MONEY.search(said := f"{y} {label(y)}".replace("_", " ")) or re.search(r"[£$€%]", said)):
                add("glm", "If the outcome is a count (0, 1, 2 ...), a Poisson or negative binomial model fits it better.", {"dependent": [y], **base, "exposure": []}, {"family": "poisson"})
            if len(covs) == 2 and not facs:
                add("moderation", f"Does the effect of {label(covs[0])} depend on {label(covs[1])}?", {"x": covs[:1], "w": covs[1:2], "y": [y], "covariates": []})
                add("mediation", f"Does {label(covs[0])} work through {label(covs[1])}?", {"x": covs[:1], "m": covs[1:2], "y": [y], "covariates": []})
            add("tree", "A decision tree gives simple rules instead of coefficients.", {"dependent": [y], **base})
            if covs and not facs and len(covs) <= 20 and ky == "scale":
                add("bayes_regression", "The same model by Bayes factors, which say how strong the evidence is that each predictor helps, or that it does not.", {"dependent": [y], "covariates": covs})
    elif goal == "scale":
        items = [n for n in got["items"] if variables[n]["type"] == "number"]
        if len(items) >= 2:
            add("reliability", "Cronbach's alpha says how well the items hang together, and what each one adds.", {"items": items})
            add("question_grid", "To see how people answered them: one table with a line for each question, and one chart.", {"vars": items})
        if len(items) >= 6 and max(levels(n) for n in items) > 2 and not all(a_questions_mark(f"{n}\n{label(n)}") for n in items):           # the same mark all the way down is a good candidate, or a poor one
            add("careless", "Did anyone give the same answer all the way down, or leave most of them blank? Look before you rely on the scale.", {"vars": items, "time": []})
        if len(items) >= 3:
            add("factor", "Factor analysis asks whether the items measure one thing or several.", {"vars": items}, {"method": "paf", "rotation": "oblimin"})
            add("cfa", "If you already know which items should go together, confirmatory factor analysis tests that. It starts with all of them measuring one thing.", {"items": items})
    elif goal == "structure":
        vs = got["vars"]
        nums = [n for n in vs if variables[n]["type"] == "number" and kind(n) != "nominal"]
        cats = [n for n in vs if kind(n) == "nominal"]
        if len(nums) >= 3:
            add("factor", "To find themes among the variables: principal components or factor analysis.", {"vars": nums})
        answered = [n for n in vs if kind(n) in ("nominal", "ordinal") and variables[n]["type"] != "date"]

        def by_numbers():
            if nums:
                add("kmeans", "To sort the cases into groups that are alike: k-means cluster analysis.", {"vars": nums})
                if rows and rows <= 3000:
                    add("hierarchical", "A tree of how the cases join up, when you do not know how many groups to expect.", {"vars": nums, "label": []})

        # Clusters on one number are only its low and high ends, so what uses more of the choice comes first.
        if len(nums) > 1 or not cats:
            by_numbers()
        if len(cats) == 2 and min(map(levels, cats)) < 3:
            add("crosstabs", "With two answers to one of them a table says it all: how often each pair of answers occurs together, and whether that is more than chance would give.", {"rows": cats[:1], "cols": cats[1:2]})
        elif len(cats) == 2:
            add("correspondence", "A map of which groups of the two go together.", {"row": cats[:1], "column": cats[1:2]})
        if len(answered) >= 3:
            add("latent_class", "To find a few kinds of case from how they answered questions with a few answers each, such as yes or no: latent class analysis.", {"vars": answered})
        if len(nums) == 1 and cats:
            by_numbers()
    elif goal == "survival":
        t, e, by = got["time"], got["event"], got["by"]
        if not by:
            add("kaplan_meier", "The share still without the event at each time, and the median time to it.", {"time": t, "event": e, "by": []})
        elif len(by) == 1 and kind(by[0]) != "scale" and levels(by[0]) <= 12:
            add("kaplan_meier", f"A survival curve for each group of {label(by[0])}, compared by the log-rank test.", {"time": t, "event": e, "by": by})
            add("cox", "Cox regression gives a hazard ratio for each group.", {"time": t, "event": e, "covariates": [], "factors": by})
        else:
            covs = [n for n in by if kind(n) != "nominal" and variables[n]["type"] == "number"]
            add("cox", "With several predictors, or a number, Cox regression gives each one's hazard ratio.", {"time": t, "event": e, "covariates": covs, "factors": [n for n in by if n not in covs]})
    elif goal == "series":
        base = {"series": got["series"], "time": got["time"]}
        short = 0 < min((((variables[n].get("stats") or {}).get("valid") or 0) for n in got["series"]), default=0) < 8
        figures = [n for n in got["series"] if variables[n]["type"] == "number"]              # there is no line through words
        line = figures and got["time"] and {"show": figures, "along": got["time"][:1], "colour": []}
        # What was spent on each day of a statement is added up for each month, and not averaged
        figure = "total" if line and variables[got["time"][0]]["type"] == "date" and all(adds_up(variables[n]) for n in figures) else "mean"
        if len(got["series"]) > 1:
            if line:
                add("chart", "Draws a line for each on one chart, to see how they went beside one another. For a trend or a forecast of one of them, choose it alone.", line, {"kind": "line", "figure": figure})
            return out
        if line and short:
            add("chart", "A line shows how it went. There are too few periods here to work out a trend or a forecast from.", line, {"kind": "line", "figure": figure})
        add("smoothing", "A forecast from the level, trend and season of the series, with little to decide.", base)
        if not short:
            add("control_chart", "Shows whether it has really changed, or only goes up and down as it always has. A control chart, as used for waiting times, falls or faults.", {**base, "base": []})
        add("decomposition", "Splits the series into trend, season and what is left over.", base)
        add("autocorrelation", "Shows whether each value depends on the ones before, which guides an ARIMA model.", base)
        add("arima", "An ARIMA model, when you know the terms you want.", base)
        if line and not short:
            add("chart", "Only the line itself, with no model behind it.", line, {"kind": "line", "figure": figure})
    elif goal == "missing":
        vs = got["vars"]
        add("missing_analysis", "Counts what is missing, shows the patterns and tests whether the gaps are at random.", {"vars": vs})
        nums = [n for n in vs if variables[n]["type"] == "number"]
        gaps = any((v.get("stats") or {}).get("valid", 0) < rows or v.get("missing") or v.get("missing_range") for v in (variables[n] for n in nums))
        if len(nums) >= 2 and gaps:             # a file with nothing missing has no gaps to fill
            add("multiple_imputation", "Fills the gaps several times over and pools the results, so the uncertainty stays honest.", {"vars": nums, "dependent": []})
    elif goal == "population":
        cats = [n for n in got["vars"] if kind(n) != "scale"]
        if cats:
            add("rake", ("You give the shares you know, and raking weights the cases until the sample has all of them." if len(cats) > 1 else f"You give the population's shares for {label(cats[0])}, and each case is weighted so that the sample has them.")
                + (f" It starts from the weight now on the file ({design['weight']})." if weighted else ""), {"vars": cats, "start": [design["weight"]] if weighted and design["weight"] not in cats else []})
    elif goal == "agree":
        from .procedures.agree import are_numbers
        numbers = are_numbers([variables[n] for n in got["raters"]])
        add("agreement", "Shows how far apart two readings of the same thing are, whether one reads higher than another, and how much of the difference between readings is real." if numbers
            else "Shows how often they give the same answer, and how much of that is more than chance would give.", {"raters": got["raters"]})
        if numbers and len(got["raters"]) == 2:
            add("equivalence_paired", "Checks whether their averages are close enough to count as the same. You say how close is close enough.", {"first": got["raters"][:1], "second": got["raters"][1:2]}, {"units": "raw"})
            out[-1]["ask"] = {"option": "margin", "text": MARGIN_ASKED}
    elif goal == "plan":
        said = {n: v.get("label") or n for n, v in variables.items()}
        held = studies.ready(said, [n for n, v in variables.items() if v["type"] == "number"])
        named = studies.study_name(said, [n for n, v in variables.items() if v["type"] == "text"])
        pool = ("meta_analysis", "Pools the effects of several studies, one row a study.", {}) if held is None else (
            "meta_analysis", f"Pools the effects of the studies ({studies.mid(label(held[0]))}) into one, and says how far they agree.", {"effect": [held[0]], "se": [held[1]], "study": [named] if named else []}, {"exp": True} if held[2] else {"corr": True} if label(held[0]) == studies.MEASURES["z"] else {})
        if held:
            add(*pool)
        add("power", "How many cases a study needs, or what it could detect. Needs no data.", {})
        if not held:
            add(*pool)
        add("propensity", "Pairs each treated case with a similar untreated one.", {})
    # With a survey weight on, what can use it comes before what cannot (each keeping its order).
    if any(not s["_unweighted"] for s in out):
        out.sort(key=lambda s: s["_unweighted"])
    chosen = list(dict.fromkeys(n for names in got.values() for n in names))
    for s in out:
        del s["_unweighted"]
        # Never dropped without a word: a test takes numbers, or groups, and the person picked both.
        unused = [n for n in chosen if not any(n in names for names in s["slots"].values())]
        if unused:
            s["why"] += f" It does not use {in_a_line([label(n) for n in unused]).rstrip('.')}."
    return out


# ---------------------------------------------------------------- cautions

LONG_ORDERED = 12      # labelled answers beyond which an "ordered" variable reads like a list of names
FEW_CASES = 30
VERY_FEW = 10


MOST_PAIRS = 8


def _pairs_of(meta: dict, slots: dict) -> list[tuple[str, str]]:
    variables = {v["name"]: v for v in meta["variables"]}
    names = [n for n in dict.fromkeys(as_list(slots.get("measures"))) if n in variables]
    times = _asked_again(variables, names) if len(names) == len(as_list(slots.get("measures"))) else None
    return [(a, b) for later in times[1:] for a, b in zip(times[0], later)] if times else []


def cautions(files, meta: dict, goal: str, slots: dict) -> list[dict]:
    """What a person should know of these variables, and for a series the
    variable that would put it in time order."""
    meta = as_in_use(files, meta, slots)
    files, slots = as_used(files, meta), named_by(meta, goal, slots)
    if one := which_part_first(files, meta, slots):
        return [one]                    # until that is settled there is no order to say any more of
    pairs = _pairs_of(meta, slots) if goal == "repeated" and meta else []
    if pairs:                           # several questions, each at two times: what matters is within each
        told = [c for pair in pairs[:MOST_PAIRS] for c in judged(files, meta, goal, {"measures": list(pair)}) if c["kind"] != "ratings_as_words"]
        one = a_score_each(files, meta, goal, {v["name"]: v for v in meta["variables"]}, list(dict.fromkeys(n for i in (0, 1) for n in (p[i] for p in pairs))))
        found = questions_quoted([*list({c["text"]: c for c in told}.values())[:3], *([one] if one else [])], meta)
    else:
        found = questions_quoted(judged(files, meta, goal, slots), meta)
    when = time_order(files, meta, slots) if goal == "series" and meta and not any(c["kind"] == "how_many_each" for c in found) else None
    if goal in ("describe", "groups") and not found and (one := held_as_one_and_nought(meta, goal, slots)):
        return [one]
    return [when, *found] if when else found


def held_as_one_and_nought(meta: dict, goal: str, slots: dict) -> dict | None:
    """Converted, held as 1 and 0: its results say that 13% answered “1”."""
    from . import quality

    variables = {v["name"]: v for v in (meta or {}).get("variables", [])}
    asked = [n for r in (("vars", "by") if goal == "describe" else ("outcome", "groups")) for n in as_list(slots.get(r)) if n in variables]
    one_and_nought = lambda v: v["type"] == "number" and not v.get("values") and (s := v.get("stats") or {}).get("distinct") == 2 and (s.get("min"), s.get("max")) == (0, 1)
    names = [n for n in dict.fromkeys(asked) if one_and_nought(variables[n]) and quality.says_whether(variables[n])]
    if not names:
        return None
    said, one = [variables[n].get("label") or n for n in names], len(names) == 1
    return {"kind": "one_and_nought", "variable": names[0], "text": f"{in_a_line(said, 3)} {'holds' if one else 'hold'} 1 and 0, and a result would say how many answered “1”. Where 1 is yes, call them Yes and No.",
            "fix": {"op": "variables", "vars": names, "values": {"0": "No", "1": "Yes"}, "measure": "nominal"}, "fix_label": "Call them Yes and No"}


def questions_quoted(found: list[dict], meta: dict) -> list[dict]:
    """A question in the middle of a sentence is put in quotation marks where
    it is not yet, or nobody could say where it begins and ends."""
    asked = sorted({v["label"] for v in (meta or {}).get("variables", []) if a_question(v.get("label") or "")}, key=len, reverse=True)
    for c in found:
        said = c.get("text") or ""
        for q in asked:
            at = said.find(q)
            while at >= 0:
                before, after = said[:at], said[at + len(q):]
                if before.count("“") > before.count("”") or before[-1:].isalnum() or after[:1].isalnum():
                    at = said.find(q, at + 1)            # in quotation marks already, or part of a longer one
                    continue
                said = f"{before}“{q}”{after}"
                at = said.find(q, at + len(q) + 2)
        if said:
            c["text"] = said
    return found


def which_part_first(files, meta: dict, slots: dict) -> dict | None:
    """25/12/19, 25/12/20 and 25/12/21, which may have the day or the year
    first: as they are they are in no order, and only the person can say."""
    from .textfiles import dates_two_ways, says_when

    chosen = {n for given in (slots or {}).values() for n in as_list(given)}
    for v in (meta or {}).get("variables", []):
        said = v.get("label") or v["name"]
        if v["name"] not in chosen or v["type"] not in ("text", "number") or not says_when(f"{said} {v['name']}"):
            continue
        try:
            ways = dates_two_ways(files.read_frame(meta, [v["name"]])[v["name"]], f"{said} {v['name']}")
        except Exception:       # noqa: BLE001 — a caution must never stop the guide
            continue
        if ways:
            return {"kind": "dates_two_ways", "variable": v["name"],
                    "text": f"{said} holds dates that can be read with the {' or the '.join(ways)} first, and nothing in the file says which. Until that is settled they are in no order. Data check has a button for each way."}
    return None


def judged(files, meta: dict, goal: str, slots: dict) -> list[dict]:
    """What a person should know before testing these variables together,
    in plain words. Tally never refuses: each caution says why a test may
    not be able to answer, and the person can carry on (Aaron, 22 Dec 2026).

    Each is {kind, text, variable?, fix?}; fix is a change the page can make
    in one step, such as treating a long "ordered" list as categories."""
    variables = {v["name"]: v for v in (meta or {}).get("variables", [])}
    roles = next((g["roles"] for g in GOALS if g["id"] == goal), None)
    if roles is None:
        return []
    if goal == "plan":
        return studies_to_pool(meta)
    if goal == "series" and (one := how_many_each(files, meta, variables, slots)):
        return [one]
    names: list[str] = []
    numbered: list[dict] = []
    for r in roles:
        given = slots.get(r["id"]) or []
        given = [given] if isinstance(given, str) else given
        for n in given:
            if n not in variables or n in names:
                continue
            names.append(n)
            said = "" if r["id"] == "time" and goal != "survival" or goal in ("population", "missing") or to_be_cut(variables[n], r["id"], goal) else case_number(variables[n], r["id"], goal, [variables[x] for x in given if x != n and x in variables])
            grouped = r["id"] in (*GROUP_ROLES, "allow") and groups_in(variables[n]) <= 12 and not (variables[n]["type"] == "text" and yes_and_how_many(files.read_frame(meta, [n])[n].dropna().unique()))          # 0, 100 and 200 kg to the hectare are the groups that were wanted
            words = said_in_words(files, meta, variables[n], r["id"] not in (*GROUP_ROLES, "time")) if goal not in ("population", "missing") and not grouped else None
            if words:
                numbered.append(words)
            elif r["id"] in GROUP_ROLES and goal not in ("population", "missing") and not grouped and (hourly := by_the_hour(files, meta, variables[n])):
                numbered.append(hourly)
            elif r["id"] in GROUP_ROLES and (parts := parts_of_a_table(files, meta, variables[n])):
                numbered.append(parts)
            elif said and goal == "describe" and r["id"] == "by" and (a_line := a_figure_for_each_month(files, meta, variables[n])):
                numbered.append(a_line)
            elif said and goal == "describe" and r["id"] == "by" and variables[n]["type"] == "text" and 3 <= int(meta.get("rows") or 0) <= 60 and any(variables[x]["type"] == "number" for x in as_list(slots.get("vars")) if x in variables):
                pass                                    # a league table: each one set beside the others is what is offered (one_row_each)
            elif said:
                numbered.append(begins_with(files, meta, variables[n], r["id"]) or {"kind": "case_number", "variable": n, "text": said})
            elif r["id"] in GROUP_ROLES and grouped and goal == "groups" and (of_a_name := begins_with(files, meta, variables[n], r["id"], only=beginnings.NUMBERED)):
                numbered.append(of_a_name)
            elif r["id"] in GROUP_ROLES and _HAS_AN_AREA.search(f"{n} {variables[n].get('label') or ''}".replace("_", " ")) and (area := begins_with(files, meta, variables[n], r["id"])):
                numbered.append(area)
    numbered = in_one_press(variables, numbered)
    if goal not in ("missing", "population") and (one := a_row_for_each_pair(files, meta, variables)):
        return [one]
    if goal in ("groups", "repeated", "relate") and (one := a_column_for_each_group(files, meta, variables)):
        return [one]
    if one := same_twice(variables, roles, slots):
        return [one]                    # whatever else is true of it, the answer is known before it is asked
    if goal in ("relate", "predict") and (one := the_order_of_it(files, meta, variables, slots)):
        return [one]
    if goal == "describe" and one_a_time(meta, slots) and adds_up(variables[as_list(slots["vars"])[0]]) and (when := ungrouped(variables, as_list(slots["by"])[0])) and (years := year_beside_year(variables, as_list(slots["vars"]), when)):
        way = years["or"]
        return [{"kind": "years_beside", "variable": when["variable"], "text": f"There is one figure for each date, so this is a line over time. To {way['fix_label'][0].lower()}{way['fix_label'][1:]}, a month at a time, Tally can take the month and the year apart.", **way}]
    if goal == "describe" and one_a_time(meta, slots):
        return []
    if goal == "describe" and not numbered and (one := row_for_each(meta, variables, names, slots)):
        return [one]
    if goal in ("groups", "relate", "predict", "describe") and (one := from_a_register(files, meta, roles, variables, slots)):
        return [one]
    if goal in ("series", "groups", "relate", "predict", "describe") and (one := over_time(files, meta, goal, names)):
        return [one]
    if names and goal not in ("missing", "population", "plan") and not set_against(files, meta, goal, slots) and (one := counted_up(files, meta, as_list(slots.get({"describe": "vars", "series": "series", "groups": "outcome"}.get(goal, ""))))):
        return [one]                    # what is said of a handful of rows would be wrong of the many they stand for
    if names and goal in ("describe", "groups", "relate", "predict", "series") and (one := for_everybody(files, meta, goal, names, [n for r in GROUP_ROLES for n in as_list(slots.get(r))])):
        return [one]                    # everybody twice over is no more cases
    if goal in ("describe", "groups", "relate", "predict") and (one := ticks_of_one_answer(files, meta, roles, variables, slots)):
        return [one]
    if goal not in ("missing", "population", "series", "survival") and (one := several_in_a_cell(files, meta, roles, variables, slots)):
        return [one]                    # as it is, every mix of answers is an answer of its own
    if names and goal not in ("missing", "population", "structure") and (one := two_currencies(files, meta, variables, names)):
        return [one]
    if goal in ("describe", "groups", "series") and not numbered and (one := counted_though_off(files, meta, goal, variables, slots)):
        numbered.append(one)
    if goal in ("describe", "groups") and not numbered and (one := already_ended(files, meta, goal, variables, slots)):
        numbered.append(one)
    if goal in ("describe", "groups", "series") and not numbered and (one := on_every_row(files, meta, goal, variables, slots)):
        numbered.append(one)
    if goal in ("describe", "groups") and not numbered and (one := against_the_key(files, meta, goal, variables, slots)):
        return [one]
    if goal in ("describe", "groups") and not numbered and (one := still_in_date(files, meta, goal, variables, slots) or done_lately(files, meta, goal, variables, slots) or still_to_do(files, meta, goal, variables, slots)):
        return [one]
    if goal in ("describe", "groups", "repeated") and not numbered and (one := what_it_comes_to(files, meta, goal, variables, slots) or what_was_left(files, meta, goal, variables, slots)):
        numbered.append(one)
    if goal in ("describe", "relate") and not numbered and (one := who_came_top(files, meta, goal, variables, slots)):
        return [one]
    if goal in ("describe", "groups") and not numbered and (one := by_its_chance(files, meta, goal, variables, slots) or by_its_weight(files, meta, goal, variables, slots)):
        numbered.append(one)
    if goal in ("describe", "repeated") and not numbered and (one := got_there(files, meta, goal, variables, slots)):
        return [one]
    if goal in ("describe", "groups", "repeated") and not numbered and (one := against_its_limit(files, meta, goal, variables, slots)):
        return [one]
    if goal == "describe" and not numbered and (one := how_overdue(files, meta, variables, slots)):
        numbered.append(one)
    if goal in ("describe", "groups") and not numbered and (one := large_and_small_alike(files, meta, goal, variables, slots)):
        numbered.append(one)
    if goal in ("describe", "groups", "predict") and not numbered and (one := part_time_pay(files, meta, goal, variables, slots)):
        numbered.append(one)
    dates = [c for r in roles if r["id"] in DATED and goal != "missing" for n in dict.fromkeys(as_list(slots.get(r["id"]))) if (c := ungrouped(variables, n, r["id"] == "predictors"))]
    if goal == "describe" and len(dates) == 1 and as_list(slots.get("by")) == [dates[0]["variable"]] and (years := year_beside_year(variables, as_list(slots.get("vars")), dates[0])):
        dates = [{**dates[0], **years}]
    if goal == "describe" and len(dates) == 1 and dates[0]["kind"] == "dates_apart" and dates[0]["variable"] in as_list(slots.get("vars")) and (by_then := came_by_its_day(files, meta, variables, dates[0]["variable"])):
        dates = [{**dates[0], "text": f"{dates[0]['text']} Or see whether each came {'in the time it was allowed' if by_then['fix'].get('within') else 'by the day it was due'}.", "ways": [by_then]}]
    if goal == "relate" and dates and (one := along_its_dates(variables, as_list(slots.get("vars")), dates[0])):
        return [one]
    if goal in ("groups", "predict") and (one := readings_of_one_thing(files, meta, variables, slots)):
        return [*dates, one]
    bands = []
    for v in (variables[n] for n in names if goal == "population"):
        if v["type"] != "text" and v["type"] != "date" and v.get("measure") == "scale":
            bands.append({"kind": "needs_bands", "variable": v["name"], **banded(v, variables),
                          "text": f"{v.get('label') or v['name']} is a number with {(v.get('stats') or {}).get('distinct', 0):,} different values, and a population is matched on categories. "
                                  "Cut it into bands first, the same ones as in the figures you have, such as 18 to 34 and 35 to 54. As it is, it will be left out."})
    if not numbered:
        bands += [number_as_groups(variables, n, goal, slots) for r in ("by", "groups") for n in dict.fromkeys(as_list(slots.get(r))) if n in variables and to_be_cut(variables[n], r, goal)]
    if goal in ("groups", "relate", "predict", "describe", "series") and (one := diluted_first(files, meta, slots)):
        return [*dates, one]
    if goal in ("repeated", "groups", "relate") and all(c["kind"] == "case_number" for c in numbered) and (one := months_in_words(files, meta, goal, variables, slots)):
        return [*dates, one]
    if goal in ("repeated", "groups", "relate", "agree") and not numbered and (one := row_for_each_time(files, meta, goal, variables, slots)):
        if goal == "groups" and one["kind"] == "several_each" and (kinds := several_kinds(files, meta, goal, variables, slots)):
            return [kinds]              # three genes in one column come before four readings of each sample, or the average is of all three
        return [*dates, one]
    if goal == "repeated" and (one := one_time_only(meta, variables, list(dict.fromkeys(as_list(slots.get("measures")))))):
        return [*dates, one]
    if goal in ("scale", "repeated"):
        numbered += ratings_in_words(files, meta, [variables[n] for r in ("items", "measures") for n in dict.fromkeys(as_list(slots.get(r))) if n in variables], goal == "scale")
    if goal in ("repeated", "scale") and not numbered and (one := a_score_each(files, meta, goal, variables, list(dict.fromkeys(as_list(slots.get("items" if goal == "scale" else "measures")))))):
        return [*dates, one]
    if goal == "describe" and not numbered:
        numbered += as_one_grid(files, meta, variables, slots)
    if goal == "series" and not numbered:
        numbered += ratings_in_words(files, meta, [variables[n] for n in as_list(slots.get("series")) if n in variables], False)
    if goal in ("groups", "relate", "predict") and not numbered:
        numbered += ratings_in_words(files, meta, [variables[n] for r in ("outcome", "vars") for n in dict.fromkeys(as_list(slots.get(r))) if n in variables and _numbers_with_ends(files, meta, variables[n])], False)
    if goal in ("groups", "relate", "predict", "repeated") and not numbered and not (design_of_file(meta)["weight"] and design_of_file(meta)["kind"] == "survey"):
        numbered += order_unused(files, meta, goal, variables, slots)
    if goal == "repeated" and len(pair := list(dict.fromkeys(as_list(slots.get("measures"))))) == 2 and any(c["kind"] == "clock_hours" for c in numbered) \
            and (since := next((c for c in numbered if c["kind"] == "clock_hours" and c["fix"]["op"] == "time_between"), None) or _two_times(files, meta, variables, pair)):
        return [{**since, "goal": "describe", "fills": {"vars": [since["becomes"]]}}]          # how late each was, and not two times of day
    if goal == "describe" and (one := one_date_then_another(files, meta, variables, {"measures": slots.get("vars"), "groups": slots.get("by")})):
        if stay := began_and_ended([variables[n] for n in dict.fromkeys(as_list(slots.get("vars"))) if n in variables]):
            of = [variables[n].get("label") or n for n in stay]
            one["kind"] = "how_long_instead"
            one["text"] = f"With these two dates Tally counts how many there were at a time. To say how long each lasted instead, it can {one['fix_label'][0].lower()}{one['fix_label'][1:]}" + ("" if of[0] in one["fix_label"] else f", {of[0]} and {of[1]}") + "."
        return [one]
    if goal == "repeated" and (one := one_date_then_another(files, meta, variables, slots)):
        return [one]
    if goal == "relate" and (one := one_date_then_another(files, meta, variables, {"measures": slots.get("vars")})):
        return [one]
    if goal == "repeated" and not numbered:
        numbered += unlike([variables[n] for n in dict.fromkeys(as_list(slots.get("measures"))) if n in variables])
        if one := taken_again(variables, list(dict.fromkeys(as_list(slots.get("measures"))))):
            numbered = [one]
    if goal == "series" and not numbered and (at := as_list(slots.get("time"))) and variables.get(at[0], {}).get("type") == "date" and (variables[at[0]].get("stats") or {}).get("distinct", 0) < int(meta.get("rows") or 0) \
            and not any(n in variables and adds_up(variables[n]) for n in as_list(slots.get("series"))) and (one := _date_in_parts(files, meta)) and "date" in one["fix"]:
        return [one]                    # a reading belongs to its minute; what was taken is added up by the day
    if goal == "series" and not numbered and at and variables.get(at[0], {}).get("type") != "date" and (one := _date_in_parts(files, meta)) and at[0] in one["fix"].values():
        return [one]                    # the year of four quarters, or the month of ten years, is only half of when it was
    if goal in ("series", "describe", "groups", "relate", "predict", "repeated") and not numbered and (one := what_lies_between(files, meta, variables, slots)):
        both = list(dict.fromkeys(as_list(slots.get("measures"))))
        return [{**one, "goal": "describe", "fills": {"vars": [one["becomes"]]}} if goal == "repeated" and len(both) == 2 else one]
    if goal in ("series", "describe", "groups", "relate", "predict") and not numbered and (one := only_climbs(files, meta, variables, slots)):
        return [one] if goal == "series" else [*dates, one]
    if goal == "series" and not numbered and (one := several_a_period(files, meta, variables, slots)):
        return [one]
    if goal in ("describe", "groups", "relate", "predict") and not numbered and (one := an_angle(files, meta, goal, variables, slots)):
        return [one]
    if goal in ("relate", "predict") and not numbered and (one := goes_up_in_multiples(files, meta, variables, slots)):
        numbered.append(one)
    if goal in ("relate", "predict") and not numbered and (one := a_part_of_it(files, meta, goal, variables, slots)):
        numbered.append(one)
    if goal == "relate" and not numbered and (one := both_climb(files, meta, variables, slots)):
        numbered.append(one)
    if goal in ("relate", "predict") and not numbered and (one := told_twice(files, meta, goal, variables, slots)):
        numbered.append(one)
    if goal == "series" and not numbered and (one := periods_left_out(files, meta, variables, slots)):
        out_of = [one]
    else:
        out_of = []
    if goal == "survival" and (one := no_event(variables, slots)):
        return [one]
    if goal == "survival" and (one := two_dates(files, meta, variables, slots)) or goal in ("groups", "predict") and (one := how_long(files, meta, variables, slots)):
        return one                      # until there is a time, nothing else about these can be judged
    if goal not in ("population", "plan") and (one := codes_for_none(files, meta, [variables[n] for r in roles if r["id"] not in (*GROUP_ROLES, "event") for n in dict.fromkeys(as_list(slots.get(r["id"]))) if n in variables and (goal != "describe" or variables[n].get("measure") == "scale")])):
        numbered.insert(0, one)
    if goal in ("groups", "relate", "predict", "repeated") and not numbered and (one := neither_yes_nor_no(files, meta, goal, variables, slots)):
        numbered.append(one)
    if goal in ("groups", "relate", "predict") and (one := not_all_over(files, meta, variables, goal, slots)):
        return [*dates, one]
    if goal == "predict" and not numbered and (one := row_for_each_time(files, meta, goal, variables, slots)):
        numbered.append(one)
    if goal in ("groups", "predict") and not numbered and (one := blank_where_no(files, meta, goal, variables, slots)):
        numbered.append(one)
    # Each is set against the groups, and never against the rest.
    each, with_it = ("vars", as_list(slots.get("by"))[:1]) if goal == "describe" else ("outcome", as_list(slots.get("groups")) + as_list(slots.get("allow"))) if goal == "groups" else ("", [])
    together = about_together(files, meta, names, sets=[[n, *with_it] for n in as_list(slots.get(each)) if n in variables and n not in with_it] if with_it and all(n in variables for n in with_it) else None, series=goal == "series")
    if goal == "describe" and (not (by := as_list(slots.get("by"))) or by[0] in variables and groups_in(variables[by[0]]) == int(meta.get("rows") or 0)):         # each is described by itself, and nothing is tested
        together = [c for c in together if c["kind"] == "long_ordered"]
    if set_against(files, meta, goal, slots):               # its rows are places and not people, and three of them are enough
        try:
            mix = mix_differs(files, meta, goal, slots)
        except Exception:       # noqa: BLE001 — a caution must never stop the guide
            mix = None
        return dates + bands + numbered + [c for c in together if c["kind"] != "few_cases"] + ([mix] if mix else [])
    # Three genes in one column first, then four readings of each sample, and then the blocks they were in: each is asked again once the last is seen to.
    if goal in ("groups", "describe") and not (dates or bands or numbered) and ((one := several_kinds(files, meta, goal, variables, slots))
            or goal == "groups" and not any(c["kind"] == "several_each" for c in together) and (one := laid_in_blocks(files, meta, variables, slots))):
        together = [one, *(c for c in together if c["kind"] != "few_cases")]
    out = dates + bands + numbered + out_of + together
    split = as_list(slots.get("groups")) if goal == "groups" else []
    told_of = as_list(slots.get("outcome")) if goal == "groups" else as_list(slots.get("vars")) if goal == "relate" else []
    empty = [c for n in dict.fromkeys([*split, *(told_of if len(told_of) <= 2 else ())]) if n in variables and (c := gaps_beside(variables[n], int(meta.get("rows") or 0)))
             and told_in_the_gaps(files, meta, n, [x for x in [*told_of, *split] if x in variables and x != n])]
    if any(c["kind"] not in ("few_cases", "few_periods") for c in out):
        return out + empty              # what is wrong has been said, and in plainer words than a refusal
    told: list[dict] = []
    if goal == "repeated" and not as_list(slots.get("groups")) and not answers_in_columns(told, files, meta, list(dict.fromkeys(as_list(slots.get("measures"))))):
        each_added_up(told, meta, slots)                  # a budget with a line for each thing, however few, has no test to be uncertain
    if told:
        return [c for c in out if c["kind"] != "few_cases"]
    first = next(iter(fitting(meta, goal, slots)), None)
    if first and first["procedure"] == "chart":         # nothing is tested by a line
        return empty
    tried = suggest_tried(files, meta, goal, slots)
    refused = next((s["refused"] for s in tried if first and s["procedure"] == first["procedure"] and "refused" in s), "")
    each_one = goal == "groups" and len(by := as_list(slots.get("groups"))) == 1 and by[0] in variables and (variables[by[0]].get("stats") or {}).get("distinct") == int(meta.get("rows") or 0)
    if refused and not ((goal == "describe" or each_one) and any("refused" not in s for s in tried)):          # another way to describe them loses nothing, and a row for each has nothing to test
        if goal == "predict" and (one := comes_in_clusters(variables, slots)):
            return out + [one]
        proc = load_all()[first["procedure"]]
        many = next(crowded(proc, first["slots"], variables, counter(files, meta)), None)
        out.append({"kind": "refused", "text": f"{first['title']} is the usual choice for these, but it will not run on them as they are. {refused}",
                    **({"variable": many[1], **larger} if many and (larger := largest_kept(files, meta, proc, many[0], many[1], first["slots"])) else {})})
    elif goal == "groups" and (one := not_a_group(files, meta, variables, slots)):
        out.append(one)
    elif not any(c["kind"] not in ("few_cases",) for c in out) and (one := one_answer(files, meta, goal, variables, slots)):
        out.append(one)
    return out + empty


MOST_TO_ASK_OF = 6


_DECIDED = re.compile(r"(approved|granted|refused|rejected|declined|awarded|accepted|won|lost|sold|successful|unsuccessful|upheld|dismissed|allowed|not (approved|granted|upheld|awarded|successful))\b", re.I)
_WENT_WELL = re.compile(r"(approved|granted|awarded|accepted|won|sold|successful|upheld|allowed)", re.I)
_NOT_DECIDED = re.compile(r"(still |currently )?(pending|undecided|under (review|consideration)|in progress|being considered|awaiting \w+( \w+)?|to be (decided|confirmed)|not (yet )?decided|(decision|outcome) (pending|awaited)|submitted|received|open)", re.I)


def one_answer(files, meta: dict, goal: str, variables: dict[str, dict], slots: dict) -> dict | None:
    """Attended, Did not attend, and Cancelled by either side: what is wanted
    is who did not attend, a yes or a no. Which answer that is only the
    person knows, so there is a press for each."""
    from . import ratings
    from .datasets import code_key, missing_mask
    from .transforms import free_name

    role, beside = {"groups": ("outcome", "groups"), "predict": ("outcome", "predictors"), "describe": ("vars", "by")}.get(goal, ("", ""))
    about = as_list(slots.get(role))
    if len(about) != 1 or not as_list(slots.get(beside)) or about[0] not in variables:
        return None
    n = about[0]
    v = variables[n]
    if v["type"] not in ("text", "number") or v.get("measure") != "nominal" or not 3 <= groups_in(v) <= MOST_TO_ASK_OF + 2 or v["type"] == "number" and not v.get("values"):
        return None
    s = files.read_frame(meta, [n])[n]
    counts = s[s.notna() & ~missing_mask(s, v)].value_counts()
    values = v.get("values") or {}
    called = {g: str(values.get(code_key(g), g if isinstance(g, str) else code_key(g))).strip() for g in counts.index}
    unsaid = ratings.none_among(called.values())
    none = [g for g in counts.index if called[g] in unsaid]
    given = [g for g in counts.index if g not in none]
    what, taken = v.get("label") or n, [x["name"] for x in meta["variables"]]
    code = lambda g: g if isinstance(g, str) else float(g)
    if len(given) == len(counts) and (stages := ratings.how_far([called[g] for g in given])):
        ways, at = [], sorted(given, key=lambda g: stages.index(called[g]))
        for i in range(1, len(at)):
            said, last = called[at[i]], i == len(at) - 1
            name = free_name(f"{n[:40]}_{re.sub(r'[^A-Za-z0-9]+', '_', said).strip('_')[:16]}", [*taken, *(w["becomes"] for w in ways)])
            ways.append({"becomes": name, "fix_label": f"Got to “{said}”{'' if last else ' or further'}",
                         "fix": {"op": "recode", "vars": [n], "into": [name], "labels": [f"{what}: {said}{'' if last else ' or further'}"],
                                 "rules": [*({"from": code(g), "to": "Yes"} for g in at[i:]), {"from": "missing", "to": "missing"}, {"from": "else", "to": "No"}]}})
        return {"kind": "how_far", "variable": n, "text": f"{what} is how far each one got, and whoever got to “{called[at[-1]]}” went through the stages before it. "
                f"As it stands, those who went further are not among the {int(counts[at[1]]):,} under “{called[at[1]]}”. Tally can count everybody who got to a stage or past it.", **ways[0], "ways": ways[1:]}
    if not 3 <= len(given) <= MOST_TO_ASK_OF or ratings.in_order([called[g] for g in given]) is not None or max(len(called[g]) for g in given) > 40:
        return None
    # A decision still to come is none, and Approved with conditions is approved.
    waits = [g for g in given if _NOT_DECIDED.fullmatch(called[g])] if any(_DECIDED.match(called[g]) for g in given) else []
    given = [g for g in given if g not in waits]
    given = sorted(given, key=lambda g: _WENT_WELL.fullmatch(called[g]) is None)          # won before lost, however many were lost
    also = {g: [x for x in given if x != g and re.match(rf"{re.escape(called[g])}\s*(,|-|–|\(|\bwith\b|\bsubject to\b)", called[x], re.I)] for g in given}
    ways = []
    for g in given:
        name = free_name(f"{n[:40]}_{re.sub(r'[^A-Za-z0-9]+', '_', called[g]).strip('_')[:16] or 'yes'}", [*taken, *(w["becomes"] for w in ways)])
        with_ = ", with conditions or without" if len(also[g]) == 1 and re.search(r"\bconditions?\b", called[also[g][0]], re.I) else f" or {in_a_line([f'“{called[x]}”' for x in also[g]], 3)}" if also[g] else ""
        ways.append({"becomes": name, "fix_label": f"“{called[g]}”{with_}, yes or no",
                     "fix": {"op": "recode", "vars": [n], "into": [name], "labels": [f"{what}: {called[g]}{with_.replace('“', '').replace('”', '')}"],
                             "rules": [*({"from": code(x), "to": "missing"} for x in [*none, *waits]), *({"from": code(x), "to": "Yes"} for x in [g, *also[g]]), {"from": "missing", "to": "missing"}, {"from": "else", "to": "No"}]}})
    return {"kind": "one_answer", "variable": n, "text": f"{what} has {len(given)} answers. If your question is about one of them, Tally can make it a yes or a no, and compare that."
            + (f" {in_a_line([f'“{called[g]}”' for g in waits])} {'is' if len(waits) == 1 else 'are'} not decided yet, and {'is' if len(waits) == 1 else 'are'} left out." if waits else ""), **ways[0], "ways": ways[1:]}


# A booking cancelled, a sale refunded, a claim turned down: its amount is still on the row.
_IT_CAME_TO_NOTHING = re.compile(r"(?!.*\b(part(ly|ial(ly)?)?|not|never|un\w+|awaiting|pending)\b)(cancel\w*|void(ed)?|refund(ed)?|declined|rejected|refused|failed|withdrawn|no[- ]?show|returned|abandoned|lost|duplicated?|deleted|unsuccessful|turned down|written off|chargeback)\b.{0,25}", re.I)


def counted_though_off(files, meta: dict, goal: str, variables: dict[str, dict], slots: dict) -> dict | None:
    """Takings with the cancelled bookings among them: the money of a
    booking that never happened is no takings. Only where amounts are added
    up, and only where those rows have an amount like the rest."""
    from .datasets import code_key

    amounts_ = [n for n in as_list(slots.get({"describe": "vars", "groups": "outcome"}.get(goal, "series"))) if n in variables and variables[n]["type"] == "number"]
    asked = {n for r in slots.values() for n in as_list(r)}
    sums = all_that_add_up(variables, amounts_) if amounts_ else []
    if not sums or meta.get("filter"):
        return None
    may = [v for v in variables.values() if v["name"] not in asked and v["type"] in ("text", "number") and v.get("measure") != "scale" and 2 <= (v.get("stats") or {}).get("distinct", 0) <= 15
           and (v["type"] == "text" or any(_IT_CAME_TO_NOTHING.fullmatch(str(x).strip()) for x in (v.get("values") or {}).values()))]
    if len(may) > 3:                # which of five hundred questions says so: the first of the rows tell, in one look
        first = files.read_window(meta, [v["name"] for v in may], 0, 5000)
        may = [v for v in may if v["type"] == "number" or any(_IT_CAME_TO_NOTHING.fullmatch(str(a).strip()) for a in first[v["name"]].dropna().unique())]
    for v in may:
        df = files.read_frame(meta, [v["name"], *sums])
        said = {a: str((v.get("values") or {}).get(code_key(a), a)).strip() for a in df[v["name"]].dropna().unique()}
        off = [a for a, words in said.items() if _IT_CAME_TO_NOTHING.fullmatch(words)]
        here = df[v["name"]].isin(off)
        n = sums[0]
        x = df[n]
        if not off or not 0 < here.mean() < 0.6 or not (x[here] > 0).mean() >= 0.5:         # as 0, or taken away again on a row of its own, it is in no total
            continue
        label, what, many = variables[n].get("label") or n, v.get("label") or v["name"], int(here.sum())
        quoted = in_a_line([f"“{w}”" for w in dict.fromkeys(said[a] for a in off)], 3)
        each = lambda a: f'{v["name"]} <> "{str(a).replace(chr(34), chr(34) * 2)}"' if v["type"] == "text" else f"{v['name']} <> {code_key(a)}"
        expr = " and ".join(each(a) for a in off)
        if df[v["name"]].isna().any():              # nothing said of a row is no word that it came to nothing
            expr = f"({expr}) or missing({v['name']})"
        money = as_said(label, lambda y: fmt_num(y, 0 if float(y).is_integer() else 2))[1](float(x[here].sum()))
        return {"kind": "counted_though_off", "variable": v["name"], "fix": {"op": "select", "expr": expr}, "fix_label": f"Leave out the {many:,} that {'is' if many == 1 else 'are'} {quoted}" if len(quoted) <= 40 else "Leave them out",
                "text": f"{many:,} of the {len(df):,} rows {'is' if many == 1 else 'are'} {quoted} under {what}, and {'its' if many == 1 else 'their'} {label if ' (' not in label else label[:label.rindex(' (')]} ({money} in all) would be counted with the rest. The rows left out stay in the file, and Select cases brings them back."}
    return None


_FOR_A_YEAR = re.compile(r"\b(annual(ly)?|yearly|per (year|annum)|(a|each) year|p\.?a\.?|monthly|per month|pcm)\b", re.I)


def already_ended(files, meta: dict, goal: str, variables: dict[str, dict], slots: dict) -> dict | None:
    """What the contracts cost a year, with those that ran out in 2024 still
    in the register: added up, that is more than anybody pays."""
    from . import expiry

    of = [n for n in as_list(slots.get({"describe": "vars"}.get(goal, "outcome"))) if n in variables and variables[n]["type"] == "number" and _FOR_A_YEAR.search(expiry.said_of(variables[n]))]
    asked = {n for r in slots.values() for n in as_list(r)}
    ends = [n for n, v in variables.items() if n not in asked and expiry.comes_to_an_end(v, list(variables.values()))]
    if meta.get("filter") or len(ends) != 1 or not (sums := all_that_add_up(variables, of)):
        return None
    df, now, end, n = files.read_frame(meta, [ends[0], sums[0]]), dt.date.today(), ends[0], sums[0]
    gone = df[end].dt.date < now
    k = int(gone.sum())
    if not k or k == len(df) or not df[n][gone].sum() > 0:
        return None
    label = variables[n].get("label") or n
    bare, money = as_said(label, lambda y: fmt_num(y, 0 if float(y).is_integer() else 2))
    return {"kind": "already_ended", "variable": n, "fix": {"op": "select", "expr": f'days_between("{now.isoformat()}", {end}) >= 0 or missing({end})'}, "fix_label": f"Leave out the {k:,} that {'has' if k == 1 else 'have'} ended",
            "text": f"{k:,} of these {len(df):,} had ended before today, by {variables[end].get('label') or end}, and {money(float(df[n][gone].sum()))} of what {bare} adds up to is theirs. The rows left out stay in the file, and Select cases brings them back."}


def on_every_row(files, meta: dict, goal: str, variables: dict[str, dict], slots: dict) -> dict | None:
    """What an application asked for, on the row of each of the three people
    who marked it (once_each.py): added up, it is counted three times."""
    from .once_each import the_same_again
    from .transforms import free_name

    amounts_ = [n for n in as_list(slots.get({"describe": "vars", "groups": "outcome"}.get(goal, "series"))) if n in variables and variables[n]["type"] == "number"]
    if int(meta.get("rows") or 0) > 500_000 or len(variables) > 300:
        return None
    for n in all_that_add_up(variables, amounts_) if amounts_ else []:
        try:
            found = the_same_again(list(variables.values()), n, lambda names: files.read_frame(meta, names))
        except Exception:       # noqa: BLE001 — a caution must never stop the guide
            return None
        if not found:
            continue
        of, rows, things, added, once = found
        label, whose = (variables[x].get("label") or x for x in (n, of))
        bare, money = as_said(label, lambda y: fmt_num(y, 0 if float(y).is_integer() else 2))
        split = [g for r in ("by", "groups", "allow") for g in as_list(slots.get(r)) if g in variables and g != of]
        d = files.read_frame(meta, [of, *split]) if split else None
        across = next((g for g in split if int(d.groupby(of, observed=True)[g].nunique().max()) > 1), None)
        text = f"{bare} is the same on every row of each {whose}, so it reads as one figure for each. Added up as it stands it is counted once a row: {money(added)} over {rows:,} rows, where the {things:,} of them come to {money(once)}."
        if across:
            return {"kind": "on_every_row", "variable": n, "text": f"{text} The rows of one {whose} are in more than one group of {variables[across].get('label') or across}, so its figure is counted in each of them."}
        into = free_name(f"{n[:50]}_once", list(variables))
        return {"kind": "on_every_row", "variable": n, "becomes": into, "text": text, "fix": {"op": "once_for_each", "var": n, "by": of, "into": into}, "fix_label": f"Count it once for each {whose}" if len(whose) <= 30 else "Count it once for each"}
    return None


_THE_KEY = re.compile(r"(the )?(correct|right|true|expected|actual) (answers?|response|option|choice|key|label|diagnosis|class|category)|answer key|key|solution", re.I)
_WHAT_WAS_SAID = re.compile(r"(the )?((given|chosen|selected|pupil'?s?|student'?s?|participant'?s?|candidate'?s?|their|your|my|predicted|submitted) )?(answers?|response|option|choice|guess|prediction|label|diagnosis|class|category)( (given|chosen|selected|submitted))?|predicted|guess|chose", re.I)


def against_the_key(files, meta: dict, goal: str, variables: dict[str, dict], slots: dict) -> dict | None:
    """What was answered beside what was right: how many were right is what is
    asked, and not how many said B."""
    from .transforms import free_name

    about = as_list(slots.get("outcome" if goal == "groups" else "vars"))
    said = lambda n: " ".join(re.sub(r"(?<=[a-z])(?=[A-Z])", " ", str(variables[n].get("label") or n)).replace("_", " ").split())
    keys = [n for n in variables if _THE_KEY.fullmatch(said(n))]
    if len(keys) != 1 or not about or not set(about) <= set(variables):
        return None
    given = [n for n in about if n not in keys] or [n for n in variables if n not in keys and _WHAT_WAS_SAID.fullmatch(said(n))]
    if len(given) != 1 or not _WHAT_WAS_SAID.fullmatch(said(given[0])) or variables[given[0]]["type"] != variables[keys[0]]["type"] or variables[keys[0]]["type"] == "date":
        return None
    mine, key = given[0], keys[0]
    d = files.read_frame(meta, [mine, key]).dropna()
    if len(d) < 5 or not (set(d[mine].unique()) & set(d[key].unique())) or variables[mine].get("values") != variables[key].get("values"):
        return None
    right = int((d[mine] == d[key]).sum())
    if not 0 < right < len(d):
        return None
    into, a, b = free_name("answered_right", list(variables)), said(mine), said(key)
    return {"kind": "against_the_key", "variable": mine, "becomes": into,
            "text": f"{b} is beside {a}, and the two are the same in {right:,} of {len(d):,}. Tally can make that a yes or a no for each, to count and to compare.",
            "fix": {"op": "compute", "target": into, "expr": f"{mine} = {key}", "label": f"{a} was right"}, "fix_label": "Right, yes or no",
            "fills": {r: list(dict.fromkeys(into if n in (mine, key) else n for n in as_list(v))) for r, v in slots.items() if {mine, key} & set(as_list(v))}}


def done_lately(files, meta: dict, goal: str, variables: dict[str, dict], slots: dict) -> dict | None:
    """The day each boiler was last serviced or each donor last gave: whether
    that was lately enough is a yes or a no, and what is wanted."""
    from . import expiry
    from .transforms import free_name

    about, names = as_list(slots.get("outcome" if goal == "groups" else "vars")), [n for r in slots.values() for n in as_list(r) if n in variables]
    done = [n for n in dict.fromkeys(about) if n in variables and expiry.was_done(variables[n])]
    if not done or any(variables[n]["type"] == "date" and n not in done for n in names):
        return None
    now = dt.date.today()
    last = [str((variables[n].get("stats") or {}).get("max") or "")[:10] for n in done]
    months = min(expiry.good_for(variables[n]) for n in done)
    if not all(last) or max(last) > now.isoformat() or max(last) < (now - dt.timedelta(days=15 * months)).isoformat():       # booked ahead, or an old file
        return None
    d = files.read_frame(meta, done)
    import pandas as pd

    since = lambda m: pd.Timestamp(now) - pd.DateOffset(months=m)
    late = lambda m: any((d[n].dt.normalize() < since(m)).any() for n in done)
    if not (late(months) or d[done].isna().any(axis=None)):         # every one of them lately
        months = next((m for m in (24, 12, 6) if m < months and late(m)), 0)
    if not months:
        return None
    new: list[str] = []
    for n in done:
        new.append(free_name(f"{n[:50]}_lately", [*variables, *new]))
    swap, blank, one = dict(zip(done, new)), int(d[done].isna().sum().sum()), len(done) == 1
    long = lambda m: f"{m // 12} years" if m > 12 else f"{m} months"
    fix = lambda m: {"op": "in_date", "vars": done, "into": new, "on": now.isoformat(), "lasts": m, "blank": "no"}
    said = [variables[n].get("label") or n for n in done]
    text = (f"{said[0]} is the day something was last done. Tally can work out whether that was in the last {long(months)}, a yes or a no that can be counted, compared and listed." if one else
            f"{in_a_line(said, 3)} are the days things were last done. Tally can work out whether each was in the last {long(months)}, a yes or a no for each that can be counted and compared.")
    if blank:
        text += f" {blank:,} {'has' if blank == 1 else 'have'} no date, and {'is' if blank == 1 else 'are'} counted as not done."
    or_ = ungrouped(variables, done[0]) if one else None
    return {"kind": "done_lately", "variable": done[0], "text": text, "fix": fix(months), "fix_label": f"See which were in the last {long(months)}",
            "fills": {r: [swap.get(n, n) for n in as_list(given)] for r, given in slots.items() if any(n in swap for n in as_list(given))}, **({"becomes": new[0]} if one else {}),
            "ways": [{"fix": fix(m), "fix_label": f"In the last {long(m)}"} for m in (6, 12, 24, 36) if m != months and late(m)][-2:],
            **({"or": {k: or_[k] for k in ("fix", "fix_label", "becomes")}} if or_ and "fix" in or_ and or_.get("becomes") else {})}


def still_in_date(files, meta: dict, goal: str, variables: dict[str, dict], slots: dict) -> dict | None:
    """A training matrix, with the day each certificate runs out: who is in
    date is a yes or a no, and what is wanted (expiry.py)."""
    from . import expiry
    from .transforms import free_name

    about = as_list(slots.get("outcome" if goal == "groups" else "vars"))
    said = lambda n: variables[n].get("label") or n
    over = lambda n: expiry.runs_out(variables[n]) or expiry.comes_to_an_end(variables[n], list(variables.values()))
    names = [n for r in slots.values() for n in as_list(r) if n in variables]
    if not about or any(variables[n]["type"] == "date" and not over(n) for n in names):
        return None
    ends = [n for n in dict.fromkeys(names) if over(n)]
    if not ends:
        return None
    now = dt.date.today()
    d = files.read_frame(meta, ends)
    days = [d[n].dropna() for n in ends]
    if not all(len(x) for x in days) or not any((x.dt.date >= now).any() for x in days):           # an old file, with all of them gone
        return None
    import pandas as pd

    soon = None
    if len(ends) == 1 and (k := int(((x := days[0].dt.normalize()) >= pd.Timestamp(now)).mul(x <= pd.Timestamp(now) + pd.DateOffset(months=3)).sum())) and k < len(x):
        into = free_name(f"{ends[0][:50]}_soon", list(variables))
        soon = {"fix": {"op": "ends_within", "var": ends[0], "months": 3, "on": now.isoformat(), "into": into}, "fix_label": f"See the {k:,} that run out in the next 3 months" if k > 1 else "See the one that runs out in the next 3 months",
                "becomes": into, "goal": "describe", "fills": {"vars": [into], "by": [n for n in as_list(slots.get("by" if goal == "describe" else "groups")) if n != ends[0]]}}
    or_ = ungrouped(variables, ends[0]) if len(ends) == 1 else None
    month = {"or": {k: or_[k] for k in ("fix", "fix_label", "becomes")}} if or_ and "fix" in or_ and or_.get("becomes") else {}
    if not any((x.dt.date < now).any() for x in days):             # all of them to come
        return {"kind": "in_date", "variable": ends[0], "text": f"{said(ends[0])} is the day {"something runs out" if expiry.runs_out(variables[ends[0]]) else "each comes to an end"}, and none has yet. Tally can say which do in the 3 months from today, a yes or a no that can be counted, compared and listed.", **soon, **month} if soon else None
    new: list[str] = []
    for n in ends:
        new.append(free_name(f"{n[:50]}_in_date" if expiry.runs_out(variables[n]) else "still_running", [*variables, *new]))
    swap = dict(zip(ends, new))
    fills = {r: [swap.get(n, n) for n in as_list(given)] for r, given in slots.items() if any(n in swap for n in as_list(given))}
    blank, one = int(sum(d[n].isna().sum() for n in ends)), len(ends) == 1
    fix = {"op": "in_date", "vars": ends, "into": new, "on": now.isoformat()}
    running = not any(expiry.runs_out(variables[n]) for n in ends)
    text = (f"{said(ends[0])} is the day each comes to an end. Tally can work out whether each is still running today, a yes or a no that can be counted and compared." if one and running else
            f"{said(ends[0])} is the day something runs out. Tally can work out whether each is still in date today, a yes or a no that can be counted and compared." if one else
            f"{in_a_line([said(n) for n in ends], 3)} are the days things run out. Tally can work out whether each is still in date today, a yes or a no for each that can be counted and compared.")
    if blank:
        text += f" {blank:,} {'has' if blank == 1 else 'have'} no date: that may mean never done, or not needed, and only you know which."
    label = "Work out which are still running" if running else "Work out which are in date"
    ways = [{"fix": {**fix, "blank": "no"}, "fix_label": f"{label}, with no date as a no"}] if blank else []
    return {"kind": "in_date", "variable": ends[0], "text": text, "fills": fills, "fix": fix, "fix_label": f"{label}, leaving out those with no date" if blank else label,
            **({"ways": ways} if (ways := [*([soon] if soon else []), *ways]) else {}), **month}


def still_to_do(files, meta: dict, goal: str, variables: dict[str, dict], slots: dict) -> dict | None:
    """The day a task or a bill is due, beside whether it is done: which are
    overdue today is what the list is kept for (todo.py)."""
    from . import expiry, todo
    from .transforms import free_name

    role = "outcome" if goal == "groups" else "vars"
    about = [n for n in as_list(slots.get(role)) if n in variables]
    if len(about) != 1 or variables[about[0]]["type"] != "date" or expiry.runs_out(variables[about[0]]) or not todo.DUE.search(todo.said_of(variables[about[0]])) or any(str(v.get("label") or v["name"]).lower().startswith("overdue") for v in variables.values()):
        return None
    due, said = about[0], lambda n: variables[n].get("label") or n
    if any(v["type"] == "date" and n != due and dated.against_a_target(said(due), said(n)) and not _BEGAN.search(said(n).replace("_", " ")) for n, v in variables.items()):              # the day each was done says more (came_by_its_day)
        return None
    found = []
    for n, v in variables.items():
        if n not in {x for r in slots.values() for x in as_list(r)} and v["type"] in ("text", "number") and (v.get("stats") or {}).get("distinct", 0) <= 101:
            answers = files.read_frame(meta, [n])[n].dropna().unique().tolist()
            if over := todo.finished(v, answers):
                found.append((n, over))
    if len(found) != 1:
        return None
    state, over = found[0]
    now = dt.date.today()
    d = files.read_frame(meta, [due, state])
    done = d[state].isin(over)
    late = (d[due].dt.date < now) & ~done
    if d[due].notna().sum() < 5 or not late.any() or not ((d[due].dt.date >= now) | done).any():
        return None
    into = free_name("overdue", list(variables))
    called = [str((variables[state].get("values") or {}).get(code_key(x), f"{x:g}" if isinstance(x, float) else x)) for x in over]
    or_ = ungrouped(variables, due)
    k = int(late.sum())
    return {"kind": "overdue", "variable": due, "becomes": into, "fills": {role: [into]},
            "text": f"{k:,} of these {len(d):,} {'has' if k == 1 else 'have'} a day before today under {said(due)}, and {'does' if k == 1 else 'do'} not say {' or '.join(f'“{x}”' for x in called[:3])}{' or the like' if len(called) > 3 else ''} under {said(state)}. Tally can make that a yes or a no for each, as things stand today.",
            "fix": {"op": "overdue", "due": due, "status": state, "finished": over, "on": now.isoformat(), "into": into}, "fix_label": "See which are overdue",
            **({"or": {k: or_[k] for k in ("fix", "fix_label", "becomes")}} if or_ and "fix" in or_ and or_.get("becomes") else {})}


def what_it_comes_to(files, meta: dict, goal: str, variables: dict[str, dict], slots: dict) -> dict | None:
    """Three tickets at £12.50: what the row comes to is the one times the other (made_of.py)."""
    from .transforms import free_name

    about = [n for n in as_list(slots.get("vars")) if n in variables]
    found = made_of.so_many_at_so_much(list(variables.values())) if goal == "describe" and about else None
    if not found or found["price"] not in about or set(about) - {found["many"], found["price"]}:
        return None
    many, price = found["many"], found["price"]
    d = files.read_frame(meta, [many, price]).dropna()
    if len(d) < 5 or d[price].min() < 0 or d[many].nunique() < 2:
        return None
    _, money = as_said(found["label"], lambda y: fmt_num(y, 0))
    into = free_name(re.sub(r"\W+", "_", re.sub(r" \(.*", "", found["label"])), list(variables))
    said = lambda n: variables[n].get("label") or n
    return {"kind": "what_it_comes_to", "variable": price, "becomes": into, "fills": {"vars": [into]},
            "text": f"An average of {made_of.bare(variables[price])} takes one of a thing for as much as a hundred. Each {made_of.bare(variables[price])} times its {made_of.bare(variables[many])} is what the row comes to, {money(float((d[many] * d[price]).sum()))} in all.",
            "fix": {"op": "compute", "target": into, "expr": f"{many} * {price}", "label": found["label"]}, "fix_label": "Work out what each comes to"}


def what_was_left(files, meta: dict, goal: str, variables: dict[str, dict], slots: dict) -> dict | None:
    """What each event took, and what it cost: the one less the other is what it was for."""
    from .transforms import free_name

    role = {"groups": "outcome", "repeated": "measures"}.get(goal, "vars")
    about = [n for n in as_list(slots.get(role)) if n in variables]
    found = made_of.in_and_out(list(variables.values())) if about else None
    if not found or set(about) - {found["in"], found["out"]} or goal != "repeated" and about == [found["out"]]:
        return None
    a, b = found["in"], found["out"]
    d = files.read_frame(meta, [a, b]).dropna()
    if len(d) < 5 or d[[a, b]].min().min() < 0 or (d[a] < d[b]).mean() > 0.75:                # in hundreds, or by the head, if nearly all of them cost more
        return None
    left = d[a] - d[b]
    _, money = as_said(found["label"], lambda y: fmt_num(y, 0))
    total, lost = float(left.sum()), int((left < 0).sum())
    into = free_name(re.sub(r"\W+", "_", re.sub(r" \(.*", "", found["label"])), list(variables))
    return {"kind": "what_was_left", "variable": a, "becomes": into, "fills": {role: [into]} if goal != "repeated" else {"vars": [into]}, **({"goal": "describe"} if goal == "repeated" else {}),
            "text": f"{made_of.bare(variables[a])} less {made_of.bare(variables[b])} is {money(total)} over these {len(d):,}"
                    + (f", and {lost:,} of them cost more than {'it' if lost == 1 else 'they'} took" if lost else "") + ". Tally can work out what was left for each.",
            "fix": {"op": "compute", "target": into, "expr": f"{a} - {b}", "label": found["label"]}, "fix_label": "Work out what was left"}


def _within(label: str) -> str:
    """A label as it goes on after another word: Value (£) in Expected value (£), and VAT as it was."""
    return label[:1].lower() + label[1:] if label[1:2].islower() else label


_CHANCE = re.compile(r"\b(probability|likelihood|chance|win rate|confidence)\b", re.I)
_WORTH = re.compile(r"\b(value|amount|worth|cost|impact|exposure|revenue|fee|bid|ask(ed)?|budget)\b", re.I)


def by_its_chance(files, meta: dict, goal: str, variables: dict[str, dict], slots: dict) -> dict | None:
    """What each sale or grant would bring in, beside how likely it is: all
    of them added up is more than will come."""
    from .transforms import free_name

    about = [n for n in as_list(slots.get("outcome" if goal == "groups" else "vars")) if n in variables]
    said = lambda n: str(variables[n].get("label") or n)
    if len(about) != 1 or not (v := variables[about[0]])["type"] == "number" or v.get("measure") != "scale" or not _WORTH.search(said(about[0])) or not re.search("[£$€]", said(about[0])) \
            or any(w["type"] == "number" and re.match(r"\W*(expected|weighted)\b", said(x), re.I) for x, w in variables.items()):
        return None
    n = about[0]
    chances = [c for c, w in variables.items() if c != n and w["type"] == "number" and not w.get("values") and _CHANCE.search(said(c).replace("_", " ")) and not re.search(r"\b(level|interval)\b", said(c), re.I)]
    if len(chances) != 1:
        return None
    c = chances[0]
    d = files.read_frame(meta, [n, c]).dropna()
    top = 1 if len(d) and d[c].max() <= 1 and (d[c] % 1 != 0).any() else 100 if "%" in said(c) else 0
    if len(d) < 5 or not top or d[c].min() < 0 or d[c].max() > top or d[c].nunique() < 2 or d[n].min() < 0:
        return None
    label = said(n)
    bare, money = as_said(label, lambda y: fmt_num(y, 0))
    into = free_name(f"{n[:50]}_expected", list(variables))
    return {"kind": "by_its_chance", "variable": n, "becomes": into,
            "text": f"All of them come to {money(float(d[n].sum()))}, though not all of them will happen. Each taken by its {re.sub(r' ?[(]%[)]$', '', said(c))}, half of an amount that is 50% likely, they come to {money(float((d[n] * d[c]).sum() / top))}.",
            "fix": {"op": "compute", "target": into, "expr": f"{n} * {c} / 100" if top == 100 else f"{n} * {c}", "label": f"Expected {_within(label)}"}, "fix_label": "Take each by how likely it is"}


def by_its_weight(files, meta: dict, goal: str, variables: dict[str, dict], slots: dict) -> dict | None:
    """Bids marked for quality, price and social value, where quality counts
    for half: a weight for each criterion stands beside the scores."""
    from .transforms import free_name

    about = [n for n in as_list(slots.get("outcome" if goal == "groups" else "vars")) if n in variables]
    said = lambda n: str(variables[n].get("label") or n).replace("_", " ")
    if len(about) != 1 or meta.get("weight") or variables[about[0]]["type"] != "number" or not re.search(r"\b(scores?|marks?|points|ratings?)\b", said(about[0]), re.I) or re.search(r"\bweight", said(about[0]), re.I):
        return None
    n = about[0]
    weights = [w for w, v in variables.items() if w != n and v["type"] == "number" and re.fullmatch(r"\W*(criteri(on|a) |question )?weight(ing|s)?( ?[(]?%[)]?)?\W*", said(w), re.I)]
    of = [w for w, v in variables.items() if v["type"] == "text" and re.fullmatch(r"\W*(criteri(on|a)|questions?|sections?|categor(y|ies)|components?|elements?|dimensions?)( name)?\W*", said(w), re.I)]
    if len(weights) != 1 or len(of) != 1 or any(re.search(r"\bweighted\b", said(w), re.I) for w in variables):
        return None
    w, of = weights[0], of[0]
    d = files.read_frame(meta, [n, w, of]).dropna()
    each = d.groupby(of, observed=True)[w]
    if len(d) < 6 or not (each.nunique() == 1).all() or not 2 <= each.ngroups <= 30 or d[w].nunique() < 2 or d[w].min() < 0:
        return None
    counts = each.first()
    total = float(counts.sum())
    if not total > 0 or d[of].value_counts().nunique() != 1:                # every criterion marked as often as the next, or the average is of something else
        return None
    even = total / len(counts)
    into = free_name(f"{n[:50]}_weighted", list(variables))
    most, least = counts.idxmax(), counts.idxmin()
    return {"kind": "by_its_weight", "variable": n, "becomes": into,
            "text": f"{said(w)} says how much each {said(of)} counts: {fmt_num(100 * counts[most] / total, 0)}% for “{most}” and {fmt_num(100 * counts[least] / total, 0)}% for “{least}”. As they stand the scores all count the same. Tally can work out a weighted score, whose average is the weighted average.",
            "fix": {"op": "compute", "target": into, "expr": f"{n} * {w} / {even:.10g}", "label": f"Weighted {_within(variables[n].get('label') or n)}"}, "fix_label": "Count each by its weight"}


_A_JUDGE = re.compile(r"\b(judge|marker|examiner|assessor|reviewer|panell?ist|grader|scorer)\b", re.I)
_ALREADY_PUT_TOGETHER = re.compile(r"^\W*(?:(?:overall|final|grand|combined) )?(?:totals?|averages?|mean|sum|score|marks?|result|place|position|rank(?:ing)?)(?: (?:score|marks?|points))?\W*$", re.I)


def who_came_top(files, meta: dict, goal: str, variables: dict[str, dict], slots: dict) -> dict | None:
    """Marks for each entry from every judge, side by side. How each judge
    marked, and whether they agree, is not what the marks were given for:
    that is which entry did best."""
    from .transforms import free_name

    names = [n for n in as_list(slots.get("vars")) if n in variables]
    these = [variables[n] for n in names]
    said = lambda n: str(variables[n].get("label") or n).replace("_", " ").strip()
    if not 2 <= len(names) <= 12 or as_list(slots.get("by" if goal == "describe" else "allow")) or any(v["type"] != "number" or v.get("measure") == "nominal" for v in these):
        return None
    if not judged_the_same(these) or not all(_A_JUDGE.search(said(n)) for n in names) or any(_ALREADY_PUT_TOGETHER.search(said(n)) for n in variables if n not in names):
        return None
    rows = int(meta.get("rows") or 0)
    entry = next((n for n, v in variables.items() if n not in names and v["type"] == "text" and (v.get("stats") or {}).get("distinct") == rows and not (v.get("stats") or {}).get("missing")), None)
    if entry is None or not 3 <= rows <= 60:
        return None
    into, each = free_name("average_mark", list(variables)), _within(said(entry))
    return {"kind": "who_came_top", "variable": names[0], "goal": "describe", "fills": {"vars": [into], "by": [entry]},
            "text": f"{in_a_line([said(n) for n in names])} are marks for the same things, so on their own they say how each judge marked. Tally can work out the average mark that each {each} was given, and list them with the highest first.",
            "fix": {"op": "scale", "vars": names, "into": into, "label": f"Average of the {len(names)} marks", "score": "mean", "as_given": True}, "fix_label": f"Work out the average for each {each}" if len(each) <= 30 else "Work out the averages"}


def against_its_limit(files, meta: dict, goal: str, variables: dict[str, dict], slots: dict) -> dict | None:
    """In stock, beside the level at which each is ordered again: which are
    at it is what the list is kept for (limits.py)."""
    from . import limits
    from .transforms import free_name

    role = {"groups": "outcome", "repeated": "measures"}.get(goal, "vars")
    about = [n for n in as_list(slots.get(role)) if n in variables]
    said = lambda n: re.sub(r" \([^()]{1,12}\)$", "", variables[n].get("label") or n)
    tried = [(n, *found) for n in about if (found := limits.limit_of(variables[n], list(variables.values())))]
    if len(tried) != 1 or set(about) - set(tried[0][:2]):
        return None
    n, limit, side = tried[0]
    d = files.read_frame(meta, [n, limit]).dropna()
    sign, how = limits.past_it(side, limits.said_of(variables[limit]))
    if len(d) < 5:
        return None
    past = int({"<": d[n] < d[limit], "<=": d[n] <= d[limit], ">": d[n] > d[limit]}[sign].sum())
    into = free_name(f"{n[:40]}_{how.replace(' ', '_')}_limit", list(variables))
    if not past or past == len(d) or any(re.search(rf"\b{how} {re.escape(said(limit))}$", str(v.get("label") or ""), re.I) for v in variables.values()):               # none are, or it is made already
        return None
    fills = {"outcome": [into]} if goal == "groups" else {"vars": [into]}
    return {"kind": "against_its_limit", "variable": n, "becomes": into, **({"goal": "describe"} if goal == "repeated" else {}), "fills": fills,
            "text": f"{said(n)} has {said(limit)} beside it, and {past:,} of these {len(d):,} {'is' if past == 1 else 'are'} {how} it. An average does not show which. Tally can make that a yes or a no for each, to count, compare, or list only those.",
            "fix": {"op": "past_limit", "var": n, "limit": limit, "how": how.replace(" ", "_"), "into": into}, "fix_label": f"See which are {how} it"}


_AIMED_AT = re.compile(r"\b(target|goal)\b", re.I)
_AS_IT_IS_NOW = re.compile(r"\b(current|latest|now|end|final|today'?s?|actual)\b", re.I)
_AS_IT_WAS = re.compile(r"\b(start(ing)?|initial|baseline|first|joining|original)\b", re.I)


def got_there(files, meta: dict, goal: str, variables: dict[str, dict], slots: dict) -> dict | None:
    """Current weight beside a target weight for each member: how many have
    reached their own target, which the two averages do not say. Which way
    is the right way is told by where they started."""
    from .transforms import free_name

    about = [n for n in as_list(slots.get("measures" if goal == "repeated" else "vars")) if n in variables]
    said = lambda n: str(variables[n].get("label") or n).replace("_", " ").strip()
    bare = lambda n: re.sub(r" \([^()]{1,12}\)$", "", said(n))
    number = [n for n, v in variables.items() if v["type"] == "number" and not v.get("values")]
    kinds = [[n for n in number if like.search(said(n))] for like in (_AS_IT_WAS, _AS_IT_IS_NOW, _AIMED_AT)]
    if any(len(k) != 1 for k in kinds) or len({" ".join(like.sub("", said(k[0])).casefold().split()) for k, like in zip(kinds, (_AS_IT_WAS, _AS_IT_IS_NOW, _AIMED_AT))}) != 1:
        return None
    (start,), (now,), (aim,) = kinds
    if now not in about or set(about) - {start, now, aim} or as_list(slots.get("by" if goal == "describe" else "groups")):
        return None
    d = files.read_frame(meta, [start, now, aim]).dropna()
    down = bool(len(d) >= 5 and (d[aim] < d[start]).mean() > 0.9)
    if not down and not (len(d) >= 5 and (d[aim] > d[start]).mean() > 0.9):
        return None                                     # some are to put weight on and others to lose it
    there = int((d[now] <= d[aim]).sum() if down else (d[now] >= d[aim]).sum())
    how = "at_or_below" if down else "at_or_above"
    into = free_name(f"{now[:40]}_reached_target", list(variables))
    if not there or there == len(d) or any(str(v.get("label") or "").endswith(f"{how.replace('_', ' ')} {bare(aim)}") for v in variables.values()):
        return None
    return {"kind": "got_there", "variable": now, "goal": "describe", "fills": {"vars": [into]},
            "text": f"{there:,} of these {len(d):,} {'has' if there == 1 else 'have'} reached {bare(aim)}, each their own. The averages do not say so. Tally can make that a yes or a no for each, to count, compare, or list only those.",
            "fix": {"op": "past_limit", "var": now, "limit": aim, "how": how, "into": into}, "fix_label": "See who has reached it"}


def how_overdue(files, meta: dict, variables: dict[str, dict], slots: dict) -> dict | None:
    """Money owed, with how many days late each bill is: added up for those
    not yet due, up to 30 days, up to 60 and so on, as an aged debt report has it."""
    from . import limits
    from .transforms import free_name

    about = [n for n in as_list(slots.get("vars")) if n in variables]
    if as_list(slots.get("by")) or not 1 <= len(about) <= 2 or any(v.get("cuts") for v in variables.values()):
        return None
    number = [v for v in variables.values() if v["type"] == "number" and v.get("measure") == "scale"]
    late = [v["name"] for v in number if limits.is_days_late(limits.said_of(v))]
    owed = [v["name"] for v in number if limits.is_owed(limits.said_of(v))]
    if len(late) != 1 or len(owed) != 1 or set(about) - {late[0], owed[0]}:
        return None
    days = files.read_frame(meta, late)[late[0]].dropna()
    if len(days) < 10 or days.max() <= limits.AGES[1] or (days % 1 != 0).any():
        return None
    label = lambda n: re.sub(r" \([^()]{1,12}\)$", "", variables[n].get("label") or n)
    cuts = [c for c in limits.AGES if c < days.max() and c >= days.min()]
    into = free_name(f"{late[0][:50]}_banded", list(variables))
    return {"kind": "how_overdue", "variable": owed[0], "fills": {"vars": owed, "by": [into]},
            "text": f"{label(owed[0])} can be added up by how late it is: up to 30 days, 31 to 60 and so on. That is how a list of debts is mostly read.",
            "fix": {"op": "bins", "var": late[0], "into": into, "method": "cutpoints", "cuts": cuts}, "fix_label": "Add it up by how late it is"}


_PAID = re.compile(r"\b(salar(y|ies)|pay|wages?|earnings|remuneration)\b", re.I)
_AS_IF_FULL = re.compile(r"\b(fte|wte|full[- ]?time|pro[- ]?rata|per hour|hourly|an hour|per day|daily|day rate|hour rate|band|grade|gap|date|scale point|review|satisfaction|rise|increase|bonus)\b", re.I)
_HOW_FULL = re.compile(r"\b(fte|wte|(full|whole)[- ]?time[- ]?equivalent)\b|\b(contract(ed|ual)?|weekly|working) (weekly )?hours\b|\bhours (per|a|each) week\b|\bhours/ ?week\b", re.I)


def part_time_pay(files, meta: dict, goal: str, variables: dict[str, dict], slots: dict) -> dict | None:
    """Pay by gender where more of the women work part time: what they are
    paid is lower for their hours as well as for their rate, and the two are
    different questions."""
    from .transforms import free_name

    said = lambda n: str(variables[n].get("label") or n).replace("_", " ")
    about = [n for n in as_list(slots.get({"groups": "outcome", "predict": "outcome"}.get(goal, "vars"))) if n in variables]
    asked = {n for r in slots.values() for n in as_list(r)}
    pay = [n for n in about if variables[n]["type"] == "number" and variables[n].get("measure") == "scale" and _PAID.search(said(n)) and not _AS_IF_FULL.search(said(n))]
    hours = [n for n, v in variables.items() if n not in asked and v["type"] == "number" and not v.get("values") and _HOW_FULL.search(said(n)) and not _PAID.search(said(n))]
    if len(pay) != 1 or len(hours) != 1 or len(asked) < 2 or any(_PAID.search(said(n)) and _AS_IF_FULL.search(said(n)) for n in variables):
        return None
    n, h = pay[0], hours[0]
    d = files.read_frame(meta, [n, h]).dropna()
    x = d[h]
    if len(d) < 10 or x.min() <= 0:
        return None
    full = 1.0 if x.max() <= 1.2 else 100.0 if "%" in said(h) and x.max() <= 100 else float(x[x >= 0.8 * x.max()].mode().iloc[0])          # the week most of those near the top work
    if full > 1.2 and full != 100 and not 30 <= full <= 48:
        return None
    part = x < 0.95 * full
    if not 0.05 <= part.mean() <= 0.95 or not d[n][part].mean() < 0.95 * d[n][~part].mean():             # a rate for the year, the same whatever the hours, is as if full time already
        return None
    label = str(variables[n].get("label") or n)
    bare, money = as_said(label, lambda y: fmt_num(y, 0))
    unit = m[0] if (m := re.search(r" \([^()]{1,12}\)$", label)) else ""
    into = free_name(f"{n[:50]}_full_time", list(variables))
    return {"kind": "part_time_pay", "variable": n, "becomes": into,
            "text": f"{int(part.sum()):,} of these {len(d):,} work less than full time by {variables[h].get('label') or h}, with an average {bare} of {money(float(d[n][part].mean()))} against {money(float(d[n][~part].mean()))} for the rest. "
                    "Compared as it stands, a group with more part-time staff looks lower paid for its hours alone. Tally can work out what each would be paid full time, at the rate they are on.",
            "fix": {"op": "compute", "target": into, "expr": f"{n} / {h}" if full == 1 else f"{n} * {full:g} / {h}", "label": f"{label.removesuffix(unit)}, as if full time{unit}"}, "fix_label": "Work out full-time pay"}


def large_and_small_alike(files, meta: dict, goal: str, variables: dict[str, dict], slots: dict) -> dict | None:
    """A percentage for each school beside how many pupils it has: the
    average of the percentages is of schools, and a school of 12 counts for
    as much as one of 120. Where the counts themselves are in the file their
    rate is compared (as_rates), and nothing need be said."""
    import numpy as np

    from .procedures.rate import out_of

    about = as_list(slots.get("outcome" if goal == "groups" else "vars"))
    rows = int(meta.get("rows") or 0)
    if len(about) != 1 or about[0] not in variables or meta.get("weight") or not 5 <= rows <= 100_000:
        return None
    v, said = variables[about[0]], lambda n: str(variables[n].get("label") or n)
    ends = v.get("stats") or {}
    if v["type"] != "number" or v.get("values") or v.get("measure") != "scale" or not re.search(r"%|\bper ?cent", said(v["name"])) or ends.get("min") is None or ends["min"] < 0 or not 1 < ends["max"] <= 100:
        return None
    asked = {n for r in slots.values() for n in as_list(r)}
    sizes = [n for n, x in variables.items() if n not in asked and x["type"] == "number" and x.get("measure") == "scale" and "%" not in said(n) and out_of(said(n))]
    if len(sizes) != 1 or share_of(files, meta, v["name"], []):
        return None
    size, by = sizes[0], [n for n in as_list(slots.get("groups" if goal == "groups" else "by")) if n in variables]
    d = files.read_frame(meta, list(dict.fromkeys([v["name"], size, *by]))).dropna(subset=[v["name"], size])
    x, n = d[v["name"]].to_numpy(float), d[size].to_numpy(float)
    if len(d) < 5 or n.min() <= 0 or (n != np.round(n)).any() or n.max() < 3 * n.min():
        return None
    even, sized = float(x.mean()), float((x * n).sum() / n.sum())
    apart = [abs(sized - even)]
    if len(by) == 1 and groups_in(variables[by[0]]) <= 12:
        apart += [abs(float(g[v["name"]].mean()) - float((g[v["name"]] * g[size]).sum() / g[size].sum())) for _, g in d.groupby(by[0], observed=True)]
    if max(apart) < 1:                      # the same to the nearest percent, whichever way
        return None
    whole = lambda y: f"{fmt_num(y, 0)}"
    return {"kind": "large_and_small_alike", "variable": v["name"],
            "text": f"Each row has a percentage of its own, and the average takes one with {whole(n.min())} {said(size)} for as much as one with {whole(n.max())}. That is {fmt_num(even, 1)}% as the rows stand, and {fmt_num(sized, 1)}% with each counted by its {said(size)}. "
                    "The first is right for a question about the rows, such as the usual school, and the second for one about everybody in them.",
            "fix": {"op": "weight", "var": size, "kind": "survey"}, "fix_label": f"Count each by its {said(size)}"}


def not_a_group(files, meta: dict, variables: dict[str, dict], slots: dict) -> dict | None:
    """Three people who preferred not to say are no group to set beside the
    women and the men, and neither is one of four among hundreds. In a
    trial with four in every group they are what there is."""
    from . import ratings
    from .datasets import code_key, missing_mask
    from .transforms import free_name

    outcomes = [n for n in as_list(slots.get("outcome")) if n in variables]
    for n in as_list(slots.get("groups")):
        v = variables.get(n)
        if v is None or v["type"] not in ("text", "number") or v.get("measure") == "scale" or not 3 <= groups_in(v) <= MANY_GROUPS or v["type"] == "number" and not v.get("values"):
            continue
        df = files.read_frame(meta, [n, *outcomes])
        df = df[df[n].notna() & df[outcomes].notna().any(axis=1) & ~missing_mask(df[n], v)]
        counts = df[n].value_counts()
        values = v.get("values") or {}
        called = {g: str(values.get(code_key(g), g if isinstance(g, str) else code_key(g))).strip() for g in counts.index}
        unsaid = ratings.none_among(called.values())
        none = [g for g in counts.index if called[g] in unsaid]
        rest = counts.drop(none)
        usual = float(rest[rest >= FEW_IN_GROUP].median()) if (rest >= FEW_IN_GROUP).any() else 0.0
        few = [g for g in rest.index if rest[g] < FEW_IN_GROUP and rest[g] < 0.2 * usual] if v.get("measure") == "nominal" and ratings.in_order(list(called.values())) is None else []
        kept = [g for g in rest.index if g not in few]
        if not none + few or len(kept) < 2:
            continue
        what = v.get("label") or n
        quoted = lambda gs: in_a_line([f"“{called[g]}”" for g in gs], 4)
        said = [f"{quoted(none)} {'is' if len(none) == 1 else 'are'} no answer to {what}, and would be compared as {'a group' if len(none) == 1 else 'groups'} like the rest ({int(counts[none].sum()):,} case{'' if int(counts[none].sum()) == 1 else 's'})."] if none else []
        if few:
            sizes = [int(counts[g]) for g in few]
            said.append(f"{quoted(few)} {'has only' if len(few) == 1 else 'have only' if len(set(sizes)) == 1 else 'have'} "
                        + (f"{sizes[0]} case{'' if sizes[0] == 1 else 's'}{'' if len(few) == 1 else ' each'}" if len(set(sizes)) == 1 else f"fewer than {FEW_IN_GROUP} cases each") + ". A figure for so few is mostly chance.")
        away = [*none, *few]
        rest_of = f"the {len(away)} of them" if len(away) > 2 else " and ".join(called[g] for g in away)
        name = free_name(f"{n[:52]}_compared", [x["name"] for x in meta["variables"]])
        together = rest_together({**meta, "variables": meta["variables"]}, v, counts.drop(none), few=FEW_IN_GROUP) if few and not none else {}
        return {"kind": "not_a_group", "variable": n, "text": " ".join(said), "becomes": name, "fix_label": f"Leave out {rest_of}",
                "fix": {"op": "recode", "vars": [n], "into": [name], "labels": [f"{what} ({'larger groups' if few else 'those who answered'})"],
                        "rules": [*({"from": g if isinstance(g, str) else float(g), "to": "missing"} for g in away), {"from": "else", "to": "copy"}]},
                **({"or": together} if together else {})}
    return None


_PERIOD = re.compile(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sept?|oct|nov|dec)[a-z]*\b|\bq[1-4]\b|\b(week|wk|month|day|year|quarter|period)\s*\d+\b|\b(19|20)\d\d\b", re.I)
_WHICH_YEAR = re.compile(r"\b(19|20)\d\d\b|\D['’ /-]\d\d\b")
_COUNTED = re.compile(r"^(year|month|week|day|quarter|period|time)s?([_ ]?(no|num|number))?$", re.I)


_HAS_AN_AREA = re.compile(r"\b(post ?codes?|e-?mails?)\b", re.I)
MANY_GROUPS = 12


def same_twice(variables: dict[str, dict], roles: list[dict], slots: dict) -> dict | None:
    """One variable in two places, such as age compared between groups of age.
    A list to describe may hold what it is split by, as long as it holds more."""
    for i, first in enumerate(roles):
        for second in roles[i + 1:]:
            here, there = as_list(slots.get(first["id"])), as_list(slots.get(second["id"]))
            name = next((n for n in here if n in there and n in variables), None)
            if name is None or second["id"] == "by" and first["id"] == "vars" and set(here) - set(there):
                continue
            said = variables[name].get("label") or name
            rest = [n for n in there if n != name]
            out = {"kind": "same_twice", "variable": name, "text": f"{said} is under “{first['label']}” and under “{second['label']}” as well. A variable always goes with itself, so the answer would say nothing about these cases."}
            if rest or not second["min"]:
                return {**out, "fills": {second["id"]: rest}, "fix_label": f"Take it out of “{second['label']}”"}
            return {**out, "text": f"{out['text']} Choose something else for one of the two."}
    return None


_AN_ELECTION = re.compile(r"\b(electorate|turn ?out|registered voters|(spoilt|spoiled|rejected|valid) (votes|ballots|papers)|ballots cast|votes cast)\b", re.I)
_A_PLACE = re.compile(r"\b(position|pos|rank(ing)?|place|placing|order|finish(ed)?)\b", re.I)


def the_order_of_it(files, meta: dict, variables: dict[str, dict], slots: dict) -> dict | None:
    """Finishing position beside finishing time: one is only the order that
    the other puts everybody in."""
    names = [n for role in ("vars", "outcome", "predictors") for n in as_list(slots.get(role)) if n in variables]
    called = lambda n: str(variables[n].get("label") or n)
    places = [n for n in names if variables[n]["type"] == "number" and _A_PLACE.search(called(n).replace("_", " "))]
    if not places or len(names) < 2:
        return None
    for place in places:
        for n in names:
            if n in places or variables[n]["type"] != "number":
                continue
            df = files.read_frame(meta, [place, n]).astype("float64").dropna()
            if len(df) < 8 or df[place].nunique() < 0.9 * len(df) or df[n].nunique() < 8 or not (ordered := df.sort_values([place])[n].diff().dropna()).le(0).all() and not ordered.ge(0).all():
                continue
            role = next((r for r in ("vars", "predictors") if place in as_list(slots.get(r))), None)
            rest = [x for x in as_list(slots.get(role)) if x != place] if role else []
            enough = len(rest) >= (2 if role == "vars" else 1)
            return {"kind": "the_order_of_it", "variable": place, "text": f"{called(place)} is the order that {called(n)} puts them all in, so the two always go together, and finding that they do says nothing new." + ("" if enough else " Choose something else for one of the two."),
                    **({"fills": {role: rest}, "fix_label": f"Leave out {called(place)}"} if enough else {})}
    return None


def parts_of_a_table(files, meta: dict, v: dict) -> dict | None:
    """The first column of a table set out in parts: NORTH, and its wards
    under it. Nobody shares a ward, and the part each is in is a group."""
    from .layout import parts_above, section_rows
    from .transforms import free_name, missing_mask

    info = {x["name"]: x for x in meta["variables"]}
    if v["type"] != "text" or v["name"] != next(iter(info)) or not 1 < len(info) <= 60 or not 4 < (meta.get("rows") or 0) <= 20_000:
        return None
    try:
        df = files.read_frame(meta)
        read = lambda n: df[n].mask(missing_mask(df[n], info[n]))
        heads = section_rows(read, list(info), len(df))
        at = heads or parts_above(read, list(info), len(df))
    except Exception:       # noqa: BLE001 — a caution must never stop the guide
        return None
    if len(at) < 2:
        return None
    label, names = v.get("label") or v["name"], [f"“{str(a).strip()}”" for a in df[v["name"]].iloc[at[:3]]]
    return {"kind": "parts_of_a_table", "variable": v["name"], "becomes": free_name("Section", list(info)),
            "text": f"In {label}, {in_a_line(names)}{' and more' if len(at) > 3 else ''} {'head the rows' if heads else 'are the totals of the rows'} below them, and are no cases of their own. Given to each of those rows in a variable, Section, they are groups to compare.",
            "fix": {"op": "section_names", "var": v["name"]}, "fix_label": "Compare the parts of the table"}


def begins_with(files, meta: dict, v: dict, role: str, only: str = "") -> dict | None:
    """A postcode or a code as what to compare by: nobody shares one, and the
    area, or the letters it begins with, is a group."""
    from .transforms import first_part

    distinct = (v.get("stats") or {}).get("distinct", 0)
    if v["type"] != "text" or distinct <= MANY_GROUPS and not only or role not in (*GROUP_ROLES, "predictors", "allow"):
        return None
    try:
        made = first_part({**meta, "variables": [v]}, files.read_frame(meta, [v["name"]]), {"vars": [v["name"]]})
    except Exception:       # noqa: BLE001 — a caution must never stop the guide
        return None
    (into, about), = made["known"].items()
    if into in {x["name"] for x in meta["variables"]}:
        return None
    label, many = v.get("label") or v["name"], made["df"][into].value_counts()
    what = about["label"].rsplit("(", 1)[1].rstrip(")")
    if only and what != only:
        return None
    if what == beginnings.NUMBERED:
        return {"kind": "first_part", "variable": v["name"], "becomes": into,
                "text": f"{label} names {distinct:,} things, numbered within {len(many)} kinds: {in_a_line([f'“{k}”' for k in many.index[:4]])}{' and more' if len(many) > 4 else ''}. To compare the kinds, rather than each with every other, use the name without its number.",
                "fix": {"op": "first_part", "vars": [v["name"]]}, "fix_label": "Use the name without its number"}
    return {"kind": "first_part", "variable": v["name"], "becomes": into,
            "text": f"{label} has {distinct:,} different answers, too many to compare. By {what} there are {len(many)} groups, such as {' and '.join(f'“{k}” ({n:,})' for k, n in many.head(2).items())}.",
            "fix": {"op": "first_part", "vars": [v["name"]]}, "fix_label": f"Use the {what}"}


def _two_times(files, meta: dict, variables: dict[str, dict], pair: list[str]) -> dict | None:
    """Call time and On scene, chosen as the first and the second: the time from the one to the other."""
    if any(variables[n]["type"] != "text" for n in pair):
        return None
    frame = files.read_frame(meta, pair)
    return _one_time_to_another(meta, frame, (pair[0], pair[1])) if all(amounts.hours_on(frame[n].dropna().unique().tolist()) for n in pair) else None


def _since(files, meta: dict, v: dict) -> dict | None:
    """Seen, beside when each arrived: how long it took says more than the
    time of day it happened at."""
    said = {x["name"]: f"{x.get('label') or ''} {x['name']}" for x in meta["variables"] if x["type"] == "text"}
    said = {n: s for n, s in said.items() if n == v["name"] or any(one.search(s.replace("_", " ")) for one in (amounts.STARTS, amounts.SETS_OFF, amounts.DUE))}
    frame = files.read_frame(meta, list(said))
    shift = amounts.start_and_finish({n: s for n, s in said.items() if n == v["name"] or amounts.hours_on(frame[n].dropna().unique().tolist())})
    return _one_time_to_another(meta, frame, shift) if shift and shift[1] == v["name"] else None


def _one_time_to_another(meta: dict, frame, shift: tuple[str, str]) -> dict | None:
    from .transforms import time_between

    made = time_between({**meta, "variables": [x for x in meta["variables"] if x["name"] in shift]}, frame[list(shift)], {"start": shift[0], "end": shift[1]})
    into, = made["known"]
    if into in {x["name"] for x in meta["variables"]}:
        return None
    first, last = (next(x.get("label") or n for x in meta["variables"] if x["name"] == n) for n in shift)
    unit = into.split("_")[0]
    return {"kind": "clock_hours", "variable": shift[1], "becomes": into,
            "text": f"{last} is a time of day, held as words, so there is no average or trend of it. The {unit} from {first} to {last} are a number, {_plain(made['df'][into].min())} to {_plain(made['df'][into].max())} here.",
            "fix": {"op": "time_between", "start": shift[0], "end": shift[1], "unit": unit, "into": into}, "fix_label": _from_to(unit, first, last)}


def _plain(x: float) -> str:
    return f"{x:,.2f}".rstrip("0").rstrip(".")


_AN_AMOUNT_GIVEN = re.compile(r"\b(dose|dosage|conc|concentration|dilution|titre|titer|[mnuµμ]?[mg]/(kg|m?l|l)|[nuµμm]m|mg|ug|µg|ng|moi|cfu|ppm|ppb|strength)\b", re.I)


def told_twice(files, meta: dict, goal: str, variables: dict, slots: dict) -> dict | None:
    """Attendance as a percentage, and the sessions missed that it was worked
    out from: that they go together says only how it was worked out."""
    names = [n for n in dict.fromkeys(as_list(slots.get("vars" if goal == "relate" else "outcome")) + as_list(slots.get("predictors"))) if variables.get(n, {}).get("type") == "number" and variables[n].get("measure") != "nominal"
             and (variables[n].get("stats") or {}).get("distinct", 0) >= 3 and not re.search(r"(?<![a-z])(year|yr|time)(?![a-z])", f"{n} {variables[n].get('label') or ''}".replace("_", " "), re.I)]
    if not 2 <= len(names) <= 30 or not int(meta.get("rows") or 0) >= 10:
        return None
    d = files.read_frame(meta, names).head(50_000).astype("float64")
    r, steps = d.corr(min_periods=10), {n: variables[n]["stats"]["distinct"] for n in names}
    exactly = lambda a, b: abs(r.loc[a, b]) >= 0.999999 and len(both := d[[a, b]].dropna()) >= 20 and both.nunique().min() >= 3            # FTE of .5, .8 and 1, and hours of 18.75, 30 and 37.5
    pairs = [(a, b) for i, a in enumerate(names) for b in names[i + 1:] if (abs(r.loc[a, b]) >= 0.998 if min(steps[a], steps[b]) >= 8 else exactly(a, b)) and not judged_the_same([variables[a], variables[b]])]
    if goal == "predict":                               # predictors that say the same as each other are told of by the model
        pairs = [p for p in pairs if p[0] in as_list(slots.get("outcome"))]
    if not pairs:
        return None
    a, b = (variables[n].get("label") or n for n in pairs[0])
    way = "" if r.loc[pairs[0]] > 0 else ", one falling as the other rises"
    return {"kind": "told_twice", "variable": pairs[0][1], "text": f"{a} and {b} go together almost exactly{way}. If one was worked out from the other, as a percentage is from a count, or they are one thing in two units, "
                                                                   f"a test of the two says nothing new, and {'one of them is enough' if goal == 'relate' else f'{b} leaves the other predictors nothing to explain'}."}


MOST_ADDED = 60             # columns beside a total that it may be made of


def _made_up_of(y, beside) -> tuple[int, int, bool] | None:
    """The fewest columns next to one another that a number is the sum of in
    every row, or the average of: where they start and end, and whether it is
    the average."""
    import numpy as np

    here = ~np.isnan(y)
    if here.sum() < 10 or len(np.unique(y[here])) < 5:
        return None
    near = 0.02 * float(np.std(y[here]))                   # a rounded figure is a hair off. Returns of 0.003 are all within a penny of one another
    y, some, gaps = y[here], np.nan_to_num(beside[here]), np.isnan(beside[here])
    width, telling = some.shape[1], np.unique(np.linspace(0, len(y) - 1, 60).astype(int))
    def up_to(m):
        return np.concatenate([np.zeros((len(m), 1)), np.cumsum(m, axis=1)], axis=1)
    sums, missing = up_to(some[telling]), up_to(gaps[telling])
    for k in range(2, width + 1):                          # how many of them
        added, whole = sums[:, k:] - sums[:, :-k], missing[:, k:] == missing[:, :-k]
        for average in (False, True):
            most = min(near, 0.006 * (1 if average else k)) + 1e-9
            fits = ((np.abs(added / (k if average else 1) - y[telling, None]) <= most) | ~whole).all(axis=0) & whole.any(axis=0)
            for start in np.flatnonzero(fits).tolist():
                full = ~gaps[:, start:start + k].any(axis=1)
                parts, of = some[full, start:start + k], y[full]
                if len(of) < 10 or len(np.unique(of)) < 5 or not (np.abs(parts.sum(axis=1) / (k if average else 1) - of) <= most).all():
                    continue
                if ((parts != 0).sum(axis=0) >= 2).sum() >= 2 and (np.abs(parts - of[:, None]) > most).any(axis=0).all():       # nobody walked at 3 in the morning. None of them is the whole of it
                    return start, start + k, average
    return None


def a_part_of_it(files, meta: dict, goal: str, variables: dict, slots: dict) -> dict | None:
    """Everybody out of work beside those out of work under 25, or a scale's
    total beside one of its questions: the one is in the other, so the two go
    together whatever is behind them. A total, or an average, is found by its
    being so in every row, from columns next to one another."""
    from .transforms import free_name

    names = [n for n in dict.fromkeys(as_list(slots.get("vars" if goal == "relate" else "outcome")) + as_list(slots.get("predictors"))) if variables.get(n, {}).get("type") == "number"]
    if not 2 <= len(names) <= 12 or not int(meta.get("rows") or 0) >= 10 or meta.get("filter"):
        return None
    number = [v["name"] for v in meta["variables"] if v["type"] == "number"]
    at = {n: number.index(n) for n in names}
    label = lambda n: variables[n].get("label") or n
    told = names if goal == "relate" else as_list(slots.get("outcome"))         # two predictors that say the same are told of by the model
    for whole in names:
        for side in (number[max(0, at[whole] - MOST_ADDED):at[whole]], number[at[whole] + 1:at[whole] + 1 + MOST_ADDED]):
            if len(side) < 2 or not (picked := [n for n in names if n in side and (whole in told or n in told)]):
                continue
            d = files.read_frame(meta, [whole, *side]).head(20_000).astype("float64")
            if not (found := _made_up_of(d[whole].to_numpy(), d[side].to_numpy())):
                continue
            of, average = side[found[0]:found[1]], found[2]
            if not (part := next((n for n in picked if n in of), None)):
                continue
            said = f"{label(whole)} is {in_a_line([label(n) for n in of], 4)} {'averaged' if average else 'added up'}, so {label(part)} is a part of it, and the two would go together whatever is behind them."
            if len(of) == 2:                                # all that is left of it is there already
                other = next(n for n in of if n != part)
                return {"kind": "a_part_of_it", "variable": whole, "text": f"{said} {label(other)} is what is left of it.", **({} if other in names else {"becomes": other, "fix_label": f"Use {label(other)} in its place"})}
            into, k = free_name(f"{whole[:28]}_without_{part[:24]}", list(variables)), len(of)
            return {"kind": "a_part_of_it", "variable": whole, "becomes": into, "text": f"{said} Taken out of it, what is left can be set beside {label(part)}.",
                    "fix": {"op": "compute", "target": into, "expr": f"({k} * {whole} - {part}) / {k - 1}" if average else f"{whole} - {part}", "label": f"{label(whole)} without {label(part)}"[:200]},
                    "fix_label": f"Take {label(part)} out of it"}
    return None


def both_climb(files, meta: dict, variables: dict, slots: dict) -> dict | None:
    """Two things that each rise or fall over the years go together whatever
    they are, as the sales of margarine and the number of divorces do. With
    the year held steady, what is left is whether they go together beyond
    that."""
    from .transforms import free_name

    pair, rows = list(dict.fromkeys(as_list(slots.get("vars")))), int(meta.get("rows") or 0)
    if len(pair) != 2 or as_list(slots.get("allow")) or not 8 <= rows <= 5000 or meta.get("filter") or any(variables.get(n, {}).get("type") != "number" or variables[n].get("measure") == "nominal" for n in pair):
        return None
    when = [v for v in variables.values() if v["name"] not in pair and (v.get("stats") or {}).get("distinct") == rows and (v["type"] == "date" or v["type"] == "number" and v["stats"].get("min", 0) >= 1000 and v["stats"].get("max", 0) < 2200 and A_YEAR.fullmatch(f"{v.get('label') or v['name']}".strip()))]
    if len(when) != 1:
        return None
    t, frame = when[0], files.read_frame(meta, [when[0]["name"], *pair]).dropna()
    if len(frame) < 8:
        return None
    ranks = frame.rank()
    a, b = (float(ranks[t["name"]].corr(ranks[n])) for n in pair)
    if not (min(abs(a), abs(b)) >= 0.7 and abs(float(ranks[pair[0]].corr(ranks[pair[1]]))) >= 0.5):
        return None
    label, over = (lambda n: variables[n].get("label") or n), t.get("label") or t["name"]
    said = f"{label(pair[0])} and {label(pair[1])} both {'rise' if a > 0 else 'fall'}" if (a > 0) == (b > 0) else f"{label(pair[0])} {'rises' if a > 0 else 'falls'} and {label(pair[1])} {'rises' if b > 0 else 'falls'}"
    out = {"kind": "both_climb", "variable": t["name"], "text": f"{said} over {over}. Two things that each change steadily over time go together even where neither has anything to do with the other. Hold {over} steady, and what is left is whether they go together beyond that."}
    if t["type"] == "number":
        return {**out, "fills": {"vars": pair, "allow": [t["name"]]}, "fix_label": f"Hold {over} steady"}
    into, last = free_name(f"Days_since_{t['name'][:45]}", list(variables)), (t.get("stats") or {}).get("max", "")[:10]
    return {**out, "fills": {"vars": pair, "allow": [into]}, "fix": {"op": "time_between", "start": t["name"], "unit": "days", "until": last, "into": into}, "fix_label": f"Hold {over} steady"}


def comes_in_clusters(variables: dict, slots: dict) -> dict | None:
    """Sixty schools among the predictors: too many for a coefficient each,
    and what is wanted is that pupils of one school are alike."""
    given = list(dict.fromkeys(as_list(slots.get("predictors"))))
    many = [n for n in given if n in variables and variables[n].get("measure") == "nominal" and 50 < (s := variables[n].get("stats") or {}).get("distinct", 0) <= s.get("valid", 0) / 2]
    if len(many) != 1 or len(given) < 2 or as_list(slots.get("cluster")):
        return None
    name, called = many[0], variables[many[0]].get("label") or many[0]
    return {"kind": "comes_in_clusters", "variable": name, "text": f"{called} has {variables[name]['stats']['distinct']:,} groups with several cases in each, too many to give every one a figure of its own. Cases of the same {called} are likely to be alike, and a model that allows for that says how far the groups differ, and what the rest predict within them.",
            "fills": {"predictors": [n for n in given if n != name], "cluster": [name]}, "fix_label": f"Allow for {called}"}


A_YEAR = re.compile(r"(calendar |financial |school )?(year|yr)s?( no| number)?", re.I)


def goes_up_in_multiples(files, meta: dict, variables: dict, slots: dict) -> dict | None:
    """Doses of 0.1, 0.3, 1, 3, 10 and 30: each is so many times the one
    before, so a straight line through them follows the highest alone. On a
    log scale they are the same step apart."""
    import numpy as np

    from .transforms import free_name

    for n in dict.fromkeys(n for r in ("vars", "predictors") for n in as_list(slots.get(r))):
        v = variables.get(n)
        if not v or v["type"] != "number" or not _AN_AMOUNT_GIVEN.search(f"{v['name']} {v.get('label') or ''}".replace("_", " ")) or not 4 <= (v.get("stats") or {}).get("distinct", 0) <= 15:
            continue
        given = np.sort(files.read_frame(meta, [n])[n].dropna().unique())
        steps = np.diff(np.log10(given)) if given[0] > 0 else np.array([0.0])
        if steps.min() < 0.17 or steps.max() > 2 * steps.min() or steps.sum() < 1.5 or np.diff(given).max() < 3 * np.diff(given).min():
            continue
        label, into = v.get("label") or n, free_name(f"log_{n[:55]}", list(variables))
        return {"kind": "in_multiples", "variable": n, "becomes": into,
                "text": f"{label} goes up in multiples, from {given[0]:g} and {given[1]:g} to {given[-1]:g}, so most are bunched at the low end and the highest decides any straight line. As a logarithm, each step counts the same.",
                "fix": {"op": "compute", "target": into, "expr": f"log10({n})", "label": f"{label}, log to base 10"}, "fix_label": f"Use the logarithm of {label}"}
    return None


def what_lies_between(files, meta: dict, variables: dict, slots: dict) -> dict | None:
    """The mileage each journey began and ended at: what was driven is the
    one less the other, and neither means anything by itself."""
    from .meters import named_between, two_ends
    from .transforms import free_name

    asked = {n for r in ("vars", "outcome", "measures", "series") for n in as_list(slots.get(r))}
    for first, last, what in two_ends(list(variables.values())):
        if not asked & {first["name"], last["name"]}:
            continue
        label, a, b = named_between(what), *(v.get("label") or v["name"] for v in (first, last))
        if any((v.get("label") or "") == label for v in variables.values()):
            return None
        d = files.read_frame(meta, [first["name"], last["name"]]).dropna()
        went = d[last["name"]] - d[first["name"]]
        if len(d) < 3 or (went >= 0).mean() < 0.9 or float(went.median()) > 0.5 * abs(float(d[first["name"]].median())):
            continue
        into, back = free_name(re.sub(r"\W+", "_", label).strip("_"), list(variables)), int((went < 0).sum())
        rows = d.index[went > 0]
        at = rows[0] if len(rows) else d.index[0]
        role = next(r for r in ("vars", "outcome", "measures", "series") if {first["name"], last["name"]} & set(as_list(slots.get(r))))
        kept = [n for n in as_list(slots.get(role)) if n not in (first["name"], last["name"])]
        return {"kind": "between_two", "variable": last["name"], "becomes": into, "fills": {role: [into, *kept]},
                "text": f"{a} and {b} are readings at the two ends, so neither says much by itself. What lies between them does: from {_plain(d[first['name']][at])} to {_plain(d[last['name']][at])} is {_plain(went[at])}."
                        + (f" {back:,} case{' ends' if back == 1 else 's end'} below where {'it' if back == 1 else 'they'} began, and will have none." if back else ""),
                "fix": {"op": "compute", "target": into, "expr": f"{last['name']} - {first['name']}", **({"if": f"{last['name']} >= {first['name']}"} if back else {}), "label": label},
                "fix_label": f"Work out {'the distance' if label.startswith('Dist') else 'what was used'}"}
    return None


def only_climbs(files, meta: dict, variables: dict, slots: dict) -> dict | None:
    """A meter reading, or a total to date: it only ever goes up, so its sum
    and its average say nothing and any model of it finds a trend. What was
    used is from one to the next, of the same meter where there are several.
    None unless a date goes along with it, one row for each, as a list sorted
    by mileage climbs too."""
    from .meters import A_METER, A_TOTAL, climbs, is_a_reading, named_since, said_of, since_last, was_used
    from .transforms import free_name

    told = [v for v in variables.values() if v["type"] == "date"]
    asked = [variables[n] for r in ("series", "vars", "outcome") for n in as_list(slots.get(r)) if n in variables and variables[n]["type"] == "number"]
    readings = any(re.search(r"\breading|\bread (on|at)?\b", f"{v.get('label') or v['name']}".replace("_", " "), re.I) for v in told)
    asked = [v for v in asked if v.get("measure") == "scale" and not was_used(v) and (readings or A_METER.search(said_of(v)) or A_TOTAL.search(said_of(v)))]
    if not asked or not told or int(meta.get("rows") or 0) > 100_000:
        return None
    rows = int(meta.get("rows") or 0)
    each = [v for v in variables.values() if v["type"] in ("text", "number") and v.get("measure") != "scale" and 2 <= (v.get("stats") or {}).get("distinct", 0) <= rows / 4]
    each.sort(key=lambda v: (v["name"] not in as_list(slots.get("by")) + as_list(slots.get("groups")), -(v.get("stats") or {}).get("distinct", 0)))       # the one asked about, and then the finest
    frame = files.read_frame(meta, list(dict.fromkeys([told[0]["name"], *(v["name"] for v in asked), *(v["name"] for v in each[:6])])))
    when = frame[told[0]["name"]]
    if len(frame) < 8 or when.isna().any():
        return None
    for v in asked:
        x, surely, least = frame[v["name"]], is_a_reading(v), 4 if readings or A_METER.search(said_of(v)) else 10
        of = next((w for w in (None, *each[:6]) if climbs(x, when, frame[w["name"]] if w else None, surely, least)), 0)
        if of == 0:
            continue
        went, _ = since_last(x, when, frame[of["name"]] if of else None)
        into, label = free_name(f"{v['name'][:50]}_since_last", list(variables)), v.get("label") or v["name"]
        at = went.first_valid_index()
        called = named_since(label)
        before, now, name = x[at] - went[at], x[at], of and str((of.get("values") or {}).get(code_key(frame[of["name"]][at]), frame[of["name"]][at]))
        each_of = f" for each {of.get('label') or of['name']}" if of else ""
        return {"kind": "only_climbs", "variable": v["name"], "becomes": into,
                **({"fills": {"time": [told[0]["name"]]}} if as_list(slots.get("series")) and not as_list(slots.get("time")) else {}),
                "text": f"{label} only ever goes up{each_of}, as {'a meter' if least == 4 and not re.search('cumulative|total|to date|so far', said_of(v), re.I) else 'a running total'} does, so its total and its average say little and it always looks like a trend. "
                        f"How far it went from each reading to the next is what changes: from {_plain(before)} to {_plain(now)}{f' for “{name}”' if of else ''} is {_plain(now - before)}.",
                "fix": {"op": "since_last", "var": v["name"], "time": told[0]["name"], **({"by": of["name"]} if of else {}), "into": into},
                "fix_label": "Work out what was used" if " used " in f" {called.lower()}" else "Work out what was driven" if called.startswith("Driven") else f"Use the change in {label}"}
    return None


def _date_in_parts(files, meta: dict) -> dict | None:
    from .transforms import free_name

    try:
        df = files.read_frame(meta)
        both = dated.moment(meta["variables"], lambda n: df[n])
        parts = None if both else dated.parts(meta["variables"], lambda n: df[n])
    except Exception:       # noqa: BLE001 — a caution must never stop the guide
        return None
    variables = {v["name"]: v for v in meta["variables"]}
    if both:
        day, time = (variables[n].get("label") or n for n in both.values())
        return {"kind": "date_in_parts", "variable": both["date"], "fills": {"time": free_name("When", variables)}, "fix": {"op": "one_date", **both}, "fix_label": "Put them together",
                "text": f"{day} says the day and {time} the time of day. Together they put each case in its place, where {day} alone leaves several in one."}
    if not parts:
        return None
    said = [variables[n].get("label") or n for n in parts.values()]
    if "quarter" in parts:
        return {"kind": "date_in_parts", "variable": parts["year"], "fills": {"time": free_name(dated.label(parts), variables)}, "fix": {"op": "one_date", **parts}, "fix_label": "Put them together",
                "text": f"{said[0]} says the year and {said[1]} the quarter of it. Together, as in {dated.in_quarters(df[parts['year']], df[parts['quarter']]).dropna().iloc[0]}, they give the series its order, where either alone has several in one."}
    return {"kind": "date_in_parts", "variable": parts["year"], "fills": {"time": free_name(dated.label(parts), variables)}, "fix": {"op": "one_date", **parts}, "fix_label": "Make one date of them",
            "text": f"{' and '.join([', '.join(said[:-1]), said[-1]])} each hold a part of the date. As one date they give the series its order, and date its forecasts."}


def time_order(files, meta: dict, slots: dict) -> dict | None:
    """The one variable that says when each case was, where a series has been
    chosen and nothing gives its order: a date, months in words, or a
    numbered period. None where there is no such variable, or more than one."""
    if not as_list(slots.get("series")) or as_list(slots.get("time")):
        return None
    from .ratings import MOST_IN_TURN, in_order

    rows, found = int(meta.get("rows_in_file") or meta.get("rows") or 0), []
    for v in meta["variables"]:
        held = v.get("stats") or {}
        if v["name"] in as_list(slots["series"]) or (held.get("valid") or 0) < rows or (held.get("distinct") or 0) < FEW_PERIODS:
            continue
        if v["type"] == "date":
            found.append(v)
        elif v["type"] == "text" and held["distinct"] <= MOST_IN_TURN:
            try:
                said = files.read_frame(meta, [v["name"]])[v["name"]].dropna().unique().tolist()
            except Exception:       # noqa: BLE001 — a caution must never stop the guide
                continue
            # January to December of several years, with the year in a column of its own, is no order by itself
            if all(isinstance(w, str) and _PERIOD.search(w) for w in said) and (held["distinct"] == rows or all(_WHICH_YEAR.search(w) for w in said)) and in_order(tuple(said)) is not None:
                found.append(v)
        elif v["type"] == "number" and held["distinct"] == rows and _COUNTED.match(v["name"]):
            found.append(v)
    if len(found) > 1 and all(v["type"] == "date" for v in found) and len(sole := [v for v in found if v["type"] == "date" and v["stats"]["distinct"] == rows]) == 1:          # the moment of each reading, and not only its day
        found = sole
    if (not found or len(found) == 1 and found[0]["type"] == "date" and found[0]["stats"]["distinct"] < rows) and (made := _date_in_parts(files, meta)):
        return made
    if len(found) != 1:
        return None
    name, label = found[0]["name"], found[0].get("label") or found[0]["name"]
    return {"kind": "time_order", "variable": name, "fills": {"time": name}, "fix_label": f"Use {label} for the time order",
            "text": f"Nothing gives the time order yet, so the cases are read as periods in the order they are in the file. {label} looks as if it says when each one was, and it would date the forecasts too."}


FEW_PARTS = 6               # Male and Female, or the age groups: with none of them asked for, the rows wanted are those for everybody


def for_everybody(files, meta: dict, goal: str, names: list[str], grouped: list[str]) -> dict | None:
    """A published table has a row for Persons beside those for Male and
    Female, and one for England beside those for its counties. Where cases
    are compared by sex the first is left out; where they are not, the rows
    for Male and Female are, as everybody is in the others already."""
    from . import published

    try:
        found = {} if meta.get("filter") else published.everybody_too(lambda some: files.read_frame(meta, some), meta["variables"])
    except Exception:       # noqa: BLE001 — a caution must never stop the guide
        return None
    if not found:
        return None
    info = {v["name"]: v for v in meta["variables"]}
    few = lambda n: (info[n].get("stats") or {}).get("distinct", 0) - len(found[n]) <= FEW_PARTS
    countries = {n for n in found if published.of_countries(found[n])}                  # the World is one line of a series, and of nothing else
    kept = {n: {published.widest(found[n])[0]} for n in found if n not in names and (goal == "series" or few(n) and n not in countries)}
    kept = {n: said for n, said in kept.items() if n not in countries or re.search(r"world$|^WLD$", min(said), re.I)}
    out = {n: said for n, said in found.items() if n not in kept}
    label = lambda n: info[n].get("label") or n
    first = lambda n: published.widest(found[n])[0]
    said = " ".join(f"In {label(n)}, “{first(n)}” {f'and {len(whole) - 1} more are groups' if len(whole) > 1 else 'is a group'} of the other countries, "
                    + ("so every country is in here more than once." if n in kept else "and no more countries to compare." if n in grouped else "so an average of these rows has the same countries in it more than once.") if n in countries else
                    f"In {label(n)}, the rows for “{min(whole)}” are for all of the others together, "
                    + ("so everybody is in here twice." if n in kept else f"so “{min(whole)}” is not one more group to compare." if n in grouped else "and say no more than the rest do.") for n, whole in found.items())
    expr = " and ".join(x for x in (published.only(kept, True) if kept else "", published.only(out, False) if out else "") if x)
    return {"kind": "for_everybody", "variable": next(iter(found)), "text": f"{said} The rows left out stay in the file, and Select cases brings them back.",
            "fix": {"op": "select", "expr": expr}, "fix_label": f"Keep only “{min(next(iter(kept.values())))}”" if len(kept) == 1 and not out else "Leave out the groups of countries" if set(out) <= countries and not kept and len(next(iter(out.values()))) > 1 else f"Leave out “{min(next(iter(out.values())))}”" if len(out) == 1 and not kept else "Keep only the rows wanted here"}


def a_column_for_each_group(files, meta: dict, variables: dict[str, dict]) -> dict | None:
    """Control in one column and Treated in the next, with nobody in both."""
    from . import side_by_side

    try:
        found = side_by_side.finding(lambda names: files.read_frame(meta, names), int(meta.get("rows") or 0), list(variables.values()))
    except Exception:       # noqa: BLE001 — a caution must never stop the guide
        return None
    return {"kind": "groups_in_columns", "variable": next(iter(found["sizes"])), "goal": "groups", "fills": {"outcome": ["Reading"], "groups": ["Group"]}, "text": f"{side_by_side.said(found)} {side_by_side.WHAT_FOR}",
            "fix": {"op": "restructure", "to": "groups", "vars": list(found["sizes"])}, "fix_label": "Put the groups one under the other"} if found else None


def a_row_for_each_pair(files, meta: dict, variables: dict[str, dict]) -> dict | None:
    """The correlations of a paper, a plate reader's page or a row for each thing measured, opened as if each row were a person."""
    from . import facts, pairs, plates

    try:
        if plate := plates.finding(lambda names: files.read_frame(meta, names), int(meta.get("rows") or 0), list(variables.values())):
            return {"kind": "on_a_plate", "variable": plate["of"], "goal": "describe", "fills": {"vars": ["Reading"]}, "text": f"{plates.said(plate)} {plates.WHAT_FOR}",
                    "fix": {"op": "restructure", "to": "wells", "id": [plate["of"]]}, "fix_label": "Make a row for each well"}
        if each := facts.finding(lambda names: files.read_frame(meta, names), int(meta.get("rows") or 0), list(variables.values())):
            return {"kind": "a_row_each", "variable": each["found"], "goal": "describe", "fills": {"vars": [facts.names_for(each["who"], each["such"])[each["such"][0]]]},
                    "text": facts.said(each, {n: v.get("label") or n for n, v in variables.items()}), "fix": {"op": "restructure", "to": "things"}, "fix_label": "Make a variable for each"}
        found = pairs.finding(lambda names: files.read_frame(meta, names), int(meta.get("rows") or 0), list(variables.values()))
    except Exception:       # noqa: BLE001 — a caution must never stop the guide
        return None
    return {"kind": "in_pairs", "variable": found["of"], "goal": "describe", "fills": {"vars": [found["what"]]}, "text": f"{pairs.said(found)} {pairs.WHAT_FOR}",
            "fix": {"op": "restructure", "to": "pairs", "id": [found["of"]]}, "fix_label": "Make a row for each pair"} if found else None


def two_currencies(files, meta: dict, variables: dict[str, dict], names: list[str]) -> dict | None:
    """An amount in pounds for some and in euros for others, which the data
    check gave a second variable to say so: an average of both is in neither."""
    for n in names:
        beside = f"{n[:55]}_currency"
        if variables[n]["type"] != "number" or beside not in variables or beside in names or meta.get("filter"):
            continue
        try:
            many = files.read_frame(meta, [beside])[beside].value_counts()
        except Exception:       # noqa: BLE001 — a caution must never stop the guide
            return None
        if len(many) < 2:
            continue
        label = variables[n].get("label") or n
        said = [f"{sign} for {int(k):,}" for sign, k in many.items()]
        return {"kind": "two_currencies", "variable": n,
                "text": f"{label} is in {', '.join(said[:-1])} and {said[-1]}. Nothing has been exchanged, so an average of them all is in no currency. The cases left out stay in the file, and Select cases brings them back.",
                "fix": {"op": "select", "expr": f'{beside} = "{many.index[0]}"'}, "fix_label": f"Keep only those in {many.index[0]}"}
    return None


def counted_up(files, meta: dict, about: list[str] = []) -> dict | None:            # noqa: B006 — never changed
    """Rows that each stand for many cases, with the change that lays them
    out so that a test counts the cases and not the rows. Not where the
    counts are what it is about: votes are added up, and never weighted by themselves."""
    if meta.get("weight") or not 0 < int(meta.get("rows") or 0) <= counted.MOST_ROWS:
        return None
    from . import quality

    try:
        found = counted.finding(quality.Columns.of(files.read_frame(meta)), meta["variables"], meta)
    except Exception:       # noqa: BLE001 — a caution must never stop the guide
        return None
    if not found or found["fix"] and found["fix"]["args"].get("var") in about or about and set(about) <= set(found["names"]):
        return None
    out = {"kind": "counted_up", "text": found["detail"]}
    if found["fix"]:
        out |= {"fix": {"op": found["fix"]["op"], **found["fix"]["args"]}, "fix_label": found["fix"]["label"]}
    return out


def over_time(files, meta: dict, goal: str, names: list[str]) -> dict | None:
    """A column for each year, where a trend was asked for or several of them
    were chosen as if each were a measure of its own."""
    from . import published, quality, spans

    try:
        found = published.periods(meta["variables"]) or (published.counted(meta["variables"]) if goal == "series" else None)
        apart = None if found else spans.held(meta["variables"])
        held = found[1] if found else [n for at in apart["of"].values() for n in at.values()] if apart else []
        if not held or len(set(names) & set(held)) < (1 if goal == "series" else 3):
            return None
        columns = quality.Columns.of(files.read_frame(meta))
        found = published.finding(columns, meta["variables"], found) if found else spans.finding(columns, meta["variables"])
    except Exception:       # noqa: BLE001 — a caution must never stop the guide
        return None
    return found and {"kind": "over_time", "text": found["detail"], "fix": {"op": found["fix"]["op"], **found["fix"]["args"]}, "fix_label": found["fix"]["label"]}


def row_for_each_time(files, meta: dict, goal: str, variables: dict[str, dict], slots: dict) -> dict | None:
    """The same people in several rows, where the test wants them in one (repeats.py)."""
    from . import repeats

    try:
        return repeats.caution(files, meta, goal, variables, {r: [n for n in as_list(given) if n in variables] for r, given in slots.items()})
    except Exception:       # noqa: BLE001 — a caution must never stop the guide
        return None


_BEGAN = re.compile(r"(^|[^a-z])(created?|applied|application|arriv(ed|al)|open(ed)?|start(ed)?|beg[au]n|begins?|reported|received|raised|booked|ordered|admi(tted|ssion)|joined|hired|diagnos(ed|is)|submitted|logged|registered|sent|issued|referr(ed|al)|enrol(led|ment)?|entry|baseline|randomi[sz]ed|moved in|first day|from)($|[^a-z])", re.I)
_ENDED = re.compile(r"(^|[^a-z])(closed?|decided|decision|granted|depart(ed|ure)|withdrawn|end(ed)?|finish(ed)?|completed?|left|leaving|died|death|returned|resolved|delivered|dispatched|discharged?|paid|answered|fixed|cancelled|moved out|last day|to)($|[^a-z])", re.I)
_PLANNED = re.compile(r"(^|[^a-z])(due|deadline|target|planned|expected|estimated|scheduled|updated|modified|birth|dob|born)($|[^a-z])", re.I)


def began_and_ended(variables: list[dict]) -> list[str]:
    """The names of the day each began and the day it ended, in that order, where these two dates and nothing else say so."""
    said = {v["name"]: re.sub(r"([a-z])([A-Z])", r"\1 \2", str(v.get("label") or v["name"]).replace("_", " ")) for v in variables}
    if len(said) != 2 or any(v["type"] != "date" or _PLANNED.search(said[v["name"]]) for v in variables):
        return []
    first, last = ([n for n, s in said.items() if way.search(s)] for way in (_BEGAN, _ENDED))
    first, last = [n for n in first if n not in last] or first, [n for n in last if n not in first] or last
    return [first[0], last[0]] if len(first) == len(last) == 1 and first != last else []


def two_dates(files, meta: dict, variables: dict[str, dict], slots: dict) -> list[dict]:
    """A date given as a time, or as whether something happened, where what
    is needed is how long it took: with the change that works it out from the
    two dates there are, and puts what it makes in both places."""
    import pandas as pd

    time, event = (next(iter(as_list(slots.get(r))), None) for r in ("time", "event"))
    given = [n for n in (time, event) if n in variables and variables[n]["type"] == "date"]
    if not given:
        return []
    said = lambda n: variables[n].get("label") or n
    others = [n for n, v in variables.items() if v["type"] == "date" and n not in given]
    if event in given and time in variables and time not in given:         # the length of time is there already
        return [{"kind": "dates_to_time", "variable": event, "text": f"{said(event)} is a date, and this place wants whether it happened, such as yes and no."}]
    try:
        frame = files.read_frame(meta, given + others)
        near = lambda n: float(((frame[n] - frame[given[0]]).dt.total_seconds() / 86400).abs().median())
        begins = _BEGAN.search(said(given[0]).replace("_", " "))

        def likely(n):                          # when it was opened before when it was due, and the nearest where the names do not say
            name = said(n).replace("_", " ")
            return bool(_PLANNED.search(name)), not (_ENDED if begins else _BEGAN).search(name), near(n)
        pair = given if len(given) == 2 else [given[0], min((n for n in others if frame[[given[0], n]].notna().all(axis=1).any()), key=likely)]
        gap = (frame[pair[1]] - frame[pair[0]]).dropna()
        late = [p for p in (pair, pair[::-1]) if dated.against_a_target(said(p[0]), said(p[1])) and not _BEGAN.search(said(p[1]).replace("_", " "))] if len(given) == 2 or _PLANNED.search(said(given[0]).replace("_", " ")) else []
        first, last = late[0] if late else pair if (gap >= pd.Timedelta(0)).mean() >= 0.5 else pair[::-1]
    except Exception:       # noqa: BLE001 — a caution must never stop the guide
        return [{"kind": "dates_to_time", "variable": given[0], "text": f"{said(given[0])} is a date, and this needs a length of time, such as the days from one date to another. This file has no second date to work it out from."}]
    if not len(gap):
        return []
    taken = {n.lower() for n in variables}
    free = lambda stem: next(x for x in (stem, *(f"{stem}{i}" for i in range(2, 10_000))) if x.lower() not in taken)
    into, over = free((f"days_after_{first}" if late else f"days_to_{last}")[:60]), free(f"{last[:50]}_yet")
    fills = {"time": into} | ({} if event in variables and event not in given else {"event": over})
    open_ = int((frame[first].notna() & frame[last].isna()).sum())
    return [{"kind": "dates_to_time", "variable": given[0], "fills": fills,
             "text": f"{said(given[0])} is a date, and this needs how long it took. Tally can work out the days from {said(first)} to {said(last)}"
                     + (f". {open_:,} case{' has' if open_ == 1 else 's have'} no {said(last)} yet, and {'counts' if open_ == 1 else 'count'} as not over." if open_ else ", which every case has." if not frame[last].isna().any() else "."),
             "fix": {"op": "time_between", "start": first, "end": last, "into": into, "into_event": over}, "fix_label": _from_to("days", said(first), said(last))}]


def _best_told_in(files, meta: dict, variables: dict[str, dict], fix: dict) -> tuple[str, str, str, str, int]:
    """From two_dates: the first date and the last, what to call the time
    between, whether it is told in minutes, hours or days, and for how many
    cases the last has yet to come."""
    from . import quality

    first, last, into = (fix[k] for k in ("start", "end", "into"))
    frame = files.read_frame(meta, [first, last])
    named, unit = quality._told_in(frame[first], frame[last], into)
    into = named if named not in variables else into
    return first, last, into, unit, int((frame[first].notna() & frame[last].isna()).sum())


def a_figure_for_each_month(files, meta: dict, v: dict) -> dict | None:
    """2023-01 to 2026-12 down the side of a table, held as words: each is a
    month and no case number, and a line through them is what is wanted."""
    if v["type"] != "text" or not ratings_months(files.read_frame(meta, [v["name"]])[v["name"]].dropna().unique()):
        return None
    said = v.get("label") or v["name"]
    return {"kind": "dates_as_text", "variable": v["name"], "text": f"{said} holds months, stored as words, with a row for each. Read as dates, the first day of each, they make a line over time, and one year can be set beside another.",
            "fix": {"op": "as_dates", "vars": [v["name"]]}, "fix_label": f"Read {said} as dates"}


def months_in_words(files, meta: dict, goal: str, variables: dict[str, dict], slots: dict) -> dict | None:
    """May 2022 to September 2024, held as words, as what is measured: a
    share for each month answers nothing, and how long it was may."""
    where = {"repeated": "measures", "groups": "outcome", "relate": "vars"}[goal]
    names = [n for n in dict.fromkeys(as_list(slots.get(where))) if n in variables and variables[n]["type"] == "text" and ((variables[n].get("stats") or {}).get("distinct") or 0) > (2 if goal == "repeated" else 12)]
    if not names or goal == "repeated" and len(names) < len(dict.fromkeys(as_list(slots.get(where)))):
        return None
    try:
        frame = files.read_frame(meta, names)
        names = [n for n in names if ratings_months(frame[n].dropna().unique())]
    except Exception:       # noqa: BLE001 — a caution must never stop the guide
        return None
    if not names:
        return None
    said = in_a_line([variables[n].get("label") or n for n in names])
    return {"kind": "dates_as_text", "variable": names[0],
            "text": f"{said} {'hold' if len(names) > 1 else 'holds'} months, stored as words, so each month is a group of its own. Read as dates, the first day of each, {'the time from one to the other can be worked out' if len(names) > 1 else 'the time to or from another date can be worked out'}.",
            "fix": {"op": "as_dates", "vars": names}, "fix_label": f"Read {said} as dates"}


_TIME_ALLOWED = re.compile(r"^\W*(?:(?:response|resolution|fix|repair|service|target|max(?:imum)?|agreed) )*(?:sla|target|time allowed|allowed|time limit|standard|turnaround)(?: (?:time|target|limit))?[ (]+(?:in )?(minutes|mins|hours|hrs|days|weeks)\)?\W*$", re.I)


def _within_the_time_allowed(files, meta: dict, variables: dict[str, dict], came: str) -> dict | None:
    """Whether a ticket was closed in the hours its agreement gives it, where
    the file has how long each had and not the hour each was due."""
    from .transforms import free_name

    said = lambda n: str(variables[n].get("label") or n).replace("_", " ")
    had = [(n, m[1].lower()) for n, v in variables.items() if v["type"] == "number" and not v.get("values") and (m := _TIME_ALLOWED.match(said(n)))]
    began = [n for n, v in variables.items() if v["type"] == "date" and n != came and _BEGAN.search(said(n))]
    if len(had) != 1 or len(began) != 1 or _BEGAN.search(said(came)):
        return None
    (n, unit), first = had[0], began[0]
    unit = {"mins": "minutes", "hrs": "hours"}.get(unit, unit)
    d = files.read_frame(meta, [first, came, n]).dropna()
    if len(d) < 5 or unit in ("minutes", "hours") and (d[came] == d[came].dt.normalize()).all():
        return None
    took = (d[came] - d[first]).dt.total_seconds() / {"minutes": 60, "hours": 3_600, "days": 86_400, "weeks": 604_800}[unit]
    if not 0 < (took > d[n]).mean() < 1:
        return None
    into = free_name(f"{came[:50]}_on_time", list(variables))
    return {"becomes": into, "fix": {"op": "on_time", "due": first, "came": came, "within": n, "unit": unit, "on": dt.datetime.now().isoformat(timespec="minutes"), "into": into}, "fix_label": f"Within {re.sub(r' [(][^()]*[)]$', '', variables[n].get('label') or n)}, yes or no"}


def came_by_its_day(files, meta: dict, variables: dict[str, dict], came: str) -> dict | None:
    """Of the day a repair was done, beside the day it was to be done by:
    whether it was on time, as a change and the variable that makes."""
    from .transforms import free_name

    said = lambda n: variables[n].get("label") or n
    due = [n for n, v in variables.items() if v["type"] == "date" and n != came and dated.against_a_target(said(n), said(came))]
    if not due and variables[came]["type"] == "date":
        return _within_the_time_allowed(files, meta, variables, came)
    if len(due) != 1 or variables[came]["type"] != "date" or _BEGAN.search(said(came).replace("_", " ")):
        return None
    try:
        d = files.read_frame(meta, [due[0], came]).dropna()
    except Exception:       # noqa: BLE001 — a caution must never stop the guide
        return None
    late = (d[came].dt.normalize() > d[due[0]].dt.normalize()).mean() if len(d) >= 5 else 0
    if not 0 < late < 1:
        return None
    into = free_name(f"{came[:50]}_on_time", list(variables))
    return {"becomes": into, "fix": {"op": "on_time", "due": due[0], "came": came, "on": dt.date.today().isoformat(), "into": into}, "fix_label": "On time, yes or no"}


def one_date_then_another(files, meta: dict, variables: dict[str, dict], slots: dict) -> dict | None:
    """Two dates as the two occasions, such as the day a case came in and the
    day it was decided: how long the one was after the other."""
    pair, groups = (list(dict.fromkeys(as_list(slots.get(r)))) for r in ("measures", "groups"))
    if len(pair) != 2 or any(variables.get(n, {}).get("type") != "date" for n in pair):
        return None
    one = two_dates(files, meta, variables, {"time": pair[0], "event": pair[1]})
    if not one or "fix" not in one[0]:
        return None
    first, last, into, unit, open_ = _best_told_in(files, meta, variables, one[0]["fix"])
    said = lambda n: variables[n].get("label") or n
    late = dated.against_a_target(said(first), said(last))
    by_then = came_by_its_day(files, meta, variables, last) if late else None
    return {"kind": "dates_to_time", "variable": pair[0], **({"ways": [{**by_then, "fills": {"outcome": [by_then["becomes"]], "groups": groups} if groups else {"vars": [by_then["becomes"]]}}]} if by_then else {}), "goal": "groups" if groups else "describe", "fills": {"outcome": [into], "groups": groups} if groups else {"vars": [into]},
            "text": f"{said(first)} and {said(last)} are dates, and an average of dates says little. Tally can work out {f'how many {unit} after {said(first)} each came, below 0 for early' if late else f'the {unit} from the one to the other for each case'}."
                    + (f" {open_:,} case{' has' if open_ == 1 else 's have'} no {said(last)} yet and {'is' if open_ == 1 else 'are'} left out." if open_ else ""),
            "fix": {"op": "time_between", "start": first, "end": last, "unit": unit, "open": "leave", "into": into}, "fix_label": _from_to(unit, said(first), said(last))}


def how_long(files, meta: dict, variables: dict[str, dict], slots: dict) -> list[dict]:
    """A date as what is compared or predicted, such as the day each case was
    closed: how long it took is, where another date says when it began."""
    given = [n for n in as_list(slots.get("outcome")) if n in variables and variables[n]["type"] == "date"]
    if not given:
        return []
    if ages := born(variables, variables[given[0]]):
        return [ages]
    if not (one := two_dates(files, meta, variables, {"time": given[0]})) or "fix" not in one[0]:
        said = variables[given[0]].get("label") or given[0]
        return [{"kind": "dates_to_time", "variable": given[0], "text": f"{said} is a date, and an average of dates says little. Compare something counted or measured, or choose {said} as the groups to compare by month or year."}]
    first, last, into, unit, open_ = _best_told_in(files, meta, variables, one[0]["fix"])
    said = lambda n: variables[n].get("label") or n
    by_then = came_by_its_day(files, meta, variables, given[0])
    ways = {"ways": [{**by_then, "fills": {"outcome": [by_then["becomes"] if n == given[0] else n for n in as_list(slots["outcome"])]}}]} if by_then else {}
    return [{"kind": "dates_to_time", "variable": given[0], **ways, "fills": {"outcome": [into if n == given[0] else n for n in as_list(slots["outcome"])]},
             "text": f"{said(given[0])} is a date, and an average of dates says little. Tally can work out the {unit} from {said(first)} to {said(last)}, and use that."
                     + (f" {open_:,} case{' has' if open_ == 1 else 's have'} no {said(last)} yet and {'is' if open_ == 1 else 'are'} left out. “Time until something happens” can allow for {'it' if open_ == 1 else 'them'}." if open_ else ""),
             "fix": {"op": "time_between", "start": first, "end": last, "unit": unit, "open": "leave", "into": into}, "fix_label": _from_to(unit, said(first), said(last))}]


DATED = ("vars", "groups", "by", "predictors", "cluster")          # places where a date is wanted by its month or its year, and not as so many days


def as_list(given) -> list[str]:
    return [given] if isinstance(given, str) else [n for n in given or [] if isinstance(n, str)]


def year_beside_year(variables: dict[str, dict], given: list[str], said: dict) -> dict | None:
    """Sales over two years or more are asked about as this January beside
    last January, which takes the month and the year apart."""
    if said["fix"].get("op") != "date_groups" or not any(variables[n]["type"] == "number" and variables[n].get("measure") == "scale" for n in given if n in variables):
        return None
    name = said["variable"]
    v = variables[name]
    first, last = (dt.date.fromisoformat(v["stats"][k][:10]) for k in ("min", "max"))
    if not 1 <= last.year - first.year <= 5 or (last - first).days < 366:
        return None
    taken = {n.lower() for n in variables}
    month, year = (next(x for x in (f"{name[:50]}_{end}", *(f"{name[:50]}_{end}{i}" for i in range(2, 10_000))) if x.lower() not in taken) for end in ("month_of_year", "year"))
    span = f"{first.year} beside {last.year}" if last.year - first.year == 1 else f"the years {first.year} to {last.year} side by side"
    return {"text": f"{said['text']} Or set {span}, a month at a time.",
            "or": {"fix": {"op": "date_groups", "var": name, "into": month, "by": "month_of_year", "year_into": year}, "fix_label": f"Set {span}", "fills": {"by": [month, year]}}}


def ungrouped(variables: dict[str, dict], name: str, few: bool = False) -> dict | None:
    """What to say of a date where groups are wanted, with the grouping that
    suits how long the dates run for as a change the page can make. few: each
    group is a predictor of its own, so a dozen is enough."""
    v = variables.get(name)
    if not v or v["type"] != "date":
        return None
    stats = v.get("stats") or {}
    try:
        days = (dt.date.fromisoformat(stats["max"][:10]) - dt.date.fromisoformat(stats["min"][:10])).days
    except (KeyError, TypeError, ValueError):
        return None
    distinct = stats.get("distinct", 0)
    timed = distinct > days + 1                     # more different ones than days: there is a time of day with them
    if not days and not (timed and stats["min"][11:13] != stats["max"][11:13]):
        return None
    by = "hour" if not days else "weekday" if days < 14 else "week" if days < 60 else "month" if days < (366 if few else 3 * 366) else "quarter" if few and days < 2 * 366 else "year"
    word = {"weekday": "day of the week", "hour": "hour of the day"}.get(by, by)
    if ages := born(variables, v):
        return ages
    taken = {n.lower() for n in variables}
    if ago := long_since(variables, v):
        return ago
    free = lambda by: next(x for x in (f"{name[:50]}_{by}", *(f"{name[:50]}_{by}{i}" for i in range(2, 10_000))) if x.lower() not in taken)
    into, label = free(by), v.get("label") or name
    hours = {"or": {"fix": {"op": "date_groups", "var": name, "into": free("hour"), "by": "hour"}, "fix_label": f"Group {label} by hour of the day", "becomes": free("hour")}} if timed and days and not few else {}
    holds = f"a date and a time, over {days + 1:,} {'day' if not days else 'days'}" if timed else f"a date, with {distinct:,} different {'day' if distinct == 1 else 'days'} in it"
    return {"kind": "dates_apart", "variable": name, "becomes": into, **hours,
            "text": f"{label} is {holds}. Group them first, and each group can be counted and compared.",
            "fix": {"op": "date_groups", "var": name, "into": into, "by": by}, "fix_label": f"Group {label} by {word}"}


_STARTED = re.compile(r"\b(start(ed)?|joined|joining|join|hired?|appointed|appointment|employed|commenced|commencement|enrol(l)?ed|(member|customer|client|with us) since)\b(?! time)", re.I)
_LEFT = re.compile(r"\b(left|leaving|leaver|leave|end(ed)?|finish(ed)?|terminat\w+|exit(ed)?|resigned|departed|departure)\b", re.I)

_GOT = re.compile(r"\b(purchased?|bought|acquired|acquisition|installed|installation|commissioned|manufactured|manufacture|built|planted|in service)\b(?! (?:time|by|from|price|cost))", re.I)
_A_THING = re.compile(r"\b(assets?|serial|warranty|guarantee|condition|battery|mileage|odometer|equipment|make|model|life stage|service due|last (?:serviced?|inspected|inspection|checked|tested))\b", re.I)          # and not an order in a shop
_GONE = re.compile(r"\b(disposed|disposal|scrapped|retired|decommissioned|written off|removed|replaced|felled)\b", re.I)


def long_since(variables: dict[str, dict], v: dict) -> dict | None:
    """The day each person started, over some years: how long they have been
    there is what gets compared, up to the day they left where that is known."""
    said = lambda x: re.sub(r"(?<=[a-z])(?=[A-Z])", " ", f"{x['name']} {x.get('label') or ''}").replace("_", " ").replace(".", " ")
    try:
        first, last = (dt.date.fromisoformat(v["stats"][k][:10]) for k in ("min", "max"))
    except (KeyError, TypeError, ValueError):
        return None
    today = dt.date.today()
    things = bool(_GOT.search(said(v))) and any(_A_THING.search(said(x)) for x in variables.values())
    if not (things or _STARTED.search(said(v))) or last > today or (last - first).days < 3 * 366 or v["stats"].get("distinct", 0) < 8:
        return None
    left = [x for x in variables.values() if x["type"] == "date" and x["name"] != v["name"] and (_GONE if things else _LEFT).search(said(x))]
    if len(left) > 1:
        return None
    label, held = v.get("label") or v["name"], {n.lower() for n in variables}
    into = next(x for x in (f"Years_since_{v['name']}"[:60], *(f"Years_since_{v['name']}"[:55] + str(i) for i in range(2, 10_000))) if x.lower() not in held)
    by_year = next(x for x in (f"{v['name'][:50]}_year", *(f"{v['name'][:50]}_year{i}" for i in range(2, 10_000))) if x.lower() not in held)
    end = {"end": left[0]["name"], "open": "so_far"} if left else {}
    return {"kind": "long_since", "variable": v["name"], "becomes": into,
            "text": f"{label} is a date, with {v['stats']['distinct']:,} different days in it. How many years ago each was, such as {'how old a machine is' if things else 'a length of service'}, can be averaged and compared"
                    + (f". It is counted to {left[0].get('label') or left[0]['name']} where there is one, and to today for the rest." if left else ", or the dates can be grouped by year."),
            "fix": {"op": "time_between", "start": v["name"], **end, "unit": "years", "until": today.isoformat(), "into": into}, "fix_label": f"Work out the years since {label}",
            "or": {"fix": {"op": "date_groups", "var": v["name"], "into": by_year, "by": "year"}, "fix_label": f"Group {label} by year", "becomes": by_year}}


_BORN = re.compile(r"\b(d ?o ?b|birth ?(date|day)s?|dates? of birth|born)\b", re.IGNORECASE)


def born(variables: dict[str, dict], v: dict) -> dict | None:
    """What to say of a date of birth: what is wanted is how old people were.
    That is on the day in the file's one other date, where it comes after
    every birth and hardly anybody lacks it, or else today."""
    said = lambda x: re.sub(r"(?<=[a-z])(?=[A-Z])", " ", f"{x['name']} {x.get('label') or ''}").replace("_", " ").replace(".", " ")
    day = lambda x, end: dt.date.fromisoformat(x["stats"][end][:10])
    if not _BORN.search(said(v)):
        return None
    today, dates = dt.date.today(), [x for x in variables.values() if x["type"] == "date" and x["name"] != v["name"]]
    try:
        first, last = day(v, "min"), day(v, "max")
        other = dates[0] if len(dates) == 1 and day(dates[0], "min") >= last and dates[0]["stats"].get("valid", 0) >= 0.95 * v["stats"].get("valid", 0) else None
        upto = day(other, "max") if other else day(dates[0], "max") if len(dates) == 1 and (today.year - first.year) < 5 else today
    except (KeyError, TypeError, ValueError):
        return None
    if len(dates) == 1 and upto.year - first.year < 5 and day(dates[0], "max") > last and (upto - first).days > 60:         # babies, seen when they were months old
        into = next(x for x in ("Age_months", *(f"Age_months{i}" for i in range(2, 10_000))) if x.lower() not in {n.lower() for n in variables})
        at = dates[0].get("label") or dates[0]["name"]
        return {"kind": "date_of_birth", "variable": v["name"], "becomes": into,
                "text": f"{v.get('label') or v['name']} is a date of birth. Work out how many months old each one was, and that can be described, compared and set against anything else.",
                "fix": {"op": "time_between", "start": v["name"], "end": dates[0]["name"], "unit": "months", "open": "leave", "into": into}, "fix_label": f"Work out ages in months at {at}"}
    if not 5 <= upto.year - first.year <= 130 or last > today:          # when a baby was born, or dates that are something else
        return None
    label, taken = v.get("label") or v["name"], {n.lower() for n in variables}
    into = next(x for x in ("Age", f"{v['name'][:50]}_age", *(f"{v['name'][:50]}_age{i}" for i in range(2, 10_000))) if x.lower() not in taken)
    on = f"at {other.get('label') or other['name']}" if other else "today"
    return {"kind": "date_of_birth", "variable": v["name"], "becomes": into,
            "text": f"{label} is a date of birth. Work out how old each person was, and their ages can be described, compared and cut into bands.",
            "fix": {"op": "age", "start": v["name"], "into": into, **({"end": other["name"]} if other else {"on": today.isoformat()})}, "fix_label": f"Work out ages {on}"}


def gaps_or_none(v: dict, rows: int, answers) -> dict | None:
    """One word and gaps, such as SAVE10 for an order with a discount code
    and nothing for the rest: the gaps may be the other group."""
    from .quality import TICKS, text_key

    stats = v.get("stats") or {}
    if v["type"] != "text" or stats.get("distinct") != 1 or not 3 <= (have := stats.get("valid", 0)) <= rows - 3:
        return None
    word, label = " ".join(str(answers.dropna().iloc[0]).split()), v.get("label") or v["name"]
    none = "No" if text_key(word) in TICKS else "None"
    return {"kind": "gaps_or_none", "variable": v["name"],
            "text": f"{label} is “{word}” for {have:,} cases and empty for the other {rows - have:,}, so there is nothing to compare “{word}” with. If empty means {none.lower()}, count the gaps as a group. If it means that nobody knows, leave them.",
            "fix": {"op": "recode", "vars": [v["name"]], "rules": [{"from": "missing", "to": none}, {"from": "else", "to": "copy"}]}, "fix_label": f"Count the gaps as “{none}”"}


def gaps_beside(v: dict, rows: int) -> dict | None:
    """A few answers, and nothing at all for more than a third of the
    cases, such as K and E for special needs: the gaps may be a group."""
    stats, label = v.get("stats") or {}, v.get("label") or v["name"]
    empty = rows - stats.get("valid", rows)
    if v["type"] != "text" or v.get("missing") or not 2 <= stats.get("distinct", 0) <= 6 or not max(3, rows * 0.35) <= empty:
        return None
    return {"kind": "gaps_beside", "variable": v["name"],
            "text": f"{label} is empty for {empty:,} of the {rows:,} cases, and they are left out here. If empty means none, count the gaps as a group. If it means that nobody knows, leave them.",
            "fix": {"op": "recode", "vars": [v["name"]], "rules": [{"from": "missing", "to": "None"}, {"from": "else", "to": "copy"}]}, "fix_label": "Count the gaps as “None”"}


def told_in_the_gaps(files, meta: dict, group: str, outcome: list[str]) -> bool:
    """Whether the cases with no group have an outcome. A bottle has no side,
    and no minutes at the breast either: a group of those would be empty."""
    if not outcome:
        return True
    df = files.read_frame(meta, [group, *outcome])
    return bool(df.loc[df[group].isna(), outcome].notna().any(axis=1).sum() >= 3)


A_FEW_OF_THEM = 3000
_BY_THE_HOUR = re.compile(r"(?<![a-z])(?:block|flight|flying|airborne|journey|travel(?:ling)?|driving) (?:time|duration)(?![a-z])", re.I)          # 1:24 of these is an hour and 24 minutes


def in_one_press(variables: dict, found: list[dict]) -> list[dict]:
    """Columns of numbers held as text, asked about together, are read with
    one press and not one each: marks in ten subjects are ten columns."""
    plain = [c for c in found if c["kind"] == "numbers_as_text" and c["fix"] == {"op": "as_numbers", "vars": [c["variable"]]} and "one currency" not in c["text"]]
    if len(plain) < 2:
        return found
    names = [c["variable"] for c in plain]
    said = [variables[n].get("label") or n for n in names]
    one = {**plain[0], "text": f"{in_a_line(said)} are stored as text, though their values are numbers. As they are, each different number is a group of its own, and there is no average.",
           "fix": {"op": "as_numbers", "vars": names}, "fix_label": "Read both as numbers" if len(names) == 2 else f"Read all {len(names)} as numbers"}
    return [one if c is plain[0] else c for c in found if c is plain[0] or not any(c is x for x in plain)]


def said_in_words(files, meta: dict, v: dict, measured: bool = True) -> dict | None:
    """What to say of a number held as text, such as “£1,250”, picked as it
    is: read as words it is no measure, and no groups either. measured:
    whether it is to be a number, and not what the cases are grouped by."""
    from . import quality
    from .transforms import free_name

    distinct = (v.get("stats") or {}).get("distinct", 0)
    if v["type"] != "text" or distinct < 3:
        return None
    label = v.get("label") or v["name"]
    try:
        answers = files.read_frame(meta, [v["name"]])[v["name"]]
        if distinct > 5 * A_FEW_OF_THEM:                    # names and references, by the hundred thousand, are known by a few of them
            some = answers.drop_duplicates().dropna()
            some = some.iloc[:: max(1, len(some) // A_FEW_OF_THEM)]
            said = some.tolist()
            if not (quality.numbers_as_text(meta, v, some) or periods_from_to(said) or amounts.hours_on(said) or amounts.two_readings(said, f"{label} {v['name']}") or years_typed(said) or quality.beside_words(v["name"], some)):
                return None
        found = quality.numbers_as_text(meta, v, answers)
        spans = None if found else periods_from_to(answers.dropna().unique().tolist())
        clock = {} if found or spans or not measured else amounts.hours_on(answers.dropna().unique().tolist())
        pairs = None if found or spans or clock else amounts.two_readings(answers.dropna().unique().tolist(), f"{label} {v['name']}")
    except Exception:       # noqa: BLE001 — a caution must never stop the guide
        return None
    if spans and (made := next((x for x in meta["variables"] if x["name"] == f"{v['name'][:50]}_from" and x["type"] == "date"), None)):          # the button has been pressed already, in the data check or here
        return {"kind": "period_dates", "variable": v["name"], "becomes": made["name"],
                "text": f"{label} holds two dates as words. {made.get('label') or made['name']} is when each began, as a date.", "fix_label": f"Use {made.get('label') or made['name']}"}
    if spans:
        into = next(x for x in (f"{v['name'][:50]}_from", *(f"{v['name'][:50]}_from{k}" for k in range(2, 10_000))) if x.lower() not in {x["name"].lower() for x in meta["variables"]})
        return {"kind": "period_dates", "variable": v["name"], "becomes": into,
                "text": f"{label} holds the first and last date of each period, such as {next(iter(spans))}, as words. Give each a variable of its own, and they are dates in their order. {into} is used here, and when each ended is beside it in the file.",
                "fix": {"op": "split_pair", "vars": [v["name"]]}, "fix_label": f"Make dates of {label}"}
    if clock:
        if since := _since(files, meta, v):
            return since
        like = max(clock, key=clock.get)
        if amounts.how_long(clock, label) and (lengths := amounts.as_a_length(clock)):
            like = max(lengths, key=lengths.get)
            first, second = (int(x) for x in like.split(":"))
            one = lambda unit, small: {"becomes": free_name(f"{v['name'][:52]}_{unit}", [x["name"] for x in meta["variables"]]),
                                       "fix": {"op": "clock_hours", "vars": [v["name"]], "unit": unit}, "fix_label": f"They are {unit} and {small}"}
            ways = [one("minutes", "seconds"), one("hours", "minutes")]
            if _BY_THE_HOUR.search(label.replace("_", " ")):
                ways.reverse()
            return {"kind": "how_long_it_was", "variable": v["name"], **ways[0], "or": ways[1],
                    "text": f"{label} is held as words, so there is no average or trend of it. {like} may be {first} minutes and {second} seconds, or {first} hours and {second} minutes, and the file does not say which. Choose one, and it is a number."}
        return {"kind": "clock_hours", "variable": v["name"], "becomes": free_name(f"{v['name'][:52]}_hours", [x["name"] for x in meta["variables"]]),
                "text": f"{label} is a time of day, held as words, so there is no average or trend of it. As hours after midnight it is a number: {like} is {f'{clock[like]:.2f}'.rstrip('0').rstrip('.')}.",
                "fix": {"op": "clock_hours", "vars": [v["name"]]}, "fix_label": f"Make {label} a number of hours"}
    if pairs:
        from .transforms import split_pair

        try:                                    # made already, by the data check
            made = [k.get("label") for k in split_pair(copy.deepcopy(meta), files.read_frame(meta, [v["name"]]), {"vars": [v["name"]]})["known"].values()]
            have = {x.get("label"): x["name"] for x in meta["variables"] if x["type"] == "number"}
        except Exception:       # noqa: BLE001 — a caution must never stop the guide
            made, have = [None], {}
        if made and all(m in have for m in made):
            return {"kind": "two_readings", "variable": v["name"], "becomes": have[made[0]], "fix_label": f"Use {have[made[0]]}",
                    "text": f"{label} holds {len(made)} numbers in each answer, such as {next(iter(pairs))}, so as it is it cannot be averaged. Each has a variable of its own already."}
        first, *rest = amounts.two_names(f"{label} {v['name']}", [x["name"] for x in meta["variables"]], list(pairs))
        stem, taken = amounts.half_named(v["name"], label, first), {x["name"].lower() for x in meta["variables"]}
        into = next(x for x in (stem, *(f"{stem}{k}" for k in range(2, 10_000))) if x.lower() not in taken)
        return {"kind": "two_readings", "variable": v["name"], "becomes": into,
                "text": f"{label} holds two numbers in each answer, such as {next(iter(pairs))}. Give each a variable of its own, and they can be averaged and compared. {into} is used here, and the {rest[0] if rest[0] != 'bracketed' else 'one in brackets'} is beside it in the file." if len(rest) == 1 else
                        f"{label} holds three numbers in each answer, such as {next(iter(pairs))}. Give each a variable of its own, and they can be averaged and compared. {into} is used here, and the other two are beside it in the file." if rest[0] != "low" else
                        f"{label} holds a figure and the two it lies between, such as {next(iter(pairs))}. Give each a variable of its own, and they can be compared and pooled. {into} is used here, and its interval is beside it in the file.",
                "fix": {"op": "split_pair", "vars": [v["name"]]}, "fix_label": f"Give each number in {label} its own variable"}
    if not found and (years := years_typed(answers.dropna().unique())) and in_order(tuple(answers.dropna().unique())) is None:
        into = free_name(f"{v['name'][:50]}_year", [x["name"] for x in meta["variables"]])
        return {"kind": "years_typed", "variable": v["name"], "becomes": into,
                "text": f"{label} says when something was in different ways, such as {' and '.join(f'“{a}”' for a in list(years)[:2])}, so as words it is in no order. The year is what all of them say. {into} is used here, and the answers as typed are kept.",
                "fix": {"op": "date_groups", "vars": [v["name"]], "by": "year"}, "fix_label": f"Use the year in {label}"}
    if not found and (dated := quality.beside_words(v["name"], answers)):
        return {"kind": "dates_as_text", "variable": v["name"],
                "text": f"{label} holds dates, with {' or '.join(f'“{w}”' for w in dated[2][:3])} where some would be, so it is stored as text and each date is a group of its own. Read as dates, they can be grouped by month or counted between.",
                "fix": {"op": "as_dates", "vars": [v["name"]]}, "fix_label": f"Read {label} as dates"}
    if not found and distinct <= A_FEW_OF_THEM and (two := number_and_word(answers.dropna().unique().tolist(), f"{label} {v['name']}")):
        (stem, _), (word, _) = pair = names_for(v["name"], label, two[1])
        have, use = {x["name"] for x in meta["variables"]}, 0 if measured else 1
        there = stem in have and word in have
        into = pair[use][0] if there else free_name(pair[use][0], list(have))
        like = next(iter(two[0]))
        return {"kind": "number_and_word", "variable": v["name"], "becomes": into, "fix_label": f"Use {into}" if there else "Give each its own variable",
                "text": f"{label} holds two things in each answer, such as {like}. " + (f"Each has a variable of its own already, and {into} is the one to use here." if there else f"Give each a variable of its own. {into} is used here, and the other is beside it in the file."),
                **({} if there else {"fix": {"op": "split_pair", "vars": [v["name"]]}})}
    if not found:
        return None
    return {"kind": "numbers_as_text", "variable": v["name"], "text": f"{label} is stored as text, though its values are numbers. As it is, each different number is a group of its own, and there is no average."
            + (f" Some are in {' and some in '.join(money)}, and nothing is exchanged, so look at one currency at a time: a second variable will say which each is in." if (money := sorted(set(amounts.currencies(answers.dropna().unique()).values()))) else ""),
            "fix": {"op": "as_numbers", "vars": [v["name"]]}, "fix_label": f"Read {label} as numbers"}


def banded(v: dict, variables: dict[str, dict]) -> dict:
    """What opens Cut into bands with this number chosen. Bands that are to
    meet a census are cut where the census cuts them, so the person has the
    last word; an age starts from the usual ten years."""
    st = v.get("stats") or {}
    st = st.get("said") or st
    low, high = (st.get(k) if isinstance(st.get(k), (int, float)) else None for k in ("min", "max"))
    age = re.search(r"(^|[^a-z])age([^a-z]|$)", f"{v['name']} {v.get('label') or ''}", re.IGNORECASE) and low is not None and 0 <= low and high <= 120
    cuts = [c for c in (24, 34, 44, 54, 64) if age and low <= c < high]
    taken = {n.lower() for n in variables}
    into = next(x for x in (f"{v['name'][:50]}_band", *(f"{v['name'][:50]}_band{i}" for i in range(2, 10_000))) if x.lower() not in taken)
    return {"change": "bins", "values": {"var": [v["name"]], "into": into, "method": "cutpoints", **({"cuts": ", ".join(map(str, cuts))} if cuts else {})}, "fix_label": f"Cut {v.get('label') or v['name']} into bands"}


def years_of(variables: list[dict]) -> bool:
    from . import published
    from .procedures import of_years

    return bool(of_years({"variables": variables}, [v["name"] for v in variables])) or any(published.across_two(v) or published.through_a_day(v) for v in variables)



def to_be_cut(v: dict, role_id: str, goal: str) -> bool:
    """Whether a variable chosen as the groups is something measured, such
    as age or pay: not a few answers, and no number for each case."""
    if goal not in ("describe", "groups", "repeated") or role_id not in ("by", "groups") or v["type"] != "number" or v.get("measure") != "scale":
        return False
    if goal == "describe" and years_of([v]):              # a line over the years is offered first
        return False
    st = v.get("stats") or {}
    st = st.get("said") or st
    distinct, low, high = st.get("distinct", 0), st.get("min"), st.get("max")
    from .quality import ID_NAME

    in_a_row = distinct == st.get("valid") and not v.get("decimals") and isinstance(low, (int, float)) and isinstance(high, (int, float)) and high - low + 1 <= 1.5 * distinct
    return distinct > FEW_GROUPS and not in_a_row and not ID_NAME.search(v["name"])


_WHO_THEY_ARE = re.compile(r"(^|[^a-z])(gender|sex|female|male|ethnicity|race|treatment|treat|trt|arm|group|grp|region|country|city|site|centre|center|school|hospital|cohort|smoker)$", re.I)
_HAPPENED = re.compile(r"(^|[^a-z])(status|event|died|death|dead|deceased|cens|censor(ed|ing)?|relapsed?|recurrence|left|leaver|churn(ed)?|failed|failure|cancelled|returned|completed)($|[^a-z])", re.I)


def no_event(variables: dict[str, dict], slots: dict) -> dict | None:
    """Gender or treatment given as what happened: it says who the cases are,
    and the share still without it means nothing. One press puts it among
    what they are compared by, where the file has an event."""
    given = next(iter(as_list(slots.get("event"))), None)
    if given not in variables or not any(_WHO_THEY_ARE.search(str(s).replace("_", " ").strip()) for s in (given, variables[given].get("label") or "")):
        return None
    taken = {n for r in ("time", "event", "by") for n in as_list(slots.get(r))}
    label = lambda n: variables[n].get("label") or n
    event = next((n for n, v in variables.items() if n not in taken and any(_HAPPENED.search(str(s).replace("_", " ")) for s in (n, v.get("label") or "")) and 2 <= groups_in(v) <= 4), None)
    out = {"kind": "no_event", "variable": given, "text": f"{label(given)} says who the cases are, or what they were given, and not something that happened to them, so “still without it” would mean nothing. "
           + (f"{label(event)} looks like whether it happened, and {label(given)} can be what they are compared by." if event else f"Choose the variable that says whether it happened, such as died, left or relapsed, and put {label(given)} under what they are compared by.")}
    if event:
        out |= {"goal": "survival", "fills": {"time": as_list(slots.get("time")), "event": [event], "by": list(dict.fromkeys([*as_list(slots.get("by")), given]))}, "fix_label": f"Use {label(event)}, and compare by {label(given)}"}
    return out


_HOW_LONG = re.compile(r"^(time|t|tt|fu ?time|surv(ival)?( ?(time|days|weeks|months|years))?|time surv(ival)?|os|pfs|dfs|rfs|days|weeks|months|years|tenure)$|(^|[^a-z])(tenure|follow ?up|time (to|until|on study|in study)|(days|weeks|months|years) (to|until|open|as|with|on study|in study|followed|survived))($|[^a-z])", re.I)


def not_all_over(files, meta: dict, variables: dict[str, dict], goal: str, slots: dict) -> dict | None:
    """How long each case has gone on, compared or predicted as an amount
    beside a variable that says whether it is over: those still going
    would count as shorter than they were."""
    from .happened import happened_of

    label = lambda n: variables[n].get("label") or n
    said = lambda n: (str(s).replace("_", " ").replace(".", " ").strip() for s in (n, variables[n].get("label") or ""))
    given = [n for r in ("outcome", "vars", "groups", "predictors") for n in as_list(slots.get(r)) if n in variables]
    long = lambda n: variables[n]["type"] == "number" and variables[n].get("measure") == "scale" and any(_HOW_LONG.search(re.sub(r" ?\(.*\)$", "", s)) for s in said(n))
    times = [n for n in (given if goal == "relate" else as_list(slots.get("outcome"))) if n in variables and long(n)]
    if len(times) != 1:
        return None
    for n, v in variables.items():
        if n in times or groups_in(v) != 2 or not any(_HAPPENED.search(s) for s in said(n)):
            continue
        if v["type"] == "text" or v.get("values"):
            if len(words := list((v.get("values") or {}).values())) != 2:
                try:
                    words = files.read_frame(meta, [n])[n].dropna().unique().tolist()
                except Exception:       # noqa: BLE001 — a caution must never stop the guide
                    continue
            if happened_of(label(n), words) is None:            # approved and rejected leaves
                continue
        elif not {(v["stats"].get("min"), v["stats"].get("max"))} & {(0, 1), (1, 2)}:
            continue
        by = [x for x in given if x not in (times[0], n)]
        return {"kind": "not_all_over", "variable": times[0], "goal": "survival", "fills": {"time": times, "event": [n], "by": by},
                "text": f"{label(n)} looks like whether it was over for each case. Where it was not, {label(times[0])} says only how long it had gone on so far, so an average makes those cases shorter than they are. “Time until something happens” allows for them.",
                "fix_label": "Ask how long until it happens"}
    return None


def taken_again(variables: dict[str, dict], names: list[str]) -> dict | None:
    """Three readings of each of two things are not six occasions: averaged
    first, the two are compared once."""
    from .ratings import taken_again as readings

    said = [str(variables[n].get("label") or n) if n in variables else n for n in names]
    sets = readings(said) if all(n in variables and variables[n]["type"] == "number" and not variables[n].get("values") for n in names) else None
    if not sets:
        return None
    held, into = {n.lower() for n in variables}, {}
    for stem, at in sets.items():
        short = re.sub(r"\W+", "_", stem).strip("_")[:50] or "Average"
        free = next(x for x in ((short if not short[0].isdigit() else f"Mean_{short}"), *(f"{short}_mean{i or ''}" for i in range(10_000))) if x.lower() not in held and x[0].isalpha())
        held.add(free.lower())
        into[free] = [names[i] for i in at]
    each = {len(x) for x in sets.values()}
    many = f"{('two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten')[k - 2] if (k := each.pop()) <= 10 else k} readings" if len(each) == 1 else "more than one reading"
    return {"kind": "taken_again", "text": f"There look to be {many} each of {in_a_line(list(sets))}. Compared as they are, a difference between two readings of the same thing counts as much as one between {in_a_line(list(sets))}. Average the readings first, and each is compared once.",
            "fix": {"op": "averages", "sets": into}, "fills": {"measures": list(into)}, "fix_label": "Average the readings"}


def along_its_dates(variables: dict[str, dict], names: list[str], month: dict) -> dict | None:
    """A measure and the date it was taken: how it went over time, and the
    months second, which would leave twelve averages of it."""
    pair = [variables[n] for n in dict.fromkeys(names) if n in variables]
    if len(pair) != 2 or month.get("fix", {}).get("op") != "date_groups" or sorted(v["type"] for v in pair) != ["date", "number"]:
        return None
    when, what = sorted(pair, key=lambda v: v["type"])
    if what.get("measure") == "nominal" or (when.get("stats") or {}).get("distinct", 0) < FEW_PERIODS:
        return None
    said = [v.get("label") or v["name"] for v in (what, when)]
    return {"kind": "dates_apart", "variable": when["name"], "text": f"{said[1]} is a date, so {said[0]} beside it is a series: how it went over time. Or put the dates in groups, and compare those.",
            "goal": "series", "fills": {"series": [what["name"]], "time": [when["name"]]}, "fix_label": f"Look at {said[0]} over time",
            "or": {k: x for k, x in month.items() if k in ("fix", "fix_label", "becomes", "fills")}}


def readings_of_one_thing(files, meta: dict, variables: dict[str, dict], slots: dict) -> dict | None:
    """Titre 1, 2 and 3 of each sample, where groups are compared on them:
    three tries at one figure, which their average gives best. Only where they
    are as alike as tries at one thing are, and not three marks."""
    from .ratings import of_the_same

    chosen = list(dict.fromkeys(n for n in as_list(slots.get("outcome")) if n in variables))
    plain = [n for n, v in variables.items() if v["type"] == "number" and not v.get("values") and v.get("measure") == "scale"]
    if not chosen or not set(chosen) <= set(plain):
        return None
    found = of_the_same(str(variables[chosen[0]].get("label") or chosen[0]), [str(variables[n].get("label") or n) for n in plain])
    if not found or not set(chosen) <= (names := {plain[i] for i in found[1]}):
        return None
    names, stem = [plain[i] for i in found[1]], found[0]
    if any(str(v.get("label") or "").endswith("(average)") and str(v["label"]).startswith(stem) for v in variables.values()):
        return None
    try:
        x = files.read_frame(meta, names).astype("float64").dropna()
    except Exception:       # noqa: BLE001 — a caution must never stop the guide
        return None
    if len(x) < 3 or not x.var(axis=1).mean() < 0.1 * x.mean(axis=1).var():
        return None
    from .transforms import free_name

    into = free_name(re.sub(r"\W+", "_", stem).strip("_")[:50] or "Average", variables)
    return {"kind": "taken_again", "text": f"{in_a_line([variables[n].get('label') or n for n in names])} are close to each other in every case, as {len(names)} readings of one thing are. Their average is a better figure than any one of them, and each case is then compared once.",
            "fix": {"op": "averages", "sets": {into: names}}, "fills": {"outcome": [into]}, "fix_label": "Average the readings"}


def unlike(variables: list[dict]) -> list[dict]:
    """Two measures given as one thing at two times, where one is
    far above the other and their names have nothing in common: age and
    income. The test would find a difference that says nothing."""
    from . import ratings

    said = [str(v.get("label") or v["name"]).replace("_", " ") for v in variables]
    if len(variables) < 2 or any(v["type"] != "number" or v.get("values") for v in variables):
        return []
    words = [{w[:4] for w in re.findall(r"[^\W\d]+", s.casefold())} for s in said]
    stats = [(v.get("stats") or {}) for v in variables]
    middle = lambda a: (a["min"] + a["max"]) / 2
    over = lambda a, b: a["max"] < middle(b) and middle(a) < b["min"]               # b is far above a, whoever it is
    for (i, a), (j, b) in itertools.combinations(enumerate(stats), 2):
        if any(not isinstance(s.get(k), (int, float)) for s in (a, b) for k in ("min", "max")) or not (over(a, b) or over(b, a)):
            continue
        if not words[i] or not words[j] or words[i] & words[j] or ratings.in_order((said[i], said[j])) or any(_OCCASION.search(s) for s in (said[i], said[j])):
            continue
        high, low = (said[j], said[i]) if over(a, b) else (said[i], said[j])
        return [{"kind": "unlike", "text": f"Cases are far higher on {high} than on {low}, and their names have nothing in common, so they look like two different things. This question is for the same thing measured more than once, "
                 "such as a score before and after. To see whether two different things rise and fall together, ask that instead.", "goal": "relate", "fills": {"vars": [v["name"] for v in variables]}, "fix_label": "See whether they go together"}]
    return []


_OCCASION = re.compile(r"\b(pre|post|before|after|baseline|follow ?up|start|end|first|second|last|initial|final|now|then|previous|current|control|treat(ed|ment)?|t\d|w\d)\b", re.I)


FEW_GROUPS = 12                 # what a table of averages, a group to a row, is still read as


def number_as_groups(variables: dict[str, dict], name: str, goal: str, slots: dict) -> dict:
    """A number chosen as the groups, such as age: each age would be a group
    of its own. One press cuts it into bands, and another goes on with the
    number as it is where the question can be asked of two numbers."""
    v, label = variables[name], variables[name].get("label") or name
    asked = banded(v, variables)["values"]
    how = {"method": "cutpoints", "cuts": [int(c) for c in asked["cuts"].split(", ")]} if asked.get("cuts") else {"method": "quantiles", "n": 4}
    out = {"kind": "needs_bands", "variable": name, "becomes": asked["into"], "fix": {"op": "bins", "var": name, "into": asked["into"], **how}, "fix_label": f"Cut {label} into bands",
           "text": f"{label} is a number with {(v.get('stats') or {}).get('distinct', 0):,} different values, and each would be a group of its own. "
                   + ("Bands of ten years make groups that can be compared." if "cuts" in how else "Four bands with about as many cases in each make groups that can be compared.")
                   + " For bands of your own, use Cut into bands under Data, Change."}
    others = [n for r in ("outcome", "vars") for n in as_list(slots.get(r)) if n in variables and n != name]
    if goal != "repeated" and others and all(variables[n]["type"] == "number" and variables[n].get("measure") == "scale" for n in others):
        out["text"] += f" Or leave it as it is, and see whether {'the two' if len(others) == 1 else 'they'} rise and fall together."
        out["or"] = {"goal": "relate", "fills": {"vars": [name, *others]}, "fix_label": "See whether they go together"}
    return out


def what_is_ticked(found: list[dict], files, meta: dict) -> None:
    """Several questions of groups may be the boxes of one "tick all that
    apply", or a first, second and third choice. What is in them says which,
    and what a tick looks like. Sex and region are neither."""
    from . import ratings, ticks

    variables = {v["name"]: v for v in meta.get("variables", [])}
    for s in [s for s in found if s["procedure"] == "multiple_response" and not s["options"].get("kind")]:
        names = s["slots"]["vars"]
        frame = files.read_frame(meta, names)
        held = {n: {x: str((variables[n].get("values") or {}).get(_code(x), x)).strip() for x in frame[n].dropna().unique()[:FEW_GROUPS * 4]} for n in names}
        said = [{w.casefold() for w in x.values()} for x in held.values()]
        every = set().union(*said)
        yes = ticks.says_yes(said)
        typed = {_code(x) for one in held.values() for x, w in one.items() if w.casefold() == yes}
        if yes and len(typed) == 1:
            if (counted := typed.pop()) != "1":
                s["options"] = {**s["options"], "kind": "dichotomy", "counted": counted}
        elif all(len(x) == 1 for x in said) and len(every) == 1 and len(held) > 1:
            s["options"] = {**s["options"], "kind": "dichotomy", "counted": _code(next(iter(held[names[0]])))}
        elif len(every) >= 3 and all(3 * len(x & every) >= 2 * len(every) for x in said) and ratings.in_order(tuple(sorted(every))) is None and not any(re.search(r"\d", w) for w in every):
            s["options"] = {**s["options"], "kind": "category"}
            s["why"] = "If these are the first, second and third choices of one question, this counts how many people chose each at all."
        else:
            found.remove(s)
            continue
        stem = ratings.one_question([variables[n].get("label") or n for n in names])[0]
        if s["options"].get("kind", "dichotomy") == "dichotomy" and yes and stem and found[0]["procedure"] in ("frequencies", "crosstabs"):              # Which do you use? [Bus], and [Train], and [Bike]
            by = s["slots"].get("by") or []
            split = (variables[by[0]].get("label") or by[0]) if by else ""
            s["why"] = f"These are the answers to one question, “{stem}”, so one table says how many said yes to each" + (f", for each group of {f'“{split}”' if a_question(split) else split}." if by else ".")
            found.remove(s)
            found.insert(0, s)


def _code(x) -> str:
    return str(int(x)) if isinstance(x, numbers.Real) and float(x).is_integer() else str(x)


def who_stayed(found: list[dict], files, meta: dict) -> None:
    """The same answers to choose from both times: how many gave the same one
    twice is what is asked, and then where those that moved went."""
    for s in found:
        if s["procedure"] == "crosstabs" and len(s["slots"].get("rows") or []) == len(s["slots"].get("cols") or []) == 1:
            frame = files.read_frame(meta, [first := s["slots"]["rows"][0], second := s["slots"]["cols"][0]]).dropna()
            if first != second and set(frame[first]) == set(frame[second]) and not design_of_file(meta)["weight"]:
                s["options"] = {"percentages": ["row"], "measures": ["nominal", "kappa"], **s["options"]}


def share_of_yes(found: list[dict], files, meta: dict, slots: dict) -> None:
    """Of two things that go together, the one answered yes or no is told for
    each group of the other: 72% of High priority met the target, and not
    21% of those that met it were High. Whichever was picked first. And what
    became of people is told for each sex or treatment, not the other way."""
    from .happened import GIVEN, control_of, happened_of

    pair = list(dict.fromkeys(as_list(slots.get("vars"))))
    if len(pair) != 2 or not found:
        return
    variables = {v["name"]: v for v in meta.get("variables", [])}

    def yes_or_no(n: str) -> bool:
        v = variables.get(n) or {}
        if groups_in(v) != 2:
            return False
        said = v.get("values") or {}
        words = said.values() if said else files.read_frame(meta, [n])[n].dropna().unique() if v["type"] == "text" else ()
        return happened_of(v.get("label") or n, list(words)) is not None            # yes and no, or Adopted and Still waiting
    def says_who(n: str) -> bool:
        v = variables.get(n) or {}
        if any(_WHO_THEY_ARE.search(str(s).replace("_", " ").strip()) for s in (n, v.get("label") or "")):
            return True
        said = list((v.get("values") or {}).values()) or (files.read_frame(meta, [n])[n].dropna().unique().tolist() if v.get("type") == "text" and groups_in(v) <= FEW_GROUPS else [])
        return any(GIVEN.search(str(w)) for w in said) and control_of(said) is not None

    try:
        who = [says_who(n) for n in pair]
        if not (who[0] and not who[1] or yes_or_no(pair[1]) and not yes_or_no(pair[0]) and not (who[1] and not who[0])):
            return
    except Exception:       # noqa: BLE001 — the other way round is as true
        return
    for s in found:
        if s["procedure"] in ("crosstabs", "bayes_crosstab") and s["slots"].get("rows") == pair[:1] and s["slots"].get("cols") == pair[1:]:
            s["slots"] = {**s["slots"], "rows": pair[1:], "cols": pair[:1]}


# Rater 1 and Rater 2, Judge A and Judge B, First reader and Second reader: one thing told by several, whose number or letter is all that differs.
_WHO_JUDGED = re.compile(r"\b(rater|coder|judge|observer|reader|reviewer|assessor|examiner|grader|annotator|scorer|reading|replicate|rep|repeat|measurement|method|device|meter|instrument|scan|assay)[ _-]*(?:no\.? ?)?(\d{1,2}|[a-h])\b"
                         r"|\b(first|second|third|fourth|1st|2nd|3rd|4th) (rater|coder|judge|observer|reader|reviewer|assessor|examiner|grader|annotator|scorer|marker|reading)\b", re.I)


def judged_the_same(variables: list[dict]) -> bool:
    """Whether the headings say that these are several raters, or several
    readings, of the same things."""
    said = [str(v.get("label") or v["name"]).replace("_", " ").strip() for v in variables]
    bare = {_WHO_JUDGED.sub(lambda m: (m[1] or m[4]).casefold(), s).casefold() for s in said}
    return len(said) > 1 and len(bare) == 1 and len(set(said)) == len(said) and all(_WHO_JUDGED.search(s) for s in said)


# "Rate the following [Food]", as a form lays out a grid of questions, one column for each row of it.
_ROW_OF_A_GRID = re.compile(r"(.*\S) ?\[([^\[\]]+)\]")


def _parts_of_a_question(variables: list[dict]) -> bool:
    """Whether these are the rows of one grid on a form. Each asks about
    something else, so whether they agree is no question."""
    parts = [_ROW_OF_A_GRID.fullmatch(str(v.get("label") or v["name"]).strip()) for v in variables]
    return all(parts) and len({m[1] for m in parts}) == 1 and len({m[2] for m in parts}) == len(parts)


_MEASURED_WITH = re.compile(r"(?<![a-z])(thermometer|monitor|glucometer|gauge|scales|sensor|device|instrument|analy[sz]er|method|assay|kit|app|tape|laser|cuff|probe|tracker|watch|machine|technique)s?(?![a-z])", re.I)


def two_instruments(variables: list[dict]) -> bool:
    """Ear thermometer (°C) and Oral thermometer (°C): one thing, measured
    with two of the same kind of instrument, by what the headings say."""
    said = [str(v.get("label") or v["name"]).replace("_", " ").strip().casefold() for v in variables]
    kinds = [_MEASURED_WITH.findall(s) for s in said]
    units = {m[1] if (m := re.search(r"\(([^()]*)\)$", s)) else "" for s in said}
    return len(said) == 2 == len(set(said)) and all(v["type"] == "number" for v in variables) and len(kinds[0]) == 1 and kinds[0] == kinds[1] and len(units) == 1


def do_they_agree(found: list[dict], files, meta: dict, goal: str, slots: dict) -> None:
    """Several raters, or several readings of the same things, are asked
    first whether they agree. That two sets of answers go together, or that
    their averages are alike, does not say so."""
    names = list(dict.fromkeys(as_list(slots.get("vars" if goal == "relate" else "measures"))))
    variables = {v["name"]: v for v in meta.get("variables", [])}
    these = [variables[n] for n in names if n in variables]
    if not 2 <= len(these) == len(names) <= 30 or as_list(slots.get("allow" if goal == "relate" else "groups")) or len({v["type"] for v in these}) > 1 or these[0]["type"] == "date":
        return
    proc, named = load_all()["agreement"], judged_the_same(these)
    if not named and _parts_of_a_question(these):
        if not found and goal == "repeated":
            each = load_all()["frequencies"]
            found.append({"procedure": each.id, "title": each.title, "why": "Shows how often each answer was given to each of these questions.", "slots": {"vars": names}, "options": {}, "best": False, "_unweighted": False})
        return
    numbers = these[0]["type"] == "number" and all(v.get("measure") != "nominal" for v in these)
    if not numbers and not named:
        try:
            given = [set((v.get("values") or {}).values()) or set(files.read_frame(meta, [n])[n].dropna().unique()) for n, v in zip(names, these) if groups_in(v) <= 30]
        except Exception:       # noqa: BLE001 — then nothing is said of it
            return
        every = set().union(*given)
        if len(given) < len(names) or len(every) < (3 if goal == "relate" else 2) or any(len(g) < 0.6 * len(every) for g in given):
            return
    twice = not named and two_instruments(these)
    if numbers and not named and not twice and (goal == "relate" or len(these) > 2 or any(_OCCASION.search(str(v.get("label") or v["name"]).replace("_", " ")) for v in these)):
        return
    how = ("how far apart two readings of the same thing are" if any(v.get("measure") == "scale" for v in these) else "how often they agree, and how much of that is more than chance would give") if numbers else "how often they give the same answer, and how much of that is more than chance would give"
    why = (f"These look like several raters or readings of the same things, so this says {how}." if named
           else f"If these are two {'ways of measuring' if numbers else 'opinions of'} the same things, this says {how}." if len(these) == 2 else f"If these are several opinions of the same things, this says {how}.")
    step = {"procedure": proc.id, "title": proc.title, "why": why, "slots": {"raters": names}, "options": {}, "best": False, "_unweighted": bool(found and found[0].get("_unweighted"))}
    at = 0 if named or twice else next((i for i, s in enumerate(found) if s["procedure"].startswith("bayes_")), len(found))
    found.insert(at, step)


# Those who came or were sent something, and what some of them went on to do
_CAME = re.compile(r"^\s*(?:(?:number|no\.?|total|count) ?(?:of)? ?)?(?:unique |web ?site |web |store )?(?:visitors|visits|sessions|users|impressions|page ?views|(?:e-?mails |letters |texts |leaflets )?(?:sent|delivered)|e-?mails|recipients|invited|contacted|footfall)\s*$", re.I)
_WENT_ON = re.compile(r"^\s*(?:(?:number|no\.?|total|count) ?(?:of)? ?)?(?:orders|bookings|booked|leads|applications|appointments|opens|opened|calls|sign[- ]?ups|purchases|transactions)(?: (?:made|placed|taken))?\s*$", re.I)


def set_against(files, meta: dict, goal: str, slots: dict) -> dict | None:
    """A count that was picked to be compared between groups, in a file that
    says out of how many: {"events", "base", "by"}. The biggest region has
    the most deaths whatever the rate."""
    from .procedures.rate import ROOM_FOR, TOOK_IT_UP, counts_of, out_of, some_of_those

    variables = {v["name"]: v for v in (meta or {}).get("variables", [])}
    said = lambda n: str(variables[n].get("label") or n).strip()
    given = {r: list(dict.fromkeys(as_list(x))) for r, x in slots.items()}
    steady = given.get("allow") or []
    if len(steady) > 1 or meta.get("weight") or any(n not in variables or variables[n]["type"] == "date" or groups_in(variables[n]) > 40 for n in steady):
        return None
    if goal == "relate":
        picked, by = given.get("vars") or [], [n for n in given.get("vars") or [] if n in variables and variables[n].get("measure") == "nominal" and not (variables[n]["type"] == "number" and out_of(said(n)))]
        picked = [n for n in picked if n not in by]
    else:
        picked, by = given.get("outcome" if goal == "groups" else "vars") or [], given.get("groups" if goal == "groups" else "by") or []
    if goal in ("groups", "describe") and len(picked) == 1 == len(by) and by[0] in variables and variables[by[0]]["type"] != "date" and (parts := share_of(files, meta, picked[0], [*by, *steady])):
        return {"events": [parts[0]], "base": [parts[1]], "by": by, **({"within": steady} if steady else {})}
    came = [n for n in variables if n not in (*by, *steady) and _CAME.search(said(n).replace("_", " "))]
    went_on = [n for n in picked if n in variables and n not in came and came and _WENT_ON.search(said(n).replace("_", " "))]          # orders are out of the sessions, whatever is out of the orders
    count = went_on or [n for n in picked if n in variables and not out_of(said(n))]
    # Booked beside Capacity is how full it was, and Attended is out of the Booked before it is of the Capacity
    filled = [n for n in picked if n in variables and TOOK_IT_UP.search(said(n).replace("_", " "))]
    if len(by) == 1 == len(filled) and by[0] in variables and variables[by[0]]["type"] != "date" and not any(n not in (*picked, *by, *steady) and out_of(said(n)) for n in variables):
        room = [n for n in variables if n not in (*filled, *by, *steady) and ROOM_FOR.search(said(n).replace("_", " "))]
        if len(room) == 1 and set(picked) <= {*filled, *room} and _some_of(files, meta, filled[0], room[0]):
            return {"events": filled, "base": room, "by": by, **({"within": steady} if steady else {})}
    if len(by) == 1 == len(count) and by[0] in variables and variables[by[0]]["type"] != "date":
        all_ = [n for n in variables if n not in (*count, *by, *steady) and variables[n]["type"] == "number" and some_of_those(said(count[0]), said(n))]
        if len(all_) == 1 and set(picked) <= {*count, *all_} and _some_of(files, meta, count[0], all_[0]):
            return {"events": count, "base": all_, "by": by, **({"within": steady} if steady else {})}
    if len(by) != 1 or by[0] not in variables or len(count) != 1 or len(picked) > 2 or not went_on and not counts_of(said(count[0])):
        return None
    of = came if went_on else [n for n in variables if n not in (*count, *by, *steady) and out_of(said(n))]
    of = [n for n in picked if n in of] or ([] if len(picked) > 1 else of)
    if not of or variables[by[0]]["type"] == "date" or not _some_of(files, meta, count[0], of[0]):
        return None
    return {"events": count, "base": of[:1], "by": by, **({"within": steady} if steady else {})}


def _some_of(files, meta: dict, count: str, of: str) -> bool:
    """Whether the one is a count of some of the other, going by the figures."""
    from .counted import whole

    if any(v["type"] != "number" or v.get("values") for v in meta["variables"] if v["name"] in (count, of)):
        return False
    try:
        df = files.read_frame(meta, [count, of]).dropna()
    except Exception:       # noqa: BLE001 — then the count is taken as it is
        return False
    e, n = df[count], df[of]
    if not whole(n) and any(re.search(r"total|£|\$|€", f"{v['name']} {v.get('label') or ''}", re.I) for v in meta["variables"] if v["name"] == of):
        return False                                # an order that came to 37.95 is not what three mugs are out of
    return not (len(df) < 2 or (n == e).all() or not whole(e) or (n < e).any() or not (n > 0).any() or n.nunique() < 2 and n.max() < 10 or e.sum() == 0 or n.sum() < 2 * e.sum() and not (n == n.round()).all())


_A_SHARE = re.compile(r"%|percent|per ?cent|\b(?:pct|perc|share|rate|proportion|prop|turnout|uptake|coverage|compliance|occupancy|attendance)\b|^pe?rc", re.I)

_FOR_EVERY = re.compile(r"(?:\bper |/ ?|\bfor every )(1,?000|10,?000|100,?000|1,?000,?000|1k|10k|100k)(?!\d)", re.I)


def share_of(files, meta: dict, share: str, but: list[str]) -> tuple[str, str, int | None] | None:
    """The two counts a percentage was worked out from, where both are in the
    file: 106 seen in time of 132 referrals, beside 80%. The headings must say
    so as well as the figures, as iron in the blood is a part of what it could
    hold and yet no count of anything. The third is for a rate: 17.2 defects
    for every 1,000 made."""
    said = {v["name"]: str(v.get("label") or v["name"]).replace("_", " ") for v in meta["variables"] if v["type"] == "number" and not v.get("values") and v["name"] not in but}
    if share not in said or not 3 <= len(said) <= 40:
        return None
    every = int(m[1].replace(",", "").lower().replace("k", "000")) if (m := _FOR_EVERY.search(said[share])) else None
    ends = next(v for v in meta["variables"] if v["name"] == share).get("stats") or {}
    if ends.get("min") is None or not (float(ends["min"]) >= 0 and float(ends["max"]) <= (every or 100)) and not meta.get("filter"):
        return None
    try:
        # What the first cases of a long file do not bear out, the rest are not read for.
        if int(meta["rows"]) > 50_000 and _share_in(files.read_window(meta, list(said), 0, 5000), share, said, every) is None:
            return None
        return _share_in(files.read_frame(meta, list(said)), share, said, every)
    except Exception:       # noqa: BLE001 — a suggestion must never stop the guide
        return None


def _share_in(df, share: str, said: dict[str, str], every: int | None) -> tuple[str, str, int | None] | None:
    from .procedures.rate import MEASURED, out_of

    df = df[df[share].notna()]
    given = df[share].to_numpy(float)
    if len(given) < 3 or len(set(given)) < 3 or given.min() < 0 or given.max() > (every or 100):
        return None
    held = [(times, 0.51 / 10 ** next((d for d in range(4) if (given == given.round(d)).all()), 4)) for times in ((every,) if every else (100, 1) if given.max() <= 1 else (100,))]
    held = [(times, near) for times, near in held if given.max() - given.min() > 6 * near]      # told apart by more than their rounding
    counts = {n: x for n in said if n != share and (x := df[n].to_numpy(float, na_value=float("nan"))).min() >= 0 and (x == x.round()).all()}
    for whole, n in counts.items():
        if n.min() <= 0 or not (every or _A_SHARE.search(said[share]) or out_of(said[whole])):
            continue
        for some, e in counts.items():
            for times, near in held if some != whole and not MEASURED.search(said[some]) else ():
                if all((e[:at] <= n[:at]).all() and (abs(times * e[:at] / n[:at] - given[:at]) <= near).all() for at in (3, None)):
                    return some, whole, every
    return None


def a_line_for_each(found: list[dict], files, meta: dict, slots: dict) -> None:
    """The heart rate of eight patients on every round, or the sales of three
    shops each month: one line through them all is of nobody, so the chart has
    a line for each. In order of time each of them comes once, and then all
    of them again, which kinds of thing that happen by chance do not."""
    chart = next((s for s in found if s["procedure"] == "chart"), None)
    series, time = as_list(slots.get("series")), as_list(slots.get("time"))
    if not chart or len(series) != 1 or len(time) != 1:
        return
    rows = int(meta.get("rows") or 0)
    maybe = [v for v in meta["variables"] if v["name"] not in (*series, *time) and v["type"] != "date" and (v["type"] == "text" or v.get("measure") != "scale")
             and 2 <= (v.get("stats") or {}).get("distinct", 0) <= 8 and rows >= 6 * v["stats"]["distinct"] and v["stats"].get("valid", 0) == rows]
    if not maybe:
        return
    d = files.read_frame(meta, [*time, *(v["name"] for v in maybe)]).dropna(subset=time).sort_values(time[0], kind="stable")
    for v in sorted(maybe, key=lambda v: -v["stats"]["distinct"]):
        k = v["stats"]["distinct"]
        rounds = len(d) // k
        codes = d[v["name"]].astype("category").cat.codes.to_numpy()[: rounds * k].reshape(rounds, k)
        whole = sum(len(set(each)) == k for each in codes.tolist())
        if rounds >= (8 if k == 2 else 6) and whole >= 0.9 * rounds:
            said = v.get("label") or v["name"]
            chart["slots"], chart["why"] = {**chart["slots"], "colour": [v["name"]]}, f"Each {said} has readings of its own all the way along, so this draws a line for each."
            return


def out_of_so_many(found: list[dict], files, meta: dict, slots: dict) -> None:
    """Falls each month beside the bed days: a control chart of the rate comes
    first, as more patients have more falls whatever else is true."""
    from .procedures.rate import counts_of, out_of

    named = {v["name"]: str(v.get("label") or v["name"]).strip() for v in meta["variables"]}
    chart = next((s for s in found if s["procedure"] == "control_chart"), None)
    count, time = as_list(slots.get("series")), as_list(slots.get("time"))
    if not chart or len(count) != 1 or count[0] not in named:
        return
    if parts := share_of(files, meta, count[0], time):
        some, whole, every = parts
        chart["slots"], chart["options"] = {**chart["slots"], "series": [some], "base": [whole]}, {**chart["options"], **({} if every else {"kind": "p"})}
        chart["why"] = f"{named[count[0]]} is {named[some]} out of {named[whole]}, and where those are few it moves further by chance alone. This allows for how many there were, and shows whether it has really changed. A control chart."
        found.remove(chart)
        found.insert(0, chart)
        return
    if not counts_of(named[count[0]]):
        return
    of = next((n for n in named if n not in (*count, *time) and out_of(named[n]) and _some_of(files, meta, count[0], n)), None)
    if of and files.read_frame(meta, [of])[of].nunique() > 1:
        chart["slots"] = {**chart["slots"], "base": [of]}
        chart["why"] = f"{named[of]} differs from one time to the next, so this follows {named[count[0]]} for every so many of {named[of]}, and shows whether that has really changed. A control chart."
        found.remove(chart)
        found.insert(0, chart)


_MADE_UP = re.compile(r"(^|[^a-z])(age|ages|sex|gender)($|[^a-z])", re.I)


def mix_differs(files, meta: dict, goal: str, slots: dict) -> dict | None:
    """Rates of places that are not made up alike, in a file that has a row
    for each age: the older place has more deaths whatever else is true."""
    given = set_against(files, meta, goal, slots)
    if not given or given.get("within") or goal not in ("groups", "relate"):
        return None
    base, by = given["base"][0], given["by"][0]
    for v in meta["variables"]:
        said = str(v.get("label") or v["name"]).replace("_", " ")
        if v["name"] in (base, by, *given["events"]) or not _MADE_UP.search(said) or v["type"] == "date" or not 2 <= groups_in(v) <= 40:
            continue
        there = files.read_frame(meta, [base, by, v["name"]]).dropna().pivot_table(index=by, columns=v["name"], values=base, aggfunc="sum", observed=True)
        if there.isna().any().any() or (there <= 0).any().any():
            continue
        share = there.div(there.sum(axis=1), axis=0)
        if (share.max() - share.min()).max() < 0.03:
            continue
        name = {x["name"]: str(x.get("label") or x["name"]) for x in meta["variables"]}
        at = (share.max() - share.min()).idxmax()
        most, least = share[at].idxmax(), share[at].idxmin()
        shown = lambda n, x: str((next(z for z in meta["variables"] if z["name"] == n).get("values") or {}).get(str(int(x)) if isinstance(x, float) and x.is_integer() else str(x), int(x) if isinstance(x, float) and x.is_integer() else x))
        fills = {**{r: as_list(x) for r, x in slots.items()}, "allow": [v["name"]]}
        return {"kind": "mix_differs", "variable": v["name"], "fills": fills, "fix_label": f"Put them on the same mix of {name[v['name']]}",
                "text": f"The groups of {name[by]} are not made up alike: “{shown(v['name'], at)}” is {100 * share[at].max():.0f}% of {name[base]} in {shown(by, most)} and {100 * share[at].min():.0f}% in {shown(by, least)}. "
                        f"That alone can make one rate higher than another. Tally can work out what each rate would be with the same mix of {name[v['name']]}."}
    return None


def _as_it_was(every: int | None) -> dict:
    """The settings that tell a rate as the file has it: for every 1,000, or as a percentage."""
    return {"per": str(every)} if every else {"kind": "once"}


def as_rates(found: list[dict], files, meta: dict, goal: str, slots: dict) -> None:
    """A count beside what it is out of is compared as a rate, first of all."""
    given, alone = set_against(files, meta, goal, slots), as_list(slots.get("vars"))
    if not given and found and goal == "describe" and len(alone) == 1 and not as_list(slots.get("by")) and not meta.get("weight") and (parts := share_of(files, meta, alone[0], [])):
        some, whole = (next(v.get("label") or v["name"] for v in meta["variables"] if v["name"] == n) for n in parts[:2])
        proc = load_all()["rates"]
        found.insert(1, {"procedure": proc.id, "title": proc.title, "slots": {"events": [parts[0]], "base": [parts[1]], "by": []}, "options": _as_it_was(parts[2]), "best": False, "_unweighted": False,
                         "why": f"The one {'rate' if parts[2] else 'share'} for them all, {some} out of {whole}. The average of the {'rates' if parts[2] else 'percentages'} is another figure, as it counts a row with few as much as a row with many."})
    if not given:
        return
    named = {v["name"]: v.get("label") or v["name"] for v in meta["variables"]}
    proc, (e, n, by) = load_all()["rates"], (named[given[r][0]] for r in ("events", "base", "by"))
    share = [x for x in as_list(slots.get("outcome" if goal == "groups" else "vars")) if goal in ("groups", "describe") and x not in (*given["events"], *given["base"])]
    every = share and (parts := share_of(files, meta, share[0], given["by"])) and parts[2]
    several = share and files.read_frame(meta, given["by"])[given["by"][0]].duplicated().any()
    average = f"the average of several {'rates' if every else 'percentages'} takes one of 5 for as good as one of 500" if several else "where those are few it is further out by chance alone"
    why = (f"{named[share[0]]} is {e} out of {n}, and {average}. This compares {e} out of {n} between the groups of {by}, " if share
           else f"The groups of {by} differ in {n}, so the biggest would have the most {e} whatever the rate. This compares {e} for every so many of {n}, ")
    found.insert(0, {"procedure": proc.id, "title": proc.title, "slots": given, "options": _as_it_was(every) if share else {}, "best": False, "_unweighted": False,
                     "why": why + (f"with every group given the same mix of {named[given['within'][0]]}, " if given.get("within") else "") + "and checks whether the rates differ by more than chance would give."})


def same_choices(found: list[dict], files, meta: dict, slots: dict) -> None:
    """Questions answered from one list of choices, such as the shift worked
    on each day, or marked 1 for right and 0 for wrong: one table holds them
    all, before a table and a chart each."""
    from .procedures.grid import MOST_CHOICES

    names = list(dict.fromkeys(as_list(slots.get("vars"))))
    variables = {v["name"]: v for v in meta.get("variables", [])}
    if len(names) < 3 or as_list(slots.get("by")) or not found or found[0]["procedure"] != "frequencies" or any(s["procedure"] == "question_grid" for s in found):
        return
    proc = load_all()["question_grid"]
    first = {"procedure": proc.id, "title": proc.title, "why": "These questions share the same answers, so one table and one chart can hold them all.", "slots": {"vars": names, "by": []}, "options": {}}
    stats = [variables.get(n, {}).get("stats") or {} for n in names]
    if all(variables.get(n, {}).get("type") == "number" for n in names) and all((s.get("min"), s.get("max"), s.get("distinct")) == (0, 1, 2) for s in stats) and len({json.dumps(variables[n].get("values") or {}, sort_keys=True) for n in names}) == 1:
        found.insert(0, {**found[0], **first})
        return
    if any(n not in variables or variables[n]["type"] != "text" or not 3 <= groups_in(variables[n]) <= MOST_CHOICES for n in names):
        return
    try:
        df = files.read_frame(meta, names)
    except Exception:       # noqa: BLE001 — a table each says the same
        return
    given = [set(df[n].dropna().unique()) for n in names]
    every = set().union(*given)
    if len(every) > MOST_CHOICES or any(len(g) < 0.6 * len(every) for g in given) or in_order(tuple(sorted(map(str, every)))):          # Agree to Disagree has to be numbered first (as_one_grid)
        return
    found.insert(0, {**found[0], **first})


STANDARD_ASKED = "If these have a standard to come up to, such as 90% for the checks of an audit, give it here. Leave it empty if there is none."


def yes_or_no_to_each(found: list[dict], files, meta: dict, goal: str, slots: dict) -> None:
    """The checks of an audit or an inspection, each a yes or a no: one table
    with the share of each, before a table and a chart each. Not the boxes of
    one tick all that apply question, which are counted together."""
    from .procedures.standard import MOST, MOST_GROUPS, answers_and_none, the_yes_of

    names = list(dict.fromkeys(as_list(slots.get("vars" if goal == "describe" else "outcome"))))
    by = as_list(slots.get("by" if goal == "describe" else "groups"))
    variables = {v["name"]: v for v in meta.get("variables", [])}
    if not found or found[0]["procedure"] == "multiple_response" or not 3 <= len(names) <= MOST or len(by) > 1 or by and groups_in(variables[by[0]]) > MOST_GROUPS or as_list(slots.get("allow")) or any(n not in variables or variables[n]["type"] == "date" or not 1 <= groups_in(variables[n]) <= 4 for n in names):
        return
    if any(len(set(names) & set(s.get("vars") or [])) > 1 for s in meta.get("sets") or []):
        return
    try:
        df = files.read_frame(meta, names)
    except Exception:       # noqa: BLE001 — a table each says the same
        return
    words: set[str] = set()
    for n in names:
        labels = {str(k): str(w) for k, w in (variables[n].get("values") or {}).items()}
        codes = {float(m) for m in variables[n].get("missing") or [] if isinstance(m, (int, float))}
        words |= {text_key(labels.get(code_key(x), code_key(x))) for x in df[n].dropna().unique() if x not in codes}
    words = answers_and_none(words)[0]
    if len(words) != 2 or words == {"0", "1"} or len(the_yes_of(words)) != 1:
        return
    proc = load_all()["yes_share"]
    others = f", with the groups of {variables[by[0]].get('label') or by[0]} side by side" if by else ""
    first = {**found[0], "procedure": proc.id, "title": proc.title, "slots": {"vars": names, "by": by}, "options": {},
             "why": f"These are all a yes or a no, so one table and one chart can hold them, with the share of yes to each{others}.", "ask": {"option": "target", "text": STANDARD_ASKED, "optional": True}}
    first.pop("refused", None)
    found.insert(0, first)


def which_ones(found: list[dict], files, meta: dict, goal: str, slots: dict) -> None:
    """How many are overdue or at their reorder level is half of it: somebody
    then has to chase them, or order them, and asks which ones."""
    from .procedures.listing import how_to_list

    names, by = as_list(slots.get("vars" if goal == "describe" else "outcome")), as_list(slots.get("by" if goal == "describe" else "groups"))[:2]
    try:
        how = how_to_list(files, meta, names[0], by) if found and len(set(names)) == 1 else None
    except Exception:       # noqa: BLE001 — how many there are still says something
        return
    if not how:
        return
    k, op, proc = how.pop("many"), how.pop("made_by"), load_all()["case_list"]
    # “See the 14 that run out” was pressed for the 14 themselves, and only then for how many of all they are.
    first = goal == "describe" and op == "ends_within"
    found.insert(0 if first else 1, {**{x: y for x, y in found[0].items() if x not in ("refused", "ask")}, **how, "title": proc.title, "best": False,
                     "why": f"{'Names the one' if k == 1 else f'Lists the {k:,}, a line for each'}, so you can see which {'it is' if k == 1 else 'they are'}." if how["options"].get("say") != "no" else
                     f"{'Names the one that is not' if k == 1 else f'Lists the {k:,} that are not, a line for each'}, so you can see which {'it is' if k == 1 else 'they are'}."})


def as_one_grid(files, meta: dict, variables: dict, slots: dict) -> list[dict]:
    """Ten questions answered from Strongly disagree to Strongly agree, as a
    form gives them: ten tables, where one would do once they are numbered."""
    names = [n for n in dict.fromkeys(as_list(slots.get("vars"))) if n in variables]
    these = [variables[n] for n in names]
    if len(names) < 3 or any(v["type"] != "text" or not 3 <= groups_in(v) <= 11 for v in these):
        return []
    found = ratings_in_words(files, meta, these, False)
    if not found or len(as_list(found[0]["fix"].get("vars"))) < len(names):
        return []
    df = files.read_frame(meta, names)
    given = [set(df[n].dropna().unique()) for n in names]
    every = set().union(*given)
    if any(len(g) < 0.6 * len(every) for g in given) or not in_order(tuple(sorted(every))):
        return []
    return [{**found[0], "text": f"These {len(names)} questions share one set of answers, held as words, so each has a table and a chart of its own. Numbered from the lowest up, with the words kept as their labels, one table and one chart can hold them all, with an average for each."}]


_PUT_IN_ORDER = re.compile(r"\brank(ed|ing|s)?\b|\bin order of\b|\bput .{0,40}\bin order\b|\border of (preference|importance|priority)\b", re.I)


def put_in_order(found: list[dict], files, meta: dict, slots: dict, role: str) -> None:
    """Things that people ranked: in nearly every case the answers are 1, 2, 3
    and so on, each of them once. An average of a place says something, and
    "answers tended to be highest" says the opposite of what it seems to."""
    names = list(dict.fromkeys(as_list(slots.get(role))))
    variables = {v["name"]: v for v in meta.get("variables", [])}
    ends = [(variables[n].get("stats") or {}) for n in names if n in variables and variables[n]["type"] == "number"]
    if not found or len(names) < 3 or len(ends) < len(names) or any(not isinstance(s.get("min"), (int, float)) or s["min"] < 1 or s["max"] > len(names) for s in ends) or max(s["max"] for s in ends) < 3:
        return
    try:
        rows = files.read_frame(meta, names).astype("float64").dropna(how="all").to_numpy()
    except Exception:       # noqa: BLE001 — a table each still counts them
        return
    once = [sorted(x for x in r if x == x) for r in rows]
    if len(rows) < 10 or sum(r == list(range(1, len(r) + 1)) for r in once) < 0.9 * len(rows) or sum(len(r) > 2 for r in once) < 0.5 * len(rows):
        return
    proc, by = load_all()["question_grid"], as_list(slots.get("by") or slots.get("groups"))
    found[:] = [s for s in found if s["procedure"] not in ("question_grid", "multiple_response")]
    found.insert(0, {**found[0], "procedure": proc.id, "title": proc.title, "why": "People put these in order, 1 for first, so this gives the average place of each, how often it came first, and whether people agree.", "slots": {"vars": names, "by": by}, "options": {"places": True}})
    found[0].pop("refused", None)


MOST_TOTALS = 60            # other numbers looked at for a total
_NO_PARTS = re.compile(r"%|\b(scores?|marks?|points?|grades?|ratings?|averages?|means?|percent\w*|rates?|index|min(imum)?|max(imum)?)\b", re.I)


def parts_of_a_whole(found: list[dict], files, meta: dict, slots: dict) -> None:
    """Columns that add up to another in every row, such as votes for each
    party beside Total votes: what people ask of those is how much there is
    of each, and what share of it all. The total itself, picked with them,
    is what they are shares of."""
    names = list(dict.fromkeys(as_list(slots.get("vars"))))
    variables = {v["name"]: v for v in meta.get("variables", [])}
    first = next((s for s in found if s["procedure"] == "descriptives"), None)
    if first is None or len(names) < 2 or as_list(slots.get("by")) or design_of_file(meta)["weight"]:
        return
    amount = lambda v: v["type"] == "number" and v.get("measure") == "scale" and not _NO_PARTS.search(f"{v['name']} {v.get('label') or ''}".replace("_", " "))
    if not all(n in variables and amount(variables[n]) for n in names):
        return
    others = [n for n, v in variables.items() if n not in names and amount(v)]
    if len(names) + len(others) > MOST_TOTALS:
        others = [n for n in others if re.search(r"total|all\b", f"{n} {variables[n].get('label') or ''}".replace("_", " "), re.I)][:MOST_TOTALS]
    try:
        df = files.read_frame(meta, [*names, *others]).astype("float64")
    except Exception:       # noqa: BLE001 — the averages stand without it
        return
    if (df[names].min() < 0).any():
        return

    def makes(parts: list[str], whole: str) -> bool:
        rows = df[[*parts, whole]].dropna(subset=[whole])
        rows = rows[rows[whole] != 0]                                   # nought is the sum of any columns left empty
        if rows[whole].nunique() < 3 or (rows[parts].fillna(0) != 0).sum(axis=1).ge(2).sum() < 3 or not (rows[parts].fillna(0) != 0).any().all():
            return False
        gap = (rows[parts].sum(axis=1) - rows[whole]).abs()             # each may be rounded, though never by much of the whole
        return bool((gap <= (0.005 * rows[whole].abs()).clip(upper=0.02 * len(parts))).mean() >= 0.95)
    whole = next((n for n in others if makes(names, n)), None)
    if whole is None and len(names) > 2:
        whole = next((n for n in names if makes([p for p in names if p != n], n)), None)
    if whole is None:
        if any(_AN_ELECTION.search(f"{n} {v.get('label') or ''}".replace("_", " ")) for n, v in variables.items()) and (df[names].fillna(0) % 1 == 0).all().all() and not any(_AN_ELECTION.search(str(variables[n].get("label") or n).replace("_", " ")) for n in names):
            found.remove(first)
            found.insert(0, {**first, "why": "These look to be the votes for each, so this gives how many each had in all, its share of them, and its average.", "options": {**first["options"], "parts": True}})
        return
    parts = [n for n in names if n != whole]
    said = variables[whole].get("label") or whole
    found.remove(first)
    found.insert(0, {**first, "why": f"These add up to {said} in each case, so this gives what each comes to, its share of them all, and its average.",
                     "slots": {**first["slots"], "vars": parts}, "options": {**first["options"], "parts": True}})


def answers_in_columns(found: list[dict], files, meta: dict, names: list[str]) -> bool:
    """A published table of a survey, with a column for men and one for women
    and the answers down the side: each column is shared out between them, so
    its average is the same whatever anybody said."""
    from .procedures.compare import answers_down

    variables, rows = {v["name"]: v for v in meta.get("variables", [])}, int(meta.get("rows") or 0)
    called = next((v for v in variables.values() if v["type"] == "text" and (v.get("stats") or {}).get("distinct") == rows), None)
    if not called or not 2 <= len(names) <= 8 or not 3 <= rows <= 20 or design_of_file(meta)["weight"] or any(n not in variables or variables[n]["type"] != "number" for n in names) or not answers_down(files.read_frame(meta, names), names):
        return False
    found.insert(0, {"procedure": "means", "title": load_all()["means"].title, "why": "Each column is shared out between the answers down the side, so this sets the columns beside each other, answer by answer.", "best": False,
                     "slots": {"vars": names, "by": [called["name"]]}, "options": {"order": "coded"}})
    return True


_IN_FOR_IT = re.compile(r"\b(entry|entries|entrant|competitor|contestant|candidate|applicant|application|team|exhibit|bid|bidder|tender|proposal|nominee|nomination|player|runner|pupil|student)\b", re.I)          # Entry 1 to Entry 36 are in no order that anybody asked after


def one_row_each(found: list[dict], files, meta: dict, slots: dict) -> None:
    """A row for each thing: months are set side by side as they come and not
    from the most to the least, and percentages that share each row out
    (Agree 40, Disagree 60, for each question) are told row by row, as their
    average over the questions says little."""
    from .procedures.compare import shared_out

    names, by = list(dict.fromkeys(as_list(slots.get("vars")))), as_list(slots.get("by"))
    variables = {v["name"]: v for v in meta.get("variables", [])}
    if not {*names, *by} <= variables.keys() or not 2 <= int(meta.get("rows") or 0) <= 60:
        return
    try:
        if by:
            beside = next((s for s in found if s["procedure"] == "means" and s.get("options", {}).get("order") == "mean"), None)
            words = [str(x) for x in files.read_frame(meta, by[:1])[by[0]].dropna().unique()] if beside and variables[by[0]]["type"] == "text" else []
            if beside and variables[by[0]]["type"] != "text" or len(words) > 2 and in_order(tuple(words)) and not _IN_FOR_IT.search(str(variables[by[0]].get("label") or by[0]).replace("_", " ")):
                beside.update(why=beside["why"].replace("from the most to the least", "in their order"), options={**beside["options"], "order": "coded"})
            return
        if answers_in_columns(found, files, meta, names) or len(names) < 3 or design_of_file(meta)["weight"] or any(variables[n]["type"] != "number" for n in names) or any(s["procedure"] == "means" for s in found):
            return
        called = next((v["name"] for v in variables.values() if v["type"] == "text" and (v.get("stats") or {}).get("distinct") == meta["rows"]), None)
        if not called or not shared_out(files.read_frame(meta, names), names):
            return
    except Exception:       # noqa: BLE001 — the averages stand without it
        return
    said = variables[called].get("label") or called
    found.insert(0, {"procedure": "means", "title": load_all()["means"].title, "why": f"These share out each {said} between them, so this sets one {said} beside the next.", "best": False,
                     "slots": {"vars": names, "by": [called]}, "options": {"order": "coded" if in_order(tuple(str(x) for x in files.read_frame(meta, [called])[called])) else "mean"}})


def each_added_up(found: list[dict], meta: dict, slots: dict) -> None:
    """Budget and actual for each heading of an account: what they come to
    and where they part is the question, and not whether the headings differ
    on average by more than chance."""
    from .repeats import WHO

    variables, rows = {v["name"]: v for v in meta.get("variables", [])}, int(meta.get("rows") or 0)
    names = [n for n in dict.fromkeys(as_list(slots.get("measures"))) if n in variables]
    called = [v for v in variables.values() if v["type"] == "text" and (v.get("stats") or {}).get("distinct") == rows]
    if len(called) > 1 and called[0] is next(iter(variables.values())):          # the headings come first, and a column of notes or of (1,650) after them
        called = called[:1]
    if as_list(slots.get("groups")) or not 2 <= len(names) <= 8 or not 2 <= rows <= 40 or design_of_file(meta)["weight"] or len(called) != 1 or any(p.search(f"{called[0]['name']} {called[0].get('label') or ''}".replace("_", " ")) for p in (_SOMEBODY, WHO)):
        return
    if not all(adds_up(variables[n]) or _A_BUDGET.search(n.replace("_", " ")) and variables[n]["type"] == "number" for n in names):
        return
    said = called[0].get("label") or called[0]["name"]
    found.insert(0, {"procedure": "means", "title": load_all()["means"].title, "why": f"There is a row for each {said}, so this sets the figures side by side, with what each adds up to and the gap between them.", "best": False,
                     "slots": {"vars": names, "by": [called[0]["name"]]}, "options": {"total": True}})


_A_BUDGET = re.compile(r"\b(budget(ed)?|actuals?|forecast|planned|target|spen[dt]|outturn|committed)\b", re.I)


def in_seasons(found: list[dict], files, meta: dict, slots: dict) -> None:
    """A season is 12 periods until someone says otherwise, which is right for
    months and wrong for days: the dates say what the periods are. And a short
    series is not carried on for as long again as it has lasted: a forecast
    goes a third as far as the file looks back, up to the usual 12."""
    from .procedures import series

    procs = load_all()
    name = next(iter(as_list(slots.get("series"))), None)
    known = next((v for v in (meta or {}).get("variables", []) if v["name"] == name), None)
    periods = ((known or {}).get("stats") or {}).get("valid") or 0
    for s in found:
        if 8 <= periods < 36 and any(o.id == "horizon" for o in procs[s["procedure"]].options):
            s["options"]["horizon"] = periods // 3

    time = next(iter(as_list(slots.get("time"))), None)
    var = next((v for v in (meta or {}).get("variables", []) if v["name"] == time), None)
    if var is None or not found:
        return
    try:
        col = files.read_frame(meta, [time])[time].dropna()
        unit, season = series.season_by(col, var["type"], var.get("label") or var["name"]) or ("", 0)
    except Exception:       # noqa: BLE001 — a season not worked out is one the person can set
        return
    for s in found:
        if unit and any(o.id == "period" for o in procs[s["procedure"]].options):
            s["options"]["period"] = season
            if unit in (*series.THROUGH_THE_DAY, "reading") and 12 < season <= 60 and periods >= 3 * season and any(o.id == "horizon" for o in procs[s["procedure"]].options):
                s["options"]["horizon"] = season            # tomorrow, and not only its morning


_TO_AVERAGE = re.compile(r"%|°|[µμumn]?g\s?(/|per )\s?(m³|m3|m\^3|d?l|ml|kg)(?![a-z])|\b(ppb|no2|nox|pm10|pm2\.?5|ozone|noise|db|concentration|temp(erature)?s?|t ?(?:max|min|mean|avg)|deg(?:rees)? ?[cf]|celsius|fahrenheit|humidity|rh|pressure|speed|pace|price|unit cost|response|avg|median|aht|asa|(handl(e|ing)|hold|answer) time|cadence|heart ?rate|hr|pulse|resps?|respirat\w+( rate)?|sp ?o2|o2 sats?|sats|news ?2?|gcs|coma|bpm|spm|rpe|ctr|cpc|cpm|cpa|roas|aov|nps|csat|wait(ing|s)?|delays?|turnaround|duration|time (?:from|to|until|between)|(?:hours|days|minutes) to|level|weight|height|age|bmi|bp|ph|ppm|satisfaction|ratings?|stars?|scores?|confidence|mood|quality|balance|salary|wage)\b", re.I)


def few_of_them(v: dict) -> bool:
    """Whether a number with few values is of so many things, such as goals,
    children or falls, and not an answer on a scale: it starts from none, and
    is neither named, asked nor called a score."""
    stats, said = v.get("stats") or {}, f"{v['name']}\n{v.get('label') or ''}".replace("_", " ")
    return v["type"] == "number" and not v.get("values") and not v.get("decimals") and stats.get("min") == 0 and stats.get("max") != 10 and not _TO_AVERAGE.search(said) and not a_question(v.get("label") or "")


def to_average(v: dict) -> bool:
    """Whether the numbers of a variable are plainly ones to average, not to
    add up: a rating, a score, a temperature or a price."""
    said = f"{v['name']}\n{v.get('label') or ''}".replace("_", " ")
    return not adds_up(v) and not a_count(said) and bool(v.get("measure") == "ordinal" or _TO_AVERAGE.search(said) or _NO_PARTS.search(said))


def one_a_time(meta: dict, slots: dict) -> bool:
    """Whether a description is of one figure for each year or each date, which is a line and nothing to compare."""
    variables = {v["name"]: v for v in meta["variables"]}
    vs, by = ([variables[n] for n in as_list(slots.get(r)) if n in variables] for r in ("vars", "by"))
    if len(vs) != 1 or len(by) != 1 or vs[0]["type"] != "number":
        return False
    from .quality import ID_NAME

    rows, count = int(meta.get("rows") or 0), lambda v: (v.get("stats") or {}).get("distinct", 0)
    if not FEW_PERIODS < count(by[0]) == rows or not (by[0]["type"] == "date" or years_of(by)):
        return False
    # A list of people with the day each started has a figure for each date too, and is no series.
    # Rows counted from 1, as many programs write beside whatever they export, say nothing of that.
    known_by = lambda v: v["type"] == "text" or (v.get("stats") or {}).get("min") not in (0, 1) and (ID_NAME.search(v["name"]) or _KNOWN_BY.search(v["name"].replace("_", " ").rstrip("?:. ")))
    return not any(count(v) == rows and known_by(v) for v in variables.values() if v not in (*vs, *by))


def along_the_years(found: list[dict], files, meta: dict, slots: dict) -> None:
    """A measure for each year is a line before it is anything else, with one
    for each place where the file holds a series of each."""
    from .procedures.chart import MOST_COLOURS

    variables = {v["name"]: v for v in meta["variables"]}
    vs, by = as_list(slots.get("vars")), as_list(slots.get("by"))
    if len(vs) != 1 or len(by) != 1 or not {*vs, *by} <= variables.keys() or not (years_of([variables[by[0]]]) or one_a_time(meta, slots)):
        return
    v, when = variables[vs[0]], variables[by[0]]
    rows, count = int(meta.get("rows") or 0), lambda x: (x.get("stats") or {}).get("distinct", 0)
    if v["type"] != "number" or v.get("measure") != "scale" or count(when) <= FEW_PERIODS or adds_up(v) and count(when) < rows:
        return
    try:
        each = next((x for x in variables.values() if x["type"] == "text" and 2 <= count(x) <= rows / FEW_PERIODS and count(when) < rows and _one_each(files, meta, x["name"], v["name"], when["name"])), None)
    except Exception:       # noqa: BLE001 — looking must never stop the guide
        each = None
    if waves(when) and not each and count(when) < rows and count(when) <= 12:           # the waves of a survey, with many people in each
        return
    crowd, each = (each, None) if each and count(each) > MOST_COLOURS else (None, each)
    what, year = (x.get("label") or x["name"] for x in (v, when))
    said = f"A line for each {each.get('label') or each['name']}" if each else "A line" if count(when) == rows else "A line of the average"
    adds = when["type"] == "date" and not each and adds_up(v)
    if adds:
        said = "A line of what it added up to"
    found.insert(0, {"procedure": "chart", "title": load_all()["chart"].title, "why": f"{said} shows how {what} went from one {year} to the next."
                     + (f" To see a line for each {crowd.get('label') or crowd['name']} instead, keep up to {MOST_COLOURS} of them with Select cases first." if crowd else ""), "best": False, "_unweighted": False,
                     "slots": {"show": vs, "along": by, "colour": [each["name"]] if each else []}, "options": {"kind": "line", **({"figure": "total"} if adds else {})}})


def _one_each(files, meta: dict, of: str, name: str, time: str) -> bool:
    """Whether the file holds a series for each place, or the like: no more than one row for each of them in a period."""
    from . import repeats

    d = repeats.in_use(files, meta, [of, name, time]).dropna(subset=[of, name, time])
    return len(d) > 0 and not d.duplicated([of, time]).any()


def diluted_first(files, meta: dict, slots: dict) -> dict | None:
    """The colonies on plates of samples diluted by different amounts, chosen
    as they are: 40 at a thousandth is more than 200 at a hundredth."""
    chosen = {n for names in slots.values() for n in as_list(names)}
    if not any(worked_out.is_a_plate_count(v) for v in meta["variables"] if v["name"] in chosen):
        return None
    plates = worked_out.diluted_counts(lambda names: files.read_frame(meta, names), meta["variables"])
    if not plates or plates["count"] not in chosen or plates["dilution"] in chosen:
        return None
    from .transforms import free_name

    info = {v["name"]: v for v in meta["variables"]}
    count, dilution = (info[plates[k]].get("label") or plates[k] for k in ("count", "dilution"))
    into = free_name("CFU_per_ml", info)
    return {"kind": "diluted_counts", "text": f"{count} is what was on each plate, and {dilution} says the samples were diluted by different amounts first, so 40 on one plate can stand for more than 200 on another. "
                                               f"Tally can multiply each count up by its dilution{', and divide it by the volume plated,' if plates.get('volume') else ''} and use that. Plates with fewer than 30 or more than 300 are left out.",
            "fills": {r: [into if n == plates["count"] else n for n in as_list(names)] for r, names in slots.items() if plates["count"] in as_list(names)},
            "fix": {"op": "undilute", **plates, "into": into}, "fix_label": "Work out the colonies per ml" if plates.get("volume") else "Multiply each count by its dilution"}


def _at_no_set_time(when) -> str:
    """"day" for a till's sales, each at a minute of its own, on eight days or
    more ("hour" for fewer days), and "" for readings taken on the hour, or
    for days with no time of day."""
    days, times = when.dt.normalize(), when.sort_values()
    if not (when != days).any():
        return ""
    apart = times.diff().dropna()
    if len(when) < 1.5 * days.nunique():            # a review whenever somebody wrote one, and not a reading taken each morning
        secs = apart.dt.total_seconds()
        return "day" if len(when) >= 30 and len(when) == when.nunique() and secs.std() > 0.6 * secs.mean() and (secs % 3600 != 0).mean() > 0.5 else ""
    if len(when) > 1.5 * when.nunique() or (apart == apart.mode().iloc[0]).mean() > 0.4:             # a few sensors on the hour, or one
        return ""
    return "day" if days.nunique() >= 8 else "hour" if when.dt.floor("h").nunique() >= 8 else ""


def _how_often(when, by_the_clock: str = "") -> str:
    """Visits and sales come on any day, so what goes up and down is a week or
    a month of them. "" where each date is a period already."""
    import pandas as pd

    days = pd.Series(pd.to_datetime(when).dt.normalize().unique()).sort_values()
    span, apart = (days.max() - days.min()).days, days.diff().dt.days.dropna()
    every = "month" if span >= 8 * 30 else "week" if span >= 8 * 7 else by_the_clock
    if every in ("month", "week") and (apart.median() >= (28 if every == "month" else 7) or (apart == 7).mean() > 0.8):
        return ""                                   # one date a week, a month or a quarter already: those are the periods, and any between would be made up
    return every


def how_many_each(files, meta: dict, variables: dict[str, dict], slots: dict) -> dict | None:
    """A list of leavers, calls or complaints, with the day of each and
    nothing to add up: how many there were each month is the series."""
    import pandas as pd

    from . import repeats
    from .transforms import count_name

    series, time = as_list(slots.get("series")), as_list(slots.get("time"))
    if len(series) > 1 or len(time) > 1 or any(n not in variables for n in series + time):
        return None
    name = series[0] if series else ""
    when = time[0] if time else name if name and variables[name]["type"] == "date" else ""
    if not when or name and name != when and not (variables[name]["type"] in ("text", "number") and case_number(variables[name], "outcome", "series")):
        return None
    said = {n: variables[n].get("label") or n for n in (name, when) if n}
    try:
        d = repeats.in_use(files, meta, [when]).dropna(subset=[when])
        periods = int(d[when].nunique())
        dated = variables[when]["type"] == "date"
        by_the_clock = _at_no_set_time(pd.to_datetime(d[when])) if dated else ""
        every = _how_often(d[when], by_the_clock or ("day" if periods < len(d) else "")) if dated and periods >= FEW_PERIODS else ""
        rows = int(d[when].value_counts().iloc[0])
        if d[when].value_counts().nunique() == 1 and (not dated or (pd.Series(d[when].unique()).sort_values().diff().dropna().dt.days == 1).mean() > 0.9):
            every, periods = "", len(d)             # as many for each, every day or every year: a table of readings, and no list of what happened
    except Exception:       # noqa: BLE001 — a caution must never stop the guide
        return None
    if periods < FEW_PERIODS or periods == len(d) and not every:
        return {"kind": "nothing_to_count", "variable": when, "text": f"There {'is one row' if rows == 1 else f'are {rows:,} rows'} for each {said[when]}, so there is nothing to count. Choose what was measured under “The series”."} if not name and periods >= FEW_PERIODS else None
    each = every or f"value of {said[when]}"
    why = f"{said[name]} is a date, and a series has a number for each {each}." if name == when else f"{said[name]} tells one row from another, and has nothing to add up." if name else "Nothing is chosen under “The series”."
    return {"kind": "how_many_each", "variable": when,
            "text": f"{why} How many rows there were for each {each} is a series. Tally can count them in a new file, and leave this one as it is."
                    + (f" The first {every} and the last may be cut short by where the dates begin and end." if every else ""),
            "fix": {"op": "aggregate", "by": [when], "measures": [], **({"every": every} if every else {})}, "fills": {"series": count_name([when]), "time": when},
            "fix_label": f"Count the rows for each {each}"[:80]}


def several_a_period(files, meta: dict, variables: dict[str, dict], slots: dict) -> dict | None:
    """A series with more than one row for a period, such as a line for each
    branch each month: one press adds them up, or averages them."""
    import pandas as pd

    from . import repeats

    name, time = (next(iter(as_list(slots.get(r))), None) for r in ("series", "time"))
    if name not in variables or time not in variables or name == time or variables[name]["type"] == "date" or variables[name]["type"] == "text" and not 2 <= groups_in(variables[name]) <= 20:
        return None
    try:
        d = repeats.in_use(files, meta, [name, time]).dropna(subset=[name, time])
        periods = int(d[time].nunique())
    except Exception:       # noqa: BLE001 — a caution must never stop the guide
        return None
    by_the_clock = _at_no_set_time(pd.to_datetime(d[time])) if variables[time]["type"] == "date" else ""
    if variables[name]["type"] == "text" and periods == len(d) and not by_the_clock and variables[time]["type"] == "date":                # words are no series, however evenly they came
        days = pd.to_datetime(d[time]).dt.normalize()
        by_the_clock = "day" if (days.max() - days.min()).days >= 8 * 7 or days.nunique() >= 8 and periods >= 5 * days.nunique() else ""
    if periods == len(d) and not by_the_clock or periods < FEW_PERIODS:
        return None
    what, when = (variables[n].get("label") or n for n in (name, time))
    every = _how_often(d[time], by_the_clock) if variables[time]["type"] == "date" else ""
    if variables[name]["type"] == "text":
        return _answers_over_time(meta, variables, name, time, d, every, periods)
    one = lambda fn: {"fix": {"op": "aggregate", "by": [time], "measures": [{"var": name, "fn": fn}], **({"every": every} if every else {})}, "fills": {"series": f"{name}_{fn}", "time": time}}
    rows = f"There are {len(d):,} rows at {periods:,} different times, and a series has one figure for each {every}" if every and by_the_clock else f"There are {len(d):,} rows on {periods:,} different days, and a series has one figure for each {every}" if every else f"There are {len(d):,} rows for {periods:,} different values of {when}, and a series has one figure for each"
    of = f" for each {every}" if every else ""
    ways = [{**one("sum"), "fix_label": f"Add up {what}{of}"}, {**one("mean"), "fix_label": f"Average {what}{of}"}]
    each = None if every else next((v for v in variables.values() if v["type"] == "text" and 2 <= (v.get("stats") or {}).get("distinct", 0) <= len(d) / FEW_PERIODS and (v.get("stats") or {}).get("valid", 0) >= 0.9 * len(d) and _one_each(files, meta, v["name"], name, time)), None)
    if to_average(variables[name]) or each and not adds_up(variables[name]):
        ways.reverse()
    if (kinds := several_kinds(files, meta, "describe", variables, {"vars": [name]})) and not adds_up(variables[name]):          # haemoglobin and potassium, or rent and income
        kind = variables[kinds["variable"]]
        said, apart = kind.get("label") or kind["name"], kinds["text"].split(" One average")[0]
        if not every and _one_each(files, meta, kind["name"], name, time):
            fix, made = repeats.laid_out(files, meta, variables, time, kind["name"], [name])
            return {"kind": "several_kinds", "variable": kind["name"], "text": f"{apart} Each has a series of its own. Tally can make a column for each in a new file, and leave this one as it is.",
                    "fix": fix, "fills": {"series": made[name][0], "time": time}, "fix_label": f"Make a column for each {said}"}
        return {"kind": "several_kinds", "variable": kind["name"], "text": f"{apart} Each has a series of its own. Average each by itself first, in a new file, and it can then have a column to itself.",
                **one("mean"), "fix": {**one("mean")["fix"], "by": [time, kind["name"]]}, "fix_label": f"Average {what} for each {f'{every} and ' if every else ''}{said}"}
    parts = not (to_average(variables[name]) and _A_SHARE.search(f"{name} {what}".replace("_", " ")))          # 41% and 44% never make 85%
    return {"kind": "several_a_period", "variable": time, "text": f"{rows}. " + ("Add them up where they are parts of a whole, such as sales in each shop. Average them where they are not, such as a score or a price. Either makes a new file, and leaves this one as it is."
                                                                                if parts else "Their average makes a new file, and leaves this one as it is.")
                                                                  + (f" Or look at one {each.get('label') or each['name']} at a time, as each has a series of its own: keep only its rows with Select cases." if each else "")
                                                                  + (f" The first {every} and the last may be cut short by where the dates begin and end." if every else ""),
            **ways[0], **({"or": ways[1]} if parts else {})}


def _answers_over_time(meta: dict, variables: dict[str, dict], name: str, time: str, d, every: str, periods: int) -> dict:
    """What came of each search, over a month of them: words are no series, and
    the percentage of them that ended one way each day is."""
    from .repeats import THE_GOOD_ONE
    from .transforms import aggregate_measure, count_name

    answers = d[name].value_counts().index.tolist()
    first = next((a for a in answers if THE_GOOD_ONE.fullmatch(str(a).strip())), answers[0]) if len(answers) == 2 else answers[0]
    shares, taken, made = [{"var": name, "fn": "share", "is": a} for a in [first, *(a for a in answers if a != first)][:1 if len(answers) == 2 else 6]], {time, count_name([time])}, []
    for m in shares:
        made.append(aggregate_measure(meta, variables, m, {*taken, *made})[2])
    what, when = (variables[n].get("label") or n for n in (name, time))
    each = every or f"value of {when}"
    return {"kind": "answers_over_time", "variable": name,
            "text": f"{what} holds answers in words, and a series has a number for each {each}. The percentage of the rows there with each answer is one. "
                    f"Tally can work {'it' if len(shares) == 1 else 'them'} out in a new file, with how many rows there were, and leave this one as it is."
                    + (f" It holds {len(answers)} different answers, so the six commonest are taken." if len(answers) > 6 else "")
                    + (f" With about {_plain(len(d) / periods)} rows for each, a percentage goes up and down by chance." if not every and len(d) < 10 * periods else ""),
            "fix": {"op": "aggregate", "by": [time], "measures": shares, **({"every": every} if every else {})}, "fills": {"series": made[0], "time": time},
            "fix_label": f"Work out the % of “{str(first)[:30]}”" if len(shares) == 1 else f"Work out the % for each {each}"}


def periods_left_out(files, meta: dict, variables: dict[str, dict], slots: dict) -> dict | None:
    """A series that skips days, months or hours: a season slips at every
    gap, so one press fills them in, in a copy."""
    from . import repeats
    from .procedures.series import left_out, shut_on, written

    name, time = (next(iter(as_list(slots.get(r))), None) for r in ("series", "time"))
    if name not in variables or time not in variables or variables[time]["type"] == "number" or variables[name]["type"] != "number":
        return None
    try:
        d = repeats.in_use(files, meta, [name, time]).dropna(subset=[name, time])
        found = left_out(d[time])
    except Exception:       # noqa: BLE001 — a caution must never stop the guide
        return None
    if not found or not found[1] or len(found[1]) > len(d) / 4:             # past that, too much of the series would be made up
        return None
    unit, n = found[0], len(found[1])
    what, it, last = variables[name].get("label") or name, "it" if n == 1 else "them", found[1][-1]
    said = written(d[time])[1](last) if variables[time]["type"] == "text" else f"{last.day} {last:%B %Y}" + ("" if last == last.normalize() else f"{last:, %H:%M}")
    shut = shut_on(d[time] if variables[time]["type"] == "date" else written(d[time])[0]) if unit == "day" else ""
    one = lambda how: {"fix": {"op": "fill_periods", "time": time, "vars": [name], "how": how}, "fills": {"series": name, "time": time}}
    return {"kind": "periods_left_out", "variable": time,
            "text": f"{f'Leaving out {shut}, there' if shut else 'There'} is a figure for every {unit} but {'one' if n == 1 else f'{n:,}'}, {'' if n == 1 else 'the last of them '}{said}, and each gap moves the season along a place. "
                    f"Fill {it} in from the figures either side where there was something to measure, such as a price or a temperature, or use 0 where nothing happened, such as no sales. "
                    "Either makes a copy that says which were filled in.",
            **one("between"), "fix_label": "Fill in from either side", "or": {**one("nought"), "fix_label": "Use 0"}}


FEW_PERIODS = 4                 # fewer, and there is no series to speak of


def ticks_of_one_answer(files, meta: dict, roles: list[dict], variables: dict[str, dict], slots: dict) -> dict | None:
    """region_north, region_south and region_east chosen together, of which
    everybody has one: a single variable says it, and a model takes no other."""
    from . import one_choice

    for r in roles:
        given = as_list(slots.get(r["id"]))
        two = [v for n, v in variables.items() if n in given and v["type"] != "date" and groups_in(v) <= 2]
        if len(two) < 2:
            continue
        try:
            frame = files.read_frame(meta, [v["name"] for v in two])
            found = one_choice.spread(two, {v["name"]: one_choice.glance(frame[v["name"]], v) for v in two}, len(frame), lambda n: frame[n])  # noqa: B023 (used in this turn only)
            if not found:
                continue
            _, names = found[0]
            there = one_choice.said_already(list(variables.values()), names, lambda n: files.read_frame(meta, [n])[n])
            made = there or next(iter(one_choice.one_choice(copy.deepcopy(meta), frame, {"vars": names})["known"]))
        except Exception:       # noqa: BLE001 — a caution must never stop the guide
            continue
        fills = list(dict.fromkeys(made if g in names else g for g in given))
        said = [variables[n].get("label") or n for n in names]
        who = "hardly anybody" if one_choice.with_two(two, names, lambda n: frame[n]) else "nobody"  # noqa: B023 (used in this turn only)
        return {"kind": "one_choice", "variable": names[0],
                "text": f"{', '.join(said[:3]) + ' and so on' if len(said) > 3 else ', '.join(said[:-1]) + ' and ' + said[-1]} are the answers to one question, and {who} has more than one of them. "
                        + (f"{variables[there].get('label') or there} says the same in one variable" if there else "One variable can say which")
                        + (", and a model can work out the part each answer plays from that, which it cannot from all of these together." if r["id"] == "predictors" else ", so that one table or test covers them all."),
                **({} if there else {"fix": {"op": "one_choice", "vars": names}}), "fix_label": f"Use {variables[there].get('label') or there}" if there else "Put them together as one variable",
                "fills": {r["id"]: fills}}
    return None


def from_a_register(files, meta: dict, roles: list[dict], variables: dict[str, dict], slots: dict) -> dict | None:
    """A day of a register, chosen where how often each person came is
    what can be compared or set beside anything else."""
    from . import register
    from .transforms import free_name

    try:
        marks = set(register.heads(list(variables.values())))
        if not marks & {n for given in slots.values() for n in as_list(given)}:
            return None
        frame = files.read_frame(meta)
        found = register.finding(lambda n: frame[n], len(frame), list(variables.values()))
    except Exception:       # noqa: BLE001 — a caution must never stop the guide
        return None
    if not found:
        return None
    there = next((n for n, v in variables.items() if v.get("label") == register.RATE), None)
    if found["done"] and not there:
        return None
    use, days = there or free_name("Attendance", list(variables)), set(found["names"])
    chosen = next(n for r in roles for n in as_list(slots.get(r["id"])) if n in days)
    return {"kind": "a_register", "variable": chosen,
            "text": f"{variables[chosen].get('label') or chosen} is one {found['word']} of a register. How often each person came, over all {len(found['names'])}, is a number that can be averaged, compared between groups and set beside anything else here.",
            **({} if there else {"fix": {"op": "attendance"}}), "fix_label": "Use Attendance" if there else "Work out how often each came",
            "fills": {r["id"]: list(dict.fromkeys(use if n in days else n for n in given)) for r in roles if set(given := as_list(slots.get(r["id"]))) & days}}


def several_in_a_cell(files, meta: dict, roles: list[dict], variables: dict[str, dict], slots: dict) -> dict | None:
    """A question where people could tick several, kept as "R, SPSS" in one
    cell as a form's download has it: one press gives each answer a variable
    of its own, and the guide goes on with those."""
    from . import placed, ticks

    for r in roles:
        given = list(dict.fromkeys(as_list(slots.get(r["id"]))))
        for n in given:
            v = variables.get(n)
            if not v or v["type"] != "text" or groups_in(v) < 4:
                continue
            try:
                frame = files.read_frame(meta, [n])
                cells = frame[n].dropna().astype(str).str.strip().value_counts()
                cells = cells[cells.index != ""]
                if placed.in_an_order(list(cells.index), [int(x) for x in cells]):
                    if r["id"] in GROUP_ROLES:
                        continue
                    made = placed.made_already(n, v, list(variables.values())) or list(ticks.split_answers(copy.deepcopy(meta), frame, {"vars": [n]})["known"])
                    many, there = r.get("max") is None, made[0] in variables
                    return {"kind": "order_in_a_cell", "variable": n,
                            "text": f"{f'“{v['label']}”' if v.get('label') else n} holds the order each person put things in, all in one cell, so every order counts as an answer of its own. With the place that each thing was given, Tally can say what came first and how far people agree.",
                            **({} if there else {"fix": {"op": "split_answers", "vars": [n]}}), "fix_label": "Use the places made from it" if there else "Give each thing its place",
                            "fills": {r["id"]: [x for g in given for x in (made if g == n else [g])] if many else [made[0] if g == n else g for g in given]}}
                if held := ticks.so_many(list(cells.index)):
                    if r["id"] in GROUP_ROLES:
                        continue                        # 2 adults, 1 child is a kind of household to go by
                    made = ticks.split_answers(copy.deepcopy(meta), frame, {"vars": [n]})["known"]
                    each, many = list(made), r.get("max") is None
                    have = {x.get("label"): x["name"] for x in variables.values() if x["type"] == "number"}
                    if there := all(k["label"] in have for k in made.values()):                 # made already, by the data check
                        each = [have[k["label"]] for k in made.values()]
                    return {"kind": "counted_in_words", "variable": n,
                            "text": f"{v.get('label') or n} says how many there are of several things in one cell, such as “{next(c for c, h in held[0].items() if len(h) > 1)}”, so it cannot be averaged. "
                                    + ("The numbers made from it can." if there else "With a number for each, and one for all of them together, it can." if many else "With a number for each, it can. Tally starts with how many there are in all, and the others are under Variables."),
                            **({} if there else {"fix": {"op": "split_answers", "vars": [n]}}), "fix_label": "Use the numbers made from it" if there else "Make a number for each",
                            "fills": {r["id"]: [x for g in given for x in (each if g == n else [g])] if many else [each[-1] if g == n else g for g in given]}}
                between = ticks.separator_in(list(cells.index), [int(x) for x in cells])
                if between is None:
                    continue
                if there := ticks.made_already(meta, v):
                    each, frame, labels = there, files.read_frame(meta, there), {x: variables[x].get("label") or x for x in there}
                else:
                    made = ticks.split_answers(copy.deepcopy(meta), frame, {"vars": [n]})
                    each, frame, labels = list(made["known"]), made["df"], {x: k["label"] for x, k in made["known"].items()}
                shown = next(c for c, apart in zip(cells.index, ticks.split_cells(list(cells.index), between)) if len(apart) > 1)
            except Exception:       # noqa: BLE001 — a caution must never stop the guide
                continue
            many = r.get("max") is None and r["id"] not in GROUP_ROLES
            often = max(each, key=lambda x: frame[x].sum())
            return {"kind": "several_in_a_cell", "variable": n,
                    "text": f"{f'“{v['label']}”' if v.get('label') else n} is a question where people gave several answers, and each cell holds all of one person's, such as “{shown}”. As it is, every mix counts as an answer of its own. "
                            + ("The variables made from it, one for each answer, count how many gave each." if there and many else
                               "With a variable for each answer, Tally counts how many gave each." if many else
                               f"With a variable for each answer you can go by one of them. Tally starts with the commonest, “{labels[often]}”, and the others are under Variables."),
                    **({} if there else {"fix": {"op": "split_answers", "vars": [n]}}), "fix_label": "Use the answers made from it" if there else "Give each answer its own variable",
                    "fills": {r["id"]: [x for g in given for x in (each if g == n else [g])] if many else [often if g == n else g for g in given]}}
    return None


def _numbers_with_ends(files, meta: dict, v: dict) -> bool:
    """0 - Not at all likely, 1, 2 and so on to 10 - Extremely likely, as SurveyMonkey hands them out: numbers to anybody."""
    if v["type"] != "text" or not 5 <= groups_in(v) <= 12:
        return False
    said = [str(a).strip() for a in files.read_frame(meta, [v["name"]])[v["name"]].dropna().unique()]
    return sum(a.isdigit() for a in said) >= len(said) / 2 and sum(not re.match(r"\d{1,2}\b", a) for a in said) < 2                # and Don't know


def studies_to_pool(meta: dict) -> list[dict]:
    """A file with a row for each study, before there is an effect of each to pool."""
    from . import quality

    return [{"kind": "studies", "text": f["detail"], "fix": {"op": f["fix"]["op"], **f["fix"]["args"]}, "fix_label": f["fix"]["label"]} for f in quality._studies(meta or {}, (meta or {}).get("variables", []))]


_BLOCK = re.compile(r"\b(blocks?|reps?|replicates?|repl|batch|bench|tray|strip|litter|run day)\b", re.I)


def is_a_block(v: dict) -> bool:
    """Block 1 to 4, or Rep: numbered, and no more in an order than the strips of a field are."""
    return bool(_BLOCK.search(f"{v['name']} {v.get('label') or ''}".replace("_", " "))) and 2 <= groups_in(v) <= 20


def laid_in_blocks(files, meta: dict, variables: dict[str, dict], slots: dict) -> dict | None:
    """A field trial or a day's work at each bench: every block has each of the
    groups as often as the next. Left out, what one block has over another is
    taken for chance, and hides a difference that is there."""
    outcome, groups = ([n for n in dict.fromkeys(as_list(slots.get(r))) if n in variables] for r in ("outcome", "groups"))
    if as_list(slots.get("allow")) or not outcome or not 1 <= len(groups) <= 2 or variables[outcome[0]]["type"] != "number" or int(meta.get("rows") or 0) > 5000 \
            or not all(2 <= groups_in(variables[g]) <= 50 for g in groups) or any(is_a_block(variables[g]) for g in groups):
        return None
    for b in (v for n, v in variables.items() if n not in (*outcome, *groups) and v["type"] != "date" and is_a_block(v)):
        d = files.read_frame(meta, [b["name"], *groups]).dropna()
        each = d.groupby([b["name"], *groups], observed=True).size()
        cells = d[b["name"]].nunique() * d.drop_duplicates(groups).shape[0]
        if len(each) != cells or each.min() != each.max() or len(d) < 8:
            continue
        said, of = (v.get("label") or v["name"] for v in (b, variables[groups[0]]))
        sure = re.search(r"block", f"{b['name']} {said} {d[b['name']].iloc[0]}", re.I)               # Rep 1 to 3 may be blocks, and may be only which reading it was
        if not sure and groups_in(b) < 3:
            continue
        every = f"every mix of {in_a_line([variables[g].get('label') or g for g in groups])}" if len(groups) > 1 else f"every group of {of}"
        return {"kind": "in_blocks", "variable": b["name"], "fills": {"allow": [b["name"]]}, "fix_label": f"Hold {said} steady",
                "text": f"Each {said} has {every} in it, as a trial laid out in blocks does. {'One' if sure else 'If that is what they are, one'} may do better than the next whatever it was given, "
                        "and the test takes that for chance, which can hide a difference that is there."}
    return None


# What a figure can be of, where a file has a row for each: times at 50 m and at 200 m, or glucose and cholesterol under Result
OF_A_KIND = re.compile(r"\b(events?|distance|stroke|tests?|analytes?|assay|measures?|metrics?|parameters?|indicators?|variables?|units?|products?|items?|sizes?|species|breed|crop|pollutants?|currency|course|discipline|kind|type|category|model|targets?|genes?|markers?|metabolites?|compounds?|elements?|determinands?|determinants?|substances?|chemicals?|nutrients?|proteins?|antibod(?:y|ies))\b", re.I)


def several_kinds(files, meta: dict, goal: str, variables: dict[str, dict], slots: dict) -> dict | None:
    """Swimmers' times at three distances in one column: which distance it
    was says nearly all of what a time is, so an average of them all is of
    nothing, and a club that swam more long races looks slow."""
    import numpy as np

    from .quality import ID_NAME

    groups = goal == "groups"
    of, by = ([n for n in dict.fromkeys(as_list(slots.get(r))) if n in variables] for r in (("outcome", "groups") if groups else ("vars", "by")))
    if len(of) != 1 or bool(by) != groups or len(by) > 2 or as_list(slots.get("allow")) or variables[of[0]]["type"] != "number" or variables[of[0]].get("measure") != "scale" \
            or ID_NAME.search(of[0]) or re.fullmatch(r"row (no|num|number)", str(variables[of[0]].get("label") or of[0]).replace("_", " "), re.I) or int(meta.get("rows") or 0) < 20:
        return None
    best = None
    may = [v for v in variables.values() if v["name"] not in (*of, *by) and v["type"] != "date" and v.get("measure") != "scale" and 2 <= groups_in(v) <= 30
           and OF_A_KIND.search(f"{v['name']} {v.get('label') or ''}".replace("_", " "))]
    if len(may) > 1 and (rows := int(meta["rows"])) > 50_000:            # a look at a few places in a long file says which are worth reading whole
        import pandas as pd

        some = pd.concat([files.read_window(meta, [of[0], *(v["name"] for v in may)], at, 4000) for at in range(0, rows - 3999, (rows - 4000) // 5)])
        y = some[of[0]].astype("float64")
        left = {v["name"]: float(((y - y.groupby(some[v["name"]], observed=True).transform("mean")) ** 2).sum()) for v in may}
        whole = float(((y - y.mean()) ** 2).sum())
        may = [v for v in may if left[v["name"]] <= 0.35 * whole]
    for v in may:
        d = files.read_frame(meta, [of[0], v["name"], *by]).dropna()
        y, each = d[of[0]].astype("float64"), d.groupby(v["name"], observed=True)[of[0]]
        if each.ngroups < 2 or each.size().min() < 5 or not y.var():
            continue
        if any(d.groupby(b, observed=True)[v["name"]].nunique().min() < 2 or d.groupby(v["name"], observed=True)[b].nunique().min() < 2 for b in by):
            continue                    # each group has one kind of its own, and there is nothing to hold steady
        share = 1 - float(((y - each.transform("mean")) ** 2).sum() / ((y - y.mean()) ** 2).sum())
        if share < 0.8 and y.min() > 0 and each.mean().max() > 3 * each.mean().min():              # ammonia about 0.05 and nitrate anywhere from 1 to 30 are told apart by how many times the one is the other
            y = np.log(y)
            share = 1 - float(((y - y.groupby(d[v["name"]], observed=True).transform("mean")) ** 2).sum() / ((y - y.mean()) ** 2).sum())
        if share >= 0.8 and (best is None or share > best[0]):
            best = (share, v, each.mean().sort_values())
    if best is None:
        return None
    _, v, means = best
    name, what = (x.get("label") or x["name"] for x in (v, variables[of[0]]))
    shown = lambda x: str((v.get("values") or {}).get(_code(x), _code(x)))
    apart = f"Which {name} it is decides most of {what}: it averages {_plain(means.iloc[0])} for “{shown(means.index[0])}” and {_plain(means.iloc[-1])} for “{shown(means.index[-1])}”."
    if not groups:
        return {"kind": "several_kinds", "variable": v["name"], "fills": {"by": [v["name"]]}, "fix_label": f"Describe each {name} by itself", "text": f"{apart} One average of them all says little of any of them."}
    return {"kind": "several_kinds", "variable": v["name"], "fills": {"allow": [v["name"]]}, "fix_label": f"Hold {name} steady",
            "text": f"{apart} A group with more of one than another can look different for that alone, and a real difference can be lost in it."}


def by_the_hour(files, meta: dict, v: dict) -> dict | None:
    """02:30 PM and forty other times, picked as the groups: the hours are
    few enough to compare."""
    from . import amounts
    from .transforms import free_name

    if v["type"] != "text" or not 12 < (v.get("stats") or {}).get("distinct", 0) <= 1440:
        return None
    said = files.read_frame(meta, [v["name"]])[v["name"]].dropna().unique().tolist()
    at = [amounts.time_of_day(a) for a in said]
    if any(t is None for t in at) or not 2 <= len({int(t) % 24 for t in at}) < len(said):             # a reading on every hour is by the hour already
        return None
    label = v.get("label") or v["name"]
    into = free_name(f"{v['name'][:50]}_hour", [x["name"] for x in meta["variables"]])
    return {"kind": "times_apart", "variable": v["name"], "becomes": into, "fix": {"op": "date_groups", "var": v["name"], "into": into, "by": "hour"}, "fix_label": f"Group {label} by hour of the day",
            "text": f"{label} holds {len(said):,} different times of day, and each would be a group of its own. By the hour there are few enough to compare."}


def order_unused(files, meta: dict, goal: str, variables: dict, slots: dict) -> list[dict]:
    """Dissatisfied to Satisfied, typed as words, are compared as if they were
    so many brands: a table of percentages takes no notice of their order, and
    can miss what a test that does would find."""
    given = [variables[n] for r in ("outcome", "vars", "measures") for n in dict.fromkeys(as_list(slots.get(r))) if n in variables]
    words = [v for v in given if v["type"] == "text" and (3 <= groups_in(v) <= 12 or groups_in(v) <= 40 and in_steps_of_a_grade(files.read_frame(meta, [v["name"]])[v["name"]].dropna().unique()))]
    if not words or goal == "relate" and any(v["type"] == "text" and v not in words for v in given):
        return []
    found = ratings_in_words(files, meta, words, False)
    named = as_list(found[0]["fix"].get("vars")) if found else []
    others = grades_and_bands(files, meta, [v for v in words if v["name"] not in named])
    if not named and not others or goal == "relate" and len(named) + len(others) < len(words):          # beside brands, a table of percentages is the test
        return []
    likelier = f"a real {'difference' if goal in ('groups', 'repeated') else 'link'}"
    if others and not named and len(what := {kind for _, _, kind in others}) == 1:
        called, what, (_, steps, _) = in_a_line([variables[n].get("label") or n for n, _, _ in others]), what.pop(), max(others, key=lambda o: len(o[1]))          # nobody starts at C2, and some end there
        lowest, highest = (" ".join(x.split()) for x in (steps[0], steps[-1]))
        return [{"kind": "order_unused", "text": f"{called} {'holds' if len(others) == 1 else 'hold'} {what} as text, so the test here would take no notice of which is higher. "
                                                 f"Number them from the lowest, {lowest}, to the highest, {highest}, with the {what} kept as labels, and a test that uses their order is recommended, which is likelier to find {likelier}.",
                 "fix": {"op": "autorecode", "vars": [n for n, _, _ in others], "replace": True}, "fix_label": f"Number the {what}, lowest first"}]
    if others:
        named = [*named, *(n for n, _, _ in others)]
        found = [{"fix": {"op": "autorecode", "vars": named, "replace": True}, "fix_label": "Number their answers, lowest first"}]
    called = in_a_line([variables[n].get("label") or n for n in named])
    return [{**found[0], "kind": "order_unused", "text": f"The answers to {called} run from low to high, and are held as words, so the test here would take no notice of that order. "
                                 f"Number them, with the words kept as labels, and a test that uses it is recommended, which is likelier to find {likelier}."}]


def grades_and_bands(files, meta: dict, these: list[dict]) -> list[tuple[str, tuple[str, ...], str]]:
    """Those that hold school grades, or bands of a number such as 1-2 and
    3-4: each with its steps from the lowest up, and which of the two it is."""
    found = []
    for v in these:
        asked = f"{v.get('label') or ''} {v['name']}"
        said = tuple(str(a) for a in files.read_frame(meta, [v["name"]])[v["name"]].dropna().unique())
        if in_steps_of_a_grade(said) and (order := in_order(said)):
            found.append((v["name"], order.steps, "grades"))
        elif order := grades(said, asked):
            found.append((v["name"], as_asked(order, asked).steps, "grades" if order.best_first else "bands"))
        elif in_bands(said) and (order := in_order(said)):
            found.append((v["name"], order.steps, "bands"))
    return found


def ratings_in_words(files, meta: dict, these: list[dict], scale: bool) -> list[dict]:
    """Ratings typed as words, such as “Agree”, where every test takes numbers:
    without this the guide came to a stop at "No test fits these variables"
    with the one step that would mend it left on the page before."""
    from . import quality

    these = [v for v in these if v["type"] == "text"]
    try:
        found = quality._variables(quality.Columns.of(files.read_frame(meta, [v["name"] for v in these])), meta, these) if these else []
    except Exception:       # noqa: BLE001 — a caution must never stop the guide
        return []
    one = next((f for f in found if f["id"] == "ratings_as_words"), None)
    pairs = [v["name"] for v in these if groups_in(v) == 2]
    if one is None and len(pairs) == len(these) > 1:            # yes and no, right and wrong: a quiz makes a scale too
        return [{"kind": "ratings_as_words", "text": "These hold words, and a scale adds up numbers. Numbering the two answers keeps the words as their labels.",
                 "fix": {"op": "autorecode", "vars": pairs, "replace": True}, "fix_label": "Number their answers"}] if scale else []
    return [] if one is None else [{"kind": "ratings_as_words", "text": one["detail"], "fix": {"op": one["fix"]["op"], **one["fix"]["args"]}, "fix_label": one["fix"]["label"]}]


# Why nobody knows how it came out. "Don't know" is what somebody said, and stays an answer.
_NOT_KNOWN = re.compile(r"(lost( to (f/?u|follow[- ]?up))?|ltfu|withdr(ew|awn)|dropped out|drop[- ]?out|(not|never|un) ?(known|recorded|reported|assessed|tested|measured|followed( up)?|available|contacted|reached|returned|completed)|"
                        r"(no|awaiting) (outcome|result|data|record|follow[- ]?up|contact)( recorded| yet| known)?|(result |outcome )?(pending|missing)|did not (attend|respond|reply|return)|non[- ]?respon(se|der)|inconclusive|void|dna|moved away|uncontactable|unable to contact)( \(.*\))?", re.I)


_A_DIRECTION = re.compile(r"(?<![a-z])(wind ?(dir(ection)?|from|bearing)|w ?dir|wd|bearing|heading|azimuth|aspect|direction|compass)(?![a-z])", re.I)


def of_the_compass(v: dict) -> bool:
    """Whether a number is a direction in degrees, from 0 at north round to 360."""
    stats = v.get("stats") or {}
    low, high = stats.get("min"), stats.get("max")
    said = re.sub(r"([a-z])([A-Z])", r"\1 \2", f"{v['name']}\n{v.get('label') or ''}").replace("_", " ")
    return (v["type"] == "number" and not v.get("values") and isinstance(low, (int, float)) and isinstance(high, (int, float)) and (0 <= low or low == -1) and 270 < high <= 360
            and stats.get("distinct", 0) > 8 and bool(_A_DIRECTION.search(said)))


def to_the_compass(name: str, called: str, no_one_way: bool) -> dict:
    """The change that puts degrees in the eight points of the compass. A
    weather station has -1 for a wind that keeps changing."""
    from .ratings import POINTS

    ends = [{"from": {"lo": 45 * i - 22.5, "hi": 45 * i + 22.5}, "to": p} for i, p in enumerate(POINTS[::2]) if i]
    rules = [*([{"from": -1, "to": "Variable"}] if no_one_way else []), {"from": {"lo": 0, "hi": 22.5}, "to": "N"}, *ends, {"from": {"lo": 337.5, "hi": 360}, "to": "N"}, {"from": "missing", "to": "missing"}]
    return {"op": "recode", "vars": [name], "into": [f"{name[:50]}_compass"], "rules": rules, "labels": [f"{called} (compass)"]}


def an_angle(files, meta: dict, goal: str, variables: dict[str, dict], slots: dict) -> dict | None:
    """Wind from 350 and from 10 degrees is from the north both times, and
    the average of the two is 180, due south."""
    given = {r: as_list(x) for r, x in slots.items()}
    names = [n for chosen in given.values() for n in chosen if n in variables and of_the_compass(variables[n])]
    if not names:
        return None
    name = names[0]
    called = re.sub(r"\s*\((?:°|deg(?:rees)?)[^()]*\)\s*$", "", variables[name].get("label") or name.replace("_", " "), flags=re.I)
    fix = to_the_compass(name, called, variables[name]["stats"]["min"] == -1)
    into = fix["into"][0]
    return {"kind": "an_angle", "variable": name, **({} if into in variables else {"fix": fix}),
            "fills": {r: [into if n == name else n for n in chosen] for r, chosen in given.items() if name in chosen}, "fix_label": "Use the points of the compass",
            "text": f"{called} goes round the compass: 350° and 10° are both close to north, and their average, 180°, is south. So an average of it, or a straight line through it, means little. As the eight points of the compass, it can be counted and compared."}


_BAD_NEWS = re.compile(r"\b(died?|dead|death|mortality|relapsed?|readmi\w+|fell|falls?|infect\w+|complications?|adverse|reoffend\w*|re-?arrest\w*|injur\w+|harm\w*|recurr\w+|failed|failure|smok\w+|symptoms?|pain)\b", re.I)


_WHO_CAME = re.compile(r"\b(attend(ed|s|ance)?|came|turned up|show(ed)?( up)?|arrived|present|cancel\w*|rescheduled|rearranged)\b", re.I)


def neither_yes_nor_no(files, meta: dict, goal: str, variables: dict[str, dict], slots: dict) -> dict | None:
    """Quit smoking: Yes, No, and Lost to follow up. Left as it is that is a
    third answer, with a share of its own and a test of three. The two usual
    ways are to leave those cases out, and to count them as No."""
    from .procedures.describe import the_yes
    from .transforms import answer_named

    role = {"groups": "outcome", "predict": "outcome", "relate": "vars", "repeated": "measures"}[goal]
    chosen = list(dict.fromkeys(as_list(slots.get(role))))
    found = []
    for name in chosen:
        v = variables.get(name)
        if not v or v["type"] not in ("text", "number") or not 3 <= groups_in(v) <= 5:
            continue
        s = files.read_frame(meta, [name])[name].dropna()
        s = s[~s.isin(v.get("missing") or [])]
        count = s.value_counts()
        said = {code: answer_named(v, code).strip() for code in count.index}
        lost = [c for c in said if _NOT_KNOWN.fullmatch(said[c])]
        rest = [c for c in said if c not in lost]
        if any(_WHO_CAME.search(said[c]) for c in rest):              # Attended, Cancelled, Did not attend: that is the answer, and not one that was lost
            continue
        if not lost or len(rest) != 2 or (yes := the_yes([said[c] for c in rest])) is None:
            continue
        found.append((name, lost, rest[yes], rest[1 - yes], said, int(count[lost].sum()), len(s)))
    if not found:
        return None
    first, lost, yes, no, said, many, of = found[0]
    alike = [f for f in found if [f[4][c] for c in f[1]] == [said[c] for c in lost] and f[4][f[3]] == said[no] and f[1:4] == (lost, yes, no)]
    called = in_a_line([variables[f[0]].get("label") or f[0] for f in alike])
    names = [f[0] for f in alike]
    plain = lambda c: c.item() if hasattr(c, "item") else c
    words = in_a_line([f"“{said[c]}”" for c in lost])
    into = [f"{n}_lost_as_{re.sub(r'[^a-z0-9]+', '_', said[no].lower()).strip('_')[:12] or 'no'}" for n in names]
    made = [n in variables for n in into]          # from the last time this was asked
    good = (all(made) or not any(made)) and not _BAD_NEWS.search(f"{first} {called}".replace("_", " "))
    return {"kind": "neither_yes_nor_no", "variable": first,
            "text": f"{words} is neither “{said[yes]}” nor “{said[no]}”: nobody knows which it was. As {'it is' if len(names) == 1 else 'they are'}, {called} {'has' if len(names) == 1 else 'have'} a third answer, given by {f'{many:,} of {of:,} cases' if len(names) == 1 else f'{many:,} of {of:,} cases in the first'}. "
                    + (f"Leave those cases out, or count them as “{said[no]}”, as trials often do where “{said[yes]}” is the good news." if good else "Leave those cases out, and say how many there were."),
            "fix": {"op": "missing_codes", "items": [{"name": n, "codes": [plain(c) for c in f[1]]} for n, f in zip(names, alike)]}, "fix_label": "Leave them out",
            **({} if not good else {"or": {**({} if all(made) else {"fix": {"op": "recode", "vars": names, "into": into, "rules": [*({"from": plain(c), "to": plain(no)} for c in lost), {"from": "missing", "to": "missing"}, {"from": "else", "to": "copy"}],
                           "labels": [f"{variables[n].get('label') or n} ({in_a_line([said[c] for c in lost])} counted as {said[no]})" for n in names]}}),
                   "fills": {role: [into[names.index(n)] if n in names else n for n in chosen]}, "fix_label": f"Count them as “{said[no]}”"}})}


def blank_where_no(files, meta: dict, goal: str, variables: dict[str, dict], slots: dict) -> dict | None:
    """Gift, for those who Responded, and nothing for the rest. The average
    gift is of the few who gave: pack B may bring in more of them and more
    money, and look worse. Counted as 0, the rest say what each letter raised."""
    from .procedures.describe import the_yes
    from .textfiles import amounts_to_add
    from .transforms import answer_named

    chosen, rows = list(dict.fromkeys(as_list(slots.get("outcome")))), int(meta.get("rows") or 0)
    if len(chosen) != 1 or not (v := variables.get(chosen[0])) or v["type"] != "number" or meta.get("filter") or not amounts_to_add(f"{v['name']}\n{v.get('label') or ''}"):
        return None
    stats, name, others = v.get("stats") or {}, chosen[0], [x for r in slots.values() for x in as_list(r)]
    if not 3 <= stats.get("valid", rows) <= rows * 0.8 or not stats.get("min", 0) > 0 or (into := f"{name[:50]}_or_0") in variables:
        return None
    has = None
    for w in variables.values():
        if w["name"] in others or w["type"] not in ("text", "number") or groups_in(w) != 2:
            continue
        df = files.read_frame(meta, [name, w["name"]])
        codes = list(df[w["name"]].dropna().unique())
        said = [answer_named(w, c).strip() for c in codes]
        if len(codes) != 2 or (yes := the_yes(said)) is None:
            continue
        has = df[name].notna() if has is None else has
        no = df[w["name"]] == codes[1 - yes]
        if no.sum() >= 3 and not has[no].any() and has[df[w["name"]] == codes[yes]].mean() >= 0.98 and no.sum() >= 0.98 * (~has).sum():
            what, which = v.get("label") or name, w.get("label") or w["name"]
            return {"kind": "blank_where_no", "variable": name,
                    "text": f"{what} is empty for all {int(no.sum()):,} cases where {which} is “{said[1 - yes]}”, so its average is of the other {int(has.sum()):,} only: how much each of those came to, and not what each group brought in. To compare that, count the empty ones as 0.",
                    "fix": {"op": "recode", "vars": [name], "into": [into], "rules": [{"from": "missing", "to": 0}, {"from": "else", "to": "copy"}], "labels": [f"{what}, 0 where {which} is {said[1 - yes]}"]},
                    "fills": {"outcome": [into]}, "fix_label": "Count them as 0"}
    return None


def codes_for_none(files, meta: dict, these: list[dict]) -> dict | None:
    """99 for refused, or -9 for not applicable, among numbers that are to be
    averaged. The data check says so of the whole file; whoever went by it
    had an average pain, out of ten, of 30."""
    from . import quality

    these = [v for v in these if v["type"] == "number" and v.get("measure") != "nominal"]
    try:
        found = quality._variables(quality.Columns.of(files.read_frame(meta, [v["name"] for v in these])), meta, these) if these else []
    except Exception:       # noqa: BLE001 — a caution must never stop the guide
        return None
    one = next((f for f in found if f["id"] == "no_answer_codes" and f.get("fix")), None)
    if one is None:
        return None
    held, items = {v["name"]: v for v in these}, one["fix"]["args"]["items"]
    first, codes = held[items[0]["name"]], items[0]["codes"]
    said = [f"{c:g} (“{word}”)" if (word := (first.get("values") or {}).get(f"{c:g}")) else f"{c:g}" for c in codes[:3]]
    more = f", and so {'does' if len(items) == 2 else 'do'} {' and '.join(held[i['name']].get('label') or i['name'] for i in items[1:3])}{f' and {len(items) - 3} more' if len(items) > 3 else ''}" if len(items) > 1 else ""
    return {"kind": "no_answer_codes", "variable": first["name"], "text": f"{first.get('label') or first['name']} has {' and '.join(said)} where there was no answer{more}. As it is, that counts as an amount like any other, and pulls the average and every test with it.",
            "fix": {"op": "missing_codes", "items": items}, "fix_label": "Mark it as missing" if len(items) == 1 and len(codes) == 1 else "Mark them as missing"}


GROUP_ROLES = ("groups", "by", "cluster")
MOST_LIKE_NUMBERS = 20          # with fewer cases than this, all different says little


_KNOWN_BY = re.compile(r"(^|[^a-z])(id|no|num|number|ref|reference|code|sku|barcode|accession|isbn|upn|uprn|urn)$", re.I)          # Staff no, Order number, Account ref


_AN_ID = re.compile(r"(^|[^a-zA-Z])([Ii][Dd]|uuid|guid|UUID|GUID)$|[a-z]ID$")              # PatientID, and not Covid
# The number of a thing there are many cases of, which nobody has more or less of: School no, Store number, Ward code
_NUMBER_OF_A_ROW = re.compile(r"(row|seq|sequence|case|record|rec|serial|subj|subject|patient|pat|observation|obs) ?(no|nr|num|number)", re.I)             # seqno, Case number
_NUMBER_OF_ONE = re.compile(r"(^|[^a-z])(school|store|shop|branch|site|ward|team|staff|employee|customer|client|account|patient|subject|participant|pupil|student|member|household|family|region|area|district|product|item|project|course|teacher|class|room|route|dept|department|cost cent(re|er)|supplier|practice|hospital|station) ?(no|nr|num|number|code|ref)$", re.I)
_RUNS_ON = re.compile(r"(^|[^a-z])(age|years?|months?|weeks?|days?|hours?|minutes?|quarters?|periods?|time|rank|ranking|position|place|round|lap|generation|dose|distance|depth)([^a-z]|$)|^age", re.I)          # one row for each week is no list of cases
MOST_IDS = 12           # up to so many, an ID in numbers may be groups


def _as_large(v: dict, high: float) -> bool:
    """Whether a number runs to about as much as another that runs to high."""
    top = (v.get("stats") or {}).get("max")
    return v["type"] == "number" and isinstance(top, (int, float)) and 0.5 <= top / high <= 2


def case_number(v: dict, role_id: str, goal: str = "", beside: list[dict] = ()) -> str:
    """What to say of a variable that numbers or names the cases instead of
    saying something about them, chosen by a slip; empty for any other.
    beside: what was chosen with it. Ref among Con, Lab and Green, all of
    them thousands, is a party and no reference."""
    stats, name = v.get("stats") or {}, v.get("label") or v["name"]
    stats = stats.get("said") or stats
    valid, distinct = stats.get("valid", 0), stats.get("distinct", 0)
    known_by = next((x for x in (name, v["name"]) if _AN_ID.search(x.replace("_", " ").rstrip("?:. ")) or distinct < 0.9 * valid and _NUMBER_OF_ONE.search(re.sub(r"(?<=[a-z])(?=[A-Z])", " ", x.replace("_", " ").rstrip("?:. ")))), None)
    if v["type"] == "number" and known_by and not v.get("decimals") and role_id not in (*GROUP_ROLES, "allow") and (distinct > MOST_IDS or role_id == "outcome" and distinct > 4):
        return f"{name} says which one each case is of, and its numbers are only names. An average of it, or a link with it, would mean nothing." + (
            " To allow for which one each case is of, choose it under “Cases come in clusters of” instead." if role_id == "predictors" and distinct < 0.5 * valid else "")
    if valid < MOST_LIKE_NUMBERS or distinct < 0.9 * valid:
        return ""
    every = f"a different value for {'' if distinct == valid else 'nearly '}every case"
    low, high = stats.get("min"), stats.get("max")
    whole = v["type"] == "number" and not v.get("decimals") and isinstance(low, (int, float)) and isinstance(high, (int, float)) and float(low).is_integer()
    # Survival is "compared or predicted by": a number there is a predictor, which Cox regression takes as it is.
    groups = role_id in GROUP_ROLES and not (goal == "survival" and v["type"] == "number")
    if groups and v["type"] == "date" and role_id in DATED:
        return ""                       # that dates are put together by month first is said already, with a button
    if groups or v.get("measure") == "nominal":
        if v["type"] == "text" or whole and distinct == valid:
            return f"{name} has {every}, so it looks like {'a name or a case number' if v['type'] == 'text' else 'a case number'}, not groups. Choose the variable that says which group each case is in."
        return f"{name} has {every}, so {'each group would be one case' if distinct == valid else 'most groups would be one case'}. " + (
            "Cut it into bands first (Data, Change, Cut into bands), or choose the variable that says which group each case is in." if v["type"] == "number" else "Choose the variable that says which group each case is in.")
    if whole and distinct == valid and low in (0, 1) and high - low + 1 == distinct and not _RUNS_ON.search(name.replace("_", " ")):
        return f"{name} counts up from {low:g} to {high:,.0f} with {every}, so it looks like a case number, not something you measured."
    if whole and distinct == valid and (_NUMBER_OF_A_ROW.fullmatch(said := name.replace("_", " ").rstrip("?:. ")) or low >= 100 and _KNOWN_BY.search(said)) and sum(_as_large(x, high) for x in beside) < 2:
        return f"{name} has {every}, and its name says that it is what each one is known by. An average of it, or a link with it, would mean nothing."
    return ""


# Which variables an analysis reads together, for check_spec. Most read every one given, and leave out a case that
# lacks any. These take the variables of a slot one at a time, each with its own cases...
ONE_AT_A_TIME = {
    **dict.fromkeys(("descriptives", "explore", "means", "ttest_one", "ttest_independent", "equivalence_independent", "anova_oneway", "chisquare_gof", "binomial_test", "runs_test", "normality",
                     "mann_whitney", "kruskal_wallis", "median_test", "question_grid", "yes_share", "net_score", "wave_change", "bayes_ttest_one", "bayes_ttest_independent", "bayes_anova", "bayes_proportion"), ("vars",)),
    "crosstabs": ("rows", "cols"), "paired_change": ("first", "second"), "bayes_crosstab": ("rows",), "roc": ("tests",),
}
IN_PAIRS = {"correlations": "vars", "bayes_correlation": "vars"}                                    # ... these two at a time ...
KEEP_GAPS = {"how_many_at_a_time", "careless", "latent_class", "frequencies", "summary_table", "tables", "multiple_response", "missing_analysis", "multiple_imputation", "rake"}      # ... and these keep a case that lacks some
MOST_SETS = 100


def read_together(procedure: str, given: dict[str, list[str]]) -> list[list[str]]:
    """The sets of variables this analysis reads together (given: the ones
    in each slot): it works on the cases that answer all of a set."""
    if procedure in KEEP_GAPS:
        return []
    if procedure in IN_PAIRS:
        sets = [list(pair) for pair in itertools.combinations(given.get(IN_PAIRS[procedure]) or [], 2)]
    else:
        apart = ONE_AT_A_TIME.get(procedure, ())
        rest = [n for slot, names in given.items() if slot not in apart for n in names]
        sets = [[*one, *rest] for one in itertools.product(*(given[s] for s in apart if given.get(s)))]
    return [list(dict.fromkeys(s)) for s in sets[:MOST_SETS]]


def about_together(files, meta: dict, names: list[str], plain: bool = True, sets: list[list[str]] | None = None, series: bool = False) -> list[dict]:
    """The cautions on these variables (cautions, check_spec): a long
    "ordered" list, no case with all of them, one that never varies among
    those cases, and too few such cases.

    plain names the measurement levels as Basic does ("groups", "groups in
    order", "numbers"); Expert's check_spec keeps nominal, ordinal and scale
    (Aaron, 22 Dec 2026). sets: the ones that are read together
    (read_together); all of them unless given. series: they are a series and
    its times, which ask what comes next and not whether two things differ."""
    from .datasets import code_key
    from .procedures import Ctx

    variables = {v["name"]: v for v in (meta or {}).get("variables", [])}
    names = [n for n in names if n in variables]
    if not names:
        return []

    def label(n):
        return variables[n].get("label") or n

    out: list[dict] = []
    for n in names:
        v = variables[n]
        distinct = groups_in(v)
        if v.get("measure") == "ordinal" and len(v.get("values") or {}) > LONG_ORDERED and distinct > LONG_ORDERED and not years_of([v]):
            ordered, groups = ("groups in order", "groups") if plain else ("ordinal", "nominal")
            out.append({"kind": "long_ordered", "variable": n,
                        "text": f"{label(n)} is marked as {ordered}, but it has {distinct:,} different answers with names, which reads like a list such as countries. "
                                f"Tally would rank its codes and could even average them. If its answers have no order, treat it as {groups}.",
                        "fix": {"op": "variable", "name": n, "measure": "nominal"}, "fix_label": f"Treat {label(n)} as {groups}"})
    sets = [names] if sets is None else sets
    if not any(len(s) > 1 for s in sets):
        return out
    try:
        answers = Ctx(files, meta)._base(names)[names]
    except Exception:       # noqa: BLE001 — a caution must never stop the guide
        return out
    rows = int(meta.get("rows") or 0)
    found: dict[str, list[dict]] = {"no_overlap": [], "constant": [], "few_cases": []}
    for these in sets:
        if len(these) < 2:
            continue
        # Said by name when there is more than one set, or "these" would be read as all of them.
        all_of = "all of these" if len(sets) == 1 else f"{'both' if len(these) == 2 else 'all of'} {' and '.join(label(n) for n in these)}"
        df = answers[these].dropna()
        together = len(df)
        if together == 0:
            found["no_overlap"].append({"kind": "no_overlap", "text": f"No case has an answer for all of {', '.join(label(n) for n in these)}, so no test can use them together. "
                                                                     "Each may be asked of different people: check who answers each one on the Data page."})
            continue
        if one := next((c for n in these if (c := gaps_or_none(variables[n], rows, answers[n]))), None):
            out.append(one)
            continue
        for n in these:
            values = df[n].unique()
            if len(values) == 1:
                said = (variables[n].get("values") or {}).get(code_key(values[0]), str(values[0]) if not isinstance(values[0], float) else f"{values[0]:g}")
                found["constant"].append({"kind": "constant", "variable": n,
                                          "text": f"Among the {together:,} cases that answer {all_of}, {label(n)} is always “{said}”, so no test can show how it goes with the {'others' if len(these) > 2 or len(sets) == 1 else 'other'}. "
                                                  "A variable asked only of some people, such as one country's regions, often does this."})
        a_list = any(variables[n]["type"] == "text" and df[n].is_unique for n in these)          # a budget or a league table: a row for each name, and no test to be had
        if together < FEW_CASES and series and not a_list:
            found["few_cases"].append({"kind": "few_periods", "text": f"There are only {together:,} periods to go on, so a forecast can be a long way out."})
        elif together < FEW_CASES and not a_list:
            found["few_cases"].append({"kind": "few_cases", "text": (f"Only {together:,} of the {rows:,} cases answer {all_of}, " if together < rows else f"There are only {together:,} cases, ") + ("so any test on them will be very uncertain." if together < VERY_FEW else "so only a large difference or a strong link would show.")})
    for said in found.values():
        said = [c for i, c in enumerate(said) if c not in said[:i]]              # of 25 cases it is said once, however many things are asked about
        out += said[:MOST_SAID]
        if len(said) > MOST_SAID:
            out[-1]["text"] += f" The same goes for {len(said) - MOST_SAID} more of the choices here."
    return out


MEASURE_WORDS = {"nominal": "nominal", "ordinal": "ordinal", "scale": "scale"}       # Expert keeps the standard terms
FEW_IN_GROUP = 5
MOST_AS_GROUPS = 12     # different numbers that may be groups; more are cut into bands first
MOST_SAID = 3           # cautions of one kind, before the rest are only counted


def as_wanted(v: dict, measures, variables: dict) -> dict:
    """The one press that makes a variable what a slot expects, where that
    may well be right: marked as scale unless its numbers stand for groups
    by name, marked as groups where there are few enough of them, or a
    measured amount cut into bands."""
    from .datasets import code_key

    if v["type"] != "number":
        return {}
    what, distinct = v.get("label") or v["name"], groups_in(v)
    mark = lambda measure: {"fix": {"op": "variable", "name": v["name"], "measure": measure}, "fix_label": f"Mark {what} as {MEASURE_WORDS[measure]}"}
    if v.get("measure") != "scale":
        named = set(v.get("values") or {}) - {code_key(m) for m in v.get("missing") or []}
        return mark("scale") if "scale" in measures and (v.get("measure") == "ordinal" or not named and distinct > 2) else {}
    if distinct <= MOST_AS_GROUPS:
        return mark("ordinal" if "ordinal" in measures and distinct > 2 else next(m for m in measures if m != "scale"))
    return banded(v, variables)


def check_spec(files, meta: dict, procedure: str, slots: dict) -> list[dict]:
    """What a person should know before running this analysis on these
    variables, for Expert's dialog (Basic's guide has cautions). Each is
    {kind, text, slot?, variable?, fix?, fix_label?}. It warns and never
    blocks (Aaron, 22 Dec 2026): the analysis runs whatever this says.

    On top of the cautions for the variables together, it says when a
    variable is measured otherwise than the slot expects, when one is in two
    slots, when a group has too few cases to say much, and when a weight is
    on that this analysis does not use."""
    from .datasets import code_key
    from .procedures import Ctx

    proc = load_all().get(procedure)
    variables = {v["name"]: v for v in (meta or {}).get("variables", [])}
    if proc is None or not isinstance(slots, dict):
        return []

    def label(n):
        return variables[n].get("label") or n

    out: list[dict] = []
    placed: dict[str, str] = {}
    names: list[str] = []
    group_slots: list[tuple[str, str]] = []
    for slot in proc.slots:
        given = slots.get(slot.id) or []
        given = [given] if isinstance(given, str) else [g for g in given if isinstance(g, str)]
        for n in given:
            if n not in variables:
                continue
            v = variables[n]
            if n in placed and placed[n] != slot.id:
                out.append({"kind": "twice", "slot": slot.id, "variable": n,
                            "text": f"{label(n)} is in two places, so the analysis would compare it with itself."})
            placed.setdefault(n, slot.id)
            if n not in names:
                names.append(n)
            measure = v.get("measure")
            # The kind of value comes first: text in a place for numbers is refused, whatever it is marked as.
            if slot.types and v.get("type") not in slot.types:
                out.append({"kind": "type", "slot": slot.id, "variable": n,
                            "text": f"{slot.label} takes {' or '.join(slot.types)} variables, and {label(n)} holds {v.get('type')}{'' if v.get('type') == 'text' else 's'}, so the analysis will say it cannot use it."})
            elif not slot.takes(v):
                wanted = " or ".join(dict.fromkeys(MEASURE_WORDS[m] for m in slot.measures if m in MEASURE_WORDS))
                out.append({"kind": "measure", "slot": slot.id, "variable": n,
                            "text": f"{slot.label} usually takes {wanted} variables, and {label(n)} is marked as {MEASURE_WORDS.get(measure, measure)}. "
                                    "If that mark is wrong, change it on the Data page; otherwise the result may not mean much.",
                            **as_wanted(v, slot.measures, variables)})
            if slot.measures and "scale" not in slot.measures:
                group_slots.append((slot.id, n))

    at = {s: [n for n in names if placed[n] == s] for s in dict.fromkeys(placed.values())}
    sets = read_together(proc.id, at)
    # Agree and Disagree as words, where only their numbers will do: the one step that puts it right goes with the warning
    words = [variables[n] for s in proc.slots for n in at.get(s.id, []) if variables[n]["type"] == "text" and (s.types and "text" not in s.types or (proc.id, s.id) == ("question_grid", "vars"))]
    if found := ratings_in_words(files, meta, words, False):
        named = as_list(found[0]["fix"].get("vars"))
        out = [w for w in out if w["kind"] != "type" or w["variable"] not in named]
        out.append({**found[0], "text": f"{in_a_line([label(n) for n in named]) if len(named) < 4 else f'{len(named)} of these'} {'holds' if len(named) == 1 else 'hold'} words, and this needs numbers that run from low to high. "
                                        "Numbering the answers keeps the words as their labels."})
    for slot_id, n, said in crowded(proc, at, variables, counter(files, meta)):
        out.append({"kind": "many_groups", "slot": slot_id, "variable": n, "text": f"{said}, so the analysis will say it cannot use it. {COMBINE}",
                    **largest_kept(files, meta, proc, slot_id, n, at)})
    out += about_together(files, meta, names, plain=False, sets=sets)
    # A frequency weight repeats the cases, so it counts whatever the analysis is.
    if meta.get("weight") and proc.weights == "ignored" and design_of_file(meta)["kind"] == "survey":
        out.append({"kind": "weight_ignored",
                    "text": f"A weight is on, and {proc.title} does not use it: the result describes the cases as they are in the file, not the population the weight stands for."})
    if group_slots:
        try:
            answers = Ctx(files, meta)._base(names)[names]
        except Exception:       # noqa: BLE001 — a warning must never stop the dialog
            return out
        for slot_id, n in group_slots:
            for these in [s for s in sets if n in s] or [[n]]:
                counts = answers[these].dropna()[n].value_counts()
                small = counts[counts < FEW_IN_GROUP]
                if len(counts) > 1 and len(small):
                    break
            else:
                continue
            values = variables[n].get("values") or {}
            named = [values.get(code_key(g), str(g) if not isinstance(g, float) else f"{g:g}") for g in small.index[:3]]
            more = f" and {len(small) - 3} more" if len(small) > 3 else ""
            out.append({"kind": "few_in_group", "slot": slot_id, "variable": n,
                        "text": f"{'One group' if len(small) == 1 else f'{len(small)} groups'} of {label(n)} "
                                f"({', '.join(f'“{x}”' for x in named)}{more}) {'has' if len(small) == 1 else 'have'} fewer than {FEW_IN_GROUP} cases with every answer, "
                                "so what the result says about them is very uncertain.",
                        **rest_together(meta, variables[n], counts, few=FEW_IN_GROUP)})
    return questions_quoted(out, meta)
