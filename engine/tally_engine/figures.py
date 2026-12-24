"""A Report's figures, for a document to take and keep up with (issue #407).

A document that quotes a survey needs its numbers, tables and charts, and
needs to find each of them again after the analysis is run once more. This
module writes them for that: figures.json, which every saved project
(.tally, project.py) carries, and which can be downloaded on its own for a
writer who should not have the data. Quoin, the writing app, reads both.
The format is written down for other programs in docs/FIGURES.md.

  - Every figure is given as the Report shows it, already rounded, so a
    document says what Tally says. A number hidden as too small is its star
    here too, and no unrounded number stands beside it.
  - Every figure has a name made of words: the result's id, which running
    it again keeps, then the table, the row and the column. When one of
    them goes, its name goes, and a document can say so. Were they counted
    instead, a new row would put another number in an old one's place. Where
    two are called the same, each says how many there are, so both names go
    when one of them does.
  - Each result says how it was made: the analysis, the choices, how the
    file was read, and a mark for the data it was read from. With the
    project it came from, that is enough to work it out again and compare.

There are never rows of data in it, and no mark that is of one variable
alone: such a mark could be tried against every possible answer, and would
give away a count that is hidden.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter

from . import __version__
from .datasets import Problem, iso
from .export import cell_text, chart_words, edited, in_reading_order, own, printable, section_rows, source_line, table_cells
from .results import column_names, context_words

FORMAT = "tally-figures"
VERSION = 1
MEMBER = "figures.json"
MOST = 128 * 1024 * 1024        # what a reader takes: over this, the charts' pictures are left out, the largest first
MOST_PICTURE = 2_000_000        # characters of one chart's picture
NAMING = ("text", "auto")       # the formats of a first column that names its rows: words, or codes and times


def _names(said: list[str | None]) -> list[str | None]:
    """Words as names that nothing else there has, None where there are none.
    Two of a kind are "North (1 of 2)" and "North (2 of 2)": were the first
    plain "North", the second would take its name when the first is gone."""
    words = [None if s is None else " ".join(str(s).split()) or "(no name)" for s in said]
    taken = set(words)
    of, seen = Counter(words), Counter()
    out: list[str | None] = []
    for w in words:
        if w is None or of[w] == 1:
            out.append(w)
            continue
        seen[w] += 1
        name = f"{w} ({seen[w]} of {of[w]})"
        while name in taken:        # words that end so themselves
            name += "*"
        taken.add(name)
        out.append(name)
    return out


def _headings(said: list[str]) -> list[str]:
    """The headings of a printed table, no two the same, since a document
    finds a printed column by its heading. One with no words, as the one over
    the names of the rows is, is spaces, which print as nothing."""
    out: list[str] = []
    for h in said:
        words = name = " ".join(str(h).split())
        n = 1
        while name in out:
            n += 1
            name = f"{words} ({n})" if words else name + " "
        out.append(name)
    return out


def _rows(block: dict) -> tuple[list[str | None], list[int]]:
    """What each row of a table is called, None for one that only names the
    rows under it, and the places of the columns the names are made of: the
    part of the table a row is in, its first cell, and any name that runs
    down beside it. Rows that would be called the same are told apart by the
    next column of words, then by one such as a time. A figure is never part
    of a name, since it changes with the data and the row would be lost: the
    rows of a table that begins with one are counted, and say of how many."""
    cols, sections = block["columns"], set(section_rows(block))
    if not cols or not (cols[0].get("format") in NAMING or any(isinstance(row.get(cols[0]["key"]), str) for row in block["rows"])):
        return [None if i in sections else "Row" for i in range(len(block["rows"]))], []
    names = [0, *(j for j, c in enumerate(cols) if j and c.get("merge"))]
    further = [j for j, c in enumerate(cols) if j not in names and c.get("format") == "text"] + [j for j, c in enumerate(cols) if j == 1 and c.get("format") == "auto"]
    within, first = "", ""
    heads: list[tuple[str, str] | None] = []
    for i, row in enumerate(block["rows"]):
        said = row.get("_plain") or cell_text(row, cols[0])
        if i in sections:
            within, first = said, ""
            heads.append(None)
            continue
        first = said or first       # left empty under a name that runs down
        heads.append((within, first))
    while True:
        out = [None if h is None else ", ".join(w for w in [*h, *(cell_text(row, cols[j]) for j in names[1:])] if w) for h, row in zip(heads, block["rows"])]
        called = [name for name in out if name is not None]
        if not further or (len(set(called)) == len(called) and all(called)):
            return out, names
        names.append(further.pop(0))


def _table(block: dict) -> dict:
    """A table twice over: "print" has its headings and rows of cells as
    they are read, and "cells" leads by a row's name and a column's to one
    figure. "rows" and "columns" say what each printed one is called there,
    None for one that holds no figures of its own."""
    cols = block["columns"]
    said, naming = _rows(block)
    rows = _names(said)
    plain = column_names({**block, "columns": [{**c, "label": c.get("plain") or c.get("label")} for c in cols]})
    columns = _names([None if j in naming else h for j, h in enumerate(plain)])
    cells = {name: {c: text for c, col in zip(columns, cols) if c is not None and (text := cell_text(row, col))}
             for name, row in zip(rows, block["rows"]) if name is not None}
    return {"title": block.get("title") or "", "rows": rows, "columns": columns, "cells": cells,
            "print": [_headings(column_names(block)), *table_cells(block)], "notes": [str(n) for n in block.get("footnotes") or []]}


def made(result: dict) -> dict:
    """How a result was made, for a person to read and a program to repeat:
    replay.replay() takes the data, "reading", "analysis" and "choices"."""
    out = {"analysis": result.get("procedure"), "choices": result.get("spec"), "reading": result.get("reading"),
           "at": result.get("at") or "", "in_words": context_words(result.get("context"))}
    if isinstance(result.get("plugin"), dict):
        out["plugin"] = {k: result["plugin"].get(k) for k in ("name", "version") if result["plugin"].get(k)}
    return out


def _result(result: dict, words: dict[str, dict], pictures: dict[str, str]) -> dict:
    found: dict[str, list[tuple[str, object]]] = {"sentence": [], "table": [], "chart": []}
    part = ""                   # the group of a split file the blocks are about
    for i, block in in_reading_order(result):
        kind = block.get("type")
        if kind == "heading":
            part = block.get("text") or ""
        elif kind in found:
            chart = block.get("chart") or {}
            name = "Finding" if kind == "sentence" else (chart if kind == "chart" else block).get("title") or kind.capitalize()
            about = block.get("about") or ""            # the measure it is of, unless its title says so
            name = ": ".join(w for w in (part, "" if re.search(rf"(?<!\w){re.escape(about)}(?!\w)", name) else about, name) if w)
            if kind == "sentence":
                shown = block.get("text") or ""
            elif kind == "table":
                shown = _table(block)
            else:
                key = f"{result.get('id')}/{i}"
                svg = pictures.get(key)
                shown = {"title": chart.get("title") or "", "headline": chart.get("headline") or "",
                         "description": (words.get(key) or {}).get("description") or chart.get("description") or "",
                         "source": source_line(chart), "svg": svg if svg and len(svg) <= MOST_PICTURE else None}
            found[kind].append((name, shown))
    sentences, tables, charts = (dict(zip(_names([n for n, _ in of]), [shown for _, shown in of])) for of in found.values())
    return {"title": result.get("title") or "Result", "sentences": sentences, "tables": tables, "charts": charts}


def mark(result: dict) -> str:
    """The same for two results that say the same: a SHA-256 of the
    sentences and tables. Charts are left aside, since they are drawn from
    the same figures and only the app can draw them, so the engine alone can
    work a result out again and hold it against this."""
    seen = {k: result[k] for k in ("title", "sentences", "tables")}
    return hashlib.sha256(json.dumps(seen, sort_keys=True, ensure_ascii=False).encode("utf-8", "replace")).hexdigest()


def build(meta: dict, items: list[dict], old: dict[str, str] | None = None, charts=None, pictures=None, data: str | None = None) -> dict:
    """The figures of the results in a Report, without those left out of it.
    old: the results the file has moved on from (fresh.out_of_date). charts,
    pictures: what the page says of each chart, and its drawing as SVG, by
    "<result id>/<block>". data: a mark (SHA-256) for the project's data."""
    words = chart_words(charts)
    drawn = {k: v for k, v in pictures.items() if isinstance(v, str) and v.lstrip().startswith("<svg")} if isinstance(pictures, dict) else {}
    results: dict[str, dict] = {}
    for item in printable(edited([r for r in items if not own(r) and not r.get("left_out")])):
        shown = _result(item, words, drawn)
        results[str(item.get("id"))] = {**shown, "mark": mark(shown), "out_of_date": (old or {}).get(item.get("id")), "made": {**made(item), "data": data}}
    return {"format": FORMAT, "version": VERSION, "engine": __version__, "name": meta.get("name") or "", "saved_at": iso(), "results": results}


def packed(figures: dict) -> bytes:
    """As a file's bytes. When it is more than a reader takes, the largest
    pictures are left out first; the numbers and tables always stay."""
    def bytes_of() -> bytes:
        return json.dumps(figures, ensure_ascii=False, indent=1).encode("utf-8", "replace")

    out = bytes_of()
    if len(out) <= MOST:
        return out
    held = sorted((c for r in figures["results"].values() for c in r["charts"].values() if c["svg"]), key=lambda c: -len(c["svg"]))
    over = len(out) - MOST
    for c in held:
        if over <= 0:
            break
        over -= len(c["svg"])
        c["svg"] = None
    out = bytes_of()
    if len(out) > MOST:
        raise Problem("These results are too large to save as figures for a document. Leave out some with very long tables.")
    return out
