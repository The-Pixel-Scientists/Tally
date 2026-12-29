"""Shared pieces for the engine's tests: a store in a temporary folder, a
way to put a table of data into it as a file, and a way to run an analysis
on that file and read numbers out of the result."""

from __future__ import annotations

import json
import math
import sys
import tempfile
from pathlib import Path

import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from tally_engine import replay  # noqa: E402
from tally_engine.datasets import Files, adopt_frame, export_frame  # noqa: E402
from tally_engine.procedures import rsketch  # noqa: E402
from tally_engine.procedures import run as run_procedure  # noqa: E402
from tally_engine.storage import LocalStore  # noqa: E402

rsketch.strict = True

DATA = HERE / "data"
REFERENCE = json.loads((HERE / "reference" / "reference.json").read_text()) if (HERE / "reference" / "reference.json").is_file() else {}


@pytest.fixture(autouse=True)
def _time_enough(monkeypatch):
    """The guide stops waiting for its trials after a moment (chooser.suggest_tried). What a test finds must not hang on how fast the machine is."""
    from tally_engine import chooser
    monkeypatch.setattr(chooser, "TRY_SECONDS", 120.0)


@pytest.fixture()
def store(tmp_path):
    return LocalStore(tmp_path / "store")


@pytest.fixture()
def files(store, tmp_path):
    return Files(store)


_COPIES = tempfile.TemporaryDirectory()


CLOSE = 1e-12          # relative: about the last three of a double's 16 figures
# These step towards their answer and stop when a step gains next to nothing. A last figure that wobbles (same_figures)
# moves where they stop, so the answer wobbles too, further up. How far was measured by moving a series' values by one in their
# 16th figure: 4 parts in a million of an ARIMA forecast, because the best model is a flat place more than a point, and 1 in a
# million million of a smoothing one, whose last steps go by the slope and not by the sum (series.lowest).
STEPPED = {"smoothing": 1e-10, "arima": 2e-5, "latent_class": 1e-9}

# The degrees of freedom of a mixed model come of how its likelihood bends, taken from differences of it a thousandth apart, and the
# spread of a negative binomial one is searched for. Moving the data by one in their 16th figure moves them by up to 5 parts in 1e9.
BY_DIFFERENCES = 2e-8


def same_figures(a, b, path: str = "", close: float = CLOSE, least: float = 0.0) -> str | None:
    """None when two results are the same: every word, kind and count
    exactly, and every number with a fraction to 12 significant figures
    (more than the engine ever shows). Otherwise where they first differ.

    Not bit for bit: the same sums done again can differ in the last
    figure or two when NumPy and BLAS add in another order, which they do
    with memory laid out differently, on some processors only (Intel
    Macs, issue #118). That is not a different answer.

    A p value is held to what its z is: far out in the tail a change of one
    part in a million million in z is z squared times that in p, and z
    squared is about twice the log of p. So 0.0000000003 has 44 times the
    room that 0.6 has, and still 10 figures.

    least: a number smaller than this is held to what is close for it, as a
    weight of 0.00000002 and one of 0.00000001 are both nought."""
    if isinstance(a, dict) and isinstance(b, dict):
        if a.keys() != b.keys():
            return f"{path}: keys {sorted(a)} against {sorted(b)}"
        for k in a:
            tail = max(1.0, -2 * math.log(a[k])) if k == "p" and isinstance(a[k], float) and 0 < a[k] < 1 else 1.0
            if (why := same_figures(a[k], b[k], f"{path}.{k}", close * tail, least)):
                return why
        return None
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return f"{path}: {len(a)} items against {len(b)}"
        for i, (x, y) in enumerate(zip(a, b)):
            if (why := same_figures(x, y, f"{path}[{i}]", close, least)):
                return why
        return None
    if isinstance(a, float) and isinstance(b, float):
        if a == b or (math.isnan(a) and math.isnan(b)) or abs(a - b) <= close * max(abs(a), abs(b), least):
            return None
        return f"{path}: {a!r} against {b!r}"
    if type(a) is not type(b) or a != b:
        return f"{path}: {a!r} against {b!r}"
    return None


# What is left of a series when its trend and its season are taken away is a small number out of large ones: 0.03 out of
# 1,060 is only as sure as the sixteenth figure of 1,060. So it is held to 12 figures of the largest number in the result.
LEFT_OVER = {"decomposition"}


def largest(a) -> float:
    if isinstance(a, dict):
        return max(map(largest, a.values()), default=0.0)
    if isinstance(a, list):
        return max(map(largest, a), default=0.0)
    return abs(a) if isinstance(a, float) and math.isfinite(a) else 0.0


def how_close(proc: str, blocks=None, title: str = "") -> dict:
    """How near two runs of an analysis have to come, for same_figures."""
    if proc == "mixed" or "negative binomial" in title:
        return {"close": BY_DIFFERENCES, "least": 1e-3}
    if proc in LEFT_OVER:
        return {"close": CLOSE, "least": largest(blocks)}
    return {"close": STEPPED[proc], "least": 1.0} if proc in STEPPED else {"close": CLOSE}


