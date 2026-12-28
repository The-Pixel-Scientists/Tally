// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A long name cut to fit. A survey export often has whole questions as column
// headings, and they differ only at the end: "…(before the workshop)" and
// "…(after the workshop)". Where a plain cut would lose or break the word that
// tells a name from another, the middle goes instead (issue #320). The engine
// cuts the labels in results the same way (cut_apart in procedures/__init__.py).

const gap = /[ _]/;

function wordStart(text: string, at: number): number {
  let i = Math.min(at, text.length - 1);
  while (i >= 0 && !gap.test(text[i]!)) i -= 1;
  return i + 1;
}

function wordEnd(text: string, start: number): number {
  let i = start;
  while (i < text.length && !gap.test(text[i]!)) i += 1;
  return i;
}

/** Words cut after a whole word, as the engine's cut_short does; one that is long itself is cut inside. */
function cutShort(text: string, limit: number): string {
  if (text.length <= limit) return text;
  const end = gap.test(text[limit - 1]!) ? limit - 1 : wordStart(text, limit - 2) - 1;
  return `${text.slice(0, end >= limit * 0.6 ? end : limit - 1).replace(/[\s_,;:([]+$/, '')}…`;
}

/** What a survey question opens with before it asks anything: "On a scale of 0 to 10, where 0 is never,". The same as the engine's. */
const BEFORE_IT_ASKS =
  /^((?:[a-z]{0,4}\d{1,3}[a-z]?[.:)]?\s+)?)(?:(?:please )?(?:on|using|from) a scale (?:of|from) \w+ ?(?:to|-|\u2013) ?\w+(?: \([^()]{1,80}\))?(?:,? (?:where|with) [^?]{1,120}?)?,(?= (?:how|what|to what|do|does|did|would|will|are|is|please|rate|overall|thinking|when|which)\b)|to what extent do you (?:dis)?agree(?: or disagree)?(?: that| with the following(?: statements?)?:))\s+(?=\S)/i;

/** A question without what it opens with, which says how to answer and not what is asked. */
function asAsked(text: string): string {
  const opening = BEFORE_IT_ASKS.exec(text);
  if (!opening) return text;
  const at = opening[0].length;
  return opening[1]! + text[at]!.toUpperCase() + text.slice(at + 1);
}

export function cutApart(given: string, beside: readonly string[], limit: number): string {
  if (given.length <= limit) return given;
  const bare = beside.map(asAsked);
  const [text, others] = bare.includes(asAsked(given)) ? [given, beside] : [asAsked(given), bare];
  if (text.length <= limit) return text;
  const plain = cutShort(text, limit);
  const starts = new Map<number, number>();
  let lost = false;
  for (const other of others) {
    let same = 0;
    while (same < text.length && text[same] === other[same]) same += 1;
    if (same === text.length) continue;
    const at = wordStart(text, same);
    starts.set(at, Math.max(starts.get(at) ?? 0, other.length));
    lost ||= Math.max(wordEnd(text, at), wordEnd(other, at)) > limit - 1;
  }
  if (!lost) return plain;
  const room = Math.max(Math.floor(limit / 3), 8);
  const end = wordStart(text, room - 1) - 1;
  let head = text.slice(0, end > 0 ? end : room);
  const apart = [...starts.keys()].filter((at) => at > head.length).sort((a, b) => a - b);
  if (!apart.length) return plain;
  const cut = text.includes(' ') ? '… ' : '…';
  const last = apart.at(-1)!;
  // As much of the beginning as fits, and the same amount for the longest of
  // those that begin alike, so that they differ only where they differ.
  const longest = Math.max(text.length, ...apart.map((at) => starts.get(at)!));
  const most = Math.min(limit - cut.length - (longest - apart[0]!), apart[0]! - 1);
  const further = most > head.length ? wordStart(text, most) - 1 : 0;
  if (further > head.length) head = text.slice(0, further);
  let whole = head + cut + text.slice(apart[0]);
  if (whole.length > limit && apart.length > 1) whole = [head, ...apart.slice(0, -1).map((at) => text.slice(at, wordEnd(text, at))), text.slice(last)].join(cut);
  return cutShort(whole, limit);
}
