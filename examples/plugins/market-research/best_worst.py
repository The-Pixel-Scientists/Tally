# SPDX-License-Identifier: AGPL-3.0-or-later
"""MaxDiff, or best-worst scaling: counts of how often each item was picked
as best and as worst, and a logit model of the two picks. The best is picked
from all the items shown, then the worst from the rest, where an item's
chance of being worst goes by its utility turned round."""

import numpy as np
from answers import counted, listed
from logit import Z, NoAnswer, OnePerson, fit, shares
from tally_plugin import Result, Stop


def maxdiff(data, options):
    shown, best, worst = data["shown"], data["best"], data["worst"]
    asked = len(best)
    if len(worst) != asked:
        raise Stop(f"There are {counted(asked, 'variable')} for the best and {len(worst)} for the worst. Each question needs one of each.")
    if len(shown) % asked or len(shown) // asked < 3:
        raise Stop(f"{counted(len(shown), 'variable')} for the items shown cannot be shared out between {counted(asked, 'question')}. Every question needs the same number, and at least three.")
    each = len(shown) // asked

    index, names = {}, []
    def number(variable, value):
        name = variable.label_of(value).strip()
        if name not in index:
            index[name] = len(names)
            names.append(name)
        return index[name]

    seen = np.array([[-1 if v is None else number(one, v) for v in one.values] for one in shown]).T.reshape(-1, each)     # a row for each question a person was asked
    case = np.repeat(np.arange(data.cases), asked)
    codes = {}           # a pick may carry the code without its label
    for one in shown:
        for v in set(one.values) - {None}:
            codes.setdefault(v, number(one, v))
    by_place = options["picks"] == "place"
    first, last = (picked(which, seen, asked, by_place, index, codes) for which in (best, worst))

    asked_at_all = (first != -1) | (last != -1)
    whole = (seen >= 0).all(axis=1) & (np.sort(seen, axis=1)[:, 1:] != np.sort(seen, axis=1)[:, :-1]).all(axis=1)
    stray = asked_at_all & whole & ((first == -2) | (last == -2))
    if stray.sum() > 0.05 * asked_at_all.sum():
        where = np.bincount(np.flatnonzero(stray) % asked, minlength=asked).argmax() + 1
        raise Stop(f"The best or worst was not among the items shown for {counted(int(stray.sum()), 'answer')}, most of them in question {where}. "
                   + ("Check that the picks count places from 1." if by_place else "Check that the items shown are in the order of the questions, and that the picks are the items and not their places."))
    good = whole & (first >= 0) & (last >= 0) & (first != last)
    if not good.any():
        raise Stop("No question has every item shown, a best and a worst.")
    spoilt = int((asked_at_all & ~good).sum())
    seen, first, last, case = seen[good], first[good], last[good], case[good]
    who = data["person"]
    if who is not None:
        copy = data.copy or [0] * data.cases      # with a frequency weight, each copy is another person who answered the same
        people = np.array([f"case {c}" if who.values[c] is None else f"{copy[c]} = {who.values[c]}" for c in case])
    else:
        people = case
    weights = np.array(data.weight or [1.0] * data.cases, dtype=float)[case]

    here = np.unique(seen)                       # an item may be only in questions left out
    names = [names[i] for i in here]
    seen, first, last = (np.searchsorted(here, a) for a in (seen, first, last))
    k = len(names)
    times = np.bincount(seen.ravel(), minlength=k)
    weighed = np.bincount(seen.ravel(), np.repeat(weights, each), k)
    liked, disliked = np.bincount(first, weights, k) / weighed, np.bincount(last, weights, k) / weighed
    n = len(np.unique(people))

    result = Result()
    model, why = None, "some items always beat the rest, or were never set against them"
    try:
        if not compared(seen, first, last, k):
            raise NoAnswer
        model = utilities(seen, first, last, weights, people, k)
    except OnePerson:
        why = "that takes at least two people"
    except NoAnswer:
        pass
    rows = [{"item": names[i], "times": int(times[i]), "best": 100 * liked[i], "worst": 100 * disliked[i], "score": 100 * (liked[i] - disliked[i])} for i in range(k)]
    asked_of = f"{counted(n, 'person', 'people')}, {counted(len(seen), 'question')} answered."
    if model:
        u, cov = model
        for row, value, se, (share, low, high) in zip(rows, u, np.sqrt(np.diag(cov)), shares(u, cov)):
            row.update(u=value, se=se, share=100 * share, low=100 * low, high=100 * high)
        rows.sort(key=lambda r: -r["share"])
        a, z = rows[0], rows[-1]
        even = 100 / k
        result.sentence(f"{a['item']} is preferred most: if all {k} were on offer, {a['share']:.0f}% would be expected to choose it, against {even:.0f}% if people had no preference. {z['item']} is preferred least, at {z['share']:.0f}%.")
        if a["low"] <= rows[1]["high"]:
            result.text(f"{a['item']} and {rows[1]['item']} are close: their intervals overlap.")
    else:
        rows.sort(key=lambda r: -r["score"])
        a, z = rows[0], rows[-1]
        result.sentence(f"{a['item']} did best, picked as best {a['best']:.0f}% of the times it was shown and as worst {a['worst']:.0f}%. {z['item']} did worst, at {z['best']:.0f}% and {z['worst']:.0f}%.")
        result.notice(f"Shares of preference cannot be worked out: {why}. The counts still hold.", warn=True)
    if spoilt:
        result.notice(f"{counted(spoilt, 'question')} left out, for a missing pick, a missing or repeated item, or the same item as best and worst.")
    if n < 30:
        result.notice(f"Only {counted(n, 'person', 'people')} answered, so the intervals are rough.", warn=True)
    if model:
        result.table("What people prefer", [("item", "Item", "text"), ("share", "Share of preference", "pct"), ("low", "95% low", "pct"), ("high", "95% high", "pct")], rows,
                     [asked_of, "From a logit model of both picks: the share expected to choose each if all were on offer. The shares add up to 100%."])
        result.bar("Share of preference", [r["item"] for r in rows], {"Share of preference": [r["share"] for r in rows]}, horizontal=True, suffix="%", decimals=0,
                   intervals={"Share of preference": [(r["low"], r["high"]) for r in rows]}, x_label="", y_label="Share of preference (%)",
                   said=f"{listed(f'''{r['item']} {r['share']:.0f}%''' for r in rows[:3])} come first.")
    result.table("How often each was picked", [("item", "Item", "text"), ("times", "Times shown", "int"), ("best", "Picked as best", "pct"), ("worst", "Picked as worst", "pct"), ("score", "Best less worst", "num1")], rows,
                 [*([] if model else [asked_of]), "Out of the times the item was shown."])
    if model:
        result.table("The model’s utilities", [("item", "Item", "text"), ("u", "Utility", "num3"), ("se", "Std. error", "num3"), ("lo", "95% low", "num3"), ("hi", "95% high", "num3")],
                     [{**{key: r[key] for key in ("item", "u", "se")}, "lo": r["u"] - Z * r["se"], "hi": r["u"] + Z * r["se"]} for r in rows],
                     ["Utilities are measured from the average item. Standard errors allow for each person answering several questions."])
        result.notice("The model describes people as a whole. Groups who want opposite things can average out, so look at them separately with a split.")
    else:
        result.bar("Best less worst", [r["item"] for r in rows], {"Best less worst": [r["score"] for r in rows]}, horizontal=True, decimals=0, y_label="Best less worst (points)",
                   said=f"{a['item']} comes first and {z['item']} last.")
    return result


