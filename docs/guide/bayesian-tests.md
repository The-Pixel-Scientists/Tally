# Bayesian tests

An ordinary test gives a p value, which can count against "no difference" but never for it. A Bayesian test weighs the two against each other, so it can say that the evidence is for a difference, that it is for no difference, or that there is too little to tell.

The rest of this guide is in the [index](README.md).

## Reading a result

- **The Bayes factor (BF10)** says how many times as likely the data are if there is a difference as if there is none. At 10, they are ten times as likely if there is one. At 0.1, they are ten times as likely if there is none, which BF01 shows as 10.
- **The words for it** are the usual ones. Between 1 and 3, either way, is too weak to tell. From 3 to 10 is moderate, 10 to 30 strong, 30 to 100 very strong, and over 100 extreme. They are a guide, and nothing special happens at 3 or at 10.
- **The chance it is right** is the same figure as a percentage. It starts from an even chance of a difference and of none, so if you had good reason to expect one of them, the figure is not yours.
- **The 95% credible interval** is what people often take a confidence interval to be: given the data and the prior, there is a 95% chance that the true figure lies in it. It takes for granted that there is a difference.
- **The prior** is what the test expected before it saw the data: that a difference, if there is one, is more likely small than large. "Does the prior matter?" works the answer out again under wider ones. When they disagree, the data have not settled the question.
- **What to look for** can be one direction. Choose it only if you expected that direction before you saw the data.

## Method notes

- The priors are the defaults of R's BayesFactor package, and every Bayes factor is checked against it. Credible intervals are checked against its simulated ones. Tally works its own out by numerical integration, with no simulation, so the same data give the same figures every time.
- The t-tests put a Cauchy prior on the difference in standard deviations, of width 0.707 (medium), 1 or 1.414 (`ttestBF`; Rouder and others 2009). The two groups are taken to be equally spread, and a warning says when they are far from it.
- One-way ANOVA treats the groups as fixed effects, with a prior of width 0.5, 0.707 or 1 (`anovaBF`; Rouder and others 2012). With two groups it gives the t-test's answer. Each pair of groups is then compared by a t-test on the two alone, and the odds allow for the number of pairs by Westfall's correction.
- The correlation is Pearson's, with a stretched beta prior of width 0.333, 0.577 or 1 (`correlationBF`; Ly and others 2016). JASP starts from a width of 1, which is "Very wide" here.
- The crosstab is Gunel and Dickey's test (`contingencyTableBF`). The answer depends on what was settled before anyone was counted: the total, or the size of each group.
- The test of a share puts a logistic prior on the log odds, centred on the share you name, of width 0.5, 0.707 or 1 (`proportionBF`).
- Linear regression uses the Zellner-Siow prior of width 0.354, 0.5 or 0.707 (`lmBF`; Liang and others 2008). Predictors are measures. For groups, use the ANOVA.
- BayesFactor approximates some figures far out in the tails. Where it does, Tally is checked against the same integral in 40-digit arithmetic.
- None of these has an accepted weighted form, so with a survey weight on they run unweighted and say so on the result.

## The analyses

<!-- The analyses: written by engine/scripts/family_guides.py from the catalogue. Edit the analyses, not this. -->

### Bayesian one-sample t-test

*How strong is the evidence that an average differs from a value you name, or that it does not?*

The Bayesian form of the one-sample t-test. Unlike a p value, its Bayes factor can show evidence for no difference as well as for one.

What goes in its boxes:

- **What you measured** (one or more): ordinal or scale measures, numbers only.

Its options:

- **Compare with**: a number; 0 to start with. The value the mean is tested against.
- **What to look for**: “A difference either way” (to start with), “An average above the value” or “An average below the value”. Choose a direction only if you expected it before seeing the data.
- **Sizes expected beforehand (the prior)**: “Medium (the usual choice)” (to start with), “Wide” or “Very wide”. How large an effect you thought likely before seeing the data. A wider prior expects larger effects, and so counts a small one as weaker evidence.
- **Show how the answer changes with the prior**: on to start with.
- **Chart of what was expected before the data and what is likely after**: on to start with.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### Bayesian independent-samples t-test

*How strong is the evidence that two groups differ on a measure, or that they do not?*

The Bayesian form of the two-group t-test, which takes the two groups to be equally spread. Unlike a p value, its Bayes factor can show evidence for no difference as well as for one.

What goes in its boxes:

- **What you measured** (one or more): ordinal or scale measures, numbers only.
- **Groups to compare** (one): nominal or ordinal measures, numbers or text.

Its options:

- **First group (leave empty if there are only two)**: text.
- **Second group**: text.
- **What to look for**: “A difference either way” (to start with), “The first group higher” or “The first group lower”. Choose a direction only if you expected it before seeing the data.
- **Sizes expected beforehand (the prior)**: “Medium (the usual choice)” (to start with), “Wide” or “Very wide”. How large an effect you thought likely before seeing the data. A wider prior expects larger effects, and so counts a small one as weaker evidence.
- **Show how the answer changes with the prior**: on to start with.
- **Chart of what was expected before the data and what is likely after**: on to start with.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### Bayesian paired-samples t-test

