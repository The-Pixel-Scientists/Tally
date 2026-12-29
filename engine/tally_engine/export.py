"""The output as a file: Word, Excel, slides or a web page.

Tables and sentences are written from the saved results. A chart is drawn
by the page, not here, so the page sends each chart as a picture when it
asks for a download (images: {"<result id>/<block number>": PNG bytes});
a chart with no picture is named in the file and left out.
"""

from __future__ import annotations

import datetime as dt
import functools
import html
import io
import itertools
import math
import re

from .datasets import Problem, formulas_as_text
from .notes import figure_place, note_docx, note_html, plain_lines
from .results import COUNT_WHOLE_FROM, context_words, format_value, places_of_pct, places_of_small
from .theme import LOGO_H, apply_docx, apply_pptx, css_variables, logo_html, logo_pptx, table_pptx

TITLE = "Tally output"


def title_of(meta: dict) -> str:
    """A report's title: the group's, in one made for each group (bygroup.py), or a codebook's."""
    return meta.get("titled") or meta.get("name") or TITLE


def named_first(items: list[dict], meta: dict) -> tuple[list[dict], dict]:
    """A Report that opens with a heading of the person's own is called by
    it, rather than by Tally's own words with theirs beneath. A heading that
    is only the first of several sections is left where it is: one with
    results under it before the next heading."""
    if meta.get("titled") or not items or own(items[0]) != "heading":
        return items, meta
    kinds = [own(x) for x in items[1:]]
    if "heading" in kinds and None in kinds[:kinds.index("heading")]:
        return items, meta
    return items[1:], {**meta, "titled": items[0]["text"]}


def cell_text(row: dict, column: dict) -> str:
    fmt = column.get("format", "num")
    if fmt != "text" and row.get("_format"):
        fmt = row["_format"]
    return format_value(row.get(column["key"]), fmt)


def at_start(columns: list[dict], j: int) -> bool:
    """Whether a table's column j lines up at the start (left), as the page
    shows it: the first column, which names each row, and any text column.
    The rest are figures, lined up at the end (#271)."""
    return j == 0 or columns[j].get("format") == "text"


def table_cells(block: dict) -> list[list[str]]:
    """The body of a table as text, with a merged column's repeats blanked."""
    cols = block["columns"]
    out, last = [], {}
    for row in block["rows"]:
        line = []
        for c in cols:
            text = cell_text(row, c)
            if c.get("merge"):
                if last.get(c["key"]) == text:
                    text = ""
                else:
                    last[c["key"]] = text
            line.append(text)
        out.append(line)
    return out


def section_rows(block: dict) -> list[int]:
    """The rows that only name the ones under them, such as the question a
    part of a table is about: their name goes across the whole table."""
    return [i for i, row in enumerate(block["rows"]) if row.get("_section")]


def over_columns(block: dict) -> list[tuple[str, int, int]]:
    """The headings over a table's columns of figures, such as the question a
    crosstab's columns come from: each with the first column it is over and
    the one after its last. A banner has one for each question. The page works
    them out the same way (tableCopy.ts)."""
    if block.get("spans"):
        return [(s["text"], s["from"], s["to"]) for s in block["spans"]]
    if not block.get("spanner"):
        return []
    first = next((j for j, c in enumerate(block["columns"]) if j and c.get("format") != "text"), 0)
    return [(block["spanner"], first, len(block["columns"]))] if first else []


def in_reading_order(result: dict) -> list[tuple[int, dict]]:
    """A result's blocks as a report gives them, each with its own number,
    which its chart's picture goes by. The sentence that says what was found
    leads its part of the result, before any table or chart, as it does on
    the page (#388). Basic's everyday sentence (#275) is left out, unless
    the report is made in Basic (for_basic)."""
    if result.get("_basic"):
        return answer_first(result.get("blocks") or [])
    out: list[tuple[int, dict]] = []
    seen = None                 # where this part's first table or chart is, until a sentence is found
    of = None                   # and what it is of, where an analysis takes several measures in turn
    for i, block in enumerate(result.get("blocks") or []):
        if block.get("plain"):
            continue
        kind = block.get("type")
        if block.get("about") and block["about"] != of:
            of, seen = block["about"], None
        if kind == "heading":
            of = seen = None
        elif kind in ("table", "chart") and seen is None:
            seen = len(out)
        elif kind == "sentence":
            if seen is not None and seen >= 0:
                out.insert(seen, (i, block))
                seen = -1
                continue
            seen = -1           # what was found is said already
        out.append((i, block))
    return out


def for_basic(items: list[dict]) -> list[dict]:
    """The items of a report made in Basic, which reads as Basic's page does."""
    return [item if own(item) else {**item, "_basic": True} for item in items]


def in_parts(blocks: list[dict]) -> list[tuple[list[tuple[int, dict]], bool]]:
    """The parts of a result that are read one after another, as inParts has
    them in ResultCard.tsx: each group of a split file, and in it what is
    said of all the measures and then each of several measures. With each,
    whether an everyday sentence has answered for it already."""
    out: list[tuple[list[tuple[int, dict]], bool]] = []
    starts = [0, *(i for i, b in enumerate(blocks) if b.get("type") == "heading"), len(blocks)]
    for start, end in zip(starts, starts[1:]):
        group = [(i, blocks[i]) for i in range(start, end)]
        if len({b["about"] for _, b in group if b.get("about")}) < 2:
            out.append((group, False))
            continue
        parts: dict[str, list[tuple[int, dict]]] = {"": []}           # "" for what is of them all
        shared = any(b.get("type") in ("table", "chart") and not b.get("about") for _, b in group)
        now, after = "", []
        for i, b in group:
            of = "" if shared and b.get("plain") else b.get("about") or ""          # one chart of them all has every answer over it
            if of:
                now = of
            elif now and b.get("type") in ("text", "notice"):
                of = now                # words written on the way go with what they stand beside
            elif now and b.get("type") != "chart":
                after.append((i, b))
                continue
            parts.setdefault(of, []).append((i, b))
        answered = any(b.get("plain") for _, b in group)
        out += [(part, answered) for part in (*parts.values(), after) if part]
    return out


def answer_first(blocks: list[dict]) -> list[tuple[int, dict]]:
    """Basic's order, as answerFirst has it in the page's ResultCard.tsx: the
    sentence that answers the question, any warning, the chart, and the
    statistics and the charts that check them, under each group's heading. Several measures
    taken in turn are read one after another, each with its own chart."""
    out: list[tuple[int, dict]] = []
    for part, answered in in_parts(blocks):
        said = [n for n, b in part if b.get("type") == "sentence"]
        lead = next((n for n in said if blocks[n].get("plain")), said[0] if said and not answered else None)

        def turn(n: int, b: dict) -> int:
            kind = b.get("type")
            return 0 if kind == "heading" else 1 if n == lead else 2 if kind == "notice" or kind == "chart" and not b.get("check") else 3
        out += sorted(part, key=lambda x: turn(*x))         # sorted keeps the order within a turn
    return out


def when_words(result: dict) -> str:
    """When a result was run, by this computer's clock, as its page says it."""
    try:
        at = dt.datetime.fromisoformat((result.get("at") or "").replace("Z", "+00:00")).astimezone()
    except (ValueError, OSError):
        return ""
    return f"{at.day} {at:%B %Y, %H:%M}"


def unbroken(text: str) -> str:
    """A figure and what it is of kept on one line: "p = .312" never parts at its "="."""
    return re.sub(r" ([=<>≤≥]) (?=[-+−.\d])", "\u00a0\\1\u00a0", text)


def describe_context(result: dict) -> str:
    return context_words(result.get("context"))


def own(item: dict) -> str | None:
    """"heading" or "note" for words the person added among the results;
    None for a result."""
    return item.get("kind") if item.get("kind") in ("heading", "note") else None


def counted(items: list[dict]) -> str:
    n = sum(1 for r in items if not own(r))
    return f"{n} result{'s' if n != 1 else ''}"


def about_words(meta: dict, items: list[dict]) -> str:
    """The line under a report's title: its file, where the title is not the
    file's own name already, and how much it holds."""
    if meta.get("about"):
        return meta["about"]
    return f"File: {meta['name']}. {counted(items)}." if meta.get("titled") and meta.get("name") else f"{counted(items)}, made with Tally."


def within_reason(sent: dict) -> dict:
    """What the page sends for each chart. More than a full Report could
    sensibly hold is refused: the rest left out would go unnoticed."""
    if len(sent) > MOST_CHARTS:
        raise Problem(f"This Report has {len(sent):,} charts, and a download takes up to {MOST_CHARTS:,}. Leave some results out of the report first.")
    return sent


def chart_words(sent) -> dict[str, dict]:
    """What the page says about each chart it drew, by "<result id>/<block>":
    {description, table: {caption, columns, rows, note?} | None}, the same
    words and table the app shows under the chart. Anything not of that
    shape is left out, and each part is cut to a sensible size."""
    def text(v, most):
        return v[:most] if isinstance(v, str) else ""

    out: dict[str, dict] = {}
    if not isinstance(sent, dict):
        return out
    for key, v in within_reason(sent).items():
        if not isinstance(v, dict) or not isinstance(v.get("description"), str):
            continue
        table = v.get("table")
        if isinstance(table, dict) and isinstance(table.get("columns"), list) and isinstance(table.get("rows"), list):
            columns = [text(c, CELL) for c in table["columns"][:TABLE_COLS]]
            rows = [[text(c, CELL) for c in row[:len(columns)]] for row in table["rows"][:TABLE_ROWS] if isinstance(row, list)]
            table = {"caption": text(table.get("caption"), CELL), "columns": columns, "rows": rows, "note": text(table.get("note"), DESCRIPTION)}
        else:
            table = None
        out[str(key)] = {"description": text(v["description"], DESCRIPTION).strip(), "table": table}
    return out


MOST_CHARTS = 10_000
DESCRIPTION, CELL, TABLE_ROWS, TABLE_COLS = 2000, 200, 500, 50
CHART_ROWS_IN_PRINT = 25        # a chart's data past this many rows stays out of a printed report (#272)


FIGURE = re.compile(r"([-\u2212]?)((?:0|[1-9]\d{0,2}(?:,\d{3})+|[1-9]\d*)?(?:\.\d+)?)(%?)")


