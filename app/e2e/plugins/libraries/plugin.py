# SPDX-License-Identifier: AGPL-3.0-or-later
"""The slope of one line from each library a plugin may ask for, for
e2e/plugins-libraries.spec.ts: they load in the sealed room, and agree."""

import numpy
import statsmodels.api
from scipy import stats
from sklearn.linear_model import LinearRegression
from tally_plugin import Result


def slopes(data, options):
    frame = data.frame().dropna()
    y, x = frame.iloc[:, 0], frame.iloc[:, 1]
    found = {
        "numpy": numpy.polyfit(x, y, 1)[0],
        "pandas": y.cov(x) / x.var(),
        "scipy": stats.linregress(x, y).slope,
        "scikit-learn": LinearRegression().fit(frame.iloc[:, [1]], y).coef_[0],
        "statsmodels": statsmodels.api.OLS(y, statsmodels.api.add_constant(x)).fit().params.iloc[1],
    }
    agree = max(found.values()) - min(found.values()) < 1e-9 * max(abs(v) for v in found.values())
    result = Result()
    result.sentence(f"{len(found)} libraries {'agree' if agree else 'do not agree'} on the slope.")
    result.table("Slopes", [("library", "Library", "text"), ("slope", "Slope", "num4")], [{"library": k, "slope": v} for k, v in found.items()])
    return result
