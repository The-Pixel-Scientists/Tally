# engine

Tally's statistics engine: the Python program that reads a person's data files and works out every
analysis. The interface asks it for things; the desktop shell starts it, stops it and restarts it.
It never reaches the internet.

It came from Stats Studio, an earlier statistics web service written by Aaron Ions Gardner (see `../NOTICE`). The
analyses, their checks against R and the script written with each result are Stats Studio's; what
belonged to running a shared web service has been taken out.

The engine is licensed under the [Apache License 2.0](LICENSE), so other programs can build on it.
The app around it is under the AGPL. Code may come from here into the app, and not from the app into
here without the agreement of everyone who wrote it.

## What it does

- **Opens a data file** (CSV, Excel, OpenDocument, SPSS, jamovi, Stata, SAS, R, Parquet, JSON) or a pasted table and keeps it as Parquet with a note of
  what each variable is: its label, measure, value labels and missing codes. What a typed table did not
  settle, such as which way round its dates are, is settled from the whole file and said.
- **Changes it** through the Data menu (Compute, Recode, Select cases, Weight cases, Split, Aggregate,
  Merge and the rest), each change kept as a step and undoable,
  up to the last twenty.
- **Checks it** for the faults that most often spoil an analysis (unmarked "don't know" codes, repeated
  cases, numbers stored as text), with fixed rules rather than a model's judgement.
- **Runs 76 analyses**, from frequencies to mixed models, survival and time series, each checked against
  the figures R gives for the same data. A survey weight, with its strata and clusters, is followed by
  every analysis that can use one.
- **Writes the Python that repeats each result.** The script holds what the analysis was given and how
  the file was being read, never the data, and runs the engine's own code, so its figures are the
  screen's to the last digit.
- **Exports** results as Word, Excel, a web page or Python.

## Running it

The desktop shell starts it as `python -m tally_engine`, with the port and a one-time token in the
environment; `tally_engine/__main__.py` lists the settings. With the token set, every request must
carry it and be addressed to `127.0.0.1` or `localhost` on that port.

The person's files are kept in a folder of their own: `TALLY_DATA_DIR` if the shell sets it, and
otherwise the system's usual place for application data (`%LOCALAPPDATA%\Tally\engine` on
Windows, `~/Library/Application Support/Tally/engine` on a Mac, `~/.local/share/Tally/engine` on
Linux). Nothing in it is deleted except by the person.

For development, an unguarded engine on this machine only:

```
uv run uvicorn tally_engine.app:app_factory --factory --port 8090
```

## What is here

- `tally_engine/`: the engine. Its `README.md` says which file does what, and
  `tally_engine/procedures/README.md` how to add an analysis.
- `tests/`: the engine's tests, the made-up data they run on, and the figures from R every analysis is
  checked against. Its `README.md` has the detail.
- `bench/`: how far the engine goes before a file is too big, measured, with what was found.
- `pyproject.toml`: what the engine runs on, each library pinned to one version.

## Running the checks

With [uv](https://docs.astral.sh/uv/) installed, from this folder:

```
uv sync --all-groups
uv run python -m pytest          # add -n logical --dist loadfile for a file on each processor, as CI does
```

That runs every analysis against R's figures, then opening files, the Data menu, the data check, the
scripts and the exports. Four at a time, it takes about ten minutes and needs no R: R's figures are committed in
`tests/reference/`, and R is only needed to work them out again (`tests/reference/README.md`).

## Moving versions

The libraries the engine imports are pinned to one version each in `pyproject.toml`, and `uv.lock`
locks everything beneath them, with hashes. The installers build the bundled runtime from the lock
(`uv export --frozen --no-dev`), so what the tests ran on is what ships. A small change in SciPy or
statsmodels can move a figure in the fourth decimal place, and the R checks will say so.

To move versions:

1. Change the pins in `pyproject.toml` together: NumPy, SciPy, pandas, statsmodels and scikit-learn
   lean on one another, so move them as a set.
2. `uv lock` to work the rest out again, then `uv sync --all-groups`.
3. `uv run python -m pytest`. Every analysis is compared with R's figures here, and CI runs the same
   on Windows, macOS and Linux.
4. If a figure moves, find out why before anything else: a corrected method is a reason to update
   the R figures (`tests/reference/README.md`); a wobble is a reason not to move. Never loosen a
   tolerance to get a test through.
5. Run `python3 scripts/check_licences.py` from the repository's root: a new version can bring a new
   licence, and the engine takes only permissive ones.
6. Say in the pull request which versions moved and whether any figure did.

To check the lock is in step with `pyproject.toml` without changing it: `uv lock --check`. A build
from the lock alone: `uv sync --frozen`.

## Watch out for

- People open their own data, which may be about people. No value from a file, no variable name and no
  file name goes into a log: the engine logs the kind of error and where it was raised, never the
  error's own words (tests hold this).
- Only libraries with a permissive licence (BSD, MIT, Apache 2.0). Where a GPL library would have
  helped, the method is written out in `tally_engine/procedures/`.
- No AI service: the plain sentences are written by templates in each analysis.
- Every file in `tests/data/` is random numbers from a fixed seed. Real data never comes into the
  repository.
