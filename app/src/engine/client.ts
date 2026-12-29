// SPDX-License-Identifier: AGPL-3.0-or-later
//
// What the interface asks of the engine. Two kinds answer it: the real engine
// over HTTP (http.ts), which the Tauri shell starts, and the recorded answers
// (recorded.ts), which let the interface run in a plain browser and in tests.

import type { ChartEdits, ChartTable } from '@tally/charts';
import type { Catalogue, Check, DataFile, FileSummary, Group, GroupOutput, Margin, OutputItem, OwnItem, Result, RowWindow, Skipped, RunRequest, Suggestion, Caution, Choice, Choosing, InUse, SpecWarning, LineUp, LaterOf, OpenAnswers, SyntaxLook, Removed, Assistant, AssistantCall, Plugin, Plugins, WorkedOn } from './types.ts';

/** The engine's warning that a file may not fit in this computer's free memory. Nothing has been read yet. */
export function tooBig(error: unknown): { message: string; neededBytes: number; availableBytes: number } | null {
  if (!(error instanceof EngineError) || error.status !== 409) return null;
  const t = error.detail['too_big'] as { needed_bytes?: number; available_bytes?: number } | undefined;
  if (!t) return null;
  return { message: error.message, neededBytes: t.needed_bytes ?? 0, availableBytes: t.available_bytes ?? 0 };
}

/** One table of a Fairfold warehouse snapshot, as the engine offers it. */
export interface FindAsk {
  /** A value, a part of a text or of a value's label; or # and a case number. */
  text: string;
  from: { row: number; column: number };
  /** here: the place itself counts too. */
  go: 'next' | 'back' | 'here';
  /** Look in this variable only. */
  column?: number;
  sort?: number;
  desc?: boolean;
}

/** row and column are absent when it is nowhere; total and nth when it was a case number. */
export interface Found {
  row?: number;
  column?: number;
  case?: number;
  total?: number;
  nth?: number;
  /** It went past the last place, or the first, and on from the other end. */
  round?: boolean;
}

export interface SnapshotTable {
  name: string;
  group: string;
  label: string;
  about: string;
  /** Rows with every version kept, and rows as things stand now. Null for a sheet, whose rows are not counted until it is read. */
  rows: number | null;
  current: number | null;
  /** Whether Fairfold keeps earlier versions of its rows. */
  history: boolean;
}

/** Which table of a snapshot to open, and whether with every version of its rows. */
export interface TablePick {
  table: string;
  history?: boolean;
}

/** The engine's question about a file that holds several tables: a workbook's sheets, the data frames R saved together, or a Fairfold snapshot. */
export interface TableOffer {
  /** Left out for a Fairfold snapshot, which says when it was made. */
  kind?: 'sheet' | 'frame' | 'table' | 'file';
  created?: string;
  tables: SnapshotTable[];
}

export function tablesToChoose(error: unknown): TableOffer | null {
  if (!(error instanceof EngineError) || error.status !== 409) return null;
  return (error.detail['choose_table'] as TableOffer | undefined) ?? null;
}

/** A plugin's file: the one the person chose, or its path on this computer. */
export type PluginFile = File | { path: string };

export const isPlugin = (procedure: string) => procedure.startsWith('plugin:');

/** What the page adds to the figures a document takes from a Report (#407): what it says of each chart, and its drawing as SVG, by "<result id>/<block>". */
export interface ChartDrawings {
  charts: Record<string, { description: string; table: ChartTable | null }>;
  drawings: Record<string, string>;
}

export type ExportFormat = 'docx' | 'xlsx' | 'pptx' | 'html' | 'tex' | 'py' | 'pyzip' | 'figures';

/** The output as the blocks of a laid-out report, for the shell's PDF export (#96). A chart block comes with its key and an empty svg for the page to fill. */
/** One scheme of a theme. The charts' colours go too, for a project to keep and for charts added to the slides later. */
interface EngineScheme {
  ink: string;
  muted: string;
  grid: string;
  paper: string;
  accent: string;
  mark?: string;
  series?: string[];
  diverge?: string[];
}

/** A report theme as a download carries it (#102): the words' colours, type and logo. */
export interface EngineTheme {
  name: string;
  light: EngineScheme;
  dark: EngineScheme;
  type?: { body?: string; headings?: string };
  /** SVG for the web page and the PDF, and a PNG data URL for Word and slides. */
  logo?: { light: string; dark?: string; png?: string; alt: string };
}

