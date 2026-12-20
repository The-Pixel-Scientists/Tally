// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Where a file the engine makes goes. In the desktop app the shell's save
// dialog picks a path and the engine writes the file there, so a large file
// never passes through the page. In a browser the file downloads.

import { inDesktop } from '../shell/desktop.ts';

export interface FileKind {
  name: string;
  extensions: string[];
}

/**
 * In the desktop app, the path the person chose (null when they cancelled).
 * Undefined in a browser, or with a shell too old to offer the dialog: then
 * the file downloads.
 */
export async function pickSavePath(name: string, kind: FileKind): Promise<string | null | undefined> {
  if (!inDesktop()) return undefined;
  const { invoke } = await import('@tauri-apps/api/core');
  try {
    return await invoke<string | null>('pick_save_path', { name, filters: [kind] });
  } catch {
    return undefined;
  }
}

/** Downloads a file in the browser. */
export function download(blob: Blob, name: string): void {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = name;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30_000);
}

export const fileName = (path: string) => path.split(/[\\/]/).at(-1) ?? path;
