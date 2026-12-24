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

// How wide to make a table's columns, and how large its type: enough for the
// longest word of every column, so that no word runs into the next column or
// is cut in two (#388, #394). What is left goes to the columns with more to
// say. The type gets smaller before a word does not fit, and a table too wide
// for the smallest type gets a page on its side.
#let type-sizes = (10.5pt, 9.5pt, 8.5pt, 7.5pt, 7pt)
#let cell-margin = 5pt
#let fitted(b, upright, sideways) = {
  let longest(texts, most) = texts.dedup().sorted(key: w => -w.clusters().len()).slice(0, calc.min(most, texts.dedup().len()))
  let wide(body) = measure(body).width / 1pt
  let bold(w) = wide(text(size: 10pt, weight: 700, w))
  let plain(w) = wide(text(size: 10pt, w))
  // Measured once, at 10 pt: a line's width goes with the size of its type.
  let least = ()
  let whole = ()
  let parts = b.at("sections", default: ())           // a name right across the table is no column's
  let lines = b.rows.enumerate().filter(((i, _)) => i not in parts).map(((_, r)) => r)
  for (j, name) in b.columns.enumerate() {
    let cells = lines.map(r => r.at(j, default: ""))
    let words = longest(cells.map(c => c.split()).flatten(), 8)
    least.push(calc.max(1, ..name.split().map(bold), ..words.map(plain)))
    whole.push(calc.max(1, bold(name), ..longest(cells, 4).map(plain)))
  }
  let margins = 2 * cell-margin * b.columns.len()
  let needs(size, widths) = widths.sum() * 1pt * (size / 10pt) * 1.02 + margins
  // The first column names the rows: a few words to a line, where the type need not be small for it. One of words
  // after it ("Column %") stays on one line.
  let words-in(j) = b.at("align", default: none) != none and b.align.at(j) != "end"
  let easy = least.zip(whole).enumerate().map(((j, (few, all))) => if j == 0 or words-in(j) { calc.max(few, calc.min(all, if j == 0 { 110 } else { 60 })) } else { few })
  let fits(room) = {
    let size = type-sizes.find(s => s >= 8.5pt and needs(s, easy) <= room)
    if size == none { type-sizes.find(s => needs(s, least) <= room) } else { size }
  }
  let turned = fits(upright) == none
  let room = if turned { sideways } else { upright }
  let size = fits(room)
  if size == none { size = type-sizes.last() }
  let at(widths) = widths.map(w => w * 1pt * (size / 10pt) * 1.02 + 2 * cell-margin)
  let (few, all) = (at(if needs(size, easy) <= room { easy } else { least }), at(whole))
  let columns = if all.sum() <= room { all } else {
    let spare = calc.max(0pt, room - few.sum())
    let wanted = few.zip(all).map(((x, w)) => w - x)
    // A long question takes most of what is left, but not so much that a short one beside it is squeezed.
    let share = wanted.map(w => calc.sqrt(w / 1pt))
    few.zip(share).map(((x, s)) => x + if share.sum() == 0 { 0pt } else { spare * (s / share.sum()) })
  }
  (columns: columns, size: size, turned: turned)
}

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
// The words between a heading and the table under it. They wait for the table, so that when it needs a page on its
// side they go there with it, and no heading is left on a page of its own.
#let words-before(i) = {
  let j = i
  while j > 0 and doc.blocks.at(j - 1).kind in ("note", "paragraph") { j -= 1 }
  if i - j > 4 or j == 0 or doc.blocks.at(j - 1).kind != "heading" { return () }
  while j > 0 and doc.blocks.at(j - 1).kind == "heading" { j -= 1 }
  range(j, i)
}
#let waiting = doc.blocks.enumerate().filter(((_, b)) => b.kind == "table").map(((i, _)) => words-before(i)).flatten()
#let before = ()
#for (i, b) in doc.blocks.enumerate() {
  let next = doc.blocks.at(i + 1, default: (kind: none)).kind
  let sticky = after-heading and (b.kind == "note" or next in ("table", "chart"))
  after-heading = b.kind == "heading" or (sticky and b.kind == "note")
  if b.kind in ("heading", "paragraph", "note") {
    let words = if b.kind == "heading" { heading(level: b.level, b.text) } else if b.kind == "note" {
      small(emph(b.text), sticky: sticky)
    } else if sticky { block(above: 1.1em, below: 1.1em, sticky: true, par(b.text)) } else { par(b.text) }
    if i in waiting { before.push(words) } else { words }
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
    let over = b.at("over", default: ())
    let parts = b.at("sections", default: ())
    let top = if over.len() == 0 { 0 } else { 1 }
    let whole(fit) = figure(
      kind: table,
      caption: b.at("caption", default: none),
      {
        set text(size: fit.size)
        table(
          columns: fit.columns,
          align: align-of,
          stroke: (x, y) => if y < top { none } else { (bottom: if y == top { 0.8pt + ink } else { 0.4pt + rule }) },
          inset: (x: cell-margin, y: 4pt),
          table.header(
            // The headings over the columns of figures, such as the questions they come from, on a line of their own,
            // each with a rule as wide as its columns and a gap before the next.
            ..if over.len() > 0 {
              (table.cell(colspan: over.at(0).from)[], ..over.map(o => table.cell(
                colspan: o.to - o.from,
                align: center,
                inset: (x: cell-margin, top: 4pt, bottom: 0pt),
                block(width: 100%, inset: (bottom: 4pt), stroke: (bottom: 0.4pt + rule), text(weight: 700, o.text)),
              )))
            },
            ..b.columns.map(c => text(weight: 700, c)),
          ),
          // The name of a part of the table is a heading for the rows under it: never the last line of a page, and
          // said again on the next page that the part runs on to.
          ..b.rows.enumerate().map(((i, r)) => if i in parts {
            (table.header(level: 2, table.cell(colspan: n, align: left, inset: (top: 9pt), text(weight: 700, r.first()))),)
          } else { r }).flatten(),
        )
      },
    )
    let note = if b.at("note", default: none) != none { small(b.note) }
    let lead = before.join()
    before = ()
    context {
      let (across, down) = (page.width, page.height)
      let fit = fitted(b, across - 4cm, down - 4cm)
      let drawn = whole(fit)
      if fit.turned {
        page(flipped: true, { lead; drawn; note })
      } else {
        // A table of up to half a page moves to the next page rather than split
        // (#350). A longer one breaks, because moving it would leave a hole.
        show figure: set block(breakable: b.rows.len() > 60 or measure(drawn, width: across - 4cm).height > (down - 4.4cm) / 2)
        lead
        drawn
        note
      }
    }
  } else if b.kind == "chart" {
    // A chart's caption and source stay on its page (#394).
    let source = b.at("source", default: none)
    show figure: set block(breakable: false, sticky: source != none)
    figure(kind: image, caption: b.at("caption", default: none), chart(b))
    if source != none { small(source) }
  }
}
