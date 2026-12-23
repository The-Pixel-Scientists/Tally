# SPDX-License-Identifier: AGPL-3.0-or-later
"""A person's notes in the output, as the Report's editor writes them (#93):
a small piece of Markdown with paragraphs, bulleted and numbered lists,
bold, italic and links. The same subset as app/src/report/richText.ts, read
here for the exports. Notes written before there was an editor are plain
text and read as paragraphs, their line breaks kept."""

from __future__ import annotations

import html
import re

BULLET = re.compile(r"^\s*[-*+]\s+(.*)$")
NUMBER = re.compile(r"^\s*\d{1,3}[.)]\s+(.*)$")
LINK = re.compile(r"^\[([^\]]*)\]\(([^)\s]+)\)")
FIGURE = re.compile(r"^\{\{figure:([0-9A-Za-z_-]+/\d+/\d+/[^\s{}/]+)\}\}")
FIGURES = re.compile(r"\{\{figure:([0-9A-Za-z_-]+)(/\d+/\d+/[^\s{}/]+)\}\}")


def safe_href(url: str) -> str | None:
    """Only links a reader can safely follow."""
    url = url.strip()
    return url if re.match(r"^(https?:|mailto:)", url, re.IGNORECASE) else None


def inline(text: str) -> list[dict]:
    """Spans of a paragraph: {text, bold?, italic?, href?} or {br: True}."""
    spans: list[dict] = []
    bold = italic = False
    buf = ""

    def push(**extra):
        nonlocal buf
        if buf:
            span = {"text": buf, **({"bold": True} if bold else {}), **({"italic": True} if italic else {}), **extra}
            spans.append(span)
        buf = ""

    i = 0
    while i < len(text):
        c = text[i]
        nxt = text[i + 1] if i + 1 < len(text) else ""
        prev = text[i - 1] if i > 0 else ""
        if c == "\\" and nxt:
            if nxt == "\n":
                push()
                spans.append({"text": "", "br": True})
            else:
                buf += nxt
            i += 2
            continue
        if c == "\n":
            push()
            spans.append({"text": "", "br": True})
        elif c in "*_" and nxt == c:
            push()
            bold = not bold
            i += 1
        elif c in "*_" and (italic or (nxt and not nxt.isspace())):
            if c == "_" and (prev.isalnum() or prev == "_") and (nxt.isalnum() or nxt == "_"):
                buf += c                            # an underscore inside a word is just an underscore
            else:
                push()
                italic = not italic
        elif c == "{" and (m := FIGURE.match(text[i:])):
            push()
            spans.append({"text": "", "figure": m.group(1), **({"bold": True} if bold else {}), **({"italic": True} if italic else {})})
            i += len(m.group(0))
            continue
        elif c == "[" and (m := LINK.match(text[i:])):
            push()
            href = safe_href(m.group(2))
            buf = re.sub(r"\\(.)", r"\1", m.group(1))
            push(**({"href": href} if href else {}))
            i += len(m.group(0))
            continue
        else:
            buf += c
        i += 1
    push()
    out = []
    for k, s in enumerate(spans):
        if k + 1 < len(spans) and spans[k + 1].get("br") and not s.get("br"):
            s = {**s, "text": re.sub(r" {2,}$", "", s["text"])}
        if s.get("br") or s.get("figure") or s["text"]:
            out.append(s)
    return out


def note_blocks(text: str) -> list[dict]:
    """The note as blocks: {"kind": "p", "spans"} or {"kind": "ul"|"ol", "items"}."""
    blocks: list[dict] = []
    for chunk in re.split(r"\n\s*\n", (text or "").replace("\r\n", "\n").replace("\r", "\n")):
        lines = [line for line in chunk.split("\n") if line.strip()]
        if not lines:
            continue
        lst: dict | None = None
        para: list[str] = []
        for line in [*lines, None]:
            if line is None or BULLET.match(line) or NUMBER.match(line):
                if para:                            # a paragraph ends where a list or the chunk does
                    blocks.append({"kind": "p", "spans": inline("\n".join(para))})
                    para = []
                if line is None:
                    break
            m = BULLET.match(line)
            n = None if m else NUMBER.match(line)
            kind = "ul" if m else "ol" if n else None
            if kind:
                if not lst or lst["kind"] != kind:
                    lst = {"kind": kind, "items": []}
                    blocks.append(lst)
                lst["items"].append(inline((m or n).group(1)))
            elif lst and re.match(r"^\s{2,}\S", line):
                lst["items"][-1].extend([{"text": "", "br": True}, *inline(line.strip())])
            else:
                lst = None
                para.append(line)
    return blocks


