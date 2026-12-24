"""One report for each group: a finished Report run again on the cases of
one country, region or wave at a time, to download a file for each.

groups() says which groups a variable has. report() runs the Report on one
of them. Nothing it makes joins the file's own output: it is held here
(Held), only until the page has drawn the charts and sent them back with
the download.

The headings, notes and changes to charts come along. A figure quoted in a
note becomes the group's own. A chart's headline and the notes on its marks
do not come along when a person typed them: "Most live in the North" was
written about everyone, and may not be true of the group.
"""

from __future__ import annotations

import secrets
import threading
from collections import OrderedDict

from .datasets import Problem, code_key
from .procedures import Ctx, within_words

MOST_GROUPS = 200
HELD = 2                            # the report being downloaded, and one before it in case a download is still reading


def _levels(ctx: Ctx, name: str) -> tuple[list, dict]:
    if ctx.var(name)["type"] == "date":
        raise Problem(f"{ctx.short(name)} holds dates. Choose a variable with groups, such as the year or the wave.")
    answers = ctx.frame([name])[name]
    levels = ctx.levels(name, answers)
    if not levels:
        raise Problem(f"No case has an answer to {ctx.short(name)}.")
    if len(levels) > MOST_GROUPS:
        raise Problem(f"{ctx.short(name)} has {len(levels):,} different values, and this makes up to {MOST_GROUPS} files. Cut it into bands first (Change, Cut into bands).")
    return levels, answers.value_counts().to_dict()


def groups(files, meta: dict, name: str) -> dict:
    """The groups of a variable among the cases selected: {title, groups:
    [{at, label, n}]}, n the cases in each that an analysis could use."""
    ctx = Ctx(files, meta)
    levels, counts = _levels(ctx, name)
    return {"title": ctx.short(name), "groups": [{"at": code_key(v), "label": ctx.vlabel(name, v), "n": int(counts[v])} for v in levels]}


def only(files, meta: dict, name: str, at: str) -> dict:
    """The file's description, narrowed to one group of a variable."""
    levels, _ = _levels(Ctx(files, meta), name)
    value = next((v for v in levels if code_key(v) == at), None)
    if value is None:
        raise Problem("No case is in that group now.", 404)
    narrowed = {**meta, "within": {"var": name, "value": value}}
    ctx = Ctx(files, narrowed)
    # "Region: North" is a cover's title. "country: Kenya", the variable's name for want of a label, reads as code there.
    named = str((ctx.var(name).get("label") or "")).strip()
    return {**narrowed, "titled": within_words(ctx) if named else f"{meta.get('name') or name}: {ctx.vlabel(name, value)}"}


def alike(files, meta: dict, results: list[dict]) -> list[dict]:
    """The results that had nothing to compare in this group, because its
    cases gave fewer than two different answers to a variable they set side
    by side: [{title, var}]. A region has one answer inside a region."""
    ctx = Ctx(files, meta)
    out = []
    for r in results:
        names = list(dict.fromkeys(n for slot in ((r.get("spec") or {}).get("slots") or {}).values() for n in slot))
        for n in names:
            v = ctx.vars.get(n)
            if v is None or v["type"] == "date" or v.get("measure") == "scale" or (len(names) < 2 and n != meta["within"]["var"]):
                continue
            if ctx.frame([n])[n].nunique() < 2:
                out.append({"title": r["title"], "var": ctx.short(n)})
                break
    return out


def told_of_everyone(item: dict) -> dict:
    """A result without the words on its charts that may be true only of all the cases."""
    edits = {k: {name: v for name, v in e.items() if name not in ("headline", "notes")} for k, e in (item.get("chart_edits") or {}).items()}
    return {**item, "chart_edits": {k: e for k, e in edits.items() if e}}


def in_report(items: list[dict]) -> list[dict]:
    """What the Report holds, and any result left out of it that a note quotes a figure from."""
    words = " ".join(str(i.get(key) or "") for i in items if not i.get("left_out") for key in ("text", "note"))
    return [i for i in items if not i.get("left_out") or (i.get("id") and f"{{{{figure:{i['id']}/" in words)]


class Held:
    """Reports made for a group, until their downloads have been made."""

    def __init__(self):
        self._made: OrderedDict[str, tuple[str, dict, list[dict]]] = OrderedDict()
        self._turn = threading.Lock()

    def keep(self, file_id: str, meta: dict, items: list[dict]) -> str:
        key = secrets.token_hex(8)
        with self._turn:
            self._made[key] = (file_id, meta, items)
            while len(self._made) > HELD:
                self._made.popitem(last=False)
        return key

    def get(self, file_id: str, key: str) -> tuple[dict, list[dict]]:
        with self._turn:
            found = self._made.get(key)
        if found is None or found[0] != file_id:
            raise Problem("The report for that group is no longer here. Make it again.", 404)
        return found[1], found[2]
