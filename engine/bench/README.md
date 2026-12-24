# engine/bench

How far the engine goes before a file is too big. `measure.py` makes a file of made-up survey data at
each size, opens it through the engine's own API, and times the steps a person takes, with each size
in a fresh process so its peak memory is its own:

```
uv run python bench/measure.py --rows 100000,500000,1000000,2000000 --cols 40
```

It is not a test. It takes minutes, and its figures depend on the machine.

## What it found (20 December 2026)

The machine: Linux, 4 CPUs, 15 GB, Python 3.12. Each file has 40 variables: 13 measures, 13 codes from
1 to 5, 13 short text and a weight. These figures are after the two speed-ups below.

| Cases | Parquet MB | Open | Data window | Data check | Frequencies | Crosstabs, weighted | Regression | Compute | CSV download | Peak memory |
|---|---|---|---|---|---|---|---|---|---|---|
| 100,000 | 15 | 1.1 s | 0.03 s | 0.7 s | 0.05 s | 0.09 s | 0.11 s | 0.7 s | 2.6 s | 0.6 GB |
| 500,000 | 65 | 5.5 s | 0.07 s | 4.0 s | 0.10 s | 0.38 s | 0.26 s | 2.7 s | 12.9 s | 1.6 GB |
| 1,000,000 | 126 | 11.9 s | 0.11 s | 10.0 s | 0.16 s | 0.74 s | 0.73 s | 6.1 s | 25.3 s | 2.9 GB |
| 2,000,000 | 252 | 29.9 s | 0.20 s | 23.2 s | 0.33 s | 1.79 s | 1.50 s | 15.5 s | 59.3 s | 6.0 GB |

Before the speed-ups, a million cases took 21.8 s to open, 15.7 s to check and 13.9 s for a Compute.

## Measured again after lazy loading (20 December 2026, #23)

After the work in #110 (changes on their own columns, a file read a batch of columns at a time,
downloads from disk), the same steps up to ten million cases. The file is now made by a process of
its own, so the peak is the engine's alone; it includes about 0.4 GB the engine holds before it
opens anything.

| Cases | Parquet MB | Open | Data window | Data check | Frequencies | Crosstabs, weighted | Regression | Compute | CSV download | Peak memory |
|---|---|---|---|---|---|---|---|---|---|---|
| 1,000,000 | 126 | 4.2 s | 0.02 s | 7.6 s | 0.13 s | 0.67 s | 0.62 s | 2.0 s | 3.6 s | 1.5 GB |
| 2,000,000 | 252 | 11.3 s | 0.03 s | 18.2 s | 0.26 s | 1.22 s | 1.22 s | 4.6 s | 6.8 s | 2.3 GB |
| 5,000,000 | 629 | 33.3 s | 0.03 s | 47.6 s | 0.50 s | 3.17 s | 2.78 s | 11.0 s | 16.8 s | 4.2 GB |
| 10,000,000 | 1,258 | 76.6 s | 0.04 s | 108.5 s | 0.98 s | 7.66 s | 7.83 s | 22.2 s | 38.6 s | 8.1 GB |

The same data opened from CSV (`--format csv`):

| Cases | CSV MB | Open | Data check | Compute | Peak memory |
|---|---|---|---|---|---|
| 1,000,000 | 383 | 5.1 s | 7.7 s | 2.9 s | 1.1 GB |
| 2,000,000 | 766 | 11.7 s | 18.2 s | 4.9 s | 2.1 GB |
| 5,000,000 | 1,914 | 51.8 s | 58.0 s | 11.4 s | 4.2 GB |

- At two million cases the peak fell from 6.0 GB to 2.3 GB, and ten million cases (400 million
  cells) now open and analyse on a 16 GB computer.
- Beyond what the engine holds before, the peak is about 6 times a Parquet file and about twice a
  CSV. The warning before a file opens (`memory.too_big`) now uses these figures, with a fifth more
  for safety (`memory.PEAK_PER_BYTE`): before, it took a 300 MB Parquet file to need 4.5 GB, and now
  2.1 GB. Kinds not measured this way (SPSS, Stata, Excel and the rest) keep the older estimate.