def figure_place(ref: str) -> tuple[str, int, int, str] | None:
    """A figure's place, from its reference: result id, block, row and column key."""
    from urllib.parse import unquote

    parts = ref.split("/")
    if len(parts) != 4 or not parts[1].isdigit() or not parts[2].isdigit():
        return None
    return parts[0], int(parts[1]), int(parts[2]), unquote(parts[3])


def split_groups(result: dict) -> list[str | None]:
    """The group of a split file each block of a result is about, as its
    heading names it ("Wave = 1"); None for what is about every case. The
    first heading of a split result is a group's, and the others begin as it
    does: an analysis may put headings of its own in between."""
    blocks = result.get("blocks") or []
    group, begins, out = None, None, []
    split = (result.get("context") or {}).get("split")
    for b in blocks:
        if split and b.get("type") == "heading":
            text = str(b.get("text") or "")
            begins = begins or text.split(" = ")[0] + " = "
            if text.startswith(begins):
                group = text
        out.append(group)
    return out


def same_tables(before: dict, after: dict) -> dict[int, int]:
    """Where each table of a result is in a new run of it: the same title,
    else the same place among the tables if there are as many. An update to
    Tally may have put a sentence or a chart in between. On a split file a
    table is only ever the same group's: every group's have the same titles."""
    def tables(result):
        by_group: dict[str | None, list] = {}
        for i, (b, group) in enumerate(zip(result.get("blocks") or [], split_groups(result))):
            if b.get("type") == "table":
                by_group.setdefault(group, []).append((i, b.get("title")))
        return by_group
    out, theirs = {}, tables(after)
    for group, old in tables(before).items():
        new = theirs.get(group, [])
        left = list(new)
        for i, title in old:
            k = next((k for k, (_, other) in enumerate(left) if other == title), None)
            if k is not None:
                out[i] = left.pop(k)[0]
        if len(old) == len(new):
            for (i, _), (j, _) in zip(old, new):
                if i not in out and j not in out.values():
                    out[i] = j
    return out


def _rows(table: dict) -> list[tuple]:
    """What each row of a table is about: its first cell and any words that
    follow it, under which section, and which of the rows with those it is."""
    opening = []
    for i, c in enumerate(table.get("columns") or []):
        if i and c.get("format") != "text":
            break
        opening.append(c["key"])
    out, seen, section = [], {}, None
    for row in table.get("rows") or []:
        words = tuple(row.get(k) for k in opening)
        if row.get("_section"):
            section = words
        seen[section, words] = seen.get((section, words), 0) + 1
        out.append((section, words, seen[section, words]))
    return out


def _found(before: list, after: list, at: int) -> int | None:
    """Where the thing at a place in one list is in another. One with a new
    name, in a list as long, is taken to be renamed when neither name is in
    the other list; anything else that is not there has gone."""
    if before[at] in after:
        return after.index(before[at])
    if len(before) == len(after) and after[at] not in before:
        return at
    return None


def same_cell(before: dict, after: dict, row: int, key: str) -> tuple[int, str] | None:
    """Where a table's cell is in the table of a new run, by the names of
    its row and column and not by counting: on other cases, a category with
    nobody in it has no row, and the ones after it move up."""
    keys = [c["key"] for c in before.get("columns") or []]
    old, new = _rows(before), _rows(after)
    if key not in keys or row >= len(old):
        return None
    labels = [[(c.get("label"), [d.get("label") for d in t["columns"][:i]].count(c.get("label"))) for i, c in enumerate(t["columns"])] for t in (before, after)]
    r, c = _found(old, new, row), _found(labels[0], labels[1], keys.index(key))
    return None if r is None or c is None else (r, after["columns"][c]["key"])


