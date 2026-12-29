"""Running an analysis again, away from the service.

Every result on the page can be downloaded as a Python script, for a
person to keep with their work or put in a repository. The script holds
what the analysis was given:

    which analysis, and the variables and options chosen for it
    how the file was being read at the time: its weight, its filter, its
        split, and the kind, measure, labels and missing codes of each
        variable the analysis read

and it calls replay() below, which runs the same function the service ran.
So the figures match by construction, for every analysis, and stay matched
when an analysis changes: the script is not a second copy of the method.

What the script does not hold is the data. The person downloads that from
the page (Download, Parquet: an exact copy) and keeps it beside the
script. A CSV works too, but CSV cannot tell text from a number, so a code
such as "007" comes back as 7.

script() writes the script. It needs the engine to run on: an installed
tally_engine, or a copy of Tally's repository. bundle() puts the script in
a zip with a copy of the engine's own code, for running it anywhere and for
handing a result's working to someone who has neither. Nothing here
is used by the service to work a result out.
"""

from __future__ import annotations

import datetime as dt
import io
import pprint
import re
import textwrap
import zipfile
from pathlib import Path

import pandas as pd

from . import __version__
from .datasets import Problem, adopt_frame, build_variables, code_key, read_upload, var_type
from .procedures import load_all, run
from .results import column_names, format_value
from .sheets import TOGETHER

REPOSITORY = "The-Pixel-Scientists/Tally"


def version() -> str:
    """The commit the running engine was built from. A release build writes
    it beside this file as BUILD; a copy run from a checkout has none."""
    try:
        text = Path(__file__).with_name("BUILD").read_text(encoding="utf-8").strip()
    except OSError:
        return ""
    return text if re.fullmatch(r"[0-9a-f]{40}", text) else ""


# ---------------------------------------------------------------- running it again

class LocalFiles:
    """The one thing an analysis asks of the file store: the data."""

    def __init__(self, df: pd.DataFrame):
        self.df = df

    def read_frame(self, meta: dict, columns: list[str] | None = None) -> pd.DataFrame:
        names = [v["name"] for v in meta["variables"]]
        cols = [c for c in (columns or names) if c in names]
        return self.df[cols].copy()


def _data_in(path: Path, told: dict) -> tuple[pd.DataFrame, list[dict]]:
    """The table in the file. Of several, such as a workbook's sheets, the
    first that has every variable the analysis used, or else the first."""
    try:
        return adopt_frame(*read_upload(str(path), path.name)[:2])
    except Problem as e:
        held = (e.extra.get("choose_table") or {}).get("tables") or []
        if not held:
            raise
    held = sorted(held, key=lambda t: t["name"] == TOGETHER)           # every sheet together only where a variable says which
    found = [adopt_frame(*read_upload(str(path), path.name, table=t["name"])[:2]) for t in held]
    return next((f for f in found if set(told) <= set(f[0].columns)), found[0])


def load(data, reading: dict) -> tuple[pd.DataFrame, dict]:
    """The data file as the service held it: (the data, its description)."""
    path = Path(data)
    if not path.is_file():
        raise SystemExit(f"The data file is not here: {path}\nIn Tally, open the file, choose Download and then Parquet on the Data page, and save it there.")
    try:
        df, variables = _data_in(path, reading.get("variables") or {})
    except Problem as e:
        raise SystemExit(str(e))
    told = reading.get("variables") or {}
    absent = [n for n in told if n not in df.columns]
    if absent:
        raise SystemExit(f"The data file has no variable called {', '.join(absent)}. Is it the file the analysis was run on?")
    # Each variable as the kind it was when the analysis ran: a CSV does not say which a column of digits is.
    for name, v in told.items():
        kind, s = v.get("type"), df[name]
        if kind == var_type(s):
            continue
        if kind == "number":
            df[name] = pd.to_numeric(s, errors="coerce").astype("float64")
        elif kind == "date":
            df[name] = pd.to_datetime(s, errors="coerce")
        elif kind == "text":
            df[name] = s.map(lambda x: None if x is None or x != x else code_key(x)).astype("object")
    described = {v["name"]: v for v in variables}
    described.update({n: {k: v[k] for k in ("label", "measure", "values", "missing", "missing_range", "decimals", "matched") if k in v} for n, v in told.items()})
    names = set(df.columns)
    weight = reading.get("weight")
    design = reading.get("design") if weight else None
    for what, name in [("weight", weight), ("strata variable", (design or {}).get("strata")), ("cluster variable", (design or {}).get("cluster")),
                       *[("split variable", s) for s in reading.get("split") or []]]:
        if name and name not in names:
            raise SystemExit(f"The data file has no variable called {name}, which was the {what}.")
    meta = {"id": "replay", "name": path.stem, "rows": int(len(df)), "weight": weight or None, "design": dict(design) if design else None,
            "filter": {"expr": reading["filter"]} if reading.get("filter") else None, "base": "asked" if reading.get("base") == "asked" else "valid",
            "split": list(reading.get("split") or []), "sets": list(reading.get("sets") or []), "variables": build_variables(df, described)}
    return df, meta


