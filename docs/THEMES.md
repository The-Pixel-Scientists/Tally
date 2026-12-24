# Report themes

A theme sets the colours, type and logo of the downloads from the Report:
the Word document, the PDF, slides, the web page and every chart's picture.
Fairfold is the theme Tally ships with. An organisation's brand is
added as a theme file, without code: in the Report, choose **Layout**, **Theme** and then
**Add a theme file**.

Themes are kept on the computer they were added on, and the Theme menu
chooses between them. The choice belongs to the report that is open, and a
new report starts in the last one chosen. A saved project carries its
report's theme, so it opens in the same look on another computer, with no
theme file to send. If you already have a different theme of the same name,
the project's is listed beside it as, for example, "Harbour (2)". A theme
changes only downloads; the app itself keeps Fairfold's look.

## The file

A theme is a JSON file. [`themes/example.json`](themes/example.json) is a
complete one to copy.

| Key | What it holds |
| --- | --- |
| `tally_theme` | Always `1`. |
| `name` | The theme's name, as the Theme menu shows it. Not "Fairfold". |
| `light`, `dark` | The colours for each scheme, every one written as `#rrggbb`. |
| `type` | Optional. `body` and `headings`: the names of fonts, such as `"Source Sans 3"`. |
| `logo` | Optional. `light`: the logo as SVG text; `dark`: optional, the logo for dark pages; `alt`: its alternative text, such as the organisation's name. |

Each of `light` and `dark` holds:

| Key | Used for |
| --- | --- |
| `ink` | Words. |
| `muted` | Quieter words: notes, sources and axis labels. |
| `grid` | Grid lines and table rules. |
| `paper` | The page and the background of every chart. |
| `accent` | Headings and links. |
| `mark` | A chart with a single series. |
| `series` | Exactly eight colours, used in order for charts with several series. They are never cycled; a ninth series folds into "Other". |
| `diverge` | Three colours for agreement scales: the low end, the middle and the high end. |

## The checks

Tally checks a theme when it is added, in both schemes, and refuses one that
fails, saying why. The engine makes the same checks before it writes a file.

- `ink`, `muted` and `accent` need a contrast of at least 4.5 to 1 with
  `paper` (WCAG 2.2, 1.4.3).
- `mark`, every `series` colour and the two ends of `diverge` need at least
  3 to 1 with `paper` (WCAG 2.2, 1.4.11).
- Neighbouring `series` colours that look alike are a caution, not a
  refusal: the theme is kept and Tally says which pair.
- The logo must be a plain SVG picture under 200 kB: no scripts, no event
  attributes and nothing loaded from elsewhere. Pictures inside it must be
  embedded as `data:image/...`.
- Fonts are named, not carried in the file. In Word, slides and the web page
  a reader without the font sees their system's own. A PDF holds its fonts,
  so they are taken from the computer that makes it; if one is not there, or
  does not allow itself to be put in a document, Atkinson Hyperlegible is
  used and Tally says so.

## Where each part goes

| Download | Colours | Type | Logo |
| --- | --- | --- | --- |
| Web page | Words and charts, light and dark | Yes | Top of the page, light and dark |
| Word | Headings and charts, light scheme | Yes | Page header |
| PDF | Words, paper and charts, light scheme | Yes, embedded | Top of the first page |
| Slides | Words, paper, tables and charts, light scheme | Yes | Foot of the first slide |
| Slide pictures | Charts, light scheme | No | No |
| LaTeX source | Charts, light scheme | No | No |
| Excel | No | No | No |

The slides hold the theme as the deck's own, so a slide or chart added later
in PowerPoint takes its colours and fonts.
