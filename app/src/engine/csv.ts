// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Reads a CSV the person opens while Tally replays recorded answers, so the
// Data workspace can show any file without the engine. The engine reads files
// itself and is the authority on types and measures; this only guesses them,
// the way a first look would.

import Papa from 'papaparse';

import type { Cell, DataFile, Measure, Variable, VariableType } from './types.ts';

const ISO_DATE = /^\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?)?$/;

function guessType(values: Cell[]): VariableType {
  const present = values.filter((v) => v !== null);
  if (present.length === 0) return 'text';
  if (present.every((v) => typeof v === 'number')) return 'number';
  if (present.every((v) => typeof v === 'string' && ISO_DATE.test(v))) return 'date';
  return 'text';
}

function guessMeasure(type: VariableType, distinct: number, values: Cell[]): Measure {
  if (type !== 'number') return type === 'date' ? 'scale' : 'nominal';
  const whole = values.every((v) => v === null || Number.isInteger(v));
  if (whole && distinct <= 2) return 'nominal';
  if (whole && distinct <= 7) return 'ordinal';
  return 'scale';
}

function decimalsOf(values: Cell[]): number {
  let most = 0;
  for (const v of values) {
    if (typeof v !== 'number' || Number.isInteger(v)) continue;
    const text = String(v);
    const at = text.indexOf('.');
    if (at !== -1) most = Math.max(most, Math.min(6, text.length - at - 1));
  }
  return most;
}

export interface ParsedFile {
  file: DataFile;
  rows: Cell[][];
}

export function parseCsv(text: string, fileName: string, id: string): ParsedFile {
  const parsed = Papa.parse<string[]>(text.replace(/^\uFEFF/, ''), { skipEmptyLines: 'greedy' });
  const [header = [], ...body] = parsed.data;
  if (header.length === 0) throw new Error('That file has no header row, so Tally cannot name its columns.');
  const names = header.map((name, i) => name.trim() || `column_${i + 1}`);
  const raw = body.map((row) => names.map((_, i) => {
    const value = (row[i] ?? '').trim();
    if (value === '') return null;
    const n = Number(value);
    return Number.isFinite(n) && /^[+-]?(\d+\.?\d*|\.\d+)(e[+-]?\d+)?$/i.test(value) ? n : value;
  }));
  const variables: Variable[] = names.map((name, col) => {
    const values = raw.map((row) => row[col] ?? null);
    const type = guessType(values);
    // A column that is not all numbers is kept as text throughout.
    if (type !== 'number') for (const row of raw) if (typeof row[col] === 'number') row[col] = String(row[col]);
    const present = values.filter((v): v is string | number => v !== null);
    const distinct = new Set(present).size;
    const numbers = present.filter((v): v is number => typeof v === 'number');
    const stats: Variable['stats'] = { valid: present.length, distinct };
    if (type === 'number' && numbers.length) {
      stats.min = Math.min(...numbers);
      stats.max = Math.max(...numbers);
    }
    return { name, label: '', type, measure: guessMeasure(type, distinct, values), values: {}, missing: [], missing_range: null, decimals: decimalsOf(values), stats };
  });
  const now = new Date().toISOString().replace(/\.\d+Z$/, 'Z');
  return {
    rows: raw,
    file: {
      id,
      name: fileName.replace(/\.[^.]+$/, ''),
      source: { kind: 'upload', file_name: fileName, format: 'CSV' },
      variables,
      weight: null,
      filter: null,
      split: [],
      rows: raw.length,
      changed_at: now,
    },
  };
}