class Replayed:
    """A result worked out again. `result` is what the page was given."""

    def __init__(self, result: dict):
        self.result = result
        self.title = result.get("title", "")

    def tables(self) -> list[tuple[str, pd.DataFrame]]:
        """Each table as (its title, its figures unrounded)."""
        out = []
        for b in self.result.get("blocks", []):
            if b["type"] == "table":
                out.append((b.get("title") or "", pd.DataFrame([{name or c["key"]: r.get(c["key"]) for name, c in zip(column_names(b), b["columns"])} for r in b["rows"]])))
        return out

    def text(self, width: int = 100) -> str:
        """The result as the page shows it, in plain text."""
        lines = ["", self.title, "=" * len(self.title)]
        for b in self.result.get("blocks", []):
            kind = "basic only" if b.get("plain") else b["type"]
            if kind == "heading":
                lines += ["", b["text"], "-" * len(b["text"])]
            elif kind in ("sentence", "text"):
                lines += ["", textwrap.fill(b["text"], width)]
            elif kind == "notice":
                lines += ["", textwrap.fill("Note: " + b["text"], width)]
            elif kind == "table":
                lines += ["", *_table(b)]
            elif kind == "chart":
                lines += ["", f"[Chart: {b['chart'].get('title') or b['chart'].get('kind')}. Tally draws it; its values are in result.result.]"]
        return "\n".join(lines) + "\n"

    def __repr__(self) -> str:
        return self.text()


def _table(b: dict) -> list[str]:
    cols = b["columns"]
    head = column_names(b)
    body = [[format_value(r.get(c["key"]), c.get("format", "num")) for c in cols] for r in b["rows"]]
    wordy = [c.get("format") == "text" for c in cols]
    widths = [max(len(head[i]), *(len(row[i]) for row in body)) if body else len(head[i]) for i in range(len(cols))]
    def line(cells):
        return "  ".join(cell.ljust(widths[i]) if wordy[i] else cell.rjust(widths[i]) for i, cell in enumerate(cells)).rstrip()
    out = [b.get("title") or "", line(head), "  ".join("-" * w for w in widths)] + [line(row) for row in body]
    return out + ["  " + f for f in b.get("footnotes") or []]


def replay(data, reading: dict | None, analysis: str, choices: dict) -> Replayed:
    """Run one analysis again. data: the file downloaded from the page;
    reading: how the page was reading it; choices: {"slots", "options"}."""
    procs = load_all()
    if analysis not in procs:
        raise SystemExit(f"This copy of the engine has no analysis called {analysis}. It may be older than the one the script was written by.")
    try:
        if not procs[analysis].needs_file:
            return Replayed(run(analysis, choices))
        df, meta = load(data, reading or {})
        return Replayed(run(analysis, choices, LocalFiles(df), meta, keep=False))
    except Problem as e:
        raise SystemExit(str(e))


# ---------------------------------------------------------------- writing the script

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]

