"""Plugins: analyses written by other people (issue #38).

Anyone may write a plugin and nobody at Tally has read it, so its code is
never run here. The engine is an ordinary program and can do whatever the
person can. A plugin's Python runs in the sealed room instead: a frame in
Tally's window, cut off from the page, the disk and the network by the
browser itself, which holds a Python of its own. The engine does the parts
on either side of it, and to the engine a plugin is only ever data:

    look      read a plugin's file and say what is in it
    install   keep the file, and add its analyses to those on offer
    prepare   check the person's choices, and give the room the plugin's code
              with the chosen variables for the cases in use. Not the file's
              name, not its other variables, not how the cases were chosen.
    finish    read the answer, which may hold anything at all, and rebuild it
              from the parts Tally knows how to show

Nothing in this module, or anything it calls, may import or execute a
plugin's code. tests/test_plugins.py holds it to that.

A plugin is a zip named something.tallyplugin holding plugin.json (what the
plugin is, and the boxes and options of its analyses), plugin.py and any
other modules or small tables it needs. docs/PLUGINS.md is the guide to
writing one, and room/tally_plugin.py is what its code imports.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import io
import json
import math
import os
import re
import secrets
import zipfile
from collections import OrderedDict

import pandas as pd

from .datasets import Problem, clean_name
from .procedures import WEIGHT_COL, Ctx, Opt, Procedure, Slot, clean_spec, reading_of
from .results import FORMATS, answer_first, stamp_charts
from . import room

FORMAT = 1                                  # plugin.json's "tally_plugin": the number goes up if the format changes
MOST_FILE = 5_000_000                       # bytes, zipped
MOST_UNPACKED = 20_000_000
MOST_FILES = 200
MOST_ANALYSES = 30
MOST_VALUES = 5_000_000                     # handed to the room at once: its memory is a browser tab's
MOST_ANSWER = 8_000_000                     # characters in an answer
MOST_BLOCKS = 60
MOST_ROWS = 2_000
LIBRARIES = ("numpy", "pandas", "scipy", "scikit-learn", "statsmodels")        # what a plugin may ask the room to have
KINDS = (".py", ".json", ".csv", ".txt", ".md")
ID = re.compile(r"[a-z][a-z0-9]*(-[a-z0-9]+)*")
WORD = re.compile(r"[a-z][a-z0-9_]*")
VERSION = re.compile(r"\d+(\.\d+){0,3}([-+.][A-Za-z0-9]+)*")
PART = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_ .-]*")
OFF = "Plugins are turned off on this computer by whoever looks after it."


def allowed(env=os.environ) -> bool:
    """The shell sets TALLY_PLUGINS=off where an organisation's policy turns plugins off."""
    return str(env.get("TALLY_PLUGINS") or "").strip().lower() != "off"


# ---------------------------------------------------------------- the file

def _refuse(why: str):
    raise Problem(f"This plugin cannot be used: {why}")


