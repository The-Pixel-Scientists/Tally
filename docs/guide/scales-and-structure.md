# Scales and structure

Scales and structure checks whether a set of questions measures one thing well, finds the few factors behind many measures, and maps how the categories of two questions go together.

The rest of this guide is in the [index](README.md).

## Method notes

- Reliability gives Cronbach's alpha, raw and standardised, with each item's corrected item-total correlation and the alpha if it were dropped, checked against `psych::alpha`.
- Factor analysis gives the KMO measure and Bartlett's test, then extracts by principal components or principal axis factoring. It rotates by varimax, quartimax, direct oblimin or promax. Varimax is run to a tight tolerance, because R's own `varimax()` stops short of the best rotation. The loadings are compared with GPArotation run to the same tolerance, and with psych for oblimin.
- Correspondence analysis is checked against the ca package. With a weight on, it reads the weighted table.

## The analyses

<!-- The analyses: written by engine/scripts/family_guides.py from the catalogue. Edit the analyses, not this. -->

### Reliability analysis

*Do a set of questions hang together as one scale?*

Cronbach's alpha with a confidence interval, the standardised alpha, split-half reliability, and what each item adds.

What goes in its boxes:

- **Items in the scale** (two to 200): ordinal or scale measures, numbers only.

Its options:

- **Items to reverse-score first (names, separated by commas)**: text. For items worded the other way round.
- **Chart of the correlations between items**: off to start with.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### Factor analysis and principal components

*What underlying themes run through a set of questions?*

Checks that the variables suit factoring (KMO, Bartlett), extracts components or factors from their correlations and rotates them so each is easier to name.

What goes in its boxes:

- **Variables** (three to 200): ordinal or scale measures, numbers only.

Its options:

- **Method**: “Principal components” (to start with) or “Principal axis factoring”.
- **How many factors**: “Eigenvalues above 1” (to start with) or “A number I choose”.
- **Number of factors**: a number from 1 to 50; 2 to start with.
- **Rotation**: “Varimax (factors kept unrelated)” (to start with), “Direct oblimin (factors may correlate)”, “Promax (factors may correlate)”, “Quartimax” or “None”.
- **Hide loadings below**: a number from 0 to 0.9; 0.3 to start with.
- **Save factor scores as new variables**: off to start with.
- **Scree plot**: on to start with.
- **Biplot of the first two**: off to start with. The cases placed on the first two components or factors, with an arrow for each variable showing which way and how strongly it loads. Needs two or more kept.
- **Heat map of the loadings**: off to start with. Every loading as a shaded cell, variables in the order of the loadings table, so the groups each factor gathers show as blocks.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### Correspondence analysis

*Which categories of two variables go together?*

Places the categories of two variables on a map so that those which occur together sit near one another.

What goes in its boxes:

- **Rows** (one): any measure, numbers or text.
- **Columns** (one): any measure, numbers or text.

Its options:

- **Map of the categories**: on to start with.

With a weight on, it gives weighted figures, with standard errors that follow the file's strata and clusters when it has them.

<!-- End of the analyses. -->

---

This page is licensed under [CC BY 4.0](../../LICENSE-docs), as is the rest of `docs/`.
