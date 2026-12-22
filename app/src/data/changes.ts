// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Every change the engine offers to a file (engine/tally_engine/transforms.py),
// described once: what to ask, and the body to send. The Change menu and its
// dialog are drawn from this list, so a new change is one entry here.

import type { Measure, VariableType } from '../engine/types.ts';

export type Values = Record<string, string | string[]>;

export type Field =
  | { kind: 'vars'; id: string; label: string; hint?: string; min: number; max: number | null; measures?: Measure[]; types?: VariableType[] }
  | { kind: 'text'; id: string; label: string; hint?: string; placeholder?: string; required?: boolean; mono?: boolean; name?: boolean }
  | { kind: 'number'; id: string; label: string; hint?: string; min?: number; max?: number; step?: number }
  | { kind: 'choice'; id: string; label: string; options: { value: string; label: string; hint?: string }[] }
  | { kind: 'list'; id: string; label: string; hint?: string; numeric?: boolean }
  | { kind: 'rules'; id: string; label: string }
  /** Another open file. */
  | { kind: 'file'; id: string; label: string; hint?: string }
  /** Summaries to make: a variable and a summary of it, as many as wanted. */
  | { kind: 'measures'; id: string; label: string };

export interface Change {
  op: string;
  /** The menu item and dialog title. */
  title: string;
  group: 'Make variables' | 'Cases' | 'How the file is read' | 'Tidy';
  /** One sentence on what it does. */
  about: string;
  fields: (Field & { when?: (v: Values) => boolean })[];
  /** Starting values. */
  start?: Values;
  body: (v: Values) => Record<string, unknown>;
  /** The button that makes the change. */
  verb: string;
  /** Changes that delete data say so in the button's colour. */
  danger?: boolean;
}

/** One recode rule as typed: an old value, a range ("10-20", "lo-5", "60-hi"), "missing" or "else"; and its new value, "missing" or "copy". */
export interface Rule {
  from: string;
  to: string;
}

const one = (v: Values, id: string) => (Array.isArray(v[id]) ? (v[id] as string[])[0] : (v[id] as string)) ?? '';
const many = (v: Values, id: string) => (Array.isArray(v[id]) ? (v[id] as string[]) : v[id] ? [v[id] as string] : []);
const text = (v: Values, id: string) => (typeof v[id] === 'string' ? (v[id] as string).trim() : '');
const list = (raw: string, numeric = false) =>
  raw
    .split(numeric ? /[,;\s]+/ : /[,;]/)
    .map((p) => p.trim())
    .filter(Boolean)
    .map((p) => (numeric && Number.isFinite(Number(p)) ? Number(p) : p));

/** "10-20" to {lo, hi}; "lo-5" and "60-hi" leave an end open. A plain value stays as typed. */
export function ruleFrom(raw: string): unknown {
  const t = raw.trim();
  if (/^(missing|else)$/i.test(t)) return t.toLowerCase();
  const range = /^(lo|lowest|-?\d+(?:\.\d+)?)\s*(?:-|to|–)\s*(hi|highest|-?\d+(?:\.\d+)?)$/i.exec(t);
  if (range) return { lo: /^lo/i.test(range[1]!) ? null : Number(range[1]), hi: /^hi/i.test(range[2]!) ? null : Number(range[2]) };
  return t;
}

export function ruleTo(raw: string): unknown {
  const t = raw.trim();
  return /^(missing|copy)$/i.test(t) ? t.toLowerCase() : t;
}

export interface Summary {
  var: string;
  fn: string;
}

export const SUMMARIES: { value: string; label: string; numbers: boolean }[] = [
  { value: 'mean', label: 'Mean', numbers: true },
  { value: 'median', label: 'Median', numbers: true },
  { value: 'sum', label: 'Sum', numbers: true },
  { value: 'sd', label: 'Standard deviation', numbers: true },
  { value: 'min', label: 'Minimum', numbers: true },
  { value: 'max', label: 'Maximum', numbers: true },
  { value: 'pct_gt0', label: 'Percentage above zero', numbers: true },
  { value: 'n', label: 'Number of valid cases', numbers: false },
  { value: 'first', label: 'First value', numbers: false },
  { value: 'last', label: 'Last value', numbers: false },
];

