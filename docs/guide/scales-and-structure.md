# Scales and structure

Scales and structure checks whether a set of questions measures one thing well, whether people who rate the same things agree, tests whether they measure what they were written to, finds the few factors behind many measures, and maps how the categories of two questions go together.

The rest of this guide is in the [index](README.md).

## Method notes

- Reliability gives Cronbach's alpha, raw and standardised, with each item's corrected item-total correlation and the alpha if it were dropped, checked against `psych::alpha`.
- Factor analysis gives the KMO measure and Bartlett's test, then extracts by principal components or principal axis factoring. It rotates by varimax, quartimax, direct oblimin or promax. Varimax is run to a tight tolerance, because R's own `varimax()` stops short of the best rotation. The loadings are compared with GPArotation run to the same tolerance, and with psych for oblimin.
- An item that runs against the rest is found from the first principal component, as R's `psych::check.keys` does. To turn it round and make one score of the items, use [Make a scale](../GETTING-STARTED.md#making-a-scale-from-several-questions).
- Agreement between raters counts two answers as the same whatever their capitals or spaces, and whatever numbers they are coded with, if they are worded the same. Cohen's kappa has its large-sample interval (Fleiss, Cohen and Everitt 1969); Fleiss' kappa and Krippendorff's alpha have theirs from leaving out each case in turn. Kappa and the correlations use the cases that everybody judged, and alpha the ones that two or more did. The words for how good a kappa is are Altman's (1991), and for an intraclass correlation Koo and Li's (2016). They are a guide: how much agreement is enough depends on what the ratings are for.
- For numbers, ICC(A,1) and ICC(C,1) are McGraw and Wong's (1996) names for the two-way model, which are ICC2 and ICC3 in `psych::ICC` and "absolute agreement" and "consistency" in SPSS. The limits of agreement are the average gap and 1.96 standard deviations either side of it (Bland and Altman 1986).
- Confirmatory factor analysis is fitted by maximum likelihood to the covariances, each factor scaled by its first item. The standard errors and the test are robust to answers that do not follow a bell curve unless you ask for normal theory, and with a weight on they follow the file's strata and clusters. It uses the cases with an answer to every item unless you ask for the others to be counted for what they did answer (full information maximum likelihood). The test is then on the answers there are, and CFI, TLI and RMSEA carry Zhang and Savalei's (2023) correction, because gaps make a poor fit look better. The standardised residual leaves out the items' means, so that it can be compared with the figure when cases are left out. It treats the answers as numbers unless you ask for ordered steps: a rating with five or more points is usually fine, one with two to four is better read as steps. Checked against `cfa` in R's lavaan, with its MLR and ML estimators and with `missing = "fiml"`. It tries several places to start from and keeps the likeliest answer, so on a model that fits badly it can find a better one than lavaan's first.
- Read as ordered steps, each item is taken as cuts of a normal variable underneath. The model is fitted to the correlations between those (polychoric) by weighted least squares, with errors and a scaled and shifted test, as lavaan and Mplus do under the name WLSMV. CFI, TLI and RMSEA are Savalei's (2021) versions, which compare the correlations as maximum likelihood would, because the usual limits were found for maximum likelihood. lavaan prints them as "robust"; its "scaled" ones look better. With gaps, each pair of items uses the cases that answered both. Checked against lavaan with `ordered = TRUE`, a weight and `missing = "pairwise"`. The changes suggested to improve the fit have the opposite sign to lavaan 0.6.17's; refitting with the change made shows Tally's is right. Factor scores are each case's likeliest. Groups cannot be compared this way yet.
- With groups to compare, confirmatory factor analysis fits the same model to all of them at once three times: with nothing shared but which items go with which factor (configural invariance), then with the same loadings (metric), then with the same intercepts as well, which Tally calls starting points (scalar). A step holds if CFI falls by no more than 0.01 and RMSEA rises by no more than 0.015. Those limits come from simulations by Cheung and Rensvold (2002) and Chen (2007), and are conventions, not tests. If a step fails, a score test for each item says which differs most. If both hold, the groups' factor means are compared. All of it is checked against lavaan's `group.equal`, `lavTestLRT` and `lavTestScore`, with and without gaps in the answers. Equal error variances (strict invariance) are not tested, as comparing averages does not need them.
- Correspondence analysis is checked against the ca package. With a weight on, it reads the weighted table.