export interface ReportBlocks {
  title: string;
  subtitle?: string;
  blocks: ({ kind: string; key?: string; svg?: string } & Record<string, unknown>)[];
}

export class EngineError extends Error {
  constructor(
    message: string,
    readonly status: number,
    /** The rest of the engine's answer, such as `too_big`. */
    readonly detail: Record<string, unknown> = {},
  ) {
    super(message);
    this.name = 'EngineError';
  }
}

/** A project that could not be saved where it was asked to be, when another place would do. over: what is wrong with saving there anyway, when that can be done. */
export interface NotSaved {
  why: string;
  over: 'changed' | 'gone' | null;
}

export function notSaved(error: unknown): NotSaved | null {
  if (!(error instanceof EngineError) || error.detail['elsewhere'] !== true) return null;
  const over = error.detail['over'];
  return { why: error.message, over: over === 'changed' || over === 'gone' ? over : null };
}

/** The boxes of an analysis without the variable it could not be run for, when the engine names one (`spare`) and two or more are left. */
export function spareIn(error: unknown, slots: Record<string, string[]>): Record<string, string[]> | null {
  const spare = error instanceof EngineError ? error.detail['spare'] : null;
  const name: unknown = Array.isArray(spare) ? spare[0] : null;
  if (typeof name !== 'string' || !Object.values(slots).some((names) => names.includes(name))) return null;
  const without = Object.fromEntries(Object.entries(slots).map(([slot, names]) => [slot, names.filter((n) => n !== name)]));
  return Object.values(without).flat().length > 1 ? without : null;
}

export type EngineState = 'starting' | 'ready' | 'restarting' | 'failed' | 'stopped';

export interface EngineLife {
  current(): { state: EngineState; message?: string | null };
  watch(listener: (now: { state: EngineState; message?: string | null }) => void): () => void;
  restart(): Promise<void>;
}

