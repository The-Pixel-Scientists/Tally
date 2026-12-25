# Classify

Classify sorts cases into groups: groups the data suggests (cluster analysis), or groups you already know, predicted from other measures (discriminant analysis, decision trees and ROC curves).

The rest of this guide is in the [index](README.md).

## Method notes

- K-means and hierarchical clustering work on standardised variables, so a measure in larger units does not swamp the rest. K-means keeps the best of ten starts from a seed you can set. Hierarchical clustering offers Ward's method, average, complete and single linkage. The within-cluster sums of squares and cluster sizes are checked against R's `kmeans` and `hclust(method = "ward.D2")`.
- Latent class analysis finds kinds of case from questions with a few answers each. It is fitted by maximum likelihood (EM) from 24 random starts, and says so when only one of the best starts found the answer it gives. "Choose for me" takes the number of classes with the lowest BIC, the usual choice; AIC, the adjusted BIC and entropy are beside it. A case that skipped a question counts for what it did answer unless you say otherwise. Inside a class the answers are taken to have nothing to do with each other, and an option lists the pairs of questions for which that does not hold. Where nobody skipped a question, chi-square tests against every possible set of answers are given too, unless there are over a thousand sets for each case, when they would say nothing. It is checked against R's flexmix package, and against the likelihood climbed directly in R for gaps, weights and questions with more than two answers.
- A weight on the file is used in latent class analysis: the classes and their shares are the weighted ones, and AIC, BIC and entropy are then a guide only. It gives no standard errors, so strata and clusters change nothing. There is no bootstrap test of the number of classes yet.
- Discriminant analysis is linear (LDA). It gives Wilks' lambda, accuracy on the cases themselves and leave-one-out accuracy, checked against `MASS::lda`.
- The decision tree is CART, from scikit-learn. Its accuracy is also checked on cases held back from building the tree. It has no R figures to compare with, so its tests check that it behaves as it should.
- ROC curves give the area under the curve with DeLong's standard error, checked against pROC.
- With a weight on, all but latent class analysis run unweighted and say so.

## The analyses

<!-- The analyses: written by engine/scripts/family_guides.py from the catalogue. Edit the analyses, not this. -->

### K-means cluster analysis

*Can the cases be sorted into a number of groups that are alike?*

Sorts cases into the number of clusters you ask for, so that cases in a cluster are as alike as possible. Try a few numbers and compare the silhouette.

What goes in its boxes:

- **Variables to cluster on** (one to 100): ordinal or scale measures, numbers only.

Its options:

- **Number of clusters**: a number from 2 to 20; 3 to start with.
- **Standardise the variables first (recommended when their units differ)**: on to start with.
- **Random seed**: a number from 0 to 999999; 1 to start with.
- **Save each case's cluster as a new variable**: off to start with.
- **Chart of cluster profiles**: on to start with.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### Hierarchical cluster analysis

*How do the cases join up into groups, step by step?*

Joins the two most alike cases, then the next, until all are one tree (the dendrogram). For up to 3,000 cases; use k-means for more.

What goes in its boxes:

- **Variables to cluster on** (one to 100): ordinal or scale measures, numbers only.
- **Label for each case** (optional): any measure.

Its options:

- **How clusters are joined**: “Ward's method” (to start with), “Average linkage”, “Complete linkage (furthest neighbour)” or “Single linkage (nearest neighbour)”.
- **Number of clusters to cut into**: a number from 2 to 20; 3 to start with.
- **Standardise the variables first**: on to start with.
- **Save each case's cluster as a new variable**: off to start with.
- **Dendrogram**: on to start with.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### Discriminant analysis

*Which measures best tell known groups apart, and how well?*

Linear discriminant analysis: the combinations of measures that separate the groups most, how significant each is, and how many cases they classify correctly (also leaving each case out in turn).

What goes in its boxes:

- **Groups** (one): any measure, numbers or text.
- **Measures that might tell them apart** (one to 100): ordinal or scale measures, numbers only.

Its options:

- **Chart of the cases on the first two functions**: on to start with.
- **Chart of who was classified where**: off to start with. Each actual group's cases as percentages across the groups they were put in, shaded so the correct ones on the diagonal stand out.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### Decision tree

*What simple rules best predict an outcome?*

A classification and regression tree (CART): splits the cases in two again and again by whichever predictor separates the outcome best. Accuracy is also checked on cases held back from building the tree.

What goes in its boxes:

- **Outcome** (one): any measure, numbers or text.
- **Predictors that are measures** (optional, any number): ordinal or scale measures, numbers only.
- **Predictors that are groups** (optional, any number): nominal or ordinal measures, numbers or text.

Its options:

- **The outcome is**: “Decide from its measure” (to start with), “Categories (classification)” or “A measure (regression)”.
- **Deepest the tree may go**: a number from 1 to 8; 3 to start with.
- **Fewest cases in an end group**: a number from 1 to 100000; 20 to start with.
- **Random seed**: a number from 0 to 999999; 1 to start with.
- **Tree diagram**: on to start with. The tree drawn as boxes and splits, when it ends in 32 groups or fewer.
- **Chart of who was classified where (categories)**: off to start with. For an outcome in categories: each actual category's held-back cases as percentages across the categories the tree predicted for them.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### ROC curve

*How well does a score or test pick out the cases with an outcome?*

The area under the curve with DeLong's confidence interval, and the cut-off that best balances sensitivity and specificity (Youden's index).

What goes in its boxes:

- **Score or test result** (one to six): ordinal or scale measures, numbers only.
- **Outcome (two categories)** (one): any measure, numbers or text.

Its options:

- **Category the score should pick out (empty: read from the words, or the higher one)**: text.
- **ROC curve**: on to start with.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### Latent class analysis

*Do the cases fall into a few kinds, by how they answered a set of questions?*

Looks for kinds of case that nobody asked about, from the pattern of their answers. It is like cluster analysis, for questions answered in categories. Each kind is described by how likely it is to give each answer.

What goes in its boxes:

- **Questions** (three to 60): nominal or ordinal measures, numbers or text. Questions with a few answers each, such as yes or no.

Its options:

- **Number of classes**: “Choose for me (the lowest BIC)” (to start with) or “This many”.
- **How many**: a number from 1 to 10; 3 to start with.
- **Try up to**: a number from 1 to 10; 6 to start with. The table of fit compares every number of classes from one to this.
- **Cases that skipped some of the questions**: “Count them for what they did answer” (to start with) or “Leave them out”. Counting them assumes nobody skipped a question because of what they would have answered, beyond what their other answers show.
- **Pairs of questions the classes do not explain**: off to start with. Inside a class the answers should have nothing to do with each other. This shows the pairs that still go together.
- **Random seed**: a number from 0 to 999999; 1 to start with.
- **Save each case's class, and how sure it is, as new variables**: off to start with.
- **Chart of the answers in each class**: on to start with.
- **Chart of the BIC for each number of classes**: off to start with.

With a weight on, it gives weighted figures. It gives no margins of error, so strata and clusters change nothing.

<!-- End of the analyses. -->

---

This page is licensed under [CC BY 4.0](../../LICENSE-docs), as is the rest of `docs/`.
