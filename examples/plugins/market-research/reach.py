# SPDX-License-Identifier: AGPL-3.0-or-later
"""TURF (total unduplicated reach and frequency): the few items that give the
most people at least one they want.

Every combination is considered. A branch of the search is passed over only
when it cannot win: what more items can add between them is never more than
the sum of what each would add on its own. Where that still leaves too much
to go through, the range is built one item at a time and then improved by
swaps, and the result says so."""

from heapq import heappush, heapreplace

import numpy as np
from answers import counted, listed, only_ticks, said_yes
from tally_plugin import Result, Stop

KEEP = 10                # combinations listed
MOST_STEPS = 20_000      # places in the search looked at for one size, some seconds' work
CLOSE = 1e-9


def turf(data, options):
    items, always = data["items"], data["always"]
    both = {v.name for v in items} & {v.name for v in always}
    if both:
        raise Stop(f"{listed(v.label for v in items if v.name in both)} cannot be both in the range already and an item to choose from.")
    size = int(options["size"])
    if size != options["size"]:
        raise Stop("Choose a whole number of items.")
    if size > len(items):
        raise Stop(f"There are {len(items)} items, so {size} cannot be chosen. Add more, or choose fewer.")

    said = [said_yes(v, options["counts"], "Type the ones that count under the boxes, such as 4, 5.") for v in (*items, *always)]
    given = np.array([[a is not None for a in one] for one in said]).T
    wants = np.array([[bool(a) for a in one] for one in said]).T
    ticks = all(only_ticks(v, one) for v, one in zip((*items, *always), said))
    empty = int((~given.any(axis=1)).sum())
    used = given.any(axis=1) | ticks             # in a file of ticks, a person with none was asked and wants nothing
    if not given.any():
        raise Stop("Nobody has an answer for any of these.")
    if not wants.any():
        raise Stop("Nobody wants any of these, going by the answers that count.")
    weights = np.array(data.weight or [1.0] * data.cases, dtype=float)[used]
    partly = int((~given[used]).any(axis=1).sum())
    wants = wants[used]

    # People who want the same things count together.
    kinds, which = np.unique(wants, axis=0, return_inverse=True)
    share = np.bincount(which.ravel(), weights) / weights.sum()
    free, fixed = kinds[:, :len(items)].astype(float), kinds[:, len(items):]
    left = np.where(fixed.any(axis=1), 0.0, share)
    already, often = 1 - left.sum(), float(share @ fixed.sum(axis=1))
    alone = share @ free

    sizes, every = [], True
    for k in range(1, size + 1):
        found, every = search(free, left, alone, k, every)
        sizes.append((k, *found[0]))
        best = found
    names = [v.label for v in items]
    told = [v.label for v in always]

    top = sizes[-1]
    result = Result()
    chosen = [names[i] for i in top[2]]
    more = f" with {listed(told)}" if told else ""
    result.sentence(f"{listed(chosen)}{more} {'reaches' if len(chosen) + len(told) == 1 else 'reach'} {100 * (already + top[1]):.0f}% of people: that share want at least one of them.")
    popular = sorted(range(len(names)), key=lambda i: (-alone[i], i))[:size]
    if set(popular) != set(top[2]) and size > 1:
        there = already + reached(free, left, popular)
        least = f"The {size} most popular on their own, {listed(names[i] for i in popular)},"
        if f"{100 * there:.0f}" != f"{100 * (already + top[1]):.0f}":
            result.text(f"{least} reach {100 * there:.0f}%, because more of the same people want them.")
        elif already + top[1] - there > CLOSE:
            result.text(f"{least} reach very nearly as many.")
    if not every:
        result.notice("There were too many combinations to go through them all, so these were built one item at a time and improved by swaps. A slightly better one may exist.", warn=True)
    if ticks and empty:
        result.notice(f"{counted(empty, 'person', 'people')} ticked nothing, and {'counts' if empty == 1 else 'count'} as wanting none of these. Anybody who was never asked should be left out first, with Select cases under Data.")
    elif empty:
        result.notice(f"{counted(empty, 'person has', 'people have')} no answer for any of the items, and {'is' if empty == 1 else 'are'} left out.")
    if partly and not ticks:
        result.notice(f"{counted(partly, 'person has', 'people have')} no answer for some of the items, and {'counts' if partly == 1 else 'count'} as not wanting those.")

    rows = [{"n": 0, "items": "None added", "reach": 100 * already, "often": often}] if told else []
    before = already if told else 0.0
    for k, gain, picked in sizes:
        rows.append({"n": k, "items": listed(names[i] for i in picked), "reach": 100 * (already + gain), "more": 100 * (already + gain - before), "often": often + float(alone[list(picked)].sum())})
        before = already + gain
    result.table("The best range of each size", [("n", "Items chosen", "int"), ("items", "Which", "text"), ("reach", "Reach", "pct"), ("more", "Added reach", "num1"), ("often", "Items wanted, on average", "num2")], rows,
                 [f"{counted(int(used.sum()), 'person', 'people')}.", "Reach is the share who want at least one item in the range. Added reach is in percentage points."])
    result.bar("Reach by the number of items", [str(r["n"]) for r in rows], {"Reach": [r["reach"] for r in rows]}, x_label="Items chosen", y_label="Reach (%)", suffix="%", decimals=0,
                said=f"Reach goes from {rows[0]['reach']:.0f}% to {rows[-1]['reach']:.0f}%.")
    if len(best) > 1:
        result.table(f"The best ranges of {size}" if size > 1 else "The best single items", [("items", "Which", "text"), ("reach", "Reach", "pct"), ("often", "Items wanted, on average", "num2")],
                     [{"items": listed(names[i] for i in picked), "reach": 100 * (already + gain), "often": often + float(alone[list(picked)].sum())} for gain, picked in best],
                     ["Where two reach the same share, the one with more items wanted comes first."])
    result.table("Each item on its own", [("items", "Item", "text"), ("reach", "Want it", "pct")],
                 [{"items": names[i], "reach": 100 * float(alone[i])} for i in sorted(range(len(names)), key=lambda i: (-alone[i], i))])
    result.notice("These are the best ranges for the people asked. Expect a new sample to be reached a little less, and treat ranges with nearly the same reach as equals.")
    return result


