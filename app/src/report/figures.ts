// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Figures quoted in a note (#94). A figure names its place in a result's
// table, not its value, so the note shows whatever that place holds now:
// when the Report is run again on new data, the words follow the numbers.

import type { OutputItem, Result, TableBlock } from '../engine/types.ts';
import { isResult } from '../engine/types.ts';
import { columnName, formatValue } from './format.ts';
import { figurePlace } from './richText.ts';
import { t } from '../i18n/index.ts';

export interface Figure {
  /** The figure as the table shows it. */
  text: string;
  /** Where it comes from, in words: the result, the table, the row and the column. */
  about: string;
}

/** The words that name a table's row: the cells that hold words, in order, else its first cell. */
export function rowLabel(block: TableBlock, row: number): string {
  const r = block.rows[row];
  if (!r) return '';
  const words = block.columns.filter((c) => c.format === 'text' || typeof r[c.key] === 'string').map((c) => formatValue(r[c.key], 'text')).filter(Boolean);
  const first = block.columns[0];
  return words.join(', ') || (first ? formatValue(r[first.key], first.format) : '') || t('Row {n}', { n: row + 1 });
}

/** The columns that hold figures: any with a number in it. */
export function figureColumns(block: TableBlock): TableBlock['columns'] {
  return block.columns.filter((c) => c.format !== 'text' && block.rows.some((r) => typeof r[c.key] === 'number'));
}

/** The figure at a place in the results, or null when the place is gone. */
export function figureAt(results: readonly OutputItem[], ref: string): Figure | null {
  const place = figurePlace(ref);
  if (!place) return null;
  const result = results.find((r) => r.id === place.result);
  if (!result || !isResult(result)) return null;
  const block = result.blocks[place.block];
  if (block?.type !== 'table') return null;
  const column = block.columns.find((c) => c.key === place.column);
  const row = block.rows[place.row];
  if (!column || !row) return null;
  const own = row['_format'];
  const text = formatValue(row[column.key], column.format !== 'text' && typeof own === 'string' ? (own as typeof column.format) : column.format);
  if (!text) return null;
  return { text, about: `${result.title}: ${block.title}, ${rowLabel(block, place.row)}, ${columnName(block, block.columns.indexOf(column))}` };
}

/** The tables of a result a figure can be quoted from, with their place in it. */
export function tablesOf(result: Result): { block: number; table: TableBlock }[] {
  return result.blocks.flatMap((b, i) => (b.type === 'table' && b.rows.length > 0 ? [{ block: i, table: b }] : []));
}
