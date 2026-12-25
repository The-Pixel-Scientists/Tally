# Roadmap

Where Tally is today and where it is going next. The detail lives in GitHub:
every planned piece of work is an
[issue](https://github.com/The-Pixel-Scientists/Tally/issues), grouped into a
[milestone](https://github.com/The-Pixel-Scientists/Tally/milestones) for
each phase. This page is the summary. These are plans, and dates can move.
When one does, the milestone changes first and this page follows.

Last updated 24 December 2026.

## In one minute

- **Done:** nearly all of the software, well ahead of the dates below: the
  Interface and Desktop depth phases, the [studio](STUDIO.md) planned for
  v1.1 to v1.3, and everything once listed as "later". The
  latest test version is v0.1.1, from 21 December 2026.
- **Now:** testing by hand on Windows, macOS and Linux, and fixing what
  that finds.
- **Left before v1.0:** what a program cannot do for itself. See
  [What is left](#what-is-left).
- **Public beta:** 12 February 2027, with v0.9.
- **v1.0:** 19 March 2027.
- **After v1.0:** the studio's releases, v1.1 to v1.3, by 2 July 2027. The
  work is built and ships in the test versions now; the dates are for
  finishing it on what people say of the beta.

## What is left

| What | Issue | Waits on |
| --- | --- | --- |
| Free signing for the Windows installers | [#10](https://github.com/The-Pixel-Scientists/Tally/issues/10) | People using the beta ([why](../packaging/README.md#signing)) |
| Updates, tried from end to end | [#27](https://github.com/The-Pixel-Scientists/Tally/issues/27) | The next two releases |
| Independent accessibility test | [#29](https://github.com/The-Pixel-Scientists/Tally/issues/29) | A tester, during the beta |
| Independent security test | [#30](https://github.com/The-Pixel-Scientists/Tally/issues/30) | A tester, during the beta |
| Speed and memory on modest laptops | [#108](https://github.com/The-Pixel-Scientists/Tally/issues/108) | Real low-spec machines |
| Linux with real graphics hardware | [#12](https://github.com/The-Pixel-Scientists/Tally/issues/12) | A real Linux machine with an NVIDIA card |
| Plugins in the desktop app on Windows and macOS | [#304](https://github.com/The-Pixel-Scientists/Tally/issues/304) | The next release |
| Decks opened in PowerPoint, Keynote and Google Slides | [#104](https://github.com/The-Pixel-Scientists/Tally/issues/104) | Someone with each program |
| Store listings | [#33](https://github.com/The-Pixel-Scientists/Tally/issues/33) | v1.0 |

### Before the beta

The beta is due on 12 February 2027. These come first; the rest of the table
can wait for v1.0.

Only the maintainer can do these:

1. **Make two test releases**, so that an update can be tried from one to the
   other (#27).
2. **An hour on a real Windows computer**, with files saved by SPSS, jamovi and
   Word, which the tests here can only imitate.

Three things are settled. The engine is under the Apache License 2.0 and the app
stays AGPL (#2). The app is called Fairfold Tally wherever strangers meet
it, and Tally for short (#3). It goes out without paid certificates, so Windows
and macOS warn people the first time, and [Installing Fairfold Tally](INSTALL.md)
says what to press.

The project can do these once the first of those releases is out: try a plugin on
Windows and macOS (#304), and try the update itself (#27).

## Phases

Each phase ends at a gate. Work on the phases runs side by side, but no
release ships until its gate is passed. Foundations closes after Interface
because what is left in it is testing on real Linux graphics hardware.

| Phase | Dates | What it delivers | Release | Gate |
| --- | --- | --- | --- | --- |
| Foundations | 20 December 2026 to 22 January 2027 | The engine as a package of its own with local storage, the Tauri shell, the runtime locked with uv, and installers that open a file and show it in a grid | v0.0, internal | Installs clean on all three systems |
| Interface | 20 December 2026 to 8 January 2027 | The Data, Analyse and Report workspaces in the Fairfold style: variables, data changes, data check, test chooser, dialogs drawn from the engine, results and charts | v0.5, internal | The analyses run and match R, apart from a few that have no R figures to compare with (55 analyses when this was set, 77 now) |
| Desktop depth | 20 December 2026 to 12 February 2027 | Project files, files larger than memory, more formats, chart and PDF export, several windows, native menus, the updater, scripts that run with `uv run` | v0.9, public beta | Large files stay responsive |
| Polish and release | 15 February to 19 March 2027 | Independent accessibility and security testing, performance, user guides and sample data, store listings | v1.0 | Accessibility and security audits pass |

## What the dates allow for

The code has moved faster than first planned, so most of each date is now
time that does not shrink with it: the public beta (five weeks before v1.0),
booking and fixing after the independent accessibility and security tests
(run during the beta), store
review queues, and checking exports in PowerPoint, Keynote, LibreOffice and
Word.

## After v1.0: the report and chart studio

The [studio](STUDIO.md) turns the Report workspace into a chart and report
builder. It ships in three releases of five weeks each, and each phase ends
at a gate as the ones above do.

| Phase | Dates | What it delivers | Release | Gate |
| --- | --- | --- | --- | --- |
| Charts | 22 March to 23 April 2027 | A chart built for every analysis, the chart editor, and chart export to SVG and PNG from the chart package | v1.1 | Every analysis has its chart and the accessibility checks pass |
| Reports | 26 April to 28 May 2027 | The report builder, figures in the text that follow their result, and export to a web page, tagged PDF and Word | v1.2 | Web page and PDF exports pass the accessibility checks |
| Slides and themes | 31 May to 2 July 2027 | Slides with charts as pictures, theme files and report templates | v1.3 | Decks open clean in PowerPoint, Keynote and LibreOffice |

The plan was for only the groundwork to come before v1.0. All three were
built in December 2026 instead: a chart for each of the 75 analyses, which a
test now holds every new one to; the editor; the report builder; and exports
to a web page, tagged PDF, Word, slides and LaTeX, with
[themes](THEMES.md) and templates. What is left of the gates is opening the
decks in each program (#104).

## Added since the first plan

Work with surveys needs more than a list of tests. These were built on 23 and
24 December 2026, after v0.1.1, and will be in the next test version:

- **Bringing data in:** jamovi and R files, SQLite databases, a workbook's sheets by name,
  [SPSS syntax](guide/from-spss.md), awkward
  CSVs and sheets read as they were meant, and a
  [new wave](GETTING-STARTED.md#adding-another-file-such-as-a-new-wave) lined up
  by its labels.
- **Before the analysis:**
  [answers in people's own words](GETTING-STARTED.md#sorting-answers-given-in-peoples-own-words)
  sorted into categories by hand, and a data check that knows the weights,
  strata and clusters of large published surveys.
- **New analyses:** Summary table, Question grid, Net score, Change between waves, two
  equivalence tests, latent class analysis and path models (structural equation
  models). Crosstabs, Tables and Multiple response can show
  letters for which groups are higher, and Tables sets several questions side
  by side across the top.
- **From answers to findings:** one score from several questions, a check for
  careless answers, key drivers of an outcome, and
  [small numbers hidden](guide/describe.md#method-notes) in a table that
  others will see.
- **With a keyboard or a screen reader:** every analysis, dialog and result
  worked with no pointer, and tested that way on every change.
- **When something goes wrong:** a full disk, a damaged or moved project, one
  that somebody else has saved, or the engine stopping, each
  [said in plain words with the work kept](GETTING-STARTED.md#when-something-goes-wrong).
- **Going out:** one report file for each group, a
  [codebook](guide/reports.md#a-codebook), and
  [the data itself](guide/reports.md#the-data-itself) as SPSS, Excel, CSV or
  Parquet.

## Later

Raking and post-stratification, confirmatory factor analysis, Bayesian
versions of the common tests, a plugin system and a link to the Fairfold
warehouse snapshot. All of these were built on 22 December 2026 ([plugins](PLUGINS.md), [snapshots](guide/fairfold-snapshot.md)).
