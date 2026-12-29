// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Every change the engine offers to a file (engine/tally_engine/transforms.py),
// described once: what to ask, and the body to send. The Change menu and its
// dialog are drawn from this list, so a new change is one entry here.

import type { DataFile, Measure, VariableType } from '../engine/types.ts';
import { msg, t, tr } from '../i18n/index.ts';
import { asName, formulaOfWorking, freeName, freeNames, lackingOfWorking, nameOfWorking, workingOf } from './workings.ts';
import { mergingOf, settled } from './merging.ts';
import { boxesOf, groupsOf, lacking, wholeFormula } from './conditions.ts';

export type Values = Record<string, string | string[]>;

export type Field =
  /** among: only variables already chosen in that field are offered. */
  | { kind: 'vars'; id: string; label: string; hint?: string; min: number; max: number | null; measures?: Measure[]; types?: VariableType[]; among?: string }
  | { kind: 'text'; id: string; label: string; hint?: string; placeholder?: string; required?: boolean; mono?: boolean; name?: boolean }
  | { kind: 'number'; id: string; label: string; hint?: string; min?: number; max?: number; step?: number }
  | { kind: 'choice'; id: string; label: string; options: { value: string; label: string; hint?: string }[] }
  | { kind: 'list'; id: string; label: string; hint?: string; numeric?: boolean }
  | { kind: 'rules'; id: string; label: string }
  /** Summaries to make: a variable and a summary of it, as many as wanted. */
  | { kind: 'measures'; id: string; label: string }
  /** Which cases: conditions chosen from lists, or a formula. */
  | { kind: 'cases'; id: string; label: string }
  /** Groups to make, each with a name and conditions of its own. */
  | { kind: 'groups'; id: string; label: string }
  /** One variable from others, a step at a time. */
  | { kind: 'working'; id: string; label: string }
  /** Answers of the first variable chosen in that field, put together under names. */
  /** Answers of the variables chosen in that field, to tick; typed where there are too many. marked: those that stand for no answer as well. */
  | { kind: 'ticks'; id: string; label: string; hint?: string; of: string; marked?: boolean }
  | { kind: 'day'; id: string; label: string; hint?: string }
  | { kind: 'merge'; id: string; label: string; of: string };

export interface Change {
  op: string;
  /** The menu item and dialog title. */
  title: string;
  group: 'Variables' | 'Values' | 'Dates and times' | 'Cases' | 'Weights and filters' | 'Combine and reshape files';
  /** One sentence on what it does. */
  about: string;
  fields: (Field & { when?: (v: Values, file?: DataFile) => boolean })[];
  /** Starting values. */
  start?: Values;
  /** What the file has already, so that a setting is changed rather than typed again. */
  now?: (file: DataFile) => Values;
  body: (v: Values, file?: DataFile) => Record<string, unknown>;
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
/** Whether the rows of a new file go by a date, which can be put together by the month and so on. */
const byADate = (v: Values, file?: DataFile) => many(v, 'by').some((n) => file?.variables.some((x) => x.name === n && x.type === 'date'));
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
  /** For the percentage giving one answer: that answer, or its label. */
  is?: string;
}

export const SUMMARIES: { value: string; label: string; numbers: boolean }[] = [
  { value: 'mean', label: msg('Mean'), numbers: true },
  { value: 'median', label: msg('Median'), numbers: true },
  { value: 'sum', label: msg('Sum'), numbers: true },
  { value: 'sd', label: msg('Standard deviation'), numbers: true },
  { value: 'min', label: msg('Minimum'), numbers: true },
  { value: 'max', label: msg('Maximum'), numbers: true },
  { value: 'pct_gt0', label: msg('Percentage above zero'), numbers: true },
  { value: 'share', label: msg('Percentage giving one answer'), numbers: false },
  { value: 'n', label: msg('Number of valid cases'), numbers: false },
  { value: 'first', label: msg('First value'), numbers: false },
  { value: 'last', label: msg('Last value'), numbers: false },
];

export function measuresOf(v: Values, id = 'measures'): Summary[] {
  try {
    return JSON.parse(typeof v[id] === 'string' ? (v[id] as string) : '[]') as Summary[];
  } catch {
    return [];
  }
}

/** Answers ticked, and those typed where there were too many to tick. */
export function ticksOf(v: Values, id: string): (string | number)[] {
  const kept = text(v, id);
  try {
    const held: unknown = JSON.parse(kept || '[]');
    if (Array.isArray(held)) return held as (string | number)[];
  } catch {
    /* typed */
  }
  return list(kept.replace(/^=/, ''));
}

export function rulesOf(v: Values): Rule[] {
  try {
    return JSON.parse(text(v, 'rules') || '[]') as Rule[];
  } catch {
    return [];
  }
}

/** The questions of a scale to turn round: those still in it. */
const turned = (v: Values) => many(v, 'reverse').filter((n) => many(v, 'vars').includes(n));
/** Turning round and scoring from 0 to 100 both need the ends of the answers. */
const usesEnds = (v: Values) => turned(v).length > 0 || one(v, 'score') === 'percent';

const NUMBERS = { types: ['number'] as VariableType[] };
const CATEGORIES = { measures: ['nominal', 'ordinal'] as Measure[] };

/** The figures each kind of study report needs, in the order they are asked for. */
const STUDY_PARTS: Record<string, string[]> = {
  means: ['n1', 'mean1', 'sd1', 'n2', 'mean2', 'sd2'],
  events: ['events1', 'n1', 'events2', 'n2'],
  correlation: ['r', 'n'],
  interval: ['estimate', 'low', 'high'],
  variance: ['estimate', 'variance'],
};
const STUDY_PART_LABELS: [string, string][] = [
  ['events1', msg('First group: how many it happened to')],
  ['n1', msg('First group: cases')],
  ['mean1', msg('First group: mean')],
  ['sd1', msg('First group: standard deviation')],
  ['events2', msg('Second group: how many it happened to')],
  ['n2', msg('Second group: cases')],
  ['mean2', msg('Second group: mean')],
  ['sd2', msg('Second group: standard deviation')],
  ['r', msg('Correlation')],
  ['n', msg('Cases')],
  ['estimate', msg('Effect')],
  ['low', msg('Lower end of its interval')],
  ['high', msg('Upper end of its interval')],
  ['variance', msg('Its variance')],
];
const studyParts: Change['fields'] = STUDY_PART_LABELS.map(([id, label]) => ({
  kind: 'vars',
  id,
  label,
  min: 1,
  max: 1,
  types: ['number'],
  when: (v) => (STUDY_PARTS[one(v, 'gives')] ?? []).includes(id),
}));

