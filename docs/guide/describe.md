# Describe

Describe is where to start with any data set. It tells you what is in it before you test anything: how many cases gave each answer, the average and spread of each measure, and how the answers split between groups.

The rest of this guide is in the [index](README.md).

## Method notes

- Tally works the figures out with its own code, built on NumPy, SciPy and statsmodels. Its tests compare them with the same figures from R, to many decimal places.
- Percentiles use the definition SPSS uses (R's `quantile(type = 6)`). Skewness and kurtosis are the sample-adjusted forms SPSS reports (`psych::describe(type = 2)`). The normality test is Shapiro-Wilk.
- In Crosstabs, the chi-square test is Pearson's, without a continuity correction. A 2 by 2 table also gives Yates's corrected chi-square and Fisher's exact test. The likelihood ratio and Cramér's V are checked against R as well.
- Crosstabs, Tables and Multiple response can give each group a letter and list, under a figure, the letters of the groups it is higher than, as SPSS's custom tables do. Percentages are compared with a two-proportion z-test and means with Welch's t test, two-sided at the 5% level, with or without Bonferroni's adjustment for the pairs of groups on each line. With a weight on, each group counts for its effective sample size. The p values are checked against R's `pairwise.prop.test` and `pairwise.t.test`. SPSS leaves out a group in which nobody, or everybody, gave the answer; Tally compares it like any other.
- With a weight on, means, percentages and their standard errors are design-based, as R's survey package works them out (`svymean`). The chi-square becomes the Rao-Scott corrected F test (`svychisq`).
- Question grid needs questions with the same answers, labelled alike. An answer nobody gave keeps its place, so the middle of the scale does not move. Each question's p comes from the test Crosstabs or Means would give it, corrected by Holm's method because several questions are tested at once. The weighted figures are checked against R (`svymean`, `svyciprop`, `svychisq`, `regTermTest`).
- Summary table gives a number its mean and standard deviation, or its median and quartiles when its skewness is past 1 in either direction, because a few cases far from the rest then pull the mean. An answer in order has a percentage for each point, or an average when it has more than 7. Each percentage is of the cases that answered that question. Each p is the one that One-way ANOVA, Kruskal-Wallis or Crosstabs would give, corrected by Holm's method because several things are compared. With a weight on, the percentages, means and medians are weighted and the counts are not; medians then have no test, because Kruskal-Wallis takes no weight. In a trial where chance decided who went in which group, choose **No test**: any difference there is chance's own. A question where people could choose several answers has a line for each answer, with how many chose it.
- Share saying yes counts Yes, Met, Pass, Done, 1 and words like them as a yes, and leaves out N/A, Don't know and Not assessed, question by question. Each interval is Wilson's, or with a weight on the logit one that R's `svyciprop` gives. Set a standard and each question is **Met** at or above it, **Below** where the whole interval is under it, and **Too close to say** where the share is under it but the interval reaches it. Between groups, each question has the test that Crosstabs would give it, corrected by Holm's method over the questions.
- List of cases lists up to 500 cases as they are held, with their labels. Case is the row in the file. It takes no notice of a weight, and keeps to the file's filter. An assistant connected to Tally is told how many there are and never gets the list.
- Net score is the mean of a score of 100 for a high answer, -100 for a low one and nought for the rest, so its interval is that of a mean and its test between groups is Welch's, corrected by Holm's method over the questions. For a question from 0 to 10 the high answers are 9 and 10 and the low ones 0 to 6, as in the Net Promoter Score. For any other they are the ones above and below the middle of its answers. A question from 1 to 10 has no agreed net score of its own: choose how to count it. With a weight, both follow the design (`svymean`, `regTermTest`). All of it is checked against R.
- Change between waves follows a rating by its high answers (those above the middle), a choice by each answer (or one of two) and a number by its mean, and tests the last wave against the one before it, or against the first. Without a weight the interval for a share is Newcombe's and its p comes from the test Crosstabs would give; a mean has Welch's t test. With a weight both come from the linearised standard error of the difference between the two waves, as R's `svycontrast` gives it. The ps are corrected by Holm's method for every figure in the result. A question the wave before did not ask is compared with the last wave that did, and the result says so; it also says when every case in a wave gave the same answer, which is how some files of many waves hold a question that was not asked. Waves held as words need a number in each to say their order, as “Wave 2” has. The waves are taken to be different people: to compare people with themselves, put their answers side by side and use a test for paired answers. To make a file of several waves, see [Adding another file](../GETTING-STARTED.md#adding-another-file-such-as-a-new-wave).
- Tables with one question in Columns gives the table of the two questions. With several, each stands over its own answers as a banner, after a column for everyone who answered the question in the rows. Each question keeps its own cases: the people who skipped one are left out of its columns and not of the others, and the line **Base** says how many each column rests on. Letters compare the answers of one question, never answers to two different ones, since the same people are in both. A banner takes up to 8 questions and 60 columns, and up to 60 questions down the side. With small counts hidden, a total hidden beside one question is hidden beside them all, and row percentages are left out.
- Multiple response, with something in Compare groups, says which option sets two groups furthest apart. Every pair of groups on every option is looked at, with a two-proportion z-test each, so the p is multiplied by the number of them (Bonferroni) before it is called more than chance. The letters are worked out a line at a time, so an option can have one where the sentence is not sure; it then says so. Pairs with fewer than 5 people expected to choose the option, or not to, are passed over. On a file with strata or clusters it names the gap and does not say how sure it is. Only an option with a letter to show has a line of letters. Leave an answer out of a question the file knows as one, and the percentages are still of everybody who answered it.
- **Hide counts of fewer than** is in Frequencies, Crosstabs and Tables, for a table that others will see: a count of two or three can point to a person. A hidden count takes its percentages and its bar with it. A few more are hidden with it, the smallest first, until no hidden count can be worked out from the totals, by subtraction, by solving all the sums together, or from a percentage. Statistics that come from every case would give it away as well, so with anything hidden Frequencies leaves out the mean and spread, and Crosstabs says whether the test found a difference (p < .05) without its figures. A nought is shown. The rule covers one table at a time, so two tables of the same people with slightly different groups can still give a count away between them. It changes what is shown and not the file, so share the table and not the data.
- Careless answers counts three signs. The same answer throughout needs at least half of the questions answered, and at least three; a run of a length you choose goes from question to question in the order you give, passing over blanks. Values marked as missing count as unanswered. The usual time is the median. The counts are of people, without the weight; the means with and without them are weighted. A sign is not proof: people who feel strongly may agree with every statement, which is why a set with one or two questions worded the other way round is easier to judge.
- Confidence intervals for percentages use Wilson's method without a weight, and design-based intervals on the logit scale with one.

## The analyses

<!-- The analyses: written by engine/scripts/family_guides.py from the catalogue. Edit the analyses, not this. -->

### Frequencies

*How many cases gave each answer?*

A table of counts and percentages for each variable, with a bar chart.

What goes in its boxes:

- **Variables** (one or more): any measure. One table for each.

Its options:

- **Chart**: “Bar chart” (to start with), “One chart of all the items, centred on the middle answer” or “No chart”.
- **Order**: “By value” (to start with) or “Most common first”.
- **95% confidence intervals for the percentages**: off to start with.
- **Mean, median and spread for numbers**: off to start with.
- **Hide counts of fewer than (cases)**: a number from 2 to 100. For a table others will see: 5 or 10 is usual. More is hidden where a hidden count could be worked out from the totals.

With a weight on, it gives weighted figures, with standard errors that follow the file's strata and clusters when it has them.

### Descriptives

*What are the average and spread of these measures?*

Mean, standard deviation, minimum and maximum for each variable, on one line each.

What goes in its boxes:

- **Variables** (one or more): any measure, numbers only.

Its options:

- **Show**: any of “N”, “Mean”, “Std. error”, “Std. deviation”, “Variance”, “Minimum”, “Maximum”, “Range”, “Sum”, “Median”, “25th percentile”, “75th percentile”, “Skewness” and “Kurtosis”; to start with, “N”, “Mean”, “Std. error”, “Std. deviation”, “Minimum” and “Maximum”.
- **95% confidence interval for the mean**: off to start with.
- **Dot plot of the means with their 95% intervals**: off to start with. One axis for all of them, so it suits measures on the same scale, such as the items of a questionnaire.
- **What each adds up to, and its share of them all**: off to start with. For variables that are parts of one whole, such as votes for each party or what was spent each quarter. The chart then shows the totals.

With a weight on, it gives weighted figures, with standard errors that follow the file's strata and clusters when it has them.

### Explore

*What does the distribution of a measure look like, overall or in each group?*

Detailed summaries, normality tests, boxplots and histograms, for all cases or for each group.

What goes in its boxes:

- **What you measured** (one or more): ordinal or scale measures, numbers only.
- **Groups** (optional): nominal or ordinal measures, numbers or text.

Its options:

- **Tests of normality**: on to start with.
- **Plots**: any of “Boxplot”, “Raincloud plot”, “Histogram” and “Normal Q-Q plot”; to start with, “Boxplot” and “Histogram”.
- **Five highest and lowest values**: off to start with.

With a weight on, it gives weighted figures, with standard errors that follow the file's strata and clusters when it has them.

### Crosstabs

*Do the answers to one question differ between groups?*

A two-way table with percentages, the chi-square test and measures of association.

What goes in its boxes:

- **Rows** (one or more): nominal or ordinal measures, numbers or text. Usually the answer you are interested in.
- **Columns** (one or more): nominal or ordinal measures, numbers or text. Usually the groups to compare.
- **Separate tables for each value of** (optional): nominal or ordinal measures, numbers or text.

Its options:

- **Percentages**: any of “Row”, “Column” and “Total”; to start with, “Column”.
- **Counts**: on to start with.
- **Expected counts**: off to start with.
- **Adjusted residuals**: off to start with.
- **Chi-square test**: on to start with.
- **Strength of association**: any of “Phi and Cramér's V”, “Gamma, Kendall's tau and Somers' d (ordered categories)”, “Kappa (agreement)”, “Odds ratio and relative risk (2 by 2)” and “McNemar's test (2 by 2, same people twice)”; to start with, “Phi and Cramér's V”.
- **Order of the rows**: “As they are coded” (to start with) or “By their share of the first column, largest first”.
- **Cases and effective sample size (effective n) of each group, on a weighted file**: on to start with.
- **Compare the groups' percentages, pair by pair**: off to start with. A two-proportion z-test on each answer, for up to six groups. On a weighted file it uses the groups' effective sample sizes, as many survey reports do.
- **Letters showing which groups are higher**: “None” (to start with), “Adjusted for the number of pairs (Bonferroni)” or “With no adjustment”. Each group is given a letter. Under each percentage are the letters of the groups it is higher than, by more than chance would explain (5% level).
- **95% confidence intervals for the percentages**: off to start with. For the percentages within each column, or within each row when only row percentages are ticked: each is a group of the sample. With a weight on, the intervals are design-based, made on the logit scale; without one, Wilson's method.
- **Clustered bar chart**: on to start with.
- **Mosaic plot**: off to start with. The groups are the columns, or the rows when only row percentages are ticked. Each group is a column as wide as its share of the cases, split by the share giving each answer within it. For up to 8 answers and 12 groups.
- **Hide counts of fewer than (cases)**: a number from 2 to 100. For a table others will see: 5 or 10 is usual. More is hidden where a hidden count could be worked out from the totals.

With a weight on, it gives weighted figures, with standard errors that follow the file's strata and clusters when it has them.

### Tables

*What do the counts, percentages or means look like for every combination of groups?*

A report table: counts, percentages or the mean of a measure, by rows and columns you choose.

What goes in its boxes:

- **Rows** (one to 60): nominal or ordinal measures, numbers or text. Stacked down the side, one block each.
- **Columns** (optional, up to eight): nominal or ordinal measures, numbers or text. More than one are set side by side as a banner, after a column for everyone.
- **Summarise** (optional): ordinal or scale measures, numbers only. Leave empty for counts and percentages.

Its options:

- **Show**: any of “Count”, “Column %”, “Row %”, “Mean”, “Median”, “Std. deviation”, “Minimum”, “Maximum”, “Sum” and “Valid N”; to start with, “Count” and “Column %”.
- **Totals**: on to start with.
- **Letters showing which groups are higher**: “None” (to start with), “Adjusted for the number of pairs (Bonferroni)” or “With no adjustment”. Each group is given a letter. Under each column percentage and mean are the letters of the groups it is higher than, by more than chance would explain (5% level).
- **Hide counts of fewer than (cases)**: a number from 2 to 100. For a table others will see: 5 or 10 is usual. More is hidden where a hidden count could be worked out from the totals.
- **Bar chart of the table**: off to start with. One for each row variable. It draws the average when there is something to summarise, or else the percentages; with neither ticked above, the first figure that is.

With a weight on, it gives weighted figures, with standard errors that follow the file's strata and clusters when it has them.

### Multiple response

*For a tick-all-that-apply question, how many chose each option?*

Counts and percentages for a question answered with several variables, by responses and by cases.

What goes in its boxes:

- **The question's variables** (two or more): any measure, numbers or text. One per option, or first / second / third choice.
- **Compare groups** (optional): nominal or ordinal measures, numbers or text.

Its options:

- **The variables are**: “One per option, ticked or not” (to start with) or “First, second, third choice: each holds an option's code”.
- **The value that means ticked**: text; “1” to start with.
- **Letters showing which groups are higher**: “None” (to start with), “Adjusted for the number of pairs (Bonferroni)” or “With no adjustment”. Each group is given a letter. Under each group's percentage are the letters of the groups it is higher than, by more than chance would explain (5% level).
- **Bar chart**: on to start with.

With a weight on, it gives weighted figures, with standard errors that follow the file's strata and clusters when it has them.

### Summary table

*Who or what is in the data, all in one table?*

One table with averages for numbers and percentages for groups, the way a report or a paper describes the people in it. With groups, each has a column of its own and a test of whether they differ.

What goes in its boxes:

- **What to describe** (one to 100): any measure. Groups and numbers together.
- **Side by side for each** (optional): nominal or ordinal measures, numbers or text.

Its options:

- **Numbers as**: “Mean, or median where a few cases are far from the rest” (to start with), “Mean (standard deviation)” or “Median (middle half)”.
- **Answers in order as**: “Percentages, or an average past 7 points” (to start with), “Percentages” or “An average”.
- **A column for everyone, beside the groups**: on to start with.
- **Compare the groups**: “p, corrected for how many things are compared” (to start with), “p for each on its own” or “No test”.
- **Say how many are missing**: on to start with.
- **Chart of what differs most between the groups**: on to start with.

With a weight on, it gives weighted figures, with standard errors that follow the file's strata and clusters when it has them.

### Chart

*What does this look like as a chart?*

Bars, lines, a histogram, box plots or points, from the variables you choose. Tally picks the kind that suits them, and you can pick another.

What goes in its boxes:

- **What to show** (one to ten): any measure, numbers or text. A measure, such as income, or a question people answered. Several measures are set side by side, each in a colour of its own.
- **Along the bottom** (optional): any measure. Groups, dates or another measure.
- **In different colours** (optional): nominal or ordinal measures, numbers or text. Groups to compare.

Its options:

- **Chart**: “The one that suits” (to start with), “Bars”, “Lines”, “Histogram”, “Box plots”, “Raincloud plots” or “Points (scatter)”.
- **Bars and lines show**: “What suits it” (to start with), “The average”, “What it adds up to”, “Percentages” or “Counts”. What suits it is the average of a measure, or the percentage giving each answer.
- **Only one answer**: text. Left empty, every answer is shown.
- **95% confidence intervals**: off to start with.
- **Table of the figures as well**: off to start with.

With a weight on, it gives weighted figures, with standard errors that follow the file's strata and clusters when it has them.

### Question grid

*How did people answer a set of questions that share the same answers?*

One table with a line for each question and a column for each answer, the high and low answers added up, and one chart centred on the middle answer. With groups, a second table sets them side by side for every question. Answers with no order, such as shops or kinds of shift, have the table and a chart of their shares.

What goes in its boxes:

- **Questions with the same answers** (one to 60): any measure, numbers or text. Such as statements rated from “Strongly disagree” to “Strongly agree”.
- **Compare groups** (optional): nominal or ordinal measures, numbers or text.

Its options:

- **Add up**: “The answers above the middle, and those below it” (to start with), “The highest answer and the lowest”, “The highest two and the lowest two” or “The highest three and the lowest three”.
- **Mean and standard deviation of the answers' codes**: on to start with.
- **95% confidence interval for the share of high answers**: off to start with.
- **Order of the questions**: “As you listed them” (to start with) or “Most high answers first”.
- **Compare the groups by**: “Their share of high answers” (to start with), “Their mean answer” or “Both”.
- **The answers are places in an order, with 1 for first**: off to start with. For things people were asked to rank. The table then runs from the best placed to the worst, and none is added up as high or low.
- **Charts**: on to start with.

With a weight on, it gives weighted figures, with standard errors that follow the file's strata and clusters when it has them.

### Share saying yes

*How many said yes to each of these, and does each come up to a standard?*

One table with a line for each question: how many said yes, out of how many answered, the percentage and its 95% interval. Name a standard, such as 90%, and it says which questions come up to it. Answers such as N/A are left out question by question. With groups, a second table sets them side by side and says whether they differ.

What goes in its boxes:

- **Yes or no questions** (one to 100): any measure, numbers or text. Such as the checks of an audit, an inspection or a checklist.
- **Compare groups** (optional): nominal or ordinal measures, numbers or text.

Its options:

- **Standard to come up to (%)**: a number from 0 to 100. Such as 90, where nine in ten should be a yes. Left empty, none is set.
- **Order of the questions**: “As you listed them” (to start with), “The lowest share first” or “The highest share first”.
- **Chart**: on to start with.

With a weight on, it gives weighted figures, with standard errors that follow the file's strata and clusters when it has them.

### List of cases

*Which ones are they?*

Lists the cases themselves, a line for each: which tasks are overdue, which stock is due for reordering, which bills are owed the most. Name a yes or no variable to list only the ones that say yes, or no, or set a filter for the file. Case is the row in the file, so any of them can be found again in Data. A connected assistant is never given this list.

What goes in its boxes:

- **What to show of each** (one to 12): any measure. Such as a name or a reference, and the figures or dates that matter.
- **Only by a yes or no** (optional): any measure, numbers or text. Such as Overdue, or Due for reordering. Empty for every case.
- **In the order of** (optional): any measure. Empty for the order they have in the file.

Its options:

- **Where that is chosen, list the ones that say**: “Yes” (to start with) or “No”.
- **Which comes first**: “The lowest, the earliest, or A” (to start with) or “The highest, the latest, or Z”.
- **List at most**: a number from 1 to 500; 50 to start with. Up to 500.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### Net score

*How far do the high answers outweigh the low ones?*

The percentage who gave a high answer less the percentage who gave a low one, from -100 to 100: a Net Promoter Score, or net agreement. Each score has a 95% interval, and groups are set side by side and tested.

What goes in its boxes:

- **Questions with ratings** (one to 30): ordinal or scale measures, numbers only. Such as “How likely are you to recommend us?” from 0 to 10, or how far people agree.
- **Compare groups** (optional): nominal or ordinal measures, numbers or text.

Its options:

- **High and low answers are**: “What suits each question” (to start with), “9 and 10, and 0 to 6 (Net Promoter Score)”, “Those above and below the middle”, “The highest two and the lowest two” or “The highest and the lowest”. What suits a question from 0 to 10 is the Net Promoter Score, and any other the answers above and below its middle.
- **The best answer is**: “The highest” (to start with) or “The lowest, as when 1 is “Very good””.
- **Chart of the scores, with 95% intervals**: on to start with.

With a weight on, it gives weighted figures, with standard errors that follow the file's strata and clusters when it has them.

### Change between waves

*What has changed since the last wave of a survey?*

One table with a line for each question and a column for each wave, the change to the latest wave with its 95% interval, and whether it is more than chance would easily give. A rating is followed by its high answers, a choice by each answer and a number by its mean.

What goes in its boxes:

- **Questions to follow** (one to 60): any measure, numbers or text. Of any kind: ratings, choices or numbers.
- **Waves** (one): nominal or ordinal measures, numbers or text. The variable that says which wave a case is from, in order.

Its options:

- **Change since**: “The wave before” (to start with) or “The first wave”.
- **In a rating, follow**: “The share of high answers” (to start with), “The mean answer” or “Every answer”.
- **Charts**: on to start with.

With a weight on, it gives weighted figures, with standard errors that follow the file's strata and clusters when it has them.

### Careless answers

*Did some people answer without reading the questions?*

Counts the signs people leave when they answer a survey without reading it: the same answer all the way down, most questions left blank, or far less time than others took. It then sets the average answers beside what they are without those people. Nobody is taken out of the file.

What goes in its boxes:

- **Questions, in the order they were asked** (three to 200): any measure, numbers only. A long set with the same answers says most, such as statements rated from “Strongly disagree” to “Strongly agree”.
- **Time taken** (optional): ordinal or scale measures, numbers only. How long each person took, in any unit.

Its options:

- **Same answer in a row, at least**: a number from 2 to 200. Left empty, only people who gave the same answer to every question.
- **Left unanswered, at least (%)**: a number from 1 to 100; 50 to start with.
- **Time taken, less than**: “Half of the usual time”, “A third of the usual time” (to start with) or “A quarter of the usual time”. The usual time is the median. This counts only when a time is chosen.
- **Save how many signs each case shows as a new variable**: off to start with. Then select the cases without any (Data, Change, Select cases) to run anything without them.
- **Chart of the longest run of the same answer**: on to start with.

With a weight on, it gives weighted figures. It gives no margins of error, so strata and clusters change nothing.

<!-- End of the analyses. -->

---

This page is licensed under [CC BY 4.0](../../LICENSE-docs), as is the rest of `docs/`.
