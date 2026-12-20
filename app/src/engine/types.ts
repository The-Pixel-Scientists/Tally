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
}

export type OptionValue = string | number | boolean | string[] | null;

export interface ProcedureOption {
  id: string;
  label: string;
  type: 'select' | 'check' | 'checks' | 'number' | 'text';
  default: OptionValue;
  choices: { value: string; label: string }[];
  hint: string;
  min: number | null;
  max: number | null;
  /** Show only while each named option holds one of the listed values. */
  show_if: Record<string, OptionValue[]> | null;
  /** The id of a slot whose chosen variable's values the answer should be one of. */
  levels_of: string;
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
}

export interface Goal {
  id: string;
  label: string;
  about: string;
  roles: { id: string; label: string; min: number; max: number | null; hint: string }[];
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

export interface Variable {
  name: string;
  label: string;
  type: VariableType;
  measure: Measure;
  /** Value labels, keyed by the value as text. */
  values: Record<string, string>;
  missing: (string | number)[];
  missing_range: [number, number] | null;
  decimals: number;
  stats: { valid: number; distinct: number; min?: number; max?: number };
}

export interface DataFile {
  id: string;
  name: string;
  source: { kind: string; file_name: string; format: string };
  variables: Variable[];
  weight: string | null;
  filter: { expr: string } | null;
  split: string[];
  rows: number;
  changed_at: string;
}

export type Cell = string | number | null;

export interface RowWindow {
  offset: number;
  total: number;
  cols: string[];
  rows: Cell[][];
}

export interface Finding {
  id: string;
  level: 'fix' | 'look' | 'note';
  title: string;
  detail: string;
  vars: { name: string; note: string }[];
  more: number;
  fix?: { label: string; op: string; args: Record<string, unknown> };
}

export interface Check {
  cases: number;
  variables: number;
  counts: Record<Finding['level'], number>;
  findings: Finding[];
}

export type ColumnFormat = 'text' | 'num' | 'num1' | 'int' | 'n' | 'pct' | 'p' | 'auto';

export interface TableBlock {
  type: 'table';
  title: string;
  columns: { key: string; label: string; format: ColumnFormat; merge?: boolean }[];
  rows: Record<string, Cell | boolean>[];
  footnotes?: string[];
  spanner?: string;
}

export interface BarChart {
  kind: 'bar';
  title: string;
  x_label: string;
  y_label: string;
  categories: string[];
  series: { name: string; values: number[] }[];
  stacked: boolean;
  horizontal: boolean;
  suffix: string;
  decimals: number;
  /** For each series, a [low, high] interval per category. */
  errors?: [number, number][][];
}

export interface BoxChart {
  kind: 'box';
  title: string;
  x_label: string;
  y_label: string;
  groups: { name: string; q1: number; median: number; q3: number; lo: number; hi: number; mean: number; n: number; outliers: number[] }[];
}

export interface HistChart {
  kind: 'hist';
  title: string;
  x_label: string;
  y_label: string;
  bins: { x0: number; x1: number; count: number }[];
  /** A normal curve scaled to the counts, as [x, y] points. */
  curve?: [number, number][];
}

export interface HeatChart {
  kind: 'heat';
  title: string;
  rows: string[];
  cols: string[];
  values: (number | null)[][];
  min: number;
  max: number;
  decimals: number;
}

export interface LineChart {
  kind: 'line';
  title: string;
  x_label: string;
  y_label: string;
  x: (number | string)[];
  x_type?: 'number' | 'category';
  series: { name: string; values: (number | null)[]; step?: boolean; dashed?: boolean; lo?: (number | null)[]; hi?: (number | null)[] }[];
  suffix: string;
  decimals: number;
  y_min?: number;
  y_max?: number;
}

export interface ScatterChart {
  kind: 'scatter';
  title: string;
  x_label: string;
  y_label: string;
  /** [x, y] or [x, y, group index]. */
  points: number[][];
  groups?: string[];
  lines?: { name: string; points: [number, number][] }[];
  labels?: string[];
  /** Larger values sit lower, as in a funnel plot. */
  flip_y?: boolean;
  note?: string;
}

export interface SegmentsChart {
  kind: 'segments';
  title: string;
  y_label: string;
  /** Each segment is a path of [x, y] points (a dendrogram's joins). */
  segments: [number, number][][];
  leaves: string[];
  leaf_step: number;
  leaf_start: number;
  cut?: number | null;
  note?: string;
}

export interface ForestChart {
  kind: 'forest';
  title: string;
  x_label: string;
  rows: { label: string; est: number; lo: number; hi: number; weight?: number; summary?: boolean }[];
  ref: number;
  log: boolean;
}

export type Chart = BarChart | BoxChart | HistChart | HeatChart | LineChart | ScatterChart | SegmentsChart | ForestChart;

export type Block =
  | { type: 'sentence'; text: string }
  | TableBlock
  | { type: 'chart'; chart: Chart }
  | { type: 'note'; text: string };

export interface Result {
  id: string;
  at: string;
  title: string;
  procedure: string;
  blocks: Block[];
  /** A short script that repeats the core of the result. */
  code: string;
  /** A full script that repeats the result exactly. */
  script: string;
  spec: { slots: Record<string, string[]>; options: Record<string, OptionValue> };
  seconds: number;
}

export interface Suggestion {
  procedure: string;
  title: string;
  why: string;
  slots: Record<string, string[]>;
  options: Record<string, OptionValue>;
  best: boolean;
}

export interface RunRequest {
  procedure: string;
  slots: Record<string, string[]>;
  options: Record<string, OptionValue>;
  keep?: boolean;
}
