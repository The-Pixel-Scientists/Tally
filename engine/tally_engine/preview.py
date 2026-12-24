"""A preview and the run that follows it, worked out once.

The page shows a result while the choices are still being made, and then the
person presses Run. A slow analysis was then worked out twice, the two sharing
one processor and each taking twice as long. Here a run whose file and choices
are those of the latest preview waits for that preview, or takes its answer."""

from __future__ import annotations

import copy
import json
import threading
from collections.abc import Callable
from concurrent.futures import Future


def _asked(meta: dict, procedure: str, spec: dict) -> str:
    """What decides a result: the whole of the file's description (it says when the data last changed) and the choices."""
    return json.dumps([{k: v for k, v in meta.items() if k != "opened_at"}, procedure, spec], sort_keys=True, default=str)


class Previews:
    """The latest preview: one is enough, because the page asks for one at a time."""

    def __init__(self):
        self._lock = threading.Lock()
        self._latest: tuple[str, Future] | None = None

    def show(self, meta: dict, procedure: str, spec: dict, work: Callable[[list], dict]) -> dict:
        """The preview itself: work(offers) makes it, and puts in offers
        what the analysis would have saved to the file. Nothing is saved for
        a preview, so one with something to save is no substitute for the run."""
        mine: Future = Future()
        with self._lock:
            self._latest = (_asked(meta, procedure, spec), mine)
        try:
            offers: list = []
            made = work(offers)
            mine.set_result(None if offers else copy.deepcopy(made))
        except BaseException:
            mine.set_result(None)
            raise
        return made

    def take(self, meta: dict, procedure: str, spec: dict) -> dict | None:
        """The answer of the latest preview when it was of the same thing,
        waiting for it if it is still being worked out. None when it was of
        something else, went wrong or had something to save: work it out."""
        with self._lock:
            latest, self._latest = self._latest, None
        if latest is None or latest[0] != _asked(meta, procedure, spec):
            return None
        return latest[1].result()
