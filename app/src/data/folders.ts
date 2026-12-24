// SPDX-License-Identifier: AGPL-3.0-or-later
import type { Variable } from '../engine/types.ts';

/** The variables of one folder, or with a null name those in none. */
export interface Folder {
  name: string | null;
  variables: Variable[];
}

/** The variables folder by folder, in the order they come, and those in no folder last. A file without folders is one Folder with no name. */
export function inFolders(variables: Variable[]): Folder[] {
  const folders = new Map<string | null, Variable[]>();
  for (const v of variables) {
    const name = v.folder || null;
    const those = folders.get(name);
    if (those) those.push(v);
    else folders.set(name, [v]);
  }
  const loose = folders.get(null);
  folders.delete(null);
  return [...[...folders].map(([name, those]) => ({ name, variables: those })), ...(loose || folders.size === 0 ? [{ name: null, variables: loose ?? [] }] : [])];
}

export const folderNames = (variables: Variable[]): string[] => inFolders(variables).flatMap((f) => (f.name === null ? [] : [f.name]));
