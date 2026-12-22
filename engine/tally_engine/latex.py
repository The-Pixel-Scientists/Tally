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
GREEK = "αβγδεζηθικλμνξπρστυφχψω"
for _letter, _name in zip(GREEK, ["alpha", "beta", "gamma", "delta", "epsilon", "zeta", "eta", "theta", "iota", "kappa", "lambda", "mu", "nu", "xi", "pi", "rho", "sigma", "tau", "upsilon", "phi", "chi", "psi", "omega"]):
    ESCAPE[_letter] = rf"\ensuremath{{\{_name}}}"
for _letter, _name in zip("ΓΔΘΛΞΠΣΦΨΩ", ["Gamma", "Delta", "Theta", "Lambda", "Xi", "Pi", "Sigma", "Phi", "Psi", "Omega"]):
    ESCAPE[_letter] = rf"\ensuremath{{\{_name}}}"
TYPOGRAPHIC = "“”‘’–—€£"           # pdfLaTeX's utf8 input knows these
LONG_CELL = 32          # a first column with longer words than this wraps, rather than running off the page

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


def tex(text) -> str:
    """Words as LaTeX typesets them: its special characters escaped, and
    the signs statistics use (χ², ≤, −) written so every engine has them.
    A letter pdfLaTeX has no font for (a label in Greek or Chinese, say) is
    shown by xelatex and lualatex and stands as [?] in pdflatex, which would
    otherwise stop."""
    return "".join(ESCAPE[ch] if ch in ESCAPE else ch if ord(ch) < 0x180 or ch in TYPOGRAPHIC else rf"\TallyOther{{{ch}}}" for ch in str(text or ""))


def alt(text) -> str:
    """Alternative text: plain words, with nothing LaTeX would read as a
    command or a group, and Greek letters spelt out."""
    words = "".join({"²": "2", "³": "3", "−": "-", "≤": "<=", "≥": ">=", "χ": "chi", "η": "eta", "α": "alpha", "ω": "omega"}.get(ch, ch) for ch in str(text or ""))
    words = re.sub(r"[\\{}$&#%_^~|]", " ", words)
    return " ".join(words.split())


def table(block: dict, out: list[str]) -> None:
    columns, rows = block["columns"], block["rows"]
    if not columns:
        return
    align = block.get("align") or ["start"] + ["end"] * (len(columns) - 1)
    spec = []
    for j, side in enumerate(align):
        longest = max((len(str(r[j])) for r in rows if j < len(r)), default=0)
        if j == 0 and longest > LONG_CELL:
            spec.append(r">{\raggedright\arraybackslash}p{0.32\linewidth}")
        else:
            spec.append("l" if side == "start" else "r")
    size = r"\small" if len(columns) <= 5 else r"\footnotesize\setlength{\tabcolsep}{4pt}" if len(columns) <= 8 \
        else r"\scriptsize\setlength{\tabcolsep}{3pt}" if len(columns) <= 11 else r"\tiny\setlength{\tabcolsep}{2.5pt}"

    def heading(j: int, words: str) -> str:
        """A column heading, wrapped to about the width of the column's
        figures, so long headings stack rather than push the table off the page."""
        width = max([len(w) for w in words.split()] + [len(str(r[j])) for r in rows if j < len(r)] + [6])
        lines, line = [], ""
        for w in words.split():
            if line and len(line) + 1 + len(w) > width:
                lines.append(line)
                line = w
            else:
                line = f"{line} {w}".strip()
        lines.append(line)
        if len(lines) == 1:
            return rf"\textbf{{{tex(words)}}}"
        side = "l" if spec[j] != "r" else "r"
        return rf"\begin{{tabular}}[b]{{@{{}}{side}@{{}}}}" + r" \\ ".join(rf"\textbf{{{tex(x)}}}" for x in lines) + r"\end{tabular}"

    head = " & ".join(heading(j, str(c)) for j, c in enumerate(columns)) + r" \\"
    out.append(r"{" + size)
    out.append(r"\begin{longtable}{@{}" + "".join(spec) + r"@{}}")
    if block.get("caption"):
        out.append(rf"\caption*{{\textbf{{{tex(block['caption'])}}}}} \\")
    out += [r"\toprule", head, r"\midrule", r"\endfirsthead", r"\toprule", head, r"\midrule", r"\endhead"]
    for r in rows:
        cells = [tex(r[j]) if j < len(r) else "" for j in range(len(columns))]
        out.append(" & ".join(cells) + r" \\")
    out += [r"\bottomrule", r"\end{longtable}"]
    if block.get("note"):
        out.append(rf"\par\emph{{{tex(block['note'])}}}")
    out.append(r"}")
    out.append("")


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
            body += [("\\section*{" if b["level"] == 1 else "\\subsection*{") + tex(b["text"]) + "}", ""]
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
