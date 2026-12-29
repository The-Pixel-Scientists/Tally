// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The shapes the engine sends. They follow Stats Studio's engine exactly, so
// the same engine serves the web page and the desktop app. The recorded
// answers in fixtures/recorded-engine.json are checked against these by
// recorded.test.ts.

export type Measure = 'nominal' | 'ordinal' | 'scale';
export type VariableType = 'number' | 'text' | 'date';

export interface Family {
  id: string;
  label: string;
}

export interface Slot {
  id: string;
  label: string;
  measures: Measure[];
  types: VariableType[];
  min: number;
  max: number | null;
  hint: string;
  /** Takes a nominal number with two different answers as well: two are always in order. */
  two?: boolean;
  /** The slots whose variables this one picks from, such as two of the predictors. */
  among?: string[];
}

/** Population figures: for a variable, or several crossed, one for each category by its code; null until typed. */
export interface Targets {
  vars: string[];
  cells: { at: string[]; share: number | null }[];
}

/** The categories a dialog asks figures for, with the cases in each now. */
export interface Margin {
  vars: string[];
  title: string;
  cells: { at: string[]; label: string; n: number; share: number }[];
  /** Cases with no answer. */
  unanswered: number;
}

/** Some of a slot's variables under a name, such as the items that measure one factor. */
export interface VariableGroup {
  name: string;
  items: string[];
}

/** What leads to one thing in a path model, by name: a variable, or a factor. */
export interface VariablePaths {
  to: string;
  from: string[];
}

export type OptionValue = string | number | boolean | string[] | Targets[] | VariableGroup[] | VariablePaths[] | null;

export interface ProcedureOption {
  id: string;
  label: string;
  type: 'select' | 'check' | 'checks' | 'number' | 'text' | 'targets' | 'groups' | 'paths';
  default: OptionValue;
  choices: { value: string; label: string }[];
  hint: string;
  min: number | null;
  max: number | null;
  /** Show only while each named option holds one of the listed values. */
  show_if: Record<string, OptionValue[]> | null;
  /** The id of a slot whose chosen variable's values the answer should be one of. */
  levels_of: string;
  /** For groups: the slot whose variables are sorted into them. For paths: the slot whose variables lead to one another, and the groups option whose groups can too. For targets: the slot whose variables have the categories, when it is their combinations that are asked for, and the slot with the weight to start from. */
  of?: string;
  with?: string;
  crossed_when?: Record<string, OptionValue[]>;
  start_from?: string;
  /** For a number only the person can decide on: what to say until it is given. It has no default. */
  required?: string;
  /** The number it must be more than. */
  above?: number | null;
}

export interface Procedure {
  id: string;
  family: string;
  title: string;
  question: string;
  about: string;
  slots: Slot[];
  options: ProcedureOption[];
  weights: 'survey' | 'ignored' | 'none';
  needs_file: boolean;
  /** Groups of slots that are each optional but where at least one must be filled. */
  one_of?: { slots: string[]; message: string }[];
  /** The plugin it came from, when it is not one of Tally's own (#38). */
  plugin?: PluginName;
}

export interface PluginName {
  id: string;
  name: string;
  version: string;
  author: string;
}

/** A plugin as its file describes it. Nobody at Tally has checked any of it. */
export interface Plugin extends PluginName {
  licence: string;
  about: string;
  libraries: string[];
  sha256: string;
  analyses: Procedure[];
}

export interface Plugins {
  /** False where an organisation's policy turns plugins off. */
  allowed: boolean;
  /** Whether the Python that plugins run in has been downloaded. */
  ready: boolean;
  plugins: Plugin[];
}

export interface Goal {
  id: string;
  label: string;
  about: string;
  /** unless: another role that will do in its place, once something is in it. */
  roles: { id: string; label: string; min: number; max: number | null; hint: string; unless?: string }[];
}

export interface Catalogue {
  families: Family[];
  procedures: Procedure[];
  goals: Goal[];
  functions: { name: string; example: string; about: string }[];
  limits: { upload_bytes: number; retention_days: number; file_types: string[] };
}

