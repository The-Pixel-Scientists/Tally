"""Which variables were only for some of the cases: minutes to treatment,
where Treated is Yes. A gap there is no answer that went missing."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .datasets import code_key

BEFORE, AFTER = 40, 5           # how far off the variable that decides is looked for: a question is put after the one that leads to it
FEW = 10                        # cases on either side, below which it may be chance
MOST_KINDS = 12


@dataclass(frozen=True)
class Only:
    """by: the variable that decides. where: its answers, as they are said,
    for which there is a figure. spared: the cases it did not apply to."""
    by: str
    said: str
    where: tuple[str, ...]
    spared: int

    def __str__(self) -> str:
        return f"{self.said} is {' or '.join(self.where)}"


def only_where(read: Callable[[list[str]], pd.DataFrame], variables: dict[str, dict], names: Iterable[str]) -> dict[str, Only]:
    """{name: Only} of the names that an answer to another variable decides:
    nearly all the cases that gave it have a figure, and none of the others.
    read gives a frame of the variables asked for, with missing codes blank."""
    order, told, beside = list(variables), {}, {}
    may = {n for n in order if variables[n]["type"] in ("text", "number") and 2 <= (variables[n].get("stats") or {}).get("distinct", 0) <= MOST_KINDS}
    for name in dict.fromkeys(names):
        at = order.index(name)
        if near := [n for n in [*reversed(order[max(0, at - BEFORE):at]), *order[at + 1:at + 1 + AFTER]] if n in may]:
            beside[name] = near
    if not beside:
        return told
    frame = read(list(dict.fromkeys([*beside, *(n for near in beside.values() for n in near)])))
    kinds: dict[str, tuple] = {}
    for name, near in beside.items():
        has = frame[name].notna().to_numpy()
        if not FEW <= has.sum() <= len(has) - FEW:
            continue
        for n in near:
            if n not in kinds:
                of, answers = pd.factorize(frame[n], sort=True)             # -1 where there is no answer
                kinds[n] = of, answers, np.bincount(of[of >= 0], minlength=len(answers))
            of, answers, size = kinds[n]
            given = np.bincount(of[has & (of >= 0)], minlength=len(answers))
            asked, left = given >= 0.9 * size, given == 0
            if not 1 <= asked.sum() <= 3 or not left.any() or not (asked | left).all() or given.sum() < has.sum() or size[asked].sum() < FEW or size[left].sum() < FEW:
                continue
            labels = variables[n].get("values") or {}
            told[name] = Only(n, str(variables[n].get("label") or n), tuple(str(labels.get(code_key(a)) or (f"{a:g}" if isinstance(a, float) else a)) for a in answers[asked]), int(size[left].sum()))
            break
    return told