- The data check is now the slowest step, then opening. Neither is a failure, and both are a wait
  the person sees. DuckDB, which #23 suggested for the grid and simple tables, is not needed for
  now: the Data view reads only its window, and the analyses read only their columns.

## Measured again, 21 December 2026

After the speed-ups of 21 December (PRs 190, 201, 222, 224, 226, 230 and 232), the same machine and
file:

| Cases | Parquet MB | Open | Data window | Data check | Frequencies | Descriptives | Crosstabs, weighted | Regression | Compute | CSV download | Peak memory |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1,000,000 | 126 | 2.9 s | 0.02 s | 2.5 s | 0.14 s | 0.43 s | 0.76 s | 0.61 s | 1.8 s | 2.4 s | 1.4 GB |
| 2,000,000 | 252 | 7.5 s | 0.02 s | 5.4 s | 0.26 s | 0.72 s | 1.36 s | 1.52 s | 2.7 s | 4.3 s | 2.5 GB |
| 5,000,000 | 629 | 24.6 s | 0.03 s | 16.0 s | 0.66 s | 1.89 s | 4.61 s | 3.81 s | 7.6 s | 12.8 s | 4.3 GB |

- The data check at a million cases went from 7.6 s to 2.5 s: it no longer counts every value of a
  measure with very many (the count saved with the file says enough), and looks up possible no-answer
  codes by comparing with each rather than through a hash table.
- Writing the data (opening, and any change that rewrites the file) no longer builds a dictionary of
  values for a column that has a different value for nearly every case. Compute at five million cases
  went from 11.0 s to 7.6 s, and the stored file is about a sixth smaller.
- A CSV download writes up to four batches of cases at once and puts their text out in order: the
  same bytes, at a million cases in 2.4 s rather than 3.6 s.
