// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Reads a column of population figures copied from a spreadsheet or a web
// page. What cannot be placed for certain is refused with a reason: a figure
// one box out gives weights that look right and are not.

import { t } from '../i18n/index.ts';

/** One line of the paste: its figure, null where it has none, and the words beside it. */
interface Line {
  label: string;
  figure: number | null;
  /** The number could begin in more than one place: "16 to 24 650" ends in 650 or in 24 650. The line as it was pasted. */
  unsure?: string;
}

// Commas, spaces, points or apostrophes may group thousands, but only before three digits.
const NUMBER = String.raw`-?(?:\d{1,3}(?:([,.\s'’])\d{3})(?:\1\d{3})*(?:[.,]\d+)?|\d+(?:[.,]\d+)?)`;
const WHOLE = new RegExp(String.raw`^\s*${NUMBER}\s*%?\s*$`);
const AT_END = new RegExp(String.raw`(?:^|\s)(${NUMBER})\s*%?\s*$`);
const GROUPED_BY_SPACE = /\s/;
const LAST_WORD = /^(.*\S)\s+(\S+(?:\s*%)?)$/;
const DECIMAL_COMMA = /^-?(?:0,\d+|\d+,(?:\d{1,2}|\d{4,})|\d{4,},\d+|\d{1,3}(?:[.\s'’]\d{3})+,\d+)$/;

/** decimal: whether the column writes its decimals with a comma. */
function read(text: string, decimal: boolean): number {
  const s = text.replace(/[%\s'’]/g, '');
  if (decimal) return Number(s.replaceAll('.', '').replace(',', '.'));
  // Two points or more can only be grouping thousands.
  return Number((s.split('.').length > 2 ? s.replaceAll('.', '') : s).replaceAll(',', ''));
}

/** isCategory: whether these words are the name of one, which settles where the number after them begins. */
function lines(text: string, isCategory: (label: string) => boolean): Line[] {
  const rows = text.replace(/[\r\n]+$/, '').split(/\r\n|\r|\n/);
  const found = rows.map((row): { label: string; figure: string | null; unsure?: string } => {
    const cells = row.split('\t').map((c) => c.trim());
    const at = cells.findLastIndex((c) => WHOLE.test(c));
    if (at >= 0) return { label: cells.slice(0, at).filter(Boolean).join(' '), figure: cells[at]! };
    const end = cells.length === 1 ? AT_END.exec(cells[0]!) : null;
    if (end) {
      const label = cells[0]!.slice(0, end.index).trim();
      if (!label || !GROUPED_BY_SPACE.test(end[1]!) || isCategory(label)) return { label, figure: end[1]! };
      const last = LAST_WORD.exec(cells[0]!)!;
      return { label: last[1]!, figure: last[2]!.replace(/\s*%$/, ''), ...(isCategory(last[1]!) ? {} : { unsure: cells[0]! }) };
    }
    return { label: cells.filter(Boolean).join(' '), figure: null };
  });
  const decimal = found.some((f) => f.figure !== null && DECIMAL_COMMA.test(f.figure.replace(/\s*%$/, '')));
  // A heading: a first line in words, or one that alone has words beside its number ("Census 2021").
  const [first, ...rest] = found;
  if (first && first.label && rest.some((f) => f.figure !== null) && (first.figure === null || rest.every((f) => !f.label))) found.shift();
  return found.map((f) => ({ label: f.label, figure: f.figure === null ? null : read(f.figure, decimal), ...(f.unsure ? { unsure: f.unsure } : {}) }));
}

const plain = (s: string) => s.normalize('NFKC').toLocaleLowerCase().replace(/[\s,–—-]+/g, ' ').trim();
const TOTAL = /^(all|total|sum|cyfanswm)\b/;

/** What to put in each box, by its place, or why the paste cannot be used.
 * labels: the categories. from: the box pasted into. */
export function pastedFigures(text: string, labels: string[], from: number): { at: Map<number, number | null> } | { problem: string } {
  const names = labels.map(plain);
  let read = lines(text, (label) => names.includes(plain(label)));
  if (!read.some((l) => l.figure !== null)) return { problem: t('There are no figures in what you pasted.') };
  const place = (l: Line) => (l.label ? names.indexOf(plain(l.label)) : -1);
  // A total under the column is not a category.
  if (read.length > 1 && TOTAL.test(plain(read.at(-1)!.label)) && place(read.at(-1)!) < 0) read = read.slice(0, -1);

  const unsure = read.find((l) => l.unsure);
  if (unsure) return { problem: t('It is not clear where the figure begins in “{line}”. Copy the figures alone, in the order shown here.', { line: unsure.unsure! }) };

  const places = read.map(place);
  if (places.some((p) => p >= 0)) {
    const named = read.filter((l) => l.label);
    const strange = named.filter((l) => place(l) < 0);
    if (strange.length === 0) {
      const known = places.filter((p) => p >= 0);
      const twice = known.find((p, i) => known.indexOf(p) !== i);
      if (twice !== undefined) return { problem: t('“{category}” is there more than once in what you pasted.', { category: labels[twice]! }) };
      return { at: new Map(read.flatMap((l, i) => (places[i]! >= 0 ? [[places[i]!, l.figure] as const] : []))) };
    }
    // Some are spelt another way. The order still tells, as long as the ones that match are where they should be.
    if (read.length !== labels.length || from !== 0 || !places.every((p, i) => p < 0 || p === i))
      return { problem: t('“{category}” is in what you pasted but is not one of these categories. Copy the figures alone, in the order shown here.', { category: strange[0]!.label }) };
  }
  if (read.length > labels.length - from)
    return { problem: t('You pasted {lines} figures and there are {boxes} boxes from this one down. Copy one figure for each category, in the order shown here.', { lines: read.length, boxes: labels.length - from }) };
  return { at: new Map(read.map((l, i) => [from + i, l.figure] as const)) };
}