def moved_figures(text: str, runs: dict[str, tuple[dict, dict]]) -> str:
    """The note with each figure pointing at the new result its old one became
    when the Report was run again (#94): {old id: (old result, new result)}.
    Figures of results that did not run, and of tables, rows and columns the
    new run does not have, are left as they were, and read as gone."""
    from urllib.parse import quote

    def moved(m):
        place = figure_place(m.group(1) + m.group(2))
        if not place or m.group(1) not in runs:
            return m.group(0)
        old, new = runs[m.group(1)]
        _, block, row, key = place
        to = same_tables(old, new).get(block)
        cell = None if to is None else same_cell(old["blocks"][block], new["blocks"][to], row, key)
        return m.group(0) if cell is None else f"{{{{figure:{new['id']}/{to}/{cell[0]}/{quote(cell[1], safe='')}}}}}"
    return FIGURES.sub(moved, text or "")


GONE = "[figure no longer in the output]"


def shown(span: dict, figure=None) -> str:
    """A span's words, or for a figure what its place holds now."""
    if not span.get("figure"):
        return span["text"]
    return (figure(span["figure"]) if figure else "") or GONE


def plain_lines(text: str, figure=None) -> list[str]:
    """The note's words alone, a line for each paragraph or list item, lists
    marked with a bullet or their number: for a spreadsheet's cells."""
    out = []
    for b in note_blocks(text):
        def words(spans):
            return "".join(" " if s.get("br") else shown(s, figure) for s in spans)
        if b["kind"] == "p":
            out.append(words(b["spans"]))
        else:
            out.extend(f"{'•' if b['kind'] == 'ul' else f'{k}.'} {words(item)}" for k, item in enumerate(b["items"], 1))
    return out


def html_spans(spans: list[dict], figure=None) -> str:
    out = []
    for s in spans:
        if s.get("br"):
            out.append("<br>")
            continue
        if s.get("figure"):
            t = html.escape(shown(s, figure))
            t = f"<em>{t}</em>" if s.get("italic") else t
            out.append(f"<strong>{t}</strong>" if s.get("bold") else t)
            continue
        t = html.escape(s["text"])
        if s.get("italic"):
            t = f"<em>{t}</em>"
        if s.get("bold"):
            t = f"<strong>{t}</strong>"
        if s.get("href"):
            t = f"<a href=\"{html.escape(s['href'])}\">{t}</a>"
        out.append(t)
    return "".join(out)


def note_html(text: str, cls: str = "", figure=None) -> str:
    attr = f" class=\"{cls}\"" if cls else ""
    out = []
    for b in note_blocks(text):
        if b["kind"] == "p":
            out.append(f"<p{attr}>{html_spans(b['spans'], figure)}</p>")
        else:
            items = "".join(f"<li>{html_spans(item, figure)}</li>" for item in b["items"])
            out.append(f"<{b['kind']}{attr}>{items}</{b['kind']}>")
    return "".join(out)


def note_docx(doc, text: str, figure=None) -> None:
    """The note into a Word document: runs in bold and italic, lists in
    Word's own list styles, and a link's address after its words."""
    def fill(para, spans):
        for s in spans:
            if s.get("br"):
                para.add_run().add_break()
                continue
            run = para.add_run(shown(s, figure))
            run.bold = s.get("bold") or None
            run.italic = s.get("italic") or None
            if s.get("href") and s["href"] != s["text"]:
                para.add_run(f" ({s['href'].removeprefix('mailto:')})")

    for b in note_blocks(text):
        if b["kind"] == "p":
            fill(doc.add_paragraph(), b["spans"])
        else:
            style = "List Bullet" if b["kind"] == "ul" else "List Number"
            for item in b["items"]:
                fill(doc.add_paragraph(style=style), item)
