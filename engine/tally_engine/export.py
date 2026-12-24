"""The output as a file: Word, Excel, slides or a web page.

Tables and sentences are written from the saved results. A chart is drawn
by the page, not here, so the page sends each chart as a picture when it
asks for a download (images: {"<result id>/<block number>": PNG bytes});
a chart with no picture is named in the file and left out.
"""

from __future__ import annotations

import html
import io
import re

from .datasets import Problem, formulas_as_text
from .notes import figure_place, note_docx, note_html, plain_lines
from .results import COUNT_WHOLE_FROM, context_words, format_value
from .theme import LOGO_H, apply_docx, apply_pptx, css_variables, logo_html, logo_pptx, table_pptx

TITLE = "Tally output"


def title_of(meta: dict) -> str:
    """A report's title: the group's, in one made for each group (bygroup.py), or a codebook's."""
    return meta.get("titled") or TITLE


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
    """The line under a report's title: its file and how much it holds."""
    return meta.get("about") or f"File: {meta.get('name', '')}. {counted(items)}."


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


def printed_data(table: dict | None) -> tuple[dict | None, str]:
    """The data behind a chart as a printed report (PDF, Word, slides)
    shows it: the table when it is short, and otherwise a line saying where
    it is. A scatter plot's points fill pages that nobody reads, while the
    chart and its description say what they show; the web page keeps them
    folded away and Excel keeps them all."""
    if not table:
        return None, ""
    if len(table["rows"]) <= CHART_ROWS_IN_PRINT:
        return table, ""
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
    items = edited(items)
    if fmt in ("docx", "xlsx", "pptx", "html"):
        items, charts = printable(items), printable(charts)
        figures_from = None if figures_from is None else printable(figures_from)
    figure = figures_of(figures_from if figures_from is not None else items)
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