def figure_in(text) -> tuple[float, int, bool] | None:
    """The number a cell of a chart's data shows, how many decimal places it
    has, and whether it is a percentage; None for words, and for a code such
    as 007."""
    m = FIGURE.fullmatch(text.strip()) if isinstance(text, str) else None
    if not m or not m[2]:
        return None
    v = float(m[2].replace(",", ""))
    return -v if m[1] else v, len(m[2].partition(".")[2]), bool(m[3])


_WITH_ENDS = re.compile(r"(\S+) \((\S+) to (\S+)\)")


def _its_figures(cell) -> list[str]:
    """66.37 (49.15 to 83.58), a mean with its interval in one cell, is three figures."""
    m = _WITH_ENDS.fullmatch(str(cell).strip())
    return list(m.groups()) if m and all(map(figure_in, m.groups())) else [cell]


def told_in(table: dict, result: dict) -> str | None:
    """The title of the result's own table that holds every row of the data
    behind a chart; None when none does. A report that prints both gives the
    same figures twice, under two numbers (#388)."""
    rows = [[c for cell in row if str(cell).strip() for c in _its_figures(cell)] for row in table["rows"]]
    if not rows or any(len(row) < 2 for row in rows):
        return None
    for block in result.get("blocks") or []:
        if block.get("type") != "table":
            continue
        cols = block["columns"]
        lines = [[cell_text(row, c) for c in cols] for row in block["rows"]]
        ways = [([c.get("label") or "" for c in cols], lines)]
        if lines:                   # and with its rows as columns
            ways.append(([line[0] for line in lines], [[c.get("label") or "", *(line[j] for line in lines)] for j, c in enumerate(cols) if j]))
        for heads, body in ways:
            holds = [_holding(line, heads) for line in body]
            if all(any(all(has(c) for c in row) for has in holds) for row in rows):
                return block.get("title") or ""
    return None


def _apart(places: int, more: int) -> float:
    """How far one number can be from itself, given to so many places and to
    more: 40.5649 is 40.56, and 40.565 which would itself round to 40.57."""
    return (0 if places == more else (10 ** -places + 10 ** -more) / 2) + 1e-9


def _holding(line: list[str], heads: list[str]):
    """Whether a row of a table says something: a name in it or over it, or a
    figure in it, to as many places as it is asked for."""
    names = {str(x).strip().casefold() for x in (*line, *heads)}
    figures = [f for x in line if (f := figure_in(x))]

    def has(cell) -> bool:
        wanted = figure_in(cell)
        if wanted is None:
            return str(cell).strip().casefold() in names
        v, places, _ = wanted
        return str(cell).strip() in heads or any(places <= p and abs(x - v) <= _apart(places, p) for x, p, _ in figures)
    return has


def printed_data(table: dict | None, result: dict, then: dict | None = None) -> tuple[dict | None, str]:
    """The data behind a chart as a printed report (PDF, Word, slides)
    shows it: the table when it is short, and otherwise a line saying where
    it is. A scatter plot's points fill pages that nobody reads, while the
    chart and its description say what they show; the web page keeps them
    folded away and Excel keeps them all. Nor is it printed when the
    result's own table has the same figures. then: the block that comes
    after the chart, which needs no line to say where it is."""
    if not table:
        return None, ""
    if then and told_in(table, {"blocks": [then]}) is not None:
        return None, ""
    told = told_in(table, result)
    if told is not None:
        return None, f"The numbers behind this chart are in the table \u201c{told}\u201d." if told else "The numbers behind this chart are in this result's table."
    if len(table["rows"]) <= CHART_ROWS_IN_PRINT:
        return table, ""
    if str(table.get("note") or "").startswith("The first "):               # The first 200 of 593 points.
        return None, f"{str(table['note']).rstrip('.')} behind this chart are in the Excel download and the web page."
    return None, f"The data behind this chart, {len(table['rows']):,} rows, is in the Excel download and the web page."


def source_line(chart: dict) -> str:
    """Under a chart: where its data came from and how many cases."""
    f = chart.get("footer") or {}
    bits = [f"Source: {f['source']}"] if f.get("source") else []
    if isinstance(f.get("n"), (int, float)):
        bits.append(f"N = {int(f['n']):,}" + (f" {f['n_label']}" if f.get("n_label") else ""))
    return " · ".join(bits)


def figures_of(items: list[dict]):
    """What each figure quoted in a note shows (#94): the cell of a result's
    table at its place, as the table shows it, or "" where it has gone."""
    by_id = {r.get("id"): r for r in items if not own(r)}

    def figure(ref: str) -> str:
        place = figure_place(ref)
        if not place:
            return ""
        rid, b, row, key = place
        blocks = (by_id.get(rid) or {}).get("blocks") or []
        block = blocks[b] if b < len(blocks) else None
        if not block or block.get("type") != "table" or row >= len(block.get("rows") or []):
            return ""
        column = next((c for c in block["columns"] if c.get("key") == key), None)
        return cell_text(block["rows"][row], column) if column else ""
    return figure


# What a Word or Excel file cannot hold (XML has no way to write it): one such character in an answer stopped the whole download.
NOT_IN_XML = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]+")


