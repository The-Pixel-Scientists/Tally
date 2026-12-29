# engine/tests

The engine's own tests (pytest). Run them from `engine/`: `uv run python -m pytest`. They take about ten
minutes, four files at a time (`-n logical --dist loadfile`), and need no R.

## What is here

- `test_describe.py`, `test_compare.py`, `test_predict.py`, `test_other_families.py`: every analysis,
  run on the made-up data in `data/` and compared with the figures R gives for the same data
  (`reference/reference.json`). So the engine is checked against a second, widely trusted
  implementation and not against itself.
- `test_engine.py`: everything round the analyses. Reading each kind of file, the formula language and
  its refusals, uploads, Undo, a kept result
  run again on another file, the test chooser, the exports, and that a fault's log line carries
  nothing from the data.
- `test_local.py`: Tally on one computer. Files kept in the person's own folder, opened, changed,
  undone and deleted there and never deleted for age; a file opened straight from its path, the
  original untouched; the token, host and origin guard; and the engine started as the shell starts
  it, answering with the token and stopping when its standard input closes.
- `test_project.py`: project files. A round trip keeps the labels, missing codes, weight, filter and
  results and gives the same figures; Save goes back to the same place and says when there is more to
  save; and a damaged, newer, oversized or hostile project is refused plainly or tamed.
- `test_readers.py`: OpenDocument spreadsheets (hand-made and one LibreOffice saved), JSON in its usual
  shapes, a pasted table, and each refused plainly when it is not what it says.
- `test_snapshot.py`: Fairfold's warehouse snapshot, against the figures PostgreSQL gives for the same
  file: awards by programme, round and financial year, outcomes in pounds, and every version against
  the one in force. A file cut short, added to or not a snapshot at all is refused.
- `test_market_plugin.py`: the plugin in `examples/plugins/market-research`, against clogit in R's
  survival package and, for TURF, against every combination gone through one by one.
- `test_plugins.py`: plugins, with the example in `examples/plugins/` run in a Python of its own as the
  sealed room would. The rest is distrust: files that are not plugins, answers that hold what they
  should not, and proof that no step in the engine runs a plugin's code.
- `test_design.py`: the ways of handling weighted data, compared with R
  (`reference/design_reference.json`). Strata and clusters across every weighted analysis; cases left
  out by a filter, a split or a missing value; a stratum with one cluster; a frequency weight against
  the same file written out row by row; clustered standard errors and fixed effects; and the weighted
  multinomial and ordinal models. Also here: robust (HC3) standard errors; two groups' percentages
  compared on their effective sample sizes; a model clustered by the file's own strata, which sets
  the strata aside; and fixed effects swept out at every step of a fit against the same model with a
  dummy for every group, for each family and each kind of standard error. It also runs every
  analysis that uses a survey weight with a design on, and fails when a new one is missing from its
  list. `reference/make_design_reference.R` writes the figures and needs R's `survey`, `VGAM` and
  `ordinal` packages; a block added to it can be run on its own when those are not to hand, and its
  figures pasted into the JSON file in the file's own layout.
- `test_bayes.py`: the Bayesian tests, compared with R's BayesFactor package
  (`reference/bayes_reference.json`): every Bayes factor under three priors, and every credible interval
  against a simulated posterior. `reference/make_bayes_reference.R` writes the figures and needs R's
  `BayesFactor`.
- `test_weighting.py`: weights that match a population, against R's survey package
  (`reference/weighting_reference.json`, written by `reference/make_weighting_reference.R`): raking from
  equal and from design weights, post-stratification, a cap, and cases with no answer. Also what it
  refuses, and the weight going onto the file and off it with Undo.
- `test_confirm.py`: confirmatory factor analysis, against R's lavaan (`reference/cfa_reference.json`,
  written by `reference/make_cfa_reference.R`): estimates, standard errors, the tests, the measures of
  fit, modification indices and factor scores, by normal theory, robust and weighted, with cross-loadings
  and related errors. One case checks that the likelier of two answers is kept: lavaan's own start
  stops at the other, so its reference is started near the better one.
- `test_base.py`: what a percentage is out of when a variable has "don't know" and "refused" marked
  as missing. A file read on the "everyone asked" base must give the table, the intervals and
  the test the same data gives with those codes not marked at all, and must give every average and
  model exactly as the usual base does.
- `test_by_country.py`: one question by 141 countries, against figures worked out by hand. The table
  turned on its side and ranked, each country's cases and effective sample size, the flag on a
  country with fewer than 30 cases, the same test whichever way up the table is drawn, and the
  cells' covariance worked without a cases-by-cells matrix against the written-out one.
- `test_quality.py`: the data check. A made-up survey with one of each fault planted in it gets each
  finding; files that only look faulty (an age of 99, a household's number, a phone number, a person's
  weight) get none; each remedy puts its finding right and is undone like any change; the answer is
  kept until the file changes; nothing the check reads reaches a log; and a file read a few
  variables at a time gets the findings the same file gets held whole.
- `test_syntax.py`: SPSS syntax used on a file, against figures worked out by hand from IBM's reference
  and, case by case, against PSPP (`reference/syntax_reference.json`, written by
  `reference/make_syntax_reference.py`). Also what is left out, and that it says why.
- `test_changes.py`: Recode, bands, standard scores, ranks, counts and stacking, where a wrong answer
  would come without a word. Labels and missing codes go with their values, the filter and the weight
  are used as PSPP uses them, and the message says what a rule took in or passed over.
- `test_replay.py`: the Python script a result is downloaded as. It comes with every result; run on
  its own, in a fresh Python, against the Parquet download, it prints the page's figures; one script
  for several results runs each as the file was being read at the time; and no file name, label or
  filter a person types can become code in it. The zip of the script with its engine is unpacked
  away from the repository and run there.
- `conftest.py`: what the tests share: a store in a temporary folder, a way to put a table in it as a
  file, and a way to read figures out of a result. It also runs every analysis the tests run a second
  time, from the script's inputs and a copy of the data, and fails the test if any figure differs
  (`run_again`). So a new analysis is checked for this without a test of its own.
- `data/` and `reference/`: the made-up data and R's figures. Each has its own note.

## Watch out for

- Never loosen a tolerance to get a test through. Most figures agree with R to six significant
  figures. A few are allowed less, and the reason is written beside each: a model fitted by repeated
  steps that stops at a slightly different place, a numerical integration, a different textbook
  correction, or a figure R gives already rounded.
- A test that needs data uses the files in `data/`. Do not add a real data file, however small.
