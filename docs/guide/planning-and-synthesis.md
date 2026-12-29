# Planning and synthesis

Planning and synthesis covers work around a study rather than on one data set: how many cases you need, combining the results of many studies, matching cases to compare like with like, and weighting a sample to match a population.

The rest of this guide is in the [index](README.md).

## Method notes

- Power and sample size cover t-tests (one, two and paired samples, including unequal groups), one-way ANOVA, correlation, two proportions (by Cohen's h) and chi-square. Each can be solved for the sample size, the power or the smallest effect, checked against R's pwr package. It needs no data file.
- Meta-analysis gives random effects by REML or DerSimonian-Laird, and the fixed effect. It reports tau squared, I squared, H squared, Cochran's Q, a prediction interval and Egger's test, checked against metafor. With random effects the interval allows for how few studies there are (Hartung and Knapp, never narrower than without), and the note says what it would be otherwise.
- Propensity score matching estimates each case's score by logistic regression. It matches one to one by nearest neighbour without reuse, largest score first, within a caliper in standard deviations of the score, as MatchIt does. It shows standardised mean differences before and after matching.
- Weights to match a population come from raking (each variable's shares on their own) or post-stratification (the share of every combination), starting from equal weights or from a design weight. A cap is kept to while the weights are worked out, not cut in afterwards, so the population's shares still hold; if no weights can do both, it says what the lowest workable cap is. Checked against rake, postStratify and calibrate in R's survey package.
- Weights for people who did not answer need a case for everybody who was asked. A logit model gives each person's chance of answering from what was known about them all. People are cut into groups of a similar chance, and each group's weight is one over the share of it that answered (Little 1986), or each person can have one over their own chance. The R-indicator says how alike those who answered are to everybody. Checked against glm, svyglm and quantile in R.
- The design effect shown is Kish's, from how much the weights vary. Later analyses take the weights as fixed, which usually makes their standard errors a little too large rather than too small. When the population figures are known for certain, from a census say, tick “These figures are known for certain”: later analyses then take out the part those figures explain, as calibrate does in R's survey package. The share of cases with no answer on a raked variable is never taken as known, since it is this sample's own. A result says when the figures have been allowed for.
- With a weight on, power, meta-analysis and matching run unweighted; matching says so on its result.

## The analyses

<!-- The analyses: written by engine/scripts/family_guides.py from the catalogue. Edit the analyses, not this. -->

### Power and sample size

*How many cases does a study need, or how much could it detect?*

Works out the sample size, the power or the smallest detectable effect for the commonest tests (two-sided), allowing for a survey's design effect, for cases that are lost, and for whole classes or practices that are allocated together, if you say so.

Its options:

- **The test you plan**: “Two separate groups (independent t-test)” (to start with), “One group, or the same people twice (one-sample or paired t-test)”, “Three or more groups (one-way ANOVA)”, “A correlation”, “Two proportions” or “A chi-square test”.
- **Work out**: “How many cases I need” (to start with), “The power I would have” or “The smallest effect I could detect”.
- **Effect size expected**: a number from 0.0001 to 50; 0.5 to start with. d: 0.2 small, 0.5 medium, 0.8 large. f: 0.1, 0.25, 0.4. r and w: 0.1, 0.3, 0.5.
- **Or, for two proportions: the first share**: a number from 0 to 100. 0.3 and 30 both mean 30%.
- **and the second share**: a number from 0 to 100.
- **Cases (in each group, or in all for one group, a correlation or chi-square)**: a number from 3 to 10000000; 50 to start with.
- **Power wanted**: a number from 0.05 to 0.9999; 0.8 to start with.
- **Significance level**: a number from 0.0001 to 0.5; 0.05 to start with.
- **Number of groups (ANOVA)**: a number from 2 to 50; 3 to start with.
- **Degrees of freedom (chi-square)**: a number from 1 to 1000; 1 to start with.
- **Second group's size as a multiple of the first**: a number from 0.05 to 20; 1 to start with.
- **Share of cases you expect to lose**: a number from 0 to 95; 0 to start with. Those who drop out, or whose answers cannot be used. 0.2 and 20 both mean 20%.
- **Whole classes, practices or villages are allocated**: off to start with. Rather than each person separately. People in the same one are alike, so the study needs more of them.
- **Cases in each class, practice or village**: a number from 2 to 100000; 20 to start with.
- **How alike the cases in one are (ICC)**: a number from 0 to 1; 0.05 to start with. 0 for no more alike than anybody else. Often 0.01 to 0.05 for the health of people in one practice, and 0.1 to 0.2 for the test scores of pupils in one school.
- **Design effect**: a number from 1 to 50; 1 to start with. 1 for a simple random sample. A weighted survey is worth fewer cases than it has: cases divided by effective sample size, often 1.3 to 2 for a national survey.

It reads no cases, so a weight makes no difference.

### Meta-analysis

*What do several studies say when put together?*

One row per study. Pools the effects by inverse-variance weighting, measures how much the studies disagree (Q, I squared, tau squared) and checks the funnel plot for asymmetry.

What goes in its boxes:

- **Each study's effect size** (one): scale measure, numbers only.
- **Its standard error** (one): scale measure, numbers only.
- **Study name** (optional): any measure.

Its options:

- **Model**: “Random effects (REML): studies estimate different true effects” (to start with), “Random effects (DerSimonian-Laird)” or “Common effect: one true effect”.
- **Allow for how few studies there are (Hartung-Knapp)**: on to start with. How much the studies differ is itself a guess, and a poor one from a handful. Without this the interval is too narrow.
- **The effects are logs of ratios (odds, risk or hazard ratios): show the ratios**: off to start with.
- **The effects are Fisher's z: show the correlations**: off to start with.
- **Forest and funnel plots**: on to start with.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### Propensity score matching

*Can a treated group be compared fairly with an untreated one that looks like it?*

Estimates each case's chance of being treated from the things you name, pairs every treated case with the untreated case whose chance is nearest (one to one, without reuse), and shows how alike the two groups then are.

What goes in its boxes:

- **Treated or not (two categories)** (one): any measure, numbers or text.
- **Things to balance that are measures** (optional, any number): ordinal or scale measures, numbers only.
- **Things to balance that are groups** (optional, any number): nominal or ordinal measures, numbers or text.
- **Outcome to compare afterwards** (optional): ordinal or scale measures, numbers only.

Its options:

- **Category that is “treated” (empty: read from the words, or the higher one)**: text.
- **Closest match allowed, in standard deviations of the score (0 for any)**: a number from 0 to 5; 0.2 to start with.
- **Make a new file of the matched cases**: off to start with.
- **Chart of balance before and after**: on to start with.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### Weights to match a population

*How should each case count, so that the sample matches the population?*

Works out a survey weight from figures you know about the population, such as census shares. Shows how far the sample was from them, and what the weighting costs in precision.

What goes in its boxes:

- **What you know about the population** (one to 12): nominal or ordinal measures, numbers or text. Categories whose shares you can look up, such as gender, age group and region. Cut a number such as age into bands first.
- **Weight to start from** (optional): any measure, numbers only. A design weight, when some people were more likely to be chosen than others. Empty: every case starts equal.

Its options:

- **Match on**: “Each variable on its own (raking)” (to start with) or “Every combination of them (post-stratification)”. Raking needs each variable's shares. Post-stratification needs the share of every combination, such as women aged 18 to 24.
- **Population figures**: a figure for each category. Percentages, or numbers of people. Each is read as its part of the total.
- **Cases with no answer on one of these**: “Weight them, keeping their share as it is” (to start with) or “Leave them without a weight”.
- **Cap the weights**: off to start with. Stops a few cases counting for a great deal. The population figures are still met.
- **No weight above this many times the average**: a number from 1.01 to 1000; 5 to start with.
- **Size of the population (optional)**: a number from 1 to 100000000000. Weighted counts then estimate numbers of people. Empty: the weights average 1.
- **Add the weight to the file**: on to start with.
- **Name of the weight**: text; “pop_weight” to start with.
- **Weight the file by it from now on**: on to start with.
- **These figures are known for certain**: off to start with. Margins of error then allow for it, and are narrower for anything related to them. Right for a census or a register; leave it off when the figures are estimates, such as another survey's.
- **Chart of the sample beside the population**: on to start with.
- **Histogram of the weights**: off to start with.

The weight on the file plays no part in it, unless you name it.

### Weights for people who did not answer

*How should those who answered count, to stand for those who did not?*

For a survey that some people did not answer. Uses what you knew about everybody who was asked to see who was less likely to answer, and lets those like them who did answer count for more. To match figures for a whole population as well, start “Weights to match a population” from this weight.

What goes in its boxes:

- **Whether they answered (two categories)** (one): any measure, numbers or text. The file needs a case for everybody who was asked, whether they answered or not.
- **Known about everybody: groups** (optional, up to 12): nominal or ordinal measures, numbers or text. Such as region or type of customer, from the list the sample was drawn from.
- **Known about everybody: measures** (optional, up to 12): ordinal or scale measures, numbers only. Such as age, or years as a customer.
- **Weight to start from** (optional): any measure, numbers only. A design weight, when some people were more likely to be chosen than others. Empty: everybody starts equal.

Its options:

- **Category that means they answered (empty: read from the words, or the higher one)**: text.
- **Weight by**: “Groups of people with a similar chance of answering” (to start with) or “Each person's own chance of answering”. Groups keep a few unlikely people from counting for a great deal.
- **How many groups**: a number from 2 to 20; 5 to start with.
- **Add the weight to the file**: on to start with.
- **Name of the weight**: text; “reply_weight” to start with.
- **Weight the file by it from now on**: on to start with.
- **Chart of everybody beside those who answered**: on to start with.
- **What goes with answering**: on to start with.

The weight on the file plays no part in it, unless you name it.

<!-- End of the analyses. -->

---

This page is licensed under [CC BY 4.0](../../LICENSE-docs), as is the rest of `docs/`.
