// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Where a file the engine makes goes. In the desktop app the shell's save
// dialog picks a path and the engine writes the file there, so a large file
// never passes through the page. In a browser the file downloads.

import { inDesktop } from '../shell/desktop.ts';
import { t } from '../i18n/index.ts';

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

/**
 * In the desktop app, a new folder for a set of files, made inside the one the
 * person chose; null when they cancelled. Undefined in a browser, or with a
 * shell too old to offer it: then the files download together as a zip.
 */
export async function pickNewFolder(name: string): Promise<string | null | undefined> {
  if (!inDesktop()) return undefined;
  const { invoke } = await import('@tauri-apps/api/core');
  try {
    return await invoke<string | null>('pick_new_folder', { name });
  } catch (error) {
    if (String(error).includes('pick_new_folder')) return undefined;
    throw error instanceof Error ? error : new Error(String(error));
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

/** Writes bytes the page made to a path the shell's save dialog returned. Undefined when the shell cannot. */
async function savePicked(path: string, blob: Blob): Promise<string | undefined> {
  const { invoke } = await import('@tauri-apps/api/core');
  const bytes = new Uint8Array(await blob.arrayBuffer());
  let binary = '';
  for (let i = 0; i < bytes.length; i += 0x8000) binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  try {
    return await invoke<string>('save_picked_file', { path, data: btoa(binary) });
  } catch (error) {
    // An older shell has no such command; anything else is a real failure to say.
    if (String(error).includes('save_picked_file')) return undefined;
    throw error instanceof Error ? error : new Error(String(error));
  }
}

/**
 * Saves a file the page made, such as a chart picture: in the desktop app to
 * the place the save dialog chose, in a browser as a download. Resolves with
 * what to tell the person, or null when they cancelled.
 */
export async function saveMade(blob: Blob, name: string, kind: FileKind, say: Say): Promise<Told | null> {
  const path = await pickSavePath(name, kind);
  if (path === null) return null;
  if (path) {
    const saved = await savePicked(path, blob);
    if (saved) return saidSaved(saved, say);
  }
  download(blob, name);
  return { text: t('Downloaded {name}.', { name }) };
}

type Say = (text: string, tone?: 'danger') => unknown;
interface Told {
  text: string;
  extra?: { action: { label: string; run: () => void } };
}

/** What the shell opens in its own program: papers and pictures, and never a script (files.rs). */
const OPENS = /\.(docx|pptx|xlsx|pdf|csv|html|svg|png|zip)$/i;

/** Says that a file was saved, and offers to open it: in Word it is a click away, and in File Explorer a hunt (#509). */
export function saidSaved(path: string, say: Say): Told {
  const name = fileName(path);
  const text = t('Saved {name}.', { name });
  if (!inDesktop() || !OPENS.test(path)) return { text };
  const run = async () => {
    try {
      const { invoke } = await import('@tauri-apps/api/core');
      await invoke('open_saved', { path });
    } catch {
      say(t('{name} could not be opened from here. It is where you saved it.', { name }), 'danger');
    }
  };
  return { text, extra: { action: { label: t('Open'), run: () => void run() } } };
}

/** Words as part of a file's name: letters of every language and signs such as £ stay, and what some system refuses does not. */
export const fileSafe = (s: string, none = 'chart') =>
  s.replace(/["'“”‘’]/g, '').replace(/[^\p{L}\p{M}\p{N}\p{Sc} ._()%&+,-]+/gu, '_').replace(/\s+/g, ' ').trim().slice(0, 80) || none;

export const fileName = (path: string) => path.split(/[\\/]/).at(-1) ?? path;