export interface FileSummary {
  id: string;
  name: string;
  rows: number;
  variables: number;
  bytes: number;
  created_at: string;
  opened_at: string;
  source: { kind: string; file_name: string; format: string };
  weight: string | null;
}

/** A file the person removed, kept for a while in case it is wanted after all. */
export interface RemovedFile extends FileSummary {
  removed_at: string;
  /** How many results went with it. */
  results: number;
  /** All it takes up on disk, in bytes. */
  size: number;
}

export interface Removed {
  /** The last one removed comes first. */
  files: RemovedFile[];
  /** How long each is kept. */
  days: number;
}

export interface Variable {
  name: string;
  label: string;
  type: VariableType;
  measure: Measure;
  /** Value labels, keyed by the value as text. */
  values: Record<string, string>;
  missing: (string | number)[];
  /** Null at an end that is open, as in "99 and above". */
  missing_range: [number | null, number | null] | null;
  decimals: number;
  /** The folder it is listed in, when it is in one. */
  folder?: string;
  /** For categories that open-text answers were sorted into: the answers' variable, and the name of the sorting. */
  sorted_from?: { var: string; into: string; many: boolean };
  /** What it was called before, the last name first. */
  called?: string[];
  stats: { valid: number; distinct: number; /** The different values less those that stand for no answer; only where there are few. */ answers?: number; /** The different values themselves, in order: a number's, only where there are few. */ few?: number[]; min?: number; max?: number; /** The same less every case whose value is set as missing; only for a variable that has such codes. */ said?: { valid: number; distinct: number; min?: number; max?: number } };
}

export interface ResponseSet {
  name: string;
  label: string;
  kind: 'dichotomy' | 'category';
  vars: string[];
  counted?: string | number | null;
}

export interface DataFile {
  id: string;
  name: string;
  source: { kind: string; file_name: string; format: string; /** What the engine had to settle as it read the file, in sentences: which way round its dates were, and the like. */ notes?: string[] };
  variables: Variable[];
  weight: string | null;
  /** What kind of weight, and how the sample was drawn. Null for a survey weight on independently sampled cases. */
  design?: { kind: 'survey' | 'frequency'; strata: string | null; cluster: string | null } | null;
  /** What percentages are out of: the cases with an answer, or everyone asked. */
  base?: 'valid' | 'asked';
  /** Which cases are in use: the formula, and the same in words where it comes to plain ones. */
  filter: { expr: string; words?: string; /** Select cases as it is filled in; not there for a formula that is more than its boxes hold. */ picked?: PickedCases[] } | null;
  split: string[];
  /** Questions answered with several variables, a tick for each answer: made by splitting or sorting answers. */
  sets?: ResponseSet[];
  rows: number;
  changed_at: string;
  /** The changes made since the file was opened, oldest first (engine, #14). */
  steps?: Step[];
  /** Changes before those, oldest first, which Undo can no longer take back: made before the project was opened, or too long ago. */
  earlier?: Step[];
  /** Whether the engine can take back the newest change. */
  can_undo?: boolean;
  /** What the change said that Redo would do again; null when nothing undone is waiting. */
  redo?: string | null;
  /** Where the file was last saved as a .tally project, if it was. */
  project?: { path: string; saved_at?: string | null } | null;
  /** The report's own theme, as its project keeps it (#98). Checked again before it is used. */
  report?: { theme?: unknown } | null;
  /** Changed since it was last saved as a project; null when it never was. */
  unsaved?: boolean | null;
}

export type Cell = string | number | null;

/** The engine's MCP server for an AI assistant the person runs themselves (#128). Off unless they turn it on. */
export interface Assistant {
  enabled: boolean;
  /** Whether the assistant may also make the gentler Data-menu changes. Only counts while enabled; off by default. */
  changes?: boolean;
  command: string;
  args: string[];
  env: Record<string, string>;
  /** A ready {"mcpServers": {"tally": ...}} block for the person to paste into their assistant's settings. */
  config: unknown;
}

