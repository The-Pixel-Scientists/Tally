"""Files with a row for each time instead of a column for each.

A before-and-after question can be laid out two ways. The tests for the same
people at different times want one row for each person, with a column for each
time. Many files come with a row for each person at each time, and a column
that says which time it was. Picked for such a test they fit nothing, and
picked as groups they pass for different people, which they are not. The
guide says which it is (chooser.cautions) and offers the way on: laid out
again when something in the file says who is who, and compared as groups when
nothing does."""

from __future__ import annotations

import re
from itertools import chain

from . import ratings
from .datasets import but_one_word
from .quality import ID_NAME
from .results import in_a_line

MOST_TIMES = 12
MOST_ROWS = 2_000_000
ENOUGH = 5              # people, before the same ones coming back is more than chance
# Who a row is about, said more strictly than WHO: a customer's orders or an employee's shifts are often meant to be counted one by one.
_A_PERSON = re.compile(r"(^|[^a-z])(participant|patient|pupil|student|learner|candidate|trainee|service user|subject|respondent|person|volunteer|player|athlete|runner|swimmer|cyclist|rower|golfer|child|animal|rat|mouse|plot|cage|cow|ewe|tree|sample|specimen)( ?(id|no|num|number|code|ref|name))?([^a-z]|$)|^(id|pid|pt|pp|ppt|ppts|subj|ptid|usubjid|subjid|record ?id|case ?id|mrn|(pot|tank) ?(id|no|num|number|code))$", re.I)
_ABOUT_THEM = re.compile(r"(^|[^a-z])(age|sex|gender|type|group|count|number of|score|status|notes?|comments?|feedback|size|date|time|weight|volume|mean|order)([^a-z]|$)", re.I)
_A_PLACE = re.compile(r"(^|[^a-z])(school|class|classroom|family|household|litter|pair|centre|center|site|clinic|hospital|ward|team|village|cluster|cage|city|town|area|region|country|branch|store)( ?(id|no|num|number|code|ref|name))?([^a-z]|$)", re.I)
A_TIME = re.compile(r"(^|[^a-z])(year|quarter|month|week|day|date|season|age)([^a-z]|$)", re.I)          # a year with four quarters is nobody who comes back
WHO = re.compile(r"(^|[^a-z])(participant|person|patient|pupil|student|learner|candidate|trainee|service user|client|supporter|tenant|resident|delegate|attendee|member|subject|customer|employee|respondent|case|e-?mail|email address|taster|panell?ist|judge|donor|volunteer|child|player|athlete|runner|swimmer|cyclist|rower|golfer|animal|mouse|rat|plot|sample|specimen|pp|ppt|pt|subj)([^a-z]|$)", re.I)
# What several people each give a mark to, where one variable says which of them it was.
_A_MARKER = re.compile(r"\b(reviewer|assessor|examiner|grader|scorer|marker|judge|rater|panel(l?ist| member)?)\b", re.I)
_IS_MARKED = re.compile(r"\b(applications?|applicant|proposal|bid|tender|submission|entry|entrant|essay|script|abstract|contestant|dish|cake|design|poster)( ?(id|no|num|number|code|ref|name|title))?\W*$", re.I)
_NOT_PEOPLE = re.compile(r"(^|[^a-z])(case|animal|mouse|rat|plot|sample|specimen|application|proposal|bid|tender|submission|entry|essay|script|abstract|dish|cake|design|poster)([^a-z]|$)", re.I)


def each_row_was(df, ids: list[str]) -> str | None:
    """The variable that tells the rows of a file apart, before each of them
    is given several: the first that nobody shares."""
    return next((n for n in ids if len(df) >= ENOUGH and df[n].notna().all() and df[n].is_unique), None)


def known_by(meta: dict) -> str | None:
    """Whose the rows are in a file Tally made with several for each (source.each)."""
    return (meta.get("source") or {}).get("each")


def tells_when(files, meta: dict, v: dict) -> bool:
    """Whether a variable says which time a row is from: by its name (Wave),
    or by its answers (Before and After, January and February, Wave 1)."""
    from .chooser import groups_in, waves

    if waves(v):
        return True
    if v["type"] == "date" or not 2 <= groups_in(v) <= MOST_TIMES:
        return False
    if v["type"] == "text":
        words = [str(w) for w in files.read_frame(meta, [v["name"]])[v["name"]].dropna().unique()]
    else:
        words = [str(w) for w in (v.get("values") or {}).values()]
    order = ratings.in_order(words) if len(words) > 1 else None
    return order is not None and not order.rating and not order.ranked


