# Plan

What Tally is, what v1.0 holds and how it is built. The
[roadmap](ROADMAP.md) says when.

Last updated 23 December 2026.

## What Tally is

A desktop statistics app for Windows, macOS and Linux that installs from one
file and works offline. It is for people who use SPSS, jamovi or JASP today:
point and click, results that lead with a plain sentence, tables ready for
publication, and no code unless they want it.

## Where it starts

Tally starts from Stats Studio, a statistics tool built for the Global
Safety Evidence Centre's staff site. Its engine is reused, not rewritten.

| Part of Stats Studio | In Tally |
| --- | --- |
| Engine (FastAPI, pandas, SciPy, statsmodels, scikit-learn) | Kept, as a package of its own |
| 55 analyses in 11 families, each declared with the boxes and options its dialog needs | Kept; the interface draws dialogs from the same declarations |
| Reference tests that compare the analyses with R | Kept as the release gate |
| Survey weights, strata and clusters, with design-based standard errors | Kept |
| Data changes (compute, recode, select, merge, aggregate, restructure and more), each undoable | Kept |
| Data check with one-click fixes | Kept |
| Test chooser | Kept |
| A Python script with each result that repeats it | Kept; uv runs it |
| File store in a cloud bucket | Replaced by project files on the person's own disk |
| World Risk Poll waves from a warehouse | Left out; the licensed data cannot ship |
| Web page in the Foundation's look | Rebuilt in the Fairfold style |
| Sign-in and staff gate | Removed; the app has one user and no accounts |

## What v1.0 adds

- Installers for Windows, macOS and Linux, with signed updates.
- A new interface in the Fairfold style, with Data, Analyse and Report
  workspaces.
- Project files (`.tally`) that carry data, results and scripts together.
- Files larger than memory.
- Drag a file onto the window, paste from the clipboard, ODS and JSON.
- Chart export to SVG, PNG and PDF, and report export to PDF.
- Several windows, native menus and file dialogs.
- Interface text that [can be translated](TRANSLATING.md).

## After v1.0

This list was built early, in December 2026, and is in the test versions:

- The [report and chart studio](STUDIO.md): a chart built for each test, a
  chart editor, and a report builder that exports to a web page, PDF, Word
  and slides. It was planned as v1.1, v1.2 and v1.3.
- Raking and post-stratification, confirmatory factor analysis, Bayesian
  versions of the common tests, a [plugin system](PLUGINS.md) for analyses
  written by others, and a link to the
  [Fairfold warehouse snapshot](guide/fairfold-snapshot.md).

## Out of scope on purpose

- No AI built in. Plain sentences come from templates. People can bring
  their own assistant through an optional MCP server (#128), off by default,
  which shares results and summaries, never raw rows.
- No telemetry and no accounts. The only network call is the update check,
  which can be switched off.

## Rules that carry over

- An analysis is checked against R before release. Where it is not, its tests
  check that it behaves as it should, and the guide says so.
- The engine uses only permissively licensed libraries.
- No value from a data file, no variable name and no file name goes into a
  log.
- No real data about people in the repository. Test data is random numbers
  from a fixed seed.
- UK English, plain words, no em dashes.
- The interface follows [our interface principles](INTERFACE-PRINCIPLES.md),
  shared by every Pixel Scientists product and each backed by research.
