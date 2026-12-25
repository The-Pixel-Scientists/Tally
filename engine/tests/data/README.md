# engine/tests/data

The made-up data the engine's tests run on. Every value is a random number from a fixed seed: no real
person, survey or grant is in any of these files.

- `study.csv`: 600 made-up survey respondents (region, gender, age, income, six agreement questions,
  three scores, a weight, a time to an event and so on). Most analyses are tested on it.
- `conjoint.csv` and `maxdiff.csv`: made-up choices, 100 people's between options with a brand, a size and a
  price, and 120 people's best and worst of nine things, written by `../reference/make_market_reference.R`.
- `clustered.csv`: 700 made-up pupils in 40 schools, with a yes-or-no answer and two counts, written by
  `../reference/make_clustered_reference.R`.
- `answers.rds` and `workspace.RData`: a data frame with every kind of column, and several objects saved
  together, written by `../reference/make_r_files.R`.
- `old.xls`: a workbook of two made-up sheets, one with merged cells and a total, saved by LibreOffice Calc as
  Excel 97 to 2003 does.
- `saved-by-0.1.0.tally`: a project of `study.csv` with a result from each of 44 analyses, saved with the first
  Tally there was (the `v0.1.0` tag), so a change that stops an old project from opening is found here.
- `clinic.db`: an SQLite database of two made-up tables and a saved query.
- `study50.ods`: the first 50 cases of `study.csv`, saved by LibreOffice Calc, so the OpenDocument
  reader is tested on the layout a real spreadsheet program writes.
- `binary.csv`, `gaps.csv`, `series.csv`, `studies.csv`: smaller sets for the analyses that need
  another shape: yes-or-no outcomes, values missing on purpose, a monthly series of twelve years, and
  fourteen studies for meta-analysis.
- `northfield-warehouse-snapshot.sql`: a Fairfold warehouse snapshot of a made-up funder, written by
  Fairfold's own snapshot code (model version 10) from made-up rows. Some names are awkward on
  purpose: tabs, new lines, quotes and SQL. Its line ends must stay as they are (`.gitattributes`).

## Changing it

Those with no script named beside them are written by `../reference/make_reference.R`, together with the figures the tests
compare against. Do not edit one by hand: the figures would no longer match. To change the data,
change the R script and run it (`../reference/README.md`), then run the tests.

## Watch out for

- Real data never comes in here, however small, and nothing licensed from a survey company.
