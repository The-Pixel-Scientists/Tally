// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Which cases to use, as boxes filled in, and the formula they come to. The
// engine reads a formula back into the same boxes (chosen.py, picked).

import type { DataFile, PickedCases, Variable } from '../engine/types.ts';
import { t } from '../i18n/index.ts';
import type { Sort } from '../ui/SortHeading.tsx';

const NUMBER = /^[-+]?(\d+\.?\d*|\.\d+)$/;
/** 1,000 or £1,000 as somebody types it, as the number it is. Null when it is none. */
export function typedNumber(text: string): string | null {
  const bare = text.trim().replace(/^([-+]?)[£$€]/, '$1').replace(/,(?=\d{3}(\D|$))/g, '');
  return NUMBER.test(bare) ? bare.replace(/^\+/, '') : null;
}

export function boxesOf(kept: string): PickedCases[] {
  try {
    const held = JSON.parse(kept || '[]') as PickedCases[];
    return held.length ? held : [{ var: '' }];
  } catch {
    return [{ var: '' }];
  }
}

const quoted = (text: string) => JSON.stringify(text);
const written = (value: string | number, v: Variable) => (v.type === 'number' ? String(value) : quoted(String(value)));

/** A group to be made: its name, and the conditions that put a case in it. */
export interface OwnGroup {
  name: string;
  boxes: PickedCases[];
}
export function groupsOf(kept: string): OwnGroup[] {
  try {
    const held = JSON.parse(kept || '[]') as OwnGroup[];
    return held.length ? held : [{ name: '', boxes: [{ var: '' }] }];
  } catch {
    return [{ name: '', boxes: [{ var: '' }] }];
  }
}

/** One box as a formula; null while it does not say enough. */
export function formulaOf(box: PickedCases, v: Variable | undefined): string | null {
  if (!v) return null;
  const gone = `missing(${v.name})`;
  const parts: string[] = [];
  if (box.answers) {
    const [first] = box.answers;
    if (first === undefined) return box.missing ? gone : null;
    parts.push(box.answers.length === 1 ? `${v.name} = ${written(first, v)}` : `any(${[v.name, ...box.answers.map((a) => written(a, v))].join(', ')})`);
  } else if (box.leave) {
    if (!box.leave.length) return box.missing ? null : `not ${gone}`;
    parts.push(`not any(${[v.name, ...box.leave.map((a) => written(a, v))].join(', ')})`);
  } else if (box.contains !== undefined) {
    if (!box.contains.trim()) return null;
    parts.push(`contains(${v.name}, ${quoted(box.contains.trim())})`);
  } else {
    const [from, to] = [box.from, box.to].map((end) => String(end ?? '').trim());
    if (!from && !to) return box.missing ? gone : null;
    if (v.type === 'date') {
      if (from) parts.push(`${v.name} >= ${quoted(from)}`);
      if (to) parts.push(`days_between(${quoted(to)}, ${v.name}) < 1`); // and any time on that day
    } else {
      const ends = [from, to].map((end) => (end ? typedNumber(end) : ''));
      if (ends.includes(null)) return null;
      if (ends[0]) parts.push(`${v.name} >= ${ends[0]}`);
      if (ends[1]) parts.push(`${v.name} <= ${ends[1]}`);
    }
  }
  if (!box.missing) return parts.join(' and ');
  return `(${parts.length > 1 ? `(${parts.join(' and ')})` : parts[0]} or ${gone})`;
}

/** All the boxes as one formula. Empty while any of them is unfinished. */
export function wholeFormula(boxes: PickedCases[], file: DataFile): string {
  const each = boxes.map((b) => formulaOf(b, file.variables.find((v) => v.name === b.var)));
  if (each.includes(null)) return '';
  const all = each.join(' and ');
  return each.length === 1 ? all.replace(/^\((.*)\)$/, '$1') : all;
}

/** What is still to be said, in words; null when nothing is. */
export function lacking(boxes: PickedCases[], file: DataFile | undefined): string | null {
  for (const box of boxes) {
    const v = file?.variables.find((x) => x.name === box.var);
    if (!v) return t('Choose the variable to go by.');
    if (formulaOf(box, v)) continue;
    const name = v.label || v.name;
    if (box.answers) return t('Tick at least one answer to {name}.', { name });
    if (box.leave) return t('Every case has an answer to {name} that is ticked. Take a tick off one to leave its cases out.', { name });
    if (box.contains !== undefined) return t('Type the letters to look for in {name}.', { name });
    if (box.from === undefined && box.to === undefined) return t('Say which cases to use, going by {name}.', { name });
    return box.from || box.to ? t('{name} goes from one number to another. Type them in figures.', { name }) : t('Say where {name} starts, where it ends, or both.', { name });
  }
  return null;
}

/** The order that has the cases in use before those the filter sets aside, where a sort has a variable's name. */
export const IN_USE = '\0';
/** Which variable an order goes by, by position. One past the last is the filter. */
export const orderOf = (sort: Sort | null, file: DataFile): number => (!sort ? -1 : sort.key === IN_USE ? (file.filter ? file.variables.length : -1) : file.variables.findIndex((v) => v.name === sort.key));