def in_use(files, meta: dict, names: list[str] | None = None):
    """The rows an analysis would use, as the change lays them out (transforms.restructure)."""
    from .expressions import names_used
    from .transforms import _in_use

    expr = (meta.get("filter") or {}).get("expr")
    also = [n for n in (*(names_used(expr) if expr else []), meta.get("weight")) if n]
    frame = files.read_frame(meta, None if names is None else list(dict.fromkeys([*names, *also])))
    return frame[_in_use(meta, frame).keep]


def who_comes_back(files, meta: dict, variables: dict[str, dict], when: str, others: list[str], named: bool) -> str | None:
    """The variable that says who each row is about, where most of them have
    a row for more than one time and none has two for the same. named: only one
    whose name says so will do; otherwise one that fits will."""
    from .chooser import groups_in

    rows, times = int(meta.get("rows_in_file") or meta.get("rows") or 0), groups_in(variables[when])
    if not ENOUGH < rows <= MOST_ROWS or times < 2:
        return None

    def could(v: dict) -> bool:
        distinct = (v.get("stats") or {}).get("distinct", 0)
        return v["name"] not in (when, *others) and v["type"] != "date" and distinct >= ENOUGH and rows / times * 0.8 <= distinct <= rows / 1.5

    says_who = lambda v: v["name"] == known_by(meta) or bool(ID_NAME.search(v["name"]) or WHO.search(f"{v['name'].replace('_', ' ')} {v.get('label') or ''}"))
    found = [v["name"] for v in variables.values() if could(v)]
    found = [n for n in found if says_who(variables[n])] + ([] if named else [n for n in found if not says_who(variables[n]) and not A_TIME.search(n.replace("_", " "))])
    if not found:
        return None
    frame = in_use(files, meta, [when, *found[:30]])
    rows = len(frame)
    for name in found[:30]:
        pair = frame[[name, when]].dropna()
        if len(pair) >= 0.8 * rows and not pair.duplicated().any() and (pair.groupby(name, observed=True).size() > 1).mean() >= 0.5:
            return name
    return None


# Where the cases of an experiment or a survey are taken together: every quadrat of a site, or all the pupils of a class.
_TAKEN_TOGETHER = re.compile(r"(^|[^a-z])(school|class|classroom|family|household|litter|centre|center|site|clinic|practice|surgery|hospital|ward|village|cluster|cage|pen|tank|pond|herd|flock|nest|hive|farm|field|meadow|orchard|greenhouse|transect|plot|block|batch|plate|dish|care home|therapist|teacher|tutor)( ?(id|no|num|number|code|ref|name))?([^a-z]|$)", re.I)
_MADE_OF_PLACES = re.compile(r"(^|[^a-z])(area|region|country|county|state|nation|continent|city|town|district|borough|council|authority|department|dept|division|directorate|faculty|trust|company|organi[sz]ation|branch|office|zone|province|site|school|ward|block)([^a-z]|$)", re.I)


def _whole_places(files, meta: dict, variables: dict[str, dict], names: list[str], group: str, kinds: list[str] = ()):
    """As their_rows, of places that are each in one group: twenty quadrats
    in each of nine meadows, three of them grazed, are nine meadows and not
    180. Only where the cases of one place are seen to be alike, and never
    towns in regions, which are what a region is made of."""
    said = lambda n: f"{n.replace('_', ' ')} {variables[n].get('label') or ''}"
    if _MADE_OF_PLACES.search(said(group)) or variables[names[0]]["type"] == "date":
        return
    rows, distinct = int(meta.get("rows_in_file") or meta.get("rows") or 0), lambda v: (v.get("stats") or {}).get("distinct", 0)
    could = [n for n, v in variables.items() if n not in (*names, group, *kinds) and v["type"] in ("text", "number") and ENOUGH <= distinct(v) <= rows / 2
             and _TAKEN_TOGETHER.search(said(n)) and not _ABOUT_THEM.search(n.replace("_", " "))][:10]
    if not could:
        return
    frame = in_use(files, meta, [*names, group, *kinds, *could]).dropna(subset=[*names, group, *kinds])
    for place in could:
        d = frame[frame[place].notna()]
        by = d.groupby(place, observed=True)
        if len(d) < 0.8 * len(frame) or len(d) < 2 * by.ngroups or int(by[group].nunique().max()) > 1 or int(by[group].first().value_counts().min()) < 2:
            continue
        if variables[place]["type"] == "number" and (d[place] % 1 != 0).any():          # the size of a tank, and not its number
            continue
        if kinds and int(by[kinds[0]].nunique().max()) > 1:
            continue
        if alike_within(d, names[0], place, group):
            yield place, d