def to_blocks(items, meta, charts, pictures=None, figure=None) -> dict:
    """The output as the plain blocks a laid-out report is made of (the
    shell's PDF export, #96): {title, subtitle, blocks}, each block one of
    heading {level, text}, paragraph {text}, note {text}, table {caption,
    columns, rows, align, note} and chart {key, svg, description, caption,
    source}. It says what the Word file says, in the same order and the
    same words: cells as format_value writes them, the context line, the
    chart's headline, description and source, and the data the page shows
    under it. A chart's svg is its light picture when the page sent
    pictures (svg_pictures), and otherwise left empty for the page to fill
    in from what it drew, by key ("<result id>/<block number>"). A chart nobody has
    described keeps an empty description: a title is not alternative text,
    and the PDF export refuses such a chart in plain words rather than
    claim it can be read out (docs/STUDIO.md)."""
    figure = figure or figures_of(items)
    blocks: list[dict] = []

    def table(caption, columns, rows, align, note) -> None:
        blocks.append({"kind": "table", "caption": caption, "columns": columns, "rows": rows, "note": note, **({"align": align} if align else {})})

    for result in items:
        if own(result) == "heading":
            blocks.append({"kind": "heading", "level": 1, "text": result["text"]})
            continue
        if own(result) == "note":
            blocks += [{"kind": "paragraph", "text": line} for line in plain_lines(result["text"], figure)]
            continue
        blocks.append({"kind": "heading", "level": 1, "text": result.get("title") or "Result"})
        note = describe_context(result)
        stamp = (result.get("at") or "")[:16].replace("T", " ")
        if note or stamp:
            blocks.append({"kind": "note", "text": "; ".join(x for x in (stamp, note) if x)})
        for i, block in enumerate(result.get("blocks", [])):
            kind = "basic only" if block.get("plain") else block.get("type")      # Basic's everyday sentence (#275): the file has the finding
            if kind == "heading":
                blocks.append({"kind": "heading", "level": 2, "text": block["text"]})
            elif kind in ("sentence", "text"):
                blocks.append({"kind": "paragraph", "text": block["text"]})
            elif kind == "notice":
                blocks.append({"kind": "note", "text": block["text"]})
            elif kind == "table":
                cols = block["columns"]
                table(block["title"], [c.get("label") or "" for c in cols], table_cells(block),
                      ["start" if at_start(cols, j) else "end" for j in range(len(cols))], " ".join(block.get("footnotes") or []))
            elif kind == "chart":
                key = f"{result.get('id')}/{i}"
                chart, said = block["chart"], charts.get(key)
                if not (said and said["description"]) and chart.get("description"):
                    said = {"description": chart["description"], "table": (said or {}).get("table")}
                if chart.get("subtitle"):
                    blocks.append({"kind": "note", "text": chart["subtitle"]})
                blocks.append({"kind": "chart", "key": key, "svg": ((pictures or {}).get(key) or {}).get("light", ""), "description": (said or {}).get("description") or "",
                               "caption": chart.get("headline") or "", "source": source_line(chart)})
                t, instead = printed_data(said and said["table"])
                if instead:
                    blocks.append({"kind": "note", "text": instead})
                if t:
                    table(t["caption"], t["columns"], [[line[j] if j < len(line) else "" for j in range(len(t["columns"]))] for line in t["rows"]], None, t["note"])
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
    for section in doc.sections:
        section.left_margin = section.right_margin = Cm(2)
        section.top_margin = section.bottom_margin = Cm(2)
    readable_docx(doc, title_of(meta))
    if theme:
        apply_docx(doc, theme)
    doc.add_heading(title_of(meta), level=0)
    doc.add_paragraph(about_words(meta, items))
    for result in items:
        if own(result) == "heading":
            doc.add_heading(result["text"], level=1)
            continue
        if own(result) == "note":
            note_docx(doc, result["text"], figure)
            continue
        doc.add_heading(result.get("title") or "Result", level=1)
        note = describe_context(result)
        stamp = (result.get("at") or "")[:16].replace("T", " ")
        if note or stamp:
            para = doc.add_paragraph()
            para.paragraph_format.keep_with_next = True
            run = para.add_run("; ".join(x for x in (stamp, note) if x))
            run.italic = True
            run.font.size = Pt(9)
            run.font.color.rgb = RGBColor(0x55, 0x55, 0x55)
        after = ""
        for i, block in enumerate(result.get("blocks", [])):
            before, after = after, block.get("type")
            kind = "basic only" if block.get("plain") else block.get("type")      # Basic's everyday sentence (#275): the file has the finding
            if kind == "heading":
                doc.add_heading(block["text"], level=2)
            elif kind in ("sentence", "text"):
                para = doc.add_paragraph(block["text"])
                if before == "heading" and result["blocks"][i + 1: i + 2] and result["blocks"][i + 1].get("type") in ("table", "chart"):
                    para.paragraph_format.keep_with_next = True      # the line that introduces a table stays with it (#350)
            elif kind == "notice":
                run = doc.add_paragraph().add_run(block["text"])
                run.italic = True
            elif kind == "table":
                cap = doc.add_paragraph(style="Caption")
                cap.add_run(block["title"]).bold = True
                cap.paragraph_format.space_after = Pt(2)
                cap.paragraph_format.keep_with_next = True        # a title never ends a page without what it names (#327)
                cols = block["columns"]
                body = table_cells(block)
                table = doc.add_table(rows=1 + len(body), cols=len(cols))
                table.style = "Light List Accent 1" if "Light List Accent 1" in [s.name for s in doc.styles] else "Table Grid"
                header_row(table)
                for j, c in enumerate(cols):
                    cell = table.rows[0].cells[j]
                    cell.text = c.get("label") or ""
                    for par in cell.paragraphs:
                        par.alignment = WD_ALIGN_PARAGRAPH.LEFT if at_start(cols, j) else WD_ALIGN_PARAGRAPH.RIGHT
                        for r in par.runs:
                            r.bold = True
                            r.font.size = Pt(9)
                for r_i, line in enumerate(body):
                    total = bool(block["rows"][r_i].get("_total"))
                    for j, text in enumerate(line):
                        cell = table.rows[r_i + 1].cells[j]
                        cell.text = text
                        for par in cell.paragraphs:
                            par.alignment = WD_ALIGN_PARAGRAPH.LEFT if at_start(cols, j) else WD_ALIGN_PARAGRAPH.RIGHT
                            for r in par.runs:
                                r.font.size = Pt(9)
                                r.bold = total
                fit_columns(doc, table, [[c.get("label") or "" for c in cols], *body], 9)
                keep_rows(table)
                for f in block.get("footnotes") or []:
                    run = doc.add_paragraph().add_run(f)
                    run.italic = True
                    run.font.size = Pt(8.5)
                doc.add_paragraph()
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
                        shape = doc.add_picture(io.BytesIO(png), width=Cm(15))
                        drawn = True
                        if said and said["description"]:
                            shape._inline.docPr.set("descr", said["description"])     # read out by a screen reader
                    except Exception:
                        pass
                if said and said["description"]:
                    run = doc.add_paragraph().add_run(said["description"])
                    run.italic = True
                    run.font.size = Pt(9 if drawn else 10.5)
                elif not drawn:
                    run = doc.add_paragraph().add_run(f"[Chart: {block['chart'].get('title', '')}]")
                    run.italic = True
                if source_line(chart):
                    run = doc.add_paragraph().add_run(source_line(chart))
                    run.font.size = Pt(8.5)
                    run.font.color.rgb = RGBColor(0x55, 0x55, 0x55)
                shown, instead = printed_data(said and said["table"])
                if shown:
                    chart_table_docx(doc, shown, Pt)
                elif instead:
                    run = doc.add_paragraph().add_run(instead)
                    run.italic = True
                    run.font.size = Pt(8.5)
        if result.get("note"):
            note_docx(doc, result["note"], figure)
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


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