def printable(v):
    """The same words and figures, with a space for characters that a file cannot hold."""
    if isinstance(v, str):
        return NOT_IN_XML.sub(" ", v)
    if isinstance(v, dict):
        return {k: printable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [printable(x) for x in v]
    return v


def edited(items: list[dict]) -> list[dict]:
    """The results with the headline and title a person gave each chart
    (#87), so every export names a chart as the page does. The rest of a
    chart's edits (order, highlight, notes) are in the pictures the page
    draws and the words it sends."""
    out = []
    for item in items:
        edits = item.get("chart_edits")
        if not isinstance(edits, dict) or not edits:
            out.append(item)
            continue
        blocks = []
        for i, block in enumerate(item.get("blocks") or []):
            change = edits.get(str(i))
            if block.get("type") == "chart" and isinstance(change, dict):
                chart = dict(block["chart"])
                for key in ("headline", "title"):
                    if isinstance(change.get(key), str):
                        chart[key] = change[key]
                if not chart.get("headline"):
                    chart.pop("headline", None)
                block = {**block, "chart": chart}
            blocks.append(block)
        out.append({**item, "blocks": blocks})
    return out


def svg_pictures(sent) -> dict[str, dict[str, str]]:
    """The charts as the page drew them for a web page (#95), by "<result
    id>/<block>": {light, dark} SVG documents. Each goes into the page as a
    picture (an img), where a browser runs no script, so the page cannot be
    made to do anything by one. Anything not of that shape is left out."""
    out: dict[str, dict[str, str]] = {}
    if not isinstance(sent, dict):
        return out
    for key, v in within_reason(sent).items():
        if not isinstance(v, dict):
            continue
        both = {k: v.get(k) for k in ("light", "dark")}
        if all(isinstance(x, str) and x.lstrip().startswith(("<svg", "<?xml")) and len(x) < 2_000_000 for x in both.values()):
            out[str(key)] = both
    return out


def export(items: list[dict], meta: dict, fmt: str, images: dict[str, bytes] | None = None, charts: dict[str, dict] | None = None,
           pictures: dict[str, dict[str, str]] | None = None, figures_from: list[dict] | None = None,
           theme: dict | None = None) -> tuple[bytes, str, str]:
    """figures_from: the whole output, where figures quoted in a note are
    looked up, so a note can quote a result left out of the report. theme:
    a checked report theme (theme.read_theme), or None for Fairfold."""
    images = images or {}
    charts = charts or {}
    figures_from = items if figures_from is None else figures_from
    items = edited(items)
    if fmt != "xlsx":                   # a workbook has no title: its first sheet is the heading
        items, meta = named_first(items, meta)
    if fmt in ("docx", "xlsx", "pptx", "html"):
        items, charts = printable(items), printable(charts)
        meta, figures_from = printable(meta), printable(figures_from)
    figure = figures_of(figures_from)
    if fmt == "docx":
        return to_docx(items, meta, images, charts, figure, theme), "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "docx"
    if fmt == "xlsx":
        return to_xlsx(items, meta, charts, figure), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx"
    if fmt == "html":
        return to_html(items, meta, images, charts, pictures, figure, theme).encode("utf-8"), "text/html; charset=utf-8", "html"
    if fmt == "pptx":
        return to_pptx(items, meta, images, charts, figure, theme), "application/vnd.openxmlformats-officedocument.presentationml.presentation", "pptx"
    if fmt == "tex":                    # LaTeX source with its figures, for the person's own LaTeX (#106)
        from .latex import to_latex
        return to_latex(to_blocks(items, meta, charts, figure=figure), images), "application/zip", "zip"
    raise Problem("Output downloads as Word (docx), Excel (xlsx), slides (pptx), a web page (html) or LaTeX (tex).")


# ---------------------------------------------------------------- report blocks

def to_blocks(items, meta, charts, pictures=None, figure=None, marked=False) -> dict:
    """The output as the plain blocks a laid-out report is made of (the
    shell's PDF export, #96): {title, subtitle, blocks}, each block one of
    heading {level, text}, paragraph {text}, note {text}, table {caption,
    columns, rows, align, note, over?: [{text, from, to}],
    sections?: [places of rows that are a name for the rows under them]} and chart {key, svg,
    description, caption, source}. It says what the Word file says, in the same order and the
    same words: cells as format_value writes them, the context line, the
    chart's headline, description and source, and the data the page shows
    under it. A chart's svg is its light picture when the page sent
    pictures (svg_pictures), and otherwise left empty for the page to fill
    in from what it drew, by key ("<result id>/<block number>"). A chart nobody has
    described keeps an empty description: a title is not alternative text,
    and the PDF export refuses such a chart in plain words rather than
    claim it can be read out (docs/STUDIO.md).
    marked: say too whose each block is ("of"), which the slides are laid
    out by: "person" for a heading or a note of their own, "subtitle" for the
    line of the chart that comes next, "chart" for what goes with the one
    before, "context" for the line on when
    a result was made and with what weight."""
    figure = figure or figures_of(items)
    blocks: list[dict] = []

    def whose(what: str) -> dict:
        return {"of": what} if marked else {}

    def table(caption, columns, rows, align, note, of=None, over=None, sections=None) -> None:
        blocks.append({"kind": "table", "caption": caption, "columns": columns, "rows": rows, "note": note, **({"align": align} if align else {}),
                       **({"over": [{"text": words, "from": first, "to": end} for words, first, end in over]} if over else {}), **({"sections": sections} if sections else {}), **(of or {})})

    under = 0                   # results go a level down under a heading of the person's own
    for result in items:
        if own(result) == "heading":
            under = 0 if marked else 1
            blocks.append({"kind": "heading", "level": 1, "text": result["text"], **whose("person")})
            continue
        if own(result) == "note":
            blocks += [{"kind": "paragraph", "text": line, **whose("person")} for line in plain_lines(result["text"], figure)]
            continue
        blocks.append({"kind": "heading", "level": 1 + under, "text": result.get("title") or "Result"})
        note = describe_context(result)
        stamp = when_words(result)
        if note or stamp:
            blocks.append({"kind": "note", "text": "; ".join(x for x in (stamp, note) if x), **whose("context")})
        reading = in_reading_order(result)
        for at, (i, block) in enumerate(reading):
            kind = block.get("type")
            if kind == "heading":
                blocks.append({"kind": "heading", "level": 2 + under, "text": block["text"]})
            elif kind in ("sentence", "text"):
                blocks.append({"kind": "paragraph", "text": unbroken(block["text"])})
            elif kind == "notice":
                blocks.append({"kind": "note", "text": block["text"]})
            elif kind == "table":
                cols = block["columns"]
                table(block["title"], [c.get("label") or "" for c in cols], table_cells(block),
                      ["start" if at_start(cols, j) else "end" for j in range(len(cols))], " ".join(block.get("footnotes") or []),
                      over=over_columns(block), sections=section_rows(block))
            elif kind == "chart":
                key = f"{result.get('id')}/{i}"
                chart, said = block["chart"], charts.get(key)
                if not (said and said["description"]) and chart.get("description"):
                    said = {"description": chart["description"], "table": (said or {}).get("table")}
                if chart.get("subtitle"):
                    blocks.append({"kind": "note", "text": chart["subtitle"], **whose("subtitle")})
                blocks.append({"kind": "chart", "key": key, "svg": ((pictures or {}).get(key) or {}).get("light", ""), "description": (said or {}).get("description") or "",
                               "caption": chart.get("headline") or "", "source": source_line(chart)})
                t, instead = printed_data(said and said["table"], result, reading[at + 1][1] if at + 1 < len(reading) else None)
                if instead:
                    blocks.append({"kind": "note", "text": instead, **whose("chart")})
                if t:
                    table(t["caption"], t["columns"], [[line[j] if j < len(line) else "" for j in range(len(t["columns"]))] for line in t["rows"]], None, t["note"], whose("chart"))
        blocks += [{"kind": "paragraph", "text": line} for line in plain_lines(result.get("note") or "", figure)]
    return {"title": title_of(meta), "subtitle": about_words(meta, items), "blocks": blocks}


# ---------------------------------------------------------------- Word

def to_docx(items, meta, images, charts, figure=None, theme=None) -> bytes:
    figure = figure or figures_of(items)
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Cm, Pt, RGBColor

    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10.5)
    face = ((theme or {}).get("type") or {}).get("body") or "Calibri"
    for section in doc.sections:
        section.page_width, section.page_height = Cm(21), Cm(29.7)
        section.left_margin = section.right_margin = Cm(2)
        section.top_margin = section.bottom_margin = Cm(2)
    readable_docx(doc, title_of(meta))
    if theme:
        apply_docx(doc, theme)
    doc.part.get_style_id = functools.cache(doc.part.get_style_id)          # looked for afresh in all of the styles for each paragraph otherwise
    doc.add_heading(title_of(meta), level=0)
    doc.add_paragraph(about_words(meta, items))
    look = "Light List Accent 1" if "Light List Accent 1" in [s.name for s in doc.styles] else "Table Grid"
    no_uprights(doc, look)
    readings = {n: in_reading_order(r) for n, r in enumerate(items) if own(r) is None}

    def begins_wide(n: int) -> int | None:
        """Where the wide table is that a result all but starts with, if it does: what
        leads up to a table on a page on its side goes there with it."""
        reading = readings.get(n) or []
        first = next((at for at, (_, b) in enumerate(reading) if b.get("type") not in ("sentence", "text", "notice")), None)
        return first if first is not None and first <= 3 and reading[first][1].get("type") == "table" and lines_docx(reading[first][1], face)[-1] else None

    def opens_wide(n: int) -> bool:
        """Whether the item, or for the person's own words the result they lead up to, is on a page on its side."""
        while n < len(items) and own(items[n]):
            n += 1
        return begins_wide(n) is not None
    if opens_wide(0):           # the title goes on the first result's page, not on one of its own (#509)
        lay_docx(doc.sections[0], True)
    leads = True                # whether the person's own words now lead up to what comes next, and are not about what came before
    under = 0                   # results go a level down under a heading of the person's own
    for n, result in enumerate(items):
        if own(result) == "heading":
            under = 1
            leads = True
            turn_docx(doc, opens_wide(n))
            doc.add_heading(result["text"], level=1)
            continue
        if own(result) == "note":
            if not leads:          # under a heading it stays on the heading's page
                turn_docx(doc, False)
            note_docx(doc, result["text"], figure)
            continue
        reading, first, leads = readings[n], begins_wide(n), False
        wide = first is not None
        turn_docx(doc, wide)
        doc.add_heading(result.get("title") or "Result", level=1 + under)
        note = describe_context(result)
        stamp = when_words(result)
        if note or stamp:
            para = doc.add_paragraph()
            para.paragraph_format.keep_with_next = True
            run = para.add_run("; ".join(x for x in (stamp, note) if x))
            run.italic = True
            run.font.size = Pt(9)
            run.font.color.rgb = RGBColor(0x55, 0x55, 0x55)
        after = ""
        for at, (i, block) in enumerate(reading):
            before, after = after, block.get("type")
            kind = block.get("type")
            if kind != "table" and not (wide and at < first):
                turn_docx(doc, False)
            if kind == "heading":
                doc.add_heading(block["text"], level=2 + under)
            elif kind in ("sentence", "text"):
                para = doc.add_paragraph(unbroken(block["text"]))
                then = reading[at + 1][1] if at + 1 < len(reading) else {}
                turns = bool(block.get("about")) and at > 0 and reading[at - 1][1].get("about") not in (None, block["about"])       # to the next of several measures
                if turns:
                    para.paragraph_format.space_before = Pt(18)
                if (before in ("heading", "") or turns) and then.get("type") in ("table", "chart"):
                    para.paragraph_format.keep_with_next = True      # the line that introduces a table stays with it (#350)
            elif kind == "notice":
                run = doc.add_paragraph().add_run(block["text"])
                run.italic = True
            elif kind == "table":
                cols, over = block["columns"], over_columns(block)
                sections = section_rows(block)
                lines, fitted, size, turned = lines_docx(block, face)
                turn_docx(doc, turned)
                cap = doc.add_paragraph(style="Caption")
                cap.add_run(block["title"]).bold = True
                cap.paragraph_format.space_after = Pt(2)
                cap.paragraph_format.keep_with_next = True        # a title never ends a page without what it names (#327)
                top = 1 if over else 0
                table = doc._body.add_table(top + len(lines), len(cols), Cm(17))           # doc.add_table looks for the page's width in the whole document, and fit_columns sets it
                table.style = look
                header_row(table, 1 + top)
                starts = [at_start(cols, j) for j in range(len(cols))]
                write = cells_docx(size)
                for r_i, (line, row) in enumerate(zip(lines, table._tbl.tr_lst[top:])):         # table.rows[i] counts all of the rows to find one
                    bold = r_i == 0 or r_i - 1 in sections or bool(block["rows"][r_i - 1].get("_total"))
                    for text, start, cell in zip(line, starts, row.tc_lst):
                        write(cell, text, bold, WD_ALIGN_PARAGRAPH.LEFT if start else WD_ALIGN_PARAGRAPH.RIGHT)
                fit_columns(doc, table, fitted, size, face)
                name_sections(table, [r_i + top + 1 for r_i in sections])
                if over:
                    over_docx(table, over, size)
                keep_rows(table, noted=bool(block.get("footnotes")), groups=[(a + 1 + top, b + 1 + top) for a, b in rows_together(lines[1:], sections)])
                for f in block.get("footnotes") or []:
                    run = doc.add_paragraph().add_run(f)
                    run.italic = True
                    run.font.size = Pt(8.5)
            elif kind == "chart":
                key = f"{result.get('id')}/{i}"
                png, said = images.get(key), charts.get(key)
                drawn = False
                chart = block["chart"]
                if chart.get("headline"):
                    cap = doc.add_paragraph(style="Caption")
                    cap.add_run(chart["headline"]).bold = True
                    cap.paragraph_format.space_after = Pt(0)
                    cap.paragraph_format.keep_with_next = True
                if chart.get("subtitle"):
                    sub = doc.add_paragraph()
                    sub.paragraph_format.keep_with_next = True
                    run = sub.add_run(chart["subtitle"])
                    run.font.size = Pt(9)
                    run.font.color.rgb = RGBColor(0x55, 0x55, 0x55)
                if not (said and said["description"]) and chart.get("description"):
                    said = {"description": chart["description"], "table": (said or {}).get("table")}
                if png:
                    try:
                        from PIL import Image
                        across, down = Image.open(io.BytesIO(png)).size
                        wide = min(15.0, 15 * CHART_GROWS * across / CHART_PIXELS)
                        shape = doc.add_picture(io.BytesIO(png), width=Cm(min(wide, CHART_HIGH * across / down)))
                        doc.paragraphs[-1].paragraph_format.line_spacing = 1       # or the room between lines is added for a line as tall as the chart
                        doc.paragraphs[-1].paragraph_format.keep_with_next = bool(said and said["description"]) or None
                        drawn = True
                        if said and said["description"]:
                            shape._inline.docPr.set("descr", said["description"])     # read out by a screen reader
                    except Exception:
                        pass
                if said and said["description"]:
                    words = doc.add_paragraph()
                    words.paragraph_format.keep_with_next = bool(source_line(chart)) or None
                    run = words.add_run(said["description"])
                    run.italic = True
                    run.font.size = Pt(9 if drawn else 10.5)
                elif not drawn:
                    run = doc.add_paragraph().add_run(f"[Chart: {block['chart'].get('title', '')}]")
                    run.italic = True
                if source_line(chart):
                    run = doc.add_paragraph().add_run(source_line(chart))
                    run.font.size = Pt(8.5)
                    run.font.color.rgb = RGBColor(0x55, 0x55, 0x55)
                shown, instead = printed_data(said and said["table"], result, reading[at + 1][1] if at + 1 < len(reading) else None)
                if shown:
                    chart_table_docx(doc, shown, Pt, face, look)
                elif instead:
                    run = doc.add_paragraph().add_run(instead)
                    run.italic = True
                    run.font.size = Pt(8.5)
        if result.get("note"):
            turn_docx(doc, False)
            note_docx(doc, result["note"], figure)
    room_docx(doc)
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


