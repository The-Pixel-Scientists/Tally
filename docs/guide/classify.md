# Classify

Classify sorts cases into groups: groups the data suggests (cluster analysis), or groups you already know, predicted from other measures (discriminant analysis, decision trees and ROC curves).

The rest of this guide is in the [index](README.md).

## Method notes

- K-means and hierarchical clustering work on standardised variables, so a measure in larger units does not swamp the rest. K-means keeps the best of ten starts from a seed you can set. Hierarchical clustering offers Ward's method, average, complete and single linkage. The within-cluster sums of squares and cluster sizes are checked against R's `kmeans` and `hclust(method = "ward.D2")`.
- Discriminant analysis is linear (LDA). It gives Wilks' lambda, accuracy on the cases themselves and leave-one-out accuracy, checked against `MASS::lda`.
- The decision tree is CART, from scikit-learn. Its accuracy is also checked on cases held back from building the tree. It has no R figures to compare with, so its tests check that it behaves as it should.
- ROC curves give the area under the curve with DeLong's standard error, checked against pROC.
- With a weight on, these run unweighted and say so.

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

- **Category the score should pick out (empty: the higher one)**: text.
- **ROC curve**: on to start with.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

<!-- End of the analyses. -->

---

This page is licensed under [CC BY 4.0](../../LICENSE-docs), as is the rest of `docs/`.