def picked(variables, seen, asked, by_place, index, codes):
    """The item picked in each question, by number: -1 where nothing was,
    -2 where it was not among those shown."""
    out = np.full(len(seen), -1)
    for q, one in enumerate(variables):
        for c, v in enumerate(one.values):
            if v is None:
                continue
            row = seen[c * asked + q]
            if by_place:
                try:
                    place = int(float(v))
                except ValueError:
                    raise Stop(f"{one.label} holds words, not places. Choose “The item itself” under the boxes.")
                out[c * asked + q] = row[place - 1] if 1 <= place <= len(row) and row[place - 1] >= 0 else -2
            else:
                found = next((i for i in (index.get(one.label_of(v).strip()), codes.get(v)) if i is not None and i in row), None)
                out[c * asked + q] = -2 if found is None else found
    return out


def compared(seen, first, last, k):
    """Whether the picks put every item both above and below the others,
    directly or through a chain of them. If not, some utility has no end."""
    above = np.zeros((k, k), dtype=bool)
    for column in seen.T:
        above[first, column] = True
        above[column, last] = True
    np.fill_diagonal(above, True)
    for _ in range(int(np.ceil(np.log2(k))) + 1):
        above = (above.astype(np.int64) @ above.astype(np.int64)) > 0
    return bool(above.all())


def utilities(seen, first, last, weights, people, k):
    """Each item's utility from the average item, and their covariance."""
    sets, each = seen.shape
    rest = seen[seen != first[:, None]].reshape(sets, each - 1)
    items = np.concatenate([seen.ravel(), rest.ravel()])
    sign = np.concatenate([np.ones(sets * each), -np.ones(sets * (each - 1))])
    x = np.zeros((len(items), k))
    x[np.arange(len(items)), items] = sign
    which = np.concatenate([np.repeat(np.arange(sets), each), sets + np.repeat(np.arange(sets), each - 1)])
    chosen = np.concatenate([(seen == first[:, None]).ravel(), (rest == last[:, None]).ravel()])
    got = fit(x[:, 1:], which, chosen, np.tile(weights, 2), np.tile(people, 2))
    centre = np.eye(k)[:, 1:] - 1 / k
    return centre @ got["b"], centre @ got["cov"] @ centre.T
