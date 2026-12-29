# Time series

Time series is for one measure taken again and again over time: how it depends on its own past, its trend and season, and forecasts of what comes next.

The rest of this guide is in the [index](README.md).

## Method notes

- How many at a time takes a row for each member, case or tenancy, and not one for each period. What ended on a day is not counted at the end of that day. Counting stops at the last date in the file that is not still to come, and the result says which that is. Turnover is how many ended as a share of the average of the start and the end, for whole years with ten or more on average.
- For the rest, each case is one period. Give the variable that holds the time order. Without one, the cases are taken in the order they are in the file, and the result says so.
- Where the file has a row for each sale, visit or call, add them up first: Tally offers it when you ask, by the day, the week or the month, whichever gives a series worth having. To choose for yourself, use Change, Summarise by group into a new file, choose the date and say what the dates go by. A day with no sale is 0, but a day of the week that never has one is a day you are shut, and gets no row.
- Autocorrelation gives the ACF, the PACF and the Ljung-Box test, checked against R's `acf`, `pacf` and `Box.test`.
- Decomposition is the classical moving-average method, additive or multiplicative, checked against `decompose`.
- Exponential smoothing fits models with statsmodels: level only, Holt's trend, a damped trend, and Holt-Winters with an adding or multiplying season. "Choose for me" fits them all and keeps the one with the lowest AIC. It has no R figures to compare with, so its tests check the choice it makes.
- ARIMA, seasonal or not, is fitted by exact maximum likelihood. Coefficients, standard errors, log likelihood and forecasts with their standard errors are checked against `arima(method = "ML")`.
- A control chart tells a real change from the ups and downs that any figure has. Its limits are three standard deviations either side of the average, from the average gap between one figure and the next (XmR), or from a count (c), a share (p) or a rate (u). Choose what the counts are out of, such as patients or bed days, and Tally judges which of the last two fits. Where shares or rates vary more than chance alone would have them, their limits are widened to match (Laney's p′ and u′).
- It points out four things: a figure outside the limits; eight in a row on one side of the average (you can set from 6 to 12); six rises or falls in a row; and two of three close to the same limit. Even with nothing going on, about 1 chart in 8 of 24 points shows one of these, so take one as a reason to ask and not as proof.
- Where one lasting change is all there was, it says about when it came and what the average was before and since. The date is where the running sum of the gaps from the average is furthest from nought, which is nearer the mark than the start of a run. A figure that climbs or falls the whole way is said to do that: a control chart is for one that should hold steady.
- When something was done differently, press "Work out new limits from" below the result, or give the period it began under that name in the options, and the time before and the time after are each judged by their own limits.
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

- **Periods in a season**: a number from 0 to 366. Such as 12 for months, 7 for days, 24 for hours, or 0 for none. Left empty, it goes by the time order.
- **Season**: “Adds to the trend (the same swing every year)” (to start with) or “Multiplies the trend (a bigger swing when the level is higher)”.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### Exponential smoothing

*What will a series do next, going by its level, trend and season?*

What goes in its boxes:

- **The series (one value for each period)** (one): ordinal or scale measures, numbers only.
- **Time order (a date or a period number)** (optional): any measure. Left empty, the file's current order is used.

Its options:

- **Model**: “Choose for me (lowest AIC)” (to start with), “Level only (simple)”, “Level and trend (Holt)”, “Level and damped trend”, “Level, trend and adding season (Holt-Winters)” or “Level, trend and multiplying season (Holt-Winters)”.
- **Periods in a season**: a number from 0 to 366. Such as 12 for months, 7 for days, 24 for hours, or 0 for none. Left empty, it goes by the time order.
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
- **Periods in a season**: a number from 0 to 366. Such as 12 for months, 7 for days, 24 for hours, or 0 for none. Left empty, it goes by the time order.
- **Periods to forecast**: a number from 1 to 120; 12 to start with.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### How many at a time

*How many were there at the end of each month or year, and how many came and went?*

Counts how many there were at the end of each month, quarter or year from the day each began and the day it ended: members, staff, open cases, tenancies. One table has how many there were at the start, how many began, how many ended and how many there were at the end. Over a year it gives the turnover too: those that ended as a share of the average number.

What goes in its boxes:

- **The day each began** (one): any measure. Such as the day a member joined, a case was opened or a tenancy started.
- **The day each ended** (optional): any measure. Such as the day they left or it was closed. Empty for the ones that have not ended.
- **Side by side for each** (optional): nominal or ordinal measures, numbers or text.

Its options:

- **Count at the end of each**: “What suits the dates” (to start with), “Day”, “Week”, “Month”, “Quarter” or “Year”.
- **Chart**: on to start with.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

### Control chart

*Has it really changed, or is it only going up and down as it always has?*

Limits three standard deviations either side of the average, from the gaps between neighbouring figures (XmR), or from a count, a share or a rate. Where shares or rates vary more than chance alone would have them, their limits are widened to match (Laney).

What goes in its boxes:

- **The series (one value for each period)** (one): ordinal or scale measures, numbers only.
- **Time order (a date or a period number)** (optional): any measure. Left empty, the file's current order is used.
- **Out of how many** (optional): any measure, numbers only. Such as patients seen, items checked or bed days, where the series is a count of some of them.

Its options:

- **Kind of chart**: “Judge by the variables” (to start with), “Individual figures (XmR chart)”, “Counts (c chart)”, “Shares (p chart)” or “Rates (u chart)”.
- **Work out new limits from**: text. A period as the chart has it, such as one when something was done differently. Put a semicolon between two.
- **Work out the limits from the first so many points (0 for all)**: a number from 0 to 1000; 0 to start with.
- **Points in a row on one side of the average that count as a change**: a number from 6 to 12; 8 to start with.

It has no accepted weighted form, so with a weight on it runs unweighted and says so on the result.

<!-- End of the analyses. -->

---

This page is licensed under [CC BY 4.0](../../LICENSE-docs), as is the rest of `docs/`.
