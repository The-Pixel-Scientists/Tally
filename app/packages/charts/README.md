# @tally/charts

Tally's charts: a chart description from Tally's engine in, an SVG out.

```ts
import { drawChart, themeFromCss } from '@tally/charts';

const { svg, legend } = drawChart(result.blocks[2].chart, {
  theme: themeFromCss(document.documentElement),
  width: 640,
});
```

- **Knows nothing about the app.** No React, no store, no engine client. A
  test fails if the source imports anything but its own files and
  Observable Plot.
- **Never computes statistics.** The engine decides what to draw and with
  which figures. A chart that needs a new figure gets it from the engine.
- **Themes are colours.** `ChartTheme` is eight series colours, ink, a muted
  tone, the grid, the surface and a diverging trio. In the app they come from
  Fairfold's tokens through `themeFromCss`; anything else can pass its own.
- **Draws into any document.** Pass `document` to draw outside the page, for
  an export or a test.

Kinds drawn: bar, box, hist, heat, line, scatter, segments (dendrograms) and
forest. The plan for the studio this grows into is in
[docs/STUDIO.md](../../../docs/STUDIO.md).

Licensed AGPL-3.0-or-later, as the rest of Tally.
