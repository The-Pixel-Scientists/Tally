# SPDX-License-Identifier: AGPL-3.0-or-later
"""How evenly an amount is shared out: a worked example of a Tally plugin.
docs/PLUGINS.md goes through it line by line."""

from tally_plugin import Result, Stop


def gini(data, options):
    amount = data["amount"]
    weights = data.weight or [1.0] * data.cases
    if min(amount.values) < 0:
        raise Stop(f"{amount.label} has values below nought, and a Gini coefficient needs amounts of nought or more.")
    if not sum(amount.values):
        raise Stop(f"{amount.label} is nought for every case, so there is nothing to share out.")

    # The Lorenz curve: the share of cases, lowest amounts first, against the share of the total they hold.
    cases = held = 0.0
    curve = [(0.0, 0.0)]
    for value, weight in sorted(zip(amount.values, weights)):
        cases += weight
        held += weight * value
        curve.append((cases, held))
    curve = [(c / cases, h / held) for c, h in curve]

    # Twice the area between the curve and the line of equal shares.
    coefficient = 1 - sum((x1 - x0) * (y0 + y1) for (x0, y0), (x1, y1) in zip(curve, curve[1:]))
    top = int(options["top"])
    share = 100 * (1 - height_at(curve, 1 - top / 100))

    result = Result()
    result.sentence(f"{amount.label} has a Gini coefficient of {coefficient:.2f}, where 0 is an equal share for every case. The top {top}% of cases hold {share:.0f}% of the total.")
    result.table(
        "How evenly it is shared out",
        [("n", "N", "int"), ("gini", "Gini coefficient", "num"), ("top", f"Share held by the top {top}%", "pct")],
        [{"n": data.cases, "gini": coefficient, "top": share}],
    )
    if options["curve"]:
        steps = [i / 50 for i in range(51)]
        result.line(
            "Lorenz curve",
            [100 * s for s in steps],
            {amount.label: [100 * height_at(curve, s) for s in steps], "Equal shares": [100 * s for s in steps]},
            x_label="Cases, lowest first (%)",
            y_label="Share of the total (%)",
            suffix="%",
            decimals=0,
            said=f"The lower half of cases hold {100 * height_at(curve, 0.5):.0f}% of the total.",
        )
    return result


def height_at(curve, x):
    """How high the curve stands at x, in a straight line between its points."""
    for (x0, y0), (x1, y1) in zip(curve, curve[1:]):
        if x <= x1:
            return y1 if x1 == x0 else y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return curve[-1][1]
