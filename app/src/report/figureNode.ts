// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A figure quoted from a result, as one piece of a note being written
// (#94). The editor shows the figure as the result holds it now; the note
// keeps only its place, written {{figure:<place>}}.

import { Node, mergeAttributes } from '@tiptap/core';

import type { Figure } from './figures.ts';
import { FIGURE, figureToken } from './richText.ts';
import { t } from '../i18n/index.ts';

export interface FigureOptions {
  /** The figure at a place, as the results hold it now. */
  lookup: (ref: string) => Figure | null;
}

export const FigureNode = Node.create<FigureOptions>({
  name: 'figure',
  group: 'inline',
  inline: true,
  atom: true,
  selectable: true,

  addOptions() {
    return { lookup: () => null };
  },

  addAttributes() {
    return { ref: { default: '' } };
  },

  parseHTML() {
    return [{ tag: 'span[data-figure]', getAttrs: (el) => ({ ref: (el as HTMLElement).dataset.figure ?? '' }) }];
  },

  renderHTML({ node, HTMLAttributes }) {
    const found = this.options.lookup(node.attrs.ref as string);
    return [
      'span',
      mergeAttributes(HTMLAttributes, {
        'data-figure': node.attrs.ref,
        class: found ? 'tally-figure font-medium tabular-nums' : 'rounded-sm bg-warning-soft px-1',
        title: found ? found.about : t('The result this figure came from is no longer in the Report.'),
      }),
      found ? found.text : t('[figure no longer in the Report]'),
    ];
  },

  renderText({ node }) {
    return this.options.lookup(node.attrs.ref as string)?.text ?? '';
  },

  markdownTokenizer: {
    name: 'figure',
    level: 'inline',
    start: (src: string) => src.indexOf('{{figure:'),
    tokenize(src: string) {
      const m = FIGURE.exec(src);
      if (!m) return undefined;
      return { type: 'figure', raw: m[0], ref: m[1] };
    },
  },

  parseMarkdown(token) {
    return { type: 'figure', attrs: { ref: (token as unknown as { ref: string }).ref } };
  },

  renderMarkdown(node) {
    return figureToken(String(node.attrs?.ref ?? ''));
  },
});
