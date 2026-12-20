"""A data file as Tally keeps it: one Parquet file of the data and a
meta.json that says what each variable is.

meta.json:
  id, name, created_at, opened_at, changed_at, rows, bytes
  source      {"kind": "upload" | "copy" | "made", "file_name": ...}
  variables   [{name, label, type: number | text | date,
                measure: nominal | ordinal | scale,
                values: {"1": "Yes", ...}, missing: [98, 99],
                missing_range: [lo, hi] | null, decimals,
                stats: {valid, distinct, min, max}}]
  weight      a variable's name, or null
  filter      {"expr": "Age >= 18"} or null
  split       [variable names]
  sets        multiple response sets [{name, label, kind, vars, counted}]

The data itself never changes type behind the reader's back: a number column
is float64, a text column is text, a date column is datetime64. Codes that
stand for "missing" stay in the data as they were typed, and are set aside
only when an analysis reads the file (Dataset.frame).
"""

from __future__ import annotations

import datetime as dt
import io
import json
import keyword
import math
import os
import re
import secrets
import tempfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from . import readers
from .storage import now

UPLOAD_LIMIT = 300 * 1024 * 1024
# Cases to a block in the stored file. The Data view shows a hundred cases at
# a time, and read_window opens only the blocks those cases are in, so a look
# at the data costs the same in a file of a million cases as in one of a
# thousand.
ROW_GROUP = 20_000
MAX_VARIABLES = 5000
OPENS = ("Tally opens CSV, Excel (.xlsx), OpenDocument (.ods), SPSS (.sav, .zsav, .por), Stata (.dta), SAS (.sas7bdat, .xpt), "
         "Parquet and JSON files.")
ID_RE = re.compile(r"^[A-Za-z0-9_-]{22}$")
NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
MEASURES = ("nominal", "ordinal", "scale")
FILE_TYPES = {
    "csv": "CSV", "tsv": "tab-separated text", "txt": "text", "xlsx": "Excel", "xlsm": "Excel",
    "sav": "SPSS", "zsav": "SPSS", "por": "SPSS portable", "dta": "Stata",
    "sas7bdat": "SAS", "xpt": "SAS transport", "parquet": "Parquet",
    "ods": "OpenDocument spreadsheet", "json": "JSON", "jsonl": "JSON Lines", "ndjson": "JSON Lines",
}


class Problem(Exception):
    """Something the person can put right; the message is shown as it is."""

    def __init__(self, message: str, status: int = 400, **extra):
        super().__init__(message)
        self.status = status
        self.extra = extra


def iso(t: dt.datetime | None = None) -> str:
    return (t or now()).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(s: str) -> dt.datetime:
    return dt.datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)


def new_id() -> str:
    return secrets.token_urlsafe(16)


def clean_name(text: str, limit: int = 120) -> str:
    text = re.sub(r"[\x00-\x1f\x7f]+", " ", str(text or ""))
    return re.sub(r"\s+", " ", text).strip()[:limit]


def safe_var_name(raw: str, taken: set[str]) -> str:
    """A name an expression can use: letters, digits and underscores."""
    name = re.sub(r"[^A-Za-z0-9_]+", "_", str(raw).strip()).strip("_") or "var"
    if name[0].isdigit():
        name = "v" + name
    if keyword.iskeyword(name) or name.lower() in ("and", "or", "not", "if", "in", "true", "false", "missing"):
        name += "_"
    name = name[:60]
    base, n = name, 2
    while name.lower() in taken:
        name = f"{base}_{n}"
        n += 1
    taken.add(name.lower())
    return name


# ---------------------------------------------------------------- values

def json_value(v):
    """One cell as JSON: a number, a string or null."""
    if v is None or v is pd.NaT:
        return None
    if isinstance(v, (float, np.floating)):
        return None if (math.isnan(v) or math.isinf(v)) else float(v)
    if isinstance(v, (bool, np.bool_)):
        return bool(v)
    if isinstance(v, (int, np.integer)):
        return int(v)
    if isinstance(v, (pd.Timestamp, dt.datetime, np.datetime64)):
        t = pd.Timestamp(v)
        return None if pd.isna(t) else (t.strftime("%Y-%m-%d") if t == t.normalize() else t.strftime("%Y-%m-%d %H:%M:%S"))
    if isinstance(v, dt.date):
        return v.isoformat()
    try:
        if pd.isna(v):
            return None
    except (TypeError, ValueError):
        pass
    return str(v)


