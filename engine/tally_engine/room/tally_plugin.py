"""What a Tally plugin is given and what it hands back.

This file is the only part of Tally a plugin meets. It runs beside the
plugin's own code inside the sealed room (plugins.py says what that is),
never in Tally's engine, and it needs nothing but Python itself.

    from tally_plugin import Result, Stop

    def gini(data, options):
        amount = data["amount"]             # the variable in the box with that id
        if min(amount.values) < 0:
            raise Stop("A Gini coefficient needs amounts of nought or more.")
        result = Result()
        result.sentence(f"{amount.label} is shared out ...")
        result.table("Shares", [("n", "N", "int")], [{"n": data.cases}])
        return result

docs/PLUGINS.md is the guide, with every box, option, column format and chart.
"""

import importlib
import json
import math
import os
import traceback


class Stop(Exception):
    """Raise this to stop with a message for the person, in plain words."""


class Variable:
    """One variable: its values for the cases in use, in the cases' order."""

    def __init__(self, given):
        self.name = given["name"]
        self.label = given["label"]
        self.type = given["type"]                 # number, text or date (dates come as "2026-12-22")
        self.measure = given["measure"]           # nominal, ordinal or scale
        self.labels = given["labels"]             # what each code means: {"1": "Yes"}
        self.values = given["values"]             # None where a value is missing

    def __len__(self):
        return len(self.values)

    def __iter__(self):
        return iter(self.values)

    def label_of(self, value):
        """A code's label, or the value itself where it has none."""
        if value is None:
            return "Missing"
        key = str(int(value)) if isinstance(value, float) and value.is_integer() else str(value)
        return self.labels.get(key, key)


class Data:
    """The variables the person chose, and nothing else of their file.
    data["box"] is a Variable, or a list of them where the box takes several.
    A box left empty gives None, or an empty list."""

    def __init__(self, given):
        self.boxes = {box: [Variable(v) for v in found["variables"]] for box, found in given["boxes"].items()}
        self.many = {box for box, found in given["boxes"].items() if found["many"]}
        self.cases = given["cases"]
        self.weight = given["weight"]             # a weight for each case, or None when no weight is on
        self.copy = given.get("copy")             # with a frequency weight a case comes as many times as it counts: 0, 1, 2 for each time. Otherwise None
        self.group = given["group"]               # which group this is when the file is split, or None

    def __getitem__(self, box):
        found = self.boxes[box]
        return found if box in self.many else (found[0] if found else None)

    def frame(self):
        """Every chosen variable as a pandas DataFrame, for a plugin that names pandas among its libraries."""
        import pandas

        return pandas.DataFrame({v.name: v.values for found in self.boxes.values() for v in found})