export interface Engine {
  /** "engine" for the real one, "recorded" for the replayed answers. */
  readonly kind: 'engine' | 'recorded';
  /** Stops a long analysis. Only the desktop app can: it restarts the engine, and the files stay. */
  cancel?: () => Promise<void>;
  /**
   * Where the engine starts, stops and restarts on its own (the desktop app):
   * its state now, a way to follow it, and a way to try again after it failed.
   * Absent where the engine is always there.
   */
  life?: EngineLife;
  catalogue(): Promise<Catalogue>;
  files(): Promise<FileSummary[]>;
  file(id: string): Promise<DataFile>;
  /** A window of cases. With sort, in that variable's order (by its position), a view only. */
  rows(id: string, window: { offset: number; limit: number; first?: number; count?: number; sort?: { by: number; desc: boolean } }): Promise<RowWindow>;
  /** The next place in the data that holds something, in the order the cases are shown (#403). Positions are from 0. */
  find(id: string, ask: FindAsk): Promise<Found>;
  check(id: string): Promise<Check>;
  /** The Report: results with the person's own headings and notes, in their order. */
  output(id: string): Promise<OutputItem[]>;
  /** Adds a heading or a note, after the item named or at the end. */
  addToOutput(id: string, item: { kind: OwnItem['kind']; text: string; after?: string }): Promise<{ item: OwnItem; results: OutputItem[] }>;
  /** Puts the Report in this order; it names every item once. */
  reorderOutput(id: string, order: string[]): Promise<OutputItem[]>;
  /** Retypes a heading or a note ({text}), or sets the note under a result ({note}; "" takes it away). */
  editOutputItem(id: string, itemId: string, change: { text: string } | { note: string } | { chart: number; edits: ChartEdits | null } | { left_out: boolean }): Promise<OutputItem>;
  /** Runs another file's Report on this file: its analyses, headings and notes. What cannot run here comes back in skipped. */
  replayOutput(id: string, from: string, ids?: string[]): Promise<{ results: OutputItem[]; skipped: Skipped[]; /** What was done to this file first, where the results use what was made in the other. */ say?: string; file?: DataFile }>;
  /** The results the file has moved on from since they ran, by id, each with what has changed in one line (#399). */
  changedSince(id: string): Promise<Record<string, string>>;
  /** Runs these results again on the file as it is now, each in its place. 'undo' puts back the ones the last such run replaced. */
  runAgain(id: string, ids: string[] | 'undo', step?: number): Promise<{ results: OutputItem[]; skipped: Skipped[]; ran?: number; file?: DataFile }>;
  /** Runs an analysis. `file` comes back when the analysis saved new variables to it. */
  run(id: string, request: RunRequest): Promise<{ result: Result; file?: DataFile }>;
  suggest(id: string, goal: string, slots: Record<string, string[]>): Promise<Suggestion[]>;
  /** What to know before testing these variables together: warnings only, nothing is refused. */
  cautions(id: string, goal: string, slots: Record<string, string[]>): Promise<Caution[]>;
  /** What a dialog of choices shows as it is filled in: the answers a variable holds, how many cases a condition leaves, what a formula comes to, or the bands a number would be cut into; null from an engine that counts nothing. */
  choosing(id: string, about: Choice): Promise<Choosing | null>;
  /** With a filter on, the cases it leaves and what each of these variables holds among them; null with none. */
  inUse(id: string, vars: string[]): Promise<InUse | null>;
  /** The categories of these variables, or of their combinations, with the cases and the share each has now. */
  shares(id: string, request: { vars: string[]; crossed: boolean; start: string | null }): Promise<Margin[]>;
  /** Warnings for one analysis on these variables, for Expert's dialog. */
  checkSpec(id: string, procedure: string, slots: Record<string, string[]>): Promise<SpecWarning[]>;
  /** Changes a file. Merge, aggregate and restructure make a new file instead, named in `new_file`. */
  /** suggest "duckdb": the step ran in pandas on a very large file, and the DuckDB add-on would take less memory (#137). */
  /** What SPSS syntax would do to the file, line by line. Changes nothing: transform with op "syntax" does it. */
  lookAtSyntax(id: string, text: string): Promise<SyntaxLook>;
  /** The different answers to a text question, to sort into categories. Changes nothing: transform with op "sort_answers" does it. */
  answers(id: string, body: { var: string; into?: string }): Promise<OpenAnswers>;
  /** How another file's cases or variables would line up with these. Changes nothing: transform with op "merge" does it. */
  lineUp(id: string, body: Record<string, unknown>): Promise<LineUp>;
  /** The open file this one is the same as, downloaded again later; or else one with the same questions that has been worked on, such as last month's. */
  laterOf(id: string): Promise<{ later: LaterOf | null; same: WorkedOn | null }>;
  transform(id: string, body: Record<string, unknown>): Promise<{ file: DataFile; say: string; new_file?: { id: string; name: string }; suggest?: 'duckdb' }>;
  /** Takes back the newest change to the file, or, given a step, goes back to just before it. */
  undo(id: string, to?: string): Promise<{ file: DataFile; say: string }>;
  /** Does again the change undone last, or that many of them. */
  redo(id: string, times?: number): Promise<{ file: DataFile; say: string }>;
  /** Takes a result, heading or note out of the Report. */
  deleteResult(id: string, resultId: string): Promise<void>;
  /** Puts back one taken out a moment ago, where it was. Answers with the whole Report. */
  restoreResult(id: string, resultId: string): Promise<OutputItem[]>;
  /** The kept results as a file: Word, Excel, a web page, a Python script, or the script zipped with the engine. Charts go as PNG pictures keyed "<result id>/<block number>". */
  /** With a path (the desktop app's save dialog), the engine writes the file there and answers with the path it saved to. */
  exportOutput(id: string, request: { format: ExportFormat; only?: string; images?: Record<string, string>; pictures?: Record<string, { light: string; dark: string }>; drawings?: ChartDrawings['drawings']; charts?: Record<string, { description: string; table: ChartTable | null }>; theme?: EngineTheme | null; /** In the words and order of Basic's page. */ basic?: boolean; path?: string; made?: string }): Promise<Blob | string>;
  /** The groups of a variable among the cases selected, to make a report for each. */
  groups(id: string, variable: string): Promise<{ title: string; groups: Group[] }>;
  /** Runs the Report again on one group's cases. `made` names it for exportOutput and reportBlocks, null when nothing ran; the file's own Report stays as it is. */
  groupOutput(id: string, variable: string, at: string): Promise<GroupOutput>;
  /** Keeps a theme as this file's report's own, saved in its project (#98); null is Fairfold. */
  setReportTheme(id: string, theme: EngineTheme | null): Promise<DataFile>;
  /** The kept results as a report's blocks, in the words the Word export uses, for the page to lay out as a PDF. */
  reportBlocks(id: string, request: { only?: string; made?: string; basic?: boolean; charts: Record<string, { description: string; table: ChartTable | null }> }): Promise<ReportBlocks>;
  /** The data itself, every case of it. notes: what the format could not hold as it is, in words. With a path, the engine writes it there and file says where. */
  downloadData(id: string, request: { format: 'sav' | 'xlsx' | 'csv' | 'parquet'; labels: boolean; path?: string }): Promise<{ file: Blob | string; notes: string[] }>;
  /** The codebook: every variable with its labels, missing codes and counts. With a path, the engine writes it there and answers with where. */
  codebook(id: string, request: { format: 'docx' | 'xlsx' | 'html'; theme?: EngineTheme | null; path?: string }): Promise<Blob | string>;
  /** The codebook as blocks, for the page to lay out as a PDF. */
  codebookBlocks(id: string): Promise<ReportBlocks>;
  /** Opens a file on this computer by its path, as picked in the shell's file dialog. */
  /** `anyway` opens a file the engine warned may not fit in memory. */
  /** `table` names the table of a Fairfold snapshot to open; without it the engine asks (tablesToChoose). */
  /** alreadyOpen: the same file, unchanged on disk, was open already, and this is that copy (#189). */
  openPath(path: string, options?: { anyway?: boolean } & Partial<TablePick>): Promise<DataFile & { alreadyOpen?: boolean }>;
  /** Reads a file the person chose and keeps it as a data file. */
  upload(file: File, options?: { anyway?: boolean } & Partial<TablePick>): Promise<DataFile>;
  /** Makes an empty file, to type or paste into (#401). */
  startEmpty(): Promise<DataFile>;
  /** Makes a file from a table pasted from the clipboard: tab-separated, as a spreadsheet copies it, or commas. */
  paste(text: string, name?: string): Promise<DataFile>;
  renameFile(id: string, name: string): Promise<DataFile>;
  duplicateFile(id: string): Promise<FileSummary>;
  /** Whether files opened at once have the same headings, so they could be one. */
  filesAlike(ids: string[]): Promise<boolean>;
  /** Those files as one new file, with a variable that says which each case is from. */
  putTogether(ids: string[]): Promise<FileSummary>;
  /** Saves the file, its results and steps as a .tally project: to path, or where it was last saved. over: even when the project there has changed or gone since. drawn: its charts, for the documents that take figures from it. */
  saveProject(id: string, path?: string, over?: boolean, drawn?: ChartDrawings): Promise<DataFile>;
  /** The MCP server's settings (#128). */
  assistant(): Promise<Assistant>;
  /** Turns the connection, or the assistant's leave to change data, on or off. Turning the connection off also takes that leave back. */
  setAssistant(change: { enabled?: boolean; changes?: boolean }): Promise<Assistant>;
  /** The newest calls an assistant made: results and summaries only, never rows. */
  assistantActivity(): Promise<AssistantCall[]>;
  /** The plugins installed. Their analyses are in the catalogue too, under "From plugins". */
  plugins(): Promise<Plugins>;
  /** What a plugin's file holds, before anything is kept; replaces is the version it would take the place of. */
  lookAtPlugin(from: PluginFile): Promise<{ plugin: Plugin; replaces: { version: string; author: string } | null }>;
  /** Keeps a plugin, naming the sha256 of the file the person was shown. */
  installPlugin(from: PluginFile, sha256: string): Promise<Plugins>;
  removePlugin(id: string): Promise<Plugins>;
  /** Ends a plugin's run by closing the room it is in. True when there was one. The engine is left alone. */
  stopPlugin?: () => boolean;
  /** Takes a file and its results off the list. They are kept a while, and can be brought back: false when a full disk left no room for that. */
  deleteFile(id: string): Promise<boolean>;
  /** The files that can be brought back. */
  removedFiles(): Promise<Removed>;
  bringBack(id: string): Promise<FileSummary>;
  /** Deletes a removed file for good. */
  forgetRemoved(id: string): Promise<Removed>;
}