def in_one_group(d, who: str, group: str | None, said) -> str:
    """What to say of places that each lie in one group, or ""."""
    if group is None or not _TAKEN_TOGETHER.search(said(who)) or int(d.groupby(who, observed=True)[group].nunique().max()) > 1:
        return ""
    return (f"Each {said(who)} is in one group of {said(group)}, so what is compared is {d[who].nunique():,} of them and not {len(d):,} separate cases: those of the same {said(who)} are alike.")


def alike_within(d, name: str, place: str, group: str) -> bool:
    """Whether the cases of one place are more alike than those of another in the same group."""
    from scipy import stats

    y = d[name]
    if y.dtype.kind not in "iuf":
        if y.nunique() != 2:
            return False
        y = (y == y.iloc[0]).astype(float)
    y = y.astype(float)
    places, groups = d[place].nunique(), d[group].nunique()
    about = lambda n: float(((y - y.groupby(d[n], observed=True).transform("mean")) ** 2).sum())
    within, all_ = about(place), about(group)
    low, high = places - groups, len(d) - places
    if low < 1 or high < 1 or within <= 0:
        return within <= 0 < all_
    return bool(stats.f.sf((all_ - within) / low / (within / high), low, high) < 0.1)


def their_rows(files, meta: dict, variables: dict[str, dict], names: list[str], group: str | None = None, kinds: list[str] = ()):
    """Each variable that says whose row it is, where a few people have many
    rows between them, with the rows that count and how many each has. kinds:
    which of several things each row is of, as one of each is no second go."""
    rows = int(meta.get("rows_in_file") or meta.get("rows") or 0)
    distinct = lambda v: (v.get("stats") or {}).get("distinct", 0)
    by = [*([group] if group else []), *kinds]
    marked = any(_A_MARKER.search(n.replace("_", " ")) for n in variables)         # essays, each read by three examiners
    people = [n for n, v in variables.items() if n not in (*names, *by) and v["type"] != "date" and ENOUGH <= distinct(v) <= rows / 1.5 and (n == known_by(meta) or any(_A_PERSON.search(said) or marked and _IS_MARKED.search(said) for said in (n.replace("_", " "), v.get("label") or "")) and not _ABOUT_THEM.search(n.replace("_", " ")))]
    if not ENOUGH < rows <= MOST_ROWS:
        return
    if group:
        yield from _whole_places(files, meta, variables, names, group, kinds)
    if not people:
        return
    places = [n for n, v in variables.items() if n not in people and distinct(v) > 1 and _A_PLACE.search(n.replace("_", " "))]
    frame = in_use(files, meta, list(dict.fromkeys([*people, *names, *by, *places]))).dropna(subset=[*names, *by])
    for who in people:
        d = frame[frame[who].notna()]
        sizes = d.groupby([who, *by], observed=True).size()
        if len(d) < 0.8 * len(frame) or len(sizes) < ENOUGH or len(d) < 1.5 * len(sizes) or (sizes > 1).mean() < 0.5:
            continue
        if who != known_by(meta) and any((d.groupby(who, observed=True)[p].nunique() > 1).mean() > 0.5 for p in places):          # pupil 1 of every school is somebody else in each
            continue
        yield who, d