CHART_PIXELS = 1440         # how wide the page draws a full chart (exportImages.ts)
CHART_HIGH = 16.0           # cm: a taller one is made narrower, so that its heading and its description stay on its page (#394)
CHART_GROWS = 1.3           # a narrower one is not blown up to the page's width, or two bars would fill half of it


def no_uprights(doc, look: str) -> None:
    """The sides of a table's shaded rows are its own sides, which it draws
    as it is. LibreOffice draws them round every cell of the row as well."""
    from docx.oxml.ns import qn

    for part in doc.styles[look]._element.iter(qn("w:tblStylePr")):
        if part.get(qn("w:type")) == "band1Horz":
            for side in [*part.iter(qn("w:left")), *part.iter(qn("w:right"))]:
                side.getparent().remove(side)


def room_docx(doc) -> None:
    """The same room after every table and before every caption. An empty
    paragraph is not used for it: a screen reader stops on each one."""
    from docx.oxml.ns import qn
    from docx.shared import Pt
    from docx.text.paragraph import Paragraph

    doc.styles["Caption"].paragraph_format.space_before = Pt(12)
    for table in doc.tables:
        after = table._tbl.getnext()
        if after is None or after.tag != qn("w:p"):         # Word wants a paragraph after the last table
            doc.add_paragraph()
        elif not Paragraph(after, doc).style.name.startswith(("Heading", "Caption")):       # these have room of their own
            room = Paragraph(after, doc).paragraph_format
            room.space_before = room.space_before or Pt(6)


def readable_docx(doc, title: str) -> None:
    """What a screen reader and Word's accessibility check look for (#97):
    the document's title, its language (UK English, so it is read out with
    the right voice), and captions that look like the text around them
    rather than the template's blue. The file is also marked as current
    Word's own kind, or Word opens it in Compatibility Mode (#327)."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt, RGBColor

    doc.core_properties.title = title
    doc.core_properties.language = "en-GB"
    rpr = doc.styles["Normal"].element.get_or_add_rPr()
    lang = rpr.find(qn("w:lang"))
    if lang is None:
        lang = OxmlElement("w:lang")
        rpr.append(lang)
    lang.set(qn("w:val"), "en-GB")
    for setting in doc.settings.element.iter(qn("w:compatSetting")):
        if setting.get(qn("w:name")) == "compatibilityMode":
            setting.set(qn("w:val"), "15")
    caption = doc.styles["Caption"].font
    caption.color.rgb = RGBColor(0x22, 0x22, 0x22)
    caption.italic = False
    caption.size = Pt(10.5)


SHORT_TABLE = 20            # rows, about half a page


# How wide a letter is in bold, in the type's own size: a little more than DejaVu Serif and Sans, which are as wide as any of the
# usual fonts. A word that has too much room is no loss, and one that has too little is cut in two (#394).
LETTERS = {**dict.fromkeys("ijl.,:;'|!()[]", 0.42), **dict.fromkeys("frtsI-/ ", 0.57), **dict.fromkeys("mwMW@", 1.13), "%": 1.0}
LETTER, CAPITAL, FIGURES = 0.68, 0.83, 0.72
SLIM = {"calibri": 0.8, "carlito": 0.8, "aptos": 0.88, "arial": 0.9, "helvetica": 0.9, "segoe ui": 0.92, "times new roman": 0.9, "garamond": 0.76, "cambria": 0.88}


def word_width(word: str, face: str = "Calibri") -> float:
    """How wide a word is in bold, in the size of its type."""
    ems = sum(LETTERS.get(ch) or (FIGURES if ch.isdigit() else CAPITAL if ch.isupper() else 1.0 if ord(ch) > 0x2E7F else LETTER) for ch in word)
    return ems * SLIM.get(face.casefold(), 1.0)


CELL_MARGINS = 12.0         # points: a table cell's, in Word
TYPE_SIZES = (9, 8.5, 8, 7.5, 7)
UPRIGHT, SIDEWAYS = 481.0, 728.0        # points across an A4 page between its margins


def table_type(lines: list[list[str]], face: str) -> tuple[float, bool]:
    """The size of a table's type, and whether it needs a page on its side:
    its type gets smaller before a word is cut in two, and the page turns
    when the smallest is still too wide, as in the PDF."""
    for turned, room in ((False, UPRIGHT), (True, SIDEWAYS)):
        for size in TYPE_SIZES:
            if sum(least_widths(lines, size, face)) <= room:
                return size, turned
    return TYPE_SIZES[-1], True


def lines_docx(block: dict, face: str) -> tuple[list, list, float, bool]:
    """A table as Word gets it: its heading and rows, those that decide how
    wide its columns are, the size of its type, and whether it needs a page
    on its side."""
    lines, sections = [[c.get("label") or "" for c in block["columns"]], *table_cells(block)], section_rows(block)
    fitted = [line for i, line in enumerate(lines) if i - 1 not in sections]
    return lines, fitted, *table_type(fitted, face)


def least_widths(lines: list[list[str]], size: float, face: str, margins: float = CELL_MARGINS) -> list[float]:
    """What each column needs for its longest word, in points."""
    columns = [[str(line[j]) for line in lines if j < len(line)] for j in range(len(lines[0]))]
    return [margins + size * max((word_width(w, face) for text in set(column) for w in text.split()), default=0.5) for column in columns]


def column_widths(lines: list[list[str]], room: float, size: float, face: str = "Calibri", margins: float = CELL_MARGINS) -> list[float]:
    """How wide to make each column, in points: first enough for its longest
    word, then what is left goes to the columns with more to say. Equal
    columns squeeze a question into a strip and break words in two.
    lines: the heading and the rows; size: the type's, in points."""
    n = len(lines[0])
    least = least_widths(lines, size, face, margins)
    longest = [max((str(line[j]) for line in lines if j < len(line)), key=len, default="") for j in range(n)]
    whole = [max(x, margins + size * word_width(text[:48], face)) for x, text in zip(least, longest)]
    if sum(least) >= room:                      # more words than the page is wide: each gives way alike
        return [room * x / sum(least) for x in least]
    wanted, spare = [max(w - x, 0.0) for w, x in zip(whole, least)], room - sum(least)
    if sum(wanted) > spare:
        # A heading over two lines takes one line more, and a name in each row over two makes the table twice as long: the rows come first.
        said = [max((str(line[j]) for line in lines[1:] if j < len(line)), key=len, default="") for j in range(n)]
        rows = [min(more, max(margins + size * word_width(text[:48], face) - x, 0.0)) for x, more, text in zip(least, wanted, said)]
        if sum(rows) >= spare:
            return [x + spare * more / sum(rows) for x, more in zip(least, rows)]
        left, heads = spare - sum(rows), [more - r for more, r in zip(wanted, rows)]
        return [x + r + left * h / sum(heads) for x, r, h in zip(least, rows, heads)]
    over = room - sum(whole)                    # all of it fits: the rest is shared evenly, so the table still fills the page
    return [x + more + over / n for x, more in zip(least, wanted)]


def last_page(doc):
    """The section being written: doc.sections goes through the whole document to find it, and a codebook asks for every variable."""
    from docx.section import Section

    return Section(doc.element.body[-1], doc.part)          # Word keeps its settings as the last thing in the body


def cells_docx(size: float):
    """Writes the words of a table's cells in type of this size. A cell of
    each kind is made once, and copied for the rest: made one by one they
    took most of the time of a long codebook."""
    import copy

    from docx.shared import Pt
    from docx.table import _Cell

    made: dict = {}

    def write(tc, text: str, bold: bool | None, align=None) -> None:
        if not text.isprintable():              # a new line or a tab is a mark of its own in Word
            _Cell(tc, None).text = text
            fill(tc, bold, align)
            return
        kind = (bool(text), bold, align)
        if kind not in made:
            _Cell(tc, None).text = "x" if text else ""
            fill(tc, bold, align)
            made[kind] = copy.deepcopy(tc.p_lst[0])
        words = copy.deepcopy(made[kind])
        if text:
            words.r_lst[0].t_lst[0].text = text
        if text.strip() != text:
            words.r_lst[0].t_lst[0].set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
        tc.replace(tc.p_lst[0], words)

    def fill(tc, bold, align) -> None:
        for par in _Cell(tc, None).paragraphs:
            if align is not None:
                par.alignment = align
            for r in par.runs:
                r.bold = bold
                r.font.size = Pt(size)

    return write


def lay_docx(section, sideways: bool) -> None:
    """Lay a section's pages on their side, or upright, whichever way they were."""
    from docx.enum.section import WD_ORIENT

    short, long = sorted((section.page_width, section.page_height))
    section.orientation = WD_ORIENT.LANDSCAPE if sideways else WD_ORIENT.PORTRAIT
    section.page_width, section.page_height = (long, short) if sideways else (short, long)


def turn_docx(doc, sideways: bool) -> None:
    """Carry on, on a page on its side or an upright one. The break goes on
    the paragraph before it: one of its own would be an empty paragraph,
    which a screen reader stops on."""
    from docx.enum.section import WD_ORIENT
    from docx.oxml.ns import qn

    page = last_page(doc)
    if (page.orientation == WD_ORIENT.LANDSCAPE) == sideways:
        return
    lay_docx(doc.add_section(), sideways)
    mark = doc.element.body.findall(qn("w:p"))[-1]
    before = mark.getprevious()
    if before is not None and before.tag == qn("w:p") and before.find(f"{qn('w:pPr')}/{qn('w:sectPr')}") is None:
        properties = before.get_or_add_pPr()
        properties._insert_sectPr(mark.pPr.find(qn("w:sectPr")))
        doc.element.body.remove(mark)


