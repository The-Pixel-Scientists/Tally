# engine/tally_engine

The engine itself: a FastAPI app that keeps a person's data files and runs the analyses. `../README.md`
is the map of the engine as a whole; this note says which file does what.

## What is here

| File | What it does |
|---|---|
| `__main__.py` | How the desktop shell starts the engine (`python -m tally_engine`): the port, token and folders it is handed, and stopping when the shell goes. |
| `app.py` | Every address the engine answers, listed in its opening comment; the guard that lets only the interface in. Also catches an unplanned error and logs it without its words. |
| `storage.py` | Where files are kept: a folder on the person's own disk. The layout, and where the folder is on each system, are set out at the top. |
| `datasets.py` | A data file as Tally keeps it (Parquet for the data, `meta.json` for what each variable is), reading an upload (CSV, Excel, SPSS, Stata, SAS, Parquet), a person's list of files, Undo, and downloads. |
| `transforms.py` | Everything under the Data menu: Compute, Recode, Select cases, Weight, Base for percentages, Split, Sort, Aggregate, Merge and the rest. The data check's remedies are here too, as ordinary changes. |
| `quality.py` | The data check: what in a file is worth a look before it is analysed (codes for "no answer" left unmarked, repeated or empty cases, numbers stored as text and so on). Fixed rules, listed at the top of the file; no model decides anything. |
| `expressions.py` | The small formula language of Compute and Select cases. It reads arithmetic and a fixed list of functions and nothing else: no Python is ever run from what a person types. |
| `procedures/` | The analyses, one file for each family. |
| `models.py`, `multilevel.py`, `survey.py` | What the analyses share. `multilevel.py`: mixed models of yes-or-no answers and counts. `survey.py`: estimates from weighted survey data, and the sampling design (strata and clusters) the weights carry. `models.py`: fitting models with readable names, with or without a weight, a cluster or fixed effects. |
| `chooser.py` | "What do you want to find out?": from a goal and the variables put forward to the analysis that fits, with the reason in plain words. |
| `bayes.py` | The sums behind the Bayesian tests: Bayes factors and posteriors by numerical integration, with nothing random in them. |
| `results.py` | What an analysis hands back (tables, charts, sentences, notices) and how a number is rounded for each kind of column. |
| `project.py` | Project files (`.tally`): saving a file with its description and results to one zip, and opening one, someone else's included, without trusting anything in it. |
| `readers.py` | The formats read without a library: OpenDocument spreadsheets (odfpy is LGPL, so the standard library reads them), JSON and JSON Lines, and a table pasted from the clipboard. |
| `databases.py` | A table or a saved query out of an SQLite database, opened for reading alone, so neither it nor its folder is changed. |
| `rfiles.py` | Data frames R saved (.rds, .RData), read from R's own layout. Functions and environments beside them are stepped over, and nothing in the file is run. |
| `snapshot.py` | Fairfold's warehouse snapshot (`.sql`): checked line by line against the layout Fairfold writes and read as text, never run as SQL. Lists its tables, and reads one with the names its ids point to beside it and its amounts in pounds. |
| `plugins.py`, `room/` | Plugins, the analyses other people write. The engine reads a plugin's file, hands over only the variables chosen for it and rebuilds its answer from parts Tally knows. It never runs a plugin's code: the interface's sealed room does, with `room/tally_plugin.py` beside it. [docs/PLUGINS.md](../../docs/PLUGINS.md) is for people writing one. |
| `memory.py` | How much memory the computer has, read with the standard library, and the limits that follow: the largest file, the warning before a file that may not fit, the most cases hierarchical clustering takes. |
| `export.py` | The results as a Word document, an Excel workbook or a web page. |
| `figures.py` | A Report's figures by name, for a document to take and keep up with: `figures.json` in every project, and a download. `docs/FIGURES.md` describes the file for other programs. |
| `replay.py` | The Python script written with every result, and what that script calls: it reads a copy of the data as the page was reading it and runs the same analysis again, so a person can repeat a result on their own machine and keep the script with their work. |

## Changing it