def allowed_for(files, meta: dict, variables: dict[str, dict], slots: dict[str, list[str]]) -> dict | None:
    """A model of many rows from a few people, with nothing chosen to say that
    their rows go together."""
    from .chooser import groups_in

    y, others = slots.get("outcome") or [], slots.get("predictors") or []
    if not y or not others or slots.get("cluster") or meta.get("weight") or variables[y[0]]["type"] == "date":
        return None
    if groups_in(variables[y[0]]) != 2 and (variables[y[0]]["type"] != "number" or variables[y[0]].get("measure") == "nominal"):          # no model of several groups takes them
        return None
    said = lambda n: variables[n].get("label") or n
    whole = (found for g in others if variables[g].get("measure") != "scale" for found in _whole_places(files, meta, variables, [y[0], *(n for n in others if n != g)], g))
    for who, d in chain(their_rows(files, meta, variables, list(dict.fromkeys([y[0], *others]))), whole):
        if int(d.groupby(who, observed=True)[y[0]].nunique().max()) > 1:
            return {"kind": "several_each", "variable": who, "fills": {"cluster": [who]},
                    "text": f"By {said(who)}, these {len(d):,} rows come from only {d[who].nunique():,}, several from each. Rows from the same one are alike, and a model that takes every row for a separate one is surer than it should be. "
                            f"Tally can allow for which rows go together.",
                    "fix_label": f"Allow for {said(who)}"}
    return None


_THE_ORDER = re.compile(r"(?<![a-z])(trial|go|day|week|month|year|visit|session|block|wave|round|lap|attempt)(?![a-z])", re.I), re.compile(r"(?<![a-z])(time|age|dose|hour|minute)(?![a-z])", re.I)


def _what_moves(names: list[str]) -> list[str]:
    """Of two amounts, the one that sets the pace first, such as the trial or the dose, and what came of it."""
    said = [n.replace("_", " ") for n in names]
    pace = [next((i for i, p in enumerate(_THE_ORDER) if p.search(s)), len(_THE_ORDER)) for s in said]
    return names[::-1] if pace[1] < pace[0] else names


def within_each(files, meta: dict, variables: dict[str, dict], names: list[str], allow: list[str]) -> dict | None:
    """Two amounts that both go up and down within each person, as mood and
    sleep do in a diary: averaging each one's rows would lose the link there
    is to find, and a correlation of all the rows takes them for so many
    people."""
    if meta.get("weight") or any(variables[n]["type"] != "number" or variables[n].get("measure") == "nominal" for n in names) or any(variables[n]["type"] == "date" for n in allow):
        return None
    said = lambda n: variables[n].get("label") or n
    of, y = _what_moves(names)
    for who, d in their_rows(files, meta, variables, list(dict.fromkeys([*names, *allow]))):
        if who not in allow and all((d.groupby(who, observed=True)[n].nunique() > 1).mean() > 0.5 for n in names):
            return {"kind": "several_each", "variable": who, "goal": "predict", "fills": {"outcome": [y], "predictors": [of, *allow], "cluster": [who]},
                    "text": f"By {said(who)}, these {len(d):,} rows come from only {d[who].nunique():,}, several from each. A correlation takes every row for a separate one, so chance can pass for a link, "
                            f"and what sets one apart from another can hide the link within each. Tally can ask how {said(y)} goes with {said(of)}, allowing for which rows go together.",
                    "fix_label": f"Allow for {said(who)}"}
    return None