def unpack(data: bytes) -> dict[str, str]:
    """The files in a plugin, as text, by their path inside it."""
    if len(data) > MOST_FILE:
        _refuse(f"it is larger than {MOST_FILE // 1_000_000} MB.")
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        inside = [i for i in z.infolist() if not i.is_dir() and not i.filename.startswith("__MACOSX/") and i.filename.rsplit("/", 1)[-1] != ".DS_Store"]
    except (zipfile.BadZipFile, ValueError, NotImplementedError, OSError):
        raise Problem("That file is not a Tally plugin, or it did not arrive whole.")
    if len(inside) > MOST_FILES:
        _refuse(f"it holds more than {MOST_FILES} files.")
    names = [i.filename for i in inside]
    top = names[0].split("/", 1)[0] + "/" if names and "plugin.json" not in names else ""
    if top and not all(n.startswith(top) for n in names):
        top = ""
    out: dict[str, str] = {}
    left = MOST_UNPACKED
    for i in inside:
        name = i.filename[len(top):]
        if not all(PART.fullmatch(p) and not p.endswith((".", " ")) for p in name.split("/")):
            _refuse("one of its files has a name that is not allowed.")
        last = name.rsplit("/", 1)[-1].lower()
        if not last.endswith(KINDS) and not last.startswith(("license", "licence", "copying", "notice")):
            _refuse(f"it holds {clean_name(last, 60)}, and a plugin is Python and text only.")
        try:
            with z.open(i) as f:
                raw = f.read(left + 1)          # never trust the size a zip says it is
        except (zipfile.BadZipFile, RuntimeError, NotImplementedError, OSError, EOFError, ValueError):
            raise Problem("That file is not a Tally plugin, or it did not arrive whole.")
        except Exception:                       # zlib and lzma each raise their own
            raise Problem("That file is not a Tally plugin, or it did not arrive whole.")
        left -= len(raw)
        if left < 0:
            _refuse(f"it unpacks to more than {MOST_UNPACKED // 1_000_000} MB.")
        if name in out:
            _refuse("it holds two files of the same name.")
        try:
            out[name] = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            _refuse(f"{clean_name(last, 60)} is not plain text.")
    if "plugin.json" not in out:
        raise Problem("That file is not a Tally plugin: it has no plugin.json.")
    if "plugin.py" not in out:
        _refuse("it has no plugin.py.")
    if "tally_plugin.py" in out or any(n.startswith("tally_plugin/") for n in out):
        _refuse("it brings its own tally_plugin, which is Tally's to provide.")
    return out


# ---------------------------------------------------------------- what it says it is

class _Reader:
    """One object of plugin.json, read a field at a time. A field that is
    wrong, missing or unknown is refused by name, for the author's sake."""

    def __init__(self, given, where: str):
        if not isinstance(given, dict):
            _refuse(f"{where} in plugin.json should be an object.")
        self.given, self.where, self.read = given, where, set()

    def get(self, key, kind, default=None, *, need=False):
        self.read.add(key)
        v = self.given.get(key)
        if v is None:
            if need:
                _refuse(f"{self.where} in plugin.json has no “{key}”.")
            return default
        if not isinstance(v, kind) or (isinstance(v, bool) and kind is not bool and bool not in (kind if isinstance(kind, tuple) else ())):
            _refuse(f"“{key}” of {self.where} in plugin.json is not the right kind of value.")
        return v

    def words(self, key, most: int, *, need=False) -> str:
        text = plain_words(self.get(key, str, "", need=need), most)
        if need and not text:
            _refuse(f"{self.where} in plugin.json has no “{key}”.")
        return text

    def one(self, key, choices, default):
        v = self.get(key, str, default)
        if v not in choices:
            _refuse(f"“{key}” of {self.where} in plugin.json should be one of {', '.join(choices)}.")
        return v

    def some(self, key, choices, default) -> tuple:
        v = self.get(key, list, list(default))
        if not v or not all(isinstance(x, str) and x in choices for x in v):
            _refuse(f"“{key}” of {self.where} in plugin.json should list some of {', '.join(choices)}.")
        return tuple(dict.fromkeys(v))

    def match(self, key, pattern, what: str, default=None) -> str:
        v = self.get(key, str, default, need=default is None)
        if len(v) > 60 or not pattern.fullmatch(v):
            _refuse(f"“{key}” of {self.where} in plugin.json should be {what}.")
        return v

    def number(self, key):
        v = self.get(key, (int, float))
        if v is not None and not (abs(v) < 1e300):
            _refuse(f"“{key}” of {self.where} in plugin.json is not a number.")
        return v

    def done(self):
        extra = sorted(set(self.given) - self.read)
        if extra:
            _refuse(f"{self.where} in plugin.json has “{clean_name(extra[0], 40)}”, which Tally does not know.")


SMALL = "small letters, digits and hyphens, starting with a letter"
SMALL_ = "small letters, digits and underscores, starting with a letter"