FIND_ENGINE = '''
def engine() -> None:
    """Tally's engine: a tally_engine folder beside this script or in a copy
    of Tally's repository, the folder TALLY_ENGINE names, or one installed."""
    here = Path(__file__).resolve()
    for start in [os.environ.get("TALLY_ENGINE"), *here.parents, Path.cwd(), *Path.cwd().parents]:
        for folder in ([Path(start), Path(start) / "engine"] if start else []):
            if (folder / "tally_engine" / "replay.py").is_file():
                sys.path.insert(0, str(folder))
                return
    if importlib.util.find_spec("tally_engine") is None:
        raise SystemExit("Tally's engine was not found. Keep this script inside a copy of Tally's repository, "
                         "or set TALLY_ENGINE to the repository's engine folder.")


engine()
from tally_engine.replay import replay  # noqa: E402
'''


def data_name(file_name: str | None) -> str:
    stem = re.sub(r"[^A-Za-z0-9 ._()-]+", "_", file_name or "").strip() or "data"
    return f"{stem}.parquet"


def _words(text) -> str:
    """A title as it can sit in a comment or the opening note: one line, and
    nothing in it that could end either."""
    return " ".join(str(text or "").replace("\\", "/").replace('"', "'").split())


def _literal(value, indent: int = 0) -> str:
    text = pprint.pformat(value, width=100 - indent, sort_dicts=False, compact=True)
    return text.replace("\n", "\n" + " " * indent)


def _day(iso: str | None) -> str:
    try:
        d = dt.datetime.fromisoformat((iso or "").replace("Z", "+00:00"))
    except ValueError:
        d = dt.datetime.now(dt.timezone.utc)
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def plugin_words(results: list[dict]) -> list[str]:
    """Where a plugin's results stand in a script: named, never run. A
    plugin's code is kept away from the computer (plugins.py), and a script
    that ran it here would undo that without saying so."""
    lines = ["# These results came from plugins. Tally runs a plugin sealed off from the computer, and this",
             "# script would not, so it does not run them. To repeat one, use the same plugin in Tally."]
    for r in results:
        who = r["plugin"]
        chosen = {**(r["spec"].get("slots") or {}), **(r["spec"].get("options") or {})}
        lines += ["#", f"# {_words(r.get('title'))}: {_words(who.get('name'))} {_words(who.get('version'))} by {_words(who.get('author'))}"]
        lines += [f"#   {_words(k)}: {_words(v if not isinstance(v, list) else ', '.join(map(str, v)))}" for k, v in chosen.items()]
    return lines


