// SPDX-License-Identifier: AGPL-3.0-or-later
//
// What the interface asks of the engine. Two kinds answer it: the real engine
// over HTTP (http.ts), which the Tauri shell starts, and the recorded answers
// (recorded.ts), which let the interface run in a plain browser and in tests.

import type { Catalogue, Check, DataFile, FileSummary, Result, RowWindow, RunRequest, Suggestion } from './types.ts';

export class EngineError extends Error {
  constructor(
    message: string,
    readonly status: number,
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
  transform(id: string, body: Record<string, unknown>): Promise<{ file: DataFile; say: string }>;
  deleteResult(id: string, resultId: string): Promise<void>;
  /** Opens a file on this computer by its path, as picked in the shell's file dialog. */
  openPath(path: string): Promise<DataFile>;
  /** Reads a file the person chose and keeps it as a data file. */
  upload(file: File): Promise<DataFile>;
}
