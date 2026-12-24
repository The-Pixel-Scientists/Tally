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


def to_hide(counts, lines: list, few: float, also=None, unseen=None) -> np.ndarray:
    """The numbers to hide: those from 1 to just under few, and whatever
    would give one away. counts: every number and total; lines: for each
    total, the places of its parts and then its own; also: some to hide
    whatever they are; unseen: some that are in the totals and never shown,
    which need no hiding of their own (their place in the answer is True)."""
    counts, lines = np.asarray(counts, dtype="float64"), [np.asarray(line) for line in lines]
    hide = (counts > 0) & (counts < few)
    if also is not None:
        hide |= also
    seen = np.ones(len(counts), dtype=bool) if unseen is None else ~unseen
    hide &= seen
    totals = {int(line[-1]) for line in lines}
    held = [[line for line in lines if i in line] for i in range(len(counts))] if hide.any() else []

    def next_in(line) -> int | None:
        """The smallest number left in a line: a nought or a total only when there is nothing else."""
        left = [int(i) for i in line if not hide[i]]
        return min(left, key=lambda i: (i in totals, counts[i] == 0, counts[i], i)) if left else None

    while hide.any():
        more = set()
        hide |= ~seen
        for i in np.flatnonzero(worked_out(lines, hide) & seen):
            choices = [(int(hide[line].sum()), next_in(line)) for line in held[i]]
            choices = [c for c in choices if c[1] is not None]
            if choices:
                more.add(min(choices, key=lambda c: (c[1] in totals, c[0], counts[c[1]]))[1])
        if not more:                    # hidden numbers that add up to a few between them are as good as shown
            for line in lines:
                mine = line[:-1][hide[line[:-1]]]
                left = [i for i in line[:-1] if not hide[i] and counts[i] > 0]
                if seen[mine].any() and not hide[line[-1]] and counts[mine].sum() < few and left:
                    more.add(int(min(left, key=lambda i: (counts[i], i))))
        if not more:
            break
        hide[list(more)] = True
    return hide | ~seen


def two_way(counts: np.ndarray) -> tuple[np.ndarray, list]:
    """A table of counts with its totals on the edges, laid flat, and its lines."""
    R, C = counts.shape
    whole = np.zeros((R + 1, C + 1))
    whole[:R, :C] = counts
    whole[:R, C], whole[R, :] = counts.sum(axis=1), whole[:R].sum(axis=0)
    whole[R, C] = counts.sum()
    at = np.arange((R + 1) * (C + 1)).reshape(R + 1, C + 1)
    return whole, [*at, *at.T]


def hidden_in(counts: np.ndarray, few: float, totals=None, across=None, unseen_last=False) -> np.ndarray:
    """What to hide in a table of counts, with its totals in the last row
    and column. totals: columns whose total is hidden in another table;
    across: rows whose total is. unseen_last: the last column of counts is in
    the totals and is not shown."""
    whole, lines = two_way(counts)
    also, unseen = None, None
    if unseen_last:
        unseen = np.zeros(whole.shape, dtype=bool)
        unseen[:, -2] = True
        unseen = unseen.ravel()
    if totals is not None or across is not None:
        also = np.zeros(whole.shape, dtype=bool)
        if totals is not None:
            also[-1, :] |= totals
        if across is not None:
            also[:, -1] |= across
        also = also.ravel()
    return to_hide(whole.ravel(), lines, few, also, unseen).reshape(whole.shape)


def hidden_in_banner(counts: dict, few: float) -> dict:
    """What to hide in the tables of one banner. counts: by (row question,
    column question), the counts of each, with a last column for the cases
    that did not answer the column question, who are in the total beside the
    tables and in no column. Tables of one row
    question share its totals across, and tables of one column question its
    totals down, so one of those hidden in any is hidden in all."""
    out = {k: hidden_in(c, few, unseen_last=True) for k, c in counts.items()}
    while True:
        across = {r: np.logical_or.reduce([v[:, -1] for k, v in out.items() if k[0] == r]) for r, _ in counts}
        down = {c: np.logical_or.reduce([v[-1, :-1] for k, v in out.items() if k[1] == c]) for _, c in counts}
        again = {k: hidden_in(counts[k], few, np.append(down[k[1]], False), across[k[0]], unseen_last=True) | v for k, v in out.items()}
        if all((again[k] == v).all() for k, v in out.items()):
            return out
        out = again


def note(few: float) -> str:
    return f"{STAR} Hidden: a count of fewer than {few:g} cases, or a figure that would give one away."
