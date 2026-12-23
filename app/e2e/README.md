# app/e2e

The end-to-end gate (#21): every analysis, run from the interface against the real engine.

- `cases.json`: one run of each of the 65 analyses, taken from the engine's own tests by
  `scripts/e2e-cases.py`. Each names the engine test that holds that run's figures to R.
- `analyses.spec.ts`: opens each case's made-up data, picks the analysis, adds each variable to its
  slot and sets each option as a person would, and runs it. It checks that the page asked the
  engine for exactly the run the engine test checks against R, and that every table the engine sent
  is on the page cell for cell, with every chart drawn.
- `report.spec.ts`: runs every analysis of the made-up survey into one report, downloads it as a web
  page and checks that page with axe-core, light and dark, wide and narrow (#99).
- `theme.spec.ts`: gives a report a theme, downloads it as slides, and opens its project where the theme was
  never added (#98, #335).

Run from `app/`: `pnpm e2e`. It starts the engine (needs `uv`) and Vite itself. Playwright needs its
Chromium: `pnpm exec playwright install chromium`, or point `PW_CHROMIUM` at one already installed.

After the engine's tests change, write the cases again with `python3 scripts/e2e-cases.py` and
commit them with the change.

The engine keeps its files in `e2e/.data/` between runs, and a file opened for one case is found
again by its name (such as "e2e study known") for the next. Delete the folder to start afresh.
