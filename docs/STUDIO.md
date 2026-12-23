# Report and chart studio

What Tally's Report workspace grows into after v1.0: a chart built for each
test, an editor to finish it, and reports that export cleanly. The
[roadmap](ROADMAP.md) says when.

Last updated 23 December 2026.

## Where it lives

The studio is part of Tally, not a companion app. The engine already
describes every chart as data and the Report workspace already draws those
descriptions, so a second app would start by rebuilding both, then need its
own installers, updates and audits.

The chart code is a package of its own with no knowledge of the app: it
takes a chart description and returns an SVG. Anything else that wants
Tally's charts can use it unchanged.

## What it does

1. **A chart built for the test.** Each result opens with the chart a
   statistician would draw for it. A t-test shows both groups and the
   difference with its interval. A survival analysis shows stepped curves
   with the numbers at risk underneath.
2. **A chart editor.** Change the title, labels, order, highlight and
   annotations, and pick a size for a report, a slide or a social post.
   Edits are stored as a small set of changes on top of the engine's
   description, so running the analysis again keeps them.
3. **A report builder.** Pick kept results, arrange them into sections and
   write around them. Figures quoted in the text stay linked to their
   result, so a new run updates the prose, the table and the chart together.
4. **Exports.** One self-contained web page with light and dark themes, a
   tagged PDF, Word, slides, and single charts as SVG or PNG.

## The chart for each family

The engine began with eight kinds of chart: bar, histogram, box, scatter,
line, heat map, forest and line segments. The studio added fourteen more.
Every analysis has at least one, and a test keeps it so. A chart only draws
figures the engine has already worked out and checked against R.

| Family | What the studio draws |
| --- | --- |
| Describe | Diverging stacked bars for agreement scales, dot plots with intervals, raincloud plots, mosaic plots for crosstabs |
| Compare groups | Estimation plots (each group, then the difference and its interval on its own axis), interaction plots, pairwise comparison marks |
| Non-parametric tests | Paired slope charts, ranked distributions, medians with intervals |
| Relationships | Correlation matrix with size and sign, scatter with fitted line and band, scatterplot matrix |
| Predict | Coefficient plots, predicted values with bands, a four-panel residual check, simple slopes, mediation path diagrams |
| Scales and structure | Scree plot, loading heat map, biplot, correspondence map |
| Classify | Cluster profiles, tree diagrams, confusion matrix, ROC curve with the chosen cut-off |
| Time to event | Stepped survival curves with bands, censoring ticks and a numbers-at-risk table |
| Time series | Decomposition panels, forecast fan with intervals |
| Missing data | Missingness pattern matrix, observed against imputed distributions |
| Planning and synthesis | Power curve with the target marked, meta-analysis forest with weights, funnel plot, balance plot for matching |

Where a file has weights, strata or clusters, every interval drawn is the
design-based one and the chart's footer gives the unweighted number of
cases.

## Rules every chart follows

The chart package enforces these, so they do not depend on who is editing.

- **The title states the finding.** It is written from the same template as
  the result's sentence and can be edited. A subtitle says who was asked and
  when. The footer carries the source and the number of cases.
- **Uncertainty is drawn wherever the engine gives it.** Intervals appear by
  default. Bars start at zero.
- **Colour never carries meaning alone.** Series are labelled directly in
  preference to a legend, a second series differs by shape or pattern as
  well as hue, and a chart takes eight series at most.
- **Ink first.** A single series is drawn in ink. Colour is kept for
  emphasis and comes from Fairfold's tokens, in light and dark.
- **Every chart has words and numbers behind it.** Each carries a text
  description and its data table, both reachable by keyboard and both
  written into every export.
- **Keyboard and motion.** Arrow keys move through the marks and values are
  announced. Nothing needs animation to be read, and reduced motion is
  respected.
- **Standards.** WCAG 2.2 AA for the app and web page reports, PDF/UA-1 for
  PDF, and alt text with a set reading order on slides.
- **Themes are files.** A theme is a small token file of colours, type and a
  logo. Fairfold is the only theme at first, and an organisation's brand can
  be added without code.

## Built with

Every library is open source and on the allowed list in
[`licence-policy.json`](../licence-policy.json).

| Job | Library | Licence | Why this one |
| --- | --- | --- | --- |
| Drawing charts | Observable Plot with D3, already in Tally | ISC | Draws SVG, so no WebGL on Linux, and every mark can carry a label for screen readers |
| Narrative editor | Tiptap 3, core only | MIT | Structured text with charts and live figures as blocks. The paid extensions are not used |
| PDF | Typst, as a Rust library in the shell | Apache-2.0 | Tagged PDF by default and PDF/UA-1 on request. The export fails if a chart lacks its description |
| PNG | resvg, in the shell | Apache-2.0 or MIT | Turns the same SVG into a picture with no system libraries, so all three systems give the same pixels |
| Slides | python-pptx, in the engine | MIT (Pillow, which it needs, is MIT-CMU) | Places each chart on a slide as a picture with its alt text, title and source |
| Word | python-docx, already in the engine | MIT | Extends the export Tally has |
| Type | Atkinson Hyperlegible Next, already in Tally | OFL | Fairfold's typeface, embedded in every export |
| Checks in CI, never shipped | axe-core for web pages, veraPDF for PDF | MPL-2.0; GPL-3.0-or-later or MPL-2.0 | Automated accessibility checks on every exported sample |

## Decisions

- **Typst for PDF, not LaTeX.** A TeX distribution would add hundreds of
  megabytes to the installer or fetch packages from the network, and Typst
  tags its PDFs by default. A LaTeX source export, with charts as figures,
  is there for people who compile with their own installation (#106): a
  zip of report.tex and the charts as PNG files, which compiles with
  pdflatex, xelatex or lualatex using only packages in every standard TeX
  set.
- **Slides are not tied to one program.** Charts go onto slides as pictures.
  The deck uses nothing that only PowerPoint understands, so it opens the
  same in Keynote, Google Slides and LibreOffice, and each chart is also
  available as a slide-sized picture for any other tool. Charts are edited
  in Tally and exported again.
- **Charts never compute statistics.** If a chart needs a figure the engine
  does not produce, the figure is added to the engine and goes through the
  R reference tests first.
- **One SVG, many exports.** Every export starts from the same SVG, so a
  chart looks the same in the app, the PDF and the slide.
- **The project file carries the report.** A `.tally` file holds the
  results, the chart edits, the report layout and the theme, so it reopens
  as the finished report.

## Out of scope on purpose

- No AI writing. Titles, descriptions and sentences come from templates.
- No live dashboards, no presenter mode and no shared editing.

## Risks

| Risk | How it is handled |
| --- | --- |
| Studio work delays v1.0 | Only the groundwork happens before v1.0, and it is limited to choices v1.0 has to make anyway |
| Typst adds installer size and a second layout engine | A one-week trial at the start of the Reports phase measures both. The fallback is printing the web page report, with no PDF/UA claim |
| python-pptx has had no release since August 2024 | Pin it and cover it with Tally's own tests. The fallback is PptxGenJS (MIT) in the interface |
| Accessible charts are hard to prove | A checklist for each chart kind, axe-core and veraPDF in CI, a screen reader script, and the studio included in the independent accessibility test |
| A person's chart edits are lost when an analysis is run again | Edits are stored as changes keyed to the chart description, and a change that no longer applies is shown, not dropped |
| Charts render differently in Linux's web view | SVG only, with picture comparisons in CI on all three systems |