def several_each(files, meta: dict, goal: str, variables: dict[str, dict], names: list[str], group: str | None, kinds: list[str] = ()) -> dict | None:
    """What to say where the tests would take many readings of a few people
    for as many people: trials in an experiment, or visits by a patient. For
    groups, someone has several rows in one; for a link between two amounts,
    one of the two is a fact about the person, the same in all their rows."""
    from .procedures import design_of_file
    from .transforms import aggregate_measure, count_name

    if design_of_file(meta)["weight"]:
        return None
    if group and len(names) == 1 and (variables[names[0]]["type"] == "text" or variables[names[0]].get("measure") == "nominal"):
        return several_answers_each(files, meta, goal, variables, names[0], group)
    if any(variables[n]["type"] != "number" for n in names):
        return None
    distinct = lambda v: (v.get("stats") or {}).get("distinct", 0)
    for who, d in their_rows(files, meta, variables, names, group, kinds):
        spread = [int(d.groupby(who, observed=True)[n].nunique().max()) for n in names]
        if not group and min(spread) > 1 or max(spread) == 1:            # within each person there is a link to find; or every row says the same
            continue
        whole = in_use(files, meta)
        whole = whole[whole[who].notna()].groupby(who, observed=True)
        steady = [n for n, v in variables.items() if n not in (who, group, *kinds, *names) and v["type"] in ("text", "number") and 1 < distinct(v) <= MOST_TIMES
                  and int(whole[n].nunique(dropna=False).max()) == 1 and not whole[n].first().isna().any()][:20]
        by, taken, fills = [who, *([group] if group else []), *kinds, *steady], [], []
        for n in names:
            taken.append(aggregate_measure(meta, variables, {"var": n, "fn": "mean"}, {*by, count_name(by), *taken})[2])
        fills = taken
        said = lambda n: variables[n].get("label") or n
        count = d[who].nunique()
        whole = in_one_group(d, who, group, said)
        return {"kind": "several_each", "variable": who, "goal": goal, "steady": [*steady, *kinds],
                "fills": {"outcome": fills, "groups": [group], **({"allow": list(kinds)} if kinds else {})} if group else {"vars": fills},
                "fix": {"op": "aggregate", "by": by, "measures": [{"var": n, "fn": "mean"} for n in names]},
                "text": f"{whole or f'By {said(who)}, these {len(d):,} rows come from only {count:,}, several from each.'} The tests here take every row for a separate one, so chance can pass for {'a difference' if group else 'a link'}. "
                        f"Tally can average {'each one’s ' + said(names[0]) if len(names) == 1 else 'the rows of each'}{f' in each group of {said(group)}' if group and not whole else ''}{f' and {in_a_line([said(k) for k in kinds])}' if kinds else ''} first, in a new file, and leave this one as it is.",
                "fix_label": "Average the rows of each first"}
    return None


THE_GOOD_ONE = re.compile(r"correct|right|yes|y|true|t|pass(?:ed)?|success(?:ful)?|hit|1", re.I)


def several_answers_each(files, meta: dict, goal: str, variables: dict[str, dict], name: str, group: str) -> dict | None:
    """As several_each, where what each row holds is an answer: right or
    wrong in 200 trials by ten people is ten people, and not 200. Each one
    has a percentage, where there are two answers to choose from."""
    from .transforms import aggregate_measure, answer_named, count_name

    for who, d in their_rows(files, meta, variables, [name], group):
        answers = d[name].value_counts()
        if d.groupby(who, observed=True)[name].nunique().max() == 1 or not 2 <= len(answers) <= MOST_TIMES:
            continue
        said = lambda n: variables[n].get("label") or n
        whole = in_one_group(d, who, group, said)
        found = {"kind": "several_each", "variable": who, "goal": goal,
                 "text": f"{whole or f'By {said(who)}, these {len(d):,} rows come from only {d[who].nunique():,}, several from each.'} The tests here take every row for a separate one, so chance can pass for a difference."}
        if len(answers) != 2:
            return {**found, "steady": []}
        chosen = next((a for a in answers.index if THE_GOOD_ONE.fullmatch(answer_named(variables[name], a).strip())), answers.index[-1])
        chosen = chosen.item() if hasattr(chosen, "item") else chosen
        share, by = {"var": name, "fn": "share", "is": chosen}, [who, group]
        called = answer_named(variables[name], chosen)
        return {**found, "steady": [], "text": f"{found['text']} Tally can work out each one’s percentage of “{called}”{'' if whole else f' in each group of {said(group)}'} first, in a new file, and leave this one as it is.",
                "fills": {"outcome": [aggregate_measure(meta, variables, share, {*by, count_name(by)})[2]], "groups": [group]},
                "fix": {"op": "aggregate", "by": by, "measures": [share]}, "fix_label": f"Work out each one’s % of “{called}”"}
    return None


def laid_out(files, meta: dict, variables: dict[str, dict], who: str, when: str, others: list[str]) -> tuple[dict, dict[str, list[str]]]:
    """The change that gives each person one row with a column for each time,
    and the columns it makes of each variable. What never changes for a person,
    such as their gender, stays beside them."""
    from .transforms import spread_names, times_in_order

    frame = in_use(files, meta)
    frame = frame[frame[who].notna()]
    groups = frame.groupby(who, observed=True)
    steady = [n for n in variables if n not in (who, when, *others) and int(groups[n].nunique(dropna=False).max()) == 1]
    ids = [who, *steady]
    names = spread_names(ids, others, times_in_order(frame[when], variables[when]))
    return {"op": "restructure", "to": "wide", "id": ids, "index": when, "vars": others}, {n: [names[k] for k in names if k[0] == n] for n in others}