## The analyses

<!-- The analyses: written by engine/scripts/family_guides.py from the catalogue. Edit the analyses, not this. -->

### Reliability analysis

*Do a set of questions hang together as one scale?*

Cronbach's alpha with a confidence interval, the standardised alpha, split-half reliability, and what each item adds. With a survey weight they describe the population, and the interval allows for the weighting and the file's strata and clusters.

What goes in its boxes:

- **Items in the scale** (two to 200): ordinal or scale measures, numbers only, or a question with two answers.

Its options:

- **Items to reverse-score first (names, separated by commas)**: text. For items worded the other way round.
- **Chart of the correlations between items**: off to start with.

With a weight on, it gives weighted figures, with standard errors that follow the file's strata and clusters when it has them.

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

### Agreement between raters

*Do two or more people, methods or readings of the same things agree?*

For answers, how often they agreed, Cohen's kappa (weighted as well where the answers have an order) or Fleiss' kappa for three or more, and Krippendorff's alpha. For numbers, intraclass correlations, and for two of them the average gap and the limits of agreement of a Bland-Altman plot.

What goes in its boxes:

- **The raters, methods or readings** (two to 30): any measure, numbers or text. One variable for each, with a row for each thing they judged or measured.

Its options:

- **What they gave**: “Whichever the variables hold” (to start with), “Answers: the same or not” or “Numbers: how far apart”.
- **Chart**: on to start with.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### Confirmatory factor analysis

*Do the questions measure the things they were written to measure?*

Tests a structure you already have in mind: which questions go with which underlying factor. Shows how well it fits, how strongly each question reflects its factor, and how reliable each factor is. To find a structure instead, use factor analysis.

What goes in its boxes:

- **Items** (three to 100): ordinal or scale measures, numbers only, or a question with two answers. Every question in the model. Say which factor each belongs to under Options.
- **Groups to compare** (optional): nominal or ordinal measures, numbers or text. Tests whether the questions work in the same way for each group (measurement invariance), as they must before the groups' scores are compared.

Its options:

- **Which items measure which factor**: the variables sorted into groups you name; one group with all of them to start with. A factor is what a set of items was written to measure, such as trust. Each is put on the scale of the first item that is its alone.
- **How to read the answers**: “As numbers, robust to answers that do not follow a bell curve (MLR)” (to start with), “As numbers that follow a bell curve (ML)” or “As ordered steps, for ratings with two to four points (WLSMV)”. Robust numbers suit ratings with five or more points. With a survey weight on, numbers are always robust.
- **Cases that skipped some of the items**: “Leave them out” (to start with) or “Count them for what they did answer”. Counting them uses every answer (full information maximum likelihood). It assumes nobody skipped an item because of what they would have answered, beyond what their other answers show. Leaving cases out assumes more.
- **Factors may be related to one another**: on to start with.
- **Pairs of items whose errors may be related**: text. Such as q1 with q2, q4 with q5. For items that share something besides the factor, such as their wording.
- **Diagram of the model**: on to start with.
- **What would improve the fit most**: on to start with.
- **Heat map of the correlations the model misses**: off to start with.
- **Save factor scores as new variables**: off to start with.

With a weight on, it gives weighted figures, with standard errors that follow the file's strata and clusters when it has them.

<!-- End of the analyses. -->

---

This page is licensed under [CC BY 4.0](../../LICENSE-docs), as is the rest of `docs/`.
