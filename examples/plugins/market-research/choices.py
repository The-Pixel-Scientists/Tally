# SPDX-License-Identifier: AGPL-3.0-or-later
"""Choice-based conjoint: people choose between options made of features, and
a conditional logit model says what each level of each feature is worth."""

import numpy as np
from answers import counted, said_yes
from logit import Z, NoAnswer, OnePerson, fit
from tally_plugin import Result, Stop


def conjoint(data, options):
    who, question, features, price = data["person"], data["question"], data["features"], data["price"]
    taken = said_yes(data["chosen"], box="It should say yes or 1 for the option picked, and no or 0 for the rest.")

    # The rows of one question stand together.
    # With a frequency weight, each copy of a case is another person who answered the same.
    copy = data.copy or [0] * data.cases
    order = sorted((c for c in range(data.cases) if who.values[c] is not None and question.values[c] is not None), key=lambda c: (str(who.values[c]), copy[c], str(question.values[c])))
    asked, before = [], None
    for c in order:
        key = (who.values[c], copy[c], question.values[c])
        if key != before:
            asked.append([])
            before = key
        asked[-1].append(c)

    blank = [all(f.values[c] is None for f in features) and (price is None or price.values[c] is None) for c in range(data.cases)]
    gaps = [not blank[c] and (any(f.values[c] is None for f in features) or (price is not None and price.values[c] is None)) for c in range(data.cases)]
    used, unpicked, broken = [], 0, 0
    for rows in asked:
        picks = sum(bool(taken[c]) for c in rows)
        if picks == 0:
            unpicked += 1
        elif picks > 1 or len(rows) < 2 or any(gaps[c] for c in rows) or sum(blank[c] for c in rows) > 1:
            broken += 1
        else:
            used.append(rows)
    if not used:
        raise Stop("No question has two or more options with exactly one chosen. Each row should be one option, with who was asked, which question it was, and whether it was chosen.")
    if broken > len(asked) / 4:
        raise Stop(f"{counted(broken, 'question')} of {len(asked):,} do not have two or more complete options with one chosen. Check the boxes for who answered and which question: together they should name one question put to one person.")

    rows = np.array([c for one in used for c in one])
    sets = np.repeat(np.arange(len(used)), [len(one) for one in used])
    chosen = np.array([bool(taken[c]) for c in rows])
    empty = np.array([blank[c] for c in rows])
    heads = np.array([one[0] for one in used])
    weights = np.array(data.weight or [1.0] * data.cases, dtype=float)[heads]
    _, people = np.unique([f"{copy[c]} {who.values[c]}" for c in heads], return_inverse=True)
    row_weight = weights[sets]

    columns, blocks = [], []                     # blocks: (feature, its levels, where its columns start)
    seen = {}
    for f in features:
        values = [f.values[c] for c in rows]
        levels = sorted({v for v in values if v is not None})
        if len(levels) < 2:
            raise Stop(f"{f.label} has the same level in every option, so its part in the choice cannot be told.")
        if len(levels) > 30:
            raise Stop(f"{f.label} has {len(levels)} levels, and this takes up to 30. An amount goes under Price.")
        place = {v: i for i, v in enumerate(levels)}
        at = np.array([-1 if v is None else place[v] for v in values])
        times = np.bincount(at[at >= 0], minlength=len(levels))
        weighed = np.bincount(at[at >= 0], row_weight[at >= 0], len(levels))
        won = np.bincount(at[(at >= 0) & chosen], row_weight[(at >= 0) & chosen], len(levels))
        never = [f.label_of(v) for v, w in zip(levels, won) if w == 0]
        if never:
            raise Stop(f"Nobody chose an option with {never[0]} as its {f.label}, so there is no end to how little it is worth. Combine it with another level, or leave out the questions that show it.")
        seen[f.name] = (times, 100 * won / weighed)
        blocks.append((f, levels, len(columns)))
        columns += [(at == i).astype(float) - (at == len(levels) - 1) for i in range(len(levels) - 1)]       # measured from the average level
    if price is not None:
        amounts = np.array([np.nan if price.values[c] is None else price.values[c] for c in rows], dtype=float)
        low, high, middle = np.nanmin(amounts), np.nanmax(amounts), np.nanmean(amounts)
        if low == high:
            raise Stop(f"{price.label} is the same in every option, so its part in the choice cannot be told.")
        spread = high - low
        columns.append(np.where(np.isnan(amounts), 0.0, (amounts - middle) / spread))
    if empty.any():
        columns.append(empty.astype(float))
    try:
        got = fit(np.column_stack(columns), sets, chosen, weights, people)
    except OnePerson:
        raise Stop("Only one person's choices can be used, and it takes at least two to say how sure any of this is.")
    except NoAnswer:
        raise Stop("The choices do not settle what each feature is worth. Two features may always go together, or one level may always win. Try fewer features, or combine levels.")
    b, cov = got["b"], got["cov"]

    slope = slope_se = None
    if price is not None:
        at_price = len(b) - 1 - int(empty.any())
        slope, slope_se = b[at_price] / spread, np.sqrt(cov[at_price, at_price]) / spread
    in_money = slope is not None and slope + Z * slope_se < 0

    table, ranges = [], []
    for f, levels, start in blocks:
        k = len(levels)
        full = np.zeros((k, len(b)))
        full[:k - 1, start:start + k - 1] = np.eye(k - 1)
        full[k - 1, start:start + k - 1] = -1
        worth, se = full @ b, np.sqrt(np.einsum("ij,jk,ik->i", full, cov, full))
        ranges.append((f.label, float(worth.max() - worth.min()), f.label_of(levels[int(worth.argmax())])))
        for i, v in enumerate(levels):
            row = {"feature": f.label, "level": f.label_of(v), "times": int(seen[f.name][0][i]), "won": seen[f.name][1][i], "worth": worth[i], "se": se[i], "low": worth[i] - Z * se[i], "high": worth[i] + Z * se[i]}
            if in_money:
                money = -worth[i] / slope
                turn = -full[i] / slope
                turn[at_price] += worth[i] / slope**2 / spread
                m = np.sqrt(max(0.0, turn @ cov @ turn))
                row.update(money=money, money_low=money - Z * m, money_high=money + Z * m)
            table.append(row)
    if price is not None:
        ranges.append((price.label, abs(slope) * spread, None))
    if empty.any():
        u, se = b[-1], np.sqrt(cov[-1, -1])
        table.append({"feature": "None of these", "level": "", "times": int(empty.sum()), "won": 100 * row_weight[empty & chosen].sum() / row_weight[empty].sum(), "worth": u, "se": se, "low": u - Z * se, "high": u + Z * se})
    total = sum(r[1] for r in ranges)
    if total < 1e-9:
        raise Stop("People chose every level as often as any other, so nothing here says what counts.")
    matters = sorted(({"feature": name, "share": 100 * r / total, "liked": top} for name, r, top in ranges), key=lambda r: -r["share"])

    result = Result()
    first = matters[0]
    liked = f", and {first['liked']} is its best-liked level" if first["liked"] else (", and people prefer to pay less" if slope < 0 else ", and people chose the dearer options")
    result.sentence(f"{first['feature']} counts most in what people choose, with {first['share']:.0f}% of the importance{liked}.")
    if slope is not None and not in_money:
        result.notice(f"People were not clearly put off by a higher {price.label}, so nothing is given as an amount of money.", warn=True)
    if unpicked:
        result.notice(f"{counted(unpicked, 'question')} left out because nothing was chosen.")
    if broken:
        result.notice(f"{counted(broken, 'question')} left out for a missing feature, more than one choice or a single option.")
    if got["people"] < 30:
        result.notice(f"Only {counted(got['people'], 'person', 'people')} answered, so the intervals are rough.", warn=True)
    result.table("How much each feature counts", [("feature", "Feature", "text"), ("share", "Importance", "pct"), ("liked", "Best-liked level", "text")], [{**r, "liked": r["liked"] or ""} for r in matters],
                 ["Importance is the gap between a feature’s best and worst level, as a share of all the gaps. It depends on the levels shown: a wider range of prices makes price count for more."])
    result.bar("How much each feature counts", [r["feature"] for r in matters], {"Importance": [r["share"] for r in matters]}, horizontal=True, suffix="%", decimals=0, y_label="Importance (%)",
               said=f"{first['feature']} counts for {first['share']:.0f}%.")
    result.table("What each level is worth", [("feature", "Feature", "text"), ("level", "Level", "text"), ("worth", "Worth", "num2"), ("low", "95% low", "num2"), ("high", "95% high", "num2"), ("won", "Chosen when shown", "pct"), ("times", "Times shown", "int")], table,
                 ["Worth is measured from the feature’s average level: above nought makes an option more likely to be chosen."
                  + (" None of these is measured from an average option" + (" at the average price." if price is not None else ".") if empty.any() else ""), "The intervals allow for each person answering several questions."])
    levels = [r for r in table if r["level"]]
    result.forest("What each level is worth", [(f"{r['feature']}: {r['level']}", r["worth"], r["low"], r["high"]) for r in levels], x_label="Worth, from the feature’s average level",
                  said=f"{max(levels, key=lambda r: r['worth'])['level']} is worth most and {min(levels, key=lambda r: r['worth'])['level']} least.")
    if in_money:
        result.table(f"What each level is worth in {price.label}", [("feature", "Feature", "text"), ("level", "Level", "text"), ("money", price.label, "num2"), ("money_low", "95% low", "num2"), ("money_high", "95% high", "num2")], [r for r in table if "money" in r],
                     ["The change in price that would make up for the level, measured from the feature’s average level. The difference between two levels is what one is worth over the other."])
    summary = {"people": got["people"], "questions": len(used), "loglik": got["loglik"], "r2": 1 - got["loglik"] / got["chance"], "right": 100 * got["right"]}
    if slope is not None:
        summary.update(slope=slope, slope_se=slope_se)
    result.table("The model", [("people", "People", "int"), ("questions", "Questions", "int"), *([("slope", f"{price.label}, for each 1 more", "num4"), ("slope_se", "Std. error", "num4")] if slope is not None else []),
                               ("loglik", "Log-likelihood", "num1"), ("r2", "McFadden’s R²", "num3"), ("right", "Choices it gets right", "pct")], [summary])
    result.notice("The model describes people as a whole. Groups who want opposite things can average out, so look at them separately with a split.")
    return result