def over_docx(table, over: list[tuple[str, int, int]], size: float) -> None:
    """The headings over a table's columns of figures, in the first row, and
    the columns' own headings under it in the same colours, which Word's
    table styles give to the first row alone."""
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt, RGBColor

    cells = table.rows[0].cells
    if over[0][1] > 1:
        cells[0].merge(cells[over[0][1] - 1])
    for words, first, end in over:
        cell = cells[first].merge(cells[end - 1]) if end - first > 1 else cells[first]
        cell.text = words
        for par in cell.paragraphs:
            par.alignment = WD_ALIGN_PARAGRAPH.CENTER
            for run in par.runs:
                run.bold, run.font.size = True, Pt(size)
    if not table.style.name.startswith("Light List"):
        return
    for cell in table.rows[1].cells:
        shade = OxmlElement("w:shd")
        for name, value in (("val", "clear"), ("color", "auto"), ("fill", "4F81BD"), ("themeFill", "accent1")):
            shade.set(qn(f"w:{name}"), value)
        cell._tc.get_or_add_tcPr().insert_element_before(shade, "w:noWrap", "w:tcMar", "w:textDirection", "w:tcFitText", "w:vAlign", "w:hideMark")
        for par in cell.paragraphs:
            for run in par.runs:
                run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)


def fit_columns(doc, table, lines: list[list[str]], size: float, face: str = "Calibri") -> None:
    """Set a table's columns to what is in them (column_widths)."""
    from docx.shared import Pt

    page = last_page(doc)
    room = (page.page_width - page.left_margin - page.right_margin) / 12700
    widths = [Pt(w) for w in column_widths(lines, room, size, face)]
    table.autofit = False
    for column, width in zip(table._tbl.tblGrid.gridCol_lst, widths):
        column.w = width
    for row in table._tbl.tr_lst:
        for cell, width in zip(row.tc_lst, widths):
            cell.width = width


def name_sections(table, rows: list[int]) -> None:
    """The rows that name the ones under them: the name goes across the whole
    table, and is never the last line of a page."""
    for i in rows:
        cells = table.rows[i].cells
        words = cells[0].paragraphs[0]
        cells[0].merge(cells[-1])
        for para in cells[0].paragraphs:
            if para is not words and para._p is not words._p:
                para._p.getparent().remove(para._p)
        for row in table.rows[i:i + 2]:
            for para in row.cells[0].paragraphs:
                para.paragraph_format.keep_with_next = True


def rows_together(rows: list[list[str]], sections=()) -> list[tuple[int, int]]:
    """The first and the end of each run of rows that go by one name: under a
    row that is a name alone, or named on the first of them and blank below."""
    if sections:
        starts = sorted(sections)
    else:
        starts = [i for i, row in enumerate(rows) if row[:1] != [""]]
        if len(starts) == len(rows) or not starts:
            return []
    return [(a, b) for a, b in zip(starts, [*starts[1:], len(rows)]) if b - a > 1]


def keep_rows(table, noted: bool = False, groups=()) -> None:
    """A short table moves to the next page whole; a longer one keeps its
    header with its first rows (#350), and the rows of one question stay
    together, as their name is on the first of them alone (#509). No row is
    cut in two, and the last stays with the note under it, if noted."""
    from docx.oxml import OxmlElement

    rows = list(table.rows)
    for row in rows:
        row._tr.get_or_add_trPr().insert(0, OxmlElement("w:cantSplit"))
    short = len(rows) <= SHORT_TABLE + 1
    held = [] if short else [row for a, b in groups if b - a <= SHORT_TABLE for row in rows[a: b - 1]]
    for row in [*(rows[:-1] if short else rows[:3]), *held, *(rows[-1:] if noted else [])]:
        for cell in row._tr.tc_lst:
            for para in cell.p_lst:
                para.get_or_add_pPr().keepNext_val = True


def header_row(table, rows: int = 1) -> None:
    """Mark a table's first row, or rows, as its header: read out as the name
    of each column, and repeated at the top of each page a long table runs onto."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    for tr in table._tbl.tr_lst[:rows]:
        if tr.get_or_add_trPr().find(qn("w:tblHeader")) is None:
            tr.trPr.append(OxmlElement("w:tblHeader"))


_BEGINS_WITH_A_FIGURE = re.compile(r"[-\u2212+<>(£$€]*\s?\.?\d|[\u2013\u2014-]$")


def chart_table_docx(doc, table: dict, Pt, face: str = "Calibri", look: str = "Table Grid") -> None:
    """The data behind a chart, small, under it, set as the report's other tables are."""
    from docx.enum.text import WD_ALIGN_PARAGRAPH

    if table["caption"]:
        cap = doc.add_paragraph(style="Caption")
        run = cap.add_run(table["caption"])
        run.bold = True
        run.font.size = Pt(8.5)
        cap.paragraph_format.space_after = Pt(2)
        cap.paragraph_format.keep_with_next = True
    cols = table["columns"]
    if cols:
        grid = doc.add_table(rows=1 + len(table["rows"]), cols=len(cols))
        grid.style = look
        header_row(grid)
        write = cells_docx(8)
        figures = [j > 0 and all(_BEGINS_WITH_A_FIGURE.match(str(row[j])) for row in table["rows"] if j < len(row) and row[j]) for j in range(len(cols))]
        for r, (line, row) in enumerate(zip([cols, *table["rows"]], grid._tbl.tr_lst)):
            for j, cell in enumerate(row.tc_lst):
                write(cell, line[j] if j < len(line) else "", r == 0, WD_ALIGN_PARAGRAPH.RIGHT if figures[j] else WD_ALIGN_PARAGRAPH.LEFT)
        fit_columns(doc, grid, [cols, *table["rows"]], 8, face)
        keep_rows(grid)
    if table["note"]:
        run = doc.add_paragraph().add_run(table["note"])
        run.italic = True
        run.font.size = Pt(8)


# ---------------------------------------------------------------- slides

SLIDE_W, SLIDE_H = 12_192_000, 6_858_000      # 16:9, in EMU (33.867 cm by 19.05 cm)
SLIDE_ROWS = 12                                # table rows on one slide before it carries on
SLIDE_CHART_SLIDES = 4                         # and a tall chart over at most this many
SLIDE_TABLE_SLIDES = 3                         # a table carries on over at most this many slides
SLIDE_ROW = 370_000                            # a table row's height
SLIDE_CHARS = 900                              # words on one slide before they carry on
SLIDE_FOOT_CHARS, SLIDE_FOOT_LINES = 150, 4    # small print at the foot of a slide: characters to a line, and the most lines
SLIDE_LINE = 215_000                           # a line of it


def foot_lines(words: str) -> int:
    """How many lines words take at the foot of a slide, near enough."""
    return math.ceil(len(words) / SLIDE_FOOT_CHARS) if words else 0


def lines_taken(text: str, points: float, size: float, face: str) -> int:
    """How many lines a cell's words take in a column this wide."""
    lines, used, space = 1, 0.0, size * word_width(" ", face)
    for w in str(text).split():
        wide = size * word_width(w, face)
        if used and used + space + wide > points:
            lines, used = lines + 1, wide
        else:
            used += wide + (space if used else 0)
    return lines


def slide_table(b: dict, room: float, face: str) -> tuple[float, list[float], list[float]]:
    """A table as a slide has it: the size of its type, which gets smaller
    before a word is cut in two; how wide its columns are, in points; and
    how tall each of its rows must be for its words, headings first, in EMU."""
    named = set(b.get("sections") or [])
    lines = [b["columns"], *(r for i, r in enumerate(b["rows"]) if i not in named)]
    most = 14 if len(b["columns"]) <= 5 else 12 if len(b["columns"]) <= 8 else 10
    size = next((x for x in (14, 12, 11, 10, 9, 8) if x <= most and sum(least_widths(lines, x, face, SLIDE_MARGINS)) <= room), 8)
    widths = column_widths(lines, room, size, face, SLIDE_MARGINS)

    def tall(line: list[str], across: bool = False, wide: float = 0.9) -> float:         # word_width is for bold: plain words are a tenth narrower
        most = 1 if across else max((lines_taken(w, x - SLIDE_MARGINS + 0.5, size * wide, face) for w, x in zip(line, widths)), default=1)
        return (most * size * 1.22 + 7.5) * 12_700         # 7.5 points: the margins above and below a cell's words
    return size, widths, [*([tall([])] if b.get("over") else []), tall(b["columns"], wide=1.0), *(tall(r, i in named) for i, r in enumerate(b["rows"]))]


def spread_out(heights: list[float], room: float) -> list[float]:
    """Rows as tall as a slide's usually are, or as near that as there is room for."""
    more = [max(SLIDE_ROW - h, 0.0) for h in heights]
    share = min(1.0, max(room - sum(heights), 0.0) / (sum(more) or 1))
    return [h + share * m for h, m in zip(heights, more)]


