# Predict

Predict fits models of an outcome: linear, logistic, count, ordinal and multinomial regression, mixed models and GEE for clustered data, and mediation and moderation.

The rest of this guide is in the [index](README.md).

## Method notes

- Linear regression is ordinary least squares, with standardised betas, VIF, the Durbin-Watson statistic and an option for robust (HC3) standard errors. It is checked against R's `lm`, `car::vif` and `car::durbinWatsonTest`.
- Logistic regression gives odds ratios with confidence intervals, Nagelkerke's R squared and the area under the ROC curve. It is checked against `glm(family = binomial)` and pROC.
- Generalised linear models cover Poisson, negative binomial (with theta estimated, as `MASS::glm.nb` does), Gamma with a log link, and probit models.
- Multinomial regression is checked against `nnet::multinom`. Ordinal regression is the proportional odds model, checked against `MASS::polr` and `ordinal::clm`.
- The unit a predictor is in does not change a result. An income in pounds and the same income in thousands give the same test. A model with odds or rate ratios asks for a larger unit when a ratio for one whole unit would be too large to write down. Some of the code under **The method in Python** fits a model in a way that can stop short with large numbers, and says so when a predictor has them.
- **Predicted values** hold every other predictor at its average, groups at their share of the cases. The bands are for the average outcome, not for one new case. They match R's `effects` package. With a weight on they are design-based.
- Key drivers fits a linear regression on every set of the predictors, up to 15 of them, and gives each the average of what it adds to R squared over every order (the Shapley value; `lmg` in R's relaimpo package). The parts add up to R squared exactly. They are checked against the same sums done with `lm`. The intervals come from linearised standard errors that follow a weight, strata and clusters, checked against the jackknife in R's survey package. A share says what goes with the outcome. It does not say what would happen if you changed it.
- Mixed models are fitted by REML unless you turn it off. They take a random intercept and optionally a random slope, and give the intraclass correlation. They are checked against `lme4::lmer`. For a measure, tests use t with Satterthwaite's degrees of freedom, checked against `lmerTest`, so a trial of eight clinics is judged as eight clinics and not as all their patients. GEE offers exchangeable, independent and AR(1) working correlations. The first two are checked against geepack. Its robust standard errors have Mancl and DeRouen's correction for few clusters, checked against `clubSandwich`, and go by t with the clusters less the coefficients.
- Mediation gives the indirect effect a × b with a percentile bootstrap interval (seeded, so it repeats exactly) and the Sobel test. Moderation centres both predictors and gives simple slopes at the mean and one standard deviation either side, checked against `emmeans::emtrends`.
- With a weight on, linear, logistic, count, ordinal and multinomial models are survey-weighted, with design-based standard errors (`svyglm`, quasi-binomial and quasi-Poisson). Mixed models, GEE and mediation run unweighted and say so.

## The analyses

<!-- The analyses: written by engine/scripts/family_guides.py from the catalogue. Edit the analyses, not this. -->

### Linear regression

*Which things predict a measure, and by how much?*

Ordinary least squares with standardised coefficients, confidence intervals and the usual checks. With a weight on it is the survey-weighted regression with standard errors that allow for the weighting. It also takes a cluster for the standard errors, fixed effects, and robust (HC3) standard errors.

What goes in its boxes:

- **Outcome (a measure)** (one): ordinal or scale measures, numbers only.
- **Predictors that are measures** (optional, any number): ordinal or scale measures, numbers only. Numbers, such as age or a score.
- **Predictors that are groups** (optional, any number): nominal or ordinal measures, numbers or text. Categories, such as region; each is compared with its control, such as Placebo or Never, or else its first group.
- **Two that may work together** (optional, up to two): any measure, numbers or text. Two of the predictors above, such as arm and visit, to ask whether the effect of one depends on the other (their interaction).
- **Cluster for the standard errors** (optional): any measure, numbers or text. Cases from one cluster are alike, such as pupils in a school or people in a country. The standard errors then allow for it.
- **Fixed effects** (optional, up to three): any measure, numbers or text. Groups whose own level is taken out, such as country or year. Each group gets its own intercept, which is not listed.

Its options:

- **What each predictor goes with**: on to start with. How much higher or lower the outcome is for each, with 95% intervals: a group against the one it is compared with, and a measure for one standard deviation more of it. With one measure alone it is a scatter plot with the line.
- **Robust standard errors (HC3)**: off to start with. For errors more spread out in some cases than others, as in a model of countries with one row each.
- **Checks: collinearity (VIF), Durbin-Watson, unusual cases**: on to start with.
- **Residual charts**: on to start with.
- **Coefficient plot with 95% intervals**: off to start with. Each predictor's standardised coefficient (Beta) with its interval, against a line at zero, so predictors in different units can be compared. With fixed effects it draws B instead.
- **Predicted values across each measure, with 95% bands**: off to start with. For up to three predictors that are measures: what the model predicts across the range of each, with every other predictor held at its average, and a shaded 95% confidence band. Not with fixed effects.
- **Save predicted values and residuals as new variables**: off to start with. Two variables at the end of the file, for a chart, a check or another analysis: what the model says of each case, and the outcome less that. Without a weight or fixed effects, also the standardised residual and Cook's distance.

With a weight on, it gives weighted figures, with standard errors that follow the file's strata and clusters when it has them.

### Binary logistic regression

*Which things predict a yes-or-no outcome?*

Odds ratios with confidence intervals, model fit, a classification table, the Hosmer-Lemeshow test and the area under the ROC curve. It also takes a cluster for the standard errors, and fixed effects.

What goes in its boxes:

- **Outcome (two categories)** (one): any measure, numbers or text.
- **Predictors that are measures** (optional, any number): ordinal or scale measures, numbers only. Numbers, such as age or a score.
- **Predictors that are groups** (optional, any number): nominal or ordinal measures, numbers or text. Categories, such as region; each is compared with its control, such as Placebo or Never, or else its first group.
- **Two that may work together** (optional, up to two): any measure, numbers or text. Two of the predictors above, such as arm and visit, to ask whether the effect of one depends on the other (their interaction).
- **Cluster for the standard errors** (optional): any measure, numbers or text. Cases from one cluster are alike, such as pupils in a school or people in a country. The standard errors then allow for it.
- **Fixed effects** (optional, up to three): any measure, numbers or text. Groups whose own level is taken out, such as country or year. Each group gets its own intercept, which is not listed.

Its options:

- **Category to predict (empty: read from the words, or the higher one)**: text.
- **Charts: odds ratios and ROC curve**: on to start with.
- **Predicted chances across each measure, with 95% bands**: off to start with. For up to three predictors that are measures: what the model predicts across the range of each, with every other predictor held at its average, and a shaded 95% confidence band. Not with fixed effects.
- **Save predicted values and residuals as new variables**: off to start with. Two variables at the end of the file, for a chart, a check or another analysis: what the model says of each case, and the outcome less that.

With a weight on, it gives weighted figures, with standard errors that follow the file's strata and clusters when it has them.

### Generalised linear models

*Which things predict a count, a skewed amount or another kind of outcome?*

Poisson, negative binomial, gamma, logit, probit and normal models, with rate or odds ratios where they apply. Each also takes a cluster for the standard errors, and fixed effects.

What goes in its boxes:

- **Outcome** (one): any measure, numbers only.
- **Predictors that are measures** (optional, any number): ordinal or scale measures, numbers only. Numbers, such as age or a score.
- **Predictors that are groups** (optional, any number): nominal or ordinal measures, numbers or text. Categories, such as region; each is compared with its control, such as Placebo or Never, or else its first group.
- **Exposure (for counts)** (optional): scale measure, numbers only. Such as population or time at risk; rates are modelled.
- **Two that may work together** (optional, up to two): any measure, numbers or text. Two of the predictors above, such as arm and visit, to ask whether the effect of one depends on the other (their interaction).
- **Cluster for the standard errors** (optional): any measure, numbers or text. Cases from one cluster are alike, such as pupils in a school or people in a country. The standard errors then allow for it.
- **Fixed effects** (optional, up to three): any measure, numbers or text. Groups whose own level is taken out, such as country or year. Each group gets its own intercept, which is not listed.

Its options:

- **Kind of outcome**: “A count (Poisson)” (to start with), “A count with extra spread (negative binomial)”, “A positive, skewed amount (gamma)”, “Yes or no, coded 0 and 1 (logit)”, “Yes or no, coded 0 and 1 (probit)” or “An ordinary measure (normal)”.
- **Chart of the ratios or coefficients**: on to start with.
- **Predicted values across each measure, with 95% bands**: off to start with. For up to three predictors that are measures: what the model predicts across the range of each, with every other predictor held at its average, and a shaded 95% confidence band. Not with fixed effects.
- **Save predicted values and residuals as new variables**: off to start with. Two variables at the end of the file, for a chart, a check or another analysis: what the model says of each case, and the outcome less that.

With a weight on, it gives weighted figures, with standard errors that follow the file's strata and clusters when it has them.

### Multinomial logistic regression

*Which things predict an outcome with three or more unordered categories?*

Each outcome category is compared with a reference category; the ratios are relative risk ratios. With a survey weight the standard errors allow for the weighting and the file's strata and clusters.

What goes in its boxes:

- **Outcome (categories)** (one): nominal or ordinal measures, numbers or text.
- **Predictors that are measures** (optional, any number): ordinal or scale measures, numbers only. Numbers, such as age or a score.
- **Predictors that are groups** (optional, any number): nominal or ordinal measures, numbers or text. Categories, such as region; each is compared with its control, such as Placebo or Never, or else its first group.

Its options:

- **Reference category (empty: one such as None or Placebo, or the first)**: text.
- **Chart of the relative risk ratios**: on to start with.
- **Predicted chance of each category across each measure, with 95% bands**: off to start with. For up to three predictors that are measures: what the model predicts across the range of each, with every other predictor held at its average, and a shaded 95% confidence band. For an outcome of up to eight categories.

With a weight on, it gives weighted figures, with standard errors that follow the file's strata and clusters when it has them.

### Ordinal regression

*Which things predict an outcome whose categories are in order?*

The proportional odds model: one set of odds ratios for being in a higher category, whichever cut-point is taken. With a survey weight the standard errors allow for the weighting and the file's strata and clusters.

What goes in its boxes:

- **Outcome (ordered categories)** (one): any measure, numbers only.
- **Predictors that are measures** (optional, any number): ordinal or scale measures, numbers only. Numbers, such as age or a score.
- **Predictors that are groups** (optional, any number): nominal or ordinal measures, numbers or text. Categories, such as region; each is compared with its control, such as Placebo or Never, or else its first group.

Its options:

- **Link**: “Logit (proportional odds)” (to start with) or “Probit”.
- **Chart of the odds ratios or coefficients**: on to start with.
- **Predicted chance of each category across each measure, with 95% bands**: off to start with. For up to three predictors that are measures: what the model predicts across the range of each, with every other predictor held at its average, and a shaded 95% confidence band. For an outcome of up to eight categories.

With a weight on, it gives weighted figures, with standard errors that follow the file's strata and clusters when it has them.

### Mixed models

*Which things predict an outcome when cases come in clusters, such as pupils in schools or repeat visits?*

A multilevel model (linear, logistic, Poisson or negative binomial) with a random intercept for each cluster and, if you ask, a random slope. Reports fixed effects, with odds or rate ratios where they apply, how much the clusters differ, and the intraclass correlation.

What goes in its boxes:

- **Outcome** (one): any measure, numbers or text. A measure, a yes-or-no answer or a count.
- **Predictors that are measures** (optional, any number): ordinal or scale measures, numbers only. Numbers, such as age or a score.
- **Predictors that are groups** (optional, any number): nominal or ordinal measures, numbers or text. Categories, such as region; each is compared with its control, such as Placebo or Never, or else its first group.
- **Cluster (what the cases are grouped in)** (one): any measure, numbers or text.
- **Predictor whose effect varies between clusters** (optional): ordinal or scale measures, numbers only.
- **Two that may work together** (optional, up to two): any measure, numbers or text. Two of the predictors above, such as arm and visit, to ask whether the effect of one depends on the other (their interaction).

Its options:

- **Kind of outcome**: “What suits it” (to start with), “An ordinary measure”, “Yes or no”, “A count (Poisson)” or “A count with extra spread (negative binomial)”. What suits it is yes or no for groups, and an ordinary measure for numbers.
- **Category to predict (empty: read from the words, or the higher one)**: text.
- **Estimate by REML (the usual choice)**: on to start with. For an ordinary measure.
- **Chart of the fixed effects**: on to start with.
- **Save predicted values and residuals as new variables**: off to start with. Two variables at the end of the file, for a chart, a check or another analysis: what the model says of each case, and the outcome less that. The predicted value takes in how the case's cluster differs from the average one.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### Generalised estimating equations

*Which things predict an outcome measured several times on the same people or within clusters, on average across the population?*

Population-averaged models with robust standard errors that allow for cases in the same cluster being alike.

What goes in its boxes:

- **Outcome** (one): any measure, numbers only.
- **Predictors that are measures** (optional, any number): ordinal or scale measures, numbers only. Numbers, such as age or a score.
- **Predictors that are groups** (optional, any number): nominal or ordinal measures, numbers or text. Categories, such as region; each is compared with its control, such as Placebo or Never, or else its first group.
- **Person or cluster** (one): any measure, numbers or text.
- **Two that may work together** (optional, up to two): any measure, numbers or text. Two of the predictors above, such as arm and visit, to ask whether the effect of one depends on the other (their interaction).

Its options:

- **Kind of outcome**: “An ordinary measure” (to start with), “Yes or no, coded 0 and 1” or “A count”.
- **How a cluster's cases relate**: “All equally alike (exchangeable)” (to start with), “Unrelated (independence)” or “Nearer in order, more alike (AR 1)”.
- **Chart of the coefficients or ratios**: on to start with.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### Mediation

*Does one thing affect an outcome by way of something in between?*

The indirect effect (a × b) of X on Y through M, with a percentile bootstrap confidence interval and the Sobel test.

What goes in its boxes:

- **Cause (X)** (one): ordinal or scale measures, numbers only.
- **In between (the mediator, M)** (one): ordinal or scale measures, numbers only.
- **Outcome (Y)** (one): ordinal or scale measures, numbers only.
- **Allowing for** (optional, any number): ordinal or scale measures, numbers only.

Its options:

- **Bootstrap samples**: a number from 200 to 10000; 2000 to start with.
- **Random seed**: a number from 0 to 999999; 1 to start with.
- **Path diagram**: on to start with.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### Moderation

*Does the effect of one thing depend on the level of another?*

A regression with an interaction between the predictor and the moderator (both centred), and the predictor's effect at low, average and high levels of the moderator.

What goes in its boxes:

- **Predictor (X)** (one): ordinal or scale measures, numbers only.
- **What its effect may depend on (the moderator)** (one): any measure, numbers only.
- **Outcome (Y)** (one): ordinal or scale measures, numbers only.
- **Allowing for** (optional, any number): ordinal or scale measures, numbers only.

Its options:

- **Chart of the simple slopes**: on to start with.
- **Johnson-Neyman: the effect at every value of the moderator**: off to start with. Draws the effect of the predictor, with its 95% interval, across the whole range of a moderator that is a measure, and gives the values of the moderator where the interval leaves zero.

With a weight on, it gives weighted figures, with standard errors that follow the file's strata and clusters when it has them.

### Key drivers

*Which of several things go furthest to explain an outcome?*

Shares out what a linear regression explains among its predictors, by what each adds on average over every order they could be put in (Shapley values). A regression's own coefficients cannot say this when the predictors overlap, as ratings from one survey do. It says what goes with the outcome, not what would change it.

What goes in its boxes:

- **Outcome (a measure)** (one): ordinal or scale measures, numbers only, or a question with two answers. Such as overall satisfaction.
- **Predictors that are measures** (optional, up to 15): ordinal or scale measures, numbers only, or a question with two answers. Such as ratings of the price, the staff and the waiting time.
- **Predictors that are groups** (optional, up to 15): nominal or ordinal measures, numbers or text. Categories, such as region.

Its options:

- **Chart of the shares, with 95% intervals**: on to start with.

With a weight on, it gives weighted figures, with standard errors that follow the file's strata and clusters when it has them.

### Path model

*How do several things lead to one another, all at once?*

Fits a whole picture of what leads to what: every arrow at once, what goes by way of something else, and how well the picture fits the answers. Factors measured by several questions can take part (a structural equation model). For one thing in between, mediation is simpler.

What goes in its boxes:

- **Questions that measure a factor** (optional, up to 60): ordinal or scale measures, numbers only, or a question with two answers. Optional. For something no one question measures, such as trust. Say which factor each belongs to under Options.
- **Variables used as they are** (optional, up to 25): ordinal or scale measures, numbers only, or a question with two answers. Such as age, a score, or a yes or no question coded 0 and 1.

Its options:

- **Which items measure which factor**: the variables sorted into groups you name; one group with all of them to start with. Each factor is put on the scale of the first item that is its alone.
- **What leads to what**: for each outcome in the model, tick the variables and factors that lead to it. The arrows of the model, as you think things work. They cannot go round in a circle.
- **How to read the answers**: “Robust to answers that do not follow a bell curve (MLR)” (to start with) or “As answers that follow a bell curve (ML)”. With a survey weight on, it is always robust.
- **Cases that skipped some of the variables**: “Leave them out” (to start with) or “Count them for what they did answer”. Counting them uses every answer (full information maximum likelihood). It assumes nobody skipped a question because of what they would have answered, beyond what their other answers show. Leaving cases out assumes more.
- **What else moves the last outcomes may go together**: on to start with. For outcomes that lead to nothing further. They often share causes the model leaves out.
- **Other pairs whose errors may be related**: text. Such as q1 with q2, q4 with q5. For items that share something besides their factor, such as their wording.
- **Diagram of the model**: on to start with.
- **What would improve the fit most**: on to start with.

With a weight on, it gives weighted figures, with standard errors that follow the file's strata and clusters when it has them.

<!-- End of the analyses. -->

---

This page is licensed under [CC BY 4.0](../../LICENSE-docs), as is the rest of `docs/`.
