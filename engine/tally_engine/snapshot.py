"""Fairfold's warehouse snapshot: the file a funder downloads from Fairfold's
Data page, holding about forty tables of its grant making (programmes,
rounds, applications, awards, payments, outcomes) with no personal data.

It is a PostgreSQL load script, but nothing in it is ever run. Tally reads it
as text in the one layout Fairfold writes: a four-line header, a CREATE TABLE
for each table, then a COPY block of tab-separated rows for each, and a view
of each table's current rows. A file that departs from that layout anywhere
is refused, as Fairfold's own loader does, so a damaged or altered file is
never half read.

look(path) says which tables a file holds, for the person to choose one;
read_table(path, name) reads that one as an ordinary table to analyse:

- one row for each thing as it stands now, or, with history, one for each
  version Fairfold has kept;
- what its rows point to brought in beside them (an award's organisation and
  programme by name, not only by id);
- amounts in pounds, or the currency's own unit, where the file holds pence.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .readers import ReadError

# The tables of Fairfold's warehouse, in the order a person is offered them:
# (group, name for a person, what one row is). A table a newer Fairfold adds
# is offered too, under its own name.
TABLES = {
    "fct_commitment": ("Grants", "Awards", "One row for each released award."),
    "fct_application": ("Grants", "Applications", "One row for each submitted or withdrawn application, without its answers."),
    "fct_instalment": ("Grants", "Instalments", "One row for each instalment of a released award."),
    "fct_score": ("Grants", "Review scores", "One row for each criterion scored in a submitted review."),
    "fct_budget_line": ("Grants", "Budget lines", "One row for each line of an application's budget."),
    "fct_variation": ("Grants", "Award variations", "One row for each change asked for on a released award."),
    "fct_closeout": ("Grants", "Closed awards", "One row for each closed award."),
    "fct_agreement": ("Grants", "Agreements", "One row for each released award's agreement."),
    "fct_award_condition": ("Grants", "Award conditions", "One row for each condition on a released award."),
    "brg_application_country": ("Grants", "Countries of applications", "One row for each country recorded on an application."),
    "brg_application_field": ("Grants", "Your own fields on applications", "One row for each answer to one of the funder's own fields."),
    "dim_round": ("Grants", "Rounds", "One row for each round."),
    "dim_programme": ("Grants", "Programmes", "One row for each programme."),
    "agg_commitment_month": ("Grants", "Awards by month", "One row for each programme, month and currency, with its awards added up."),
    "dim_organisation": ("Organisations and people", "Organisations", "One row for each organisation."),
    "brg_organisation_identifier": ("Organisations and people", "Organisation identifiers", "One row for each register number of an organisation."),
    "brg_organisation_field": ("Organisations and people", "Your own fields on organisations", "One row for each answer to one of the funder's own fields."),
    "dim_person": ("Organisations and people", "People", "One row for each person: an id and a status, never a name."),
    "fct_result": ("Outcomes", "Outcome results", "One row for each figure recorded for an indicator over a period."),
    "fct_target": ("Outcomes", "Outcome targets", "One row for each figure an indicator should reach over a period."),
    "dim_indicator": ("Outcomes", "Indicators", "One row for each indicator."),
    "dim_outcome": ("Outcomes", "Outcomes", "One row for each outcome of a framework."),
    "dim_framework": ("Outcomes", "Outcomes frameworks", "One row for each framework."),
    "fct_form_answer": ("Forms", "Form answers", "One row for each answer to a question classed public or internal."),
    "fct_form_response": ("Forms", "Form responses", "One row for each submitted response, without its answers."),
    "dim_form": ("Forms", "Forms", "One row for each form."),
    "fct_payment": ("Payments", "Payments", "One row for each payment asked for, without bank details."),
    "fct_payment_run": ("Payments", "Payment runs", "One row for each payment run."),
    "brg_payment_run_item": ("Payments", "Payments in each run", "One row for each payment in a payment run."),
    "fct_decision": ("Governance", "Board decisions", "One row for each decision a group recorded."),
    "fct_vote": ("Governance", "Board votes", "One row for each named vote on a decision."),
    "fct_meeting": ("Governance", "Meetings", "One row for each meeting."),
    "fct_attendance": ("Governance", "Attendance", "One row for each person recorded at a meeting."),
    "dim_board": ("Governance", "Boards and committees", "One row for each group that decides."),
    "brg_seat": ("Governance", "Board seats", "One row for each seat on a group."),
    "brg_decision_organisation": ("Governance", "Organisations decided on", "One row for each organisation a decision was about."),
    "dim_delegation_rule": ("Governance", "Delegation rules", "One row for each rule for who may approve what."),
    "dim_date": ("Calendar", "Dates", "One row for each day from the first award to the last."),
}
OTHER = "Other tables"

# What a row's ids point to, and what is brought in from there. A column
# that is itself an id is followed in turn, so an instalment finds its
# application, and through it the round and the programme.
POINTS_TO = {
    "programme_id": "dim_programme", "organisation_id": "dim_organisation", "host_organisation_id": "dim_organisation",
    "payee_party_id": "dim_organisation", "round_id": "dim_round", "application_id": "fct_application",
    "form_id": "dim_form", "framework_id": "dim_framework", "outcome_id": "dim_outcome", "indicator_id": "dim_indicator",
    "board_id": "dim_board", "holder_board_id": "dim_board",
}
BRINGS = {
    "dim_programme": ("title",), "dim_organisation": ("name", "legal_form"), "dim_round": ("title", "programme_id", "currency"),
    "fct_application": ("outcome", "round_id", "organisation_id"), "dim_form": ("title",), "dim_framework": ("name",),
    "dim_outcome": ("name",), "dim_indicator": ("name", "unit", "unit_label", "outcome_id"), "dim_board": ("name",),
}

# Currencies whose smallest unit is not a hundredth (ISO 4217).
NO_DECIMALS = {"BIF", "CLP", "DJF", "GNF", "ISK", "JPY", "KMF", "KRW", "PYG", "RWF", "UGX", "UYI", "VND", "VUV", "XAF", "XOF", "XPF"}
THREE_DECIMALS = {"BHD", "IQD", "JOD", "KWD", "LYD", "OMR", "TND"}

HISTORY = ("valid_from", "valid_to", "is_current")
# Columns that hold a short code, shown in words: registered_charity as "Registered charity".
CODES = {"status", "outcome", "legal_form", "applicant_kind", "basis", "role", "state", "route", "respondents", "unit", "direction",
         "aggregation", "source", "kind", "choice", "classification", "field_type", "holder_kind", "source_kind"}
LABELS = {
    "org_id": "First identifier (org-id)", "org_id_verified": "First identifier verified",
    "identifier_gb_chc": "Charity Commission number", "identifier_gb_sc": "Scottish charity number",
    "identifier_gb_nic": "Northern Irish charity number", "identifier_gb_coh": "Companies House number",
    "identifier_gb_mpr": "Mutuals Public Register number", "identifier_xi_ror": "Research organisation (ROR) id",
    "committed_on": "Awarded on", "source_module": "Fed by", "award_before": "Award before the change", "award_after": "Award after the change",
    "fiscal_year": "Financial year (the year it starts in)", "fiscal_quarter": "Quarter of the financial year",
    "valid_from": "This version kept from", "valid_to": "This version replaced", "is_current": "The version in force now",
}

NAME = r'"([a-z][a-z0-9_]*)"'
TABLE_LINE = re.compile(rf"^CREATE TABLE {NAME} \($")
COLUMN_LINE = re.compile(rf"^  {NAME} ([a-z]+)( NOT NULL)?,$")
KEY_LINE = re.compile(rf"^  PRIMARY KEY \({NAME}\)$")
COPY_LINE = re.compile(rf"^COPY {NAME} \(({NAME}(?:, {NAME})*)\) FROM stdin;$")
VIEW_LINE = re.compile(rf'^CREATE VIEW {NAME} AS SELECT \* FROM {NAME} WHERE "is_current";$')
TYPES = {"uuid", "text", "integer", "bigint", "numeric", "boolean", "date", "timestamptz"}
ESCAPE = re.compile(r"\\(.)", re.S)
ESCAPED = {"t": "\t", "n": "\n", "r": "\r", "b": "\b", "f": "\f", "v": "\v"}

NOT_ONE = "That is not a Fairfold warehouse snapshot, the only .sql file Tally reads. Download one from the Data page in Fairfold."
DAMAGED = "That Fairfold snapshot is damaged or has been changed since it was downloaded (line {line}). Download it again."


@dataclass
class Table:
    name: str
    columns: dict[str, str] = field(default_factory=dict)      # each column's PostgreSQL type, in order
    key: str = ""
    copied: bool = False
    order: list[str] = field(default_factory=list)              # the columns as the rows give them
    start: int = 0                                              # where its rows begin, in bytes
    rows: int = 0
    current: int = 0                                            # rows in force now; the same as rows where no history is kept

    @property
    def keeps_history(self) -> bool:
        return "is_current" in self.columns


@dataclass
class Snapshot:
    created: str
    model_version: int
    tables: dict[str, Table]

    def offer(self) -> dict:
        """The tables for a person to choose from, those of use most often first."""
        known = [n for n in TABLES if n in self.tables]
        names = known + [n for n in self.tables if n not in TABLES]
        out = []
        for n in names:
            t = self.tables[n]
            group, label, about = TABLES.get(n) or (OTHER, words(re.sub(r"^(dim|fct|brg|agg)_", "", n)), "")
            out.append({"name": n, "group": group, "label": label, "about": about, "rows": t.rows, "current": t.current, "history": t.keeps_history})
        return {"created": self.created, "model_version": self.model_version, "tables": out}


def words(name: str) -> str:
    text = name.replace("_", " ").strip()
    return text[:1].upper() + text[1:]


def label_of(name: str) -> str:
    return TABLES[name][1] if name in TABLES else words(re.sub(r"^(dim|fct|brg|agg)_", "", name))


# ---------------------------------------------------------------- the file

def look(path: str) -> Snapshot:
    """What a snapshot holds, from one pass over the whole file, which is
    checked line by line against the layout Fairfold writes."""
    tables: dict[str, Table] = {}
    created = version = None
    state = "header"
    table: Table | None = None
    current_at = -1
    at = 0
    with open(path, "rb") as f:
        for number, raw in enumerate(f, 1):
            at += len(raw)
            bad = NOT_ONE if number <= 4 else DAMAGED.format(line=f"{number:,}")
            if b"\r" in raw or not raw.endswith(b"\n"):
                raise ReadError(bad)
            if state == "rows":
                if raw == b"\\.\n":
                    state, table = "between", None
                    continue
                parts = raw[:-1].split(b"\t")
                if len(parts) != len(table.order):
                    raise ReadError(bad)
                table.rows += 1
                table.current += current_at < 0 or parts[current_at] == b"t"
                continue
            try:
                line = raw[:-1].decode("utf-8")
            except UnicodeDecodeError:
                raise ReadError(bad) from None
            if state == "header":
                want = ("-- Warehouse snapshot", "-- Tenant: ", "-- Created: ", "-- Model version: ")[number - 1]
                if (line != want) if number == 1 else not line.startswith(want):
                    raise ReadError(bad)
                rest = line[len(want):]
                if number == 3:
                    if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?Z", rest):
                        raise ReadError(bad)
                    created = rest
                if number == 4:
                    if not re.fullmatch(r"\d{1,6}", rest):
                        raise ReadError(bad)
                    version, state = int(rest), "opening"
            elif state == "opening":
                if line == "BEGIN;":
                    state = "between"
                elif line not in ("", "SET client_encoding = 'UTF8';"):
                    raise ReadError(bad)
            elif state == "columns":
                column, key = COLUMN_LINE.match(line), KEY_LINE.match(line)
                if column and column.group(2) in TYPES and column.group(1) not in table.columns:
                    table.columns[column.group(1)] = column.group(2)
                elif key and key.group(1) in table.columns:
                    table.key, state = key.group(1), "key"
                else:
                    raise ReadError(bad)
            elif state == "key":
                if line != ");":
                    raise ReadError(bad)
                state, table = "between", None
            elif state == "committed":
                raise ReadError(bad)
            elif line == "COMMIT;":
                state = "committed"
            elif line == "" or VIEW_LINE.match(line):
                continue
            elif made := TABLE_LINE.match(line):
                if made.group(1) in tables:
                    raise ReadError(bad)
                table = tables[made.group(1)] = Table(made.group(1))
                state = "columns"
            elif copy := COPY_LINE.match(line):
                table = tables.get(copy.group(1))
                order = re.findall(NAME, copy.group(2))
                if table is None or table.copied or sorted(order) != sorted(table.columns):
                    raise ReadError(bad)
                table.order, table.start, table.copied = order, at, True
                current_at = order.index("is_current") if "is_current" in order else -1
                state = "rows"
            else:
                raise ReadError(bad)
    if state == "header":
        raise ReadError(NOT_ONE)
    if state != "committed":
        raise ReadError("That Fairfold snapshot is not all there: it stops before its end. Download it again.")
    return Snapshot(created, version, tables)


def _plain(text: str) -> str:
    return ESCAPE.sub(lambda m: ESCAPED.get(m.group(1), m.group(1)), text)


def _series(values: list, kind: str, where: str) -> pd.Series:
    """A column's text as its type: numbers as numbers, yes or no as 1 and
    0, dates and times (in UTC) as dates."""
    s = pd.Series(values, dtype="object")
    try:
        if kind in ("integer", "bigint", "numeric"):
            return pd.to_numeric(s, errors="raise").astype("float64")
        if kind == "boolean":
            if not s.dropna().isin(["t", "f"]).all():
                raise ValueError
            return s.map({"t": 1.0, "f": 0.0}).astype("float64")
        if kind == "date":
            return pd.to_datetime(s, format="%Y-%m-%d", errors="raise")
        if kind == "timestamptz":
            return pd.to_datetime(s, format="ISO8601", utc=True, errors="raise").dt.tz_localize(None)
    except (ValueError, TypeError, OverflowError):
        raise ReadError(f"That Fairfold snapshot holds something in {where} that is not what the column should hold. Download it again.") from None
    return s


def _raw(path: str, table: Table, wanted: list[str] | None = None) -> pd.DataFrame:
    """A table's rows as they are in the file, every version, as their types."""
    use = [c for c in table.order if wanted is None or c in wanted]
    at = [table.order.index(c) for c in use]
    held: list[list] = [[] for _ in use]
    with open(path, "rb") as f:
        f.seek(table.start)
        for _ in range(table.rows):
            try:
                parts = f.readline()[:-1].decode("utf-8").split("\t")
            except UnicodeDecodeError:
                raise ReadError("That Fairfold snapshot is damaged: its text is not UTF-8. Download it again.") from None
            for column, i in zip(held, at):
                v = parts[i]
                column.append(None if v == "\\N" else _plain(v) if "\\" in v else v)
    return pd.DataFrame({c: _series(v, table.columns[c], f"{table.name}.{c}") for c, v in zip(use, held)}, index=pd.RangeIndex(table.rows))