*How strong is the evidence that the same people scored differently on two occasions, or that they did not?*

The Bayesian form of the paired t-test. Unlike a p value, its Bayes factor can show evidence for no change as well as for one.

What goes in its boxes:

- **First measure** (one): ordinal or scale measures, numbers only.
- **Second measure** (one): ordinal or scale measures, numbers only.

Its options:

- **What to look for**: “A difference either way” (to start with), “The first measure higher” or “The first measure lower”. Choose a direction only if you expected it before seeing the data.
- **Sizes expected beforehand (the prior)**: “Medium (the usual choice)” (to start with), “Wide” or “Very wide”. How large an effect you thought likely before seeing the data. A wider prior expects larger effects, and so counts a small one as weaker evidence.
- **Show how the answer changes with the prior**: on to start with.
- **Chart of what was expected before the data and what is likely after**: on to start with.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### Bayesian one-way ANOVA

*How strong is the evidence that several groups differ on a measure, or that they do not?*

The Bayesian form of one-way ANOVA, which takes the groups to be equally spread, with the evidence for each pair of groups.

What goes in its boxes:

- **What you measured** (one or more): ordinal or scale measures, numbers only.
- **Groups to compare** (one): nominal or ordinal measures, numbers or text.

Its options:

- **Compare each pair of groups**: on to start with.
- **Sizes expected beforehand (the prior)**: “Medium (the usual choice)” (to start with), “Wide” or “Very wide”. How large an effect you thought likely before seeing the data. A wider prior expects larger effects, and so counts a small one as weaker evidence.
- **Show how the answer changes with the prior**: on to start with.
- **Chart of the groups' averages**: on to start with.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### Bayesian correlation

*How strong is the evidence that measures go up and down together, or that they do not?*

Pearson's correlation with a Bayes factor for each pair, so it can show evidence that two measures are unrelated as well as that they go together.

What goes in its boxes:

- **Measures** (two to 20): ordinal or scale measures, numbers only.

Its options:

- **What to look for**: “A relationship either way” (to start with), “Rising together” or “One falling as the other rises”. Choose a direction only if you expected it before seeing the data.
- **Sizes expected beforehand (the prior)**: “Medium (the usual choice)” (to start with), “Wide” or “Very wide”. How large an effect you thought likely before seeing the data. A wider prior expects larger effects, and so counts a small one as weaker evidence.
- **Show how the answer changes with the prior**: on to start with.
- **Chart of what was expected before the data and what is likely after**: on to start with.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### Bayesian crosstab

*How strong is the evidence that two sets of categories go together, or that they do not?*

The Bayesian form of the chi-square test of a crosstab, with a credible interval for each percentage.

What goes in its boxes:

- **Answers (rows)** (one or more): any measure, numbers or text.
- **Groups to compare (columns)** (one): any measure, numbers or text.

Its options:

- **What was settled before anyone was counted**: “How many people in all (most surveys)” (to start with), “How many in each column's group” or “How many in each row's group”. A study that set out to ask 200 women and 200 men settled how many are in each group.
- **Cases each cell is taken to hold beforehand (the prior)**: a number from 1 to 100; 1 to start with. 1 treats every pattern of answers as equally likely before the data. A larger number expects the answers to be more evenly spread.
- **Show how the answer changes with the prior**: on to start with.
- **Bar chart of the percentages**: on to start with.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### Bayesian test of a share

*How strong is the evidence that a share differs from one you name, or that it does not?*

The Bayesian form of the binomial test.

What goes in its boxes:

- **Variable with two categories** (one or more): any measure, numbers or text.

Its options:

- **Expected share**: a number from 0.0001 to 99.99; 0.5 to start with. 0.08 and 8 both mean 8%.
- **Category to count (empty: the first)**: text.
- **What to look for**: “A difference either way” (to start with), “A share above it” or “A share below it”. Choose a direction only if you expected it before seeing the data.
- **Sizes expected beforehand (the prior)**: “Medium (the usual choice)” (to start with), “Wide” or “Very wide”. How large an effect you thought likely before seeing the data. A wider prior expects larger effects, and so counts a small one as weaker evidence.
- **Show how the answer changes with the prior**: on to start with.
- **Chart of what was expected before the data and what is likely after**: on to start with.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### Bayesian linear regression

*How strong is the evidence that each thing helps to predict a measure, or that it does not?*

The Bayesian form of linear regression with measures as predictors. Each predictor's Bayes factor compares the model with it and without it.

What goes in its boxes:

- **What you want to predict** (one): ordinal or scale measures, numbers only.
- **Predictors** (one to 20): ordinal or scale measures, numbers only.

Its options:

- **Sizes expected beforehand (the prior)**: “Medium (the usual choice)” (to start with), “Wide” or “Very wide”. How large an effect you thought likely before seeing the data. A wider prior expects larger effects, and so counts a small one as weaker evidence.
- **Show how the answer changes with the prior**: on to start with.
- **Chart of the estimates with their 95% intervals**: on to start with.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

<!-- End of the analyses. -->

---

This page is licensed under [CC BY 4.0](../../LICENSE-docs), as is the rest of `docs/`.
