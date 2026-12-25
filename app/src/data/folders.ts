// SPDX-License-Identifier: AGPL-3.0-or-later
import type { ResponseSet, Variable } from '../engine/types.ts';
import { t } from '../i18n/index.ts';

/** The variables of one folder, or with a null name those in none. */
export interface Folder {
  name: string | null;
  variables: Variable[];
}

/** The variables folder by folder, in the order they come, and those in no folder last. A file without folders is one Folder with no name.
 *  sets: the answers to one question go together under it, where they are in no folder. */
export function inFolders(variables: Variable[], sets: ResponseSet[] = []): Folder[] {
  const folders = new Map<string | null, Variable[]>();
  const question = new Map(sets.flatMap((s) => s.vars.map((v) => [v, s.label || s.name] as const)));
  for (const v of variables) {
    const name = v.folder || question.get(v.name) || null;
    const those = folders.get(name);
    if (those) those.push(v);
    else folders.set(name, [v]);
  }
  const loose = folders.get(null);
  folders.delete(null);
  return [...[...folders].map(([name, those]) => ({ name, variables: those })), ...(loose || folders.size === 0 ? [{ name: null, variables: loose ?? [] }] : [])];
}

export const folderNames = (variables: Variable[]): string[] => inFolders(variables).flatMap((f) => (f.name === null ? [] : [f.name]));

/** What an analysis was run on, in words. The answers to one question, all chosen together, are named by it once; any other variable is itself, as `say` puts it. Past `most`, the rest are counted. */
export function usedIn(names: string[], sets: ResponseSet[] = [], say: (name: string) => string = (name) => name, most = Infinity): string {
  const whole = sets.filter((s) => s.vars.length > 1 && s.vars.every((v) => names.includes(v)));
  const said = [...new Set(names.map((n) => whole.find((s) => s.vars.includes(n))).map((s, i) => (s ? s.label || s.name : say(names[i]!))))]
    // Side by side, a name with its own punctuation needs quotation marks to show where it ends.
    .map((name, _, all) => (all.length > 1 && /[?,;]/.test(name) ? `“${name}”` : name));
  return said.length > most ? `${said.slice(0, most).join(', ')} ${t('and {n} more', { n: said.length - most })}` : said.join(', ');
}
