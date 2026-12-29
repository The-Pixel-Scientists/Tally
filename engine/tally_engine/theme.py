"""A report theme (#102): colours, type and a logo, sent by the page with a
download. Fairfold is the theme when none is sent, and the exports look as
they always have.

The page reads a theme file and checks it before it sends one; the checks
are made again here, because a download must never come out with text a
reader cannot see. Charts are drawn by the page in the theme's colours; the
colours of the words do the rest. The charts' own colours come too, for a
project to keep (#98) and for the charts a person adds to the slides:

    {"name": "Acme",
     "light": {"ink", "muted", "grid", "paper", "accent",    # "#rrggbb"
               "mark"?, "series"?: [8], "diverge"?: [3]},
     "dark":  {the same},
     "type":  {"body"?, "headings"?},                        # font family names
     "logo":  {"light": SVG, "dark"?: SVG, "png": PNG data URL, "alt"}?}
"""

from __future__ import annotations

import base64
import binascii
import html
import re

from .datasets import Problem

HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
FONT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 \-]{0,59}$")
COLOURS = ("ink", "muted", "grid", "paper", "accent")
TEXT_COLOURS = {"ink": "Text", "muted": "Quieter text", "accent": "Links and headings"}
CHART_COLOURS = {"mark": 1, "series": 8, "diverge": 3}       # how many of each
LOGO_SVG = 200_000
LOGO_PNG = 2_000_000


