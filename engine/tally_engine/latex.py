"""The report as LaTeX source (#106), for people who compile with their own
LaTeX. Tally bundles no TeX: it writes a zip of report.tex and the charts
as PNG figures, and the person runs pdflatex, xelatex or lualatex on it.

It is made from the same blocks as the PDF and the slides (export.to_blocks),
so it says what the Word file says, in the same order. Charts stay where
they are read, not floated to the top of a page, with the headline as the
caption, the picture the page drew, its description beneath (and as the
picture's alternative text where the LaTeX is new enough to take one), the
source, and the data under it. The preamble uses only packages that every
TeX distribution has in its standard set."""

from __future__ import annotations

import io
import re
import zipfile

ESCAPE = {"\\": r"\textbackslash{}", "{": r"\{", "}": r"\}", "$": r"\$", "&": r"\&", "#": r"\#", "%": r"\%",
          "_": r"\_", "^": r"\textasciicircum{}", "~": r"\textasciitilde{}", "<": r"\textless{}", ">": r"\textgreater{}",
          "|": r"\textbar{}", "\u00a0": "~", "\u202f": r"\,", "\u2009": r"\,", "…": r"\ldots{}",
          "²": r"\textsuperscript{2}", "³": r"\textsuperscript{3}", "¹": r"\textsuperscript{1}", "°": r"\ensuremath{^\circ}",
          "−": r"\ensuremath{-}", "±": r"\ensuremath{\pm}", "×": r"\ensuremath{\times}", "÷": r"\ensuremath{\div}",
          "≤": r"\ensuremath{\leq}", "≥": r"\ensuremath{\geq}", "≠": r"\ensuremath{\neq}", "≈": r"\ensuremath{\approx}",
          "√": r"\ensuremath{\surd}", "∞": r"\ensuremath{\infty}", "→": r"\ensuremath{\rightarrow}", "·": r"\ensuremath{\cdot}",
          "•": r"\textbullet{}", "✓": "yes", "✗": "no",          # \checkmark needs amssymb; a word reads as well
          "′": r"\ensuremath{'}", "″": r"\ensuremath{''}",
          "\u2003": r"\quad{}", "\u2002": r"\enskip{}", "\u2007": r"\enskip{}", "\u200b": ""}
CONTROL = re.compile("[\x00-\x1f\x7f-\x9f]+")       # LaTeX stops at these
GREEK = "αβγδεζηθικλμνξπρστυφχψω"
for _letter, _name in zip(GREEK, ["alpha", "beta", "gamma", "delta", "epsilon", "zeta", "eta", "theta", "iota", "kappa", "lambda", "mu", "nu", "xi", "pi", "rho", "sigma", "tau", "upsilon", "phi", "chi", "psi", "omega"]):
    ESCAPE[_letter] = rf"\ensuremath{{\{_name}}}"
for _letter, _name in zip("ΓΔΘΛΞΠΣΦΨΩ", ["Gamma", "Delta", "Theta", "Lambda", "Xi", "Pi", "Sigma", "Phi", "Psi", "Omega"]):
    ESCAPE[_letter] = rf"\ensuremath{{\{_name}}}"
TYPOGRAPHIC = "“”‘’–—€£"           # pdfLaTeX's utf8 input knows these
NOT_IN_T1 = set("ĦħĸŀĿŉŦŧſ")       # letters among the first 384 that its fonts lack

# A table's type size by how many columns it has: (most columns, LaTeX's name, points, the gap at each side of a column).
SIZES = ((5, r"\small", 10, 6), (8, r"\footnotesize", 9, 4), (11, r"\scriptsize", 8, 3), (10**9, r"\tiny", 6, 2.5))
SPLIT_SIZE = 2          # and of one that has to be cut into parts, which can be read
PAGE = 465              # points across the page between its margins, with a little to spare
CHARACTER, BOLD = 0.5, 0.58        # how wide a character is, in the type's own size: a figure is exactly half
WRAPS_FROM = 14         # characters; a column of words longer than this may wrap
LEAST = 12              # characters a wrapped column is always given

PREAMBLE = r"""%% Made by Tally. Compile it with your own LaTeX: pdflatex, xelatex or
%% lualatex report.tex (run it twice so the table headings settle). The
%% charts are the PNG files in figures/. With xelatex or lualatex, any
%% script your labels use works once you choose a font that has it, with
%% \setmainfont from the fontspec package.
\documentclass[11pt,a4paper]{article}
\ifdefined\XeTeXversion\def\TallyUnicode{}\fi
\ifdefined\directlua\def\TallyUnicode{}\fi
\ifdefined\TallyUnicode
  \usepackage{fontspec}
  \newcommand\TallyOther[1]{#1}
\else
  \newcommand\TallyOther[1]{[?]}
  \usepackage[T1]{fontenc}
  \usepackage[utf8]{inputenc}
  \usepackage{lmodern}
\fi
\usepackage[margin=2.2cm]{geometry}
\usepackage{graphicx}
\usepackage{array}
\usepackage{longtable}
\usepackage{booktabs}
\usepackage{caption}
\usepackage[hidelinks]{hyperref}
\captionsetup{font=small,labelformat=empty,justification=raggedright,singlelinecheck=false}
\setlength{\parindent}{0pt}
\setlength{\parskip}{0.6em}
\providecommand\IfFormatAtLeastTF[3]{#3}
%% A picture's alternative text, where this LaTeX can carry it (2021 and later).
\IfFormatAtLeastTF{2021-11-15}
  {\newcommand\TallyPicture[2]{\includegraphics[width=\linewidth,keepaspectratio,height=0.6\textheight,alt={#2}]{#1}}}
  {\newcommand\TallyPicture[2]{\includegraphics[width=\linewidth,keepaspectratio,height=0.6\textheight]{#1}}}
"""