def run_again(files, meta: dict, result: dict) -> None:
    """Every analysis a test runs is run a second time the way a downloaded
    script runs it (engine/replay.py): from the data as a person downloads
    it and the three things the script holds (the reading of the file, the
    analysis and the choices). The two results must be the same, every
    number to 12 significant figures (same_figures), or fewer for the few
    that search for their answer (STEPPED). So a script from the page is held to the page's own answer for
    every analysis and option the tests use, not for a chosen few."""
    copy = Path(_COPIES.name) / f"{meta['id']}-{meta.get('tag', '')}" / replay.data_name(meta["name"])   # named as the script asks for it
    if not copy.is_file():
        copy.parent.mkdir(exist_ok=True)
        copy.write_bytes(export_frame(files.read_frame(meta), meta, "parquet", False)[0])
    again = replay.replay(copy, result.get("reading"), result["procedure"], result["spec"]).result
    why = same_figures(again["blocks"], result["blocks"], **how_close(result["procedure"], result["blocks"], result["title"]))
    assert why is None, f"{result['procedure']}: the script a person downloads does not give the result the page gave ({why})"


class Study:
    """One file and the analyses run on it."""

    def __init__(self, files, df: pd.DataFrame, known=None, weight=None, **meta):
        df, variables = adopt_frame(df, known)
        self.files = files
        self.meta = files.create("Test", df, {v["name"]: v for v in variables})
        if weight or meta:
            self.meta["weight"] = weight
            self.meta.update(meta)
            files.write_meta(self.meta)

    def run(self, proc: str, options: dict | None = None, **slots) -> "Out":
        self.meta = self.files.read_meta(self.meta["id"])
        result = run_procedure(proc, {"slots": slots, "options": options or {}}, self.files, self.meta)
        run_again(self.files, self.meta, result)
        return Out(result)

    def run_keeping(self, proc: str, options: dict | None = None, **slots) -> "Out":
        """As the page runs it: new variables and new files are kept."""
        self.meta = self.files.read_meta(self.meta["id"])
        return Out(run_procedure(proc, {"slots": slots, "options": options or {}}, self.files, self.meta, keep=True))


class Out:
    def __init__(self, result: dict):
        self.result = result
        json.dumps(result)  # every result must be plain JSON
        for b in result["blocks"]:          # and nothing in it a frame with nothing inside
            assert b["type"] != "table" or b["rows"], f"the table {b['title']!r} has no rows"
            assert b["type"] != "chart" or b["chart"].get("categories") != [], f"the chart {b['chart']['title']!r} is empty"

    def tables(self):
        return [b for b in self.result["blocks"] if b["type"] == "table"]

    def table(self, title_part: str) -> dict:
        for t in self.tables():
            if title_part.lower() in t["title"].lower():
                return t
        raise AssertionError(f"no table titled like {title_part!r}; there are {[t['title'] for t in self.tables()]}")

    def row(self, title_part: str, **where) -> dict:
        t = self.table(title_part)
        for r in t["rows"]:
            if all(str(r.get(k)) == str(v) for k, v in where.items()):
                return r
        raise AssertionError(f"no row {where} in {t['title']!r}: {t['rows']}")

    def sentences(self) -> list[str]:
        """The findings as Expert and the exports give them."""
        return [b["text"] for b in self.result["blocks"] if b["type"] == "sentence" and not b.get("plain")]

    def plain(self) -> list[str]:
        """Basic's everyday first sentences (#275)."""
        return [b["text"] for b in self.result["blocks"] if b.get("plain")]

    def notices(self) -> list[str]:
        return [b["text"] for b in self.result["blocks"] if b["type"] == "notice"]

    def charts(self) -> list[dict]:
        return [b["chart"] for b in self.result["blocks"] if b["type"] == "chart"]


@pytest.fixture()
def study(files):
    return lambda df, **kw: Study(files, df, **kw)


def data(name: str) -> pd.DataFrame:
    return pd.read_csv(DATA / f"{name}.csv")


def ref(*path):
    node = REFERENCE
    for p in path:
        node = node[p]
    return node


def figures_only(blocks: list[dict], *keys: str) -> list[dict]:
    """The blocks with each chart's subtitle or footer source set aside: the
    words that say which file it was and how its cases were counted, for
    comparing the figures of two files that differ only in that."""
    import copy

    out = copy.deepcopy(blocks)
    for b in out:
        if b.get("type") == "chart":
            if "subtitle" in keys:
                b["chart"].pop("subtitle", None)
            if "source" in keys:
                (b["chart"].get("footer") or {}).pop("source", None)
    return out


def run_shown(code: str, df: pd.DataFrame) -> dict:
    """Run the lines Tally shows under a result, as the person who copies
    them would, on this file: the names they leave behind. The one place in
    the tests where text is run as code, and the text is always Tally's own."""
    said = 'pd.read_csv("your-file.csv")'
    assert said in code
    space = {"DF": df}
    # The text is the code Tally itself wrote for the result under test, on data made by the test.
    # nosemgrep: python.lang.security.audit.exec-detected.exec-detected
    exec(compile(code.replace(said, "DF"), "shown", "exec"), space)
    return space
