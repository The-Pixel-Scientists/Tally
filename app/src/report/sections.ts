// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Sections of the Report (#93): a heading of the person's own and what
// follows it, up to the next heading. Moving one moves them all together.

import type { OutputItem } from '../engine/types.ts';

const isHeading = (item: OutputItem) => item.kind === 'heading';

/** Where each section starts and ends (end exclusive). Anything before the first heading is a section with no heading. */
export function sectionsOf(items: readonly OutputItem[]): { start: number; end: number }[] {
  const starts = items.flatMap((item, i) => (i === 0 || isHeading(item) ? [i] : []));
  return starts.map((start, k) => ({ start, end: starts[k + 1] ?? items.length }));
}

/** The order with the heading's section moved past the section before or after it, or null when it cannot move that way. */
export function movedSection(items: readonly OutputItem[], id: string, to: 'up' | 'down'): OutputItem[] | null {
  const at = items.findIndex((item) => item.id === id);
  if (at < 0 || !isHeading(items[at]!)) return null;
  const sections = sectionsOf(items);
  const k = sections.findIndex((s) => s.start === at);
  const other = to === 'up' ? k - 1 : k + 1;
  if (k < 0 || other < 0 || other >= sections.length) return null;
  const [a, b] = to === 'up' ? [sections[other]!, sections[k]!] : [sections[k]!, sections[other]!];
  return [...items.slice(0, a.start), ...items.slice(b.start, b.end), ...items.slice(a.start, a.end), ...items.slice(b.end)];
}
