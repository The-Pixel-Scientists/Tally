"""SPSS syntax used on the open file: the commands that describe data (labels,
missing codes, measures, names) and the plain ones that change it (RECODE,
AUTORECODE, COUNT, COMPUTE, IF, SELECT IF, FILTER).

Data archives send a plain data file with a page of syntax that labels it, and
people who move from SPSS have years of their own. What Tally reads it does as
SPSS would; whatever it does not read is left out and said, with its line, and
never guessed at. Written from IBM's Command Syntax Reference.

read(text) gives the commands; Work(meta, df).run(commands) does them, on the
whole file or, to show what would happen, on its first cases.
"""

from __future__ import annotations

import ast
import json
import re

import numpy as np
import pandas as pd

from .datasets import NAME_RE, Problem, apply_missing, build_variables, clean_name, code_key, count_answers, missing_mask, numbers_for, once_trimmed, safe_var_name
from .expressions import FormulaError, evaluate, parse
from .expressions import mask as formula_mask

MOST_TEXT = 4 * 1024 * 1024
MOST_LISTED = 5             # variables named in a sentence before the rest are counted

MACRO = "!ENDDEFINE"
# Commands that end only at a word of their own, whatever is inside. (first words, last words, what to say)
RAW = [("BEGIN DATA", "END DATA"), ("BEGIN PROGRAM", "END PROGRAM"), ("BEGIN GPL", "END GPL"), ("DEFINE", MACRO)]
BLOCKS = {"DO IF": "END IF", "DO REPEAT": "END REPEAT", "LOOP": "END LOOP", "INPUT PROGRAM": "END INPUT PROGRAM", "MATRIX": "END MATRIX"}
READS = ("VARIABLE LABELS", "VALUE LABELS", "ADD VALUE LABELS", "MISSING VALUES", "VARIABLE LEVEL", "RENAME VARIABLES", "FORMATS", "PRINT FORMATS",
         "RECODE", "AUTORECODE", "COUNT", "COMPUTE", "IF", "SELECT IF", "FILTER", "USE ALL", "NUMERIC", "STRING")
DESCRIBES = {"VARIABLE LABELS", "VALUE LABELS", "ADD VALUE LABELS", "MISSING VALUES", "VARIABLE LEVEL", "FORMATS", "PRINT FORMATS"}     # and leave the data alone
# Nothing here changes a result, so nothing is said of it.
QUIET = ("EXECUTE", "TITLE", "SUBTITLE", "SET", "SHOW", "PRESERVE", "RESTORE", "WRITE FORMATS", "VARIABLE WIDTH", "VARIABLE ALIGNMENT", "VARIABLE ROLE",
         "DATASET NAME", "FILE HANDLE", "DISPLAY", "OUTPUT", "CD", "NEW FILE", "FILE LABEL", "DOCUMENT", "CACHE", "BEGIN DATA", "END DATA")
OPENS = ("GET", "DATA LIST", "GET DATA", "INPUT PROGRAM", "IMPORT")
MOVES = ("MATCH FILES", "ADD FILES", "UPDATE", "AGGREGATE", "VARSTOCASES", "CASESTOVARS", "STAR JOIN", "FLIP", "DATASET COPY", "DATASET DECLARE", "DATASET CLOSE")
ELSEWHERE = {
    "WEIGHT": "Tally asks what kind of weight it is. Switch it on under Change, Weight cases.",
    "SPLIT FILE": "Set it under Change, Split the output.",
    "SORT CASES": "The order of the cases does not change a result.",
    "SAVE": "Tally keeps the file itself. Use Download to save a copy.",
    "DELETE VARIABLES": "Nothing is deleted. Choose the variables in the Variables view to delete them.",
}
ANALYSES = ("FREQUENCIES", "DESCRIPTIVES", "CROSSTABS", "MEANS", "T-TEST", "ONEWAY", "UNIANOVA", "GLM", "ANOVA", "CORRELATIONS", "NONPAR CORR", "NPAR TESTS", "REGRESSION",
            "LOGISTIC REGRESSION", "NOMREG", "PLUM", "GENLIN", "MIXED", "FACTOR", "RELIABILITY", "CTABLES", "TABLES", "EXAMINE", "GRAPH", "GGRAPH", "CLUSTER", "QUICK CLUSTER",
            "TWOSTEP CLUSTER", "DISCRIMINANT", "KM", "COXREG", "MULT RESPONSE", "PARTIAL CORR", "SUMMARIZE", "REPORT", "LIST", "ROC", "CSDESCRIPTIVES", "CSTABULATE", "CODEBOOK", "NPTESTS")
EVERY = sorted({*READS, *QUIET, *OPENS, *MOVES, *ELSEWHERE, *ANALYSES, *BLOCKS, *BLOCKS.values(), *(a for a, _ in RAW), "TEMPORARY", "RANK", "VECTOR", "LEAVE",
                "ELSE IF", "ELSE", "COMMENT", "MRSETS", "DATASET ACTIVATE", "VARIABLE ATTRIBUTE", "DATAFILE ATTRIBUTE", "APPLY DICTIONARY", "SAMPLE", "N OF CASES", "MVA", "WRITE", "PRINT", "INCLUDE", "INSERT"},
               key=lambda c: -len(c.split()))

TOKEN = re.compile(r"""\s+|(?P<text>'(?:[^']|'')*'|"(?:[^"]|"")*")|(?P<number>(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?(?![\w@#$]))|(?P<name>[^\W\d][\w.@#$]*|[@#$][\w.@#$]*)|(?P<sign>\*\*|<=|>=|<>|~=|.)""", re.S)


class NotRead(Exception):
    """A command, or a part of one, that Tally leaves out. The words say why."""


# ---------------------------------------------------------------- the text as commands

def _line(text: str) -> tuple[str, bool]:
    """A line without its /* comment */, and whether a full stop ends the
    command there. A quote never runs over a line in SPSS."""
    out, quote, i = [], "", 0
    while i < len(text):
        c = text[i]
        if quote:
            quote = "" if c == quote else quote
        elif c in "'\"":
            quote = c
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = len(text) if end < 0 else end + 2
            continue
        out.append(c)
        i += 1
    line = "".join(out).rstrip()
    ends = line.endswith(".") and not quote
    return (line[:-1] if ends else line), ends


def _starts(words: list[str], command: str) -> bool:
    """Whether these words begin that command. SPSS lets each be cut short to three letters."""
    full = command.split()
    return len(words) >= len(full) and all(w == f or (len(w) >= 3 and f.startswith(w)) for w, f in zip(words, full))


def _command(text: str) -> tuple[str, str]:
    """(the command's full name, or its first word when it is not one Tally knows, the rest of it)."""
    found = [(m[0].upper(), m.end()) for m in re.finditer(r"[^\s/=('\",]+", text)][:4]
    words = [w for w, _ in found]
    for command in EVERY:                       # the longest first
        if words == command.split() or _starts(words, command):
            return command, text[found[len(command.split()) - 1][1]:]
    if words and words[0] == "RENAME":
        return "RENAME VARIABLES", text[found[1 if len(words) > 1 and words[1].startswith("VAR") else 0][1]:]
    return (words[0] if words else ""), text[found[0][1]:] if found else ""