export function measuresOf(v: Values, id = 'measures'): Summary[] {
  try {
    return JSON.parse(typeof v[id] === 'string' ? (v[id] as string) : '[]') as Summary[];
  } catch {
    return [];
  }
}

export function rulesOf(v: Values): Rule[] {
  try {
    return JSON.parse(text(v, 'rules') || '[]') as Rule[];
  } catch {
    return [];
  }
}

const NUMBERS = { types: ['number'] as VariableType[] };
const CATEGORIES = { measures: ['nominal', 'ordinal'] as Measure[] };

export const CHANGES: Change[] = [
  {
    op: 'compute',
    title: 'Compute a variable',
    group: 'Make variables',
    about: 'Works out a value for every case from a formula, into a new variable or one that is there already.',
    fields: [
      { kind: 'text', id: 'target', label: 'Into', placeholder: 'total', required: true, name: true, hint: 'A new name makes a new variable; an existing one is changed.' },
      { kind: 'text', id: 'expr', label: 'Formula', placeholder: 'q1 + q2 + q3', required: true, mono: true, hint: 'Variables by name, numbers, + - * /, and functions such as mean(q1, q2, q3), ln(income) or if(age >= 65, 1, 0).' },
      { kind: 'text', id: 'if', label: 'Only where', placeholder: 'age >= 18', mono: true, hint: 'Optional. Other cases keep the value they had, or are missing in a new variable.' },
      { kind: 'text', id: 'label', label: 'Label', placeholder: 'What the new variable records' },
    ],
    body: (v) => ({ target: text(v, 'target'), expr: text(v, 'expr'), ...(text(v, 'if') ? { if: text(v, 'if') } : {}), ...(text(v, 'label') ? { label: text(v, 'label') } : {}) }),
    verb: 'Compute',
  },
  {
    op: 'recode',
    title: 'Recode values',
    group: 'Make variables',
    about: 'Changes old values to new ones, in the same variables or into new ones. Rules are read from the top; the first that fits a value wins.',
    start: { into: 'new', rules: JSON.stringify([{ from: '', to: '' }]) },
    fields: [
      { kind: 'vars', id: 'vars', label: 'Variables', min: 1, max: null },
      {
        kind: 'choice',
        id: 'into',
        label: 'Put the new values',
        options: [
          { value: 'new', label: 'Into new variables', hint: 'The originals stay as they are.' },
          { value: 'same', label: 'Into the same variables', hint: 'Values no rule names stay as they are.' },
        ],
      },
      { kind: 'list', id: 'names', label: 'New names', hint: 'One for each variable, in order, separated by commas.', when: (v) => one(v, 'into') === 'new' },
      { kind: 'rules', id: 'rules', label: 'Rules' },
    ],
    body: (v) => ({
      vars: many(v, 'vars'),
      rules: rulesOf(v)
        .filter((r) => r.from.trim() && r.to.trim())
        .map((r) => ({ from: ruleFrom(r.from), to: ruleTo(r.to) })),
      ...(one(v, 'into') === 'new' ? { into: list(text(v, 'names')) } : {}),
    }),
    verb: 'Recode',
  },
  {
    op: 'bins',
    title: 'Cut into bands',
    group: 'Make variables',
    about: 'Makes an ordinal variable of bands from a number, such as age groups, with a label for each band.',
    start: { method: 'quantiles', n: '4' },
    fields: [
      { kind: 'vars', id: 'var', label: 'Number to cut', min: 1, max: 1, ...NUMBERS },
      { kind: 'text', id: 'into', label: 'New variable', required: true, name: true, placeholder: 'age_band' },
      {
        kind: 'choice',
        id: 'method',
        label: 'Bands',
        options: [
          { value: 'quantiles', label: 'Equal numbers of cases', hint: 'Quartiles with 4 bands, quintiles with 5.' },
          { value: 'equal_width', label: 'Equal widths' },
          { value: 'cutpoints', label: 'At cut points I choose' },
        ],
      },
      { kind: 'number', id: 'n', label: 'How many bands', min: 2, max: 20, when: (v) => one(v, 'method') !== 'cutpoints' },
      { kind: 'list', id: 'cuts', label: 'Cut points', numeric: true, hint: 'The top of each band but the last, such as 24, 44, 64.', when: (v) => one(v, 'method') === 'cutpoints' },
    ],
    body: (v) => ({ var: one(v, 'var'), into: text(v, 'into'), method: one(v, 'method'), ...(one(v, 'method') === 'cutpoints' ? { cuts: list(text(v, 'cuts'), true) } : { n: Number(text(v, 'n')) }) }),
    verb: 'Make bands',
  },
  {
    op: 'autorecode',
    title: 'Number the categories',
    group: 'Make variables',
    about: 'Makes a variable of codes 1, 2, 3 from text or from numbers with gaps, keeping the old values as labels.',
    fields: [
      { kind: 'vars', id: 'var', label: 'Variable', min: 1, max: 1 },
      { kind: 'text', id: 'into', label: 'New variable', required: true, name: true },
    ],
    body: (v) => ({ var: one(v, 'var'), into: text(v, 'into') }),
    verb: 'Number them',
  },
  {
    op: 'standardise',
    title: 'Standardise',
    group: 'Make variables',
    about: 'Makes a z score for each number: how many standard deviations a case is from the mean. Each is named Z and the old name.',
    fields: [{ kind: 'vars', id: 'vars', label: 'Numbers', min: 1, max: null, ...NUMBERS }],
    body: (v) => ({ vars: many(v, 'vars') }),
    verb: 'Standardise',
  },
  {
    op: 'rank',
    title: 'Rank cases',
    group: 'Make variables',
    about: 'Makes a variable holding each case’s rank on a number, over all cases or within groups.',
    start: { order: 'asc', ties: 'average' },
    fields: [
      { kind: 'vars', id: 'var', label: 'Rank by', min: 1, max: 1, ...NUMBERS },
      { kind: 'text', id: 'into', label: 'New variable', required: true, name: true, placeholder: 'rank' },
      { kind: 'choice', id: 'order', label: 'Rank 1 is', options: [{ value: 'asc', label: 'The smallest value' }, { value: 'desc', label: 'The largest value' }] },
      {
        kind: 'choice',
        id: 'ties',
        label: 'Tied values get',
        options: [
          { value: 'average', label: 'The mean of their ranks' },
          { value: 'min', label: 'The lowest of their ranks' },
          { value: 'max', label: 'The highest of their ranks' },
          { value: 'dense', label: 'The next rank, with no gaps' },
        ],
      },
      { kind: 'vars', id: 'by', label: 'Within groups of', hint: 'Optional.', min: 0, max: 3, ...CATEGORIES },
    ],
    body: (v) => ({ var: one(v, 'var'), into: text(v, 'into'), order: one(v, 'order'), ties: one(v, 'ties'), by: many(v, 'by') }),
    verb: 'Rank',
  },
  {
    op: 'count',
    title: 'Count values across variables',
    group: 'Make variables',
    about: 'Counts, for each case, how many of the chosen variables hold one of the values, such as how many questions were answered “Agree”.',
    fields: [
      { kind: 'vars', id: 'vars', label: 'Variables', min: 1, max: null },
      { kind: 'list', id: 'values', label: 'Values to count', hint: 'Separated by commas, such as 4, 5.' },
      { kind: 'text', id: 'into', label: 'New variable', required: true, name: true },
      { kind: 'text', id: 'label', label: 'Label' },
    ],
    body: (v) => ({ vars: many(v, 'vars'), values: list(text(v, 'values')), into: text(v, 'into'), ...(text(v, 'label') ? { label: text(v, 'label') } : {}) }),
    verb: 'Count',
  },
  {
    op: 'dummies',
    title: 'Make indicator variables',
    group: 'Make variables',
    about: 'Makes a 0 or 1 variable for each category, for models that need them. Up to 30 categories.',
    fields: [{ kind: 'vars', id: 'var', label: 'Categories of', min: 1, max: 1, ...CATEGORIES }],
    body: (v) => ({ var: one(v, 'var') }),
    verb: 'Make them',
  },
  {
    op: 'sort',
    title: 'Sort cases',
    group: 'Cases',
    about: 'Puts the cases in order by one or more variables. Missing values go last.',
    start: { dir: 'asc' },
    fields: [
      { kind: 'vars', id: 'by', label: 'Sort by', min: 1, max: 5 },
      { kind: 'choice', id: 'dir', label: 'Order', options: [{ value: 'asc', label: 'Smallest first' }, { value: 'desc', label: 'Largest first' }] },
    ],
    body: (v) => ({ by: many(v, 'by').map((name) => ({ var: name, dir: one(v, 'dir') })) }),
    verb: 'Sort',
  },
  {
    op: 'select',
    title: 'Select cases',
    group: 'Cases',
    about: 'Uses only some cases in analyses, or deletes the rest.',
    start: { mode: 'filter', percent: '10' },
    fields: [
      {
        kind: 'choice',
        id: 'mode',
        label: 'Which cases',
        options: [
          { value: 'filter', label: 'Those that meet a condition', hint: 'The others stay in the file, set aside.' },
          { value: 'sample', label: 'A random sample', hint: 'A new variable marks the cases chosen.' },
          { value: 'delete', label: 'Those that meet a condition, deleting the rest' },
        ],
      },
      { kind: 'text', id: 'expr', label: 'Condition', placeholder: 'age >= 18 and region = 2', mono: true, required: true, when: (v) => one(v, 'mode') !== 'sample' },
      { kind: 'number', id: 'percent', label: 'Percentage of cases', min: 1, max: 100, when: (v) => one(v, 'mode') === 'sample' },
    ],
    body: (v) => (one(v, 'mode') === 'sample' ? { mode: 'sample', percent: Number(text(v, 'percent')) } : { mode: one(v, 'mode'), expr: text(v, 'expr') }),
    verb: 'Select',
  },
  {
    op: 'merge',
    title: 'Add cases or variables from another file',
    group: 'Cases',
    about: 'Adds another open file’s cases below these, or its variables beside them, matching cases on a key such as an ID.',
    start: { how: 'add_cases' },
    fields: [
      { kind: 'file', id: 'other', label: 'From', hint: 'Open the other file first; it stays as it is.' },
      {
        kind: 'choice',
        id: 'how',
        label: 'Add',
        options: [
          { value: 'add_cases', label: 'Its cases, below these', hint: 'Variables with the same name line up; others are missing where a file lacks them.' },
          { value: 'add_variables', label: 'Its variables, beside these', hint: 'Each case here gets the values of the case there with the same key.' },
        ],
      },
      { kind: 'vars', id: 'keys', label: 'Match cases on', hint: 'In both files, with the same name.', min: 1, max: 3, when: (v) => one(v, 'how') === 'add_variables' },
    ],
    body: (v) => ({ other: text(v, 'other'), how: one(v, 'how'), ...(one(v, 'how') === 'add_variables' ? { keys: many(v, 'keys') } : {}) }),
    verb: 'Add',
  },
  {
    op: 'aggregate',
    title: 'Summarise by group into a new file',
    group: 'Cases',
    about: 'Makes a new file with one row per group, holding the number of cases and the summaries you choose. The filter, weight and missing codes are used as analyses use them.',
    start: { measures: JSON.stringify([{ var: '', fn: 'mean' }]) },
    fields: [
      { kind: 'vars', id: 'by', label: 'One row for each', min: 1, max: 3 },
      { kind: 'measures', id: 'measures', label: 'Summaries' },
      { kind: 'text', id: 'name', label: 'Name of the new file', placeholder: 'Optional' },
    ],
    body: (v) => ({ by: many(v, 'by'), measures: measuresOf(v).filter((m) => m.var && m.fn), ...(text(v, 'name') ? { name: text(v, 'name') } : {}) }),
    verb: 'Make the file',
  },
  {
    op: 'restructure',
    title: 'Restructure into a new file',
    group: 'Cases',
    about: 'Makes a new file with the measurements turned round: several columns into rows (long), or rows into columns (wide).',
    start: { to: 'long' },
    fields: [
      {
        kind: 'choice',
        id: 'to',
        label: 'Make it',
        options: [
          { value: 'long', label: 'Long: one row per measurement', hint: 'Such as score1, score2 and score3 becoming three rows of score.' },
          { value: 'wide', label: 'Wide: one row per case', hint: 'Such as three rows of score becoming score_1, score_2 and score_3.' },
        ],
      },
      { kind: 'vars', id: 'id', label: 'Identifies each case', hint: 'Kept on every row.', min: 0, max: 3, when: (v) => one(v, 'to') === 'long' },
      { kind: 'vars', id: 'id', label: 'Identifies each case', min: 1, max: 3, when: (v) => one(v, 'to') === 'wide' },
      { kind: 'vars', id: 'vars', label: 'Measurements to stack', hint: 'At least two, all numbers or all text.', min: 2, max: null, when: (v) => one(v, 'to') === 'long' },
      { kind: 'text', id: 'index_name', label: 'Name for which measurement', placeholder: 'index', name: true, when: (v) => one(v, 'to') === 'long' },
      { kind: 'text', id: 'value_name', label: 'Name for the value', placeholder: 'value', name: true, when: (v) => one(v, 'to') === 'long' },
      { kind: 'vars', id: 'index', label: 'Says which measurement a row is', min: 1, max: 1, when: (v) => one(v, 'to') === 'wide' },
      { kind: 'vars', id: 'vars', label: 'Values to spread into columns', min: 1, max: null, when: (v) => one(v, 'to') === 'wide' },
      { kind: 'text', id: 'name', label: 'Name of the new file', placeholder: 'Optional' },
    ],
    body: (v) =>
      one(v, 'to') === 'long'
        ? { to: 'long', id: many(v, 'id'), vars: many(v, 'vars'), ...(text(v, 'index_name') ? { index_name: text(v, 'index_name') } : {}), ...(text(v, 'value_name') ? { value_name: text(v, 'value_name') } : {}), ...(text(v, 'name') ? { name: text(v, 'name') } : {}) }
        : { to: 'wide', id: many(v, 'id'), index: one(v, 'index'), vars: many(v, 'vars'), ...(text(v, 'name') ? { name: text(v, 'name') } : {}) },
    verb: 'Make the file',
  },
  {
    op: 'clean_cases',
    title: 'Delete copies of cases',
    group: 'Cases',
    about: 'Deletes each case that is an exact copy of an earlier one.',
    fields: [],
    body: () => ({ what: 'duplicates' }),
    verb: 'Delete copies',
    danger: true,
  },
  {
    op: 'clean_cases',
    title: 'Delete empty cases',
    group: 'Cases',
    about: 'Deletes cases that hold nothing at all.',
    fields: [],
    body: () => ({ what: 'empty' }),
    verb: 'Delete empty cases',
    danger: true,
  },
  {
    op: 'add_case',
    title: 'Add a case',
    group: 'Cases',
    about: 'Adds an empty case at the end, to fill in on the grid.',
    fields: [],
    body: () => ({}),
    verb: 'Add',
  },
  {
    op: 'weight',
    title: 'Weight cases',
    group: 'How the file is read',
    about: 'Weights every analysis by a variable, and says how the sample was drawn. To make a weight from population figures, run Weights to match a population under Analyse.',
    start: { kind: 'survey' },
    fields: [
      { kind: 'vars', id: 'var', label: 'Weight', min: 1, max: 1, ...NUMBERS },
      {
        kind: 'choice',
        id: 'kind',
        label: 'Kind of weight',
        options: [
          { value: 'survey', label: 'Survey weight', hint: 'Makes the sample match the population. Standard errors allow for it.' },
          { value: 'frequency', label: 'Frequency weight', hint: 'Each case stands for that many identical cases.' },
        ],
      },
      { kind: 'vars', id: 'strata', label: 'Strata', hint: 'Optional: the groups sampled separately.', min: 0, max: 1, when: (v) => one(v, 'kind') === 'survey' },
      { kind: 'vars', id: 'cluster', label: 'Clusters', hint: 'Optional: the units sampled first, such as schools or areas.', min: 0, max: 1, when: (v) => one(v, 'kind') === 'survey' },
    ],
    body: (v) => ({ var: one(v, 'var'), kind: one(v, 'kind'), ...(one(v, 'kind') === 'survey' ? { strata: one(v, 'strata') || null, cluster: one(v, 'cluster') || null } : {}) }),
    verb: 'Weight',
  },
  {
    op: 'split',
    title: 'Split the output',
    group: 'How the file is read',
    about: 'Runs each analysis once for every group, such as once per region. Up to three variables of up to 50 values each.',
    fields: [{ kind: 'vars', id: 'vars', label: 'Split by', min: 1, max: 3, ...CATEGORIES }],
    body: (v) => ({ vars: many(v, 'vars') }),
    verb: 'Split',
  },
  {
    op: 'base',
    title: 'Base for percentages',
    group: 'How the file is read',
    about: 'Says what percentages in Frequencies, Crosstabs and Tables are out of.',
    start: { base: 'valid' },
    fields: [
      {
        kind: 'choice',
        id: 'base',
        label: 'Percentages are of',
        options: [
          { value: 'valid', label: 'The cases with an answer', hint: 'Values marked as missing are left out.' },
          { value: 'asked', label: 'Everyone asked', hint: 'Values marked as missing count as answers, such as “Don’t know”.' },
        ],
      },
    ],
    body: (v) => ({ base: one(v, 'base') }),
    verb: 'Set',
  },
  {
    op: 'missing_codes',
    title: 'Mark values as missing',
    group: 'Tidy',
    about: 'Marks codes such as 8 for “Don’t know” or −9 for “Not asked” as missing in several variables at once. The data stays as it is.',
    fields: [
      { kind: 'vars', id: 'vars', label: 'Variables', min: 1, max: null },
      { kind: 'list', id: 'codes', label: 'Codes', hint: 'Separated by commas, such as 8, 9, -9.' },
    ],
    body: (v) => ({ items: many(v, 'vars').map((name) => ({ name, codes: list(text(v, 'codes')) })) }),
    verb: 'Mark as missing',
  },
  {
    op: 'as_numbers',
    title: 'Read text as numbers',
    group: 'Tidy',
    about: 'Reads text such as “1,250”, “£40” or “35%” as numbers. Anything that is not a number becomes missing.',
    fields: [{ kind: 'vars', id: 'vars', label: 'Text variables', min: 1, max: null, types: ['text'] }],
    body: (v) => ({ vars: many(v, 'vars') }),
    verb: 'Read as numbers',
  },
  {
    op: 'tidy_text',
    title: 'Tidy spellings',
    group: 'Tidy',
    about: 'Gives each answer one spelling, where answers differ only in capitals and spaces, such as “london” and “London ”.',
    fields: [{ kind: 'vars', id: 'vars', label: 'Text variables', min: 1, max: null, types: ['text'] }],
    body: (v) => ({ vars: many(v, 'vars') }),
    verb: 'Tidy',
  },
  {
    op: 'delete_variables',
    title: 'Delete variables',
    group: 'Tidy',
    about: 'Takes variables out of the file.',
    fields: [{ kind: 'vars', id: 'vars', label: 'Variables', min: 1, max: null }],
    body: (v) => ({ vars: many(v, 'vars') }),
    verb: 'Delete',
    danger: true,
  },
];

/** What a field still needs before the change can be made, or null. */
export function needs(field: Field, v: Values): string | null {
  if (field.kind === 'vars') return many(v, field.id).length < field.min ? `Choose ${field.max === 1 ? 'a variable' : 'at least one variable'} for ${field.label}.` : null;
  if (field.kind === 'text' && field.required && !text(v, field.id)) return `Fill in ${field.label}.`;
  if (field.kind === 'rules' && !rulesOf(v).some((r) => r.from.trim() && r.to.trim())) return 'Add at least one rule: an old value and its new value.';
  if (field.kind === 'file' && !text(v, field.id)) return `Choose the file to add from.`;
  if (field.kind === 'measures' && !measuresOf(v, field.id).some((m) => m.var && m.fn)) return 'Choose at least one variable to summarise.';
  return null;
}