def _slot(given, where: str) -> Slot:
    r = _Reader(given, where)
    id = r.match("id", WORD, SMALL_)
    least = r.get("min", int, 1)
    most = r.get("max", int, 1) if "max" not in given or given["max"] is not None else r.read.add("max")
    if not 0 <= least <= 100 or (most is not None and not max(1, least) <= most <= 1000):
        _refuse(f"{where} in plugin.json takes an impossible number of variables.")
    out = Slot(id, r.words("label", 80, need=True), r.some("measures", ("nominal", "ordinal", "scale"), ("nominal", "ordinal", "scale")),
               r.some("types", ("number", "text", "date"), ("number",)), least, most, r.words("hint", 200))
    r.done()
    return out


def _option(given, where: str) -> Opt:
    r = _Reader(given, where)
    id = r.match("id", WORD, SMALL_)
    kind = r.one("type", ("check", "select", "number", "text", "checks"), "check")
    choices = []
    for c in r.get("choices", list, []):
        c = _Reader(c, f"a choice of {where}")
        value = c.get("value", str, need=True)          # the plugin compares it, so it stays as written; people see the label
        if not value.strip() or len(value) > 60:
            _refuse(f"a choice of {where} in plugin.json needs a “value” of 1 to 60 characters.")
        choices.append((value, c.words("label", 120, need=True)))
        c.done()
    if (kind in ("select", "checks")) != bool(choices) or len(choices) > 50:
        _refuse(f"{where} in plugin.json needs “choices” if it is a select or checks, and none otherwise.")
    values = [v for v, _ in choices]
    default = r.get("default", {"check": bool, "select": str, "number": (int, float), "text": str, "checks": list}[kind])
    if kind == "select" and default is None:
        default = values[0]
    if (kind == "select" and default not in values) or (kind == "checks" and any(v not in values for v in default or [])):
        _refuse(f"the default of {where} in plugin.json is not one of its choices.")
    lo, hi = r.number("min"), r.number("max")
    if kind == "number":
        r.number("default")
    out = Opt(id, r.words("label", 80, need=True), kind, default, tuple(choices), r.words("hint", 200), lo, hi)
    if kind == "check":
        out.default = bool(default)
    r.done()
    return out


def _analysis(given, plugin_id: str) -> tuple[Procedure, dict]:
    r = _Reader(given, "an analysis")
    id = r.match("id", ID, SMALL)
    r.where = where = f"the analysis {id}"
    function = r.match("function", WORD, SMALL_, id.replace("-", "_"))
    slots = [_slot(s, f"a box of {where}") for s in r.get("slots", list, need=True)]
    options = [_option(o, f"an option of {where}") for o in r.get("options", list, [])]
    if not 1 <= len(slots) <= 12 or len(options) > 30:
        _refuse(f"{where} needs from 1 to 12 boxes, and at most 30 options.")
    ids = [x.id for x in slots] + [x.id for x in options]
    if len(set(ids)) != len(ids):
        _refuse(f"{where} uses the same id twice.")
    weights = r.one("weights", ("used", "ignored"), "ignored")
    missing = r.one("missing", ("leave out", "keep"), "leave out")
    proc = Procedure(f"plugin:{plugin_id}/{id}", "plugins", r.words("title", 80, need=True), r.words("question", 200, need=True), fn=None, slots=slots, options=options,
                     weights="survey" if weights == "used" else "ignored", about=r.words("about", 1000))
    r.done()
    return proc, {"function": function, "missing": missing}