def read(text) -> list[dict]:
    """The commands in the text: {"line", "name", "rest"}. A command ends at a
    full stop that ends a line, or at an empty line."""
    if not isinstance(text, str) or not text.strip():
        raise Problem("Paste some SPSS syntax, or choose a syntax file.")
    if len(text) > MOST_TEXT:
        raise Problem("That is more syntax than Tally can read at once.")
    out: list[dict] = []
    held: list[str] = []
    began = 0
    until = None                # inside a block that only its own last words end

    def close():
        nonlocal held
        whole = "\n".join(held).strip()
        held = []
        if whole:
            name, rest = _command(whole)
            if name != "COMMENT":
                out.append({"line": began, "name": name, "rest": rest})

    for n, raw in enumerate(text.lstrip("\ufeff").splitlines(), 1):
        if until:
            # !ENDDEFINE can end the last line of the macro it closes; the others stand on a line of their own.
            if until in raw.upper() if until == MACRO else raw.strip().upper().startswith(until):
                until = None
            continue
        note = bool(re.match(r"\s*(\*|COMMENT\b)", held[0] if held else raw, re.I))
        line, ends = (raw.rstrip(), raw.rstrip().endswith(".")) if note else _line(raw)
        if not line.strip() and not ends:
            if not raw.strip():         # a line with only a comment on it does not end the command
                close()
            continue
        if not held:
            began = n
            line = re.sub(r"^[+\-.]\s*", "", line)      # a mark some old files begin a line with
        held.append("COMMENT" if note else line)
        for first, last in RAW:
            if len(held) == 1 and not note and re.match(first.replace(" ", r"\s+") + r"\b", line.strip(), re.I):
                close()
                out[-1]["open"] = False
                until = None if last == MACRO and last in raw.upper() else last
                break
        else:
            if ends:
                close()
    close()
    if until:                   # nothing ended it, so it took in all that followed
        next(c for c in reversed(out) if "open" in c)["open"] = True
    return out


def needs_data(commands: list[dict]) -> bool:
    """Whether any command reads or writes the data, and not only what is said of it."""
    return any(c["name"] == "DO IF" or c["name"] in READS and c["name"] not in DESCRIBES for c in commands)


# ---------------------------------------------------------------- a command as its words

def tokens(text: str) -> list[tuple[str, object]]:
    """[(kind, value)]: "text", "number", "name" or "sign". Texts joined with + are one."""
    out: list[tuple[str, object]] = []
    for m in TOKEN.finditer(text):
        kind, raw = m.lastgroup, m[0]
        if kind is None:
            continue
        if kind == "text":
            words = raw[1:-1].replace(raw[0] * 2, raw[0])
            if len(out) > 1 and out[-1] == ("sign", "+") and out[-2][0] == "text":
                out.pop()
                words = f"{out.pop()[1]}{words}"
            out.append(("text", words))
        elif kind == "number":
            out.append(("number", float(raw)))
        elif kind == "name":
            out.append(("name", raw.rstrip(".") or raw))
        else:
            out.append(("sign", raw))
    return out


class Reader:
    """The words of a command, taken one at a time."""

    def __init__(self, text: str):
        self.all, self.at = tokens(text), 0

    def __bool__(self):
        return self.at < len(self.all)

    def peek(self, ahead: int = 0) -> tuple[str, object]:
        return self.all[self.at + ahead] if self.at + ahead < len(self.all) else ("end", None)

    def take(self) -> tuple[str, object]:
        got = self.peek()
        self.at += 1
        return got

    def sign(self, *signs: str) -> bool:
        """Take the next word if it is one of these signs."""
        if self.peek()[0] == "sign" and self.peek()[1] in signs:
            self.at += 1
            return True
        return False

    def word(self, *words: str) -> bool:
        if self.peek()[0] == "name" and str(self.peek()[1]).upper() in words:
            self.at += 1
            return True
        return False

    def need(self, sign: str) -> None:
        if not self.sign(sign):
            raise NotRead(f"Tally expected “{sign}” and did not find it.")

    def names(self) -> list[str]:
        """Names up to something else, "a TO c" as ["a", "TO", "c"]."""
        out = []
        while True:
            if self.peek()[0] == "name":
                out.append(str(self.take()[1]))
            elif not (out and self.sign(",")):
                return out

    def value(self):
        """A number, signed or not, or a text; None when the next word is neither."""
        minus = self.peek() == ("sign", "-") and self.peek(1)[0] == "number"
        if minus:
            self.take()
        if self.peek()[0] in ("number", "text"):
            v = self.take()[1]
            return -v if minus else v.rstrip() if isinstance(v, str) else v
        return None


def listed(names: list[str]) -> str:
    more = len(names) - MOST_LISTED
    return ", ".join(names[:MOST_LISTED]) + (f" and {more:,} more" if more > 0 else "")


def several(n: int, thing: str = "variable") -> str:
    return f"{n:,} {thing}{'' if n == 1 else 's'}"


# ---------------------------------------------------------------- doing them

FUNCTIONS = {"ABS": "abs", "SQRT": "sqrt", "EXP": "exp", "LN": "ln", "LG10": "log10", "TRUNC": "trunc", "MIN": "min", "MAX": "max", "MEAN": "mean", "SUM": "sum", "SD": "sd",
             "MEDIAN": "median", "NVALID": "nvalid", "NMISS": "nmiss", "MISSING": "missing", "ANY": "any", "RANGE": "range"}
ONE = {"ABS", "SQRT", "EXP", "LN", "LG10", "MISSING", "SYSMIS"}         # take one value here: a second means something else in SPSS
WORDS = {"AND": "and", "OR": "or", "NOT": "not", "EQ": "=", "NE": "!=", "LT": "<", "LE": "<=", "GT": ">", "GE": ">="}
SIGNS = {"=": "=", "<>": "!=", "~=": "!=", "~": "not", "&": "and", "|": "or", **{s: s for s in ("<", ">", "<=", ">=", "+", "-", "*", "/", "**", "(", ")", ",")}}


MOST_REPEATED = 5000        # commands all the DO REPEATs of one syntax may come to, one inside another included


