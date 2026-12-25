<img src="src-tauri/icons/icon.png" width="96" height="96" alt="">

# Fairfold Tally

Open source desktop statistics for Windows, macOS and Linux, made by The
Pixel Scientists.

Tally, for short, is for people who use SPSS, jamovi or JASP today. You open a data
file, say what you want to find out, pick the variables, and get tables,
charts and a plain sentence. It installs from one file, works offline, and
your data never leaves your computer.

## Status

Tally is in development. There is an early test version on the
[releases page](https://github.com/The-Pixel-Scientists/Tally/releases).
Windows and macOS warn before they open it, and
[Installing Fairfold Tally](docs/INSTALL.md) says what to press.
The [plan](docs/PLAN.md) says what Tally is and the
[roadmap](docs/ROADMAP.md) says when, with a public beta planned for
12 February 2027 and v1.0 for 19 March 2027.
[Getting started](docs/GETTING-STARTED.md) walks through the app as it
stands. [The guide to the analyses](docs/guide/README.md) covers each of the
77, family by family.

## What it does

- **Open your data.** CSV, Excel, ODS, SPSS, jamovi, Stata, SAS, R, JSON and
  Parquet files, with variable labels, value labels and missing-value codes kept.
- **Check it.** A data check flags the faults that most often spoil an
  analysis, and fixes many of them in one click. Careless answers finds people
  who gave the same answer all the way down, or raced through.
- **Bring surveys together.** Add a new wave with its answers matched by
  their labels, sort answers written in people's own words into categories,
  and use the SPSS syntax an archive sends with its data.
- **Make a scale.** Turn several questions into one score, with those worded
  the other way round turned round first.
- **Help you choose.** Say what you want to find out and Tally suggests the
  analysis.
- **Run it.** 77 analyses in 12 families, from frequencies and crosstabs to
  regression, mixed models, survival and factor analysis. Survey weights,
  strata and clusters are followed throughout.
- **Trust it.** The analyses are checked against R before each release. A few
  are not, such as decision trees and exponential smoothing: their tests check
  that they behave as they should. [The guide](docs/guide/README.md) says how
  each family is checked.
- **Repeat it.** Every result comes with a Python script that produces the
  same figures again.
- **Draw it.** Every analysis has a chart made for it, with a description
  for screen readers, and an editor to finish it.
- **Report it.** Tables, charts and your own notes, exported to Word, PDF,
  slides, a web page, Excel or LaTeX, in your organisation's
  [theme](docs/THEMES.md) if it has one, with a file for each country, region
  or wave if you want them.

Tally has no AI built in, no accounts and no telemetry. The only network
call it makes is a check for updates, which you can switch off. If you want
an assistant, you can connect your own through an optional MCP server: it is
off until you switch it on in Preferences, and it shares results and
summaries, never raw rows.

## How it is built

Three parts in one installer:

- **Engine.** Python, with pandas, SciPy, statsmodels and scikit-learn. It
  began as Stats Studio, a statistics tool built for the Global Safety
  Evidence Centre. [uv](https://docs.astral.sh/uv/) locks and builds its
  runtime.
- **Shell.** [Tauri 2](https://v2.tauri.app/), which starts and stops the
  engine and provides windows, menus, file dialogs and updates.
- **Interface.** React, Tailwind and Radix, in the
  [Fairfold](https://github.com/The-Pixel-Scientists/Fairfold) style: ink on
  paper, one accent colour, light and dark schemes, and WCAG 2.2 AA.

[Architecture](docs/ARCHITECTURE.md) has the detail.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Report security problems through
[SECURITY.md](SECURITY.md), never in a public issue.

## Licence

- **The app** is licensed under the
  [GNU Affero General Public License v3.0 or later](LICENSE).
- **The engine**, everything in `engine/`, is licensed under the
  [Apache License 2.0](engine/LICENSE), so that other programs can build on it.
- **Documentation** in `docs/` is licensed under [CC BY 4.0](LICENSE-docs).

[NOTICE](NOTICE) lists anything adopted from another project.

Using Tally, and owning the results you produce with it, carries no
obligation. The licences' conditions apply only to people who pass on the
software or a changed version of it.