def checked(found: dict | None, allow: list[str] | None) -> dict | None:
    """What several_each says, with its way on only where everything else
    that was picked goes into the new file."""
    if found and not set(allow or []) <= set(found.pop("steady")):
        return {k: v for k, v in found.items() if k in ("kind", "variable", "text")}
    return found


def by_rater(files, meta: dict, variables: dict[str, dict], picked: list[str]) -> dict | None:
    """A row for each rating, with who gave it in a column: the raters are
    to have a column each. What was rated is the column that never meets
    the same rater twice."""
    from .chooser import groups_in

    said = lambda n: variables[n].get("label") or n
    if len(picked) != 2 or all(variables[n].get("measure") == "scale" for n in picked):
        return None
    frame = in_use(files, meta)
    for who in sorted(picked, key=lambda n: (not _WHO_RATED.search(said(n).replace("_", " ")), variables[n]["type"] == "number")):
        given = next(n for n in picked if n != who)
        if variables[who].get("measure") == "scale" or not 2 <= groups_in(variables[who]) <= MOST_TIMES:
            continue
        for what in (n for n, v in variables.items() if n not in picked and v["type"] != "date"):
            pairs = frame[[what, who]].dropna()
            if len(pairs) < 0.9 * len(frame) or pairs.duplicated().any() or not 2 <= len(pairs) / max(1, pairs[what].nunique()) <= MOST_TIMES or pairs[what].nunique() < 3:
                continue
            fix, made = laid_out(files, meta, variables, what, who, [given])
            return {"kind": "rows_for_raters", "variable": who, "fills": {"raters": made[given]}, "fix": fix, "fix_label": f"Make a column for each {said(who)}",
                    "text": f"This file has a row for each rating: {said(what)} says what was rated, and {said(who)} says who by. This question needs one row for each thing rated, with a column for each of its raters. "
                            "Tally can lay it out so in a new file, and leave this one as it is."}
    return None


_WHO_RATED = re.compile(r"\b(raters?|coders?|judges?|observers?|readers?|reviewers?|assessors?|examiners?|graders?|annotators?|scorers?|markers?|methods?|devices?|instruments?|labs?|laborator(y|ies)|by|who)\b", re.I)


_ITS_UNIT = re.compile(r"(result )?(units?|uom)( of measure(ment)?)?", re.I)


def in_other_units(files, meta: dict, variables: dict[str, dict], who: str | None, what: str, given: str) -> dict | None:
    """Haemoglobin in g/L and potassium in mmol/L, in one column with the unit
    beside each: which of them is the higher is no question."""
    said = lambda n: str(variables[n].get("label") or n)
    unit = next((n for n in variables if n not in (what, given) and variables[n]["type"] == "text" and _ITS_UNIT.fullmatch(said(n).replace("_", " ").strip())), None)
    if unit is None or variables[given]["type"] != "number":
        return None
    d = in_use(files, meta, [what, unit, given]).dropna()
    each = d.groupby(what, observed=True)[unit].agg(["nunique", "first"])
    if not len(each) or each["nunique"].max() > 1 or each["first"].nunique() < 2:
        return None
    a, b = each.index[0], each.index[(each["first"] != each["first"].iloc[0]).argmax()]
    named = lambda x: (variables[what].get("values") or {}).get(str(x), x)
    text = f"{said(given)} is not in one unit: “{named(a)}” is in {each.loc[a, 'first']} and “{named(b)}” in {each.loc[b, 'first']}. Which of them is higher says nothing. "
    if who is None:
        return {"kind": "in_other_units", "variable": what, "goal": "describe", "fills": {"vars": [given], "by": [what]}, "text": f"{text}Each can be described by itself.", "fix_label": f"Describe each {said(what)} by itself"}
    fix, made = laid_out(files, meta, variables, who, what, [given])
    return {"kind": "in_other_units", "variable": what, "goal": "describe", "fills": {"vars": made[given], "by": []}, "fix": fix, "fix_label": f"Make a column for each {said(what)}",
            "text": f"{text}With a row for each {said(who)} and a column for each {said(what)}, any of them can be compared between groups or set beside another."}