def slide_rows(rows: list[list[str]], sections=(), heights: list[float] | None = None, room: float = 0.0) -> list[list[list[str]]]:
    """A table's rows a slide at a time. A group of rows, named on its first
    one alone, starts the next slide rather than being cut in two, unless
    that would leave a slide half empty. heights, room: how tall each row is
    and how much a slide has for them, so that rows of several lines do not
    run off it. The last two rows go closer together on the slide before
    where they fit, as a slide of the total alone tells nobody anything."""
    heights, room = heights or [1.0] * len(rows), room or float(SLIDE_ROWS)
    out, at = [], 0
    while at < len(rows):
        fits = at + 1
        while fits < len(rows) and sum(heights[at: fits + 1]) <= room:
            fits += 1
        end = len(rows) if fits == len(rows) <= at + SLIDE_ROWS + 2 else min(fits, at + SLIDE_ROWS)
        if end < len(rows):
            end = next((i for i in range(end, at + (end - at) // 2, -1) if rows[i][:1] != [""] and i - 1 not in sections), end)
        out.append(rows[at:end])
        at = end
    return out or [[]]


def slide_parts(blocks: list[dict]) -> list[dict]:
    """A report's blocks (to_blocks, marked) as the parts its slides are made
    of: {title, own, words, seen, foot}. A part is a heading of the person's
    own with what they wrote under it; or a result, or one group of a split
    result, with everything it says in words together, then its charts and
    tables. foot: small print that goes with the last of those when there
    are no words to put it beside. What belongs to a chart is put on it: its
    subtitle beneath it, and its data in the speaker notes, because a slide
    of the numbers just drawn is one that nobody shows."""
    parts: list[dict] = []
    heading = ""

    def part(title: str, own: bool = False) -> dict:
        parts.append({"title": title, "own": own, "words": [], "seen": [], "foot": []})
        return parts[-1]
    subtitle, chart = "", None
    for b in blocks:
        kind, of = b["kind"], b.get("of")
        if kind == "heading" and b["level"] == 1:
            heading = b["text"]
            part(heading, of == "person")
        elif kind == "heading":
            part(f"{heading}: {b['text']}")
        elif of == "subtitle":
            subtitle = b["text"]
        elif of == "chart" and kind == "note":
            chart["say"].append(b["text"])
        elif of == "chart":
            chart["say"].append("\n".join([b["caption"], *(", ".join(f"{c}: {v}" for c, v in zip(b["columns"], line)) for line in b["rows"]), *([b["note"]] if b["note"] else [])]))
        elif kind in ("chart", "table"):
            seen = {**b, "say": []}
            if kind == "chart":
                seen["source"], subtitle = " · ".join(x for x in (b["source"], subtitle) if x), ""
                chart = seen
            (parts or [part(heading)])[-1]["seen"].append(seen)
        else:
            at = parts[-1] if parts else None
            if at is None or (of == "person") != at["own"]:         # the person's words between two results are a part of their own
                at = part(next((p["title"] for p in reversed(parts) if p["own"]), ""), of == "person")
            at["words"].append(b)
    for p in parts:
        p["words"].sort(key=lambda w: w["kind"] == "note")          # what was found, before the small print
        if p["seen"] and not p["own"] and all(w["kind"] == "note" for w in p["words"]):
            p["foot"], p["words"] = [w["text"] for w in p["words"]], []
    return parts


SLIDE_MARGINS = 15.0                           # points: a table cell's


def second_heading_pptx(grid) -> None:
    """A table's second row of headings in the colours its style gives the first."""
    from pptx.enum.dml import MSO_THEME_COLOR

    for cell in grid.rows[1].cells:
        cell.fill.solid()
        cell.fill.fore_color.theme_color = MSO_THEME_COLOR.ACCENT_1
        for p in cell.text_frame.paragraphs:
            for run in p.runs:
                run.font.color.theme_color = MSO_THEME_COLOR.BACKGROUND_1


def to_pptx(items, meta, images, charts, figure=None, theme=None) -> bytes:
    """The output as slides (#100), made from the same blocks as the PDF so
    it says the same words. A heading of the person's own has a slide, with
    what they wrote under it. Each result has one for what it says in words
    and then one for each chart: its headline as the slide title, the
    picture the page drew, with the description as its alternative text, and
    its source beneath; the description and the data drawn are in the
    speaker notes. The shapes go in the order they are read: title, picture,
    source. A table goes on as a plain table, carried on over up to three
    slides when it is long (a longer one stops there and says where the rest
    is), and short tables of the same result share one. Small print that
    does not fit under a table is in the speaker notes. Only
    the default layouts, plain text boxes, pictures and tables are used, so
    the deck opens the same in PowerPoint, Keynote, Google Slides and
    LibreOffice. A chart with no picture is named on its slide instead.
    theme: a checked report theme, set as the deck's own (theme.apply_pptx),
    so slides added later in PowerPoint follow it too."""
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.text import PP_ALIGN
    from pptx.oxml.ns import qn
    from pptx.util import Emu, Pt

    report = to_blocks(items, meta, charts, figure=figure, marked=True)
    deck = Presentation()
    deck.slide_width, deck.slide_height = Emu(SLIDE_W), Emu(SLIDE_H)
    if theme:
        apply_pptx(deck, theme)
    quiet = RGBColor.from_string(theme["light"]["muted"][1:].upper()) if theme else None        # sources and notes
    face = ((theme or {}).get("type") or {}).get("body") or "Calibri"
    margin, top = Emu(457_200), Emu(1_371_600)
    width = Emu(SLIDE_W - 2 * margin)
    bottom = SLIDE_H - margin

    def slide(title: str):
        s = deck.slides.add_slide(deck.slide_layouts[5])          # "Title Only": the title is the slide's name
        s.shapes.title.text = title
        s.shapes.title.left, s.shapes.title.top, s.shapes.title.width = margin, Emu(228_600), width
        s.shapes.title.height = Emu(1_005_840)
        for p in s.shapes.title.text_frame.paragraphs:
            for r in p.runs:
                r.font.size = Pt(28 if len(title) <= 100 else 22)
        return s

    def text_box(s, lines: list[tuple[str, int, bool]], y, height, bold=False):
        box = s.shapes.add_textbox(margin, Emu(int(y)), width, Emu(int(height)))
        frame = box.text_frame
        frame.word_wrap = True
        for n, (words, size, italic) in enumerate(lines):
            p = frame.paragraphs[0] if n == 0 else frame.add_paragraph()
            run = p.add_run()
            run.text = words
            run.font.size, run.font.italic, run.font.bold = Pt(size), italic, bold or None
            if quiet is not None and (italic or size == 12):
                run.font.color.rgb = quiet
            p.space_after = Pt(6)
        return box

    def notes(s, *words: str) -> None:
        if any(words):
            s.notes_slide.notes_text_frame.text = "\n\n".join(w for w in words if w)

    def words_slides(title: str, blocks: list[dict]) -> None:
        lines = [(b["text"], 14 if b["kind"] == "note" else 18, b["kind"] == "note") for b in blocks]
        while lines:
            take, size = [], 0
            while lines and (not take or size + len(lines[0][0]) <= SLIDE_CHARS):
                size += len(lines[0][0])
                take.append(lines.pop(0))
            text_box(slide(title), take, top, bottom - top)

    def foot_of(small: list[str]) -> tuple[str, str]:
        """The small print that fits at the foot of a slide, and the rest, for the speaker notes."""
        fits: list[str] = []
        small = [w if w.endswith((".", "?", "!")) or i == len(small) - 1 else w + "." for i, w in enumerate(small)]
        for i, w in enumerate(small):
            if foot_lines(" ".join([*fits, w])) > SLIDE_FOOT_LINES:
                return " ".join(fits), "\n".join(small[i:])
            fits.append(w)
        return " ".join(fits), ""

    def chart_slides(b: dict, heading: str, foot: list[str]) -> None:
        """A chart on its slide; or over a few, when the page sent it in parts because one of it all could not be read (#509)."""
        keys = [b["key"], *itertools.takewhile(images.__contains__, (f"{b['key']}#{n}" for n in itertools.count(2)))]
        shown = keys[:SLIDE_CHART_SLIDES]
        if len(shown) < len(keys):
            foot = [f"The first {len(shown)} of {len(keys)} parts of this chart: the whole of it is in the Word download.", *foot]
        for n, key in enumerate(shown):
            chart_slide({**b, "key": key}, heading, foot if n == len(shown) - 1 else [], n)

    def chart_slide(b: dict, heading: str, foot: list[str], nth: int) -> None:
        s = slide((b["caption"] or heading) + (" (continued)" if nth else ""))
        under, rest = foot_of([x for x in (b["source"], *foot) if x])
        low = bottom - SLIDE_LINE * max(foot_lines(under), 1)
        png, drawn = images.get(b["key"]), None
        if png:
            try:
                from PIL import Image
                w, h = Image.open(io.BytesIO(png)).size
                scale = min(width / w, (low - top) / h)
                pw, ph = Emu(int(w * scale)), Emu(int(h * scale))
                drawn = s.shapes.add_picture(io.BytesIO(png), Emu(int(margin + (width - pw) / 2)), top, pw, ph)
            except (OSError, ValueError):          # not a picture Pillow can read
                drawn = None
        if drawn is not None:
            drawn.name = "Chart"
            drawn._element.nvPicPr.cNvPr.set("descr", b["description"])     # read out by a screen reader
        else:
            text_box(s, [(f"[Chart: {b['caption'] or heading}]", 18, True)] + ([(b["description"], 16, False)] if b["description"] else []), top, low - top)
        if under:
            text_box(s, [(under, 12, False)], low, bottom - low)
        notes(s, *([] if nth else [b["description"], *b["say"]]), rest)

    def draw_table(s, b: dict, rows: list, y, size: float, widths: list[float], heights: list[float]) -> None:
        columns, over = b["columns"], b.get("over")
        top = int(bool(over))
        shape = s.shapes.add_table(len(rows) + 1 + top, max(len(columns), 1), margin, Emu(int(y)), width, Emu(int(sum(heights))))
        grid = shape.table
        for column, points in zip(grid.columns, widths):
            column.width = Emu(int(points * 12_700))
        for row, tall in zip(grid.rows, heights):
            row.height = Emu(int(tall))
        if over:
            if over[0]["from"] > 1:
                grid.cell(0, 0).merge(grid.cell(0, over[0]["from"] - 1))
            for part in over:
                first = part["from"]
                if part["to"] - first > 1:
                    grid.cell(0, first).merge(grid.cell(0, part["to"] - 1))
                grid.cell(0, first).text = part["text"]
                for p in grid.cell(0, first).text_frame.paragraphs:
                    p.alignment = PP_ALIGN.CENTER
                    for run in p.runs:
                        run.font.size, run.font.bold = Pt(size), True
        align = b.get("align") or ["start"] * len(columns)
        names = [b["rows"][i] for i in b.get("sections") or []]
        for r, line in enumerate([columns, *rows]):
            across = any(line is x for x in names)
            if across:
                grid.cell(r + top, 0).merge(grid.cell(r + top, len(columns) - 1))
            for c, words in enumerate(line[:1] if across else line):
                cell = grid.cell(r + top, c)
                cell.text = words
                for p in cell.text_frame.paragraphs:
                    p.alignment = PP_ALIGN.LEFT if align[c] == "start" else PP_ALIGN.RIGHT
                    for run in p.runs:
                        run.font.size, run.font.bold = Pt(size), r == 0 or across
        for p in shape._element.iter(qn("a:p")):          # an empty cell is as tall as its type too, which is 18 points unless it says
            if p.find(qn("a:r")) is None:
                p.get_or_add_endParaRPr().set("sz", str(size * 100))
        if theme:
            table_pptx(shape, theme, 1 + top)
        elif over:
            second_heading_pptx(grid)

    def caption_room(t: dict) -> float:
        return SLIDE_ROW / 3 + SLIDE_ROW * lines_taken(t["caption"], width / 12_700 - SLIDE_MARGINS, 16, face)

    def share_a_slide(tables: list[dict], foot: list[str]) -> bool:
        """Whether these tables, each after the first with its caption, go on one slide with their small print."""
        if any(len(t["rows"]) > SLIDE_ROWS for t in tables):
            return False
        small = list(dict.fromkeys(x for x in (*(t["note"] for t in tables), *foot) if x))
        taken = sum(sum(spread_out(slide_table(t, width / 12_700, face)[2], SLIDE_H)) for t in tables) + sum(caption_room(t) for t in tables[1:])
        return taken <= bottom - top - SLIDE_LINE * foot_lines(foot_of(small)[0])

    def table_slides(tables: list[dict], heading: str, foot: list[str]) -> None:
        """One table over as many slides as it needs, or a few short ones on one."""
        b, across = tables[0], width / 12_700
        size, widths, heights = slide_table(b, across, face)
        heads = 1 + bool(b.get("over"))
        small = list(dict.fromkeys(x for x in (*(t["note"] for t in tables), *foot) if x))

        def paged(lines: int) -> list[list[list[str]]]:
            """The rows a slide at a time, with this many lines of small print under them."""
            return slide_rows(b["rows"], b.get("sections") or (), heights[heads:], bottom - top - SLIDE_LINE * lines - sum(heights[:heads]))

        pages = paged(foot_lines(foot_of(small)[0]))
        if len(pages) > SLIDE_TABLE_SLIDES:            # nobody presents seven slides of one table: the rest is in the other downloads
            pages = paged(min(foot_lines(foot_of(small)[0]) + 1, SLIDE_FOOT_LINES))[:SLIDE_TABLE_SLIDES]
            small = [f"The first {sum(map(len, pages))} of {len(b['rows'])} rows: the whole table is in the Word and Excel downloads.", *small]
        under, rest = foot_of(small)
        at = heads
        for n, part in enumerate(pages):
            last = n == len(pages) - 1
            s = slide(b["caption"] + (" (continued)" if n else "") if b["caption"] else heading)
            for a, z in rows_together(b["rows"], b.get("sections") or ()):
                if a < at - heads < z and b.get("sections"):          # cut within one question's rows: say again whose they are
                    s.shapes.title.text_frame.paragraphs[0].runs[0].text += f": {b['rows'][a][0]}"
                elif a < at - heads < z:
                    part = [[f"{b['rows'][a][0]} (continued)", *part[0][1:]], *part[1:]]
            low = bottom - (SLIDE_LINE * foot_lines(under) if last else 0)
            tall = spread_out([*heights[:heads], *heights[at: at + len(part)]], low - top)
            at += len(part)
            draw_table(s, b, part, top, size, widths, tall)
            y = top + sum(tall)
            for t in tables[1:]:
                text_box(s, [(t["caption"], 16, False)], y + SLIDE_ROW / 3, caption_room(t) - SLIDE_ROW / 3, bold=True)
                its_size, its_widths, tall = slide_table(t, across, face)
                y += caption_room(t)
                tall = spread_out(tall, SLIDE_H)
                draw_table(s, t, t["rows"], y, its_size, its_widths, tall)
                y += sum(tall)
            if last:
                if under:
                    text_box(s, [(under, 12, True)], low, bottom - low)
                notes(s, rest)

    title = slide(report["title"])
    text_box(title, [(report["subtitle"], 20, False)], Emu(2_743_200), Emu(1_371_600))
    if theme:
        logo_pptx(title, theme, margin, Emu(SLIDE_H - margin - LOGO_H))

    for p in slide_parts(report["blocks"]):
        name = p["title"] or report["title"]
        if p["words"]:
            words_slides(name, p["words"])
        elif p["own"]:
            slide(name).shapes.title.top = Emu(int((SLIDE_H - 1_005_840) / 2))          # a section's name, on its own in the middle
        seen = p["seen"]
        while seen:
            b = seen.pop(0)
            if b["kind"] == "chart":
                chart_slides(b, name, [] if seen else p["foot"])
                continue
            together = [b]
            while seen and seen[0]["kind"] == "table" and seen[0]["caption"] and share_a_slide([*together, seen[0]], p["foot"]):
                together.append(seen.pop(0))
            table_slides(together, name, [] if seen else p["foot"])
    out = io.BytesIO()
    deck.save(out)
    return out.getvalue()


# ---------------------------------------------------------------- Excel

EXCEL_FORMATS = {"int": "#,##0", "year": "0", "pct": '0.0"%"', "p": '[<0.001]"<.001";0.000', "num": "0.000", "num1": "#,##0.0", "num2": "#,##0.00", "num3": "#,##0.000", "num4": "0.0000", **{f"num{k}": "0." + "0" * k for k in range(5, 10)}, "bf": "[<0.001]0.00E+00;[<1000000]#,##0.000;0.00E+00", "n": "#,##0.0", "auto": "General"}


def to_xlsx(items, meta, charts=None, figure=None) -> bytes:
    figure = figure or figures_of(items)
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    wb.remove(wb.active)
    used = set()
    before: list[dict] = []          # headings and notes go at the top of the next result's sheet
    n = 0
    for result in items:
        if own(result):
            before.append(result)
            continue
        n += 1
        base = "".join(ch for ch in (result.get("title") or "Result") if ch not in '[]:*?/\\')[:24]
        name = f"{n} {base}"[:31]
        while name in used:
            name = name[:28] + f"_{len(used)}"
        used.add(name)
        ws = wb.create_sheet(name)
        r = own_lines(ws, before, 1, Font, figure)
        before = []
        ws.cell(r, 1, result.get("title") or "Result").font = Font(bold=True, size=14)
        note = describe_context(result)
        ws.cell(r + 1, 1, f"File: {meta.get('name', '')}" + (f"; {note}" if note else "")).font = Font(italic=True, color="555555")
        r += 3
        widths: dict[int, int] = {}
        for i, block in in_reading_order(result):
            kind = block.get("type")
            if kind == "heading":
                ws.cell(r, 1, block["text"]).font = Font(bold=True, size=12)
                r += 2
            elif kind in ("sentence", "text", "notice"):
                c = ws.cell(r, 1, block["text"])
                c.alignment = Alignment(wrap_text=False)
                c.font = Font(italic=kind == "notice")
                r += 2
            elif kind == "chart":
                said = (charts or {}).get(f"{result.get('id')}/{i}")
                chart = block["chart"]
                if not (said and said["description"]) and chart.get("description"):
                    said = {"description": chart["description"], "table": (said or {}).get("table")}
                for text, font in ((chart.get("headline"), Font(bold=True)), (chart.get("subtitle"), Font(color="555555")), (source_line(chart), Font(size=9, color="555555"))):
                    if text:
                        ws.cell(r, 1, text).font = font
                        r += 1
                if not said:
                    ws.cell(r, 1, f"[Chart: {block['chart'].get('title', '')}]").font = Font(italic=True, color="555555")
                    r += 2
                    continue
                if said["description"]:
                    ws.cell(r, 1, said["description"]).font = Font(italic=True)
                    r += 1
                table = said["table"]
                if table:
                    if table["caption"]:
                        ws.cell(r, 1, table["caption"]).font = Font(bold=True)
                        r += 1
                    named = [figure_in(line[0]) if line else None for line in table["rows"]]
                    for n_line, line in enumerate([table["columns"]] + table["rows"]):
                        for j, v in enumerate(line, start=1):
                            told = figure_in(v) if n_line and (j > 1 or all(named)) else None      # a number, so that it can be summed and charted (#395), with a comma where the page has one: 2019 may be a year
                            cell = ws.cell(r, j, told[0] if told else v)
                            cell.font = Font(bold=n_line == 0)
                            cell.alignment = Alignment(horizontal="left" if j == 1 else "right", wrap_text=n_line == 0, vertical="bottom" if n_line == 0 else None)
                            if told:
                                _, places, share = told
                                cell.number_format = ("#,##0" if "," in v else "0") + ("." + "0" * places if places else "") + ('"%"' if share else "")
                            else:
                                widths[j] = max(widths.get(j, 8), min(len(v), 28 if n_line == 0 else 40))
                        r += 1
                    if table["note"]:
                        ws.cell(r, 1, table["note"]).font = Font(italic=True, size=9, color="555555")
                        r += 1
                r += 1
            elif kind == "table":
                ws.cell(r, 1, block["title"]).font = Font(bold=True)
                r += 1
                cols = block["columns"]
                over = over_columns(block)
                for words, first, end in over:
                    ws.cell(r, first + 1, words).font = Font(bold=True)
                    if end - first > 1:
                        ws.merge_cells(start_row=r, end_row=r, start_column=first + 1, end_column=end)
                    ws.cell(r, first + 1).alignment = Alignment(horizontal="center")
                if over:
                    r += 1
                for j, c in enumerate(cols, start=1):
                    cell = ws.cell(r, j, c.get("label") or "")
                    cell.font = Font(bold=True)
                    cell.alignment = Alignment(horizontal="left" if at_start(cols, j - 1) else "right", wrap_text=True, vertical="bottom")
                    widths[j] = max(widths.get(j, 8), min(len(c.get("label") or ""), 28))
                r += 1
                last = {}
                for row in block["rows"]:
                    for j, c in enumerate(cols, start=1):
                        v = row.get(c["key"])
                        fmt = c.get("format", "num")
                        if fmt != "text" and row.get("_format"):
                            fmt = row["_format"]
                        if c.get("merge"):
                            if last.get(c["key"]) == v:
                                v = None
                            else:
                                last[c["key"]] = v
                        if v is None:
                            continue
                        cell = ws.cell(r, j, v if isinstance(v, (int, float)) and fmt != "text" else str(v))
                        if isinstance(v, (int, float)) and fmt in EXCEL_FORMATS:
                            # a count is shown whole when it is, or when it is large and weighted, as on the page; the cell still holds the full figure
                            whole = fmt == "n" and (float(v).is_integer() or abs(v) >= COUNT_WHOLE_FROM)
                            small = places_of_small(v) if fmt == "num" else 2 if fmt == "year" and not float(v).is_integer() else 0
                            cell.number_format = "#,##0" if whole else "0." + "0" * small if small else "0." + "0" * places_of_pct(v) + '"%"' if fmt == "pct" else EXCEL_FORMATS[fmt]
                        if row.get("_total") or row.get("_section"):
                            cell.font = Font(bold=True)
                        cell.alignment = Alignment(horizontal="left" if at_start(cols, j - 1) else "right")
                        if isinstance(v, str) and not row.get("_section"):          # its name runs on over the empty cells beside it
                            widths[j] = max(widths.get(j, 8), min(len(v), 40))
                    r += 1
                for f in block.get("footnotes") or []:
                    ws.cell(r, 1, f).font = Font(italic=True, size=9, color="555555")
                    r += 1
                r += 1
        for line in plain_lines(result.get("note") or "", figure):
            ws.cell(r, 1, line)
            r += 1
        for j, w in widths.items():
            ws.column_dimensions[get_column_letter(j)].width = w + 3
    if before or not wb.sheetnames:
        own_lines(wb.create_sheet("Notes" if before else "Output"), before, 1, Font, figure)
    formulas_as_text(wb)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def own_lines(ws, items: list[dict], r: int, Font, figure=None) -> int:
    """The person's headings and notes, from row r; gives the next free row."""
    for item in items:
        if own(item) == "heading":
            ws.cell(r, 1, item["text"]).font = Font(bold=True, size=16)
            r += 2
        else:
            for line in plain_lines(item["text"], figure):
                ws.cell(r, 1, line)
                r += 1
            r += 1
    return r


# ---------------------------------------------------------------- web page

CSS = """:root{color-scheme:light dark;--ink:#1b1b1b;--muted:#4d4d4d;--rule:#d4d4d4;--strong:#333;--paper:#fff;--soft:#f4f4f4;--accent:#bc005b}
@media screen and (prefers-color-scheme:dark){:root{--ink:#ececec;--muted:#b4b4b4;--rule:#3a3a3d;--strong:#c8c8c8;--paper:#151517;--soft:#202023;--accent:#ff7db5}}
body{font:16px/1.55 system-ui,-apple-system,"Segoe UI",Arial,sans-serif;color:var(--ink);background:var(--paper);max-width:980px;margin:2rem auto;padding:0 1rem}
a{color:var(--accent)}h1{font-size:1.6rem}h2{font-size:1.25rem;margin-top:2.2rem;border-top:1px solid var(--rule);padding-top:1rem}h3{font-size:1.1rem;margin-top:1.8rem}h4{font-size:1rem}
table{border-collapse:collapse;margin:.3rem 0 .2rem;font-variant-numeric:tabular-nums}caption{text-align:left;font-weight:700;padding:.5rem 0 .3rem}
th,td{padding:.28rem .7rem;border-bottom:1px solid var(--rule);text-align:right;vertical-align:top}thead th,thead td{border-bottom:2px solid var(--strong);vertical-align:bottom}
thead .over :is(th,td){border-bottom:0;padding-bottom:0;text-align:center}.t{text-align:left}tbody th{font-weight:400}tbody th.part{font-weight:700;padding-top:10px}tr.total :is(th,td){font-weight:700;border-top:1px solid var(--strong)}.fn{font-size:.875rem;color:var(--muted);margin:.1rem 0}.meta{color:var(--muted);font-style:italic;font-size:.9rem}
.notice{border-left:4px solid var(--accent);padding:.3rem .8rem;background:var(--soft)}.finding{font-size:1.05rem}img{max-width:100%;height:auto}
figure{margin:1rem 0}figcaption{margin-bottom:.4rem}details{margin:.4rem 0}summary{cursor:pointer;color:var(--muted)}
.wrap{overflow-x:auto}:focus-visible{outline:3px solid var(--accent);outline-offset:2px}@media print{h2{break-before:auto}table,figure{break-inside:avoid}}"""


def table_html(caption: str, columns: list[str], rows: list[list[str]], start: list[bool], totals: list[bool], over: list[tuple[str, int, int]] | None = None, sections=()) -> str:
    """A table of the web page. The first column names the rows, as on the
    screen (ResultTable.tsx), so a screen reader says it with each figure. A
    heading with no words, such as the corner above the names, is a plain
    cell: an empty heading would be read out as one."""
    def cell(text: str, scope: str, j: int) -> str:
        kind = ' class="t"' if start[j] else ""
        return f"<th scope=\"{scope}\"{kind}>{html.escape(text)}</th>" if scope and text else f"<td{kind}>{html.escape(text)}</td>"
    head = "".join(cell(c, "col", j) for j, c in enumerate(columns))
    parts = "".join(f"<th scope=\"colgroup\" colspan=\"{end - first}\">{html.escape(words)}</th>" for words, first, end in over or [])
    above = f"<tr class=\"over\"><td colspan=\"{over[0][1]}\"></td>{parts}</tr>" if over else ""
    def line(i: int, row: list[str]) -> str:
        if i in sections:
            return f"<th scope=\"colgroup\" class=\"t part\" colspan=\"{len(row)}\">{html.escape(row[0])}</th>"
        return "".join(cell(c, "row" if j == 0 else "", j) for j, c in enumerate(row))
    body = "".join(f"<tr{' class=\"total\"' if total else ''}>{line(i, row)}</tr>" for i, (row, total) in enumerate(zip(rows, totals)))
    named = f"<caption>{html.escape(caption)}</caption>" if caption else ""
    return f"<div class=\"wrap\" tabindex=\"0\" role=\"group\" aria-label=\"{html.escape(caption or 'Table')}\"><table>{named}<thead>{above}<tr>{head}</tr></thead><tbody>{body}</tbody></table></div>"


def to_html(items, meta, images, charts=None, pictures=None, figure=None, theme=None) -> str:
    figure = figure or figures_of(items)
    import base64

    e = html.escape
    out = [f"<!doctype html><html lang=\"en-GB\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"><title>{e(': '.join(dict.fromkeys(x for x in (title_of(meta), meta.get('name')) if x)))}</title><style>{CSS}{css_variables(theme) if theme else ''}</style></head><body><main>",
           f"{logo_html(theme) if theme else ''}<h1>{e(title_of(meta))}</h1><p class=\"meta\">{e(about_words(meta, items))}</p>"]
    under = 0                   # results go a level down under a heading of the person's own
    for result in items:
        if own(result) == "heading":
            under = 1
            out.append(f"<h2 class=\"own\">{e(result['text'])}</h2>")
            continue
        if own(result) == "note":
            out.append(note_html(result["text"], "", figure))
            continue
        out.append(f"<h{2 + under}>{e(result.get('title') or 'Result')}</h{2 + under}>")
        note = "; ".join(x for x in (when_words(result), describe_context(result)) if x)
        if note:
            out.append(f"<p class=\"meta\">{e(note)}</p>")
        for i, block in in_reading_order(result):
            kind = block.get("type")
            if kind == "heading":
                out.append(f"<h{3 + under}>{e(block['text'])}</h{3 + under}>")
            elif kind == "sentence":
                out.append(f"<p class=\"finding\">{e(unbroken(block['text']))}</p>")
            elif kind == "text":
                out.append(f"<p>{e(block['text'])}</p>")
            elif kind == "notice":
                out.append(f"<p class=\"notice\">{e(block['text'])}</p>")
            elif kind == "table":
                cols = block["columns"]
                out.append(table_html(block["title"], [c.get("label") or "" for c in cols], table_cells(block),
                                      [at_start(cols, j) for j in range(len(cols))], [bool(row.get("_total")) for row in block["rows"]], over_columns(block), section_rows(block)))
                out.extend(f"<p class=\"fn\">{e(f)}</p>" for f in block.get("footnotes") or [])
            elif kind == "chart":
                key = f"{result.get('id')}/{i}"
                png, said, svg = images.get(key), (charts or {}).get(key), (pictures or {}).get(key)
                chart = block["chart"]
                title = e(chart.get("title", ""))
                described = e(said["description"]) if said and said["description"] else e(chart.get("description") or "")
                head = []
                if chart.get("headline"):
                    head.append(f"<strong>{e(chart['headline'])}</strong>")
                if chart.get("subtitle"):
                    head.append(f"<span class=\"meta\">{e(chart['subtitle'])}</span>")
                caption = f"<figcaption>{'<br>'.join(head)}</figcaption>" if head else ""
                alt = described or "Chart: " + title
                if svg:
                    # Both schemes in one picture: the browser shows the one the reader's system asks for, and prints the light one.
                    light, dark = (base64.b64encode(svg[k].encode("utf-8")).decode("ascii") for k in ("light", "dark"))
                    out.append(f"<figure>{caption}<picture><source media=\"screen and (prefers-color-scheme: dark)\" srcset=\"data:image/svg+xml;base64,{dark}\">"
                               f"<img alt=\"{alt}\" src=\"data:image/svg+xml;base64,{light}\"></picture></figure>")
                elif png:
                    out.append(f"<figure>{caption}<img alt=\"{alt}\" src=\"data:image/png;base64,{base64.b64encode(png).decode('ascii')}\"></figure>")
                elif described:
                    out.append(f"<figure>{caption}<p>{described}</p></figure>")
                else:
                    out.append(f"<figure>{caption}<p class=\"meta\">[Chart: {title}]</p></figure>")
                if source_line(chart):
                    out.append(f"<p class=\"fn\">{e(source_line(chart))}</p>")
                if said and said["table"]:
                    t = said["table"]
                    table = table_html(t["caption"], t["columns"], t["rows"], [j == 0 for j in range(len(t["columns"]))], [False] * len(t["rows"]))
                    note = f"<p class=\"fn\">{e(t['note'])}</p>" if t["note"] else ""
                    out.append(f"<details><summary>Data behind the chart</summary>{table}{note}</details>")
        if result.get("note"):
            out.append(note_html(result["note"], "note", figure))
    out.append("</main></body></html>")
    return "".join(out)
