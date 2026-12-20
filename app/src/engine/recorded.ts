// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Tally without the engine: it answers from answers recorded from the engine
// (fixtures/recorded-engine.json, see fixtures/README.md). It is a TypeScript
// port of Stats Studio's own stand-in for its engine, and behaves the same: one sample file, six analyses that replay their
// recorded result, the data check, three goals' suggestions, and weight,
// split and filter. It adds one thing the stand-in has not got: a CSV the
// person opens is read here, so the Data workspace can show it. Analyses of
// such a file need the real engine.

import { EngineError } from './client.ts';
import type { Engine } from './client.ts';
import { parseCsv } from './csv.ts';
import type { Catalogue, Cell, Check, DataFile, FileSummary, Result, RowWindow, Suggestion } from './types.ts';

export interface Recording {
  catalogue: Catalogue;
  files: { files: FileSummary[]; retention_days: number };
  file: DataFile;
  rows: RowWindow;
  check: Check;
  results: Result[];
  power: Result;
  suggest: Record<string, { suggestions: Suggestion[] }>;
}

const copy = <T>(value: T): T => structuredClone(value);
const now = () => new Date().toISOString().replace(/\.\d+Z$/, 'Z');

export function recordedEngine(recording: Recording, options: { keepResults?: boolean } = {}): Engine {
  const sample = copy(recording.file);
  const opened = new Map<string, { file: DataFile; rows: Cell[][] }>();
  const results = new Map<string, Result[]>([[sample.id, options.keepResults === false ? [] : copy(recording.results)]]);
  let made = 0x100;

  const cannot = (what: string) =>
    new EngineError(`Tally is replaying recorded answers and cannot ${what}. That needs the engine, which the desktop app starts for you.`, 400);
  const removed = new Set<string>();
  const find = (id: string) => {
    if (id === sample.id && !removed.has(id)) return sample;
    const own = opened.get(id);
    if (own) return own.file;
    throw new EngineError('That file is not here. It may have been closed.', 404);
  };
  const stamp = (result: Result): Result => ({ ...copy(result), id: (++made).toString(16).padStart(12, '0'), at: now() });
  const summary = (file: DataFile): FileSummary => ({
    ...copy(recording.files.files[0]!),
    id: file.id,
    name: file.name,
    rows: file.rows,
    variables: file.variables.length,
    source: file.source,
    weight: file.weight,
  });

  return {
    kind: 'recorded',
    catalogue: async () => copy(recording.catalogue),
    files: async () => [...(removed.has(sample.id) ? [] : [summary(sample)]), ...[...opened.values()].map((o) => summary(o.file))],
    renameFile: async (id, name) => {
      const file = find(id);
      if (!name.trim()) throw new EngineError('Type a name for the file.', 400);
      file.name = name.trim();
      return copy(file);
    },
    duplicateFile: async (id) => {
      const own = opened.get(id);
      if (!own) throw cannot('copy the sample file');
      const twin = { file: { ...copy(own.file), id: (++made).toString(16).padStart(12, '0'), name: `${own.file.name} (copy)` }, rows: copy(own.rows) };
      opened.set(twin.file.id, twin);
      return summary(twin.file);
    },
    deleteFile: async (id) => {
      find(id);
      if (id === sample.id) removed.add(id);
      opened.delete(id);
      results.delete(id);
    },
    file: async (id) => copy(find(id)),
    rows: async (id, { offset, limit, first = 0, count = 200 }): Promise<RowWindow> => {
      const file = find(id);
      const own = opened.get(id);
      const all = own ? own.file.variables.map((v) => v.name) : recording.rows.cols;
      const cols = all.slice(first, first + Math.min(200, Math.max(1, count)));
      const at = cols.map((name) => all.indexOf(name));
      const source = own ? own.rows : recording.rows.rows;
      const rows: Cell[][] = [];
      const start = Math.max(0, offset);
      // The recording holds the first hundred cases of the sample; later windows repeat them.
      for (let i = start; i < Math.min(file.rows, start + Math.min(500, Math.max(1, limit))); i++) {
        const row = source[own ? i : i % source.length]!;
        rows.push(at.map((k) => row[k] ?? null));
      }
      return { offset: start, total: file.rows, cols, rows };
    },
    check: async (id): Promise<Check> => {
      const file = find(id);
      if (file !== sample) throw cannot('check a file you opened');
      const findings = recording.check.findings.filter((f) => !(f.id === 'weight_not_set' && sample.weight));
      const counts = { fix: 0, look: 0, note: 0 };
      for (const f of findings) counts[f.level] += 1;
      return { ...copy(recording.check), counts, findings: copy(findings) };
    },
    results: async (id) => {
      find(id);
      return copy(results.get(id) ?? []);
    },
    run: async (id, request) => {
      const file = find(id);
      if (request.procedure === 'power') return { result: stamp(recording.power) };
      if (file !== sample) throw cannot('run analyses on a file you opened');
      const recorded = recording.results.find((r) => r.procedure === request.procedure);
      if (!recorded) throw cannot(`run that analysis. It has recordings of ${recording.results.map((r) => r.title).join(', ')}`);
      const result = stamp(recorded);
      if (request.keep !== false) results.set(id, [...(results.get(id) ?? []), result]);
      return { result: copy(result) };
    },
    suggest: async (id, goalId, slots) => {
      find(id);
      const goal = recording.catalogue.goals.find((g) => g.id === goalId);
      const ready = goal?.roles.every((r) => (slots[r.id] ?? []).length >= r.min);
      return ready ? copy(recording.suggest[goalId]?.suggestions ?? []) : [];
    },
    transform: async (id, body) => {
      const file = find(id);
      const op = body['op'];
      if (op === 'weight') {
        file.weight = typeof body['var'] === 'string' && body['var'] ? body['var'] : null;
        return { file: copy(file), say: file.weight ? `Cases are weighted by ${file.weight}.` : 'Cases are not weighted.' };
      }
      if (op === 'split') {
        file.split = Array.isArray(body['vars']) ? (body['vars'] as string[]) : [];
        return { file: copy(file), say: file.split.length ? `Output is split by ${file.split.join(', ')}.` : 'The file is no longer split.' };
      }
      if (op === 'select') {
        const expr = typeof body['expr'] === 'string' ? body['expr'] : '';
        file.filter = body['mode'] === 'all' || !expr ? null : { expr };
        return { file: copy(file), say: file.filter ? 'The condition is set (recorded answers do not count the cases).' : 'All cases are in use.' };
      }
      throw cannot('change the data');
    },
    deleteResult: async (id, resultId) => {
      const list = results.get(id) ?? [];
      const left = list.filter((r) => r.id !== resultId);
      if (left.length === list.length) throw new EngineError('That result has already gone.', 404);
      results.set(id, left);
    },
    openPath: async () => {
      throw cannot('open a file by its path');
    },
    upload: async (file) => {
      if (!/\.(csv|tsv|txt)$/i.test(file.name)) throw cannot(`read ${file.name.split('.').pop()?.toUpperCase() ?? 'that'} files; it reads CSV only`);
      const id = `Opened${(++made).toString(16).padStart(16, '0')}`;
      const parsed = parseCsv(await file.text(), file.name, id);
      opened.set(id, parsed);
      return copy(parsed.file);
    },
  };
}
