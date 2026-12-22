# Roadmap

Where Tally is today and where it is going next. The detail lives in GitHub:
every planned piece of work is an
[issue](https://github.com/The-Pixel-Scientists/Tally/issues), grouped into a
[milestone](https://github.com/The-Pixel-Scientists/Tally/milestones) for
each phase. This page is the summary. These are plans, and dates can move.
When one does, the milestone changes first and this page follows.

Last updated 20 December 2026.

## In one minute

- **Done:** the [plan](PLAN.md), the repository, the engine as a package of
  its own, the Tauri shell and most of the Interface phase.
- **Now:** finishing Interface (8 January 2027) and Foundations (22 January),
  and building Desktop depth.
- **Public beta:** 12 February 2027, with v0.9.
- **v1.0:** 19 March 2027.
- **After v1.0:** the [report and chart studio](STUDIO.md), as v1.1 to
  v1.3, by 2 July 2027.

## Phases

Each phase ends at a gate. Work on the phases runs side by side, but no
release ships until its gate is passed. Foundations closes after Interface
because what is left in it is paperwork and hardware: signing certificates,
the trademark check and testing on real Linux graphics hardware.

| Phase | Dates | What it delivers | Release | Gate |
| --- | --- | --- | --- | --- |
| Foundations | 20 December 2026 to 22 January 2027 | The engine as a package of its own with local storage, the Tauri shell, the runtime locked with uv, and signed installers that open a file and show it in a grid | v0.0, internal | Installs clean on all three systems |
| Interface | 20 December 2026 to 8 January 2027 | The Data, Analyse and Report workspaces in the Fairfold style: variables, data changes, data check, test chooser, dialogs drawn from the engine, results and charts | v0.5, internal | All 55 analyses run and match R |
| Desktop depth | 20 December 2026 to 12 February 2027 | Project files, files larger than memory, more formats, chart and PDF export, several windows, native menus, the updater, scripts that run with `uv run` | v0.9, public beta | Large files stay responsive |
| Polish and release | 15 February to 19 March 2027 | Independent accessibility and security testing, performance, user guides and sample data, store listings | v1.0 | Accessibility and security audits pass |

## What the dates allow for

The code has moved faster than first planned, so most of each date is now
time that does not shrink with it: the public beta (five weeks before v1.0),
booking and fixing after the independent accessibility and security tests
(run during the beta), identity checks for the signing certificates, store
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

Only the groundwork happens before v1.0, inside the Interface and Desktop
depth phases: a second version of the chart description, the chart code
split into a package of its own, and a text description for every chart. It
settles where the chart code lives so that v1.0's own chart and PDF export
work is not redone.

A LaTeX source export (#106) is built ahead of v1.3: the engine writes a zip of report.tex and its figures.

## Later

Raking and post-stratification, confirmatory factor analysis, Bayesian
versions of the common tests, translations, a plugin system and a link to
the Fairfold warehouse snapshot. Work on these began on 22 December 2026;
raking and post-stratification, and the last two, are built
([plugins](PLUGINS.md), [snapshots](guide/fairfold-snapshot.md)).