def column_widths(lines: list[list[str]], room: float, size: float) -> list[float]:
    """How wide to make each column, in points: first enough for its longest
    word, then what is left goes to the columns with more to say. Equal
    columns squeeze a question into a strip and break words in two.
    lines: the heading and the rows; size: the type's, in points."""
    letter, pad = 0.56 * size, 12.0             # an average bold letter, and a cell's margins
    n = len(lines[0])
    words = [[str(line[j]) for line in lines if j < len(line)] for j in range(n)]
    least = [pad + letter * max((len(w) for text in column for w in text.split()), default=1) for column in words]
    whole = [pad + letter * min(max(map(len, column), default=1), 48) for column in words]
    if sum(least) >= room:                      # more words than the page is wide: each gives way alike
        return [room * x / sum(least) for x in least]
    wanted, spare = [max(w - x, 0.0) for w, x in zip(whole, least)], room - sum(least)
    if sum(wanted) > spare:
        return [x + spare * more / sum(wanted) for x, more in zip(least, wanted)]
    over = room - sum(whole)                    # all of it fits: the rest is shared evenly, so the table still fills the page
    return [x + more + over / n for x, more in zip(least, wanted)]


def fit_columns(doc, table, lines: list[list[str]], size: float) -> None:
    """Set a table's columns to what is in them (column_widths)."""
    from docx.shared import Pt

    page = doc.sections[-1]
    room = (page.page_width - page.left_margin - page.right_margin) / 12700
    widths = [Pt(w) for w in column_widths(lines, room, size)]
    table.autofit = False
    for column, width in zip(table._tbl.tblGrid.gridCol_lst, widths):
        column.w = width
    for row in table._tbl.tr_lst:
        for cell, width in zip(row.tc_lst, widths):
            cell.width = width


def keep_rows(table) -> None:
    """A short table moves to the next page whole; a longer one keeps its
    header with its first rows (#350). No row is cut in two."""
    from docx.oxml import OxmlElement

    rows = list(table.rows)
    for row in rows:
        row._tr.get_or_add_trPr().insert(0, OxmlElement("w:cantSplit"))
    for row in rows[:-1] if len(rows) <= SHORT_TABLE + 1 else rows[:3]:
        for cell in row.cells:
            for para in cell.paragraphs:
                para.paragraph_format.keep_with_next = True


