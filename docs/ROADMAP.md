# Roadmap

Where Tally is today and where it is going next. The detail lives in GitHub:
every planned piece of work is an
[issue](https://github.com/The-Pixel-Scientists/Tally/issues), grouped into a
[milestone](https://github.com/The-Pixel-Scientists/Tally/milestones) for
each phase. This page is the summary. These are plans, and dates can move.
When one does, the milestone changes first and this page follows.

Last updated 20 December 2026.

## In one minute

- **Done:** the [plan](PLAN.md).
- **Now:** setting up the repository.
- **Next:** Foundations, from 11 January 2027.
- **v1.0:** 11 June 2027.
- **After v1.0:** the [report and chart studio](STUDIO.md), as v1.1 to
  v1.3, by 15 October 2027.

## Phases

Each phase ends at a gate. The next phase does not start until the gate is
passed.

| Phase | Dates | What it delivers | Release | Gate |
| --- | --- | --- | --- | --- |
| Foundations | 11 January to 5 February 2027 | The engine as a package of its own with local storage, the Tauri shell, the runtime locked with uv, and signed installers that open a file and show it in a grid | v0.0, internal | Installs clean on all three systems |
| Interface | 8 February to 19 March 2027 | The Data, Analyse and Report workspaces in the Fairfold style: variables, data changes, data check, test chooser, dialogs drawn from the engine, results and charts | v0.5, beta | All 55 analyses run and match R |
| Desktop depth | 22 March to 30 April 2027 | Project files, files larger than memory, more formats, chart and PDF export, several windows, native menus, the updater, scripts that run with `uv run` | v0.9 | Large files stay responsive |
| Polish and release | 3 May to 11 June 2027 | Independent accessibility and security testing, performance, user guides and sample data, store listings | v1.0 | Accessibility and security audits pass |

## After v1.0: the report and chart studio

The [studio](STUDIO.md) turns the Report workspace into a chart and report
builder. It ships in three releases of six weeks each, and each phase ends
at a gate as the ones above do.

| Phase | Dates | What it delivers | Release | Gate |
| --- | --- | --- | --- | --- |
| Charts | 14 June to 23 July 2027 | A chart built for every analysis, the chart editor, and chart export to SVG and PNG from the chart package | v1.1 | Every analysis has its chart and the accessibility checks pass |
| Reports | 26 July to 3 September 2027 | The report builder, figures in the text that follow their result, and export to a web page, tagged PDF and Word | v1.2 | Web page and PDF exports pass the accessibility checks |
| Slides and themes | 6 September to 15 October 2027 | Slides with charts as pictures, theme files and report templates | v1.3 | Decks open clean in PowerPoint, Keynote and LibreOffice |

Only the groundwork happens before v1.0, inside the Interface and Desktop
depth phases: a second version of the chart description, the chart code
split into a package of its own, and a text description for every chart. It
settles where the chart code lives so that v1.0's own chart and PDF export
work is not redone.

A LaTeX source export follows after v1.3 and is not yet dated.

## Later

Raking and post-stratification, confirmatory factor analysis, Bayesian
versions of the common tests, translations, a plugin system and a link to
the Fairfold warehouse snapshot. These are parked until v1.0 ships.
