// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Answers to put together: which go under which name, and those ticked now.

export type Answer = string | number;
export interface Merging {
  /** No name: left out. */
  to: { from: Answer[]; name: string }[];
  ticked: Answer[];
  call: string;
}

export function mergingOf(kept: string): Merging {
  try {
    const held = JSON.parse(kept) as Merging;
    if (Array.isArray(held.to)) return held;
  } catch {
    /* nothing chosen yet */
  }
  return { to: [], ticked: [], call: '' };
}

/** The ticked answers under a name, and out of any they were under. */
export function putTogether(m: Merging, name: string): Merging {
  const called = name.trim();
  const others = m.to.map((g) => ({ ...g, from: g.from.filter((a) => !m.ticked.includes(a)) })).filter((g) => g.from.length);
  const there = others.find((g) => g.name === called);
  return { to: there ? others.map((g) => (g === there ? { ...g, from: [...g.from, ...m.ticked] } : g)) : [...others, { from: m.ticked, name: called }], ticked: [], call: '' };
}

/** One answer back as it was. */
export const backAsItWas = (m: Merging, answer: Answer): Merging => ({ ...m, to: m.to.map((g) => ({ ...g, from: g.from.filter((a) => a !== answer) })).filter((g) => g.from.length) });

/** What is sent: a name typed for answers still ticked counts, without the button being pressed first. */
export const settled = (m: Merging): Merging['to'] => (m.ticked.length && m.call.trim() ? putTogether(m, m.call) : m).to;
