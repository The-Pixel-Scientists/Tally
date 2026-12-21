# Report themes

A theme sets the colours, type and logo of every download from the
Report: the Word document, the web page, slide pictures and the charts in a
PDF. Fairfold is the theme Tally ships with. An organisation's brand is
added as a theme file, without code: in the Report, choose **Theme** and then
**Add a theme file**.

Themes are kept on the computer they were added on, and the Theme menu
chooses between them. A theme changes only downloads; the app itself keeps
Fairfold's look.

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
- Fonts are named, not embedded. A reader without the font sees the
  system's own.

## Where each part goes

| Download | Colours | Type | Logo |
| --- | --- | --- | --- |
| Web page | Words and charts, light and dark | Yes | Top of the page, light and dark |
| Word | Headings and charts, light scheme | Yes | Page header |
| Slide pictures | Charts, light scheme | No | No |
| PDF | Charts, light scheme | Not yet | Not yet |