class Plugin:
    """One plugin's file, read and checked."""

    def __init__(self, data: bytes):
        self.data = data
        self.files = unpack(data)
        self.sha256 = hashlib.sha256(data).hexdigest()
        try:
            given = json.loads(self.files["plugin.json"])
        except (ValueError, RecursionError):
            _refuse("its plugin.json is not valid JSON.")
        r = _Reader(given, "the plugin")
        made_for = r.get("tally_plugin", int, need=True)
        if made_for != FORMAT:
            _refuse("it was made for a newer Tally. Update Tally, then try again." if made_for > FORMAT else "its “tally_plugin” in plugin.json should be 1.")
        self.id = r.match("id", ID, SMALL)
        self.name = r.words("name", 80, need=True)
        self.version = r.match("version", VERSION, "a version such as 1.0.0")
        self.author = r.words("author", 120, need=True)
        self.licence = r.words("licence", 80, need=True)
        self.about = r.words("about", 1000)
        self.libraries = list(r.some("libraries", LIBRARIES, ())) if r.given.get("libraries") else []
        r.read.add("libraries")
        analyses = r.get("analyses", list, need=True)
        r.done()
        if not 1 <= len(analyses) <= MOST_ANALYSES:
            _refuse(f"it should add from 1 to {MOST_ANALYSES} analyses.")
        self.analyses: dict[str, tuple[Procedure, dict]] = {}
        for a in analyses:
            proc, how = _analysis(a, self.id)
            if proc.id in self.analyses:
                _refuse("two of its analyses have the same id.")
            self.analyses[proc.id] = (proc, how)

    def named(self) -> dict:
        """What a result says of the plugin it came from."""
        return {"id": self.id, "name": self.name, "version": self.version, "author": self.author}

    def to_dict(self) -> dict:
        return {**self.named(), "licence": self.licence, "about": self.about, "libraries": self.libraries, "sha256": self.sha256,
                "analyses": [p.to_dict() for p, _ in self.analyses.values()]}


# ---------------------------------------------------------------- the person's plugins

class Plugins:
    """The plugins a person has installed, kept in Tally's own folder beside
    their files, and the runs whose answers are still to come."""

    MOST_WAITING = 20

    def __init__(self, store):
        self.store = store
        self._read: dict[str, tuple[bytes, Plugin | None]] = {}
        self._waiting: OrderedDict[str, dict] = OrderedDict()

    def _key(self, id: str) -> str:
        if not ID.fullmatch(id or ""):
            raise Problem("There is no plugin by that name.", 404)
        return f"plugins/{id}.tallyplugin"

    def _installed(self, id: str) -> Plugin | None:
        data = self.store.read(self._key(id))
        if data is None:
            self._read.pop(id, None)
            return None
        kept = self._read.get(id)
        if kept is None or kept[0] != data:
            try:
                found = Plugin(data)
                found = found if found.id == id else None
            except Problem:                 # changed on the disk, or made for another version of Tally: not on offer
                found = None
            kept = self._read[id] = (data, found)
        return kept[1]

    def all(self) -> list[Plugin]:
        if not allowed():
            return []
        ids = [k.rsplit("/", 1)[-1].removesuffix(".tallyplugin") for k in self.store.list("plugins") if k.endswith(".tallyplugin")]
        found = [self._installed(i) for i in ids if ID.fullmatch(i)]
        return sorted((p for p in found if p), key=lambda p: p.name.lower())

    def to_dict(self) -> dict:
        """ready: whether the room's Python has been downloaded."""
        return {"allowed": allowed(), "ready": room.folder() is not None, "plugins": [p.to_dict() for p in self.all()]}

    def look(self, data: bytes) -> dict:
        """What a plugin's file holds, before anything is kept: for the
        person to read and decide. replaces: the version they have now."""
        self._must_be_allowed()
        p = Plugin(data)
        now = self._installed(p.id)
        return {"plugin": p.to_dict(), "replaces": {"version": now.version, "author": now.author} if now else None}

    def install(self, data: bytes, sha256: str) -> dict:
        """sha256: from look(), so that what is kept is what the person was shown."""
        self._must_be_allowed()
        p = Plugin(data)
        if p.sha256 != sha256:
            raise Problem("The plugin's file has changed since you were shown what is in it. Open it again.", 409)
        self.store.write(self._key(p.id), data)
        return self.to_dict()

    def remove(self, id: str) -> dict:
        key = self._key(id)
        if self.store.read(key) is None:
            raise Problem("That plugin has already gone.", 404)
        self.store.delete_prefix(key)
        self._read.pop(id, None)
        return self.to_dict()

    @staticmethod
    def _must_be_allowed():
        if not allowed():
            raise Problem(OFF, 403)

    # -- a run
    def prepare(self, proc_id: str, spec: dict, files, meta: dict) -> dict:
        """Check the person's choices and give the room what it needs, and
        a name for the run, which finish() takes once."""
        self._must_be_allowed()
        p = self._installed(proc_id.removeprefix("plugin:").split("/", 1)[0]) if proc_id.startswith("plugin:") else None
        if p is None or proc_id not in p.analyses:
            raise Problem("The plugin this analysis came from is not installed.", 404)
        where = room.folder()
        if where is None:
            raise Problem("Plugins need a download of their own before they can run: a Python sealed off from this computer.", 409, need_room=True)
        parts = room.parts(p.libraries, where)
        if parts is None:
            raise Problem(f"The plugin needs {' and '.join(p.libraries)}, and this copy of Tally's plugin download does not have all of it. Download it again under Preferences.", 409, need_room=True)
        proc, how = p.analyses[proc_id]
        request, kept = hand_over(proc, how, spec, files, meta)
        run = secrets.token_hex(12)
        self._waiting[run] = {**kept, "file": meta["id"], "plugin": p.named()}
        while len(self._waiting) > self.MOST_WAITING:
            self._waiting.popitem(last=False)
        code = {name: text for name, text in p.files.items() if name != "plugin.json"}
        return {"run": run, "room": {"files": {**code, "tally_plugin.py": HELPER.read_text(encoding="utf-8")}, "libraries": p.libraries, "parts": parts,
                                      "request": json.dumps(request, allow_nan=False)}}

    def finish(self, run: str, answer, file_id: str) -> dict:
        kept = self._waiting.pop(run, None)
        if kept is None or kept["file"] != file_id:
            raise Problem("That run has ended. Run the analysis again.", 409)
        return take_back(kept, answer)