export interface AssistantCall {
  at: string;
  tool: string;
  arguments: Record<string, unknown>;
  outcome: string;
}

export interface RowWindow {
  offset: number;
  total: number;
  cols: string[];
  rows: Cell[][];
  /** Each row's case number in the file, from 1. Sorted windows depend on it. */
  case?: number[];
  /** With a filter on, the rows of this window that it sets aside, from 0. */
  aside?: number[];
  /** Echoed when the window is sorted; an engine that cannot sort leaves it out. */
  sort?: { by: number; desc: boolean };
}

export interface Finding {
  id: string;
  level: 'fix' | 'look' | 'note';
  title: string;
  detail: string;
  /** cases: the first few that hold what the note tells of, counted from 0. */
  vars: { name: string; note: string; cases?: number[] }[];
  more: number;
  /** The first few cases it tells of as a whole, counted from 0. */
  at?: number[];
  fix?: { label: string; op: string; args: Record<string, unknown> };
  /** Where only the person can say which is right, such as whether the day or the year comes first: one of these. */
  ways?: { label: string; op: string; args: Record<string, unknown> }[];
}

export interface Check {
  cases: number;
  variables: number;
  counts: Record<Finding['level'], number>;
  findings: Finding[];
}

export type ColumnFormat = 'text' | 'num' | `num${1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9}` | 'int' | 'n' | 'year' | 'pct' | 'p' | 'bf' | 'auto';

export interface TableBlock {
  type: 'table';
  title: string;
  columns: { key: string; label: string; format: ColumnFormat; merge?: boolean }[];
  rows: Record<string, Cell | boolean>[];
  footnotes?: string[];
  /** One heading over all the columns of figures. */
  spanner?: string;
  /** Or one over each part of a banner, from its first column to the one after its last. */
  spans?: ColumnHeading[];
}

/** A heading over some of a table's columns. */
export interface ColumnHeading {
  text: string;
  from: number;
  to: number;
}

export type { BarChart, BoxChart, Chart, ForestChart, HeatChart, HistChart, LineChart, ScatterChart, SegmentsChart } from '@tally/charts';
import type { Chart, ChartEdits } from '@tally/charts';


export type Block = (
  | { type: 'sentence'; text: string; /** Everyday words for Basic (#275); Expert and the exports leave it out. */ plain?: boolean }
  | TableBlock
  /** check: it says whether the analysis suits the data, and not what was found. */
  | { type: 'chart'; chart: Chart; check?: boolean }
  | { type: 'heading'; text: string }
  | { type: 'text'; text: string }
  /** Something the person should know about how the result was worked out: a warning, or a plain note. */
  | { type: 'notice'; level: 'info' | 'warn'; text: string }
) & { /** The measure it is of, where an analysis takes several in turn. */ about?: string };

/** How the file was set when the result was worked out. */
/** One condition of Select cases: the answers ticked, the answers left out, from and to, or letters in a text. */
export interface PickedCases {
  var: string;
  answers?: (string | number)[];
  leave?: (string | number)[];
  from?: string | number;
  to?: string | number;
  contains?: string;
  /** The cases with nothing there are in too. */
  missing?: boolean;
}

/** What is asked for while a change is filled in. also: more questions, their answers put with these; marked: with the codes that stand for no answer. */
export type Choice = { var: string; also?: string[]; marked?: boolean } | { expr: string } | { value: string } | { bands: Record<string, unknown> };

/** What Select cases shows as it is filled in: a variable's answers, or how many cases a condition leaves. */
export interface Choosing {
  by?: 'answers' | 'range' | 'contains';
  answers?: { value: string | number; label?: string | null; n?: number; already?: boolean }[];
  missing: number;
  least?: string | number;
  most?: string | number;
  average?: number;
  n?: number;
  of?: number;
  words?: string | null;
}

export interface ResultContext {
  weight?: string | null;
  /** "frequency" when the weight counts cases. */
  kind?: 'frequency';
  strata?: string;
  cluster?: string;
  /** "asked" when percentages are of everyone asked, missing codes included. */
  base?: 'asked';
  filter?: string | null;
  /** The filter in words, where it comes to plain ones. */
  filter_words?: string;
  split?: string[];
}

