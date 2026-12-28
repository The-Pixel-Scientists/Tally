# Time to event

Time to event covers data where what matters is how long until something happens, and some cases are still going when last seen.

The rest of this guide is in the [index](README.md).

## Method notes

- Kaplan-Meier curves use Greenwood's standard errors with log-log confidence limits. They give the median survival time with its interval and the restricted mean. Groups are compared by the log-rank test. All of this is checked against R's survival package (`survfit(conf.type = "log-log")` and `survdiff`).
- Cox regression gives hazard ratios with intervals, the likelihood ratio and Wald tests, and the concordance. Ties are handled by Efron's method, checked against `coxph`. The concordance compares every pair of cases, however many there are.
- With a weight on, these run unweighted and say so.

## The analyses

<!-- The analyses: written by engine/scripts/family_guides.py from the catalogue. Edit the analyses, not this. -->

### Kaplan-Meier survival

*How long until an event happens, and does that differ between groups?*

Survival curves that allow for cases still going when last seen (censored), with median survival times and the log-rank test between groups.

What goes in its boxes:

- **Time (to the event, or to when the case was last seen)** (one): ordinal or scale measures, numbers only.
- **Whether the event happened** (one): any measure, numbers or text.
- **Groups to compare** (optional): any measure, numbers or text.

Its options:

- **Value that means it happened (empty: read from the words, or the higher one)**: text.
- **Survival curves**: on to start with.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### Cox regression

*Which things make an event happen sooner or later?*

The proportional hazards model: a hazard ratio for each predictor, allowing for cases still going when last seen. Ties are handled by Efron's method.

What goes in its boxes:

- **Time (to the event, or to when the case was last seen)** (one): ordinal or scale measures, numbers only.
- **Whether the event happened** (one): any measure, numbers or text.
- **Predictors that are measures** (optional, any number): ordinal or scale measures, numbers only.
- **Predictors that are groups** (optional, any number): nominal or ordinal measures, numbers or text.
- **Two of the predictors that may work together** (optional, up to two): any measure, numbers or text. Two that are among the predictors already, such as arm and visit. The model then asks whether the effect of one depends on the other (their interaction).

Its options:

- **Value that means it happened (empty: read from the words, or the higher one)**: text.
- **Chart of the hazard ratios**: on to start with.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

<!-- End of the analyses. -->

---

This page is licensed under [CC BY 4.0](../../LICENSE-docs), as is the rest of `docs/`.
