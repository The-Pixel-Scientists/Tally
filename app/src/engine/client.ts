// SPDX-License-Identifier: AGPL-3.0-or-later
//
// What the interface asks of the engine. Two kinds answer it: the real engine
// over HTTP (http.ts), which the Tauri shell starts, and the recorded answers
// (recorded.ts), which let the interface run in a plain browser and in tests.

import type { Catalogue, Check, DataFile, FileSummary, Result, RowWindow, RunRequest, Suggestion } from './types.ts';

/** The engine's warning that a file may not fit in this computer's free memory. Nothing has been read yet. */
export function tooBig(error: unknown): { message: string; neededBytes: number; availableBytes: number } | null {
  if (!(error instanceof EngineError) || error.status !== 409) return null;
  const t = error.detail['too_big'] as { needed_bytes?: number; available_bytes?: number } | undefined;
  if (!t) return null;
  return { message: error.message, neededBytes: t.needed_bytes ?? 0, availableBytes: t.available_bytes ?? 0 };
}

export type ExportFormat = 'docx' | 'xlsx' | 'html' | 'py' | 'pyzip';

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

export interface Engine {
  /** "engine" for the real one, "recorded" for the replayed answers. */
  readonly kind: 'engine' | 'recorded';
  /** Stops a long analysis. Only the desktop app can: it restarts the engine, and the files stay. */
  cancel?: () => Promise<void>;
  catalogue(): Promise<Catalogue>;
  files(): Promise<FileSummary[]>;
  file(id: string): Promise<DataFile>;
  rows(id: string, window: { offset: number; limit: number; first?: number; count?: number }): Promise<RowWindow>;
  check(id: string): Promise<Check>;
  results(id: string): Promise<Result[]>;
  /** Runs an analysis. `file` comes back when the analysis saved new variables to it. */
  run(id: string, request: RunRequest): Promise<{ result: Result; file?: DataFile }>;
  suggest(id: string, goal: string, slots: Record<string, string[]>): Promise<Suggestion[]>;
  /** Changes a file. Merge, aggregate and restructure make a new file instead, named in `new_file`. */
  transform(id: string, body: Record<string, unknown>): Promise<{ file: DataFile; say: string; new_file?: { id: string; name: string } }>;
  /** Takes back the newest change to the file, or, given a step, goes back to just before it. */
  undo(id: string, to?: string): Promise<{ file: DataFile; say: string }>;
  deleteResult(id: string, resultId: string): Promise<void>;
  /** The kept results as a file: Word, Excel, a web page, a Python script, or the script zipped with the engine. Charts go as PNG pictures keyed "<result id>/<block number>". */
  /** With a path (the desktop app's save dialog), the engine writes the file there and answers with the path it saved to. */
  exportOutput(id: string, request: { format: ExportFormat; only?: string; images?: Record<string, string>; path?: string }): Promise<Blob | string>;
  /** Opens a file on this computer by its path, as picked in the shell's file dialog. */
  /** `anyway` opens a file the engine warned may not fit in memory. */
  openPath(path: string, options?: { anyway?: boolean }): Promise<DataFile>;
  /** Reads a file the person chose and keeps it as a data file. */
  upload(file: File, options?: { anyway?: boolean }): Promise<DataFile>;
  /** Makes a file from a table pasted from the clipboard: tab-separated, as a spreadsheet copies it, or commas. */
  paste(text: string, name?: string): Promise<DataFile>;
  renameFile(id: string, name: string): Promise<DataFile>;
  duplicateFile(id: string): Promise<FileSummary>;
  /** Removes a file and its results for good. */
  deleteFile(id: string): Promise<void>;
}
