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
import { isResult } from './types.ts';
import type { Catalogue, Cell, Check, DataFile, FileSummary, OutputItem, RemovedFile, Result, RowWindow, Skipped, Suggestion, Caution, SpecWarning } from './types.ts';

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
  const results = new Map<string, OutputItem[]>([[sample.id, options.keepResults === false ? [] : copy(recording.results)]]);
  let made = 0x100;
  // Typed corrections, kept over the recorded rows, and the state before the last change (the engine keeps one step too).
  const edits = new Map<string, Map<string, Cell>>();
  const takenOut = new Map<string, { at: number; item: OutputItem }>();
  let sampleCols = [...recording.rows.cols];
  const before = new Map<string, { file: DataFile; edits: Map<string, Cell>; cols: string[] }>();

  const cannot = (what: string) =>
    new EngineError(`Tally is replaying recorded answers and cannot ${what}. That needs the engine, which the desktop app starts for you.`, 400);
  const removed = new Set<string>();
  const kept = new Map<string, { summary: RemovedFile; back: () => void }>();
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

  const setCells = (id: string, file: DataFile, cells: unknown): DataFile => {
    const list = Array.isArray(cells) ? (cells as { row: number; var: string; value: unknown }[]) : [];
    if (list.length === 0) throw new EngineError('Nothing to change.', 400);
    const fixed = edits.get(id) ?? new Map<string, Cell>();
    for (const e of list) {
      const v = file.variables.find((x) => x.name === e.var);
      if (!v || !Number.isInteger(e.row) || e.row < 0 || e.row >= file.rows) throw new EngineError('That cell is not in this file.', 400);
      const raw = e.value == null ? '' : String(e.value).trim();
      let value: Cell = raw === '' ? null : raw;
      if (raw !== '' && v.type === 'number') {
        const n = Number(raw);
        if (!Number.isFinite(n)) throw new EngineError(`${v.name} holds numbers; “${raw}” is not one.`, 400);
        value = n;
      }
      fixed.set(`${e.row}:${v.name}`, value);
    }
    edits.set(id, fixed);
    file.changed_at = now();
    return copy(file);
  };

  const editVariable = (id: string, file: DataFile, o: Record<string, unknown>) => {
    const v = file.variables.find((x) => x.name === o['name']);
    if (!v) throw new EngineError('That variable is not in this file.', 400);
    if (typeof o['label'] === 'string') v.label = o['label'].trim();
    if (o['measure'] === 'nominal' || o['measure'] === 'ordinal' || o['measure'] === 'scale') {
      if (o['measure'] === 'scale' && v.type === 'text') throw new EngineError('Text cannot be a scale variable.', 400);
      v.measure = o['measure'];
    }
    if (o['values'] && typeof o['values'] === 'object') v.values = Object.fromEntries(Object.entries(o['values'] as Record<string, string>).filter(([k, l]) => k.trim() && l.trim()));
    if (Array.isArray(o['missing'])) v.missing = (o['missing'] as (string | number)[]).filter((m) => m !== '' && m != null);
    if (typeof o['folder'] === 'string') {
      delete v.folder;
      if (o['folder'].trim()) v.folder = o['folder'].trim();
    }
    const rename = typeof o['rename'] === 'string' ? o['rename'].trim() : '';
    let say = `${v.name} updated.`;
    if (rename && rename !== v.name) {
      if (!/^[A-Za-z_][A-Za-z0-9_]*$/.test(rename)) throw new EngineError('A name starts with a letter and holds letters, digits and underscores.', 400);
      if (file.variables.some((x) => x.name === rename)) throw new EngineError(`There is already a variable called ${rename}.`, 400);
      say = `${v.name} renamed ${rename}.`;
      if (file.weight === v.name) file.weight = rename;
      file.split = file.split.map((s) => (s === v.name ? rename : s));
      const fixed = edits.get(id);
      if (fixed) edits.set(id, new Map([...fixed].map(([k, c]) => [k.endsWith(`:${v.name}`) ? `${k.slice(0, k.indexOf(':'))}:${rename}` : k, c])));
      if (file === sample) sampleCols = sampleCols.map((c) => (c === v.name ? rename : c));
      v.name = rename;
    }
    file.changed_at = now();
    return { file: copy(file), say };
  };

  const engine: Engine = {
    kind: 'recorded',
    catalogue: async () => copy(recording.catalogue),
    files: async () => [...(removed.has(sample.id) ? [] : [summary(sample)]), ...[...opened.values()].map((o) => summary(o.file))],
    renameFile: async (id, name) => {
      const file = find(id);
      if (!name.trim()) throw new EngineError('Type a name for the file.', 400);
      file.name = name.trim();
      return copy(file);
    },
    setReportTheme: async (id, theme) => {
      const file = find(id);
      file.report = { theme: theme ? copy(theme) : null };
      return copy(file);
    },
    assistant: async () => {
      throw cannot('connect an assistant');
    },
    setAssistant: async () => {
      throw cannot('connect an assistant');
    },
    assistantActivity: async () => [],
    plugins: async () => ({ allowed: true, ready: false, plugins: [] }),
    lookAtPlugin: async () => {
      throw cannot('install a plugin');
    },
    installPlugin: async () => {
      throw cannot('install a plugin');
    },
    removePlugin: async () => {
      throw cannot('remove a plugin');
    },
    saveProject: async () => {
      throw cannot('save a project');
    },
    filesAlike: async () => false,
    putTogether: async () => {
      throw cannot('put files together');
    },
    duplicateFile: async (id) => {
      const own = opened.get(id);
      if (!own) throw cannot('copy the sample file');
      const twin = { file: { ...copy(own.file), id: (++made).toString(16).padStart(12, '0'), name: `${own.file.name} (copy)` }, rows: copy(own.rows) };
      opened.set(twin.file.id, twin);
      return summary(twin.file);
    },
    deleteFile: async (id) => {
      const own = opened.get(id);
      const had = results.get(id);
      kept.set(id, {
        summary: { ...summary(find(id)), removed_at: new Date().toISOString(), results: (had ?? []).filter(isResult).length, size: 48_000 },
        back: () => {
          removed.delete(id);
          if (own) opened.set(id, own);
          if (had) results.set(id, had);
        },
      });
      if (id === sample.id) removed.add(id);
      opened.delete(id);
      results.delete(id);
      return true;
    },
    removedFiles: async () => ({ files: [...kept.values()].map((k) => k.summary).reverse(), days: 7 }),
    bringBack: async (id) => {
      const one = kept.get(id);
      if (!one) throw new EngineError('That file is not kept any more.', 404);
      one.back();
      kept.delete(id);
      return summary(find(id));
    },
    forgetRemoved: async (id) => {
      kept.delete(id);
      return { files: [...kept.values()].map((k) => k.summary).reverse(), days: 7 };
    },
    file: async (id) => copy(find(id)),
    rows: async (id, { offset, limit, first = 0, count = 200, sort }): Promise<RowWindow> => {
      const file = find(id);
      const own = opened.get(id);
      const all = own ? own.file.variables.map((v) => v.name) : sampleCols;
      const cols = all.slice(first, first + Math.min(200, Math.max(1, count)));
      const at = cols.map((name) => all.indexOf(name));
      const source = own ? own.rows : recording.rows.rows;
      const fixed = edits.get(id);
      // The recording holds the first hundred cases of the sample; later cases repeat them.
      const value = (i: number, k: number) => {
        const key = `${i}:${all[k]}`;
        return fixed?.has(key) ? fixed.get(key)! : (source[own ? i : i % source.length]![k] ?? null);
      };
      let order: number[] | null = null;
      if (sort) {
        if (!Number.isInteger(sort.by) || sort.by < 0 || sort.by >= all.length) throw new EngineError('There is no variable at that position.', 400);
        const missing = (v: Cell) => v === null || v === '';
        order = Array.from({ length: file.rows }, (_, i) => i).sort((a, b) => {
          const x = value(a, sort.by);
          const y = value(b, sort.by);
          if (missing(x) || missing(y)) return missing(x) === missing(y) ? a - b : missing(x) ? 1 : -1;
          const by = typeof x === 'number' && typeof y === 'number' ? x - y : String(x).localeCompare(String(y));
          return (sort.desc ? -by : by) || a - b;
        });
      }
      const rows: Cell[][] = [];
      const cases: number[] = [];
      const start = Math.max(0, offset);
      for (let p = start; p < Math.min(file.rows, start + Math.min(500, Math.max(1, limit))); p++) {
        const i = order ? order[p]! : p;
        cases.push(i + 1);
        rows.push(at.map((k) => value(i, k)));
      }
      return { offset: start, total: file.rows, cols, rows, case: cases, ...(sort ? { sort: { by: sort.by, desc: sort.desc } } : {}) };
    },
    // As the engine finds, for a file small enough to read whole.
    find: async (id, { text, from, go, column, sort, desc }) => {
      const file = find(id);
      const { rows, case: cases } = await engine.rows(id, { offset: 0, limit: 500, ...(sort === undefined ? {} : { sort: { by: sort, desc: desc ?? false } }) });
      const wanted = /^#\s*(\d+)$/.exec(text.trim())?.[1];
      if (wanted) {
        const row = cases!.indexOf(Number(wanted));
        if (row < 0) throw new EngineError(`There is no case ${wanted}: the last is ${file.rows}.`, 404);
        return { row, column: from.column, case: Number(wanted) };
      }
      const low = text.trim().toLowerCase();
      const holds = (v: Cell, at: number) => {
        const known = file.variables[at]!;
        if (v === null) return false;
        return known.values[String(v)]?.toLowerCase().includes(low) || (typeof v === 'number' ? v === Number(low) : String(v).toLowerCase().includes(low));
      };
      const places = rows.flatMap((row, r) => row.flatMap((v, c) => ((column === undefined || column === c) && holds(v, c) ? [[r, c] as const] : [])));
      if (places.length === 0) return { total: 0 };
      const past = ([r, c]: readonly [number, number]) => r - from.row || c - from.column;
      const i = go === 'back' ? places.findLastIndex((p) => past(p) < 0) : places.findIndex((p) => (go === 'here' ? past(p) >= 0 : past(p) > 0));
      const at = i >= 0 ? i : go === 'back' ? places.length - 1 : 0;
      const [row, col] = places[at]!;
      return { row, column: col, case: cases![row]!, total: places.length, nth: at + 1, round: i < 0 };
    },
    check: async (id): Promise<Check> => {
      const file = find(id);
      if (file !== sample) throw cannot('check a file you opened');
      const findings = recording.check.findings.filter((f) => !(f.id === 'weight_not_set' && sample.weight));
      const counts = { fix: 0, look: 0, note: 0 };
      for (const f of findings) counts[f.level] += 1;
      return { ...copy(recording.check), counts, findings: copy(findings) };
    },
    output: async (id) => {
      find(id);
      return copy(results.get(id) ?? []);
    },
    addToOutput: async (id, { kind, text, after }) => {
      find(id);
      const words = text.trim();
      if (!words) throw new EngineError(`Type the ${kind}.`, 400);
      const list = results.get(id) ?? [];
      const item = { id: (++made).toString(16).padStart(12, '0'), kind, text: words, at: now() };
      const at = after === undefined ? list.length : list.findIndex((r) => r.id === after) + 1;
      if (at === 0) throw new EngineError('That result has already gone.', 404);
      list.splice(at, 0, item);
      results.set(id, list);
      return { item: copy(item), results: copy(list) };
    },
    reorderOutput: async (id, order) => {
      find(id);
      const list = results.get(id) ?? [];
      const byId = new Map(list.map((r) => [r.id, r]));
      if (order.length !== list.length || new Set(order).size !== order.length || order.some((o) => !byId.has(o)))
        throw new EngineError('The Report has changed since, so nothing was moved. Try again.', 400);
      const next = order.map((o) => byId.get(o)!);
      results.set(id, next);
      return copy(next);
    },
    editOutputItem: async (id, itemId, change) => {
      find(id);
      const item = (results.get(id) ?? []).find((r) => r.id === itemId);
      if (!item) throw new EngineError('That result has already gone.', 404);
      if ('text' in change) {
        if (isResult(item)) throw new EngineError('Only a heading or a note can be retyped. A result takes a note under it instead.', 400);
        if (!change.text.trim()) throw new EngineError(`Type the ${item.kind}.`, 400);
        item.text = change.text.trim();
      } else if ('left_out' in change) {
        if (change.left_out) item.left_out = true;
        else delete item.left_out;
      } else if ('chart' in change) {
        if (!isResult(item) || item.blocks[change.chart]?.type !== 'chart') throw new EngineError('That is not one of the result\'s charts.', 400);
        const edits = { ...item.chart_edits };
        if (change.edits) edits[String(change.chart)] = change.edits;
        else delete edits[String(change.chart)];
        if (Object.keys(edits).length) item.chart_edits = edits;
        else delete item.chart_edits;
      } else {
        if (!isResult(item)) throw new EngineError('A note goes under a result.', 400);
        if (change.note.trim()) item.note = change.note.trim();
        else delete item.note;
      }
      return copy(item);
    },
    // The recorded sample's data does not change, so no result is ever out of date.
    changedSince: async () => ({}),
    runAgain: async (id) => ({ results: copy(results.get(id) ?? []), skipped: [], ran: 0 }),
    replayOutput: async (id, from, ids) => {
      const file = find(id);
      find(from);
      const theirs = (results.get(from) ?? []).filter((r) => !ids || ids.includes(r.id));
      const added: OutputItem[] = [];
      const skipped: Skipped[] = [];
      for (const item of theirs) {
        if (!isResult(item)) added.push({ ...copy(item), id: (++made).toString(16).padStart(12, '0'), at: now() });
        else if (file !== sample) skipped.push({ id: item.id, title: item.title, reason: 'Recorded answers run analyses on the sample file only.' });
        else added.push(stamp(item));
      }
      // As the engine: when nothing could run, the Report stays as it was.
      const kept = added.some(isResult) || skipped.length === 0 ? added : [];
      results.set(id, [...(results.get(id) ?? []), ...kept]);
      return { results: copy(kept), skipped };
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
    // The recording has no cautions: its sample variables all suit their tests.
    cautions: async (id): Promise<Caution[]> => {
      find(id);
      return [];
    },
    choosing: async () => null,
    inUse: async () => null,
    shares: async (id) => {
      find(id);
      throw cannot('count the cases in each category');
    },
    checkSpec: async (id): Promise<SpecWarning[]> => {
      find(id);
      return [];
    },
    answers: async () => {
      throw cannot('sort answers');
    },
    laterOf: async () => ({ later: null, same: null }),
    lineUp: async () => {
      throw cannot('compare two files');
    },
    lookAtSyntax: async () => {
      throw cannot('read SPSS syntax');
    },
    transform: async (id, body) => {
      const file = find(id);
      const op = body['op'];
      before.set(id, { file: copy(file), edits: new Map(edits.get(id)), cols: sampleCols });
      if (op === 'cells' && body['heading']) {
        const { column, name } = body['heading'] as { column: number; name: string };
        const v = file.variables[column];
        if (!v) throw cannot('add cases or variables');
        return editVariable(id, file, { name: v.name, rename: name });
      }
      if (op === 'cells' && body['at']) {
        const at = body['at'] as { row: number; column: number };
        const v = file.variables[at.column];
        if (typeof body['text'] === 'string' || !v || at.row >= file.rows) throw cannot('add cases or variables');
        return { file: setCells(id, file, [{ row: at.row, var: v.name, value: body['value'] }]), say: '1 value changed.' };
      }
      if (op === 'cells') return { file: setCells(id, file, body['cells']), say: `${(body['cells'] as unknown[]).length === 1 ? '1 value' : `${(body['cells'] as unknown[]).length} values`} changed.` };
      if (op === 'variable') return editVariable(id, file, body);
      if (op === 'variables') {
        const { vars, like, ...rest } = body as { vars: string[]; like?: string };
        const from = file.variables.find((v) => v.name === like);
        const which = vars.filter((name) => name !== like);
        for (const name of which) editVariable(id, file, { ...(from ? { values: from.values, missing: from.missing } : {}), ...rest, name });
        return { file: copy(file), say: `${which.length} variables updated.` };
      }
      if (op === 'weight') {
        file.weight = typeof body['var'] === 'string' && body['var'] ? body['var'] : null;
        const kind = body['kind'] === 'frequency' ? 'frequency' : 'survey';
        const strata = typeof body['strata'] === 'string' && body['strata'] ? body['strata'] : null;
        const cluster = typeof body['cluster'] === 'string' && body['cluster'] ? body['cluster'] : null;
        file.design = file.weight && (kind === 'frequency' || strata || cluster) ? { kind, strata, cluster } : null;
        return { file: copy(file), say: file.weight ? `Cases are weighted by ${file.weight}.` : 'Weighting is off.' };
      }
      if (op === 'base') {
        file.base = body['base'] === 'asked' ? 'asked' : 'valid';
        return { file: copy(file), say: file.base === 'asked' ? 'Percentages are now of everyone asked.' : 'Percentages are now of the cases with an answer.' };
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
      before.delete(id);
      throw cannot('change the data');
    },
    undo: async (id) => {
      const file = find(id);
      const last = before.get(id);
      if (!last) throw new EngineError('There is nothing to undo.', 400);
      before.delete(id);
      Object.assign(file, last.file, { name: file.name, changed_at: now() });
      edits.set(id, last.edits);
      if (file === sample) sampleCols = last.cols;
      return { file: copy(file), say: 'The last change was undone.' };
    },
    redo: async () => {
      throw new EngineError('There is nothing to redo.', 400);
    },
    deleteResult: async (id, resultId) => {
      const list = results.get(id) ?? [];
      const left = list.filter((r) => r.id !== resultId);
      if (left.length === list.length) throw new EngineError('That result has already gone.', 404);
      results.set(id, left);
      const at = list.findIndex((r) => r.id === resultId);
      takenOut.set(`${id}/${resultId}`, { at, item: list[at]! });
    },
    restoreResult: async (id, resultId) => {
      const gone = takenOut.get(`${id}/${resultId}`);
      if (!gone) throw new EngineError('That result can no longer be put back.', 404);
      takenOut.delete(`${id}/${resultId}`);
      const next = [...(results.get(id) ?? [])];
      next.splice(gone.at, 0, gone.item);
      results.set(id, next);
      return copy(next);
    },
    exportOutput: async () => {
      throw cannot('make Word, Excel or web page files of the output');
    },
    reportBlocks: async () => {
      throw cannot('lay the output out as a PDF');
    },
    downloadData: async () => {
      throw cannot('write the data as a file');
    },
    codebook: async () => {
      throw cannot('make a codebook');
    },
    codebookBlocks: async () => {
      throw cannot('make a codebook');
    },
    groups: async () => {
      throw cannot('make a report for each group');
    },
    groupOutput: async () => {
      throw cannot('make a report for each group');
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
    startEmpty: async () => {
      throw cannot('start an empty file');
    },
    paste: async (text, name = 'Pasted data') => {
      const id = `Pasted${(++made).toString(16).padStart(16, '0')}`;
      const parsed = parseCsv(text, name, id);
      if (parsed.file.rows === 0) throw new EngineError('That text has column names but no rows of data.', 400);
      parsed.file.name = name;
      parsed.file.source = { kind: 'pasted', file_name: '', format: 'text' };
      opened.set(id, parsed);
      return copy(parsed.file);
    },
  };
  return engine;
}
