// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The layout of a PDF report (#96). The shell compiles this with the report
// as /report.json; src/report.rs checks its shape first. Text from the report
// goes in as strings, never as markup, so nothing in it is run as Typst.

#let doc = json("/report.json")
// A report theme (#102) sets the colours, the type and a logo; with none,
// the report has Fairfold's look. src/report.rs names only fonts it found.
#let theme = doc.at("theme", default: none)
#let themed(key, otherwise) = if theme == none { otherwise } else { theme.at(key, default: otherwise) }
#let ink = rgb(themed("ink", "#1f2328"))
#let muted = rgb(themed("muted", "#57606a"))
#let rule = rgb(themed("grid", "#d0d7de"))
#let accent = rgb(themed("accent", "#1f2328"))
#let paper = rgb(themed("paper", "#ffffff"))
#let soft = if theme == none { rgb("#f6f8fa") } else { color.mix((paper, 95%), (ink, 5%)) }
#let named(key) = { let name = themed(key, none); if name == none { () } else { (name,) } }
// Atkinson Hyperlegible covers Latin only; Noto Sans and Noto Sans Math
// carry Greek letters, Cyrillic, arrows and maths signs.
#let shipped = ("Atkinson Hyperlegible Next", "Noto Sans", "Noto Sans Math")

#set document(title: doc.title, author: "Tally")
#set page(
  paper: doc.paper,
  margin: (x: 2cm, top: 2cm, bottom: 2.4cm),
  numbering: "1 of 1",
  number-align: right,
  ..if paper != white { (fill: paper) },
)
#set text(font: named("body") + shipped, size: 10.5pt, fill: ink, lang: doc.lang)
#show raw: set text(font: ("Atkinson Hyperlegible Mono", "Noto Sans", "Noto Sans Math"))
#set par(leading: 0.7em, spacing: 1.1em)
#show heading: set text(font: named("headings") + shipped, weight: 700, fill: accent)
#show title: set text(font: named("headings") + shipped, fill: accent)
#show heading: set block(above: 1.6em, below: 0.8em)
#show heading.where(level: 1): set text(size: 15pt)
#show heading.where(level: 2): set text(size: 12.5pt)
#show heading.where(level: 3): set text(size: 11pt)
#show figure.caption: set text(size: 9.5pt)
#show figure: set block(breakable: true)
#show figure.where(kind: table): set figure.caption(position: top)
// A caption above a table never sits alone at the foot of a page (#272).
#show figure.caption.where(position: top): it => block(sticky: true, it)
#show figure.where(kind: table): set align(start)
#show table: set text(number-width: "tabular")

#let small(words, sticky: false) = block(above: 0.5em, sticky: sticky, text(size: 9pt, fill: muted, words))

#let chart(b) = layout(size => {
  let natural = measure(image(bytes(b.svg), format: "svg"))
  let width = size.width
  if natural.width > 0pt and natural.height > 0pt {
    // The page draws a full chart 720 px wide, which is 540 pt. A narrower one
    // is not blown up to the page's width, or two bars would fill half of it.
    width = calc.min(1, 1.3 * natural.width / 540pt) * size.width
    let high = natural.height * (width / natural.width)
    // A tall chart is made narrower so it fits on a page with its caption.
    if high > 15cm { width = width * (15cm / high) }
  }
  align(center, image(bytes(b.svg), format: "svg", width: width, alt: b.description))
})

// The logo, in the same place and about the size the web page gives it.
#let logo = themed("logo", none)
#if logo != none {
  let drawn(..size) = image(bytes(logo.svg), format: "svg", alt: logo.alt, ..size)
  block(below: 0.8cm, context {
    let natural = measure(drawn())
    // At most 1.4cm high and 6cm wide, whichever is reached first.
    if natural.height > 0pt and natural.width / natural.height > 6 / 1.4 { drawn(width: 6cm) } else { drawn(height: 1.4cm) }
  })
}

#title()
#if doc.at("subtitle", default: none) != none {
  block(below: 1.4em, text(fill: muted, doc.subtitle))
}

// A note straight after a heading (a result's date) holds on to what follows,
// so a heading and its note are never left alone at the foot of a page.
// So does the line that introduces a table or a chart under a heading (#350).
#let after-heading = false
#for (i, b) in doc.blocks.enumerate() {
  let next = doc.blocks.at(i + 1, default: (kind: none)).kind
  let sticky = after-heading and (b.kind == "note" or next in ("table", "chart"))
  after-heading = b.kind == "heading" or (sticky and b.kind == "note")
  if b.kind == "heading" {
    heading(level: b.level, b.text)
  } else if b.kind == "paragraph" {
    if sticky { block(above: 1.1em, below: 1.1em, sticky: true, par(b.text)) } else { par(b.text) }
  } else if b.kind == "note" {
    small(emph(b.text), sticky: sticky)
  } else if b.kind == "code" {
    block(fill: soft, inset: 8pt, radius: 3pt, width: 100%, raw(b.text, block: true))
  } else if b.kind == "table" {
    let n = b.columns.len()
    let aligns = b.at("align", default: none)
    let align-of = if aligns == none {
      (x, y) => if x == 0 { left } else { right }
    } else {
      (x, y) => if aligns.at(x) == "end" { right } else { left }
    }
    let whole = figure(
      kind: table,
      caption: b.at("caption", default: none),
      table(
        columns: n,
        align: align-of,
        stroke: (x, y) => (bottom: if y == 0 { 0.8pt + ink } else { 0.4pt + rule }),
        inset: (x: 5pt, y: 4pt),
        table.header(..b.columns.map(c => text(weight: 700, c))),
        ..b.rows.flatten(),
      ),
    )
    // A table of up to half a page moves to the next page rather than split
    // (#350). A longer one breaks, because moving it would leave a hole.
    if b.rows.len() > 60 { whole } else {
      context {
        let high = measure(whole, width: page.width - 4cm).height
        show figure: set block(breakable: high > (page.height - 4.4cm) / 2)
        whole
      }
    }
    if b.at("note", default: none) != none { small(b.note) }
  } else if b.kind == "chart" {
    figure(kind: image, caption: b.at("caption", default: none), chart(b))
    if b.at("source", default: none) != none { small(b.source) }
  }
}