export const CHANGES: Change[] = [
  {
    op: 'compute',
    title: msg('Compute a variable'),
    group: 'Variables',
    about: msg('Works out a value for every case from a formula, into a new variable or one that is there already.'),
    fields: [
      { kind: 'text', id: 'target', label: msg('Into'), placeholder: 'total', required: true, name: true, hint: msg('A new name makes a new variable; an existing one is changed.') },
      { kind: 'text', id: 'expr', label: msg('Formula'), placeholder: 'q1 + q2 + q3', required: true, mono: true, hint: msg('Variables by name, numbers, + - * /, and functions such as mean(q1, q2, q3), ln(income) or if(age >= 65, 1, 0).') },
      { kind: 'text', id: 'if', label: msg('Only where'), placeholder: 'age >= 18', mono: true, hint: msg('Optional. Other cases keep the value they had, or are missing in a new variable.') },
      { kind: 'text', id: 'label', label: msg('Label'), placeholder: msg('What the new variable records') },
    ],
    body: (v) => ({ target: text(v, 'target'), expr: text(v, 'expr'), ...(text(v, 'if') ? { if: text(v, 'if') } : {}), ...(text(v, 'label') ? { label: text(v, 'label') } : {}) }),
    verb: msg('Compute'),
  },
  {
    op: 'compute',
    title: msg('Add, take away or divide'),
    group: 'Variables',
    about: msg('Works out one thing from others for every case, such as income less costs, or a share as a percentage, into a new variable.'),
    fields: [
      { kind: 'working', id: 'working', label: msg('Work out') },
      { kind: 'text', id: 'label', label: msg('What to call it'), hint: msg('Left empty, it is called what it is, such as Income less Costs.') },
    ],
    body: (v, file) => {
      const working = workingOf(text(v, 'working'));
      const label = text(v, 'label') || (file ? nameOfWorking(working, file) : '');
      return { target: freeName(label, file?.variables ?? []), expr: formulaOfWorking(working), label };
    },
    verb: msg('Work it out'),
  },
  {
    op: 'time_between',
    title: msg('Time between two dates or times'),
    group: 'Dates and times',
    about: msg('Works out how long it was from one date to another, such as from when a case was opened to when it was closed, and which cases are not there yet. Two times of day, such as 09:05 and 5:30 pm, give the hours between them, or the minutes where most are under an hour.'),
    start: { unit: 'days', days: 'between', open: 'so_far' },
    fields: [
      { kind: 'vars', id: 'start', label: msg('From'), min: 1, max: 1, types: ['date', 'text'] },
      { kind: 'vars', id: 'end', label: msg('To'), min: 0, max: 1, types: ['date', 'text'], hint: msg('Leave it empty for how long ago each was, such as a length of service.') },
      {
        kind: 'choice',
        id: 'unit',
        label: msg('Count in'),
        options: [
          { value: 'days', label: msg('Days') },
          { value: 'weeks', label: msg('Weeks') },
          { value: 'months', label: msg('Months') },
          { value: 'years', label: msg('Years') },
          { value: 'hours', label: msg('Hours'), hint: msg('For dates that hold a time.') },
          { value: 'minutes', label: msg('Minutes'), hint: msg('For dates that hold a time.') },
        ],
      },
      {
        kind: 'choice',
        id: 'days',
        label: msg('Which days'),
        when: (v) => one(v, 'unit') === 'days' && many(v, 'end').length > 0,
        options: [
          { value: 'between', label: msg('From one to the other'), hint: msg('Monday to Wednesday is 2 days.') },
          { value: 'all', label: msg('The first and the last as well'), hint: msg('Monday to Wednesday is 3 days, as for time off or a hire.') },
          { value: 'weekdays', label: msg('Weekdays only, the first and the last as well'), hint: msg('Friday to Monday is 2 days. Public holidays are counted too.') },
        ],
      },
      {
        kind: 'choice',
        id: 'open',
        label: msg('A case with no second date'),
        options: [
          { value: 'so_far', label: msg('Is not over yet'), hint: msg('Counted up to the last date there is. A second variable says whether it is over, for Time until something happens.') },
          { value: 'leave', label: msg('Has no time'), hint: msg('Left empty.') },
        ],
      },
      { kind: 'day', id: 'until', label: msg('Count up to'), hint: msg('The day the file was made. Left empty, it is the last date in either variable, or today where there is only one.'), when: (v) => one(v, 'open') !== 'leave' },
      { kind: 'text', id: 'into', label: msg('New variable'), hint: msg('Left empty, it is named after the second date, such as days_to_closed.'), name: true },
    ],
    body: (v) => ({ start: one(v, 'start'), end: one(v, 'end'), unit: one(v, 'unit'), ...(one(v, 'unit') === 'days' && one(v, 'days') !== 'between' ? { days: one(v, 'days') } : {}), open: one(v, 'open'), ...(one(v, 'open') !== 'leave' && text(v, 'until') ? { until: text(v, 'until') } : {}), ...(text(v, 'into') ? { into: text(v, 'into') } : {}) }),
    verb: msg('Work it out'),
  },
  {
    op: 'in_date',
    title: msg('What is in date, or was done lately'),
    group: 'Dates and times',
    about: msg('Says yes or no for each date: whether a certificate or a contract is still in date, or whether a service, a check or a visit was lately enough. The yes or no can be counted, compared and listed.'),
    start: { means: 'ends', lasts: '12', blank: 'leave' },
    fields: [
      { kind: 'vars', id: 'vars', label: msg('Dates'), min: 1, max: null, types: ['date'] },
      {
        kind: 'choice',
        id: 'means',
        label: msg('Each date is'),
        options: [
          { value: 'ends', label: msg('The day it runs out') },
          { value: 'done', label: msg('The day it was last done') },
        ],
      },
      {
        kind: 'choice',
        id: 'lasts',
        label: msg('Done in the last'),
        when: (v) => one(v, 'means') === 'done',
        options: [
          { value: '3', label: msg('3 months') },
          { value: '6', label: msg('6 months') },
          { value: '12', label: msg('12 months') },
          { value: '24', label: msg('2 years') },
          { value: '36', label: msg('3 years') },
          { value: '60', label: msg('5 years') },
        ],
      },
      { kind: 'day', id: 'on', label: msg('On this day'), hint: msg('Leave it empty for today.') },
      {
        kind: 'choice',
        id: 'blank',
        label: msg('A case with no date'),
        options: [
          { value: 'leave', label: msg('Is left out') },
          { value: 'no', label: msg('Is a no'), hint: msg('Never done, or never had one.') },
        ],
      },
    ],
    body: (v) => ({ vars: many(v, 'vars'), ...(one(v, 'means') === 'done' ? { lasts: Number(one(v, 'lasts')) } : {}), ...(text(v, 'on') ? { on: text(v, 'on') } : {}), blank: one(v, 'blank') }),
    verb: msg('Make a yes or no'),
  },
  {
    op: 'age',
    title: msg('Age from a date of birth'),
    group: 'Dates and times',
    about: msg('Works out how old each person was, in whole years, on the day they answered or on one day for everybody.'),
    fields: [
      { kind: 'vars', id: 'start', label: msg('Date of birth'), min: 1, max: 1, types: ['date'] },
      { kind: 'vars', id: 'end', label: msg('On the day in'), hint: msg('Another date, such as the day of the visit. Left empty, it is one day for everybody.'), min: 0, max: 1, types: ['date'] },
      { kind: 'day', id: 'on', label: msg('On one day'), hint: msg('Left empty, it is today.'), when: (v) => many(v, 'end').length === 0 },
      { kind: 'text', id: 'into', label: msg('New variable'), hint: msg('Left empty, it is named Age.'), name: true },
    ],
    body: (v) => {
      const at = many(v, 'end')[0];
      const on = at ? {} : text(v, 'on') ? { on: text(v, 'on') } : {};
      return { start: one(v, 'start'), ...(at ? { end: at } : on), ...(text(v, 'into') ? { into: text(v, 'into') } : {}) };
    },
    verb: msg('Work it out'),
  },
  {
    op: 'group_answers',
    title: msg('Put answers together'),
    group: 'Values',
    about: msg('Puts several answers under one name, such as Agree and Strongly agree as Agree, or the smaller towns as Elsewhere. They go in a new variable; the answers as they were stay in the file.'),
    fields: [
      { kind: 'vars', id: 'vars', label: msg('Variable'), hint: msg('Several questions with the same answers can be done alike.'), min: 1, max: null, types: ['number', 'text'] },
      { kind: 'merge', id: 'to', label: msg('Answers to put together'), of: 'vars' },
      { kind: 'text', id: 'label', label: msg('What to call it'), hint: msg('Optional.'), when: (v) => many(v, 'vars').length === 1 },
    ],
    body: (v) => ({ vars: many(v, 'vars'), to: settled(mergingOf(text(v, 'to'))), ...(many(v, 'vars').length === 1 && text(v, 'label') ? { label: text(v, 'label') } : {}) }),
    verb: msg('Put them together'),
  },
  {
    op: 'recode',
    title: msg('Recode values'),
    group: 'Values',
    about: msg('Changes old values to new ones, in the same variables or into new ones. Rules are read from the top; the first that fits a value wins.'),
    start: { into: 'new', rules: JSON.stringify([{ from: '', to: '' }]) },
    fields: [
      { kind: 'vars', id: 'vars', label: msg('Variables'), min: 1, max: null },
      {
        kind: 'choice',
        id: 'into',
        label: msg('Put the new values'),
        options: [
          { value: 'new', label: msg('Into new variables'), hint: msg('The originals stay as they are.') },
          { value: 'same', label: msg('Into the same variables'), hint: msg('Values no rule names stay as they are.') },
        ],
      },
      { kind: 'list', id: 'names', label: msg('New names'), hint: msg('One for each variable, in order, separated by commas. Left empty, each is named after the old one, such as q1_recoded.'), when: (v) => one(v, 'into') === 'new' },
      { kind: 'rules', id: 'rules', label: msg('Rules') },
    ],
    body: (v, file) => ({
      vars: many(v, 'vars'),
      rules: rulesOf(v)
        .filter((r) => r.from.trim() && r.to.trim())
        .map((r) => ({ from: ruleFrom(r.from), to: ruleTo(r.to) })),
      ...(one(v, 'into') === 'new' ? { into: text(v, 'names') ? list(text(v, 'names')).map((n) => asName(String(n))) : freeNames(many(v, 'vars'), file?.variables ?? [], '_recoded') } : {}),
    }),
    verb: msg('Recode'),
  },
  {
    op: 'bins',
    title: msg('Cut into bands'),
    group: 'Values',
    about: msg('Makes an ordinal variable of bands from a number, such as age groups, with a label for each band.'),
    start: { method: 'quantiles', n: '4' },
    fields: [
      { kind: 'vars', id: 'var', label: msg('Number to cut'), min: 1, max: 1, ...NUMBERS },
      { kind: 'text', id: 'into', label: msg('New variable'), name: true, hint: msg('Left empty, it is named after the number, such as age_band.') },
      {
        kind: 'choice',
        id: 'method',
        label: msg('Bands'),
        options: [
          { value: 'quantiles', label: msg('Equal numbers of cases'), hint: msg('Quartiles with 4 bands, quintiles with 5.') },
          { value: 'equal_width', label: msg('Equal widths') },
          { value: 'cutpoints', label: msg('At cut points I choose') },
        ],
      },
      { kind: 'number', id: 'n', label: msg('How many bands'), min: 2, max: 20, when: (v) => one(v, 'method') !== 'cutpoints' },
      { kind: 'list', id: 'cuts', label: msg('Cut points'), numeric: true, hint: msg('The top of each band but the last, such as 24, 44, 64.'), when: (v) => one(v, 'method') === 'cutpoints' },
    ],
    body: (v, file) => ({ var: one(v, 'var'), into: text(v, 'into') || freeName(one(v, 'var'), file?.variables ?? [], '_band'), method: one(v, 'method'), ...(one(v, 'method') === 'cutpoints' ? { cuts: list(text(v, 'cuts'), true) } : { n: Number(text(v, 'n')) }) }),
    verb: msg('Make bands'),
  },
  {
    op: 'make_groups',
    title: msg('Make your own groups'),
    group: 'Variables',
    about: msg('Puts cases in groups that you name, by what you tick, such as customers under 25 in the North. The groups go in a new variable, to count or to compare.'),
    start: { rest: 'own', others: 'The rest' },
    fields: [
      { kind: 'text', id: 'label', label: msg('What the groups are'), placeholder: msg('Kind of customer'), required: true },
      { kind: 'groups', id: 'groups', label: msg('Groups') },
      {
        kind: 'choice',
        id: 'rest',
        label: msg('Cases that are in none of them'),
        options: [
          { value: 'own', label: msg('Are a group as well') },
          { value: 'out', label: msg('Are left out') },
        ],
      },
      { kind: 'text', id: 'others', label: msg('What to call that group'), required: true, when: (v) => one(v, 'rest') !== 'out' },
    ],
    body: (v, file) => ({
      label: text(v, 'label'),
      groups: file ? groupsOf(text(v, 'groups')).map((g) => ({ name: g.name.trim(), expr: wholeFormula(g.boxes, file) })) : [],
      rest: one(v, 'rest') === 'out' ? '' : text(v, 'others'),
    }),
    verb: msg('Make the groups'),
  },
  {
    op: 'date_groups',
    title: msg('Group dates'),
    group: 'Dates and times',
    about: msg('Makes groups from a date, in their order and with their names, such as the month each person answered in, to count and compare.'),
    start: { by: 'month' },
    fields: [
      { kind: 'vars', id: 'var', label: msg('Date'), min: 1, max: 1, types: ['date'] },
      {
        kind: 'choice',
        id: 'by',
        label: msg('Group by'),
        options: [
          { value: 'year', label: msg('Year') },
          { value: 'quarter', label: msg('Quarter'), hint: msg('Such as Jan to Mar 2025.') },
          { value: 'month', label: msg('Month'), hint: msg('Such as Mar 2025.') },
          { value: 'week', label: msg('Week'), hint: msg('Weeks start on a Monday.') },
          { value: 'month_of_year', label: msg('Month of the year'), hint: msg('January to December, whatever the year.') },
          { value: 'weekday', label: msg('Day of the week') },
          { value: 'hour', label: msg('Hour of the day'), hint: msg('For dates that hold a time.') },
        ],
      },
      { kind: 'text', id: 'into', label: msg('New variable'), hint: msg('Left empty, it is named after the date, such as visited_month.'), name: true },
    ],
    body: (v) => ({ var: one(v, 'var'), by: one(v, 'by'), ...(text(v, 'into') ? { into: text(v, 'into') } : {}) }),
    verb: msg('Group'),
  },
  {
    op: 'autorecode',
    title: msg('Number the categories'),
    group: 'Values',
    about: msg('Gives answers the codes 1, 2, 3, keeping the words as labels. Words that run from low to high, such as “Strongly disagree” to “Strongly agree”, are numbered in that order, and questions with the same answers get the same codes.'),
    start: { how: 'new', ending: '_n' },
    fields: [
      { kind: 'vars', id: 'vars', label: msg('Variables'), min: 1, max: null },
      {
        kind: 'choice',
        id: 'how',
        label: msg('Put the numbers'),
        options: [
          { value: 'new', label: msg('In new variables, beside these') },
          { value: 'replace', label: msg('In the same variables, in place of the words'), hint: msg('Tables look the same, because the words stay as labels. Only for variables that hold words.') },
        ],
      },
      { kind: 'text', id: 'ending', label: msg('Ending for the new names'), hint: msg('Added to each name, so that q1 gives q1_n.'), required: true, when: (v) => text(v, 'how') !== 'replace' },
    ],
    body: (v) => ({ vars: many(v, 'vars'), ...(text(v, 'how') === 'replace' ? { replace: true } : { ending: text(v, 'ending') }) }),
    verb: msg('Number them'),
  },
  {
    op: 'scale',
    title: msg('Make a scale'),
    group: 'Variables',
    about: msg('Makes one score for each case from several questions on the same theme, such as eight on satisfaction. The questions themselves stay as they are. Reliability analysis says whether they belong together.'),
    start: { score: 'mean' },
    fields: [
      { kind: 'vars', id: 'vars', label: msg('Questions'), min: 2, max: null, ...NUMBERS },
      { kind: 'vars', id: 'reverse', label: msg('Worded the other way round'), hint: msg('Where a high answer means the opposite. They are turned round for the score.'), min: 0, max: null, ...NUMBERS, among: 'vars', when: (v) => many(v, 'vars').length > 1 },
      { kind: 'text', id: 'into', label: msg('New variable'), required: true, name: true, placeholder: 'satisfaction' },
      {
        kind: 'choice',
        id: 'score',
        label: msg('The score is'),
        options: [
          { value: 'mean', label: msg('The mean answer') },
          { value: 'sum', label: msg('The total of the answers') },
          { value: 'percent', label: msg('From 0 to 100'), hint: msg('0 is the lowest answer throughout and 100 the highest. Suits questions with different ranges of answers.') },
        ],
      },
      { kind: 'number', id: 'least', label: msg('Questions a case must have answered'), hint: msg('Left empty, at least half of them. A case with fewer has no score.'), min: 1, step: 1 },
      { kind: 'number', id: 'lo', label: msg('Lowest answer possible'), hint: msg('Left empty, taken from the value labels, or from the answers given.'), when: usesEnds },
      { kind: 'number', id: 'hi', label: msg('Highest answer possible'), hint: msg('Left empty, taken from the value labels, or from the answers given.'), when: usesEnds },
      { kind: 'text', id: 'label', label: msg('Label'), placeholder: msg('Optional') },
    ],
    body: (v) => ({
      vars: many(v, 'vars'),
      into: text(v, 'into'),
      score: one(v, 'score'),
      ...(turned(v).length ? { reverse: turned(v) } : {}),
      ...(text(v, 'least') ? { least: Number(text(v, 'least')) } : {}),
      ...(usesEnds(v) && text(v, 'lo') ? { lo: Number(text(v, 'lo')) } : {}),
      ...(usesEnds(v) && text(v, 'hi') ? { hi: Number(text(v, 'hi')) } : {}),
      ...(text(v, 'label') ? { label: text(v, 'label') } : {}),
    }),
    verb: msg('Make the scale'),
  },
  {
    op: 'standardise',
    title: msg('Standardise'),
    group: 'Variables',
    about: msg('Makes a z score for each number: how many standard deviations a case is from the mean. Each is named Z and the old name.'),
    fields: [{ kind: 'vars', id: 'vars', label: msg('Numbers'), min: 1, max: null, ...NUMBERS }],
    body: (v) => ({ vars: many(v, 'vars') }),
    verb: msg('Standardise'),
  },
  {
    op: 'rank',
    title: msg('Rank cases'),
    group: 'Variables',
    about: msg('Makes a variable holding each case’s rank on a number, over all cases or within groups.'),
    start: { order: 'asc', ties: 'average' },
    fields: [
      { kind: 'vars', id: 'var', label: msg('Rank by'), min: 1, max: 1, ...NUMBERS },
      { kind: 'text', id: 'into', label: msg('New variable'), name: true, hint: msg('Left empty, it is named after the number, such as sales_rank.') },
      { kind: 'choice', id: 'order', label: msg('Rank 1 is'), options: [{ value: 'asc', label: msg('The smallest value') }, { value: 'desc', label: msg('The largest value') }] },
      {
        kind: 'choice',
        id: 'ties',
        label: msg('Tied values get'),
        options: [
          { value: 'average', label: msg('The mean of their ranks') },
          { value: 'min', label: msg('The lowest of their ranks') },
          { value: 'max', label: msg('The highest of their ranks') },
          { value: 'dense', label: msg('The next rank, with no gaps') },
        ],
      },
      { kind: 'vars', id: 'by', label: msg('Within groups of'), hint: msg('Optional.'), min: 0, max: 3, ...CATEGORIES },
    ],
    body: (v, file) => ({ var: one(v, 'var'), into: text(v, 'into') || freeName(one(v, 'var'), file?.variables ?? [], '_rank'), order: one(v, 'order'), ties: one(v, 'ties'), by: many(v, 'by') }),
    verb: msg('Rank'),
  },
  {
    op: 'count',
    title: msg('Count values across variables'),
    group: 'Variables',
    about: msg('Counts, for each case, how many of the chosen variables hold one of the values, such as how many questions were answered “Agree”.'),
    fields: [
      { kind: 'vars', id: 'vars', label: msg('Variables'), min: 1, max: null },
      { kind: 'ticks', id: 'values', label: msg('Answers to count'), of: 'vars' },
      { kind: 'text', id: 'into', label: msg('New variable'), name: true, hint: msg('Left empty, it is called times_answered.') },
    ],
    body: (v, file) => ({ vars: many(v, 'vars'), values: ticksOf(v, 'values'), into: text(v, 'into') || freeName('times answered', file?.variables ?? []) }),
    verb: msg('Count'),
  },
  {
    op: 'dummies',
    title: msg('Make indicator variables'),
    group: 'Variables',
    about: msg('Makes a 0 or 1 variable for each category, for models that need them. Up to 30 categories.'),
    fields: [{ kind: 'vars', id: 'var', label: msg('Categories of'), min: 1, max: 1, ...CATEGORIES }],
    body: (v) => ({ var: one(v, 'var') }),
    verb: msg('Make them'),
  },
  {
    op: 'one_choice',
    title: msg('Put ticks together as one variable'),
    group: 'Variables',
    about: msg('For a question with one answer each that has a variable for each answer, of ticks or of 0 and 1, such as region_north and region_south. Makes one variable that says which answer each case has. The ticks stay as they are.'),
    fields: [
      { kind: 'vars', id: 'vars', label: msg('One for each answer'), min: 2, max: null },
      { kind: 'text', id: 'into', label: msg('New variable'), name: true, hint: msg('Left empty, it is named from the headings.') },
    ],
    body: (v) => ({ vars: many(v, 'vars'), ...(text(v, 'into') ? { into: text(v, 'into') } : {}) }),
    verb: msg('Put together'),
  },
  {
    op: 'split_answers',
    title: msg('Split several answers in one cell'),
    group: 'Variables',
    about: msg('For a question where people could choose more than one answer, written as “Email;Phone” in one cell. Makes a 1 or 0 variable for each answer, and a set of them for Multiple response. Where the cell says how many of each, such as “2 adults, 1 child”, it makes a number for each and one for all of them. Where people put things in order, it makes the place of each, 1 for first.'),
    fields: [
      { kind: 'vars', id: 'vars', label: msg('Questions'), min: 1, max: null, types: ['text'] },
      {
        kind: 'choice',
        id: 'sep',
        label: msg('Between the answers'),
        options: [
          { value: 'auto', label: msg('Work it out') },
          { value: ';', label: msg('Semicolons') },
          { value: ',', label: msg('Commas') },
          { value: '|', label: msg('Upright bars') },
          { value: '/', label: msg('Slashes') },
          { value: '\n', label: msg('New lines') },
        ],
      },
      {
        kind: 'choice',
        id: 'rare',
        label: msg('Answers only one person gave'),
        options: [
          { value: 'together', label: msg('Put together as “Another answer”') },
          { value: 'apart', label: msg('A variable for each') },
        ],
      },
    ],
    start: { sep: 'auto', rare: 'together' },
    body: (v) => ({ vars: many(v, 'vars'), ...(one(v, 'sep') === 'auto' ? {} : { sep: one(v, 'sep') }), rare: one(v, 'rare') !== 'apart' }),
    verb: msg('Split them'),
  },
  {
    op: 'sort',
    title: msg('Sort cases'),
    group: 'Cases',
    about: msg('Puts the cases in order by one or more variables. Missing values go last.'),
    start: { dir: 'asc' },
    fields: [
      { kind: 'vars', id: 'by', label: msg('Sort by'), min: 1, max: 5 },
      { kind: 'choice', id: 'dir', label: msg('Order'), options: [{ value: 'asc', label: msg('Smallest first') }, { value: 'desc', label: msg('Largest first') }] },
    ],
    body: (v) => ({ by: many(v, 'by').map((name) => ({ var: name, dir: one(v, 'dir') })) }),
    verb: msg('Sort'),
  },
  {
    op: 'select',
    title: msg('Select cases'),
    group: 'Weights and filters',
    about: msg('Uses only some cases in analyses, or deletes the rest.'),
    start: { mode: 'filter', percent: '10', by: 'boxes' },
    now: (f): Values => (f.filter ? { expr: f.filter.expr, ...(f.filter.picked ? { conditions: JSON.stringify(f.filter.picked) } : { by: 'formula' }) } : {}),
    fields: [
      {
        kind: 'choice',
        id: 'mode',
        label: msg('Which cases'),
        options: [
          { value: 'filter', label: msg('Those that meet a condition'), hint: msg('The others stay in the file, set aside.') },
          { value: 'sample', label: msg('A random sample'), hint: msg('A new variable marks the cases chosen.') },
          { value: 'delete', label: msg('Those that meet a condition, deleting the rest') },
        ],
      },
      { kind: 'cases', id: 'conditions', label: msg('Condition'), when: (v) => one(v, 'mode') !== 'sample' },
      { kind: 'number', id: 'percent', label: msg('Percentage of cases'), min: 1, max: 100, when: (v) => one(v, 'mode') === 'sample' },
    ],
    body: (v, file) =>
      one(v, 'mode') === 'sample'
        ? { mode: 'sample', percent: Number(text(v, 'percent')) }
        : { mode: one(v, 'mode'), expr: one(v, 'by') === 'formula' || !file ? text(v, 'expr') : wholeFormula(boxesOf(text(v, 'conditions')), file) },
    verb: msg('Select'),
  },
  {
    op: 'aggregate',
    title: msg('Summarise by group into a new file'),
    group: 'Combine and reshape files',
    about: msg('Makes a new file with one row per group, holding the number of cases and the summaries you choose. The filter, weight and missing codes are used as analyses use them.'),
    start: { measures: JSON.stringify([{ var: '', fn: 'mean' }]) },
    fields: [
      { kind: 'vars', id: 'by', label: msg('One row for each'), min: 1, max: 3 },
      {
        kind: 'choice',
        id: 'every',
        label: msg('Dates go by'),
        options: [
          { value: '', label: msg('Each date as it is') },
          { value: 'hour', label: msg('Hour'), hint: msg('For dates that hold a time.') },
          { value: 'day', label: msg('Day') },
          { value: 'week', label: msg('Week'), hint: msg('Weeks start on a Monday.') },
          { value: 'month', label: msg('Month') },
          { value: 'quarter', label: msg('Quarter') },
          { value: 'year', label: msg('Year') },
        ],
        when: byADate,
      },
      { kind: 'measures', id: 'measures', label: msg('Summaries') },
      { kind: 'text', id: 'name', label: msg('Name of the new file'), placeholder: msg('Optional') },
    ],
    body: (v, file) => ({ by: many(v, 'by'), ...(byADate(v, file) && one(v, 'every') ? { every: one(v, 'every') } : {}), measures: measuresOf(v).filter((m) => m.var && m.fn).map((m) => ({ var: m.var, fn: m.fn, ...(m.fn === 'share' ? { is: (m.is ?? '').trim() } : {}) })), ...(text(v, 'name') ? { name: text(v, 'name') } : {}) }),
    verb: msg('Make the file'),
  },
  {
    op: 'fill_periods',
    title: msg('Fill in the periods a series leaves out'),
    group: 'Combine and reshape files',
    about: msg('Makes a copy of the file with a row for each day, week, month or hour that has none, so that a season does not slip at every gap. A new variable says which figures were filled in.'),
    start: { how: 'between' },
    fields: [
      { kind: 'vars', id: 'time', label: msg('The date'), min: 1, max: 1, types: ['date', 'text'] },
      { kind: 'vars', id: 'vars', label: msg('The figures to fill in'), min: 1, max: null, types: ['number'] },
      {
        kind: 'choice',
        id: 'how',
        label: msg('Fill them in'),
        options: [
          { value: 'between', label: msg('From the figures either side'), hint: msg('For what went on but was not written down, such as a price or a temperature.') },
          { value: 'nought', label: msg('With 0'), hint: msg('For days when nothing happened, such as no sales.') },
        ],
      },
    ],
    body: (v) => ({ time: one(v, 'time'), vars: many(v, 'vars'), how: one(v, 'how') }),
    verb: msg('Make the file'),
  },
  {
    op: 'restructure',
    title: msg('Restructure into a new file'),
    group: 'Combine and reshape files',
    about: msg('Makes a new file with the measurements turned round: several columns into rows (long), rows into columns (wide), or the whole table on its other side.'),
    start: { to: 'long' },
    fields: [
      {
        kind: 'choice',
        id: 'to',
        label: msg('Make it'),
        options: [
          { value: 'long', label: msg('Long: one row per measurement'), hint: msg('Such as score1, score2 and score3 becoming three rows of score.') },
          { value: 'wide', label: msg('Wide: one row per case'), hint: msg('Such as three rows of score becoming score_1, score_2 and score_3.') },
          { value: 'flip', label: msg('Turned round: rows become columns'), hint: msg('For a table with the people along the top, and Age, Town and Score down the side.') },
        ],
      },
      { kind: 'vars', id: 'id', label: msg('Identifies each case'), hint: msg('Kept on every row.'), min: 0, max: 3, when: (v) => one(v, 'to') === 'long' },
      { kind: 'vars', id: 'id', label: msg('Identifies each case'), min: 1, max: 3, when: (v) => one(v, 'to') === 'wide' },
      { kind: 'vars', id: 'id', label: msg('Names the new columns'), hint: msg('The column that says what each row is.'), min: 0, max: 1, when: (v) => one(v, 'to') === 'flip' },
      { kind: 'vars', id: 'vars', label: msg('Measurements to stack'), hint: msg('At least two, all numbers or all text.'), min: 2, max: null, when: (v) => one(v, 'to') === 'long' },
      { kind: 'text', id: 'index_name', label: msg('Name for which measurement'), placeholder: 'index', name: true, when: (v) => one(v, 'to') === 'long' },
      { kind: 'text', id: 'value_name', label: msg('Name for the value'), placeholder: 'value', name: true, when: (v) => one(v, 'to') === 'long' },
      { kind: 'vars', id: 'index', label: msg('Says which measurement a row is'), min: 1, max: 1, when: (v) => one(v, 'to') === 'wide' },
      { kind: 'vars', id: 'vars', label: msg('Values to spread into columns'), min: 1, max: null, when: (v) => one(v, 'to') === 'wide' },
      { kind: 'text', id: 'name', label: msg('Name of the new file'), placeholder: msg('Optional') },
    ],
    body: (v) =>
      one(v, 'to') === 'flip'
        ? { to: 'flip', id: many(v, 'id'), ...(text(v, 'name') ? { name: text(v, 'name') } : {}) }
        : one(v, 'to') === 'long'
        ? { to: 'long', id: many(v, 'id'), vars: many(v, 'vars'), ...(text(v, 'index_name') ? { index_name: text(v, 'index_name') } : {}), ...(text(v, 'value_name') ? { value_name: text(v, 'value_name') } : {}), ...(text(v, 'name') ? { name: text(v, 'name') } : {}) }
        : { to: 'wide', id: many(v, 'id'), index: one(v, 'index'), vars: many(v, 'vars'), ...(text(v, 'name') ? { name: text(v, 'name') } : {}) },
    verb: msg('Make the file'),
  },
  {
    op: 'count_table',
    title: msg('Lay out a table of counts'),
    group: 'Combine and reshape files',
    about: msg('For figures that are already counted up, such as 1,000 visitors and 120 buyers, or answers down the side and regions along the top. Makes a new file with a row for each count, which can be tabled and tested like the answers it came from.'),
    fields: [
      { kind: 'vars', id: 'counts', label: msg('Counts'), hint: msg('The columns that say how many.'), min: 1, max: null, ...NUMBERS },
      { kind: 'vars', id: 'of', label: msg('Out of how many'), hint: msg('Optional. The column with everybody in it, such as visitors. The rest are then those who did not.'), min: 0, max: 1, ...NUMBERS },
      { kind: 'text', id: 'what', label: msg('Name for what the columns say'), placeholder: msg('Optional'), name: true },
      { kind: 'text', id: 'name', label: msg('Name of the new file'), placeholder: msg('Optional') },
    ],
    body: (v) => ({ counts: many(v, 'counts'), ...(one(v, 'of') ? { of: one(v, 'of') } : {}), ...(text(v, 'what') ? { what: text(v, 'what') } : {}), ...(text(v, 'name') ? { name: text(v, 'name') } : {}) }),
    verb: msg('Make the file'),
  },
  {
    op: 'clean_cases',
    title: msg('Delete copies of cases'),
    group: 'Cases',
    about: msg('Deletes each case that is an exact copy of an earlier one.'),
    fields: [],
    body: () => ({ what: 'duplicates' }),
    verb: msg('Delete copies'),
    danger: true,
  },
  {
    op: 'clean_cases',
    title: msg('Delete empty cases'),
    group: 'Cases',
    about: msg('Deletes cases that hold nothing at all.'),
    fields: [],
    body: () => ({ what: 'empty' }),
    verb: msg('Delete empty cases'),
    danger: true,
  },
  {
    op: 'add_case',
    title: msg('Add a case'),
    group: 'Cases',
    about: msg('Adds an empty case at the end, to fill in on the grid.'),
    fields: [],
    body: () => ({}),
    verb: msg('Add'),
  },
  {
    op: 'weight',
    title: msg('Weight cases'),
    group: 'Weights and filters',
    about: msg('Weights every analysis by a variable, and says how the sample was drawn. To make a weight from population figures, run Weights to match a population under Analyse.'),
    start: { kind: 'survey' },
    now: (f): Values => (f.weight ? { var: [f.weight], kind: f.design?.kind ?? 'survey', strata: f.design?.strata ? [f.design.strata] : [], cluster: f.design?.cluster ? [f.design.cluster] : [] } : {}),
    fields: [
      { kind: 'vars', id: 'var', label: msg('Weight'), min: 1, max: 1, ...NUMBERS },
      {
        kind: 'choice',
        id: 'kind',
        label: msg('Kind of weight'),
        options: [
          { value: 'survey', label: msg('Survey weight'), hint: msg('Makes the sample match the population. Standard errors allow for it.') },
          { value: 'frequency', label: msg('Frequency weight'), hint: msg('Each case stands for that many identical cases.') },
        ],
      },
      { kind: 'vars', id: 'strata', label: msg('Strata'), hint: msg('Optional: the groups sampled separately.'), min: 0, max: 1, when: (v) => one(v, 'kind') === 'survey' },
      { kind: 'vars', id: 'cluster', label: msg('Clusters'), hint: msg('Optional: the units sampled first, such as schools or areas.'), min: 0, max: 1, when: (v) => one(v, 'kind') === 'survey' },
    ],
    body: (v) => ({ var: one(v, 'var'), kind: one(v, 'kind'), ...(one(v, 'kind') === 'survey' ? { strata: one(v, 'strata') || null, cluster: one(v, 'cluster') || null } : {}) }),
    verb: msg('Weight##verb'),
  },
  {
    op: 'split',
    title: msg('Split the output'),
    group: 'Weights and filters',
    about: msg('Runs each analysis once for every group, such as once per region. Up to three variables of up to 50 values each.'),
    now: (f) => ({ vars: f.split }),
    fields: [{ kind: 'vars', id: 'vars', label: msg('Split by'), min: 1, max: 3, ...CATEGORIES }],
    body: (v) => ({ vars: many(v, 'vars') }),
    verb: msg('Split##verb'),
  },
  {
    op: 'base',
    title: msg('Base for percentages'),
    group: 'Weights and filters',
    about: msg('Says what percentages in Frequencies, Crosstabs and Tables are out of.'),
    start: { base: 'valid' },
    now: (f): Values => (f.base ? { base: f.base } : {}),
    fields: [
      {
        kind: 'choice',
        id: 'base',
        label: msg('Percentages are of'),
        options: [
          { value: 'valid', label: msg('The cases with an answer'), hint: msg('Values marked as missing are left out.') },
          { value: 'asked', label: msg('Everyone asked'), hint: msg('Values marked as missing count as answers, such as “Don’t know”.') },
        ],
      },
    ],
    body: (v) => ({ base: one(v, 'base') }),
    verb: msg('Set'),
  },
  {
    op: 'missing_codes',
    title: msg('Mark values as missing'),
    group: 'Values',
    about: msg('Marks codes such as 8 for “Don’t know” or −9 for “Not asked” as missing in several variables at once. The data stays as it is.'),
    fields: [
      { kind: 'vars', id: 'vars', label: msg('Variables'), min: 1, max: null },
      { kind: 'ticks', id: 'codes', label: msg('Those that stand for no answer'), of: 'vars', marked: true },
    ],
    body: (v) => ({ items: many(v, 'vars').map((name) => ({ name, codes: ticksOf(v, 'codes').map(String) })) }),
    verb: msg('Mark as missing'),
  },
  {
    op: 'as_numbers',
    title: msg('Read text as numbers'),
    group: 'Values',
    about: msg('Reads text such as “1,250”, “£40” or “35%” as numbers. Anything that is not a number becomes missing.'),
    fields: [{ kind: 'vars', id: 'vars', label: msg('Text variables'), min: 1, max: null, types: ['text'] }],
    body: (v) => ({ vars: many(v, 'vars') }),
    verb: msg('Read as numbers'),
  },
  {
    op: 'tidy_text',
    title: msg('Tidy spellings'),
    group: 'Values',
    about: msg('Gives each answer one spelling, where answers differ only in how they were typed, such as “london” and “London ”, “part-time” and “Part time”, “M” and “Male”, or “Tues” and “Tuesday”.'),
    start: { slips: 'no' },
    fields: [
      { kind: 'vars', id: 'vars', label: msg('Text variables'), min: 1, max: null, types: ['text'] },
      {
        kind: 'choice',
        id: 'slips',
        label: msg('Slips of the keyboard'),
        options: [
          { value: 'no', label: msg('Leave them') },
          { value: 'yes', label: msg('Correct them too'), hint: msg('An answer that one or two people gave, one letter away from one that many did, such as “Leds” beside “Leeds”.') },
        ],
      },
    ],
    body: (v) => ({ vars: many(v, 'vars'), ...(one(v, 'slips') === 'yes' ? { slips: true } : {}) }),
    verb: msg('Tidy'),
  },
  {
    op: 'swap_dates',
    title: msg('Swap day and month'),
    group: 'Dates and times',
    about: msg('Turns dates round that were read the wrong way, such as 4 March for 3 April. Only for dates that could be either.'),
    fields: [{ kind: 'vars', id: 'vars', label: msg('Dates'), min: 1, max: null, types: ['date'] }],
    body: (v) => ({ vars: many(v, 'vars') }),
    verb: msg('Swap'),
  },
  {
    op: 'one_date',
    title: msg('Date from its parts'),
    group: 'Dates and times',
    about: msg('Makes one date of a year, a month and a day that are in variables of their own. Without a day, it is the first of the month.'),
    fields: [
      { kind: 'vars', id: 'year', label: msg('Year'), min: 1, max: 1, types: ['number'] },
      { kind: 'vars', id: 'month', label: msg('Month'), hint: msg('A number from 1 to 12, or a name.'), min: 1, max: 1, types: ['number', 'text'] },
      { kind: 'vars', id: 'day', label: msg('Day'), hint: msg('Optional.'), min: 0, max: 1, types: ['number'] },
      { kind: 'text', id: 'into', label: msg('New variable'), placeholder: msg('Optional'), name: true },
    ],
    body: (v) => ({ year: one(v, 'year'), month: one(v, 'month'), ...(one(v, 'day') ? { day: one(v, 'day') } : {}), ...(text(v, 'into') ? { into: text(v, 'into') } : {}) }),
    verb: msg('Make the date'),
  },
  {
    op: 'one_date',
    title: msg('Date and time together'),
    group: 'Dates and times',
    about: msg('Puts a date and the time of day beside it together, as the moment of each case.'),
    fields: [
      { kind: 'vars', id: 'date', label: msg('Date'), min: 1, max: 1, types: ['date'] },
      { kind: 'vars', id: 'time', label: msg('Time of day'), hint: msg('Such as 09:30 or 5.30 pm, or hours from 0 to 24.'), min: 1, max: 1, types: ['text', 'number'] },
      { kind: 'text', id: 'into', label: msg('New variable'), placeholder: msg('Optional'), name: true },
    ],
    body: (v) => ({ date: one(v, 'date'), time: one(v, 'time'), ...(text(v, 'into') ? { into: text(v, 'into') } : {}) }),
    verb: msg('Put them together'),
  },
  {
    op: 'study_effects',
    title: msg('Study effects'),
    group: 'Variables',
    about: msg('For a file with a row for each study: works out the effect in each, and its standard error, from what the studies report. Meta-analysis then puts them together.'),
    start: { gives: 'means', of_means: 'smd', of_events: 'rr', of_interval: 'ratio' },
    fields: [
      {
        kind: 'choice',
        id: 'gives',
        label: msg('What the studies give'),
        options: [
          { value: 'means', label: msg('Cases, mean and standard deviation of two groups') },
          { value: 'events', label: msg('How many it happened to in two groups') },
          { value: 'correlation', label: msg('A correlation and its cases') },
          { value: 'interval', label: msg('An effect and its confidence interval') },
          { value: 'variance', label: msg('An effect and its variance') },
        ],
      },
      ...studyParts,
      {
        kind: 'choice',
        id: 'of_means',
        label: msg('Tell the effect as'),
        when: (v) => one(v, 'gives') === 'means',
        options: [
          { value: 'smd', label: msg('Standardised mean difference'), hint: msg("Hedges' g. For studies that measured the same thing in different ways.") },
          { value: 'md', label: msg('Mean difference'), hint: msg('In the units of the measure, which must be the same in every study.') },
        ],
      },
      {
        kind: 'choice',
        id: 'of_events',
        label: msg('Tell the effect as'),
        when: (v) => one(v, 'gives') === 'events',
        options: [
          { value: 'rr', label: msg('Risk ratio'), hint: msg('How many times as likely it was in the first group.') },
          { value: 'or', label: msg('Odds ratio'), hint: msg('For case-control studies, where a risk cannot be known.') },
          { value: 'rd', label: msg('Risk difference') },
        ],
      },
      {
        kind: 'choice',
        id: 'of_interval',
        label: msg('The effect is'),
        when: (v) => one(v, 'gives') === 'interval',
        options: [
          { value: 'ratio', label: msg('A ratio'), hint: msg('An odds, risk or hazard ratio, where 1 is no difference.') },
          { value: 'difference', label: msg('A difference'), hint: msg('Where 0 is no difference.') },
        ],
      },
      { kind: 'text', id: 'into', label: msg('New variable'), placeholder: 'Effect', name: true },
    ],
    body: (v) => {
      const gives = one(v, 'gives');
      const measure = one(v, `of_${gives}`);
      return { gives, ...(measure ? { measure } : {}), ...Object.fromEntries((STUDY_PARTS[gives] ?? []).map((id) => [id, one(v, id)])), ...(text(v, 'into') ? { into: text(v, 'into') } : {}) };
    },
    verb: msg('Work them out'),
  },
  {
    op: 'clock_hours',
    title: msg('Times of day as numbers'),
    group: 'Dates and times',
    about: msg('Makes a number of hours after midnight from each time of day, so that 09:30 is 9.5 and times can be averaged. Times that run through the night go on past 24.'),
    fields: [{ kind: 'vars', id: 'vars', label: msg('Times of day'), hint: msg('Such as 09:30 or 5.30 pm.'), min: 1, max: null, types: ['text'] }],
    body: (v) => ({ vars: many(v, 'vars') }),
    verb: msg('Make numbers'),
  },
  {
    op: 'first_part',
    title: msg('Groups from how a code begins'),
    group: 'Variables',
    about: msg('Makes groups from the start of each code: the area of a postcode, the provider of an email address, or the letters HR in HR0123.'),
    fields: [{ kind: 'vars', id: 'vars', label: msg('Text variables'), min: 1, max: null, types: ['text'] }],
    body: (v) => ({ vars: many(v, 'vars') }),
    verb: msg('Make groups'),
  },
  {
    op: 'split_pair',
    title: msg('Two readings in one answer'),
    group: 'Values',
    about: msg('Gives each number a variable of its own, where an answer holds two, such as a blood pressure of 120/80 or a score of 2-1. Two dates, such as Jan 24 - Feb 24, are given one each too.'),
    fields: [{ kind: 'vars', id: 'vars', label: msg('Text variables'), min: 1, max: null, types: ['text'] }],
    body: (v) => ({ vars: many(v, 'vars') }),
    verb: msg('Split'),
  },
  {
    op: 'delete_variables',
    title: msg('Delete variables'),
    group: 'Variables',
    about: msg('Takes variables out of the file.'),
    fields: [{ kind: 'vars', id: 'vars', label: msg('Variables'), min: 1, max: null }],
    body: (v) => ({ vars: many(v, 'vars') }),
    verb: msg('Delete'),
    danger: true,
  },
];

