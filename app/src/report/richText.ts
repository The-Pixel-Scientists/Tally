// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A note's words, kept as a small piece of Markdown (#93): paragraphs,
// bulleted and numbered lists, bold, italic and links. The editor writes it;
// this reads it back for the page, and the engine reads the same subset for
// the exports (engine/tally_engine/export.py, note_blocks). Notes written
// before there was an editor are plain text and read as paragraphs, with
// their line breaks kept.

export interface Span {
  text: string;
  bold?: boolean;
  italic?: boolean;
  href?: string;
  /** A line break inside the paragraph or item. */
  br?: boolean;
  /** A figure quoted from a result (#94): its place, "<result id>/<block>/<row>/<column key>". */
  figure?: string;
}

/** How a figure is written into a note. The column key is URI-encoded, so the reference holds no braces or slashes of its own. */
export const FIGURE = /^\{\{figure:([0-9A-Za-z_-]+\/\d+\/\d+\/[^\s{}/]+)\}\}/;
export const figureRef = (result: string, block: number, row: number, column: string) => `${result}/${block}/${row}/${encodeURIComponent(column)}`;
export const figureToken = (ref: string) => `{{figure:${ref}}}`;

/** A figure's place, read from its reference. */
export function figurePlace(ref: string): { result: string; block: number; row: number; column: string } | null {
  const [result, block, row, column] = ref.split('/');
  if (!result || block === undefined || row === undefined || !column) return null;
  try {
    return { result, block: Number(block), row: Number(row), column: decodeURIComponent(column) };
  } catch {
    return null;
  }
}

export type NoteBlock = { kind: 'p'; spans: Span[] } | { kind: 'ul' | 'ol'; items: Span[][] };

const BULLET = /^\s*[-*+]\s+(.*)$/;
const NUMBER = /^\s*\d{1,3}[.)]\s+(.*)$/;
/** Only links a reader can safely follow. */
export const safeHref = (url: string) => (/^(https?:|mailto:)/i.test(url.trim()) ? url.trim() : undefined);

/** The note as blocks, in order. */
export function noteBlocks(text: string): NoteBlock[] {
  const blocks: NoteBlock[] = [];
  for (const chunk of text.replace(/\r\n?/g, '\n').split(/\n\s*\n/)) {
    const lines = chunk.split('\n').filter((l, i, all) => l.trim() || (i > 0 && i < all.length - 1));
    if (!lines.length) continue;
    let list: Extract<NoteBlock, { kind: 'ul' | 'ol' }> | null = null;
    let para: string[] = [];
    const flush = () => {
      if (para.length) blocks.push({ kind: 'p', spans: inline(para.join('\n')) });
      para = [];
    };
    for (const line of lines) {
      const bullet = BULLET.exec(line);
      const number = bullet ? null : NUMBER.exec(line);
      const kind = bullet ? 'ul' : number ? 'ol' : null;
      if (kind) {
        flush();
        if (!list || list.kind !== kind) {
          list = { kind, items: [] };
          blocks.push(list);
        }
        list.items.push(inline((bullet ?? number)![1]!));
      } else if (list && /^\s{2,}\S/.test(line)) {
        // A list item running on to the next line.
        const last = list.items[list.items.length - 1]!;
        last.push({ text: '', br: true }, ...inline(line.trim()));
      } else {
        list = null;
        para.push(line);
      }
    }
    flush();
  }
  return blocks;
}

/** Bold, italic, links and line breaks within a paragraph. */
export function inline(text: string): Span[] {
  const spans: Span[] = [];
  let bold = false;
  let italic = false;
  let buf = '';
  const push = (extra: Partial<Span> = {}) => {
    if (buf) spans.push({ text: buf, ...(bold ? { bold } : {}), ...(italic ? { italic } : {}), ...extra });
    buf = '';
  };
  for (let i = 0; i < text.length; i++) {
    const c = text[i]!;
    if (c === '\\' && i + 1 < text.length) {
      if (text[i + 1] === '\n') {
        push();
        spans.push({ text: '', br: true });
      } else buf += text[i + 1];
      i++;
    } else if (c === '\n') {
      push();
      spans.push({ text: '', br: true });
    } else if ((c === '*' || c === '_') && text[i + 1] === c) {
      push();
      bold = !bold;
      i++;
    } else if ((c === '*' || c === '_') && (italic || /\S/.test(text[i + 1] ?? ''))) {
      // An underscore inside a word is just an underscore.
      if (c === '_' && /\w/.test(text[i - 1] ?? '') && /\w/.test(text[i + 1] ?? '')) {
        buf += c;
        continue;
      }
      push();
      italic = !italic;
    } else if (c === '{' && FIGURE.test(text.slice(i))) {
      const m = FIGURE.exec(text.slice(i))!;
      push();
      spans.push({ text: '', figure: m[1]!, ...(bold ? { bold } : {}), ...(italic ? { italic } : {}) });
      i += m[0].length - 1;
    } else if (c === '[') {
      const link = /^\[([^\]]*)\]\(([^)\s]+)\)/.exec(text.slice(i));
      if (link) {
        push();
        const href = safeHref(link[2]!);
        buf = link[1]!.replace(/\\(.)/g, '$1');
        push(href ? { href } : {});
        i += link[0].length - 1;
      } else buf += c;
    } else buf += c;
  }
  push();
  // Trailing spaces before a break are Markdown's way of writing it, not words.
  return spans.map((s, k) => (spans[k + 1]?.br ? { ...s, text: s.text.replace(/ {2,}$/, '') } : s)).filter((s) => s.br || s.figure || s.text);
}

/** The note's words alone, for a title or a screen reader's summary, with each figure as `figure` gives it. */
export function plainNote(text: string, figure: (ref: string) => string = () => '…'): string {
  return noteBlocks(text)
    .map((b) => (b.kind === 'p' ? [b.spans] : b.items).map((spans) => spans.map((s) => (s.br ? ' ' : s.figure ? figure(s.figure) : s.text)).join('')).join('\n'))
    .join('\n\n');
}
