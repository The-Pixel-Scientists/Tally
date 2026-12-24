// SPDX-License-Identifier: AGPL-3.0-or-later
import type { DataFile } from '../engine/types.ts';

const versions = new WeakMap<DataFile, number>();
let last = 0;

/**
 * A number that is new whenever the open file is: what to ask the engine
 * again by. The store holds a new object after every change. The file's own
 * `changed_at` will not do: it says when the data changed, not the labels,
 * missing codes, measures or weight, and only to the second.
 */
export function fileVersion(file: DataFile | null | undefined): number {
  if (!file) return 0;
  let mine = versions.get(file);
  if (mine === undefined) versions.set(file, (mine = ++last));
  return mine;
}