/**
 * A step offered under an answer. With options or slots the same analysis is
 * run again in its place, with those over its own; change names a change to
 * the data, its dialog filled in with values; apply is one that needs nothing
 * more said.
 */
export interface NextStep {
  label: string;
  options?: Record<string, OptionValue>;
  slots?: Record<string, string[]>;
  change?: string;
  values?: Record<string, string | string[]>;
  apply?: Record<string, unknown>;
  /** Another analysis, set up: its answer goes beside this one. */
  run?: { procedure: string; slots: Record<string, string[]>; options: Record<string, OptionValue> };
}

export interface Result {
  id: string;
  at: string;
  title: string;
  procedure: string;
  blocks: Block[];
  /** The method in a few lines of Python, with a note of what they leave out. */
  code: string;
  /** The same in R, for the analyses that have it. */
  r?: string;
  /** A full script that repeats the result exactly. */
  script: string;
  spec: { slots: Record<string, string[]>; options: Record<string, OptionValue> };
  seconds: number;
  context?: ResultContext;
  /** What the answer calls for next, each a button under it. */
  next?: NextStep[];
  /** The person's own note under the result. */
  note?: string;
  /** The plugin it came from. */
  plugin?: { name: string };
  /** Set anew each time it is run again in its place (#399). */
  again?: string;
  /** Kept in the Report but out of every download (#93). */
  left_out?: boolean;
  /** The person's changes to its charts, by the chart's block number (#87). */
  chart_edits?: Record<string, ChartEdits>;
  kind?: undefined;
}

/** A heading or a note of the person's own, placed among the results in the Report. */
export interface OwnItem {
  id: string;
  kind: 'heading' | 'note';
  text: string;
  at: string;
  /** Kept in the Report but out of every download (#93). */
  left_out?: boolean;
}

/** What the Report holds, in the person's order: results, and their own headings and notes. */
export type OutputItem = Result | OwnItem;

export const isResult = (item: OutputItem): item is Result => item.kind === undefined;

/** A result another file's Report holds that could not be run on this one. */
export interface Skipped {
  id: string;
  title: string;
  reason: string;
}

/** One group of a variable: its value as text, its label and its cases. */
export interface Group {
  at: string;
  label: string;
  n: number;
}

/** The Report run again on one group's cases, held by the engine for its download. */
export interface GroupOutput {
  made: string | null;
  /** The group as the report is titled: "Region: North", or "My survey: Kenya" where the variable has no label. */
  title: string;
  results: OutputItem[];
  skipped: Skipped[];
  /** Results with nothing to compare in the group: its cases gave fewer than two different answers to var. */
  alike: { title: string; var: string }[];
}

export interface Suggestion {
  procedure: string;
  title: string;
  why: string;
  slots: Record<string, string[]>;
  options: Record<string, OptionValue>;
  best: boolean;
  /** Why it will not run on these variables as they are; it comes last and is never the best. */
  refused?: string;
  /** A number to ask for before it is run, with words on how to choose it, what to say if it is not given, and a figure to start from when one is known. An optional one can be left empty. */
  ask?: { option: string; text: string; needs?: string; start?: number; optional?: boolean };
}

export interface RunRequest {
  procedure: string;
  slots: Record<string, string[]>;
  options: Record<string, OptionValue>;
  keep?: boolean;
}

/** One change to a file, as the step history lists it. */
export interface Step {
  id: string;
  op: string;
  say: string;
  at: string;
  /** "assistant" when a connected assistant made the change. */
  by?: string;
}

/** A warning about variables chosen together in Basic: a long ordered list, no or few shared cases, a constant. */
/** What the guide shows of the chosen variables with a filter on. */
export interface InUse {
  rows: number;
  variables: Record<string, { valid: number; distinct: number }>;
}