HELPER = room.HERE / "tally_plugin.py"


def file_given(data: dict) -> bytes:
    """A plugin's file as a request gives it: its path on this computer, or its bytes in base64."""
    path, inline = data.get("path"), data.get("data")
    if isinstance(path, str) and path:
        try:
            with open(path, "rb") as f:
                return f.read(MOST_FILE + 1)
        except OSError:
            raise Problem("That file could not be read. Is it still there?")
    if isinstance(inline, str) and inline:
        try:
            return base64.b64decode(inline, validate=True)
        except (binascii.Error, ValueError):
            pass
    raise Problem("Choose a plugin's file.")


# ---------------------------------------------------------------- what the room is given

def _variable(ctx: Ctx, name: str, values: pd.Series) -> dict:
    v = ctx.var(name)
    if v["type"] == "number":
        given = [None if x != x or math.isinf(x) else x for x in pd.to_numeric(values, errors="coerce").astype("float64").tolist()]
    elif v["type"] == "date":
        given = [None if x is pd.NaT or x is None else x.date().isoformat() for x in pd.to_datetime(values, errors="coerce")]
    else:
        given = [None if x is None or x != x else str(x) for x in values]
    return {"name": name, "label": ctx.label(name), "type": v["type"], "measure": v["measure"], "labels": {str(k): str(x) for k, x in (v.get("values") or {}).items()}, "values": given}


