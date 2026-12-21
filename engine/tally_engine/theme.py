"""A report theme (#102): colours, type and a logo, sent by the page with a
download. Fairfold is the theme when none is sent, and the exports look as
they always have.

The page reads a theme file and checks it before it sends one; the checks
are made again here, because a download must never come out with text a
reader cannot see. Charts are drawn by the page in the theme's colours, so
only the colours of the words reach the engine:

    {"name": "Acme",
     "light": {"ink", "muted", "grid", "paper", "accent"},   # "#rrggbb"
     "dark":  {"ink", "muted", "grid", "paper", "accent"},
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
    from docx.shared import Cm, RGBColor

    fonts = theme.get("type", {})
    accent = RGBColor.from_string(theme["light"]["accent"][1:].upper())
    if fonts.get("body"):
        doc.styles["Normal"].font.name = fonts["body"]
    for style in doc.styles:
        if style.name == "Title" or style.name.startswith("Heading "):
            if fonts.get("headings") or fonts.get("body"):
                style.font.name = fonts.get("headings") or fonts["body"]
            style.font.color.rgb = accent
    logo = theme.get("logo")
    if logo and logo.get("png"):
        # A picture Word cannot take leaves the header plain.
        with suppress(UnrecognizedImageError, ValueError, OSError):
            para = doc.sections[0].header.paragraphs[0]
            shape = para.add_run().add_picture(io.BytesIO(logo["png"]), height=Cm(1.2))
            shape._inline.docPr.set("descr", logo["alt"])