def repeated(c: dict, body: list[dict], among, most: int = MOST_REPEATED) -> list[list[dict]]:
    """The commands of a DO REPEAT, once for each round, with its stand-ins
    replaced: DO REPEAT v = q1 TO q3 /n = 1 TO 3. among(names): the variables
    of the file from one to another, or None when there are none so called.
    most: how many commands it may come to."""
    r, stands = Reader(c["rest"]), {}
    while r:
        if r.sign("/"):
            continue
        kind, name = r.take()
        if kind != "name" or str(name).upper() in stands:
            raise NotRead("What stands for what could not be read.")
        r.need("=")
        given: list[str] = []
        while r and not r.sign("/"):
            if r.sign(","):
                continue
            if r.peek()[0] == "name":
                names = r.names()
                if [n.upper() for n in names] == ["ALL"]:
                    raise NotRead("Tally does not repeat over ALL. List the variables.")
                given += among(names) or _stretch(names)
                continue
            v = r.value()
            if v is None:
                raise NotRead("What stands for what could not be read.")
            if isinstance(v, float) and r.word("TO"):
                last = r.value()
                if not isinstance(last, float) or not (v.is_integer() and last.is_integer() and 0 <= last - v < MOST_REPEATED):
                    raise NotRead("A run of numbers goes from one whole number up to another.")
                given += [str(n) for n in range(int(v), int(last) + 1)]
            else:
                given.append(code_key(v) if isinstance(v, float) else "'" + v.replace("'", "''") + "'")
        stands[str(name).upper()] = given
    rounds = {len(g) for g in stands.values()}
    if len(rounds) != 1 or not min(rounds):
        raise NotRead("Its lists are not the same length." if stands else "It repeats over nothing.")
    if len(body) * max(rounds) > most:
        raise NotRead("It comes to more commands than Tally can do at once.")

    def put(text: str, n: int) -> str:
        def swap(m: re.Match) -> str:
            bare = m[0].rstrip(".") or m[0]
            return stands[bare.upper()][n] + m[0][len(bare):] if m.lastgroup == "name" and bare.upper() in stands else m[0]
        return TOKEN.sub(swap, text)
    return [[{**x, "rest": put(x["rest"], n)} for x in body] for n in range(max(rounds))]