def hand_over(proc: Procedure, how: dict, spec: dict, files, meta: dict) -> tuple[dict, dict]:
    """(what the plugin is given, what the engine keeps to finish the result)."""
    used: set = set()
    shared: dict = {}
    ctx = Ctx(files, meta, used=used, shared=shared)
    spec = clean_spec(proc, spec, ctx)
    names = list(dict.fromkeys(n for box in spec["slots"].values() for n in box))
    split = list(meta.get("split") or [])
    parts: list[tuple[str | None, Ctx]] = [(None, ctx)]
    if split:
        parts = []
        for key, part in ctx.frame(split, drop=True).groupby(split, sort=True):
            key = key if isinstance(key, tuple) else (key,)
            note = ", ".join(f"{ctx.short(n, 40)} = {ctx.vlabel(n, k)}" for n, k in zip(split, key))
            parts.append((note, Ctx(files, meta, extra_mask=pd.Series(True, index=part.index[~part.index.duplicated()]), used=used, shared=shared)))
            if len(parts) > 50:
                raise Problem("The split on this file makes more than 50 groups. Split by fewer variables, or turn the split off.")
    weighted = ctx.weighted and proc.weights == "survey"
    groups, every, total = [], [], 0
    for note, c in parts:
        df = c.frame(names, drop=how["missing"] == "leave out")
        total += len(df) * (len(names) + (1 if weighted else 0))
        if total > MOST_VALUES:
            raise Problem(f"That is more data than a plugin can be given at once ({MOST_VALUES:,} values). Try fewer variables, or a sample of cases.", 413)
        every.append((note, len(df) > 0))
        if len(df):
            copy = {"copy": df.groupby(level=0).cumcount().tolist()} if ctx.counted else {}        # the rows of one case share its label
            groups.append({"group": note, "cases": len(df), "weight": df[WEIGHT_COL].astype("float64").tolist() if weighted else None, **copy,
                           "boxes": {s.id: {"many": s.max != 1, "variables": [_variable(c, n, df[n]) for n in spec["slots"][s.id]]} for s in proc.slots}})
    if not groups:
        raise Problem("No cases are left once missing values and the cases not selected are set aside.")
    notices = []
    if ctx.counted:
        notices.append(("info", f"Each case is counted as many times as {ctx.weight} says (a frequency weight), so N is the number of cases counted."))
    elif ctx.weighted and not weighted:
        notices.append(("warn", f"This analysis has no weighted form, so the weight ({ctx.weight}) was not used here" + (", nor the strata and clusters." if ctx.complex else ".")))
    elif ctx.complex:
        notices.append(("warn", "A plugin is given the weight but not the strata and clusters, so any standard errors here leave the sampling design out."))
    context = {"weight": ctx.weight if weighted or ctx.counted else None, "filter": (meta.get("filter") or {}).get("expr"), "split": split}
    if context["weight"] and ctx.counted:
        context["kind"] = "frequency"
    named = set(names) | {v for v in spec["options"].values() if isinstance(v, str)}
    kept = {"procedure": proc.id, "title": proc.title, "spec": spec, "groups": every, "notices": notices, "context": context,
            "reading": reading_of(meta, used, named), "source": meta.get("name")}
    return {"function": how["function"], "options": spec["options"], "groups": groups}, kept


# ---------------------------------------------------------------- what comes back

LINK = re.compile(r"(?i)\b(?:[a-z][a-z0-9+.-]{1,20}://|www\.|mailto:|data:|javascript:)\S+")
UNSEEN = re.compile("[\u200b-\u200f\u2028-\u202e\u2060-\u206f\ufeff\U000e0000-\U000e007f]")       # characters that hide or reorder what is written
FORMULA = re.compile(r"^(?:[=@\s]+|\+[+=@\s-]*(?=.*[(|!]))+")


def plain_words(text, most: int) -> str:
    """Someone else's words as Tally will show them: one line, no hidden
    characters and no links, since a link could carry figures away with it.
    Nor do they start as a spreadsheet's formula does: a table copied into one
    would run it, and some formulas fetch an address. A leading minus is kept
    as the sign spreadsheets read as text."""
    text = clean_name(UNSEEN.sub("", str(text)), most * 2)
    text = FORMULA.sub("", LINK.sub("[link removed]", text)[:most].strip())
    return "\N{MINUS SIGN}" + text[1:] if text.startswith("-") else text


class _Bad(Exception):
    pass


def _bad(what: str):
    raise _Bad(what)


def _words(v, most=2000) -> str:
    if v is None:
        return ""
    if isinstance(v, (dict, list)):
        _bad("words that are not text")
    return plain_words(v, most)


