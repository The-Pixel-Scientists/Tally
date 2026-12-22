<img src="src-tauri/icons/icon.png" width="96" height="96" alt="">

# Tally

Open source desktop statistics for Windows, macOS and Linux, made by The
Pixel Scientists.

Tally is for people who use SPSS, jamovi or JASP today. You open a data
file, say what you want to find out, pick the variables, and get tables,
charts and a plain sentence. It installs from one file, works offline, and
your data never leaves your computer.

## Status

Tally is in development. There is nothing to install yet. The
[plan](docs/PLAN.md) says what it will be and the [roadmap](docs/ROADMAP.md)
says when, with a public beta planned for 12 February 2027 and v1.0 for
19 March 2027.
[Getting started](docs/GETTING-STARTED.md) walks through the app as it
stands. [The guide to the analyses](docs/guide/README.md) covers each of the
63, family by family.

## What it will do

- **Open your data.** CSV, Excel, SPSS, Stata, SAS and Parquet files, with
  variable labels, value labels and missing-value codes kept.
- **Check it.** A data check flags the faults that most often spoil an
  analysis, and fixes many of them in one click.
- **Help you choose.** Say what you want to find out and Tally suggests the
  analysis.
- **Run it.** 63 analyses in 12 families, from frequencies and crosstabs to
  regression, mixed models, survival and factor analysis. Survey weights,
  strata and clusters are followed throughout.
- **Trust it.** Every analysis is checked against R before each release.
- **Repeat it.** Every result comes with a Python script that produces the
  same figures again.
- **Report it.** Tables and charts ready for publication, exported to Word,
  Excel, PDF or a web page.

Tally has no AI built in, no accounts and no telemetry. The only network
call it makes is a check for updates, which you can switch off. If you want
an assistant, an optional MCP server is planned
([#128](https://github.com/The-Pixel-Scientists/Tally/issues/128)) so you can
bring your own: it is off until you switch it on, and it shares results and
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

The software is licensed under the
[GNU Affero General Public License v3.0 or later](LICENSE). Documentation in
`docs/` is licensed under [CC BY 4.0](LICENSE-docs). [NOTICE](NOTICE) lists
anything adopted from another project.

Using Tally, and owning the results you produce with it, carries no
obligation. The licence's conditions apply only to people who distribute a
changed version.
