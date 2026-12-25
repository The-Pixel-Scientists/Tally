# Time series

Time series is for one measure taken again and again over time: how it depends on its own past, its trend and season, and forecasts of what comes next.

The rest of this guide is in the [index](README.md).

## Method notes

- Each case is one period. Give the variable that holds the time order. Without one, the cases are taken in the order they are in the file, and the result says so.
- Autocorrelation gives the ACF, the PACF and the Ljung-Box test, checked against R's `acf`, `pacf` and `Box.test`.
- Decomposition is the classical moving-average method, additive or multiplicative, checked against `decompose`.
- Exponential smoothing fits models with statsmodels: level only, Holt's trend, a damped trend, and Holt-Winters with an adding or multiplying season. "Choose for me" fits them all and keeps the one with the lowest AIC. It has no R figures to compare with, so its tests check the choice it makes.
- ARIMA, seasonal or not, is fitted by exact maximum likelihood. Coefficients, standard errors, log likelihood and forecasts with their standard errors are checked against `arima(method = "ML")`.
- With a weight on, these run unweighted and say so.

## The analyses

<!-- The analyses: written by engine/scripts/family_guides.py from the catalogue. Edit the analyses, not this. -->

### Autocorrelations

*Is each value related to the ones before it?*

What goes in its boxes:

- **The series (one value for each period)** (one): ordinal or scale measures, numbers only.
- **Time order (a date or a period number)** (optional): any measure. Left empty, the file's current order is used.

Its options:

- **Number of lags**: a number from 1 to 200; 16 to start with.
- **Difference the series first (take out a trend)**: off to start with.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### Seasonal decomposition

*What are the trend and the seasonal pattern in a series?*

Classical decomposition by moving averages into trend, season and what is left over.

What goes in its boxes:

- **The series (one value for each period)** (one): ordinal or scale measures, numbers only.
- **Time order (a date or a period number)** (optional): any measure. Left empty, the file's current order is used.

Its options:

- **Periods in a season (12 for months, 4 for quarters, 7 for days, 24 for hours; 0 or 1 for none)**: a number from 0 to 366; 12 to start with.
- **Season**: “Adds to the trend (the same swing every year)” (to start with) or “Multiplies the trend (a bigger swing when the level is higher)”.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### Exponential smoothing

*What will a series do next, going by its level, trend and season?*

What goes in its boxes:

- **The series (one value for each period)** (one): ordinal or scale measures, numbers only.
- **Time order (a date or a period number)** (optional): any measure. Left empty, the file's current order is used.

Its options:

- **Model**: “Choose for me (lowest AIC)” (to start with), “Level only (simple)”, “Level and trend (Holt)”, “Level and damped trend”, “Level, trend and adding season (Holt-Winters)” or “Level, trend and multiplying season (Holt-Winters)”.
- **Periods in a season (12 for months, 4 for quarters, 7 for days, 24 for hours; 0 or 1 for none)**: a number from 0 to 366; 12 to start with.
- **Periods to forecast**: a number from 1 to 120; 12 to start with.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### ARIMA

*What will a series do next, going by how each value depends on the ones before?*

An ARIMA(p, d, q) model, with a seasonal part if you ask, fitted by maximum likelihood, with forecasts and their intervals.

What goes in its boxes:

- **The series (one value for each period)** (one): ordinal or scale measures, numbers only.
- **Time order (a date or a period number)** (optional): any measure. Left empty, the file's current order is used.

Its options:

- **Autoregressive terms (p)**: a number from 0 to 10; 1 to start with.
- **Differences (d)**: a number from 0 to 3; 0 to start with.
- **Moving-average terms (q)**: a number from 0 to 10; 0 to start with.
- **Seasonal autoregressive terms (P)**: a number from 0 to 4; 0 to start with.
- **Seasonal differences (D)**: a number from 0 to 2; 0 to start with.
- **Seasonal moving-average terms (Q)**: a number from 0 to 4; 0 to start with.
- **Periods in a season (12 for months, 4 for quarters, 7 for days, 24 for hours; 0 or 1 for none)**: a number from 0 to 366; 12 to start with.
- **Periods to forecast**: a number from 1 to 120; 12 to start with.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

<!-- End of the analyses. -->

---

This page is licensed under [CC BY 4.0](../../LICENSE-docs), as is the rest of `docs/`.
