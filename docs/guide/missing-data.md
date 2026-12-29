# Missing data

Missing data shows where the gaps in your data are and whether they follow a pattern, then fills them in several times so that later analyses allow for what was never observed.

The rest of this guide is in the [index](README.md).

## Method notes

- Missing value analysis lists the patterns of gaps. It estimates means and covariances by maximum likelihood on all the data observed and runs Little's test of whether the gaps are missing completely at random. These are checked against the likelihood maximised directly in R.
- Multiple imputation fills each gap by chained regressions, drawing each value from what the other variables predict. The coefficients and the spread of each regression are drawn first, as in Rubin's normal model, so that the filled sets differ by as much as is not known. It pools the results by Rubin's rules, with degrees of freedom by Barnard and Rubin, checked against `mice::pool.scalar`.
- With a weight on, these run unweighted and say so.

## The analyses

<!-- The analyses: written by engine/scripts/family_guides.py from the catalogue. Edit the analyses, not this. -->

### Missing value analysis

*How much is missing, in what patterns, and is it missing at random?*

Counts what is missing in each variable, shows which variables go missing together, and runs Little's test of whether the gaps are completely at random.

What goes in its boxes:

- **Variables** (one to 200): any measure.

Its options:

- **Chart of the share missing**: on to start with.
- **Chart of the patterns**: on to start with. A grid of the commonest patterns of gaps, one row per pattern and one column per variable, with how many cases have each. Up to 30 variables.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### Multiple imputation

*Can the gaps be filled in a way that keeps the uncertainty honest?*

Fills each gap several times by chained regressions, analyses every filled-in data set and pools the answers by Rubin's rules, so the standard errors allow for what was never observed.

What goes in its boxes:

- **Variables to fill and to fill from** (two to 60): ordinal or scale measures, numbers only. Include anything that helps predict the gaps.
- **Outcome for a pooled regression on the others** (optional): ordinal or scale measures, numbers only.

Its options:

- **Number of imputed data sets**: a number from 2 to 100; 20 to start with.
- **Random seed**: a number from 0 to 999999; 1 to start with.
- **Make a new file holding the imputed data sets, stacked**: off to start with.
- **Charts of observed against imputed values**: on to start with. For up to four variables with gaps: the observed values beside the values imputed for the gaps, from every imputed data set, to see whether the filling looks plausible.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

<!-- End of the analyses. -->

---

This page is licensed under [CC BY 4.0](../../LICENSE-docs), as is the rest of `docs/`.
