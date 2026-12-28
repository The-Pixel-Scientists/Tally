# Non-parametric tests

Non-parametric tests work on ranks, signs and counts rather than on means. They suit measures that are far from normal, small samples, and ordered answers.

The rest of this guide is in the [index](README.md).

## Method notes

- Mann-Whitney U uses the normal approximation with a continuity correction, and the Wilcoxon signed-rank test uses it without one. These match R's `wilcox.test(exact = FALSE)` with `correct = TRUE` and `correct = FALSE` respectively.
- Kruskal-Wallis is followed by Dunn's pairwise tests, Bonferroni adjusted, unless you turn them off. They are checked against `rstatix::dunn_test`. Friedman's test is checked against `friedman.test`.
- The binomial test is exact, with the Clopper-Pearson interval (`binom.test`). The runs test counts runs above and below the median and uses the normal approximation.
- The normality tests are Lilliefors' Kolmogorov-Smirnov (`nortest::lillie.test`) and Shapiro-Wilk.
- McNemar's test uses the continuity correction, as `mcnemar.test` does. Cochran's Q and the median test are checked against the formula and `chisq.test`.
- None of these has an accepted weighted form, so with a weight on they run unweighted and say so on the result.

## The analyses

<!-- The analyses: written by engine/scripts/family_guides.py from the catalogue. Edit the analyses, not this. -->

### Chi-square goodness of fit

*Do the categories of one variable occur as often as expected?*

What goes in its boxes:

- **Categories** (one or more): any measure, numbers or text.

Its options:

- **Expected shares, in category order (empty: all equal)**: text. Such as 50, 30, 20.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### Binomial test

*Is the share in one of two categories different from a share you name?*

What goes in its boxes:

- **Variable with two categories** (one or more): any measure, numbers or text.

Its options:

- **Expected share**: a number from 0.0001 to 99.99; 0.5 to start with. 0.08 and 8 both mean 8%.
- **Category to count (empty: the first)**: text.
- **Chart of the share with its 95% interval, beside the expected one**: on to start with.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### Runs test

*Is the order of the values random?*

What goes in its boxes:

- **Variable, in the order the cases were collected** (one or more): ordinal or scale measures, numbers only.

Its options:

- **Cut point**: “Median” (to start with) or “Mean”.
- **Chart of the values in order, with the cut point**: on to start with. The first 200 cases, in a longer file.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### Tests of normality

*Is a measure spread like a bell curve?*

Shapiro-Wilk and Kolmogorov-Smirnov (with Lilliefors' correction). With thousands of cases these find trivial departures significant, so look at the histogram too.

What goes in its boxes:

- **Measures** (one or more): ordinal or scale measures, numbers only.

Its options:

- **Histogram with the normal curve**: on to start with.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### Mann-Whitney U test

*Do two groups differ, for answers in order or numbers that bunch at one end?*

What goes in its boxes:

- **What you measured** (one or more): ordinal or scale measures, numbers only.
- **Groups to compare** (one): any measure, numbers or text.

Its options:

- **First group (leave empty if there are only two)**: text.
- **Second group**: text.
- **Box plot**: on to start with.
- **Medians with 95% intervals**: off to start with. Adds a distribution-free interval for each group's median to the table, and draws the medians with their intervals.
- **Ranked distributions: the share of each group at or below each value**: off to start with. Every case in order, a stepped line for each group. A line that stays below the others is a group whose values tend to be higher, which is what this test looks for. For up to eight groups.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### Kruskal-Wallis test

*Do three or more groups differ, for answers in order or numbers that bunch at one end?*

What goes in its boxes:

- **What you measured** (one or more): ordinal or scale measures, numbers only.
- **Groups to compare** (one): any measure, numbers or text.

Its options:

- **Which groups differ (Dunn's test, Bonferroni)**: on to start with.
- **Box plot**: on to start with.
- **Medians with 95% intervals**: off to start with. Adds a distribution-free interval for each group's median to the table, and draws the medians with their intervals, naming the pairs Dunn's test finds different.
- **Ranked distributions: the share of each group at or below each value**: off to start with. Every case in order, a stepped line for each group. A line that stays below the others is a group whose values tend to be higher, which is what this test looks for. For up to eight groups.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### Median test

*Do groups have the same median?*

What goes in its boxes:

- **What you measured** (one or more): ordinal or scale measures, numbers only.
- **Groups to compare** (one): any measure, numbers or text.

Its options:

- **Chart of the share of each group above the overall median**: on to start with.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### Wilcoxon signed-rank test

*Did the same people score differently on two occasions, for answers in order or numbers that bunch at one end?*

What goes in its boxes:

- **First measure** (one): ordinal or scale measures, numbers only.
- **Second measure** (one): ordinal or scale measures, numbers only.

Its options:

- **Also run the sign test**: on to start with.
- **Slope chart: each case's two values joined by a line**: on to start with. Shows how each case moved from the first measure to the second (a random 200 in a larger file), coloured by whether it went up or down, with the two medians and their distribution-free intervals.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### Friedman test

*Did the same people's scores change across three or more occasions, for answers in order or numbers that bunch at one end?*

What goes in its boxes:

- **The repeated measures** (three or more): ordinal or scale measures, numbers only.

Its options:

- **Compare each pair (Wilcoxon, Bonferroni)**: on to start with.
- **Medians with 95% intervals**: on to start with. Adds a distribution-free interval for each measure's median to the table, and draws the medians with their intervals in order.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### Cochran's Q test

*Did the share saying yes change across three or more occasions or questions, for the same people?*

What goes in its boxes:

- **Yes-or-no variables** (three or more): any measure, numbers or text.

Its options:

- **Bar chart of the shares**: on to start with.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### McNemar test

*Did the share saying yes change between two occasions, for the same people?*

What goes in its boxes:

- **First yes-or-no variable** (one): any measure, numbers or text.
- **Second yes-or-no variable** (one): any measure, numbers or text.

Its options:

- **Bar chart of the two shares**: on to start with.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

<!-- End of the analyses. -->

---

This page is licensed under [CC BY 4.0](../../LICENSE-docs), as is the rest of `docs/`.