class Work:
    """The file as the commands change it. df: its data, or None when no
    command needs it (needs_data)."""

    def __init__(self, meta: dict, df: pd.DataFrame | None):
        self.meta, self.df = meta, df
        self.made: dict[str, str] = {}          # names given here that Tally spells another way
        self.empty: set[str] = set()            # variables NUMERIC or STRING has only named
        self.scratch: dict[str, str] = {}       # SPSS's #names, gone when the syntax ends: the name each has here, and its own
        self.mine: set[str] = set()             # variables this syntax made, whose measure and decimals follow their values ...
        self.said: set[tuple[str, str]] = set() # ... unless it has said what they are: (variable, "measure" or "decimals")
        self.by = (meta.get("filter") or {}).get("expr")        # the filter FILTER BY sets and FILTER OFF clears
        self.repeats = 0                        # how many commands DO REPEAT has come to so far
        self.where: pd.Series | None = None     # inside DO IF: the cases its commands are for
        self.kept: list[dict] = []              # what SELECT IF has kept, which nothing brings back
        self.done: list[dict] = []
        self.left: list[dict] = []

    # -- variables

    @property
    def variables(self) -> dict[str, dict]:
        return {v["name"]: v for v in self.meta["variables"]}

    def find(self, name: str) -> str | None:
        """The variable of this file that a name in the syntax means: SPSS
        does not mind capitals, and Tally may have had to respell it. A
        #name and a name without the # are never each other."""
        if name.startswith("#"):
            return self.made.get(name.lower())
        lower = {v.lower(): v for v in self.variables if v not in self.scratch}
        for wanted in (self.made.get(name.lower(), ""), name, safe_var_name(name, set())):
            if wanted.lower() in lower:
                return lower[wanted.lower()]
        return next((n for n, v in self.variables.items() if n not in self.scratch and once_trimmed(v, {"name": name})), None)

    def expand(self, names: list[str], again: bool = False) -> tuple[list[str], list[str]]:
        """(the variables a list means, the names that are not in the file). "a TO c" is every variable from a to c.
        again: one that is named twice is there twice."""
        order, found, absent = [v for v in self.variables if v not in self.scratch], [], []
        i = 0
        while i < len(names):
            if names[i].upper() == "ALL" and len(names) == 1:
                return order, []
            first = self.find(names[i])
            if i + 2 < len(names) and names[i + 1].upper() == "TO":
                last = self.find(names[i + 2])
                if first in order and last in order and order.index(first) <= order.index(last):
                    found += order[order.index(first):order.index(last) + 1]
                else:
                    absent.append(f"{names[i]} TO {names[i + 2]}")
                i += 3
                continue
            if first:
                found.append(first)
            else:
                absent.append(names[i])
            i += 1
        return found if again else list(dict.fromkeys(found)), absent

    def every(self, names: list[str]) -> list[str]:
        """The variables of a list that must all be there."""
        found, absent = self.expand(names)
        if absent:
            raise NotRead(f"There is no {listed(absent)} in this file.")
        if not found:
            raise NotRead("It names no variable.")
        return found

    def new_name(self, name: str) -> str:
        """The name a new variable gets: its own, or the nearest Tally takes."""
        taken = {v.lower() for v in self.variables}
        if name.startswith("#"):
            given = safe_var_name(f"tally_scratch_{len(self.scratch) + 1}", taken)
            self.scratch[given] = name
        else:
            given = name if NAME_RE.match(name) and name.lower() not in taken else ""
            given = given if given and safe_var_name(given, set()).lower() == given.lower() else safe_var_name(name, taken)
        self.made[name.lower()] = given
        self.mine.add(given)
        return given

    def shown(self, words: str) -> str:
        """Words for the person, with each #name as the syntax has it."""
        return re.sub(r"\btally_scratch_\d+\b", lambda m: self.scratch.get(m[0], m[0]), words)

    def put(self, name: str, data: pd.Series, **about) -> None:
        """A variable's data, new or changed, described again."""
        old = self.variables.get(name)
        frame = pd.DataFrame({name: data.reset_index(drop=True)})
        said = {k: v for k, v in (old or {}).items() if (name, k) in self.said}
        held = {k: v for k, v in (old or {}).items() if name not in self.mine or k not in ("measure", "decimals")}
        described = build_variables(frame, {name: {**held, **about, **said}})[0]
        self.touched(name)
        self.df[name] = data
        if old:
            self.meta["variables"] = [described if v["name"] == name else v for v in self.meta["variables"]]
        else:
            self.meta["variables"].append(described)
        self.empty.discard(name)

    def touched(self, name: str) -> None:
        """This variable's answers are about to read differently, so what
        SELECT IF found from them has to be kept as it was."""
        for k in self.kept:
            k["hold"] = k["hold"] or name in k["used"]

    def narrow(self) -> None:
        """The file's filter: FILTER's and every SELECT IF's together."""
        parts = [*([self.by] if self.by else []), *(k["expr"] for k in self.kept)]
        self.meta["filter"] = {"expr": parts[0] if len(parts) == 1 else " and ".join(f"({p})" for p in parts)} if parts else None

    def finish(self) -> None:
        """What only the whole of the syntax can settle."""
        held = [k for k in self.kept if k["hold"] or any(u in self.scratch for u in k["used"])]
        if held:
            stays = pd.concat([k["mask"] for k in held], axis=1).all(axis=1)
            self.made.pop("selected", None)
            name = self.new_name("selected")
            self.put(name, stays.astype("float64"), label="Cases kept by SELECT IF", measure="nominal", values={"1": "Kept", "0": "Set aside"})
            self.kept = [k for k in self.kept if k not in held] + [{"expr": f"{name} = 1", "used": [name], "hold": False}]
            self.narrow()
            for d in self.done:
                if any(d["line"] == k["line"] and d["command"] == "SELECT IF" for k in held):
                    d["say"] += f" Which they are is kept in a new variable, {name}, because what the condition reads changes later."
        if self.scratch:
            self.df = self.df.drop(columns=list(self.scratch))
            self.meta["variables"] = [v for v in self.meta["variables"] if v["name"] not in self.scratch]

    # -- the commands

    def run(self, commands: list[dict]) -> None:
        self.each(commands)
        self.finish()

    def each(self, commands: list[dict]) -> None:
        opened, block, depth, briefly, dataset, past = False, None, 0, False, None, 0
        for at, c in enumerate(commands):
            name = c["name"]
            if at < past:
                continue
            if block:
                depth += (name == block["name"]) - (name == BLOCKS[block["name"]])
                block = block if depth else None
                continue
            if c.get("open"):
                self.leave(c, f"Nothing says where it ends ({dict(RAW)[name]}), so everything after it is left out.")
                return
            if name in ("DO IF", "DO REPEAT") and not briefly and (end := self.end_of(commands, at)):
                opened, past = True, end + 1
                (self.do_do_if if name == "DO IF" else self.do_do_repeat)(c, commands[at + 1:end])
                continue
            if name in BLOCKS and name not in OPENS:
                block, depth = c, 1
                self.leave(c, f"Commands between {name} and {BLOCKS[name]} are not read, so nothing inside is done.")
                continue
            if name in QUIET:
                continue
            if name == "DATASET ACTIVATE":      # SPSS writes this before every command it pastes
                named = c["rest"].split()[:1]
                dataset = dataset or named
                if named == dataset:
                    continue
            if name in OPENS or name in MOVES or name == "DATASET ACTIVATE":
                if name == "INPUT PROGRAM":
                    block, depth = c, 1
                if name in OPENS and not opened and not self.done:
                    continue                    # the file this syntax opens is the one open here
                self.leave(c, "From here the syntax works on another file, so the rest is left out.")
                return
            opened = True
            if name in ANALYSES:
                briefly = False
                self.leave(c, "An analysis. Run it in the Analyse workspace.")
            elif name == "TEMPORARY":
                briefly = True
                self.leave(c, "What follows holds only for the next analysis, so it is left out.")
            elif briefly:
                self.leave(c, "It holds only for the next analysis (TEMPORARY).")
            elif name in ELSEWHERE:
                self.leave(c, ELSEWHERE[name])
            elif self.where is not None and name in ("SELECT IF", "FILTER", "USE ALL", "AUTORECODE", "RENAME VARIABLES"):
                self.leave(c, "SPSS does this to every case or none, so it has no place inside DO IF.")
            elif name in READS:
                try:
                    say = getattr(self, "do_" + name.lower().replace(" ", "_"))(c)
                    if say:
                        self.done.append({"line": c["line"], "command": name, "say": say if self.where is None or name not in ("COMPUTE", "IF", "RECODE", "COUNT") else f"{say} Only for the cases that DO IF chooses."})
                except (NotRead, FormulaError, Problem) as e:
                    self.leave(c, str(e))
            else:
                self.leave(c, "Tally does not read this command.")
        if block:
            self.leave(block, f"Nothing says where it ends ({BLOCKS[block['name']]}), so everything after it is left out.")

    @staticmethod
    def end_of(commands: list[dict], at: int) -> int | None:
        """Where the block that opens at this command ends, others like it inside it counted."""
        first, last, depth = commands[at]["name"], BLOCKS[commands[at]["name"]], 0
        for i in range(at, len(commands)):
            depth += (commands[i]["name"] == first) - (commands[i]["name"] == last)
            if not depth:
                return i
        return None

    def do_do_repeat(self, c: dict, body: list[dict]) -> None:
        """Each round's commands, one round after another, and then said once
        for each line of the syntax rather than once for each round."""
        def among(names):
            found, absent = self.expand(names, again=True)
            return None if absent else [self.scratch.get(n, n) for n in found]      # a #name as the syntax has it
        try:
            rounds = repeated(c, body, among, MOST_REPEATED - self.repeats)
            self.repeats += len(rounds) * len(body)
        except NotRead as e:
            return self.leave(c, f"{e} Nothing inside is done.")
        done, left, self.done, self.left = self.done, self.left, [], []
        for commands in rounds:
            self.each(commands)
        for before, now in ((done, self.done), (left, self.left)):
            lines: dict[tuple, list[dict]] = {}
            for x in now:
                lines.setdefault((x["line"], x["command"]), []).append(x)
            for alike in lines.values():
                key = "say" if "say" in alike[0] else "why"
                more = len(alike) - 1
                before.append({**alike[0], key: alike[0][key] + (f" And {more:,} more like it, from DO REPEAT." if more else "")})
        self.done, self.left = done, left

    def do_do_if(self, c: dict, body: list[dict]) -> None:
        """DO IF, ELSE IF and ELSE: each case goes to the first whose
        condition holds. As in SPSS, a case whose condition cannot be told,
        because an answer in it is missing, goes to none of them."""
        parts, depth = [(c, [])], 0
        for x in body:
            depth += (x["name"] == "DO IF") - (x["name"] == "END IF")
            if not depth and x["name"] in ("ELSE IF", "ELSE"):
                parts.append((x, []))
            else:
                parts[-1][1].append(x)
        outer = self.where
        waiting = outer if outer is not None else pd.Series(True, index=self.df.index)
        for i, (head, commands) in enumerate(parts):
            try:
                if head["name"] == "ELSE":
                    here = waiting
                    waiting = pd.Series(False, index=waiting.index)
                else:
                    r = Reader(head["rest"])
                    words, used = self.formula(r)
                    if r:
                        raise NotRead("The condition could not be read. Check its brackets.")
                    said = pd.to_numeric(evaluate(words, self.data(used)).astype("float64"), errors="coerce")
                    here = waiting & said.notna() & (said != 0)
                    waiting = waiting & (said == 0)
            except (NotRead, FormulaError, Problem, ValueError, TypeError) as e:
                self.leave(head, f"{e} Nothing from here to END IF is done.")
                break
            self.where = here
            self.each(commands)
            self.where = outer
        self.where = outer

    def only_here(self, new: pd.Series, name: str | None) -> pd.Series:
        """New values for the cases DO IF chose; the others keep what they had, or nothing."""
        if self.where is None:
            return new
        return new.where(self.where, self.df[name] if name else np.nan if pd.api.types.is_numeric_dtype(new) else None)

    def leave(self, c: dict, why: str) -> None:
        self.left.append({"line": c["line"], "command": c["name"], "why": self.shown(why)})

    def some(self, c: dict, names: list[str]) -> list[dict]:
        """The variables of a list that are in the file, for a command that
        only describes them; the others are said."""
        found, absent = self.expand(names)
        if absent:
            self.leave(c, f"There is no {listed(absent)} in this file.")
        by = self.variables
        return [by[n] for n in found]

    def do_variable_labels(self, c):
        r, asked, n = Reader(c["rest"]), [], 0
        while r:
            if r.sign("/", ","):
                continue
            kind, name = r.take()
            if kind != "name" or r.peek()[0] != "text":
                raise NotRead("Each variable needs a label in quotes after it.")
            asked.append((name, r.take()[1]))
        for name, label in asked:
            for v in self.some(c, [name]):
                v["label"] = clean_name(label, 400)
                n += 1
        return n and f"{several(n)} labelled."

    def do_value_labels(self, c, add=False):
        r, asked, touched = Reader(c["rest"]), [], []
        while r:
            if r.sign("/"):
                continue
            names, labels = r.names(), {}
            if not names:
                raise NotRead("It could not be read as variables, then each value and its label.")
            while (value := r.value()) is not None:
                r.sign(",")
                if r.peek()[0] != "text":
                    raise NotRead("Each value needs a label in quotes after it.")
                labels[code_key(value)] = clean_name(r.take()[1], 200)
                r.sign(",")
            if r and not r.sign("/"):
                raise NotRead("It could not be read as variables, then each value and its label.")
            asked.append((names, labels))
        for names, labels in asked:
            for v in self.some(c, names):
                if v["type"] == "date":
                    self.leave(c, f"{v['name']} is a date, and Tally keeps no labels on dates.")
                    continue
                v["values"] = {**(v["values"] if add else {}), **{k: b for k, b in labels.items() if b}}
                touched.append(v["name"])
        n = len(set(touched))
        return n and f"Values of {several(n)} labelled."

    def do_add_value_labels(self, c):
        return self.do_value_labels(c, add=True)

    def do_missing_values(self, c):
        r, asked, n = Reader(c["rest"]), [], 0
        while r:
            if r.sign("/", ","):
                continue
            names = r.names()
            r.need("(")
            codes, span = [], None
            while not r.sign(")"):
                if r.sign(","):
                    continue
                lo = None if r.word("LO", "LOWEST") else r.value()
                if r.word("THRU"):
                    span = [lo, None if r.word("HI", "HIGHEST") else r.value()]
                elif lo is None:
                    raise NotRead("A missing value here is not a number, a range or a text in quotes.")
                else:
                    codes.append(lo)
            asked.append((names, codes, span))
        for names, codes, span in asked:
            for v in self.some(c, names):
                if v["type"] == "date" or (v["type"] == "text" and span):
                    self.leave(c, f"{v['name']} is {'a date' if v['type'] == 'date' else 'text'}, so it cannot have {'missing codes' if v['type'] == 'date' else 'a range of them'} here.")
                    continue
                self.touched(v["name"])
                v["missing"], v["missing_range"] = list(codes), span
                count_answers(v)
                n += 1
        return n and f"Missing codes set for {several(n)}."

    def do_variable_level(self, c):
        r, asked, n = Reader(c["rest"]), [], 0
        while r:
            if r.sign("/", ","):
                continue
            names = r.names()
            r.need("(")
            level = str(r.take()[1]).lower()
            r.need(")")
            if level not in ("nominal", "ordinal", "scale"):
                raise NotRead("The level is not SCALE, ORDINAL or NOMINAL.")
            asked.append((names, level))
        for names, level in asked:
            for v in self.some(c, names):
                if v["type"] == "text" and level == "scale":
                    self.leave(c, f"{v['name']} is text, which cannot be a scale.")
                    continue
                v["measure"] = level
                self.said.add((v["name"], "measure"))
                n += 1
        return n and f"Measure set for {several(n)}."

    def do_formats(self, c):
        r, n = Reader(c["rest"]), 0
        while r:
            if r.sign("/", ","):
                continue
            names = r.names()
            r.need("(")
            shape = ""
            while r and not r.sign(")"):
                shape += str(r.take()[1])
            m = re.fullmatch(r"(?:F|COMMA|DOT|DOLLAR|PCT|N)?(\d+)(?:\.(\d*))?", shape, re.I)
            if not m:
                continue                # a date, or a text's width: neither is a choice in Tally
            for v in self.some(c, names):
                if v["type"] == "number":
                    v["decimals"] = min(10, int(m[2] or 0))
                    self.said.add((v["name"], "decimals"))
                    n += 1
        return n and f"Decimals set for {several(n)}."

    do_print_formats = do_formats

    def do_rename_variables(self, c):
        r, pairs = Reader(c["rest"]), []
        while r:
            if r.sign("/", ","):
                continue
            inside = r.sign("(")
            old = r.names()
            r.need("=")
            new = r.names() if inside else [str(r.take()[1])]
            if inside:
                r.need(")")
            old = self.every(old)
            if len(new) != len(old):
                raise NotRead("The two lists of names are not the same length.")
            pairs += zip(old, new)
        if not pairs:
            raise NotRead("It names no variable.")
        going = [a for a, _ in pairs]
        names = {}
        kept = {v.lower() for v in self.variables if v not in going}
        for a, b in pairs:
            if b.lower() in kept:
                raise NotRead(f"There is already a variable called {b}.")
            names[a] = b if NAME_RE.match(b) and safe_var_name(b, set()).lower() == b.lower() else safe_var_name(b, set(kept))
            kept.add(names[a].lower())
            self.made[b.lower()] = names[a]
        self.df = self.df.rename(columns=names)
        rename(self.meta, names)
        self.mine, self.empty = {names.get(n, n) for n in self.mine}, {names.get(n, n) for n in self.empty}
        self.said = {(names.get(n, n), what) for n, what in self.said}
        whole = re.compile(rf"""'[^']*'|"[^"]*"|\b(?:{'|'.join(map(re.escape, names))})\b""")      # a text in quotes is an answer, not a name
        for k in self.kept:
            k["expr"], k["used"] = whole.sub(lambda m: names.get(m[0], m[0]), k["expr"]), [names.get(n, n) for n in k["used"]]
        self.by = whole.sub(lambda m: names.get(m[0], m[0]), self.by) if self.by else None
        self.narrow()
        return f"{several(len(pairs))} renamed."

    def do_numeric(self, c, text=False):
        r, n = Reader(c["rest"]), 0
        while r:
            if r.sign("/", ","):
                continue
            names = _stretch(r.names())
            if not names:
                raise NotRead("It names no variable.")
            if r.sign("("):
                while r and not r.sign(")"):
                    r.take()
            for name in names:
                if self.find(name):
                    raise NotRead(f"There is already a variable called {name}.")
                given = self.new_name(name)
                self.put(given, pd.Series([None] * len(self.df), index=self.df.index, dtype="object" if text else "float64"))
                self.empty.add(given)
                n += 1
        return f"{several(n, 'new variable')} made, with nothing in {'it' if n == 1 else 'them'} yet."

    def do_string(self, c):
        return self.do_numeric(c, text=True)

    # -- formulas

    def formula(self, r: Reader, until: str | None = None) -> tuple[str, list[str]]:
        """An SPSS expression as a formula of Tally's, and the variables it
        uses. until: the bracket that closes it."""
        out: list[str] = []
        used: list[str] = []
        deep = 0
        while r:
            kind, v = r.peek()
            if kind == "sign" and v == ")" and deep == 0:
                break
            r.take()
            if kind == "number":
                out.append(code_key(v) if abs(v) < 1e15 else repr(v))
            elif kind == "text":
                out.append(json.dumps(v.rstrip(), ensure_ascii=False))
            elif kind == "sign":
                if v not in SIGNS:
                    raise NotRead(f"“{v}” has no meaning here that Tally knows.")
                deep += (v == "(") - (v == ")")
                if v == "**":           # 2 ** 3 ** 2 goes from left to right in SPSS, and the other way here
                    at = _operand(out)
                    if at and out[at - 1] == "**":
                        out.insert(_operand(out[:at - 1]), "(")
                        out.append(")")
                out.append(SIGNS[v])
            elif r.peek() == ("sign", "(") and str(v).upper() not in WORDS:
                r.take()
                words, more = self.call(str(v).upper(), r)
                out.append(words)
                used += more
            elif str(v).upper() in WORDS:
                out.append(WORDS[str(v).upper()])
            elif str(v).upper() == "$SYSMIS":
                out.append('number("")')
            elif str(v).upper() == "$CASENUM":
                out.append("rownum()")
            else:
                found = self.every([str(v)])[0]
                used.append(found)
                out.append(found)
        if deep or not out:
            raise NotRead("The formula could not be read. Check its brackets.")
        if until:
            r.need(until)
        words = " ".join(out)
        self.no_sums_with_dates(words, used)
        return words, used

    def no_sums_with_dates(self, words: str, used: list[str]) -> None:
        """SPSS holds a date as seconds, so (b - a) / 86400 is the days
        between two; Tally's b - a is days already. One date may be compared
        with another, or be there or not, which comes to the same in both."""
        dates = {u for u in used if self.variables[u]["type"] == "date"}
        for n in ast.walk(parse(words)) if dates else ():
            into = [n.left, n.right] if isinstance(n, ast.BinOp) else [n.operand] if isinstance(n, ast.UnaryOp) else n.args if isinstance(n, ast.Call) and n.func.id not in ("missing", "nvalid", "nmiss", "any", "range") else []
            if any(isinstance(x, ast.Name) and x.id in dates for x in into):
                raise NotRead("SPSS counts a date in seconds, and Tally does not, so a formula with a date is left out.")

    def call(self, name: str, r: Reader) -> tuple[str, list[str]]:
        """A function and what is in its brackets, already open."""
        plain, _, least = name.partition(".")
        if plain not in FUNCTIONS and plain not in ("RND", "MOD", "SYSMIS", "VARIANCE") or least and (not least.isdigit() or plain not in ("MEAN", "SUM", "SD", "VARIANCE", "MIN", "MAX", "MEDIAN")):
            raise NotRead(f"Tally has no function that does what {name} does.")
        given, used = [], []
        while not r.sign(")"):
            if not r:
                raise NotRead("The formula could not be read. Check its brackets.")
            if r.sign(","):
                continue
            if r.peek()[0] == "name" and str(r.peek(1)[1]).upper() == "TO":
                a, _, b = r.take(), r.take(), r.take()
                found = self.every([str(a[1]), "TO", str(b[1])])
                given += found
                used += found
                continue
            part = Reader("")
            deep = 0
            while r and not (deep == 0 and r.peek()[0] == "sign" and r.peek()[1] in (",", ")")):
                deep += (r.peek() == ("sign", "(")) - (r.peek() == ("sign", ")"))
                part.all.append(r.take())
            words, more = self.formula(part)
            if part:
                raise NotRead("The formula could not be read. Check its brackets.")
            given.append(words)
            used += more
        if not given or (plain in ONE and len(given) != 1) or (plain == "RANGE" and (len(given) < 3 or len(given) % 2 == 0)) or (plain in ("RND", "TRUNC") and len(given) > 2) or (plain == "MOD" and len(given) != 2):
            raise NotRead(f"Tally reads {plain} only with {'one value' if plain in ONE else 'another number of values'} in its brackets.")
        x = given[0]
        if plain in ("RND", "TRUNC"):   # a second value is what to round to a multiple of
            by = given[1] if len(given) == 2 else ""
            x = f"({x}) / ({by})" if by else x
            whole = f"{'round' if plain == 'RND' else 'trunc'}({x})"
            return f"({whole} * ({by}))" if by else whole, used
        if plain == "RANGE" and len(given) > 3:
            return "(" + " or ".join(f"range({x}, {lo}, {hi})" for lo, hi in zip(given[1::2], given[2::2])) + ")", used
        if plain == "MOD":              # and what is left over keeps the sign of what was divided
            return f"if(({x}) < 0, -mod(-({x}), {given[1]}), mod({x}, {given[1]}))", used
        if plain == "SYSMIS":
            v = self.variables.get(x)
            if v is None or v.get("missing") or v.get("missing_range"):
                raise NotRead(f"SYSMIS tells a blank from a missing code, and a formula in Tally does not. {x} has missing codes.")
            return f"missing({x})", used
        inside = f"(sd({', '.join(given)}) ** 2)" if plain == "VARIANCE" else f"{FUNCTIONS[plain]}({', '.join(given)})"
        if least and int(least) > 1:
            return f"if(nvalid({', '.join(given)}) >= {int(least)}, {inside})", used
        return inside, used

    def data(self, used: list[str]) -> pd.DataFrame:
        """The variables a formula uses, their missing codes blank."""
        names = list(dict.fromkeys(used)) or list(self.df.columns[:1])
        return apply_missing(self.df[names], {"variables": [v for v in self.meta["variables"] if v["name"] in names]})

    def do_compute(self, c, condition: tuple[str, list[str]] | None = None, r: Reader | None = None):
        r = r or Reader(c["rest"])
        kind, target = r.take()
        if kind != "name":
            raise NotRead("It does not name the variable to make.")
        r.need("=")
        words, used = self.formula(r)
        if r:
            raise NotRead("The formula could not be read. Check its brackets.")
        value = evaluate(words, self.data(used))
        value = value.astype("float64") if pd.api.types.is_bool_dtype(value) else value
        into = self.find(str(target))
        was = self.variables.get(into) if into else None
        text = not pd.api.types.is_numeric_dtype(value)
        if text and pd.api.types.is_datetime64_any_dtype(value):
            raise NotRead("SPSS counts a date in seconds, and Tally does not, so a formula with a date is left out.")
        if (was["type"] == "text") != text if was else text:
            raise NotRead(f"{target} {'is not a text variable' if text else 'is text'}, so it cannot hold the result.")
        value = self.only_here(value, into)
        if condition:
            value = value.where(formula_mask(condition[0], self.data(condition[1])), self.df[into] if into else np.nan)
        self.put(into or self.new_name(str(target)), value, decimals=None)
        if not was and str(target).startswith("#"):
            return f"{target} worked out{' where the condition holds' if condition else ''} (a working value, not kept)."
        return f"{self.shown(into or self.made[str(target).lower()])} {'changed' if was else 'made'}{' where the condition holds' if condition else ''}."

    def do_if(self, c):
        """IF condition target = value. The brackets round the condition may
        be left out, so it ends where a name follows something that is whole
        already, with an equals sign after it."""
        r = Reader(c["rest"])

        def whole(kind, v) -> bool:
            return kind in ("number", "text") or (kind, v) == ("sign", ")") or kind == "name" and str(v).upper() not in WORDS
        end = next((i for i in range(1, len(r.all) - 1) if r.all[i][0] == "name" and str(r.all[i][1]).upper() not in WORDS
                    and r.all[i + 1] == ("sign", "=") and whole(*r.all[i - 1])), None)
        if end is None:
            raise NotRead("It could not be read as a condition and what to do.")
        first, r.at = Reader(""), end
        first.all = r.all[:end]
        condition = self.formula(first)
        if first:
            raise NotRead("The condition could not be read. Check its brackets.")
        return self.do_compute(c, condition, r)

    # -- which cases

    def do_select_if(self, c):
        r = Reader(c["rest"])
        words, used = self.formula(r)
        if r:
            raise NotRead("The condition could not be read. Check its brackets.")
        mask = formula_mask(words, self.data(used))
        words = words[2:-2] if re.fullmatch(r"\( [^()]* \)", words) else words
        self.kept.append({"expr": words, "used": used, "mask": mask, "hold": False, "line": c["line"]})
        self.narrow()
        return f"Only cases where {self.shown(words)} are used. The others are set aside, not deleted."

    def do_filter(self, c):
        r = Reader(c["rest"])
        if r.word("OFF"):
            return self.do_use_all(c) or "There was no filter to switch off."
        r.word("BY")
        v = self.every([str(r.take()[1])])[0]
        if self.variables[v]["type"] != "number":
            raise NotRead(f"{v} is not a number.")
        if v in self.scratch:
            raise NotRead(f"{self.scratch[v]} is gone when the syntax ends, so it cannot be the filter.")
        self.by = f"{v} != 0"
        self.narrow()
        return f"Only cases where {v} is not 0 are used."

    def do_use_all(self, c):
        if not self.by:
            return None
        self.by = None
        self.narrow()
        return "The filter is off." + (" What SELECT IF set aside stays aside." if self.kept else "")

    # -- recode

    def do_recode(self, c):
        r, ready = Reader(c["rest"]), []
        while r:
            if r.sign("/"):
                continue
            names = r.names()
            if not names:
                raise NotRead("It names no variable.")
            rules = []
            while r.sign("("):
                rules.append(self.rule(r))
            into = _stretch(r.names()) if r.word("INTO") else []
            if r and not r.sign("/"):
                raise NotRead("It could not be read past its rules.")
            found = self.every(names)
            if not rules or into and len(into) != len(found):
                raise NotRead("It has no rules." if not rules else "The two lists of variables are not the same length.")
            clash = [i for i in into if self.find(i) and self.find(i) not in self.empty | self.mine]        # one made here can be added to
            if clash:
                raise NotRead(f"{listed(clash)} {'is' if len(clash) == 1 else 'are'} in this file already.")
            for i, name in enumerate(found):
                target = into[i] if into else None
                given = self.find(target) if target else name
                out = self.recoded(name, rules, kept=not target, into=self.df[given] if target and given else None)
                if not target or given:
                    kind = self.variables[given]["type"]
                    if (kind == "text") == pd.api.types.is_numeric_dtype(out):
                        raise NotRead(f"{given} is {'text' if kind == 'text' else 'a number'}, and the new values are not.")
                ready.append((given, target, self.only_here(out, given)))
        for given, target, out in ready:
            self.put(given or self.new_name(target), out)
        new = sum(1 for _, target, _ in ready if target)
        return f"{several(len(ready))} recoded{' into new ones' if new and new == len(ready) else ''}."

    def rule(self, r: Reader) -> tuple[list, object]:
        """One rule, its bracket already open: ([what to look for], the new value).
        What to look for: a value, (lo, hi), "MISSING", "SYSMIS" or "ELSE"."""
        look = self.looked_for(r, "=")
        new = ("SYSMIS",) if r.word("SYSMIS") else ("COPY",) if r.word("COPY") else r.value()
        if new is None:
            raise NotRead("A rule could not be read as old values, an equals sign and a new value.")
        r.need(")")
        return look, new

    def looked_for(self, r: Reader, end: str) -> list:
        """The old values of a rule, or the values COUNT counts, up to the sign that ends them."""
        wrong = "A rule could not be read as old values, an equals sign and a new value." if end == "=" else "The values to count could not be read."
        look: list = []
        while not r.sign(end):
            if r.sign(","):
                continue
            if end == "=" and r.word("CONVERT"):
                raise NotRead("Tally does not read CONVERT. Use Change, Read text as numbers.")
            word = str(r.peek()[1]).upper() if r.peek()[0] == "name" else ""
            if word in ("MISSING", "SYSMIS") or (word == "ELSE" and end == "="):
                r.take()
                look.append((word,))
                continue
            lo = -np.inf if r.word("LO", "LOWEST") else r.value()
            if r.word("THRU"):
                hi = np.inf if r.word("HI", "HIGHEST") else r.value()
                if not isinstance(lo, float) or not isinstance(hi, float):
                    raise NotRead("A range runs between two numbers.")
                look.append((lo, hi))
            elif lo is None or lo == -np.inf:
                raise NotRead(wrong)
            else:
                look.append(lo)
        if not look:
            raise NotRead(wrong)
        return look

    def held(self, name: str, look: list) -> pd.Series:
        """Which cases hold one of these values. As in SPSS, a value or a
        range takes in missing codes, and a range does not take in blanks."""
        s, v = self.df[name], self.variables[name]
        text = v["type"] == "text"
        if v["type"] == "date":
            raise NotRead(f"{name} is a date.")
        if any(isinstance(x, str) != text for x in look if not isinstance(x, tuple)):
            raise NotRead(f"{name} is {'text, and the old values are numbers' if text else 'a number, and the old values are texts'}.")
        if text and any(len(x) == 2 for x in look if isinstance(x, tuple)):
            raise NotRead(f"{name} is text, which has no ranges.")
        hit = pd.Series(False, index=s.index)
        for x in look:
            if x == ("ELSE",):
                hit |= True
            elif x == ("SYSMIS",):
                hit |= s.isna()
            elif x == ("MISSING",):
                hit |= s.isna() | missing_mask(s, v)
            elif isinstance(x, tuple):
                hit |= (s >= x[0]) & (s <= x[1])
            else:
                hit |= (s.str.rstrip() == x) if text and s.notna().any() else (s == x)
        return hit.fillna(False).astype(bool)

    def recoded(self, name: str, rules: list, kept: bool, into: pd.Series | None = None) -> pd.Series:
        """The new values, each case by the first rule it meets. As in SPSS,
        a range takes in missing codes but not blanks, and ELSE takes in both.
        kept: a value no rule names stays as it is, and is otherwise blank, or
        what into has when that variable is there already."""
        s = self.df[name]
        text = self.variables[name]["type"] == "text"
        hits = [self.held(name, look) for look, _ in rules]
        new = [n for _, n in rules if not isinstance(n, tuple)]
        copies = kept or any(n == ("COPY",) for _, n in rules)
        to_text = any(isinstance(n, str) for n in new) or (not new and text)
        if any(isinstance(n, str) != to_text for n in new) or (copies and to_text != text):
            raise NotRead("Its new values are partly texts and partly numbers.")
        out = s.copy() if kept else pd.Series([None if to_text else np.nan] * len(s), index=s.index, dtype="object" if to_text else "float64")
        if into is not None and pd.api.types.is_numeric_dtype(into) != to_text:
            out = into.copy()
        done = pd.Series(False, index=s.index)
        for hit, (_, to) in zip(hits, rules):
            hit = hit & ~done
            done |= hit
            out = out.where(~hit, s if to == ("COPY",) else (None if to_text else np.nan) if to == ("SYSMIS",) else to)
        return out

    # -- counting and coding

    def do_count(self, c):
        """COUNT made = q1 TO q5 (1, 2) q6 (LO THRU 3) /next = ...
        How many of the variables hold one of the values: never blank, and a
        missing code counts when it is one of them."""
        r, ready = Reader(c["rest"]), []
        while r:
            if r.sign("/"):
                continue
            kind, target = r.take()
            if kind != "name":
                raise NotRead("It does not name the variable to make.")
            r.need("=")
            total = pd.Series(0.0, index=self.df.index)
            asked = 0
            while r and not r.sign("/"):
                names = self.every(r.names())
                r.need("(")
                look = self.looked_for(r, ")")
                for name in names:
                    total += self.held(name, look)
                asked += 1
            if not asked:
                raise NotRead("It does not say what to count.")
            into = self.find(str(target))
            if into and self.variables[into]["type"] != "number":
                raise NotRead(f"{target} is not a number, so it cannot hold a count.")
            ready.append((into, str(target), self.only_here(total, into)))
        for into, target, total in ready:
            self.put(into or self.find(target) or self.new_name(target), total, decimals=0, measure="scale")
        return f"{listed([self.shown(self.find(target)) for _, target, _ in ready])} counted."

    def do_autorecode(self, c):
        """AUTORECODE VARIABLES = a b /INTO x y [/DESCENDING]: the answers in
        order as 1, 2, 3 and on, missing codes after the rest, and the old
        answers as labels."""
        r, names, into, down, blank = Reader(c["rest"]), [], [], False, True
        while r:
            if r.sign("/"):
                continue
            if r.word("INTO"):
                into = _stretch(r.names())
            elif r.word("DESCENDING"):
                down = True
            elif r.word("PRINT"):
                pass
            elif r.word("BLANK"):
                r.need("=")
                blank = not r.word("MISSING")
                if blank and not r.word("VALID"):
                    raise NotRead("BLANK is either VALID or MISSING.")
            elif names:
                raise NotRead(f"Tally does not read the part that begins {r.take()[1]}.")
            else:
                if r.word("VARIABLES"):
                    r.need("=")
                names = self.every(r.names())
        if not names or len(names) != len(into):
            raise NotRead("The two lists of variables are not the same length.")
        clash = [i for i in into if self.find(i)]
        if clash:
            raise NotRead(f"{listed(clash)} {'is' if len(clash) == 1 else 'are'} in this file already.")
        shifted = []
        for name, target in zip(names, into):
            s, v = self.df[name], self.variables[name]
            if v["type"] == "date":
                raise NotRead(f"{name} is a date.")
            away = missing_mask(s, v)
            if v["type"] == "text" and s.notna().any():     # as SPSS compares texts, the spaces at the end are nothing
                s = s.str.rstrip().where(lambda t: t != "")
            # SPSS has capitals just before the same small letters.
            order = lambda x: sorted(pd.unique(x.dropna()), key=(lambda t: (t.casefold(), t)) if v["type"] == "text" else None, reverse=down)
            valid, codes = order(s[~away]), order(s[away])
            # An empty text is a value in SPSS, and the first in order. Tally has it as blank, so only its code is kept free.
            free = int(v["type"] == "text" and blank and not down and s.isna().any())
            shifted += [target] * free
            coded = {x: float(i) for i, x in enumerate(valid + codes, 1 + free)}
            labels, new = v.get("values") or {}, self.new_name(target)
            values = {code_key(i): labels.get(code_key(x), code_key(x)) for x, i in coded.items()}
            if was := (first(new) if (first := self.meta.get("as_first")) else None):       # done again on a later download (later.py)
                change = numbers_for(values, was)
                coded = {x: change[i] for x, i in coded.items()}
                values = {code_key(change[float(c)]): label for c, label in values.items()}
            self.put(new, s.map(coded).astype("float64"), label=v.get("label") or name, measure="nominal", decimals=0,
                     values=values, missing=[coded[x] for x in codes])
            self.variables[new]["numbered"] = {**(was or {}), **values}
        return f"{several(len(into))} made: the answers in order as codes, with the old answers as labels." + (
            f" Blank texts stay blank, and 1 is left free for them in {listed(shifted)}, so the codes are SPSS's." if shifted else "")


