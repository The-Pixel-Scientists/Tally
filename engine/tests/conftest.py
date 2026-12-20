"""Shared pieces for the engine's tests: a store in a temporary folder, a
way to put a table of data into it as a file, and a way to run an analysis
on that file and read numbers out of the result."""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from tally_engine import replay  # noqa: E402
from tally_engine.datasets import Files, adopt_frame, export_frame  # noqa: E402
from tally_engine.procedures import run as run_procedure  # noqa: E402
from tally_engine.storage import LocalStore  # noqa: E402

DATA = HERE / "data"
REFERENCE = json.loads((HERE / "reference" / "reference.json").read_text()) if (HERE / "reference" / "reference.json").is_file() else {}


@pytest.fixture()
def store(tmp_path):
    return LocalStore(tmp_path / "store")


@pytest.fixture()
def files(store, tmp_path):
    return Files(store, "someone@example.org", str(tmp_path / "cache"))


_COPIES = tempfile.TemporaryDirectory()


def run_again(files, meta: dict, result: dict) -> None:
    """Every analysis a test runs is run a second time the way a downloaded
    script runs it (engine/replay.py): from the data as a person downloads
    it and the three things the script holds (the reading of the file, the
    analysis and the choices). The two results must be the same to the last
    figure. So a script from the page is held to the page's own answer for
    every analysis and option the tests use, not for a chosen few."""
    copy = Path(_COPIES.name) / f"{meta['id']}-{meta.get('tag', '')}.parquet"
    if not copy.is_file():
        copy.write_bytes(export_frame(files.read_frame(meta), meta, "parquet", False)[0])
    again = replay.replay(copy, result["reading"], result["procedure"], result["spec"]).result
    assert json.dumps(again["blocks"], sort_keys=True) == json.dumps(result["blocks"], sort_keys=True), \
        f"{result['procedure']}: the script a person downloads does not give the result the page gave"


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
        return [b["text"] for b in self.result["blocks"] if b["type"] == "sentence"]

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