def header_row(table) -> None:
    """Mark a table's first row as its header: read out as the name of each
    column, and repeated at the top of each page a long table runs onto."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    trpr = table.rows[0]._tr.get_or_add_trPr()
    if trpr.find(qn("w:tblHeader")) is None:
        trpr.append(OxmlElement("w:tblHeader"))


def chart_table_docx(doc, table: dict, Pt) -> None:
    """The data behind a chart, small, under it."""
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
        grid.style = "Table Grid"
        header_row(grid)
        for r, line in enumerate([cols] + table["rows"]):
            for j in range(len(cols)):
                cell = grid.rows[r].cells[j]
                cell.text = line[j] if j < len(line) else ""
                for par in cell.paragraphs:
                    for run in par.runs:
                        run.font.size = Pt(8)
                        run.bold = r == 0
        fit_columns(doc, grid, [cols, *table["rows"]], 8)
        keep_rows(grid)
    if table["note"]:
        run = doc.add_paragraph().add_run(table["note"])
        run.italic = True
        run.font.size = Pt(8)


# ---------------------------------------------------------------- slides

SLIDE_W, SLIDE_H = 12_192_000, 6_858_000      # 16:9, in EMU (33.867 cm by 19.05 cm)
SLIDE_ROWS = 12                                # table rows on one slide before it carries on
SLIDE_TABLE_SLIDES = 3                         # a table carries on over at most this many slides
SLIDE_CHARS = 900                              # words on one slide before they carry on


def to_pptx(items, meta, images, charts, figure=None, theme=None) -> bytes:
    """The output as slides (#100), made from the same blocks as the PDF so
    it says the same words. Each chart has a slide of its own: its headline
    as the slide title, the picture the page drew, with the description as
    its alternative text and in the speaker notes, and its source beneath.
    The shapes go in the order they are read: title, picture, source. A
    table goes on as a plain table, carried on over up to three slides when
    it is long (a longer one stops there and says where the rest is), and the words of a result go on a slide before its charts. Only
    the default layouts, plain text boxes, pictures and tables are used, so
    the deck opens the same in PowerPoint, Keynote, Google Slides and
    LibreOffice. A chart with no picture is named on its slide instead.
    theme: a checked report theme, set as the deck's own (theme.apply_pptx),
    so slides added later in PowerPoint follow it too."""
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.text import PP_ALIGN
    from pptx.util import Emu, Pt

    report = to_blocks(items, meta, charts, figure=figure)
    deck = Presentation()
    deck.slide_width, deck.slide_height = Emu(SLIDE_W), Emu(SLIDE_H)
    if theme:
        apply_pptx(deck, theme)
    quiet = RGBColor.from_string(theme["light"]["muted"][1:].upper()) if theme else None        # sources and notes
    margin, top = Emu(457_200), Emu(1_371_600)
    width = Emu(SLIDE_W - 2 * margin)

    def slide(title: str):
        s = deck.slides.add_slide(deck.slide_layouts[5])          # "Title Only": the title is the slide's name
        s.shapes.title.text = title
        s.shapes.title.left, s.shapes.title.top, s.shapes.title.width = margin, Emu(228_600), width
        s.shapes.title.height = Emu(1_005_840)
        for p in s.shapes.title.text_frame.paragraphs:
            for r in p.runs:
                r.font.size = Pt(28)
        return s

    def text_box(s, lines: list[tuple[str, int, bool]], y, height):
        box = s.shapes.add_textbox(margin, y, width, height)
        frame = box.text_frame
        frame.word_wrap = True
        for n, (words, size, italic) in enumerate(lines):
            p = frame.paragraphs[0] if n == 0 else frame.add_paragraph()
            run = p.add_run()
            run.text = words
            run.font.size, run.font.italic = Pt(size), italic
            if quiet is not None and (italic or size == 12):
                run.font.color.rgb = quiet
            p.space_after = Pt(6)
        return box

    def notes(s, words: str) -> None:
        if words:
            s.notes_slide.notes_text_frame.text = words

    title = slide(report["title"])
    text_box(title, [(report["subtitle"], 20, False)], Emu(2_743_200), Emu(1_371_600))
    if theme:
        logo_pptx(title, theme, margin, Emu(SLIDE_H - margin - LOGO_H))

    heading, pending = report["title"], []

    def flush() -> None:
        while pending:
            take, size = [], 0
            while pending and (not take or size + len(pending[0][0]) <= SLIDE_CHARS):
                size += len(pending[0][0])
                take.append(pending.pop(0))
            s = slide(heading)
            text_box(s, take, top, Emu(SLIDE_H - top - margin))

    for b in report["blocks"]:
        kind = b["kind"]
        if kind == "heading" and b["level"] == 1:
            flush()
            heading = b["text"]
        elif kind == "heading":
            pending.append((b["text"], 20, False))
        elif kind == "paragraph":
            pending.append((b["text"], 18, False))
        elif kind == "note":
            pending.append((b["text"], 14, True))
        elif kind == "chart":
            flush()
            s = slide(b["caption"] or heading)
            low = Emu(SLIDE_H - margin - 457_200)
            png, drawn = images.get(b["key"]), None
            if png:
                try:
                    from PIL import Image
                    w, h = Image.open(io.BytesIO(png)).size
                    room_w, room_h = width, low - top
                    scale = min(room_w / w, room_h / h)
                    pw, ph = Emu(int(w * scale)), Emu(int(h * scale))
                    drawn = s.shapes.add_picture(io.BytesIO(png), Emu(int(margin + (room_w - pw) / 2)), top, pw, ph)
                except (OSError, ValueError):          # not a picture Pillow can read
                    drawn = None
            if drawn is not None:
                drawn.name = "Chart"
                drawn._element.nvPicPr.cNvPr.set("descr", b["description"])     # read out by a screen reader
            else:
                text_box(s, [(f"[Chart: {b['caption'] or heading}]", 18, True)] + ([(b["description"], 16, False)] if b["description"] else []),
                         top, low - top)
            if b["source"]:
                text_box(s, [(b["source"], 12, False)], low, Emu(457_200))
            notes(s, b["description"])
        elif kind == "table":
            flush()
            columns, rows, note = b["columns"], b["rows"], b["note"]
            most = SLIDE_ROWS * SLIDE_TABLE_SLIDES
            if len(rows) > most:            # nobody presents seven slides of one table: the rest is in the other downloads
                note = " ".join(x for x in (f"The first {most} of {len(rows)} rows: the whole table is in the Word and Excel downloads.", note) if x)
                rows = rows[:most]
            size = 14 if len(columns) <= 5 else 12 if len(columns) <= 8 else 10
            for start in range(0, max(len(rows), 1), SLIDE_ROWS):
                part = rows[start:start + SLIDE_ROWS]
                s = slide(b["caption"] + (" (continued)" if start else "") if b["caption"] else heading)
                low = SLIDE_H - margin - (457_200 if note else 0)
                shape = s.shapes.add_table(len(part) + 1, max(len(columns), 1), margin, top, width, Emu(min(low - top, 370_000 * (len(part) + 1))))
                grid = shape.table
                align = b.get("align") or ["start"] * len(columns)
                for r, line in enumerate([columns, *part]):
                    for c, words in enumerate(line):
                        cell = grid.cell(r, c)
                        cell.text = words
                        for p in cell.text_frame.paragraphs:
                            p.alignment = PP_ALIGN.LEFT if align[c] == "start" else PP_ALIGN.RIGHT
                            for run in p.runs:
                                run.font.size, run.font.bold = Pt(size), r == 0
                if theme:
                    table_pptx(shape, theme)
                if note and start + SLIDE_ROWS >= len(rows):
                    text_box(s, [(note, 12, True)], Emu(low), Emu(457_200))
    flush()
    out = io.BytesIO()
    deck.save(out)
    return out.getvalue()


# ---------------------------------------------------------------- Excel

EXCEL_FORMATS = {"int": "#,##0", "pct": '0.0"%"', "p": "0.000", "num": "0.000", "num1": "#,##0.0", "num2": "#,##0.00", "num3": "#,##0.000", "num4": "0.0000", "bf": "[<0.001]0.00E+00;[<1000000]#,##0.000;0.00E+00", "n": "#,##0.#", "auto": "General"}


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
        for i, block in enumerate(result.get("blocks", [])):
            kind = "basic only" if block.get("plain") else block.get("type")      # Basic's everyday sentence (#275): the file has the finding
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
                    for n_line, line in enumerate([table["columns"]] + table["rows"]):
                        for j, v in enumerate(line, start=1):
                            ws.cell(r, j, v).font = Font(bold=n_line == 0)
                        r += 1
                    if table["note"]:
                        ws.cell(r, 1, table["note"]).font = Font(italic=True, size=9, color="555555")
                        r += 1
                r += 1
            elif kind == "table":
                ws.cell(r, 1, block["title"]).font = Font(bold=True)
                r += 1
                cols = block["columns"]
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
                            # a large weighted count is shown whole, as on the page; the cell still holds the full figure
                            cell.number_format = "#,##0" if fmt == "n" and abs(v) >= COUNT_WHOLE_FROM else EXCEL_FORMATS[fmt]
                        if row.get("_total"):
                            cell.font = Font(bold=True)
                        cell.alignment = Alignment(horizontal="left" if at_start(cols, j - 1) else "right")
                        if isinstance(v, str):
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
a{color:var(--accent)}h1{font-size:1.6rem}h2{font-size:1.25rem;margin-top:2.2rem;border-top:1px solid var(--rule);padding-top:1rem}h3{font-size:1.05rem}
table{border-collapse:collapse;margin:.3rem 0 .2rem;font-variant-numeric:tabular-nums}caption{text-align:left;font-weight:700;padding:.5rem 0 .3rem}
th,td{padding:.28rem .7rem;border-bottom:1px solid var(--rule);text-align:right;vertical-align:top}thead th,thead td{border-bottom:2px solid var(--strong);vertical-align:bottom}
.t{text-align:left}tbody th{font-weight:400}tr.total :is(th,td){font-weight:700;border-top:1px solid var(--strong)}.fn{font-size:.875rem;color:var(--muted);margin:.1rem 0}.meta{color:var(--muted);font-style:italic;font-size:.9rem}
.notice{border-left:4px solid var(--accent);padding:.3rem .8rem;background:var(--soft)}.finding{font-size:1.05rem}img{max-width:100%;height:auto}
figure{margin:1rem 0}figcaption{margin-bottom:.4rem}details{margin:.4rem 0}summary{cursor:pointer;color:var(--muted)}
.wrap{overflow-x:auto}:focus-visible{outline:3px solid var(--accent);outline-offset:2px}@media print{h2{break-before:auto}table,figure{break-inside:avoid}}"""


def table_html(caption: str, columns: list[str], rows: list[list[str]], start: list[bool], totals: list[bool]) -> str:
    """A table of the web page. The first column names the rows, as on the
    screen (ResultTable.tsx), so a screen reader says it with each figure. A
    heading with no words, such as the corner above the names, is a plain
    cell: an empty heading would be read out as one."""
    def cell(text: str, scope: str, j: int) -> str:
        kind = ' class="t"' if start[j] else ""
        return f"<th scope=\"{scope}\"{kind}>{html.escape(text)}</th>" if scope and text else f"<td{kind}>{html.escape(text)}</td>"
    head = "".join(cell(c, "col", j) for j, c in enumerate(columns))
    body = "".join(f"<tr{' class=\"total\"' if total else ''}>{''.join(cell(c, 'row' if j == 0 else '', j) for j, c in enumerate(row))}</tr>" for row, total in zip(rows, totals))
    named = f"<caption>{html.escape(caption)}</caption>" if caption else ""
    return f"<div class=\"wrap\" tabindex=\"0\" role=\"group\" aria-label=\"{html.escape(caption or 'Table')}\"><table>{named}<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>"


def to_html(items, meta, images, charts=None, pictures=None, figure=None, theme=None) -> str:
    figure = figure or figures_of(items)
    import base64

    e = html.escape
    out = [f"<!doctype html><html lang=\"en-GB\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"><title>{e(title_of(meta))}: {e(meta.get('name', ''))}</title><style>{CSS}{css_variables(theme) if theme else ''}</style></head><body><main>",
           f"{logo_html(theme) if theme else ''}<h1>{e(title_of(meta))}</h1><p class=\"meta\">{e(about_words(meta, items))}</p>"]
    for result in items:
        if own(result) == "heading":
            out.append(f"<h2 class=\"own\">{e(result['text'])}</h2>")
            continue
        if own(result) == "note":
            out.append(note_html(result["text"], "", figure))
            continue
        out.append(f"<h2>{e(result.get('title') or 'Result')}</h2>")
        note = "; ".join(x for x in ((result.get("at") or "")[:16].replace("T", " "), describe_context(result)) if x)
        if note:
            out.append(f"<p class=\"meta\">{e(note)}</p>")
        for i, block in enumerate(result.get("blocks", [])):
            kind = "basic only" if block.get("plain") else block.get("type")      # Basic's everyday sentence (#275): the file has the finding
            if kind == "heading":
                out.append(f"<h3>{e(block['text'])}</h3>")
            elif kind == "sentence":
                out.append(f"<p class=\"finding\">{e(block['text'])}</p>")
            elif kind == "text":
                out.append(f"<p>{e(block['text'])}</p>")
            elif kind == "notice":
                out.append(f"<p class=\"notice\">{e(block['text'])}</p>")
            elif kind == "table":
                cols = block["columns"]
                out.append(table_html(block["title"], [c.get("label") or "" for c in cols], table_cells(block),
                                      [at_start(cols, j) for j in range(len(cols))], [bool(row.get("_total")) for row in block["rows"]]))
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