def reached(wants, left, picked):
    """The share of people reached by these items, of those the range does not reach already."""
    return float(left[wants[:, list(picked)].any(axis=1)].sum())


def search(wants, left, alone, size, thorough=True):
    """(the best ranges of this size as (reach, items), best first; whether
    every one was considered). thorough: False where a smaller size was
    already too much to go through."""
    order = np.argsort(-(left @ wants), kind="stable")
    sorted_wants, popularity = wants[:, order], alone[order]
    n = len(order)
    kept = []            # a heap: the worst of the best first
    steps = 0

    def look(start, picked, still, gained):
        nonlocal steps
        steps += 1
        if steps > MOST_STEPS:
            return False
        gains = still @ sorted_wants[:, start:]
        need = size - len(picked)
        if need == 1:
            for j, gain in enumerate(gains):
                keep(gained + float(gain), (*picked, start + j))
            return True
        for j in range(len(gains) - need + 1):
            ahead = np.sort(gains[j + 1:])[::-1][:need - 1].sum()
            if len(kept) == KEEP and gained + gains[j] + ahead < kept[0][0] - CLOSE:
                continue
            i = start + j
            if not look(i + 1, (*picked, i), still * (1 - sorted_wants[:, i]), gained + float(gains[j])):
                return False
        return True

    def keep(reach, picked):
        one = (round(reach, 12), round(float(popularity[list(picked)].sum()), 12), tuple(-i for i in picked))
        if one in kept:
            return
        if len(kept) < KEEP:
            heappush(kept, one)
        elif one > kept[0]:
            heapreplace(kept, one)

    def improve():
        """One at a time, then swaps until none helps. Each range met on the way is kept if it is good enough."""
        def score(picked):
            return round(float(left[sorted_wants[:, picked].any(axis=1)].sum()), 12), round(float(popularity[picked].sum()), 12)

        picked = []
        while len(picked) < size:
            picked.append(max((i for i in range(n) if i not in picked), key=lambda i: score([*picked, i])))
        while True:
            now = score(picked)
            keep(now[0], tuple(sorted(picked)))
            swaps = [[*picked[:a], i, *picked[a + 1:]] for a in range(size) for i in range(n) if i not in picked]
            for s in swaps:
                keep(score(s)[0], tuple(sorted(s)))
            better = max(swaps, key=score, default=picked)
            if score(better) <= now:
                return
            picked = better

    improve()            # a good range to begin with, so that more of the search can be passed over
    whole = thorough and look(0, (), left, 0.0)
    return [(reach, tuple(sorted(int(order[-i]) for i in picked))) for reach, _, picked in sorted(kept, reverse=True)], whole