- Descriptives works out skewness and kurtosis in one pass (the same figures as before, to about
  1e-12), and weighted analyses on a file with only a weight are as quick as before the move to
  whole-sample standard errors (#176).

## Memory over time and low-power laptops

`leaks.py` opens a file, runs six analyses, makes and undoes a change, downloads, saves a project and
closes it, again and again in one process, and prints its memory, open files and threads after each
round (`uv run python bench/leaks.py --rounds 300 --rows 50000`; `--traced` also lists the Python
objects that grew). Measured on 20 December 2026:

- **No leak.** Over 300 rounds of a 50,000-case file, memory settled at about 480 MB and stayed
  there. The Python objects still held after 100 rounds came to about 100 KB (the standard library's
  own caches). No file or thread was left open, and nothing was left on disk.
- **Memory is handed back.** Before, memory crept up by about 9 to 35 MB every 100 rounds, and a file
  of 500,000 cases left about 200 MB held after it was closed: freed memory kept by the allocators for
  reuse. The engine now hands it back to the system after each heavy step (`memory.give_back`), and
  the creep is gone.
- **Low-power laptops.** With the engine held to two cores the timings above barely change (opening
  is single-threaded). Idle, the engine takes about 175 MB, is ready in under two seconds, and uses
  next to no processor. On a 4 GB laptop, with about 1.5 to 2 GB free beside the system and Tally's
  window, files up to about a million cases at 40 variables (40 million cells) work, twice what they
  did before #110; a larger one gets the warning before it opens (#65). A slower processor than this server's makes each step two or
  three times as long.

## Every analysis at 100,000 cases (22 December 2026, #32)

`analyses.py` times every analysis (65 then, 70 now) on the tests' own made-up data, grown to any size, each in a
process of its own (`uv run python bench/analyses.py --rows 100000`; `--every` takes all the ways the
tests run them, about 170). On the same machine every analysis now answers in three seconds or
less, but for hierarchical clustering, which takes up to 10,000 cases and says so. The slowest are
multiple imputation (3.0 s), mixed models (2.6 s), k-means (1.9 s) and mediation (1.4 s).

Three did not finish in a minute before this:

| Analysis | Why | Before | 100,000 cases | 1,000,000 cases |
|---|---|---|---|---|
| Linear regression | The smooth lines of its checks were fitted again at every case | over 60 s | 0.7 s | 1.3 s |
| Kaplan-Meier, with groups | The log-rank test compared every case at every time | over 20 s | 0.2 s | 2.0 s |
| Cox regression | statsmodels goes through the times one by one | over 20 s | 0.2 s | 2.3 s |

They were quick on data with few different times, or without the checks, which is why the tables
above did not show it.

## What it means

- **The analyses are not the problem.** Even at two million cases every analysis tried answers in under
  two seconds, and the Data view's window (100 cases) in a fifth of a second.
- **Memory is the ceiling.** It was about 3 GB a million cases at 40 variables, some 23 times the
  Parquet file; after #110 it is about 6 times (see above). On a laptop with 8 GB, with the operating
  system and Tally's window beside it, that is about five million cases at this width. The largest
  file Tally opens is an eighth of the computer's memory (#65), so on 8 GB it is 1 GB.
- **The slow steps are the ones that write the whole file**: opening (describing every variable and
  writing Parquet), a Data menu change, the data check, and CSV downloads. Each is a wait the person
  sees, not a failure.

## Speed-ups made with this

- `tidy_frame` (`datasets.py`) handles a column of text all at once instead of a value at a time,
  with the same result (checked against the old code on mixed, blank and missing text). Opening a
  file got about 2.5 times faster.
- The data check (`quality.py`) no longer looks up value labels on a variable that has none, which
  cost a call per distinct value on every measure. The check got about 3.5 times faster at 500,000
  cases.

- The data is written straight to disk, and Undo keeps the old file where it is rather than a
  copy read through memory (#62). Up to twenty earlier versions are kept, fewer once they would
  take more than 2 GB of disk.
- Each file's data is read where it is kept rather than copied into a working cache first, so a
  file takes half the disk space it did (#63). Each save writes the data under a new name, so a
  read that has the old file open never stands in a save's way, on Windows either. Measured again
  at a million cases after both: open 11.3 s, check 9.0 s, Compute 5.8 s, peak 2.8 GB, so the
  speed is the same and the gain is disk space and fewer writes.
- A CSV download is written by pyarrow a batch of cases at a time instead of by pandas all at once
  (#64): at a million cases, 25.6 s fell to 3.7 s. Labels are looked up once a distinct value
  rather than once a case. The values read back exactly as before; the text changes a little:
  text is always in quotes, and a whole number is written 3 rather than 3.0.
- Opening reads a CSV with pandas' fast reader, the separator found by Tally itself, and keeps text
  as pandas' own compact text type while it is tidied (#110). At a million cases opening fell from
  11.3 s to 5.0 s and the peak from 2.8 GB to 1.9 GB; a CSV's opening peak fell from about 3.3 GB to
  1.4 GB. The next steps, a batch at a time, are in #110.
- A CSV download reads the file a batch of cases at a time and writes through a temporary file, so
  neither the data nor the CSV is held whole. Compute reads only the variables its formulas name and
  writes only the new one, the rest of the file copied across by Arrow: at a million cases it fell
  from 5.0 s to 1.9 s, with the same file and description as before. The data check reads a file
  whole only when that fits in a quarter of the memory free, and otherwise a batch of variables at
  a time. Recode, Bins, Rank, Standardise, Count, Indicator variables, Read as numbers and Tidy
  text work on their own columns the same way.
- Opening takes the file a few columns at a time: each batch is taken out of the data just read,
  tidied, described and turned into compact Arrow columns, and each column is tidied and described
  once instead of twice. Peak at a million cases: 1.5 GB, down from 2.8 GB before #110; it is now
  set by reading the file itself.
- A file whose reading would take more than half the memory free is read a batch of columns at a
  time, a pass over the file for each (CSV, Parquet, SPSS, Stata, SAS). At a million cases by 40
  variables, opening then takes about 0.3 GB above the engine's own, against about 0.9 GB read
  whole, and twice the time (10 s for the CSV, 6 s for Parquet). The result is the same file.

## What comes next, and why not DuckDB yet

DuckDB would let the grid and simple tables read a file larger than memory. But at the sizes people
have open it would not speed up the analyses, which are already fast, and the memory goes on copies
the engine makes of the whole file, which DuckDB would not remove. The limits now come from the computer's own
memory, with a warning before a file that may not fit (#65). Measure again with real files; DuckDB is worth adding if people still need
files of more than about 80 million cells.