def arm_and_visit(files, meta: dict, variables: dict[str, dict], who: str, others: list[str]) -> list[str]:
    """Of the predictors of a model of the same people again and again, the
    one that never changes for any of them and the one that says which time
    each row is from: arm, then visit. [] where there are no such two. What a
    trial asks is whether the arms came apart over the visits."""
    from .chooser import groups_in

    few = [n for n in others if n in variables and variables[n]["type"] != "date" and 2 <= groups_in(variables[n]) <= MOST_TIMES]
    if len(few) < 2 or who not in variables:
        return []
    d = in_use(files, meta, [who, *few]).dropna(subset=[who])
    each = d.groupby(who, observed=True)
    steady = [n for n in few if int(each[n].nunique().max()) == 1]
    times = [n for n in few if n not in steady and not d[[who, n]].dropna().duplicated().any()]
    if not len(steady) == 1 == len(times) or len(d[[steady[0], times[0]]].dropna().drop_duplicates()) < d[steady[0]].nunique() * d[times[0]].nunique():          # an arm nobody saw at one of the visits
        return []
    return [steady[0], times[0]]


def at_each_visit(files, meta: dict, variables: dict[str, dict], y: str, groups: list[str]) -> dict | None:
    """A trial's arms at each of its visits: of two groupings, one is the
    same in all of a person's rows and the other says which visit each is
    from. A test of both that takes the rows for different people misses that
    each is there at every visit."""
    from .chooser import groups_in

    if variables[y]["type"] != "number" or variables[y].get("measure") == "nominal" or any(variables[n]["type"] == "date" or not 2 <= groups_in(variables[n]) <= MOST_TIMES for n in groups):
        return None
    said = lambda n: variables[n].get("label") or n
    for when, arm in (groups, groups[::-1]):
        if (who := who_comes_back(files, meta, variables, when, [y, arm], named=True)) is None:
            continue
        fix, made = laid_out(files, meta, variables, who, when, [y])
        d = in_use(files, meta, [who, when, arm, y]).dropna()
        gone = int((d.groupby(who, observed=True)[when].nunique() < d[when].nunique()).sum())
        if arm in fix["id"] and gone >= 0.05 * d[who].nunique() and variables[who]["type"] in ("text", "number") and arm_and_visit(files, meta, variables, who, [arm, when]):
            if (d.groupby(who, observed=True)[y].nunique() > 1).mean() <= 0.5:
                continue
            return {"kind": "same_people", "variable": when, "goal": "predict", "fills": {"outcome": [y], "predictors": [arm, when], "cluster": [who]},
                    "text": f"By {said(who)}, the same ones come back for each {said(when)}, and each is in one group of {said(arm)} throughout. The test here takes every row for somebody different. "
                            f"Of the {d[who].nunique():,}, {gone:,} {'has' if gone == 1 else 'have'} no {said(y)} for one {said(when)} or more. "
                            f"Tally can ask whether {said(y)} changed differently in the groups of {said(arm)} with a model that keeps those too.",
                    "fix_label": "Follow each of them through"}
        if arm in fix["id"] and (in_use(files, meta).groupby(who, observed=True)[y].nunique() > 1).mean() > 0.5:            # not their age, the same at every visit
            return {"kind": "same_people", "variable": when, "goal": "repeated", "fills": {"measures": made[y], "groups": [arm]}, "fix": fix,
                    "text": f"By {said(who)}, the same ones come back for each {said(when)}, and each is in one group of {said(arm)} throughout. The test here takes every row for somebody different. "
                            f"Tally can lay the file out with one row for each, and ask whether {said(y)} changed differently in the groups of {said(arm)}.",
                    "fix_label": "Follow each of them through"}
    return None


