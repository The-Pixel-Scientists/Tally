# engine

Tally's statistics engine: the Python program that reads a person's data files and works out every
analysis. The interface asks it for things; the desktop shell starts it, stops it and restarts it.
It never reaches the internet.

It came from Stats Studio, the statistics service Lloyd's Register Foundation built for its own staff,
and is used here with the Foundation's agreement (see `../NOTICE`). The analyses, their checks against
R and the script written with each result are Stats Studio's; what belonged to running a shared web
service has been taken out.

## What it does

- **Opens a data file** (CSV, Excel, SPSS, Stata, SAS, Parquet) and keeps it as Parquet with a note of
  what each variable is: its label, measure, value labels and missing codes.
- **Changes it** through the Data menu (Compute, Recode, Select cases, Weight cases, Split, Aggregate,
  Merge and the rest), each change undoable.
- **Checks it** for the faults that most often spoil an analysis (unmarked "don't know" codes, repeated
  cases, numbers stored as text), with fixed rules rather than a model's judgement.
- **Runs 55 analyses**, from frequencies to mixed models, survival and time series, each checked against
  the figures R gives for the same data. A survey weight, with its strata and clusters, is followed by
  every analysis that can use one.
- **Writes the Python that repeats each result.** The script holds what the analysis was given and how
  the file was being read, never the data, and runs the engine's own code, so its figures are the
  screen's to the last digit.
- **Exports** results as Word, Excel, a web page or Python.

## What is here

- `tally_engine/`: the engine. Its `README.md` says which file does what, and
  `tally_engine/procedures/README.md` how to add an analysis.
- `tests/`: the engine's tests, the made-up data they run on, and the figures from R every analysis is
  checked against. Its `README.md` has the detail.
- `pyproject.toml`: what the engine runs on, each library pinned to one version.

## Running the checks

With [uv](https://docs.astral.sh/uv/) installed, from this folder:

```
uv sync --all-groups
uv run python -m pytest
```

That runs every analysis against R's figures, then opening files, the Data menu, the data check, the
scripts and the exports. It takes about a minute and needs no R: R's figures are committed in
`tests/reference/`, and R is only needed to work them out again (`tests/reference/README.md`).

## Moving versions

Every library is pinned. A small change in SciPy or statsmodels can move a figure in the fourth decimal
place, and the R checks will say so. Move versions together, run the checks, and look into any figure
that moves before loosening nothing.

## Watch out for

- People open their own data, which may be about people. No value from a file, no variable name and no
  file name goes into a log: the engine logs the kind of error and where it was raised, never the
  error's own words (tests hold this).
- Only libraries with a permissive licence (BSD, MIT, Apache 2.0). Where a GPL library would have
  helped, the method is written out in `tally_engine/procedures/`.
- No AI service: the plain sentences are written by templates in each analysis.
- Every file in `tests/data/` is random numbers from a fixed seed. Real data never comes into the
  repository.
