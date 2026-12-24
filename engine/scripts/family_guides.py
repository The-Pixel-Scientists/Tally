# SPDX-License-Identifier: Apache-2.0
"""Write the part of each analysis family's guide page (docs/guide/) that
the engine's catalogue says: for each analysis, the question it answers,
what goes in each box, its options and what it does with a weight.

The rest of each page (what the family is for, and the method notes) is
written by hand and kept: this only rewrites the text between the two
markers below. A family with no page yet gets one, with places marked for
the words to be written. The engine's tests fail when a page is behind the
catalogue (tests/test_family_guides.py), so run this after changing an
analysis's slots or options.

Run from engine/: uv run python scripts/family_guides.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ENGINE = Path(__file__).resolve().parent.parent
GUIDE = ENGINE.parent / "docs" / "guide"
START = "<!-- The analyses: written by engine/scripts/family_guides.py from the catalogue. Edit the analyses, not this. -->"
END = "<!-- End of the analyses. -->"
MEASURES = ("nominal", "ordinal", "scale")


def slug(label: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")


def joined(words: list[str], last: str = "or") -> str:
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} {last} {words[-1]}"


WORDS = ("none", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")


def n(x: int) -> str:
    return WORDS[x] if x < len(WORDS) else str(x)


def how_many(lo: int, hi: int | None) -> str:
    if lo == 0:
        return "optional" if hi == 1 else f"optional, up to {n(hi)}" if hi else "optional, any number"
    if hi == lo:
        return "one" if lo == 1 else f"exactly {n(lo)}"
    if hi is None:
        return f"{n(lo)} or more"
    return f"{n(lo)} or {n(hi)}" if hi == lo + 1 else f"{n(lo)} to {n(hi)}"


def what_fits(slot: dict) -> str:
    measures = [m for m in MEASURES if m in slot["measures"]]
    said = "any measure" if len(measures) == 3 else joined(measures) + (" measures" if len(measures) > 1 else " measure")
    types = set(slot["types"])
    if types == {"number"}:
        said += ", numbers only"
    elif types == {"number", "text"}:
        said += ", numbers or text"
    if slot.get("two"):
        said += ", or a question with two answers"
    return said


def option_line(o: dict) -> str:
    label, kind, default = o["label"], o["type"], o.get("default")
    if kind == "check":
        line = f"**{label}**: {'on' if default else 'off'} to start with."
    elif kind == "select":
        names = [f"“{c['label']}”" + (" (to start with)" if c["value"] == default else "") for c in o["choices"]]
        line = f"**{label}**: {joined(names)}."
    elif kind == "checks":
        start = [f"“{c['label']}”" for c in o["choices"] if c["value"] in (default or [])]
        every = [f"“{c['label']}”" for c in o["choices"]]
        line = f"**{label}**: any of {joined(every, 'and')}" + (f"; to start with, {joined(start, 'and')}." if start else ".")
    elif kind == "number":
        bounds = [] if o.get("min") is None else [f"from {fmt(o['min'])}"]
        bounds += [] if o.get("max") is None else [f"to {fmt(o['max'])}"]
        line = f"**{label}**: a number" + (f" {' '.join(bounds)}" if bounds else "") + ("" if default is None else f"; {fmt(default)} to start with") + "."
    elif kind == "paths":
        line = f"**{label}**: for each outcome in the model, tick the variables and factors that lead to it."
    elif kind == "groups":
        line = f"**{label}**: the variables sorted into groups you name; one group with all of them to start with."
    elif kind == "targets":
        line = f"**{label}**: a figure for each category."
    else:
        line = f"**{label}**: text" + (f"; “{default}” to start with" if default else "") + "."
    if o.get("hint"):
        line += f" {o['hint'].rstrip('.')}."
    return line


def fmt(x) -> str:
    return str(int(x)) if isinstance(x, float) and x.is_integer() else str(x)


WEIGHTS = {
    "survey": "With a weight on, it gives weighted figures, with standard errors that follow the file's strata and clusters when it has them.",
    "no margins": "With a weight on, it gives weighted figures. It gives no margins of error, so strata and clusters change nothing.",
    "ignored": "It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.",
    "none": "It reads no cases, so a weight makes no difference.",
}


def analyses(procs: list[dict]) -> str:
    out = [START, ""]
    for p in procs:
        out += [f"### {p['title']}", "", f"*{p['question']}*", ""] + ([p["about"], ""] if p.get("about") else [])
        if p["slots"]:
            out.append("What goes in its boxes:")
            out.append("")
            for s in p["slots"]:
                label = re.sub(r"\s*\(optional\)$", "", s["label"])
                hint = f" {s['hint'].rstrip('.')}." if s.get("hint") else ""
                out.append(f"- **{label}** ({how_many(s['min'], s['max'])}): {what_fits(s)}.{hint}")
            out.append("")
        if p["options"]:
            out.append("Its options:")
            out.append("")
            out += [f"- {option_line(o)}" for o in p["options"]]
            out.append("")
        if p.get("needs_file", True) and p.get("weights") == "none":
            out += ["The weight on the file plays no part in it, unless you name it.", ""]
            continue
        out += [WEIGHTS.get(p.get("weights") or "none", WEIGHTS["none"]) if p.get("needs_file", True) else WEIGHTS["none"], ""]
    out.append(END)
    return "\n".join(out)


def skeleton(label: str) -> str:
    return (f"# {label}\n\nTo write: what this family is for, in a paragraph.\n\n## Method notes\n\nTo write.\n\n"
            f"## The analyses\n\n{START}\n{END}\n\n---\n\nThis page is licensed under [CC BY 4.0](../../LICENSE-docs), as is the rest of `docs/`.\n")


def pages() -> dict[Path, str]:
    """Each family's page as it should be, from what is on disk now."""
    sys.path.insert(0, str(ENGINE))
    from tally_engine.procedures import FAMILIES, load_all

    every = [p.to_dict() for p in load_all().values()]
    for d, p in zip(every, load_all().values()):
        d["weights"] = p.weights if p.margins else "no margins"
    want = {}
    for fid, label in FAMILIES:
        path = GUIDE / f"{slug(label)}.md"
        text = path.read_text(encoding="utf-8") if path.exists() else skeleton(label)
        before, rest = text.split(START, 1)
        after = rest.split(END, 1)[1]
        want[path] = before + analyses([d for d in every if d["family"] == fid]) + after
    return want


if __name__ == "__main__":
    for path, text in pages().items():
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists() or path.read_text(encoding="utf-8") != text:
            path.write_text(text, encoding="utf-8")
            print("wrote", path.relative_to(ENGINE.parent))