def code_key(v) -> str:
    """How a value is written as a key of a variable's value labels."""
    if isinstance(v, (float, np.floating)) and float(v).is_integer():
        return str(int(v))
    if isinstance(v, (int, np.integer)):
        return str(int(v))
    return str(v)


def var_type(series: pd.Series) -> str:
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
        return "number"
    return "text"


def tidy_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Every column as one of the three kinds the engine keeps, with the
    rows numbered from 0 again (a frame that has lost rows keeps its old
    row numbers, and they must not line the columns up wrongly)."""
    df = df.reset_index(drop=True)
    out = {}
    for col in df.columns:
        s = df[col]
        if pd.api.types.is_bool_dtype(s):
            s = s.astype("float64")
        elif pd.api.types.is_datetime64_any_dtype(s):
            s = pd.to_datetime(s).dt.tz_localize(None) if getattr(s.dt, "tz", None) is not None else s
        elif pd.api.types.is_numeric_dtype(s):
            s = pd.to_numeric(s, errors="coerce").astype("float64")
        elif isinstance(s.dtype, pd.CategoricalDtype):
            s = s.astype("str").where(s.notna(), None)
        elif pd.api.types.infer_dtype(s, skipna=True) == "string":
            # Text and nothing else, the usual case: the same as the general
            # way below, done on the whole column at once (a million cases
            # took seconds a column the other way).
            blank = s.isna().to_numpy() | s.str.strip().eq("").fillna(False).to_numpy(dtype=bool)
            s = s.astype(object).where(~blank, None)
        else:
            if s.map(lambda v: isinstance(v, (dt.date, dt.datetime, pd.Timestamp)) or v is None or (isinstance(v, float) and math.isnan(v))).all() and s.notna().any():
                s = pd.to_datetime(s, errors="coerce")
            else:
                s = s.map(lambda v: None if v is None or (isinstance(v, float) and math.isnan(v)) else str(v)).astype("object")
                s = s.where(s.map(lambda v: isinstance(v, str) and v.strip() != ""), None)
        out[col] = s
    return pd.DataFrame(out, index=pd.RangeIndex(len(df)))


def without_codes(series: pd.Series, known: dict) -> pd.Series:
    """A number column less its missing codes, so that "9 = Refused" does not
    make a yes or no question look like one with three answers."""
    out = series
    codes = [c for c in (known.get("missing") or []) if isinstance(c, (int, float))]
    if codes:
        out = out[~out.isin(codes)]
    span = known.get("missing_range")
    if span and len(span) == 2:
        lo, hi = span
        gone = pd.Series(True, index=out.index)
        if lo is not None:
            gone &= out >= lo
        if hi is not None:
            gone &= out <= hi
        if lo is not None or hi is not None:
            out = out[~gone]
    return out


def guess_measure(series: pd.Series, kind: str, labelled: bool) -> str:
    if kind == "text":
        return "nominal"
    if kind == "date":
        return "scale"
    valid = series.dropna()
    distinct = valid.nunique()
    whole = bool(len(valid)) and bool(np.all(np.mod(valid.to_numpy(dtype="float64"), 1) == 0))
    if distinct <= 2:
        return "nominal"
    if labelled:
        return "nominal" if distinct > 12 else "ordinal"
    if whole and distinct <= 10:
        return "ordinal"
    return "scale"


def column_stats(series: pd.Series, kind: str) -> dict:
    valid = series.dropna()
    out = {"valid": int(len(valid)), "distinct": int(valid.nunique())}
    if kind == "number" and len(valid):
        out["min"] = json_value(valid.min())
        out["max"] = json_value(valid.max())
    elif kind == "date" and len(valid):
        out["min"] = json_value(valid.min())
        out["max"] = json_value(valid.max())
    return out


def guess_decimals(series: pd.Series) -> int:
    valid = series.dropna()
    if not len(valid):
        return 0
    sample = valid.iloc[: 2000].to_numpy(dtype="float64")
    if np.all(np.mod(sample, 1) == 0):
        return 0
    for d in (1, 2):
        if np.allclose(sample, np.round(sample, d)):
            return d
    return 3


def build_variables(df: pd.DataFrame, known: dict[str, dict] | None = None) -> list[dict]:
    """The variables list for a frame, keeping what is already known about
    each (label, value labels, missing codes, measure) and filling the rest."""
    known = known or {}
    out = []
    for col in df.columns:
        s = df[col]
        kind = var_type(s)
        k = dict(known.get(col) or {})
        values = {code_key(a): clean_name(b, 200) for a, b in (k.get("values") or {}).items()} if kind != "date" else {}
        v = {
            "name": col,
            "label": clean_name(k.get("label") or "", 400),
            "type": kind,
            "measure": k.get("measure") if k.get("measure") in MEASURES and not (kind == "text" and k.get("measure") == "scale") else guess_measure(without_codes(s, k) if kind == "number" else s, kind, bool(values)),
            "values": values,
            "missing": list(k.get("missing") or []) if kind != "date" else [],
            "missing_range": k.get("missing_range") if kind == "number" else None,
            "decimals": int(k["decimals"]) if isinstance(k.get("decimals"), int) and kind == "number" else (guess_decimals(s) if kind == "number" else 0),
            "stats": column_stats(s, kind),
        }
        out.append(v)
    return out


# ---------------------------------------------------------------- reading a file someone uploads

def _read_text_table(path: str, ext: str) -> pd.DataFrame:
    last = None
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            sep = "\t" if ext == "tsv" else None
            return pd.read_csv(path, sep=sep, engine="python" if sep is None else "c", encoding=enc)
        except UnicodeDecodeError as e:
            last = e
        except pd.errors.EmptyDataError:
            raise Problem("That file is empty.")
        except pd.errors.ParserError as e:
            raise Problem(f"That file could not be read as a table: {str(e)[:200]}")
    raise Problem(f"That file's text encoding could not be read ({last}). Save it as CSV UTF-8 and try again.")


def read_upload(path: str, file_name: str, sheet: str | None = None) -> tuple[pd.DataFrame, dict[str, dict], dict]:
    """A data file in any format Tally opens, as (data, what is known
    of each variable by its original name, details for the file's source)."""
    ext = file_name.rsplit(".", 1)[-1].lower() if "." in file_name else ""
    if ext not in FILE_TYPES:
        raise Problem(OPENS)
    known: dict[str, dict] = {}
    details: dict = {"format": FILE_TYPES[ext]}
    try:
        if ext in ("csv", "tsv", "txt"):
            df = _read_text_table(path, ext)
        elif ext in ("xlsx", "xlsm"):
            book = pd.ExcelFile(path, engine="openpyxl")
            details["sheets"] = list(book.sheet_names)
            use = sheet if sheet in book.sheet_names else book.sheet_names[0]
            details["sheet"] = use
            df = pd.read_excel(book, sheet_name=use)
        elif ext == "parquet":
            df = pd.read_parquet(path)
        elif ext == "ods":
            df, more = readers.read_ods(path, sheet)
            details.update(more)
        elif ext in ("json", "jsonl", "ndjson"):
            df = readers.read_json(path, lines=ext != "json")
        else:
            import pyreadstat

            reader = {"sav": pyreadstat.read_sav, "zsav": pyreadstat.read_sav, "por": pyreadstat.read_por, "dta": pyreadstat.read_dta,
                      "sas7bdat": pyreadstat.read_sas7bdat, "xpt": pyreadstat.read_xport}[ext]
            kwargs = {"user_missing": True} if ext in ("sav", "zsav", "por", "dta") else {}
            df, m = reader(path, apply_value_formats=False, **kwargs)
            labels = dict(zip(m.column_names, m.column_labels or []))
            measures = getattr(m, "variable_measure", None) or {}
            ranges = getattr(m, "missing_ranges", None) or {}
            value_labels = getattr(m, "variable_value_labels", None) or {}
            for col in m.column_names:
                k: dict = {"label": labels.get(col) or ""}
                if col in value_labels:
                    k["values"] = {code_key(a): str(b) for a, b in value_labels[col].items()}
                if measures.get(col) in MEASURES:
                    k["measure"] = measures[col]
                discrete, span = [], None
                for r in ranges.get(col, []):
                    lo, hi = r.get("lo"), r.get("hi")
                    if lo == hi:
                        discrete.append(lo)
                    else:
                        span = [lo, hi]
                if discrete:
                    k["missing"] = discrete
                if span:
                    k["missing_range"] = span
                known[col] = k
    except Problem:
        raise
    except readers.ReadError as e:
        raise Problem(str(e))
    except Exception as e:  # a damaged or mislabelled file
        raise Problem(f"That file could not be read as {FILE_TYPES[ext]}: {str(e)[:200]}")
    if df.shape[1] == 0:
        raise Problem("That file has no columns.")
    if df.shape[1] > MAX_VARIABLES:
        raise Problem(f"That file has {df.shape[1]:,} columns; Tally takes up to {MAX_VARIABLES:,}.")
    return df, known, details


def maybe_dates(df: pd.DataFrame) -> pd.DataFrame:
    """Text columns that are plainly dates (2026-12-08, 08/12/2026) become
    dates. Only for typed files (CSV, Excel), which carry no types of their own."""
    out = df.copy()
    shape = re.compile(r"^\s*(\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[/.-]\d{1,2}[/.-]\d{4})(?:[ T]\d{1,2}:\d{2}(?::\d{2})?)?\s*$")
    for col in out.columns:
        s = out[col]
        if var_type(s) != "text":
            continue
        valid = s.dropna()
        if not len(valid) or not valid.iloc[:200].map(lambda v: bool(shape.match(str(v)))).all():
            continue
        iso_first = bool(re.match(r"^\s*\d{4}-", str(valid.iloc[0])))
        parsed = pd.to_datetime(s, errors="coerce", dayfirst=not iso_first, format=None if iso_first else "mixed")
        if parsed.notna().sum() >= 0.95 * len(valid):
            out[col] = parsed
    return out


def adopt_frame(df: pd.DataFrame, known: dict[str, dict] | None = None) -> tuple[pd.DataFrame, list[dict]]:
    """Rename the columns to names an expression can use, keep the original
    as the label where there is none, and describe every variable."""
    known = known or {}
    taken: set[str] = set()
    renamed, info = {}, {}
    for col in df.columns:
        name = safe_var_name(col, taken)
        renamed[col] = name
        k = dict(known.get(col) or {})
        if not k.get("label") and str(col) != name:
            k["label"] = str(col)
        info[name] = k
    df = tidy_frame(df.rename(columns=renamed))
    return df, build_variables(df, info)


# ---------------------------------------------------------------- the stored file

@dataclass
class Paths:
    base: str

    @property
    def data(self): return f"{self.base}/data.parquet"
    @property
    def meta(self): return f"{self.base}/meta.json"
    @property
    def output(self): return f"{self.base}/output.json"
    @property
    def prev_data(self): return f"{self.base}/undo/data.parquet"
    @property
    def prev_meta(self): return f"{self.base}/undo/meta.json"
    @property
    def check(self): return f"{self.base}/check.json"


def write_parquet(df: pd.DataFrame, path: str) -> None:
    """The data as the store keeps it, written straight to a file."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    pq.write_table(pa.Table.from_pandas(df, preserve_index=False), path, compression="zstd", row_group_size=ROW_GROUP)


def to_parquet_bytes(df: pd.DataFrame) -> bytes:
    import pyarrow as pa
    import pyarrow.parquet as pq

    buf = io.BytesIO()
    pq.write_table(pa.Table.from_pandas(df, preserve_index=False), buf, compression="zstd", row_group_size=ROW_GROUP)
    return buf.getvalue()


class Files:
    """The person's files in the store. Tally runs for one person on their
    own computer, so there is one set of files and no owner to check."""

    def __init__(self, store, cache_dir: str | None = None):
        self.store = store
        self.root = "files"
        self.cache_dir = Path(cache_dir or os.path.join(tempfile.gettempdir(), "tally-engine-cache"))

    def paths(self, file_id: str) -> Paths:
        if not ID_RE.match(file_id or ""):
            raise Problem("That file is not here.", 404)
        return Paths(f"{self.root}/{file_id}")

    # -- meta
    def read_meta(self, file_id: str) -> dict:
        raw = self.store.read(self.paths(file_id).meta)
        if raw is None:
            raise Problem("That file is not here.", 404)
        return json.loads(raw)

    def write_meta(self, meta: dict) -> None:
        self.store.write(self.paths(meta["id"]).meta, json.dumps(meta, ensure_ascii=False).encode("utf-8"), "application/json")

    def list(self) -> list[dict]:
        out = []
        for key in self.store.list(self.root + "/"):
            m = re.match(rf"^{re.escape(self.root)}/([A-Za-z0-9_-]{{22}})/meta\.json$", key)
            if not m:
                continue
            raw = self.store.read(key)
            if raw is None:
                continue
            try:
                meta = json.loads(raw)
            except ValueError:
                continue
            out.append(summary(meta))
        out.sort(key=lambda f: f["opened_at"], reverse=True)
        return out

    # -- data
    def _cache_path(self, meta: dict) -> Path:
        # "tag" changes with every save of the data; older files have only the time.
        stamp = meta.get("tag") or re.sub(r"[^0-9A-Za-z]", "", meta.get("changed_at", ""))
        return self.cache_dir / f"{meta['id']}-{stamp}.parquet"

    def local_parquet(self, meta: dict) -> str:
        """The data file on this machine's disk, fetched once per change."""
        p = self._cache_path(meta)
        if not p.is_file():
            p.parent.mkdir(parents=True, exist_ok=True)
            for old in p.parent.glob(f"{meta['id']}-*.parquet"):
                if old != p:      # another request may have fetched it this moment, and be about to open it
                    old.unlink(missing_ok=True)
            self._trim_cache()
            # A name of its own for each fetch: the page asks for a file's cases and its data check
            # together, and two fetches written to one name lose it from under each other.
            fd, tmp = tempfile.mkstemp(dir=p.parent, suffix=".part")
            os.close(fd)
            try:
                if not self.store.download_to(self.paths(meta["id"]).data, tmp):
                    raise Problem("That file's data is not here.", 404)
                try:
                    os.replace(tmp, p)
                except PermissionError:      # Windows refuses while another request is putting the same data there
                    if not p.is_file():
                        raise
            finally:
                Path(tmp).unlink(missing_ok=True)      # still there unless it was moved into place
        return str(p)

    def _trim_cache(self, keep_bytes: int = 600 * 1024 * 1024) -> None:
        found = []
        for f in self.cache_dir.rglob("*.parquet"):
            try:
                found.append((f.stat(), f))
            except FileNotFoundError:      # another request deleted it since the scan began
                continue
        total = 0
        for stat, f in sorted(found, key=lambda x: x[0].st_mtime, reverse=True):
            total += stat.st_size
            if total > keep_bytes:
                f.unlink(missing_ok=True)

    def read_frame(self, meta: dict, columns: list[str] | None = None) -> pd.DataFrame:
        import pyarrow.parquet as pq

        names = [v["name"] for v in meta["variables"]]
        cols = [c for c in (columns or names) if c in names]
        table = pq.read_table(self.local_parquet(meta), columns=cols)
        return table.to_pandas()[cols]

    def read_window(self, meta: dict, columns: list[str], offset: int, limit: int) -> pd.DataFrame:
        """`limit` cases from `offset`, for these variables only, reading
        just the blocks of the file those cases are in."""
        import pyarrow.parquet as pq

        names = [v["name"] for v in meta["variables"]]
        cols = [c for c in columns if c in names]
        offset, limit = max(0, int(offset)), max(0, int(limit))
        with pq.ParquetFile(self.local_parquet(meta)) as pf:
            groups, skip, start = [], 0, 0
            for i in range(pf.metadata.num_row_groups):
                n = pf.metadata.row_group(i).num_rows
                if start + n > offset and start < offset + limit:
                    if not groups:
                        skip = offset - start
                    groups.append(i)
                start += n
                if start >= offset + limit:
                    break
            if not groups:
                return pf.schema_arrow.empty_table().select(cols).to_pandas()[cols]
            return pf.read_row_groups(groups, columns=cols).slice(skip, limit).to_pandas()[cols]

    # -- writing
    def save(self, meta: dict, df: pd.DataFrame, *, keep_undo: bool = True, known: dict | None = None) -> dict:
        """Write the data and its description. Variables are described again
        from the data, keeping labels and the rest by name."""
        p = self.paths(meta["id"])
        if keep_undo and self.store.size(p.meta) is not None and self.store.size(p.data) is not None:
            old_meta = self.store.read(p.meta)
            if old_meta is not None:
                # The data's undo copy is the same file under a second name, never read into memory.
                self.store.keep_copy(p.data, p.prev_data)
                self.store.write(p.prev_meta, old_meta, "application/json")
        df = tidy_frame(df)
        info = {v["name"]: v for v in meta.get("variables", [])}
        info.update(known or {})
        meta["variables"] = build_variables(df, info)
        names = {v["name"] for v in meta["variables"]}
        if meta.get("weight") not in names:
            meta["weight"] = None
        design = meta.get("design") if meta.get("weight") else None
        if design:       # a stratum or cluster variable that has gone takes that part of the design with it
            design = {**design, **{k: (design.get(k) if design.get(k) in names else None) for k in ("strata", "cluster")}}
            if design.get("kind", "survey") == "survey" and not design["strata"] and not design["cluster"]:
                design = None
        meta["design"] = design
        meta["split"] = [s for s in meta.get("split") or [] if s in names]
        meta["sets"] = [s for s in meta.get("sets") or [] if all(v in names for v in s.get("vars", []))]
        meta["rows"] = int(len(df))
        meta["changed_at"] = iso()
        meta["tag"] = new_id()[:12]
        meta["bytes"] = self.store.write_with(p.data, lambda path: write_parquet(df, path))
        self.write_meta(meta)
        return meta

    def create(self, name: str, df: pd.DataFrame, variables_known: dict | None = None, source: dict | None = None, **extra) -> dict:
        t = iso()
        meta = {
            "id": new_id(), "name": clean_name(name) or "Untitled",
            "created_at": t, "opened_at": t, "changed_at": t,
            "source": source or {"kind": "made"}, "variables": [], "weight": None, "design": None, "filter": None, "split": [], "sets": [],
        }
        meta.update(extra)
        return self.save(meta, df, keep_undo=False, known=variables_known)

    def keep_description(self, file_id: str) -> None:
        """Before a change to the description alone (the weight, the cases in
        use, a label): keep the description as it stands, so Undo takes back
        this change and no earlier one. The data has not changed, so any
        older copy of it goes."""
        p = self.paths(file_id)
        old = self.store.read(p.meta)
        if old is None:
            return
        self.store.delete_prefix(f"{p.base}/undo")
        self.store.write(p.prev_meta, old, "application/json")

    def undo(self, file_id: str) -> dict:
        """Take back the last change, and only that one. The copy of the data
        is there only when that change touched the data."""
        p = self.paths(file_id)
        old_meta = self.store.read(p.prev_meta)
        if old_meta is None:
            raise Problem("There is nothing to undo.")
        meta = json.loads(old_meta)
        now_meta = self.store.read(p.meta)
        if now_meta is not None:
            current = json.loads(now_meta)
            meta["name"] = current.get("name") or meta["name"]      # a rename is not a change to undo
            if current.get("project"):                              # nor is saving it as a project
                meta["project"] = current["project"]
        meta["changed_at"] = iso()
        meta["opened_at"] = iso()
        self.store.move(p.prev_data, p.data)      # only there when the change touched the data
        self.write_meta(meta)
        self.store.delete_prefix(f"{p.base}/undo")
        return meta

    def can_undo(self, file_id: str) -> bool:
        return self.store.size(self.paths(file_id).prev_meta) is not None

    def opened(self, meta: dict) -> dict:
        """Note when the file was last opened, for the list of recent files:
        at most once an hour, so reading a file does not rewrite it every
        time."""
        if (now() - parse_iso(meta["opened_at"])).total_seconds() > 3600:
            meta["opened_at"] = iso()
            self.write_meta(meta)
        return meta

    def delete(self, file_id: str) -> None:
        self.store.delete_prefix(self.paths(file_id).base)

    def duplicate(self, file_id: str, name: str | None = None) -> dict:
        meta = self.read_meta(file_id)
        new = dict(meta)
        new["id"] = new_id()
        new["name"] = clean_name(name or f"{meta['name']} (copy)")
        new["created_at"] = new["opened_at"] = new["changed_at"] = iso()
        new["source"] = {"kind": "copy", "of": meta["name"]}
        new.pop("project", None)      # a copy is not the project it came from
        new["base"] = base_of_file(meta)
        src, dst = self.paths(file_id), self.paths(new["id"])
        if not self.store.keep_copy(src.data, dst.data):
            raise Problem("That file's data is not here.", 404)
        self.write_meta(new)
        return new

    # -- output (the results run on a file)
    def read_output(self, file_id: str) -> list[dict]:
        raw = self.store.read(self.paths(file_id).output)
        return json.loads(raw) if raw else []

    def write_output(self, file_id: str, items: list[dict]) -> None:
        self.store.write(self.paths(file_id).output, json.dumps(items, ensure_ascii=False).encode("utf-8"), "application/json")

    def read_check(self, file_id: str) -> dict | None:
        """The data check's last answer for this file, kept beside the data
        so that it is worked out once for each change and not at every
        opening. It names variables and quotes values, so it lives where the
        data does and goes when the data goes."""
        raw = self.store.read(self.paths(file_id).check)
        try:
            return json.loads(raw) if raw else None
        except ValueError:
            return None

    def write_check(self, file_id: str, answer: dict) -> None:
        self.store.write(self.paths(file_id).check, json.dumps(answer, ensure_ascii=False).encode("utf-8"), "application/json")


def summary(meta: dict) -> dict:
    return {
        "id": meta["id"], "name": meta["name"], "rows": meta.get("rows", 0), "variables": len(meta.get("variables", [])),
        "bytes": meta.get("bytes", 0), "created_at": meta["created_at"], "opened_at": meta["opened_at"],
        "source": meta.get("source", {}), "weight": meta.get("weight"),
        "project_path": (meta.get("project") or {}).get("path"),
    }


# ---------------------------------------------------------------- what an analysis reads

BASES = ("valid", "asked")


def base_of_file(meta: dict | None) -> str:
    """What a file's percentages are out of.

      "valid"  the cases that gave an answer: values marked as missing are
               left out, as SPSS does unless told otherwise. The usual base.
      "asked"  everyone who was asked: values marked as missing ("don't
               know", "refused") count as answers in Frequencies, Crosstabs
               and Tables, and only blanks (not asked) are left out. Many
               published surveys report their figures this way.

    Averages, tests on averages and models leave marked values out whatever
    the base: a code of 98 is not a number to average."""
    meta = meta or {}
    if meta.get("base") in BASES:
        return meta["base"]
    return "valid"


def missing_mask(series: pd.Series, var: dict) -> pd.Series:
    """True where a value is one of the variable's own "missing" codes."""
    mask = pd.Series(False, index=series.index)
    codes = var.get("missing") or []
    if codes:
        if var["type"] == "number":
            nums = [float(c) for c in codes if isinstance(c, (int, float)) or re.fullmatch(r"-?\d+(\.\d+)?", str(c))]
            mask |= series.isin(nums)
        else:
            mask |= series.isin([str(c) for c in codes])
    span = var.get("missing_range")
    if span and var["type"] == "number":
        lo = -np.inf if span[0] is None else float(span[0])
        hi = np.inf if span[1] is None else float(span[1])
        mask |= (series >= lo) & (series <= hi)
    return mask


def apply_missing(df: pd.DataFrame, meta: dict) -> pd.DataFrame:
    by_name = {v["name"]: v for v in meta["variables"]}
    out = df.copy()
    for col in out.columns:
        v = by_name.get(col)
        if v and (v.get("missing") or v.get("missing_range")):
            out[col] = out[col].mask(missing_mask(out[col], v))
    return out


# ---------------------------------------------------------------- writing a file out

def formulas_as_text(book) -> None:
    """Before an Excel workbook is saved. openpyxl writes text that begins
    with "=" as a formula, which Excel would work out when the download is
    opened. What a person's data holds is data, so every such cell goes back
    to being text, as it was typed."""
    for sheet in book.worksheets:
        for row in sheet.iter_rows():
            for c in row:
                if c.data_type == "f":
                    c.data_type = "s"


def export_frame(df: pd.DataFrame, meta: dict, fmt: str, labels: bool) -> tuple[bytes, str, str]:
    """The file as bytes for a download: (data, content type, extension)."""
    by_name = {v["name"]: v for v in meta["variables"]}
    if fmt == "parquet":
        labels = False
    if fmt in ("csv", "xlsx") and labels:
        df = df.copy()
        for col in df.columns:
            values = by_name[col].get("values") or {}
            if values:
                df[col] = df[col].map(lambda x, values=values: values.get(code_key(x), x) if x is not None and not (isinstance(x, float) and math.isnan(x)) else x)
    if fmt == "parquet":
        # An exact copy: every number, and which columns are text and which are dates. What a script that
        # runs an analysis again reads (replay.py).
        return to_parquet_bytes(df), "application/vnd.apache.parquet", "parquet"
    if fmt == "csv":
        return df.to_csv(index=False, date_format="%Y-%m-%d").encode("utf-8-sig"), "text/csv; charset=utf-8", "csv"
    if fmt == "xlsx":
        if len(df) > 1_048_575:
            raise Problem("That file has more rows than an Excel sheet can hold. Download it as CSV or SPSS.")
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as w:
            df.to_excel(w, index=False, sheet_name="Data")
            if not labels:
                book = pd.DataFrame(
                    [{"Variable": v["name"], "Label": v["label"], "Measure": v["measure"],
                      "Value labels": "; ".join(f"{a} = {b}" for a, b in (v.get("values") or {}).items()),
                      "Missing": ", ".join(str(m) for m in v.get("missing") or [])} for v in meta["variables"]])
                book.to_excel(w, index=False, sheet_name="Variables")
            formulas_as_text(w.book)
        return buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx"
    if fmt == "sav":
        import pyreadstat

        value_labels, ranges, measures = {}, {}, {}
        for v in meta["variables"]:
            if v.get("values") and v["type"] == "number":
                value_labels[v["name"]] = {float(a): b for a, b in v["values"].items() if re.fullmatch(r"-?\d+(\.\d+)?", a)}
            elif v.get("values"):
                value_labels[v["name"]] = dict(v["values"])
            rs = [m for m in v.get("missing") or []][:3]
            if v.get("missing_range") and v["type"] == "number":
                lo, hi = v["missing_range"]
                rs = [{"lo": lo, "hi": hi}] + rs[:1]
            if rs:
                ranges[v["name"]] = rs
            measures[v["name"]] = v["measure"]
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "data.sav")
            out = df.copy()
            for col in out.columns:
                if by_name[col]["type"] == "text":
                    out[col] = out[col].fillna("")
            pyreadstat.write_sav(out, path, column_labels={v["name"]: v["label"] for v in meta["variables"]},
                                 variable_value_labels=value_labels, missing_ranges=ranges, variable_measure=measures)
            return Path(path).read_bytes(), "application/octet-stream", "sav"
    raise Problem("Choose CSV, Excel, SPSS or Parquet.")