- Run the checks in `../README.md` after any change.
- A new address needs the route in `app.py`, a test in `../tests/test_engine.py`, and the matching
  call in the interface.
- A change to how a number is rounded (`format_value` in `results.py`) must be made in the
  interface's copy too, so the screen, Word and Excel agree.

- **A new rule for the data check** goes in `quality.py`: work out the finding, give it one of the
  three weights, and add a `fix` only where one change is safe for every file the rule can fire on (a
  remedy is an entry in `transforms.py`'s `OPS`, so it is saved and undone like any change). Then raise
  `RULES` in `quality.py`, so that answers kept under the old rules are worked out again, add the fault
  to `tests/test_quality.py` (and, as important, a case that only looks like it).

## Weights and the sampling design

A file's weight is kept as `meta["weight"]` (the variable) and `meta["design"]` (its kind, strata and
clusters; empty for a plain survey weight). `transforms.py` (`weight_cases`) sets both.

- **A survey weight** says how many people a case stands for. Estimates are weighted and standard
  errors come by linearisation, as R's `survey` package works them out. On its own it means cases
  drawn one by one. With strata or clusters named, the standard errors are built from cluster totals
  within strata.
- **A frequency weight** says how many identical cases a row stands for. The file is read with each
  row written out that many times (`Ctx._repeated`), so every analysis, weighted form or not, gives
  what the written-out file would. It must hold whole numbers.
- **Cases left out are still part of the sample.** A filter, a split and missing values leave cases
  out of an analysis, but their clusters were still drawn. So clusters are counted for each stratum
  over the whole sample and the cases in hand are a part of it (a "domain"), as R's `subset()` of a
  design does. `Ctx.sample` holds the whole sample's counts.
- **A stratum with one cluster** has nothing to compare it with. Its cluster is measured from nought
  (R: `options(survey.lonely.psu = "adjust")`) and the result says so in a notice.
- **Degrees of freedom** are the clusters less the strata among the cases in hand; a model's tests
  use that less its predictors' columns.
- **How an analysis gets them.** It asks `ctx.w(frame)` for the weights of a frame's cases. The answer
  is an array that also carries the design (`survey.Weights`), and every estimate in `survey.py` and
  every fit in `models.py` follows the design its weights carry. Picking cases out of the weights
  keeps the design; arithmetic on them gives a plain array.
- **A regression's own cluster and fixed effects** (`MODEL_EXTRAS` in `procedures/predict.py`).
  Without a weight, a cluster gives clustered standard errors of the CR1 kind (Stata's
  `vce(cluster)`). With a survey weight, the model's cluster takes the place of the file's clusters
  in the design.
- **Fixed effects are swept out, not held as columns.** The linear model subtracts group means
  (`absorb` in `models.py`). The logistic model and the generalised linear models do the same at
  every step of their fit (`_fit_glm_absorbed`), which gives what a dummy for every group gives and
  takes no more room than the listed predictors: several pooled survey waves with a fixed effect for
  each country fit in seconds. Only the negative binomial model still holds a column for each group, and
  only it has a size limit (`MOST_CELLS` in `procedures/predict.py`).
- **A model clustered by the file's own strata.** An international survey often has its countries as
  strata, and a pooled model is clustered by country; a cluster to a stratum would leave nothing to
  measure the spread by. So when a model's own cluster is no finer than the file's strata, the strata
  stand aside for that model and its note says so (`Ctx.sample`). Every other analysis goes on
  following the strata.
- **Robust standard errors** for the linear model are HC3 (`fit_linear(robust=True)`; R:
  `sandwich::vcovHC(type = "HC3")`), the ones country-level survey models are often reported with.
  They are for a model with no weight, cluster or fixed effects; with any of those the standard
  errors already allow for an uneven spread, and the result says the option was not used.

## Missing values and the base of percentages

A variable's "don't know" and "refused" codes are marked as missing (`missing` and `missing_range`
on the variable). A blank is a different thing: nobody was asked, or nothing was entered. Four rules
follow, and many published survey figures depend on each.

- **Averages and models never meet a marked code.** `Ctx.frame` sets them aside, so a 98 is never
  averaged.