def _operand(out: list[str]) -> int:
    """Where the last whole value of a formula, in words, begins."""
    deep = 0
    for i in range(len(out) - 1, -1, -1):
        deep += (out[i] == ")") - (out[i] == "(")
        if not deep:
            return i
    return 0


def _stretch(names: list[str]) -> list[str]:
    """New names, where "q1 TO q3" stands for q1, q2 and q3."""
    out, i = [], 0
    while i < len(names):
        if i + 2 < len(names) and names[i + 1].upper() == "TO":
            a, b = (re.fullmatch(r"(.*?)(\d+)", x) for x in (names[i], names[i + 2]))
            if not a or not b or a[1].lower() != b[1].lower() or not 0 <= int(b[2]) - int(a[2]) < 5000:
                raise NotRead(f"{names[i]} TO {names[i + 2]} does not say which names to make.")
            out += [f"{a[1]}{n:0{len(a[2])}d}" for n in range(int(a[2]), int(b[2]) + 1)]
            i += 3
        else:
            out.append(names[i])
            i += 1
    return out


def rename(meta: dict, names: dict[str, str]) -> None:
    """New names for variables everywhere the file's description has them."""
    from .transforms import PASSING, edit_variable

    # One at a time through a name nothing else has, so that two can change places.
    none = pd.DataFrame(columns=[v["name"] for v in meta["variables"]])
    for step in ({a: f"{PASSING}{i}" for i, a in enumerate(names)}, {f"{PASSING}{i}": b for i, b in enumerate(names.values())}):
        for a, b in step.items():
            if a != b:
                none = edit_variable(meta, none, {"name": a, "rename": b})["df"]


# ---------------------------------------------------------------- as a change to the file

def use(meta: dict, df: pd.DataFrame | None, o: dict) -> dict:
    """The change (transforms.OPS): everything Tally reads done, as one step to undo."""
    work = Work(meta, df)
    work.run(read(o.get("text")))
    if not work.done:
        raise Problem("Nothing in that syntax is something Tally reads. " + (f"Line {work.left[0]['line']}: {work.left[0]['why']}" if work.left else "It holds only comments."))
    say = f"SPSS syntax used: {several(len(work.done), 'command')}." + (f" {len(work.left):,} left out." if work.left else "")
    return {"say": say, **({} if df is None else {"df": work.df, "known": work.variables})}


FIRST = 2000            # cases tried, to show what the syntax would do


def look(meta: dict, frame, o: dict) -> dict:
    """What the syntax would do to this file, line by line, with nothing
    changed. frame(): the file's first cases."""
    import copy

    commands = read(o.get("text"))
    work = Work(copy.deepcopy(meta), frame() if needs_data(commands) else None)
    work.run(commands)
    return {"done": work.done, "left": work.left}