def script(results: list[dict], file_name: str | None, bundled: bool = False) -> str:
    """One Python script that works these results out again, in order.
    results: as the service keeps them (each with its procedure, spec and,
    for an analysis of a file, the reading of the file at the time).
    bundled: the script is going into a zip with the engine (bundle), so
    its opening note says to keep the two together."""
    results = [r for r in results if r.get("procedure") and isinstance(r.get("spec"), dict)]
    from_plugins = [r for r in results if r.get("plugin")]
    results = [r for r in results if not r.get("plugin")]
    if not results:
        if from_plugins:
            return "\n".join(plugin_words(from_plugins)) + "\n"
        raise Problem("There is nothing here to write as a script.")
    needs_data = any(r.get("reading") for r in results)
    data = data_name(file_name)
    built = version()
    title = (_words(results[0].get("title")) or "A result") if len(results) == 1 else f"{len(results)} results"
    if bundled:
        steps = ["Keep this script beside the \"tally_engine\" folder it came with: that\n     folder is Tally's own code, and the script runs on it."]
        run_it = ("With uv (https://docs.astral.sh/uv/), which fetches Python and the\n     libraries itself: uv run \"this script\"\n"
                  "     Or with Python 3.12: pip install -r requirements.txt, then run it.")
    elif built:
        steps = []
        run_it = ("With uv (https://docs.astral.sh/uv/): uv run \"this script\". It fetches\n     Python, the libraries and this very version of the engine itself.\n"
                  "     Or inside a copy of Tally's repository at that commit, with the\n     engine installed (pip install ./engine), run it with Python 3.12.")
    else:
        steps = ["Keep this script anywhere inside a copy of Tally's repository\n     (" + REPOSITORY + "), or set TALLY_ENGINE to that\n     repository's engine folder."]
        run_it = ("With uv (https://docs.astral.sh/uv/): uv run \"this script\".\n"
                  "     Or install the engine (pip install ./engine) and run it with Python 3.12.")
    if needs_data:
        steps.append(f"In Tally, open the file, choose Download and then Parquet on the Data page,\n     and save it beside this script as \"{data}\".")
    steps.append(run_it)
    head = inline_metadata(bundled, built) + [f'"""Tally: {title}', "",
            f"Written by Tally on {_day(results[-1].get('at'))}. It works the result{'s' if len(results) > 1 else ''} out again with the same code",
            "the page used, so the figures are the same.", "", "To run it:"]
    head += [f"  {i}. {s}" for i, s in enumerate(steps, 1)]
    if needs_data:
        head += ["", "The data is not part of this script. Keep it out of any repository: put",
                 "the script there, and say where the data came from."]
    if built:
        head += ["", f"Engine: Tally engine {__version__}, commit {built} of {REPOSITORY}.",
                 "A later engine gives the same figures unless a method has been corrected",
                 "since; to be sure of the very same ones, check that commit out."]
    else:
        head += ["", f"Engine: Tally engine {__version__}, run from a checkout, so no commit was recorded."]
    head += ['"""', "", "import importlib.util", "import os", "import sys", "from pathlib import Path", "", "", FIND_ENGINE.strip("\n"), ""]
    body: list[str] = []
    if needs_data:
        body += [f'DATA = Path(__file__).with_name("{data}")', ""]
    # A reading used by several results is written once.
    readings: list[dict] = []
    for r in results:
        if r.get("reading") and r["reading"] not in readings:
            readings.append(r["reading"])
    names = {i: ("READING" if len(readings) == 1 else f"READING_{i + 1}") for i in range(len(readings))}
    for i, reading in enumerate(readings):
        body += ["# How Tally was reading the file when the analysis ran: the weight, the filter, the split,",
                 "# and each variable the analysis read (its kind, measure, labels and missing codes).",
                 f"{names[i]} = {_literal(reading)}", ""]
    for n, r in enumerate(results, 1):
        var = "result" if len(results) == 1 else f"result_{n}"
        where = names[readings.index(r["reading"])] if r.get("reading") else "None"
        choices = {"slots": r["spec"].get("slots") or {}, "options": r["spec"].get("options") or {}}
        body += [f"# {(str(n) + '. ') if len(results) > 1 else ''}{_words(r.get('title'))}",
                 f"{var} = replay({'DATA' if r.get('reading') else 'None'}, {where}, {r['procedure']!r}, {_literal(choices, 4)})",
                 f"print({var}.text())", ""]
    body += ["# Each table's figures, unrounded, are in .tables() as (title, pandas DataFrame) pairs;",
             "# everything the page was given is in .result."]
    if from_plugins:
        body += ["", *plugin_words(from_plugins)]
    return "\n".join(head + body) + "\n"


# ---------------------------------------------------------------- the script with its engine

# What a script needs of the engine: the analyses and what they share. The service's own parts (the web
# service, the exports, the data check) stay behind.
BUNDLED = ("__init__.py", "amounts.py", "asked.py", "autoregress.py", "bayes.py", "chosen.py", "classes.py", "counted.py", "datasets.py", "expressions.py", "factors.py", "gaps.py", "layout.py", "legend.py", "happened.py", "memory.py", "models.py", "occasions.py", "ordered.py", "parted.py", "pathways.py", "personal.py", "published.py", "rates.py", "ratings.py", "readers.py", "replay.py", "results.py", "same_words.py", "shown.py", "sheets.py", "storage.py", "studies.py", "survey.py", "textfiles.py")
NEEDS = ("pandas", "numpy", "scipy", "statsmodels", "scikit-learn", "pyarrow", "pyreadstat", "openpyxl")