# ---------------------------------------------------------------- one table, ready to analyse

def _entity(table: Table) -> str:
    """dim_organisation is about an organisation, whose id is organisation_id."""
    return re.sub(r"^(dim|fct|brg|agg)_", "", table.name)


class _Lookup:
    """The rows other tables point at, read once each."""

    def __init__(self, path: str, tables: dict[str, Table]):
        self.path, self.tables, self.held = path, tables, {}

    def find(self, name: str, key: str) -> pd.DataFrame | None:
        """A table's rows by `key`: its id gives each thing as it stands
        now (or as it last stood, if it has gone since), its _sk one version."""
        table = self.tables.get(name)
        if table is None or key not in table.columns:
            return None
        if (name, key) not in self.held:
            brings = [c for c in BRINGS.get(name, ()) if c in table.columns]
            df = _raw(self.path, table, [key, *brings, *(c for c in ("valid_from", "is_current") if c in table.columns)])
            by = [c for c in ("is_current", "valid_from") if c in df.columns]
            df = (df.sort_values(by, kind="stable") if by else df).dropna(subset=[key]).drop_duplicates(key, keep="last")
            self.held[name, key] = df.set_index(key)[brings]
        return self.held[name, key]


def _bring_in(df: pd.DataFrame, table: Table, lookup: _Lookup, history: bool) -> tuple[pd.DataFrame, dict[str, str]]:
    """What the rows point to, as columns of their own, and which kind of
    column each came as (its type in the table it is from)."""
    new: dict[str, pd.Series] = {}
    kinds: dict[str, str] = {}
    ids = {c: df[c] for c in df.columns if c in POINTS_TO}
    versions = {c: df[c[:-3] + "_sk"] for c in ids if history and c[:-3] + "_sk" in df.columns}
    if table.name == "fct_commitment":       # an award does not name its round; its application does
        applied = lookup.tables.get("fct_application")
        if applied is not None and {"commitment_id", "round_id"} <= set(applied.columns):
            a = _raw(lookup.path, applied, [c for c in ("commitment_id", "round_id", "valid_from", "is_current") if c in applied.columns])
            by = [c for c in ("is_current", "valid_from") if c in a.columns]
            a = (a.sort_values(by, kind="stable") if by else a).dropna(subset=["commitment_id"]).drop_duplicates("commitment_id", keep="last")
            new["round_id"] = ids["round_id"] = df["commitment_id"].map(a.set_index("commitment_id")["round_id"])
            kinds["round_id"] = "uuid"
    todo = list(ids)
    while todo:
        link = todo.pop(0)
        name = POINTS_TO[link]
        if name == table.name and link == f"{_entity(table)}_id":
            continue                                             # its own id
        entity = re.sub(r"^(dim|fct)_", "", name)
        rows = lookup.find(name, f"{entity}_sk") if link in versions else lookup.find(name, f"{entity}_id")
        if rows is None:
            continue
        given = versions.get(link, ids[link])
        for c in rows.columns:
            if c in POINTS_TO:
                if c not in ids:
                    ids[c] = new[c] = given.map(rows[c])
                    kinds[c] = "uuid"
                    todo.append(c)
                continue
            made = f"{link[:-3].removesuffix('_party')}_{c}"
            if made not in df.columns and made not in new:
                new[made] = given.map(rows[c])
                kinds[made] = lookup.tables[name].columns[c]
    days = lookup.tables.get("dim_date")
    if table.name == "fct_commitment" and days is not None and {"date", "fiscal_year", "fiscal_quarter"} <= set(days.columns):
        calendar = _raw(lookup.path, days, ["date", "fiscal_year", "fiscal_quarter"]).drop_duplicates("date").set_index("date")
        for c in ("fiscal_year", "fiscal_quarter"):
            new[c], kinds[c] = df["committed_on"].map(calendar[c]), "integer"
    # Where no row points anywhere (results about the funder's work as a whole), there is nothing to bring in.
    new = {c: s for c, s in new.items() if s.notna().any()}
    return pd.DataFrame(new, index=df.index), kinds