/** What a field still needs before the change can be made, or null. */
export function needs(field: Field, v: Values, file?: DataFile): string | null {
  if (field.kind === 'vars') return many(v, field.id).length < field.min ? (field.max === 1 ? t('Choose a variable for {field}.', { field: tr(field.label) }) : t('Choose at least one variable for {field}.', { field: tr(field.label) })) : null;
  if (field.kind === 'text' && field.required && !text(v, field.id)) return t('Fill in {field}.', { field: tr(field.label) });
  if (field.kind === 'cases') return one(v, 'by') === 'formula' ? (text(v, 'expr') ? null : t('Fill in {field}.', { field: tr(field.label) })) : lacking(boxesOf(text(v, field.id)), file);
  if (field.kind === 'ticks') return !many(v, field.of).length || ticksOf(v, field.id).length ? null : t('Choose at least one for {field}.', { field: tr(field.label) });
  if (field.kind === 'merge') return !many(v, field.of).length || settled(mergingOf(text(v, field.id))).length ? null : t('Tick the answers that belong together, and say what to call them.');
  if (field.kind === 'working') return lackingOfWorking(workingOf(text(v, field.id)));
  if (field.kind === 'groups') {
    const groups = groupsOf(text(v, field.id));
    for (const [i, g] of groups.entries()) {
      const why = lacking(g.boxes, file);
      if (why) return groups.length > 1 ? t('Group {n}: {why}', { n: i + 1, why }) : why;
    }
    return null;
  }
  if (field.kind === 'rules' && !rulesOf(v).some((r) => r.from.trim() && r.to.trim())) return t('Add at least one rule: an old value and its new value.');
  if (field.kind === 'measures' && !measuresOf(v, field.id).some((m) => m.var && m.fn)) return t('Choose at least one variable to summarise.');
  const unsaid = field.kind === 'measures' ? measuresOf(v, field.id).find((m) => m.var && m.fn === 'share' && !m.is?.trim()) : undefined;
  if (unsaid) return t('Say which answer to {name} to give the percentage of.', { name: unsaid.var });
  return null;
}

/** What has a place in the menu but no entry in changes.ts. */
/** The file to add from when that dialog next opens for a file, by the file's id. */
export const nextToAdd = new Map<string, string>();

export const OWN = { sort: msg('Sort open-text answers'), add: msg('Add cases or variables from another file'), syntax: msg('Use SPSS syntax') } as const;

/** Select cases, with a condition on this variable ready to fill in when it is asked for from the variable's heading. */
export function filterBy(name?: string): Change {
  const select = CHANGES.find((c) => c.op === 'select')!;
  if (!name) return select;
  return {
    ...select,
    now: (f) => {
      const kept = select.now!(f);
      if (kept.by === 'formula') return kept;
      const boxes = f.filter?.picked ?? [];
      return boxes.some((b) => b.var === name) ? kept : { ...kept, conditions: JSON.stringify([...boxes, { var: name }]) };
    },
  };
}
