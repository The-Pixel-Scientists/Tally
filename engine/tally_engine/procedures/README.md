# engine/tally_engine/procedures

The analyses Tally can run, 65 of them, one file for each family. `__init__.py` holds the one
way an analysis is described and run; its opening comment is the reference.

## What is here

| File | Family on the page | Holds |
|---|---|---|
| `describe.py` | Describe | frequencies, descriptives, explore, crosstabs, tables, multiple response |
| `compare.py` | Compare groups | t-tests, ANOVA in its several forms, ANCOVA, MANOVA |
| `relate.py` | Relationships | correlations, with and without allowing for other variables |
| `predict.py` | Predict | linear, logistic, count, ordinal and multinomial regression, mixed models, GEE, mediation, moderation |
| `nonparametric.py` | Non-parametric tests | the tests on ranks, signs and counts |
| `bayes.py` | Bayesian tests | t-tests, one-way ANOVA, correlation, crosstab, a share and linear regression by Bayes factors (the sums are in `../bayes.py`) |
| `scale.py` | Scales and structure | reliability, factor analysis, principal components, correspondence analysis |
| `confirm.py` | Scales and structure | confirmatory factor analysis |
| `classify.py` | Classify | cluster analysis, discriminant analysis, decision trees, ROC curves |
| `survival.py` | Time to event | Kaplan-Meier, the log-rank test, Cox regression |
| `series.py` | Time series | autocorrelation, decomposition, exponential smoothing, ARIMA |
| `missing.py` | Missing data | patterns, Little's test, multiple imputation |
| `plan.py` | Planning and synthesis | power and sample size, meta-analysis, propensity score matching |
| `weighting.py` | Planning and synthesis | raking and post-stratification weights |
| `replies.py` | Planning and synthesis | weights for people who did not answer |

## Adding or changing an analysis

An analysis is one function with `@procedure` above it. The decorator says everything the page needs
to draw the dialog: the boxes that take variables (`Slot`: which measure levels and how many) and the
options (`Opt`). Where two boxes are each optional but one of them must be filled (a model's two kinds
of predictor), `one_of=ONE_PREDICTOR` says so in the catalogue, so the page can explain it before Run.
The function is handed the file, read the way an analysis should read it (weight,
selected cases, missing values and split already applied), and returns a `Result`: tables, charts, and
a sentence in plain English.

1. Write the function in the family's file. Copy the nearest analysis that works the same way.
2. Say what it does with a weight: `weights="survey"` (weighted estimates with honest standard errors),
   `"ignored"` (no accepted weighted form: it runs unweighted and says so on the result) or `"none"`.
   A `"survey"` analysis takes its weights from `ctx.w(frame)` and works its standard errors out with
   the functions in `../survey.py` or the fits in `../models.py`, so that it follows the file's strata
   and clusters without more code (`../README.md`, "Weights and the sampling design"). Add it to the
   list in `../../tests/test_design.py`, which runs each one with a design on. One that gives no margins
   of error says `margins=False`, or its result would describe some; one that gives them only when asked
   sets `ctx.shared["no_margins"]`. A frequency weight
   needs nothing from an analysis: the file arrives with its rows already written out.
3. Give it a sentence. It is written by a template here, from the figures: no AI writes results.
4. Check it against R: add the same analysis to `../../tests/reference/make_reference.R`, run it, and
   add a test that compares the two (`../../tests/reference/README.md`).
5. If the test chooser should offer it for a goal, add a rule to `../chooser.py`.

The page needs no change: the new analysis appears in the menu and its dialog is drawn from the
decorator.

## Watch out for

- A result comes with two kinds of code. The first, "Copy script", is a script that runs this folder's own
  code again (`../replay.py`), which is what repeats a result exactly; an analysis gets it without
  doing anything, as long as it reads the file through `ctx` and gives the same figures on every run
  (seed anything random). The second is `res.code`, a short sketch of the method in pandas and SciPy
  for someone reading along, shown under the result. Keep each analysis's `res.code` true to what the
  function does, options included; for one it cannot show, add a few words to `res.unsaid`. `sketch.py` adds
  the note of what the lines leave out: those words, and any weight, sampling design or variable they do
  not use. `../../tests/test_sketch.py` runs every sketch, so a new analysis needs a line there.
- `rsketch.py` writes the same in R for the analyses it has a maker for. A new maker, or a change to one,
  is run in R with `../../tests/reference/make_r_sketches.py`, which says which of Tally's figures R printed
  and which it did not: read both lists. `../../tests/rsketch_cases.py` holds the results it is run on, and
  `../../tests/test_rsketch.py` keeps the two together where there is no R.
- Every analysis has at least one chart, on or behind an option (`../../tests/test_every_chart.py`
  fails for one that has none). A chart draws figures the analysis has worked out, and says what it
  shows (`told`: a headline, the chart in words, and the cases behind it). The kinds the page can draw
  are in `../../../app/packages/charts/src/types.ts`; a new kind needs a drawing function there, its
  words and data table, and a test.
- An analysis that would take minutes or a great deal of memory says so and stops (a `Problem`), as
  hierarchical clustering does past what this computer's memory allows (up to 10,000 cases, `memory.most_clustered`). A request has five minutes at most.
- Raise `Problem("...")` with words for the person when their choices cannot be run. Anything else
  that goes wrong reaches them as "Something went wrong" and is logged without its words.
