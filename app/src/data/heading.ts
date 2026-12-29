// SPDX-License-Identifier: AGPL-3.0-or-later
//
// What stands above a column of cases. In Basic it reads as it does in the
// person's own file, "Sign-ups" and "Spend (£)", and not as the name made of
// it, "Sign_ups" and "Spend". Expert has the names, which its formulas use.

import type { Mode } from '../app/store.tsx';
import type { Variable } from '../engine/types.ts';

const letters = (text: string) => text.normalize('NFKD').toLowerCase().replace(/[^\p{L}\p{N}]+/gu, '');
/** Names stop at this many characters, or a little before; a longer heading goes on. */
const CUT_AT = 50;

export function headingOf(v: Pick<Variable, 'name' | 'label'>, mode: Mode | null): string {
  if (mode !== 'basic' || !v.label || v.label === v.name) return v.name;
  const [label, name] = [letters(v.label), letters(v.name)];
  return name !== '' && (label === name || (v.name.length >= CUT_AT && label.startsWith(name))) ? v.label.trim() : v.name;
}

/**
 * A variable in a list to choose from: "q1 (How old are you?)". Where the name
 * is only the heading with its signs taken out, "Price" from "Price (£)", the
 * heading says it all.
 */
export function inAList(v: Pick<Variable, 'name' | 'label'>): string {
  const label = v.label.trim();
  if (!label || label === v.name) return v.name;
  // A score is labelled "engagement (mean of 8 questions)" after its name.
  const madeOfIt = headingOf(v, 'basic') !== v.name || letters(label.replace(/ \([^()]*\)$/, '')) === letters(v.name);
  return madeOfIt ? label : `${v.name} (${label})`;
}