- **Percentages follow the file's base** (`base_of_file` in `datasets.py`, kept as `meta["base"]`,
  changed under Data, Base for percentages). `valid`, the usual one: marked codes are left out, as
  SPSS does. `asked`: marked codes count as answers and only blanks are left out, as many surveys
  publish their figures. Only the analyses that count categories follow the base:
  Frequencies, Crosstabs and Tables ask for their variables with
  `ctx.frame(names, codes=ctx.counted_codes(names))`. A new analysis that reports a share of
  categories does the same and adds `ctx.base_note(names)` to its table; nothing else passes `codes`.
  `tests/test_base.py` holds the base to the engine's own R-checked reading of a plain category.
- **A test on a missing value is missing** (`expressions.py`): `if(q = 1, 1, 0)` is missing where `q`
  is, not 0, so a question a person was not asked never becomes a "no". Select cases, which needs a
  yes or no for every case, counts missing as no.
- **Aggregate reads the file as an analysis does** (`aggregate` in `transforms.py`): marked codes set
  aside, only the filter's cases, and the weight used. Its weighted summaries are `survey.py`'s, so
  the file it makes agrees with Means run on the file it came from.

## A question by many groups, and small bases

An international survey's most-asked table is one question by its 140-odd countries, ranked, with a caution on the
countries that have few cases.

- **A crosstab holds up to 250 rows, 40 columns and 2,500 cells** (`MOST_ROWS`, `MOST_COLUMNS`,
  `MOST_TABLE_CELLS` in `procedures/describe.py`). A column variable with more than 40 groups is turned
  to run down the side, with a notice, and the row and column percentages asked for turn with it, so
  "within each country" stays within each country. The test is the same either way up. Tables takes
  250 rows a variable.
- **Rows can be ranked.** Crosstabs orders its rows by their share of the first column, and Means its
  groups by their mean, when asked to under Options. The default is the order of the codes.
- **The weighted chi-square does not write out a cases-by-cells matrix** (`survey.cells_cov`): a wave by
  141 countries by 5 answers would take over a gigabyte that way. It must go on giving what
  `survey.proportions_cov` gives, which `tests/test_by_country.py` checks with and without a design.
  The same function takes the design effects only where the table has cases, so that empty cells (a
  country where nobody refused) cannot make the figure depend on the order of the rows.
- **Each group shows its base on a weighted file**: its cases and its effective sample size ("Effective n", Kish,
  `survey.kish_n`), as two rows at the foot of a crosstab, two columns when the percentages are within
  rows, and a column in Means. Frequencies gives the effective sample size in a note.
- **A group with fewer than 30 cases is flagged** (`SMALL_BASE`, `small_base_notice`), weighted or not,
  and is not used as the example in a crosstab's sentence while two larger groups can be. An analysis
  that reports a figure for each group of a variable calls `small_base_notice` too.
- **Crosstabs compares the groups' percentages pair by pair** when asked to (`_compare_groups`): a
  two-proportion z-test on each answer, for up to six groups. On a weighted file each group counts
  for its effective sample size, which is the test many survey reports use. It makes no adjustment
  for the number of comparisons and says so. The Rao-Scott test of the whole table is the one that
  follows the strata and clusters.
- **A weight can say that its population figures are known** (#296): ticking "These figures are known
  for certain" when making it keeps what it was matched to with the weight (`matched` on the
  variable, `datasets.clean_matched`). `Ctx._known` checks that the cases still give those shares,
  and `survey.Known` then takes the part they explain out of every standard error, as R's
  `calibrate` does. Recode a category or drop cases and the shares no longer hold: the result says
  so, and its margins of error are the ordinary ones. So are those of a figure the weight itself
  settles (the share of a raked category), where R gives nought.
- **Power and sample size takes a design effect** (`procedures/plan.py`): the cases counted are the
  ones to collect, and the power is that of cases divided by the design effect. Left at 1, the
  figures are the R-checked ones.

## Watch out for

