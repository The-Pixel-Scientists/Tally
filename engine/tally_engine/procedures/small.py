"""Hiding small numbers in a table that others will see: a count of a few
people can point to one of them.

A count below the threshold is hidden, and so are its percentages. That is
not enough when the totals are shown, because the one number missing from a
row is what the others leave of its total. So more are hidden, the smallest
first, until no hidden number can be worked out from what is left."""

from __future__ import annotations

import numpy as np

from . import Opt

STAR = "*"                      # what stands in a hidden number's place
HIDE = Opt("hide", "Hide counts of fewer than (cases)", "number", None, min=2, max=100,
           hint="For a table others will see: 5 or 10 is usual. More is hidden where a hidden count could be worked out from the totals")


def worked_out(lines: list[np.ndarray], hide: np.ndarray) -> np.ndarray:
    """Which hidden numbers the totals still give away. Each line is some
    numbers and, last, their total; what is known of the hidden ones is one
    equation for each line. One of them is given away when it is the same in
    every solution, so when it has no part in what the equations leave free."""
    at = np.flatnonzero(hide)
    out = np.zeros(len(hide), dtype=bool)
    if not len(at):
        return out
    place = np.full(len(hide), -1)
    place[at] = np.arange(len(at))
    rows = []
    for line in lines:
        mine = line[hide[line]]
        if len(mine):
            row = np.zeros(len(at))
            row[place[mine]] = 1.0
            if hide[line[-1]]:
                row[place[line[-1]]] = -1.0
            rows.append(row)
    if not rows:
        return out
    _, s, vt = np.linalg.svd(np.array(rows), full_matrices=True)
    free = vt[int((s > 1e-9).sum()):]
    out[at] = (free ** 2).sum(axis=0) < 1e-12 if len(free) else True
    return out


def to_hide(counts, lines: list, few: float, also=None) -> np.ndarray:
    """The numbers to hide: those from 1 to just under few, and whatever
    would give one away. counts: every number and total; lines: for each
    total, the places of its parts and then its own; also: some to hide
    whatever they are."""
    counts, lines = np.asarray(counts, dtype="float64"), [np.asarray(line) for line in lines]
    hide = (counts > 0) & (counts < few)
    if also is not None:
        hide |= also
    totals = {int(line[-1]) for line in lines}
    held = [[line for line in lines if i in line] for i in range(len(counts))] if hide.any() else []

    def next_in(line) -> int | None:
        """The smallest number left in a line: a nought or a total only when there is nothing else."""
        left = [int(i) for i in line if not hide[i]]
        return min(left, key=lambda i: (i in totals, counts[i] == 0, counts[i], i)) if left else None

    while hide.any():
        more = set()
        for i in np.flatnonzero(worked_out(lines, hide)):
            choices = [(int(hide[line].sum()), next_in(line)) for line in held[i]]
            choices = [c for c in choices if c[1] is not None]
            if choices:
                more.add(min(choices, key=lambda c: (c[1] in totals, c[0], counts[c[1]]))[1])
        if not more:                    # hidden numbers that add up to a few between them are as good as shown
            for line in lines:
                mine = line[:-1][hide[line[:-1]]]
                left = [i for i in line[:-1] if not hide[i] and counts[i] > 0]
                if len(mine) and not hide[line[-1]] and counts[mine].sum() < few and left:
                    more.add(int(min(left, key=lambda i: (counts[i], i))))
        if not more:
            break
        hide[list(more)] = True
    return hide


def two_way(counts: np.ndarray) -> tuple[np.ndarray, list]:
    """A table of counts with its totals on the edges, laid flat, and its lines."""
    R, C = counts.shape
    whole = np.zeros((R + 1, C + 1))
    whole[:R, :C] = counts
    whole[:R, C], whole[R, :] = counts.sum(axis=1), whole[:R].sum(axis=0)
    whole[R, C] = counts.sum()
    at = np.arange((R + 1) * (C + 1)).reshape(R + 1, C + 1)
    return whole, [*at, *at.T]


def hidden_in(counts: np.ndarray, few: float, totals=None) -> np.ndarray:
    """What to hide in a table of counts, with its totals in the last row
    and column. totals: columns whose total is hidden in another table."""
    whole, lines = two_way(counts)
    also = None
    if totals is not None:
        also = np.zeros(whole.shape, dtype=bool)
        also[-1, :] = totals
        also = also.ravel()
    return to_hide(whole.ravel(), lines, few, also).reshape(whole.shape)


def note(few: float) -> str:
    return f"{STAR} Hidden: a count of fewer than {few:g} cases, or a figure that would give one away."