def luminance(colour: str) -> float:
    def channel(c: int) -> float:
        v = c / 255
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4

    r, g, b = (int(colour[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def contrast(a: str, b: str) -> float:
    """The WCAG contrast ratio between two colours, from 1 to 21."""
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def blend(a: str, b: str, share: float) -> str:
    """Colour a moved `share` of the way towards b."""
    mix = (round(int(a[i:i + 2], 16) * (1 - share) + int(b[i:i + 2], 16) * share) for i in (1, 3, 5))
    return "#" + "".join(f"{v:02x}" for v in mix)


def safe_svg(svg: str) -> bool:
    """An SVG logo with nothing in it that runs or reaches out. It is shown
    as a picture, which runs nothing anyway; this keeps the file honest."""
    s = svg.lower()
    if len(svg) > LOGO_SVG or "<svg" not in s:
        return False
    if re.search(r"<script|<foreignobject|javascript:|\son[a-z]+\s*=|<!entity|<iframe|<object|<embed", s):
        return False
    # Links may point inside the logo or at an embedded picture, never elsewhere.
    for ref in re.findall(r"(?:href|src)\s*=\s*[\"']([^\"']*)", s):
        if not ref.startswith(("#", "data:image/")):
            return False
    return "url(http" not in s.replace(" ", "") and "@import" not in s


def read_theme(sent) -> dict | None:
    """The theme a download asked for, checked; None for Fairfold."""
    if sent is None:
        return None
    if not isinstance(sent, dict):
        raise Problem("The theme was not in the expected form.")
    name = sent.get("name")
    name = name.strip()[:60] if isinstance(name, str) and name.strip() else "Theme"
    out: dict = {"name": name}
    problems: list[str] = []
    for scheme in ("light", "dark"):
        given = sent.get(scheme)
        if not isinstance(given, dict):
            raise Problem(f"The theme {name} has no {scheme} colours.")
        colours = {}
        for key in COLOURS:
            value = given.get(key)
            if not isinstance(value, str) or not HEX.match(value):
                raise Problem(f"The theme {name} needs its {scheme} {key} colour as #rrggbb.")
            colours[key] = value.lower()
        for key, said in TEXT_COLOURS.items():
            ratio = contrast(colours[key], colours["paper"])
            if ratio < 4.5:
                problems.append(f"{said} in the {scheme} colours have a contrast of {ratio:.1f} to 1 with the paper; words need at least 4.5 to 1.")
        for key, many in CHART_COLOURS.items():
            value = given.get(key)
            listed = [value] if many == 1 else value if isinstance(value, list) else []
            if len(listed) == many and all(isinstance(v, str) and HEX.match(v) for v in listed):
                colours[key] = value.lower() if many == 1 else [v.lower() for v in value]
        out[scheme] = colours
    if problems:
        raise Problem(f"The theme {name} cannot be used: " + " ".join(problems))
    kind = sent.get("type")
    if isinstance(kind, dict):
        fonts = {k: kind[k].strip() for k in ("body", "headings") if isinstance(kind.get(k), str) and FONT.match(kind[k].strip())}
        if fonts:
            out["type"] = fonts
    logo = sent.get("logo")
    if isinstance(logo, dict) and isinstance(logo.get("light"), str):
        if not safe_svg(logo["light"]) or (logo.get("dark") is not None and not (isinstance(logo["dark"], str) and safe_svg(logo["dark"]))):
            raise Problem(f"The theme {name}'s logo is not a plain SVG picture: it must not run scripts or load anything from elsewhere.")
        alt = logo.get("alt")
        if not isinstance(alt, str) or not alt.strip():
            raise Problem(f"The theme {name}'s logo needs alternative text, such as the organisation's name.")
        kept = {"light": logo["light"], "alt": alt.strip()[:200]}
        if isinstance(logo.get("dark"), str):
            kept["dark"] = logo["dark"]
        png = logo.get("png")
        if isinstance(png, str) and png.startswith("data:image/png;base64,") and len(png) < LOGO_PNG:
            try:
                raw = base64.b64decode(png.split(",", 1)[1], validate=True)
            except (binascii.Error, ValueError):
                raw = b""
            if raw[:8] == b"\x89PNG\r\n\x1a\n":
                kept["png"] = raw
        out["logo"] = kept
    return out


def kept_theme(theme: dict) -> dict:
    """A checked theme as it is kept on a file and in a project (#98): the
    same shape read_theme takes, with the logo's picture as a data URL
    again, so a project's theme is checked afresh when it is opened."""
    out = {k: v for k, v in theme.items() if k != "logo"}
    if theme.get("logo"):
        logo = {k: v for k, v in theme["logo"].items() if k != "png"}
        if theme["logo"].get("png"):
            logo["png"] = "data:image/png;base64," + base64.b64encode(theme["logo"]["png"]).decode("ascii")
        out["logo"] = logo
    return out


def font_stack(name: str | None, fallback: str) -> str:
    return f"\"{name}\",{fallback}" if name else fallback


SANS = "system-ui,-apple-system,\"Segoe UI\",Arial,sans-serif"


def css_variables(theme: dict) -> str:
    """The web page's colours and type from a theme, in place of Fairfold's."""
    def scheme(c: dict) -> str:
        return (f"--ink:{c['ink']};--muted:{c['muted']};--rule:{c['grid']};--strong:{c['muted']};"
                f"--paper:{c['paper']};--soft:{blend(c['paper'], c['ink'], 0.05)};--accent:{c['accent']}")
    fonts = theme.get("type", {})
    body = font_stack(fonts.get("body"), SANS)
    heads = font_stack(fonts.get("headings") or fonts.get("body"), SANS)
    return (f":root{{{scheme(theme['light'])}}}"
            f"@media screen and (prefers-color-scheme:dark){{:root{{{scheme(theme['dark'])}}}}}"
            f"body{{font-family:{body}}}h1,h2,h3{{font-family:{heads};color:var(--accent)}}"
            ".logo{display:block;max-height:3.5rem;max-width:14rem;width:auto;margin-bottom:1rem}")


def logo_html(theme: dict) -> str:
    logo = theme.get("logo")
    if not logo:
        return ""
    def url(svg: str) -> str:
        return "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode("ascii")
    img = f"<img class=\"logo\" alt=\"{html.escape(logo['alt'])}\" src=\"{url(logo['light'])}\">"
    if logo.get("dark"):
        return f"<picture><source media=\"screen and (prefers-color-scheme: dark)\" srcset=\"{url(logo['dark'])}\">{img}</picture>"
    return img


def apply_docx(doc, theme: dict) -> None:
    """A Word document's type, heading colour and logo from a theme. Word has
    one colour scheme, the light one."""
    import io
    from contextlib import suppress

    from docx.image.exceptions import UnrecognizedImageError
    from docx.oxml.ns import qn
    from docx.shared import Cm, RGBColor

    def name(style, font: str) -> None:
        """Set a style's font. The template's own headings name the font of
        Word's theme too, and Word goes by that one while it is there (#394)."""
        style.font.name = font
        put = style.element.rPr.rFonts
        for of in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
            put.attrib.pop(qn(f"w:{of}"), None)

    fonts = theme.get("type", {})
    accent = RGBColor.from_string(theme["light"]["accent"][1:].upper())
    if fonts.get("body"):
        name(doc.styles["Normal"], fonts["body"])
    for style in doc.styles:
        if style.name == "Title" or style.name.startswith("Heading "):
            if fonts.get("headings") or fonts.get("body"):
                name(style, fonts.get("headings") or fonts["body"])
            style.font.color.rgb = accent
    logo = theme.get("logo")
    if logo and logo.get("png"):
        # A picture Word cannot take leaves the header plain.
        with suppress(UnrecognizedImageError, ValueError, OSError):
            para = doc.sections[0].header.paragraphs[0]
            shape = para.add_run().add_picture(io.BytesIO(logo["png"]), height=Cm(1.2))
            shape._inline.docPr.set("descr", logo["alt"])
            for section in doc.sections:            # a logo as tall as this met the first line of the page (#509)
                section.header_distance, section.top_margin = Cm(1), Cm(2.8)


LOGO_H = 432_000            # a slide's logo is 1.2 cm high, as Word's is, in EMU


def apply_pptx(deck, theme: dict) -> None:
    """The deck's own theme (its colours and fonts, in ppt/theme/theme1.xml)
    from a report theme's light colours, so the slides here and any added
    later take them, and PowerPoint's Design tab shows them. Titles are in
    the accent."""
    from lxml import etree
    from pptx.opc.constants import RELATIONSHIP_TYPE as RT
    from pptx.oxml.ns import qn

    light, fonts = theme["light"], theme.get("type", {})
    master = deck.slide_master
    part = master.part.part_related_by(RT.THEME)
    root = etree.fromstring(part.blob)
    root.set("name", theme["name"])
    # Words, paper, quieter words, a tint of the paper; then the accent, and links.
    slots = {"dk1": light["ink"], "lt1": light["paper"], "dk2": light["muted"], "lt2": blend(light["paper"], light["ink"], 0.05),
             "accent1": light["accent"], "hlink": light["accent"], "folHlink": light["muted"],
             **{f"accent{n}": colour for n, colour in enumerate(light.get("series", [])[:5], 2)}}
    for slot, colour in slots.items():
        node = root.find(f".//{qn('a:clrScheme')}/{qn('a:' + slot)}")
        for child in list(node):
            node.remove(child)
        etree.SubElement(node, qn("a:srgbClr")).set("val", colour[1:].upper())
    for which, name in (("major", fonts.get("headings") or fonts.get("body")), ("minor", fonts.get("body"))):
        if name:
            root.find(f".//{qn('a:' + which + 'Font')}/{qn('a:latin')}").set("typeface", name)
    part._blob = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
    for style in master._element.iter(qn("p:titleStyle")):
        for fill in style.iter(qn("a:schemeClr")):
            fill.set("val", "accent1")


def logo_pptx(slide, theme: dict, left, top) -> None:
    """The logo at the foot of a slide, with its alternative text."""
    import io
    from contextlib import suppress

    logo = theme.get("logo")
    if logo and logo.get("png"):
        with suppress(ValueError, OSError):         # a picture PowerPoint cannot take leaves the slide plain
            shape = slide.shapes.add_picture(io.BytesIO(logo["png"]), left, top, height=LOGO_H)
            shape.name = "Logo"
            shape._element.nvPicPr.cNvPr.set("descr", logo["alt"])


def table_pptx(shape, theme: dict, heads: int = 1) -> None:
    """A slide's table in a theme: the headings on the accent, plain rows
    with a rule under each. Set on the cells, as a built-in style's tints
    of the accent are not checked for contrast."""
    from lxml import etree
    from pptx.dml.color import RGBColor
    from pptx.oxml.ns import qn

    light = {k: RGBColor.from_string(theme["light"][k][1:].upper()) for k in COLOURS}
    table = shape.table
    table.horz_banding = False
    for r, row in enumerate(table.rows):
        for cell in row.cells:
            cell.fill.solid()
            cell.fill.fore_color.rgb = light["accent"] if r < heads else light["paper"]
            for p in cell.text_frame.paragraphs:
                for run in p.runs:
                    run.font.color.rgb = light["paper"] if r < heads else light["ink"]
            props = cell._tc.get_or_add_tcPr()
            for at, side in enumerate(("lnL", "lnR", "lnT", "lnB")):                     # in this order, before the fill, as the schema has them
                line = etree.Element(qn("a:" + side), w="9525")
                if side in ("lnL", "lnR"):
                    etree.SubElement(line, qn("a:noFill"))
                else:
                    etree.SubElement(etree.SubElement(line, qn("a:solidFill")), qn("a:srgbClr")).set("val", str(light["grid"]))
                props.insert(at, line)