- An analysis that uses a survey weight must take it from `ctx.w(frame)`, never straight from the
  weight's column. While a file has strata, clusters or known population figures, an estimate asked for with plain weights
  stops with an error (`survey.expects_design`) instead of quietly giving the standard error of a
  simple random sample. `tests/test_design.py` runs every weighted analysis with a design on, and
  fails when a new one is not on its list.
- A result's script must carry the design and the base too: `reading_of` in `procedures/__init__.py`
  writes them, and `replay.py` reads them back. A new thing that changes how a file is read goes in
  both.
- On a weighted file the chooser (`chooser.py`) never recommends an analysis that cannot use the
  weight while another suggestion can: it moves below those and says why. Keep that when adding a
  rule; `tests/test_engine.py` checks every goal.

- The Data view reads a window of the file, not the file (`Files.read_window`): the data is stored in
  blocks of 20,000 cases (`ROW_GROUP` in `datasets.py`) and only the blocks a window falls in are
  opened. Keep it that way: a route that reads the whole file to show a screenful makes a large file
  slow to scroll.
- A result's script (`replay.py`) must give the page's figures, to the last digit, when it is run on
  the same machine: the tests run every analysis a second time through it and compare. Three things
  keep that true. It calls the engine's own functions and never a copy of them. It is told only what
  the analysis read (`Ctx.used` in `procedures/__init__.py` notes each variable, and `reading_of`
  writes down its labels, missing codes and kind), so a new way for an analysis to read the file must
  go through `Ctx` too. And an analysis may not hand back a figure that changes from run to run: give
  anything random a seed, and add up in one thread (k-means sums its own within-cluster figure for
  this reason).
- The script holds variable names, labels and the filter, never a case's values, and it reaches only
  the person who ran the result. Whatever a person has named is written as data (a Python literal),
  never as code; `tests/test_replay.py` tries names made to break out.
- The zip a script can be downloaded in (`replay.bundle`) holds a copy of the engine's code: the
  analyses and what they share, listed in `BUNDLED`, and never the web service or the exports. A new engine file that an analysis imports must be added to that list, or the zip
  stops running; `tests/test_replay.py` unpacks one away from the repository and runs it in a fresh
  Python. Its `requirements.txt` pins the installed versions of the libraries the analyses use (`NEEDS`).
- The data check names variables and quotes values, so its answer is kept beside the person's data
  (`check.json` in the file's folder) and goes only to that person's page. Never log a finding.
- The data check reads a large file a few variables at a time (`quality.Columns`; over `WHOLE` cells).
  Held whole, a half-million-case file of 300 variables took over four gigabytes. A rule that needs two variables at once must ask for them
  by name (`Columns.one`), not reach across the table. Repeated cases are then found by a number
  worked from each case's values batch by batch; a smaller file is compared exactly, as before.
- A rule that is wrong on a good file costs more than one that misses a fault: people stop reading the
  check. Each rule in `quality.py` says in a comment what it leaves alone and why (an age of 99, a
  household's number shared on purpose, a phone number, a person's weight in kilograms, an answer
  labelled "Other" under the number 97, Namibia's country code NA, a survey weight's long tail).
- Every route reads files through `files_for` and so through `Files`, which checks each file's id
  before it becomes part of a path. A route that reads the store any other way could be led outside
  the person's folder.
- With a token set, `Guard` in `app.py` refuses any request without it or addressed to another host,
  before a route runs. Never serve an unguarded app (`app_factory`, the tests) on an address another
  machine can reach, and never widen `ORIGINS` beyond the interface's own.
- `expressions.py` must never call `eval` or `exec`, or pass a person's text to pandas' own `eval` or
  `query`. A test feeds it attempts to break out.
- A file is held in memory while it is worked on, so the limits come from the computer's own memory
  (`memory.py`): the largest file is an eighth of it (300 MB to 4 GB), and a file whose estimate
  would not fit in the memory free now is answered with 409 and `too_big` before it is read. The
  interface asks the person and sends the request again with `"anyway": true`.
- An analysis that one variable stops, such as a total beside the answers it adds up, is refused with
  its name in `spare`. The interface offers to run it again without.