def pins() -> list[str]:
    """Each library an analysis needs, at the version this engine runs on."""
    out = []
    for name in NEEDS:
        try:
            from importlib.metadata import version as installed

            out.append(f"{name}=={installed(name)}")
        except Exception:               # not installed here: name it without a version
            out.append(name)
    return out


def inline_metadata(bundled: bool, built: str) -> list[str]:
    """The script's own list of what it needs (PEP 723), which `uv run`
    reads to set up Python and the libraries before running it. A script
    from a release names the engine at its commit, so uv fetches that very
    version; a bundled one has the engine beside it; one from a checkout
    finds the engine in the repository."""
    needs = pins()
    if built and not bundled:
        needs.append(f"tally-engine @ git+https://github.com/{REPOSITORY}@{built}#subdirectory=engine")
    lines = ["# /// script", '# requires-python = ">=3.12,<3.13"', "# dependencies = ["]
    lines += [f'#     "{n}",' for n in needs]
    return lines + ["# ]", "# ///", ""]


def requirements() -> str:
    """The libraries a script's engine runs on, at the versions this engine
    runs on (the lockfile's), less what only the service uses."""
    return "\n".join(pins()) + "\n"


def bundle(results: list[dict], file_name: str | None, name: str) -> bytes:
    """A zip that runs anywhere Python does: the script, the engine's code
    it runs on, the list of libraries to install, and a note. No data, as
    ever. name: what to call the script and the folder, without ".py"."""
    if results and all(r.get("plugin") for r in results if r.get("procedure")) and any(r.get("plugin") for r in results):
        raise Problem("These results came from plugins, which only Tally can run, so there is no script to run elsewhere.")
    text = script(results, file_name, bundled=True)
    folder = re.sub(r"[^A-Za-z0-9 ._()-]+", "_", name).strip(" .") or "Tally result"
    here = Path(__file__).resolve().parent
    built = version()
    needs_data = any(r.get("reading") for r in results if isinstance(r, dict) and not r.get("plugin"))
    note = [f"Tally: {folder}", "",
            "What is here",
            f"  {folder}.py       the script. It works the result out again and prints it.",
            "  tally_engine/     Tally's own code, which the script runs on. It is a copy from",
            f"                    {REPOSITORY}, version {__version__}" + (f",\n                    commit {built}." if built else "."),
            "                    It is under the Apache License 2.0: tally_engine/LICENSE.",
            "  requirements.txt  the libraries the engine runs on, at the versions Tally used.", "",
            "To run it"]
    step = 1
    if needs_data:
        note += [f"  1. In Tally, open the file, choose Download and then Parquet on the Data page, and save it in",
                 f"     this folder as \"{data_name(file_name)}\"."]
        step = 2
    note += [f"  {step}. With uv (https://docs.astral.sh/uv/), in this folder: uv run \"{folder}.py\"",
             "     uv fetches Python and the libraries the script names, at the versions Tally used.",
             "     Or with Python 3.12: pip install -r requirements.txt, then python \"" + folder + ".py\""]
    note += ["", "The data is not in this folder, and nothing in it came from the data but the names of the",
             "variables the analysis read, their labels and the filter. Say where the data came from when you",
             "pass this on; keep the data itself out of any repository.", ""]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(f"{folder}/{folder}.py", text)
        z.writestr(f"{folder}/README.txt", "\n".join(note))
        z.writestr(f"{folder}/requirements.txt", requirements())
        for part in BUNDLED:
            z.writestr(f"{folder}/tally_engine/{part}", (here / part).read_text(encoding="utf-8"))
        for path in sorted((here / "procedures").glob("*.py")):
            z.writestr(f"{folder}/tally_engine/procedures/{path.name}", path.read_text(encoding="utf-8"))
        licence = here / "LICENSE"               # beside the code once installed, and one folder up in the repository
        z.writestr(f"{folder}/tally_engine/LICENSE", (licence if licence.is_file() else here.parent / "LICENSE").read_text(encoding="utf-8"))
        if built:
            z.writestr(f"{folder}/tally_engine/BUILD", built + "\n")
    return buf.getvalue()