def _known(ch: str) -> bool:
    """Whether pdfLaTeX has this one as it stands."""
    return ord(ch) < 0x180 and ch not in NOT_IN_T1 or ch in TYPOGRAPHIC


def tex(text) -> str:
    """Words as LaTeX typesets them: its special characters escaped, and
    the signs statistics use (χ², ≤, −) written so every engine has them.
    A letter pdfLaTeX has no font for (a label in Greek or Chinese, say) is
    shown by xelatex and lualatex and stands as [?] in pdflatex, which would
    otherwise stop."""
    words = CONTROL.sub(" ", str(text or ""))
    return "".join(ESCAPE[ch] if ch in ESCAPE else ch if _known(ch) else rf"\TallyOther{{{ch}}}" for ch in words)


def alt(text) -> str:
    """Alternative text: plain words, with nothing LaTeX would read as a
    command or a group, and Greek letters spelt out."""
    words = "".join({"²": "2", "³": "3", "−": "-", "≤": "<=", "≥": ">=", "χ": "chi", "η": "eta", "α": "alpha", "ω": "omega"}.get(ch, ch) for ch in str(text or ""))
    words = re.sub(r"[\\{}$&#%_^~|]", " ", words)
    return " ".join(words.split())


def table(block: dict, out: list[str]) -> None:
    """A table, and never one that runs off the page, where its last columns
    would be lost: columns of words wrap, and one still too wide is cut into
    parts that each repeat the columns naming the rows."""
    columns, rows = [str(c) for c in block["columns"]], [[str(c) if c is not None else "" for c in r] for r in block["rows"]]
    if not columns:
        return
    align = block.get("align") or ["start"] + ["end"] * (len(columns) - 1)
    rows = [r + [""] * (len(columns) - len(r)) for r in rows]
    sections = set(block.get("sections") or [])              # a name right across the table, which is no column's
    longest = [max((len(r[j]) for i, r in enumerate(rows) if i not in sections), default=0) for j in range(len(columns))]
    heads = [_stacked(c, max(6, n)) for c, n in zip(columns, longest)]
    # Each column's width in characters: as it stands, and the least it can do with.
    natural = [max(n, max(len(x) for x in h) * BOLD / CHARACTER) for n, h in zip(longest, heads)]
    least = [min(n, LEAST) if side == "start" and n > WRAPS_FROM else n for n, side in zip(natural, align)]

    def room(size, count: int) -> float:
        """Characters a table of this many columns has, less the gaps."""
        _, _, points, gap = SIZES[size]
        return (PAGE - 2 * gap * (count - 1)) / (points * CHARACTER)

    size = next(i for i, (most, *_) in enumerate(SIZES) if len(columns) <= most)
    parts = [list(range(len(columns)))]
    if sum(least) > room(size, len(columns)):
        size = min(size, SPLIT_SIZE)
        names = next((j for j, side in enumerate(align) if side != "start"), 1) or 1          # the columns that name the rows
        parts, part = [], []
        for j in range(names, len(columns)):
            tried = [*range(names), *part, j]
            if part and sum(least[i] for i in tried) > room(size, len(tried)):
                parts.append([*range(names), *part])
                part = []
            part.append(j)
        parts.append([*range(names), *part])
    for k, part in enumerate(parts):
        caption = str(block.get("caption") or "")
        if len(parts) > 1:
            caption = f"{caption} (part {k + 1} of {len(parts)})".strip()
        _part(caption, [heads[j] for j in part], [[r[j] for j in part] for r in rows],
              _widths([natural[j] for j in part], [least[j] for j in part], room(size, len(part))), [align[j] for j in part], SIZES[size], out,
              [(o["text"], at[0], at[-1] + 1) for o in block.get("over") or [] if (at := [n for n, j in enumerate(part) if o["from"] <= j < o["to"]])], sections)
    if block.get("note"):
        out += [rf"{{\small\par\emph{{{tex(block['note'])}}}\par}}", ""]


def _stacked(words: str, width: float) -> list[str]:
    """A column heading over several lines, to about the width of the
    column's figures, so that it does not push the table off the page."""
    width = max([len(w) for w in words.split()] + [width if width < WRAPS_FROM else WRAPS_FROM])
    lines, line = [], ""
    for w in words.split():
        if line and len(line) + 1 + len(w) > width:
            lines.append(line)
            line = w
        else:
            line = f"{line} {w}".strip()
    return [*lines, line]