def caution(files, meta: dict, goal: str, variables: dict[str, dict], slots: dict[str, list[str]]) -> dict | None:
    """What to say, for a goal of the guide, of variables picked from a file
    with a row for each time."""
    from .chooser import groups_in

    said = lambda n: variables[n].get("label") or n
    if goal == "repeated":
        measures = slots.get("measures") or []
        when = next((n for n in measures if tells_when(files, meta, variables[n])), None)
        sure = when is not None
        if not sure:            # groups and an amount: two times would both be amounts
            amounts = [n for n in measures if variables[n]["type"] == "number" and variables[n].get("measure") == "scale"]
            when = next((n for n in measures if amounts and n not in amounts and variables[n]["type"] != "date" and 2 <= groups_in(variables[n]) <= MOST_TIMES
                         and not (variables[n]["type"] == "number" and not variables[n].get("values") and any(but_one_word(variables[n], variables[a]) for a in amounts))), None)
        others = [n for n in measures if n != when]
        if when is None or not others:
            return None
        who = who_comes_back(files, meta, variables, when, others, named=not sure)
        if who is None and (found := checked(several_each(files, meta, "groups", variables, others, when), slots.get("groups"))) and "fix" in found:         # many goes at each time: one figure for each first
            return {**found, "goal": goal, "fills": {"measures": [*found["fills"]["outcome"], when], "groups": slots.get("groups") or []}}
        if who is None:
            return {"kind": "rows_for_times", "variable": when, "goal": "groups", "fills": {"outcome": others, "groups": [when]},
                    "text": (f"{said(when)} says which time each row is from, and nothing in this file says that the same people come back. So compare the times as groups of different people. "
                             "To follow the same people, the file needs a column that says who each row is about.") if sure else
                            f"{said(when)} is a set of groups and {said(others[0])} is a number, so they are not one thing measured twice. The groups can be compared on the number instead.",
                    "fix_label": f"Compare the groups of {said(when)}"}
        fix, made = laid_out(files, meta, variables, who, when, others)
        between = [n for n in slots.get("groups") or [] if n in fix["id"]]
        return {"kind": "rows_for_times", "variable": when, "fills": {"measures": made[others[0]], "groups": between}, "fix": fix,
                "text": f"This file has a row for each time: {said(who)} says who, and {said(when)} says when. This question needs one row for each, with a column for every time. Tally can lay it out so in a new file, and leave this one as it is.",
                "fix_label": "Make a column for each time"}
    if goal == "agree":
        return by_rater(files, meta, variables, slots.get("raters") or [])
    if goal == "groups" and len(slots.get("groups") or []) == 2 and len(slots.get("outcome") or []) == 1 and not slots.get("allow"):
        return at_each_visit(files, meta, variables, slots["outcome"][0], slots["groups"])
    if goal == "groups" and len(slots.get("groups") or []) == 1 and slots.get("outcome"):
        when, others = slots["groups"][0], [n for n in slots["outcome"] if n != slots["groups"][0]]
        if not others or variables[when]["type"] == "date" or not 2 <= groups_in(variables[when]) <= MOST_TIMES:
            return None
        who = who_comes_back(files, meta, variables, when, [*others, *(slots.get("allow") or [])], named=True)
        if one := in_other_units(files, meta, variables, who, when, others[0]):
            return one
        if who is None:
            from .chooser import OF_A_KIND
            kinds = [n for n in slots.get("allow") or [] if OF_A_KIND.search(f"{n} {said(n)}".replace("_", " ")) and variables[n].get("measure") != "scale"]
            return checked(several_each(files, meta, goal, variables, others, when, kinds), slots.get("allow"))
        fix, made = laid_out(files, meta, variables, who, when, others)
        return {"kind": "same_people", "variable": when, "goal": "repeated", "fills": {"measures": made[others[0]]}, "fix": fix,
                "text": f"By {said(who)}, the same {'ones' if (things := _NOT_PEOPLE.search(said(who).replace('_', ' '))) else 'people'} are in more than one group of {said(when)}. The tests here take the groups for different {'ones' if things else 'people'}, and can miss a change that comparing each with themselves would find.",
                "fix_label": "Compare each with themselves"}
    if goal == "relate" and len(slots.get("vars") or []) == 2:
        return checked(several_each(files, meta, goal, variables, slots["vars"], None), slots.get("allow")) or within_each(files, meta, variables, slots["vars"], slots.get("allow") or [])
    if goal == "predict":
        return allowed_for(files, meta, variables, slots)
    return None