def _per_unit(currency: pd.Series | None, rows: int):
    """How many of the smallest unit make one: 100 pence to the pound."""
    if currency is None:
        return np.full(rows, 100.0)
    return currency.map(lambda c: 1.0 if c in NO_DECIMALS else 1000.0 if c in THREE_DECIMALS else 100.0).to_numpy(dtype="float64")


def _currencies(path: str, tables: dict[str, Table]) -> list[str]:
    """The currencies of the snapshot's rounds, for the tables of amounts
    that do not say: with one, it is theirs."""
    rounds = tables.get("dim_round")
    if rounds is None or "currency" not in rounds.columns:
        return []
    return [str(c) for c in _raw(path, rounds, ["currency"])["currency"].dropna().unique()]


def read_table(path: str, name: str, history: bool = False) -> tuple[pd.DataFrame, dict[str, dict], dict]:
    """One table of a snapshot, as read_upload gives a file: the data, what
    is known of each variable, and the details for the file's source."""
    held = look(path)
    table = held.tables.get(name)
    if table is None:
        raise ReadError("That table is not in this snapshot. Choose another.")
    history = bool(history and table.keeps_history)
    if not (table.rows if history else table.current):
        raise ReadError(f"{label_of(name)} is empty in this snapshot. Choose another table.")
    df = _raw(path, table)
    if table.keeps_history and not history:
        df = df[df["is_current"] == 1].reset_index(drop=True)
    kinds = dict(table.columns)
    more, came = _bring_in(df, table, _Lookup(path, held.tables), history)
    kinds.update(came)

    # Ids go last: they join tables, and are never what a person analyses.
    own_id = f"{_entity(table)}_id"
    def is_id(c):
        return kinds[c] == "uuid" or c == own_id or c.endswith("_sk")
    own = sorted((c for c in df.columns if not is_id(c)), key=lambda c: c == "source_module")      # nearly always one value: after the rest
    ids = [c for c in [*df.columns, *more.columns] if is_id(c)]
    if history:
        own = [c for c in own if c not in HISTORY] + list(HISTORY)
    else:
        own = [c for c in own if c not in HISTORY]
        ids = [c for c in ids if not c.endswith("_sk")]
    amounts = [c for c in own if c.endswith("_minor") and kinds[c] in ("bigint", "integer", "numeric")]
    # An amount with no currency beside it is in its round's. With several about, that has to show: they do not add up.
    of_round = more.pop("round_currency") if "round_currency" in more.columns else None
    used = _currencies(path, held.tables) if "currency" not in df.columns else []
    if amounts and len(used) > 1 and of_round is not None:
        more["currency"], kinds["currency"] = of_round, "text"
    brought = [c for c in more.columns if not is_id(c)]
    df = pd.concat([df, more], axis=1)[brought + own + ids]

    known: dict[str, dict] = {}
    renamed: dict[str, str] = {}
    currency = df["currency"] if "currency" in df.columns else None
    if amounts:
        if currency is None and len(used) == 1:
            currency = pd.Series(used[0], index=df.index)
        seen = currency.dropna().unique() if currency is not None else []
        unit = str(seen[0]) if len(seen) == 1 else None
        per = _per_unit(currency, len(df))
        for c in amounts:
            df[c] = df[c] / per
            plain = c.removesuffix("_minor")
            renamed[c] = plain if plain not in df.columns else f"{plain}_amount"
            known[renamed[c]] = {"label": f"{LABELS.get(plain, words(plain))} ({unit or 'in the currency’s own unit'})"}
    # An outcome figure in money is in pence too, but only where its indicator says so. It never says which currency,
    # so with several about it stays as it is recorded.
    if "indicator_unit" in df.columns:
        money = (df["indicator_unit"] == "money").to_numpy()
        per = _per_unit(pd.Series(used[:1]) if used else None, 1)[0] if len(used) < 2 else 1.0
        for c in ("value", "target", "baseline"):
            if c in own and kinds[c] == "numeric":
                df[c] = df[c].where(~money, df[c] / per)
                known[c] = {"label": f"{words(c)} (in the indicator’s unit{', money in its smallest unit such as pence' if len(used) > 1 and money.any() else ''})"}
    df = df.rename(columns=renamed)
    was = {new: old for old, new in renamed.items()}
    for c in df.columns:
        kind = kinds[was.get(c, c)]
        k = known.setdefault(c, {})
        k.setdefault("label", LABELS.get(c, words(c)) + (" (UTC)" if kind == "timestamptz" else ""))
        if kind == "boolean":
            k["values"] = {1: "Yes", 0: "No"}
        elif kind == "text" and (c in CODES or any(c.endswith("_" + code) for code in ("outcome", "legal_form", "unit"))):
            codes = [v for v in df[c].dropna().unique() if re.fullmatch(r"[a-z0-9]+(_[a-z0-9]+)*", str(v))]
            if codes and len(codes) == df[c].nunique():
                k["values"] = {v: words(v) for v in codes}
    return df, known, {"format": "Fairfold snapshot", "table": name, "table_label": label_of(name), "history": history,
                       "snapshot_created": held.created, "model_version": held.model_version}
