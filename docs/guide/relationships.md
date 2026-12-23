# Relationships

Relationships measures how closely two or more measures move together, with or without allowing for other variables.

The rest of this guide is in the [index](README.md).

## Method notes

- Correlations are Pearson's r with a confidence interval, Spearman's rho, or Kendall's tau-b, checked against R's `cor.test`.
- With a weight on, Pearson's r is weighted (`cov.wt`) and its standard error is design-based (`svycontrast`), so the p value allows for the weighting.
- A partial correlation is the correlation of what is left of each measure once the variables allowed for are taken out. Its degrees of freedom are reduced by one for each variable allowed for.

## The analyses

<!-- The analyses: written by engine/scripts/family_guides.py from the catalogue. Edit the analyses, not this. -->

### Correlations

*Do two or more measures go up and down together?*

A matrix of correlations with p values and the number of cases behind each. With a weight on, Pearson's r is weighted and its p value allows for the weighting; the rank coefficients are not weighted.

What goes in its boxes:

- **Measures** (two to 40): ordinal or scale measures, numbers only.

Its options:

- **Coefficient**: “Pearson (straight-line, scale measures)” (to start with), “Spearman (ranks; ordinal or skewed)” or “Kendall's tau-b (ranks, many ties)”.
- **Cases with something missing**: “Use every pair that has both values” (to start with) or “Use only cases with every variable”.
- **Chart**: on to start with.
- **Scatterplot matrix of three to six variables**: off to start with. Every pair of variables as a small scatter plot, for cases with every value (a random 600 in a larger file), to see the shapes behind the coefficients.
- **Draw three or more as a matrix of circles**: off to start with. Each pair above the diagonal is a circle, its area the size of the coefficient and its colour the sign; the figures sit below the diagonal.

With a weight on, it gives weighted figures, with standard errors that follow the file's strata and clusters when it has them.

### Partial correlations

*Do two measures still go together once you allow for something else?*

The correlation between each pair of measures with the control variables' straight-line influence removed from both.

What goes in its boxes:

- **Measures** (two to 20): ordinal or scale measures, numbers only.
- **Allowing for** (one to ten): ordinal or scale measures, numbers only.

Its options:

- **Also show the plain correlations**: on to start with.
- **Chart: a scatter plot for two measures, a grid of the correlations for more**: on to start with.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

<!-- End of the analyses. -->

---

This page is licensed under [CC BY 4.0](../../LICENSE-docs), as is the rest of `docs/`.
