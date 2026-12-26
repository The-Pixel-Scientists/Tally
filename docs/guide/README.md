# Tally's analyses, family by family

Tally has 80 analyses in twelve families, the same families as its Analyse
menu. Each page below says what the family is for and how Tally works its
figures out. It then lists every analysis in the family: the question it
answers, what goes in each box, its options, and what it does when the file
has a weight.

New to Tally? Start with [Getting started](../GETTING-STARTED.md). To turn
results into a report, see [Charts and reports](reports.md). To use SPSS syntax
or a jamovi file, see [Moving from SPSS or jamovi](from-spss.md). To analyse a
funder's grants, see [Open a Fairfold warehouse snapshot](fairfold-snapshot.md).
For how it reads the amounts and dates in
a file that people typed, see [What Tally reads in a column](what-tally-reads.md).
To add an analysis somebody else wrote, see [Use a plugin](plugins.md). TURF,
MaxDiff and conjoint are in [a plugin of ours](market-research.md).

| Family | What it is for |
|---|---|
| [Describe](describe.md) | Counts, averages and spreads, how answers split between groups, grids of questions, and change between waves |
| [Compare groups](compare-groups.md) | t-tests, tests of whether two averages are close enough to count as the same, ANOVA in its several forms, and MANOVA |
| [Relationships](relationships.md) | Correlations, with and without allowing for other variables |
| [Predict](predict.md) | Regression of every common kind, mixed models, GEE, mediation, moderation and path models |
| [Non-parametric tests](non-parametric-tests.md) | Tests on ranks, signs and counts |
| [Bayesian tests](bayesian-tests.md) | How strong the evidence is, for a difference and for none, by Bayes factors |
| [Scales and structure](scales-and-structure.md) | Reliability, factor analysis and correspondence analysis |
| [Classify](classify.md) | Cluster analysis, latent classes, discriminant analysis, decision trees and ROC curves |
| [Time to event](time-to-event.md) | Kaplan-Meier curves, the log-rank test and Cox regression |
| [Time series](time-series.md) | Autocorrelation, decomposition, exponential smoothing and ARIMA |
| [Missing data](missing-data.md) | Patterns of gaps, Little's test and multiple imputation |
| [Planning and synthesis](planning-and-synthesis.md) | Power and sample size, meta-analysis, propensity score matching and weights to match a population |

## Every analysis has these in common

- **Plain words first.** A result opens with a sentence that says what was
  found, written from the figures by a template. No AI writes results.
- **Checked against R.** The engine's tests run analyses on made-up data and
  compare the figures with what R gives for the same data, using the
  packages statisticians already trust. Each page's method notes name them.
  Where there is no R figure to compare with, the tests check that the
  analysis behaves as it should. The pages say where that is the case.
- **Weights.** An analysis either gives weighted figures with design-based
  standard errors, or has no accepted weighted form. In that case it runs
  unweighted and says so on the result. Each analysis below says which.
- **Repeatable.** **Copy script** on a result copies a script that runs the
  same analysis again and gives the same figures. Anything random, such as
  a bootstrap or an imputation, takes a seed that you can set. **The method
  in Python or R**, under the result, is a shorter version for reading: a few
  lines of pandas, SciPy or statsmodels, with a note of anything they leave
  out, such as a weight. Nearly every analysis has the same in R, for a team that
  works in it. With a survey weight on, the R uses the survey package and
  the sample's design where Tally does. It has been run in R for each of
  those analyses, and gives Tally's figures. Where a method draws at random,
  R draws differently, and the lines say so.

## How these pages are kept

The list of analyses on each page is written from the engine's own
catalogue by `engine/scripts/family_guides.py`, and the engine's tests fail
when a page falls behind it. The introductions and method notes are written
by hand: edit those in the pages themselves.

---

This guide is licensed under [CC BY 4.0](../../LICENSE-docs), as is the rest of `docs/`.