def _widths(natural: list[float], least: list[float], room: float) -> list[float | None]:
    """For each column, None to be as wide as its longest cell, or the
    characters it wraps to: what is left over goes to those that wrap, each
    in proportion to how much more it would take."""
    if sum(natural) <= room:
        return [None] * len(natural)
    spare = max(room - sum(least), 0) / max(sum(n - m for n, m in zip(natural, least)), 1e-9)
    return [None if n == m else m + (n - m) * min(spare, 1) for n, m in zip(natural, least)]


def _part(caption: str, heads: list[list[str]], rows: list[list[str]], widths: list[float | None], align: list[str], size: tuple, out: list[str], over: list[tuple[str, int, int]] | None = None, sections=()) -> None:
    _, name, points, gap = size
    spec = [rf">{{\raggedright\arraybackslash}}p{{{w * points * CHARACTER:.1f}pt}}" if w is not None else "l" if side == "start" else "r" for w, side in zip(widths, align)]

    def heading(j: int) -> str:
        lines = [rf"\textbf{{{tex(x)}}}" for x in heads[j]]
        if len(lines) == 1:
            return lines[0]
        return rf"\begin{{tabular}}[b]{{@{{}}{'r' if spec[j] == 'r' else 'l'}@{{}}}}" + r" \\ ".join(lines) + r"\end{tabular}"

    head = " & ".join(heading(j) for j in range(len(heads))) + r" \\"
    if over:                        # the headings over the columns of figures, each with a rule under it
        above = [rf"\multicolumn{{{end - first}}}{{c}}{{\textbf{{{tex(words)}}}}}" for words, first, end in over]
        head = "{} & " * over[0][1] + " & ".join(above) + r" \\ " + "".join(rf"\cmidrule({'lr' if end < len(heads) else 'l'}){{{first + 1}-{end}}}" for _, first, end in over) + "\n" + head
    out.append("{" + name + (rf"\setlength{{\tabcolsep}}{{{gap}pt}}" if gap != 6 else ""))
    out.append(r"\begin{longtable}{@{}" + "".join(spec) + r"@{}}")
    if caption:
        out.append(rf"\caption*{{\textbf{{{tex(caption)}}}}} \\")
    out += [r"\toprule", head, r"\midrule", r"\endfirsthead", r"\toprule", head, r"\midrule", r"\endhead"]
    # A row that starts with [ or * needs {} before it, or LaTeX takes it for an instruction about the line break above.
    out += [rf"\multicolumn{{{len(r)}}}{{@{{}}l@{{}}}}{{\textbf{{{tex(r[0])}}}}} \\*" if i in sections else ("{}" if r[0].lstrip()[:1] in ("[", "*") else "") + " & ".join(tex(c) for c in r) + r" \\" for i, r in enumerate(rows)]
    out += [r"\bottomrule", r"\end{longtable}", "}", ""]


def to_latex(report: dict, images: dict[str, bytes]) -> bytes:
    """report: export.to_blocks's answer. images: the charts as the page drew
    them, PNG by "<result id>/<block>". Answers a zip: report.tex and
    figures/figure-NN.png."""
    body: list[str] = [PREAMBLE, rf"\hypersetup{{pdftitle={{{alt(report['title'])}}},pdflang={{en-GB}}}}",
                       r"\begin{document}", "", rf"{{\LARGE\bfseries {tex(report['title'])}\par}}", rf"{{\large {tex(report['subtitle'])}\par}}", ""]
    pictures: dict[str, bytes] = {}
    for b in report["blocks"]:
        kind = b["kind"]
        if kind == "heading":
            body += [("\\section*{", "\\subsection*{", "\\subsubsection*{")[b["level"] - 1] + tex(b["text"]) + "}", ""]
        elif kind == "paragraph":
            body += [tex(b["text"]), ""]
        elif kind == "note":
            body += [rf"{{\small\itshape {tex(b['text'])}\par}}", ""]
        elif kind == "table":
            table(b, body)
        elif kind == "chart":
            png = images.get(b["key"])
            body.append(r"\begin{center}")
            if b["caption"]:
                body.append(rf"\captionof{{figure}}{{\textbf{{{tex(b['caption'])}}}}}")
            if png and png[:8] == b"\x89PNG\r\n\x1a\n":
                name = f"figures/figure-{len(pictures) + 1:02d}.png"
                pictures[name] = png
                body.append(rf"\TallyPicture{{{name}}}{{{alt(b['description'] or b['caption'])}}}")
            elif not b["description"]:
                body.append(rf"\emph{{[Chart: {tex(b['caption'])}]}}")
            body.append(r"\end{center}")
            if b["description"]:
                body.append(rf"{{\small\itshape {tex(b['description'])}\par}}")
            if b["source"]:
                body.append(rf"{{\footnotesize {tex(b['source'])}\par}}")
            body.append("")
    body += [r"\end{document}", ""]
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("report.tex", "\n".join(body).encode("utf-8"))
        for name, png in pictures.items():
            z.writestr(name, png)
    return out.getvalue()