class Result:
    """What the analysis found: call these in the order they should be read."""

    def __init__(self):
        self.blocks = []

    def _add(self, **block):
        self.blocks.append(block)
        return self

    def sentence(self, text):
        """The finding, in words. A result with one sentence opens with it."""
        return self._add(type="sentence", text=text)

    def text(self, text):
        return self._add(type="text", text=text)

    def heading(self, text):
        return self._add(type="heading", text=text)

    def notice(self, text, warn=False):
        """Something the reader should know before relying on the figures."""
        return self._add(type="notice", text=text, level="warn" if warn else "info")

    def table(self, title, columns, rows, notes=()):
        """columns: (key, heading, format) each; rows: a dict for each row, by key.
        Formats: text, int, n, num, num1, num2, num3, num4, pct, p, auto."""
        return self._add(type="table", title=title, columns=[{"key": k, "label": label, "format": f} for k, label, f in columns], rows=list(rows), footnotes=list(notes))

    # -- charts. Tally draws them in its own style; said: what the chart shows, for someone who cannot see it.
    def _chart(self, said, headline, **chart):
        return self._add(type="chart", chart={**chart, **({"description": said} if said else {}), **({"headline": headline} if headline else {})})

    def bar(self, title, categories, series, *, x_label="", y_label="", stacked=False, horizontal=False, suffix="", decimals=1, intervals=None, said="", headline=""):
        """series: {name: a value for each category}; intervals: {name: a (low, high) for each category}."""
        return self._chart(said, headline, kind="bar", title=title, categories=list(categories), series=[{"name": n, "values": v} for n, v in series.items()], x_label=x_label,
                           y_label=y_label, stacked=stacked, horizontal=horizontal, suffix=suffix, decimals=decimals, **({"errors": [intervals[n] for n in series]} if intervals else {}))

    def line(self, title, x, series, *, x_label="", y_label="", bands=None, suffix="", decimals=2, said="", headline=""):
        """series: {name: a value for each x}; bands: {name: (all the lows, all the highs)}."""
        x, bands = list(x), bands or {}
        number = all(isinstance(_plain(v), (int, float)) for v in x)
        return self._chart(said, headline, kind="line", title=title, x=x, x_type="number" if number else "category", x_label=x_label, y_label=y_label, suffix=suffix, decimals=decimals,
                           series=[{"name": n, "values": v, **({"lo": bands[n][0], "hi": bands[n][1]} if n in bands else {})} for n, v in series.items()])

    def scatter(self, title, x, y, *, groups=None, lines=None, x_label="", y_label="", said="", headline=""):
        """groups: which group each point is in; lines: {name: [(x, y), ...]}."""
        names = list(dict.fromkeys(groups)) if groups is not None else []
        points = [[a, b] if groups is None else [a, b, names.index(g)] for a, b, g in zip(x, y, groups if groups is not None else x)]
        return self._chart(said, headline, kind="scatter", title=title, points=points, x_label=x_label, y_label=y_label, **({"groups": [str(n) for n in names]} if names else {}),
                           **({"lines": [{"name": n, "points": p} for n, p in lines.items()]} if lines else {}))

    def histogram(self, title, values, *, bins=None, x_label="", said="", headline=""):
        x = [float(v) for v in values if v is not None and not math.isnan(v)]
        if not x:
            return self
        lo, hi = min(x), max(x)
        n = bins or max(5, min(30, math.ceil(math.log2(len(x)) + 1)))
        width = (hi - lo) / n or 1.0
        counts = [0] * n
        for v in x:
            counts[min(n - 1, int((v - lo) / width))] += 1
        return self._chart(said, headline, kind="hist", title=title, x_label=x_label, y_label="Count", bins=[{"x0": lo + i * width, "x1": lo + (i + 1) * width, "count": c} for i, c in enumerate(counts)])

    def forest(self, title, rows, *, x_label="", ref=0, log=False, said="", headline=""):
        """rows: (label, estimate, low, high) each. log: a ratio's scale, where ref is usually 1."""
        return self._chart(said, headline, kind="forest", title=title, x_label=x_label, ref=ref, log=log, rows=[{"label": a, "est": b, "lo": c, "hi": d} for a, b, c, d in rows])


def _plain(v):
    """A value as JSON can hold it: NumPy's numbers and arrays as Python's, and None for what is not a number."""
    if v is None or isinstance(v, (str, bool, int)):
        return v
    if isinstance(v, float):
        return v if math.isfinite(v) else None
    if isinstance(v, dict):
        return {str(k): _plain(x) for k, x in v.items()}
    if hasattr(v, "tolist"):
        return _plain(v.tolist())
    if isinstance(v, (list, tuple, set, range)) or hasattr(v, "__iter__"):
        return [_plain(x) for x in v]
    return str(v)


def _where(e):
    """The last line of the plugin's own files the error went through, for whoever is writing it."""
    here = [f for f in traceback.extract_tb(e.__traceback__) if f.filename != __file__ and "/lib/python" not in f.filename and not f.filename.startswith("<")]
    return f", at line {here[-1].lineno} of {os.path.basename(here[-1].filename)}" if here else ""


def answer(request):
    """Run one analysis and give its answer as text: called by the room, not by a plugin."""
    asked = json.loads(request)
    groups = []
    for given in asked["groups"]:
        try:
            made = getattr(importlib.import_module("plugin"), asked["function"])(Data(given), asked["options"])
            if not isinstance(made, Result):
                raise TypeError(f"{asked['function']} has to return a Result, not {type(made).__name__}")
            groups.append({"blocks": _plain(made.blocks)})
        except Stop as e:
            groups.append({"stop": str(e)})
        except Exception as e:
            groups.append({"error": f"{type(e).__name__}: {e}{_where(e)}", "trace": "".join(traceback.format_exception(e))[-4000:]})
    return json.dumps({"groups": groups}, allow_nan=False)
