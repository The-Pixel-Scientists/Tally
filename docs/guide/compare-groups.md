# Compare groups

Compare groups answers whether the average of a measure differs between groups, between occasions or from a value you name. It covers t-tests, ANOVA in its several forms, MANOVA for several measures at once, and rates, for a file that counts what happened beside how many it could have happened to.

The rest of this guide is in the [index](README.md).

## Method notes

- Change for each person gives each question the paired t-test's interval and p-value. For a share it uses the Bonett-Price interval and McNemar's test. With groups to compare, each person's own change is compared between them by Welch's t-test, or by Welch's analysis of variance for three groups or more. With a third time or more, each is compared with the first, for the people who answered at both. The p-values are adjusted together by Holm's method.
- Every t-test gives a confidence interval for the difference. The independent-samples test gives both Welch's version and Student's, with Levene's test (centred on the mean, as SPSS does) to say which to read, plus Cohen's d and Hedges' g. These are checked against R's `t.test`, `car::leveneTest` and the effectsize package.
- An equivalence test shows that two means are close enough to count as the same. A t-test that finds no difference does not show that: it may only have had too few cases. You say how big a difference would still count as the same (the margin), and two one-sided t-tests ask whether the real difference is inside it (TOST). They count as the same when both tests give p below .05, which is when the 90% interval for the difference lies inside the margin. Asking one side only shows that the first is not lower, or not higher, than the second by more than the margin (non-inferiority). The tests are Welch's for two groups, checked against R's one-sided `t.test`, and design-based with a weight on, checked against the survey package.
- Choose the margin before you look at the result, from what would matter in practice. The dialog starts at half a standard deviation, which is a wide margin and only a starting point. A margin in standard deviations uses the pooled standard deviation of the two groups, or the standard deviation of the differences for pairs, so it is measured on the same scale as the Cohen's d beside it. It moves a little with the sample, so a margin in the measure's own units is better when you have one.
- One-way ANOVA gives F, eta squared, omega squared and Welch's F. For which groups differ, "Choose for me" uses Games-Howell when Levene's test finds unequal spreads (p < .05) and Tukey's HSD otherwise. Bonferroni pairs are also offered. These are checked against `aov`, `oneway.test`, `TukeyHSD`, `rstatix::games_howell_test` and `pairwise.t.test`.
- Where some groups are very small, or there are more than the analysis takes, Tally says so and offers to put the small ones together as Other. The result is a new variable, so the one you had stays as it is. It is not offered for groups with an order, such as age bands, where the ends are not alike.
- Factorial ANOVA and ANCOVA use Type III sums of squares with sum-to-zero contrasts, which is what SPSS uses. Estimated marginal means and their Bonferroni pairs are checked against `car::Anova(type = 3)` and emmeans.
- Repeated-measures ANOVA gives Mauchly's test of sphericity, with the Greenhouse-Geisser and Huynh-Feldt corrections. Adding a grouping factor makes it a mixed design. Both are checked against `car::Anova` with a within-subjects design.
- Several questions asked before and after a course are not several times of one thing. Where the headings say which is which, such as "Start: I feel useful" and "End: I feel useful", or q1_pre and q1_post, Basic offers one score for each time: the average of each person's answers, with a question worded the other way round turned round first.
- Colonies on plates that were diluted differently cannot be compared as they are. Where one column says how each sample was diluted (10^-3, 1:1000 or 0.001) and another holds the colonies, Tally offers colonies per ml: each count times its dilution, divided by the volume plated. Only plates with 30 to 300 colonies are used, unless fewer than three have that many.
- School grades held as text (A* to U, D*D* to PP, 2:1) are shown from the best down. Basic offers to number them from the lowest, so that a test can go by their order. Letters by themselves, A to E, are taken for grades only where the heading says that they are.
- With two groupings, Means has a table with one down the side and the other across the top, as a pivot table has. The figures at the ends are worked out from the cases, so an average there is of everybody in the group and not an average of averages. Months go down the side. A grouping of more than 12 groups does not go across, and with two of those there is only the long table.
- Two to eight amounts in the same unit, added together with one grouping, go side by side in one table. Of two, the difference is the second less the first. Where one is called a budget, plan, target or forecast and the other an actual, spend or outturn, the difference is always what was spent less the budget, and the percentages are of the budget.
- Added up from the most to the least, twelve groups or more have their running share: how much of the whole the first few bring in. The chart of a long list has its 20 highest. Averages are then compared only among groups with 5 cases or more, since the highest average of 130 donors belongs to whoever gave once and gave a lot.
- Compare rates adds up the rows of each group, then divides. For time or a population the intervals are the exact ones of a Poisson count (Garwood), two groups have the exact test and more have chi-square, and the rate ratios are what a Poisson regression gives. For people or things that count once at most, such as visitors who bought, the intervals are Wilson's and the test is Fisher's or chi-square.
- Where the rows of a group differ by more than chance would have them, those intervals would be too narrow. The rates are then judged against how far the rows differ (Pearson's dispersion, as in a quasi-Poisson regression), and the result says so. It needs a count of one or more to be expected in most rows, and is left out below that.
- With something in "On the same mix of", such as age band, each group's rate is also given as it would be if every group were made up as all of them are together: direct standardisation, with Fay and Feuer's intervals. The ratios and the test then go by those rates. To hold more than one thing steady, use a Poisson model under Predict, with the population or time as its exposure.
- MANOVA gives Pillai's trace, Wilks' lambda, the Hotelling-Lawley trace and Roy's largest root, each checked against car.
- With a weight on, the t-test and one-way ANOVA are design-based (`svyttest`, and a Wald test from `svyglm`). Repeated measures and MANOVA have no accepted weighted form, so they run unweighted and say so.

## The analyses

<!-- The analyses: written by engine/scripts/family_guides.py from the catalogue. Edit the analyses, not this. -->

### Change for each person

*What has changed for the same people since the first time, over several questions?*

One table with a line for each question: the first time, the second, the change with its 95% interval, how many people went up, stayed and went down, and whether it is more than chance would easily give. A rating and a number are followed by their means, and a choice by each answer. Later times, such as six months on, are each compared with the first. With groups to compare, it says whether one changed more than another. For the same people twice; Change between waves is for different people each time.

What goes in its boxes:

- **The first time** (one to 60): any measure, numbers or text. One question or several, as answered before.
- **The second time** (one to 60): any measure, numbers or text. The same questions, answered again.
- **Later times** (optional, up to 240): any measure, numbers or text. The same questions once more, such as six months on. Each time is compared with the first.
- **Groups to compare** (optional): any measure, numbers or text. Such as those who had the course and those who did not. Leave empty for everybody together.

Its options:

- **In a rating, follow**: “The mean answer” (to start with), “The share of high answers” or “Every answer”.
- **Chart of the changes**: on to start with.

With a weight on, it gives weighted figures, with standard errors that follow the file's strata and clusters when it has them.

### Means

*What is the average of a measure in each group?*

A table of means, counts and standard deviations by group. With two groupings, such as month and product, one goes down the side and the other across the top, with the totals or the averages of each at the ends, as in a pivot table.

What goes in its boxes:

- **What you measured** (one or more): ordinal or scale measures, numbers only.
- **Groups** (one or two): nominal or ordinal measures, numbers or text. A second one goes across the top of the table.

Its options:

- **Order of the groups**: “As they are coded” (to start with), “By their mean, highest first” or “By what they add up to, highest first”.
- **What each group adds up to, and its share of the whole**: off to start with. For what can be added together, such as money, hours or numbers of things. The chart then shows the totals.
- **ANOVA table and eta squared (first grouping variable)**: off to start with.
- **Bar chart of means**: on to start with.

With a weight on, it gives weighted figures, with standard errors that follow the file's strata and clusters when it has them.

### One-sample t-test

*Is the average different from a value you name?*

What goes in its boxes:

- **What you measured** (one or more): ordinal or scale measures, numbers only.

Its options:

- **Compare with**: a number; 0 to start with. The value the mean is tested against.
- **Chart of each mean with its 95% interval, beside that value**: on to start with.

With a weight on, it gives weighted figures, with standard errors that follow the file's strata and clusters when it has them.

### Independent-samples t-test

*Do two groups differ on a measure?*

Compares the means of two separate groups. Welch's version, which does not assume equal spread, is the one to read unless Levene's test says the spreads are alike.

What goes in its boxes:

- **What you measured** (one or more): ordinal or scale measures, numbers only.
- **Groups to compare** (one): nominal or ordinal measures, numbers or text.

Its options:

- **First group (leave empty if there are only two)**: text.
- **Second group**: text.
- **Bar chart of the two means**: on to start with.
- **Estimation plot: each group's cases, then the difference with its 95% interval**: off to start with. Shows every case (a random 300 in a larger group), each group's mean and interval, and the difference between the means on an axis of its own, so its size can be read against zero.

With a weight on, it gives weighted figures, with standard errors that follow the file's strata and clusters when it has them.

### Paired-samples t-test

*Did the same people score differently on two occasions or two measures?*

What goes in its boxes:

- **First measure** (one): ordinal or scale measures, numbers only.
- **Second measure** (one): ordinal or scale measures, numbers only.

Its options:

- **Bar chart of the two means**: on to start with.
- **Slope chart: each case's two values joined by a line**: off to start with. Shows how each case moved from the first measure to the second (a random 200 in a larger file), coloured by whether it went up or down, with the two means and their intervals.

With a weight on, it gives weighted figures, with standard errors that follow the file's strata and clusters when it has them.

### One-way ANOVA

*Do three or more groups differ on a measure?*

Compares the means of several groups, with Levene's test, Welch's robust version, effect sizes and post hoc comparisons.

What goes in its boxes:

- **What you measured** (one or more): ordinal or scale measures, numbers only.
- **Groups to compare** (one): nominal or ordinal measures, numbers or text.

Its options:

- **Which groups differ (post hoc)**: “Choose for me” (to start with), “Tukey HSD”, “Games-Howell (unequal spreads)”, “Bonferroni” or “None”.
- **Chart of means**: on to start with.

With a weight on, it gives weighted figures, with standard errors that follow the file's strata and clusters when it has them.

### Factorial ANOVA and ANCOVA

*How do two or more grouping factors, and their combination, affect a measure?*

The univariate general linear model: Type III tests of each factor, their interactions and any covariates, with partial eta squared and estimated marginal means.

What goes in its boxes:

- **What you measured** (one): ordinal or scale measures, numbers only.
- **Factors (groups)** (one to four): nominal or ordinal measures, numbers or text.
- **Covariates to allow for** (optional, any number): ordinal or scale measures, numbers only. Adding one makes it an ANCOVA.
- **Blocks to allow for** (optional, any number): nominal or ordinal measures, numbers or text. Such as the strips of a field, or the days the work was done on.

Its options:

- **Interactions between factors**: on to start with.
- **Estimated means for each factor**: on to start with.
- **Compare each factor's groups (Bonferroni)**: on to start with.
- **Chart of means**: on to start with.

With a weight on, it gives weighted figures, with standard errors that follow the file's strata and clusters when it has them.

### Repeated-measures ANOVA

*Did the same people's scores change across several occasions or conditions, or more in some groups than others?*

Within-subjects ANOVA with Mauchly's test of sphericity and the Greenhouse-Geisser and Huynh-Feldt corrections; with a grouping factor it is a mixed design.

What goes in its boxes:

- **The repeated measures, in order** (two or more): ordinal or scale measures, numbers only. One variable for each occasion.
- **Groups of people to compare** (optional): nominal or ordinal measures, numbers or text.

Its options:

- **What the occasions are called**: text; “Time” to start with.
- **Compare each pair of occasions (Bonferroni)**: on to start with.
- **Chart of means**: on to start with.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### MANOVA

*Do groups differ on several measures taken together?*

Multivariate analysis of variance: Pillai's trace, Wilks' lambda, Hotelling's trace and Roy's largest root for each effect.

What goes in its boxes:

- **What you measured** (two or more): ordinal or scale measures, numbers only.
- **Factors (groups)** (one to three): nominal or ordinal measures, numbers or text.
- **Covariates** (optional, any number): ordinal or scale measures, numbers only.

Its options:

- **Interactions between factors**: on to start with.
- **Follow-up ANOVA for each measure**: on to start with.
- **Chart of each group's means, in standard deviations so the measures can share an axis**: on to start with.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### Compare rates

*How often did it happen, for how many people or how much time, and do the groups differ?*

One row for each place, group or period, with a count and what it is out of. The rows of a group are added up first. Rates have exact Poisson intervals, or Wilson's where each thing counts once at most, and the ratio of each group's rate to the first or the control group's. Where the rows of a group differ by more than chance, the intervals and the test allow for it.

What goes in its boxes:

- **How many it happened to, or how many times** (one): any measure, numbers only. A count, such as deaths, cases, accidents or sales.
- **Out of how many, or how much time** (one): any measure, numbers only. Such as population, person-years, visitors or bed days.
- **Groups to compare** (optional): any measure, numbers or text.
- **On the same mix of** (optional): any measure, numbers or text. Such as age band, so that an older place is not taken for a sicker one.

Its options:

- **Rates for every**: “Whichever reads best” (to start with), “100”, “1,000”, “10,000”, “100,000” or “1,000,000”.
- **What it is out of**: “Judge by the heading” (to start with), “People or things that count once at most” or “A population or time, in which it can happen many times”.
- **The group the others are compared with**: text.
- **Chart of the rates**: on to start with.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### Equivalence test, two groups

*Are two groups close enough to count as the same?*

Shows that two groups are alike, which a t-test that finds no difference does not. You say how big a difference would still count as the same, and it tests whether the real difference is smaller than that.

What goes in its boxes:

- **What you measured** (one or more): ordinal or scale measures, numbers only.
- **Groups to compare** (one): nominal or ordinal measures, numbers or text.

Its options:

- **First group (leave empty if there are only two)**: text.
- **Second group**: text.
- **How big a difference still counts as the same**: a number. The margin. Choose it from what would matter in practice. Nothing is worked out until you do, so that the result cannot sway the choice.
- **That is in**: “Standard deviations” (to start with) or “The measure's own units”.
- **What to look for**: “The same: no bigger gap either way” (to start with), “Not lower: the first against the second” or “Not higher: the first against the second”. By more than the margin, that is.
- **Chance of a wrong yes**: “5% (a 90% interval)” (to start with) or “2.5% (a 95% interval), usual in medical trials”. How often two means that differ by the whole margin would still be called the same.
- **Chart of the difference and its interval, against the margin**: on to start with.

With a weight on, it gives weighted figures, with standard errors that follow the file's strata and clusters when it has them.

### Equivalence test, paired

*Are two measures of the same people close enough to count as the same?*

Shows that two occasions or two measures are alike for the same people, which a paired t-test that finds no difference does not. You say how big a difference would still count as the same.

What goes in its boxes:

- **First measure** (one): ordinal or scale measures, numbers only.
- **Second measure** (one): ordinal or scale measures, numbers only.

Its options:

- **How big a difference still counts as the same**: a number. The margin. Choose it from what would matter in practice. Nothing is worked out until you do, so that the result cannot sway the choice.
- **That is in**: “Standard deviations” (to start with) or “The measure's own units”.
- **What to look for**: “The same: no bigger gap either way” (to start with), “Not lower: the first against the second” or “Not higher: the first against the second”. By more than the margin, that is.
- **Chance of a wrong yes**: “5% (a 90% interval)” (to start with) or “2.5% (a 95% interval), usual in medical trials”. How often two means that differ by the whole margin would still be called the same.
- **Chart of the difference and its interval, against the margin**: on to start with.

With a weight on, it gives weighted figures, with standard errors that follow the file's strata and clusters when it has them.

<!-- End of the analyses. -->

---

This page is licensed under [CC BY 4.0](../../LICENSE-docs), as is the rest of `docs/`.
