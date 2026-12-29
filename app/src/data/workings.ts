// SPDX-License-Identifier: AGPL-3.0-or-later
//
// One variable worked out from others a step at a time, as on a calculator:
// income, less costs, as a percentage of income. The steps, the formula they
// come to and what to call the answer.

import type { DataFile, Variable } from '../engine/types.ts';
import { msg, t } from '../i18n/index.ts';
import { typedNumber } from './conditions.ts';

export type StepOp = 'plus' | 'less' | 'times' | 'over' | 'percent' | 'change';
/** what: a variable's name, or empty for the number typed. */
export interface WorkingStep {
  op: StepOp;
  what: string;
  number?: string;
}
export interface Working {
  first: string;
  steps: WorkingStep[];
}

/** Where a number is typed in place of a variable. */
export const A_NUMBER = '#';

export const STEP_OPS: { value: StepOp; label: string }[] = [
  { value: 'plus', label: msg('plus') },
  { value: 'less', label: msg('less') },
  { value: 'times', label: msg('times') },
  { value: 'over', label: msg('divided by') },
  { value: 'percent', label: msg('as a percentage of') },
  { value: 'change', label: msg('as a percentage change from') },
];

export function workingOf(kept: string): Working {
  try {
    const held = JSON.parse(kept) as Working;
    if (held.steps?.length) return held;
  } catch {
    /* nothing chosen yet */
  }
  return { first: '', steps: [{ op: 'plus', what: '' }] };
}

const inFormula = (s: WorkingStep): string | null => {
  if (s.what !== A_NUMBER) return s.what || null;
  const n = typedNumber(s.number ?? '');
  return n === null ? null : n.startsWith('-') ? `(${n})` : n;
};

/** The formula, or empty while something is still to be chosen. */
export function formulaOfWorking(w: Working): string {
  if (!w.first) return '';
  let so = w.first;
  for (const s of w.steps) {
    const by = inFormula(s);
    if (by === null) return '';
    const whole = /^\w+$/.test(so) ? so : `(${so})`;
    if (s.op === 'plus') so = `${so} + ${by}`;
    else if (s.op === 'less') so = `${so} - ${by}`;
    else if (s.op === 'times') so = `${whole} * ${by}`;
    else if (s.op === 'over') so = `${whole} / ${by}`;
    else if (s.op === 'percent') so = `100 * ${whole} / ${by}`;
    else so = `100 * (${so} - ${by}) / ${by}`;
  }
  return so;
}

export function lackingOfWorking(w: Working): string | null {
  if (!w.first) return t('Choose the variable to start from.');
  for (const s of w.steps) {
    if (!s.what) return t('Choose what goes with it.');
    if (inFormula(s) === null) return t('Type the number in figures.');
  }
  return null;
}

const UNIT = /\s*\(([^()]{1,12})\)\s*$/;

/** What to call the answer: Income less Costs (£). */
export function nameOfWorking(w: Working, file: DataFile): string {
  const of = (name: string) => {
    const v = file.variables.find((x) => x.name === name);
    return v ? v.label || v.name : '';
  };
  if (!formulaOfWorking(w)) return '';
  const labels = [w.first, ...w.steps.filter((s) => s.what !== A_NUMBER).map((s) => s.what)].map(of);
  const units = new Set(labels.map((l) => UNIT.exec(l)?.[1] ?? ''));
  const [unit = ''] = units;
  const same = units.size === 1 && unit !== '';
  const bare = (l: string) => (same ? l.replace(UNIT, '') : l);
  let so = bare(labels[0] ?? '');
  w.steps.forEach((s, i) => {
    const by = s.what === A_NUMBER ? (s.number ?? '').trim() : bare(of(s.what));
    if (s.op === 'plus') so = t('{a} plus {b}', { a: so, b: by });
    else if (s.op === 'less') so = t('{a} less {b}', { a: so, b: by });
    else if (s.op === 'times') so = t('{a} times {b}', { a: so, b: by });
    else if (s.op === 'over') so = t('{a} divided by {b}', { a: so, b: by });
    else if (s.op === 'percent') so = i ? t('{a}, as a percentage of {b}', { a: so, b: by }) : t('{a} as a percentage of {b}', { a: so, b: by });
    else so = t('{a}, percentage change from {b}', { a: so, b: by });
  });
  const kept = same && w.steps.every((s) => s.op === 'plus' || s.op === 'less' || ((s.op === 'times' || s.op === 'over') && s.what === A_NUMBER));
  return kept ? `${so} (${unit})` : so;
}

const slug = (words: string) => words.normalize('NFKD').replace(/\p{M}/gu, '').replace(/[^A-Za-z0-9]+/g, '_').replace(/^_+|_+$/g, '').slice(0, 40).replace(/_+$/, '');

/** What somebody types for a name, as one a formula can use: Age band is Age_band. One that will do already stays as it is. */
export function asName(typed: string): string {
  const said = typed.trim();
  if (!said || /^[A-Za-z_][A-Za-z0-9_]{0,63}$/.test(said)) return said;
  const bare = slug(said);
  return /^[A-Za-z]/.test(bare) ? bare : bare ? `v_${bare}` : said;
}

/** A name a formula can use that no variable has: Income less Costs (£) is income_less_costs. */
export function freeName(words: string, variables: Pick<Variable, 'name'>[], ending = ''): string {
  const bare = slug(words).toLowerCase();
  const name = `${/^[a-z]/.test(bare) ? bare : `worked_out${bare ? `_${bare}` : ''}`}${ending}`;
  const taken = new Set(variables.map((v) => v.name.toLowerCase()));
  for (let k = 1; ; k++) {
    const tried = k === 1 ? name : `${name}_${k}`;
    if (!taken.has(tried)) return tried;
  }
}

/** The same for several at once, no two of them alike. */
export function freeNames(from: string[], variables: Pick<Variable, 'name'>[], ending: string): string[] {
  const names: { name: string }[] = [];
  for (const words of from) names.push({ name: freeName(words, [...variables, ...names], ending) });
  return names.map((n) => n.name);
}