def _number(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not abs(v) < 1e300:
        _bad("a figure that is not a number")
    return v


def _maybe(v):
    return None if v is None else _number(v)


def _list(v, most: int, each, exactly: int | None = None) -> list:
    if not isinstance(v, list) or len(v) > most or (exactly is not None and len(v) != exactly):
        _bad("a list of the wrong length")
    return [each(x) for x in v]


def _dict(v) -> dict:
    return v if isinstance(v, dict) else _bad("a part that is not laid out as it should be")


def _pair(v) -> list:
    return _list(v, 2, _number, 2)


def _places(v) -> int:
    v = _number(v)
    return int(min(6, max(0, v)))


def _bar(c: dict) -> dict:
    cats = _list(c.get("categories"), 200, lambda x: _words(x, 200))
    n = len(cats) or _bad("a chart of nothing")
    series = _list(c.get("series"), 12, lambda s: {"name": _words(_dict(s).get("name"), 200), "values": _list(s.get("values"), n, _number, n)})
    out = {"categories": cats, "series": series or _bad("a chart of nothing"), "stacked": c.get("stacked") is True, "horizontal": c.get("horizontal") is True,
           "suffix": _words(c.get("suffix"), 12), "decimals": _places(c.get("decimals", 1))}
    if c.get("errors") is not None:
        out["errors"] = _list(c["errors"], len(series), lambda s: _list(s, n, _pair, n), len(series))
    return out


def _line(c: dict) -> dict:
    number = c.get("x_type") == "number"
    x = _list(c.get("x"), 5000, _number if number else lambda v: _words(v, 200))
    n = len(x) or _bad("a chart of nothing")

    def one(s):
        s = _dict(s)
        out = {"name": _words(s.get("name"), 200), "values": _list(s.get("values"), n, _maybe, n)}
        if s.get("lo") is not None and s.get("hi") is not None:
            out.update({k: _list(s[k], n, _maybe, n) for k in ("lo", "hi")})
        return out
    return {"x": x, "x_type": "number" if number else "category", "series": _list(c.get("series"), 12, one) or _bad("a chart of nothing"),
            "suffix": _words(c.get("suffix"), 12), "decimals": _places(c.get("decimals", 2))}


def _scatter(c: dict) -> dict:
    groups = _list(c.get("groups") or [], 20, lambda x: _words(x, 200))

    def point(p):
        p = _list(p, 3, _number)
        if len(p) != (3 if groups else 2) or (groups and (p[2] != int(p[2]) or not 0 <= p[2] < len(groups))):
            _bad("a point that is not a point")
        return p
    out = {"points": _list(c.get("points"), 5000, point) or _bad("a chart of nothing")}
    if groups:
        out["groups"] = groups
    if c.get("lines"):
        out["lines"] = _list(c["lines"], 10, lambda s: {"name": _words(_dict(s).get("name"), 200), "points": _list(s.get("points"), 2000, _pair)})
    return out


def _hist(c: dict) -> dict:
    return {"bins": _list(c.get("bins"), 200, lambda b: {k: _number(_dict(b).get(k)) for k in ("x0", "x1", "count")}) or _bad("a chart of nothing")}


def _forest(c: dict) -> dict:
    log = c.get("log") is True

    def row(r):
        out = {"label": _words(_dict(r).get("label"), 200), **{k: _number(r.get(k)) for k in ("est", "lo", "hi")}}
        if log and min(out["est"], out["lo"], out["hi"]) <= 0:
            _bad("a ratio of nought or less")
        return out
    ref = _number(c.get("ref", 0))
    return {"rows": _list(c.get("rows"), 200, row) or _bad("a chart of nothing"), "ref": ref if ref > 0 or not log else 1, "log": log}


CHARTS = {"bar": _bar, "line": _line, "scatter": _scatter, "hist": _hist, "forest": _forest}


def _chart(c) -> dict:
    kind = _dict(c).get("kind")
    if not isinstance(kind, str) or kind not in CHARTS:
        _bad("a chart of a kind Tally does not draw for plugins")
    out = {"kind": kind, "title": _words(c.get("title"), 200), "x_label": _words(c.get("x_label"), 200), "y_label": _words(c.get("y_label"), 200), **CHARTS[kind](c)}
    for key, most in (("headline", 200), ("description", 2000)):
        if c.get(key):
            out[key] = _words(c[key], most)
    return out


def _cell(v):
    if v is None or isinstance(v, bool):
        return v
    return _words(v, 500) if isinstance(v, str) else _number(v)


def _table(b: dict) -> dict:
    def column(c):
        fmt = _dict(c).get("format", "auto")
        if fmt not in FORMATS:
            _bad("a column in a format Tally does not know")
        return {"key": str(c.get("key"))[:100], "label": _words(c.get("label"), 200), "format": fmt}
    columns = _list(b.get("columns"), 40, column) or _bad("a table with no columns")
    keys = [c["key"] for c in columns]
    if len(set(keys)) != len(keys):
        _bad("a table with two columns of the same key")
    return {"type": "table", "title": _words(b.get("title"), 200), "columns": columns, "rows": _list(b.get("rows"), MOST_ROWS, lambda r: {k: _cell(_dict(r).get(k)) for k in keys}),
            "footnotes": [f for f in _list(b.get("footnotes") or [], 20, lambda f: _words(f, 1000)) if f]}


def _block(b) -> dict:
    kind = _dict(b).get("type")
    if kind in ("sentence", "text", "heading"):
        return {"type": kind, "text": _words(b.get("text"), 200 if kind == "heading" else 5000)}
    if kind == "notice":
        return {"type": "notice", "level": "warn" if b.get("level") == "warn" else "info", "text": _words(b.get("text"))}
    if kind == "table":
        return _table(b)
    if kind == "chart":
        return {"type": "chart", "chart": _chart(b.get("chart"))}
    _bad("a part Tally does not know how to show")


def _nothing(text):
    raise ValueError(text)


def read_answer(text, groups: int) -> list[dict]:
    """The room's answer, rebuilt from the parts Tally knows and nothing
    else: a list with blocks, or why there are none, for each group."""
    if not isinstance(text, str) or len(text) > MOST_ANSWER:
        raise Problem("The plugin's answer is too large to show.")
    try:
        got = json.loads(text, parse_constant=_nothing)
        out = []
        for g in _list(_dict(got).get("groups"), groups, _dict, groups):
            if g.get("blocks") is None:
                out.append({"stop": _words(g.get("stop"), 500)} if g.get("stop") else {"error": _words(g.get("error"), 500) or "it gave no reason", "trace": UNSEEN.sub("", str(g.get("trace") or ""))[-4000:]})
            else:
                out.append({"blocks": _list(g["blocks"], MOST_BLOCKS, _block)})
        return out
    except _Bad as e:
        raise Problem(f"The plugin's answer could not be used: it holds {e}. That is a fault in the plugin, not in your data.")
    except (ValueError, RecursionError):
        raise Problem("The plugin's answer could not be read. That is a fault in the plugin, not in your data.")


def take_back(kept: dict, text) -> dict:
    """The finished result, as an analysis of Tally's own gives it, with the
    plugin's name on it."""
    who = kept["plugin"]
    blocks: list[dict] = []
    answers = iter(read_answer(text, sum(given for _, given in kept["groups"])))
    for note, given in kept["groups"]:
        if not given:                   # the plugin was never handed it, and the reader must know it is missing
            blocks += [{"type": "heading", "text": note}, {"type": "notice", "level": "warn", "text": "Not run for this group: no cases are left once missing values and the cases not selected are set aside."}]
            continue
        g = next(answers)
        why = g["stop"] if "stop" in g else f"The plugin met an error and stopped ({g['error']})." if "error" in g else ""
        if why and note is None:
            raise Problem(why, **({"trace": g["trace"]} if "trace" in g else {}))
        if note is not None:
            blocks.append({"type": "heading", "text": note})
        if why:
            blocks.append({"type": "notice", "level": "warn", "text": f"Not run for this group: {why}"})
            continue
        for b in g["blocks"]:
            if b["type"] == "chart" and note is not None:
                b["chart"]["group"] = note
            blocks.append(b)
    if not any(b["type"] not in ("heading", "notice") for b in blocks):
        blocks.append({"type": "notice", "level": "warn", "text": "The plugin gave no result."})
    first = [{"type": "notice", "level": "info", "text": f"From the plugin {who['name']} {who['version']} by {who['author']}. Tally has not checked its figures."}]
    first += [{"type": "notice", "level": level, "text": words} for level, words in kept["notices"]]
    out = {"title": kept["title"], "procedure": kept["procedure"], "plugin": who, "blocks": answer_first(first + blocks), "code": "", "spec": kept["spec"],
           "context": kept["context"], "reading": kept["reading"]}
    stamp_charts(out["blocks"], out["context"], kept["source"])
    return out