export interface Caution {
  kind: 'long_ordered' | 'no_overlap' | 'constant' | 'few_cases' | 'case_number' | 'needs_bands' | 'refused' | string;
  text: string;
  variable?: string;
  /** A change the page can make in one step, sent as a transform. */
  fix?: Record<string, unknown>;
  fix_label?: string;
  /** The variable the fix makes, to take the place of the one it is about. */
  becomes?: string;
  /** The variables that go into each place once it is mended: made by the fix, or there already. */
  fills?: Record<string, string | string[]>;
  /** The question of the guide to go on with instead, whose places `fills` names. */
  goal?: string;
  /** A change that is the person's to finish: its dialog opens with these filled in, and what it makes takes the variable's place. */
  change?: string;
  values?: Record<string, string | string[]>;
  /** A second way to mend it, as a button of its own. */
  or?: Pick<Caution, 'fix' | 'fix_label' | 'fills' | 'goal' | 'becomes'>;
  /** More of the same kind, one for each answer that may be asked about. */
  ways?: Pick<Caution, 'fix' | 'fix_label' | 'becomes' | 'goal' | 'fills'>[];
}

/** What Expert's dialog says before an analysis runs (engine check-spec): it warns and never blocks. */
export interface SpecWarning extends Caution {
  kind: 'measure' | 'type' | 'twice' | 'few_in_group' | 'many_groups' | 'weight_ignored' | Caution['kind'];
  /** The slot the warning is about, where it is about one. */
  slot?: string;
}

/** The different answers to a text question, most given first, and the categories a sorting has them in. */
export interface OpenAnswers {
  var: string;
  /** The sorting these categories are from, or null for none yet. */
  into: string | null;
  many: boolean;
  /** Every sorting of this question the file holds. */
  sortings: { into: string; many: boolean }[];
  categories: { code: number; label: string }[];
  /** Cases with an answer, and without one. */
  cases: number;
  blank: number;
  /** Cases with an answer that came after the sorting was saved, as with a new wave: saving again sorts them. */
  behind: number;
  answers: OpenAnswer[];
}

/** One answer, however it was spaced and capitalised. */
export interface OpenAnswer {
  key: string;
  text: string;
  cases: number;
  codes: number[];
}

/** How another file would line up with this one: what a person must settle (or may want to), and what will be done, in words. */
export interface LineUp {
  shared: number;
  asks: LineUpAsk[];
  notes: string[];
  /** How many cases the file will have. */
  rows: number;
  /** The other file is this one downloaded again later: the cases both have, those that are new, and those with another answer now. */
  later?: { here: number; new: number; changed: number };
  /** The other file has more about these cases: the variable that says which is which, here and there. */
  beside?: { key: string; there: string };
  /** Mostly the same people, asked the same questions again: what says who is who here and there, how many are in both, and of how many there. */
  twice?: { key: string; there: string; matched: number; of: number };
  /** The other file's variables, and the keys that are in it under no name yet. */
  names?: { name: string; label: string }[];
  unnamed?: string[];
  /** Names with no match that may be the same one written another way, for the person to say. */
  near?: { here: string; there: string }[];
}

/** The open file that another is a later download of. */
export interface LaterOf {
  id: string;
  name: string;
  here: number;
  new: number;
}

/** An open file with the same questions as another, which somebody has worked on: how many changes they made, and how many results are in its Report. */
export interface WorkedOn {
  id: string;
  name: string;
  changes: number;
  results: number;
}

/** A variable the two files hold differently: other words for the question, another label on the same code, or another spelling of an answer. */
export interface LineUpAsk {
  var: string;
  /** The question's wording in this file, and in the added one. */
  here: string;
  there: string;
  reworded: boolean;
  /** Nothing is added until it is answered. */
  must: boolean;
  /** The answers are words that differ only in capitals, spaces or marks. */
  spelling?: boolean;
  options: ('same' | 'different' | 'apart')[];
  answers: { code: string; here: string; there: string }[];
}

/** What SPSS syntax would do to a file: the commands Tally reads, and what it leaves out and why, each by its line. */
export interface SyntaxLook {
  done: { line: number; command: string; say: string }[];
  left: { line: number; command: string; why: string }[];
}
