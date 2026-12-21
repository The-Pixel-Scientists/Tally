// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Reading a note's Markdown back (#93), and notes from before the editor.

import { describe, expect, it } from 'vitest';

import { figurePlace, figureRef, inline, noteBlocks, plainNote } from './richText.ts';

describe('notes', () => {
  it('reads paragraphs, lists, bold, italic and links', () => {
    expect(noteBlocks('Men worry **less**, *a little*.\n\n- North\n- South [map](https://example.org)\n\n1. first\n2. second')).toEqual([
      { kind: 'p', spans: [{ text: 'Men worry ' }, { text: 'less', bold: true }, { text: ', ' }, { text: 'a little', italic: true }, { text: '.' }] },
      { kind: 'ul', items: [[{ text: 'North' }], [{ text: 'South ' }, { text: 'map', href: 'https://example.org' }]] },
      { kind: 'ol', items: [[{ text: 'first' }], [{ text: 'second' }]] },
    ]);
  });

  it('keeps the line breaks and odd characters of a plain note', () => {
    expect(noteBlocks('First line\nsecond line')).toEqual([{ kind: 'p', spans: [{ text: 'First line' }, { text: '', br: true }, { text: 'second line' }] }]);
    expect(inline('2 \\* 3 = 6 and snake_case_name')).toEqual([{ text: '2 * 3 = 6 and snake_case_name' }]);
  });

  it('never makes a link a reader could be harmed by following', () => {
    expect(inline('[click](javascript:alert(1))')).toEqual([{ text: 'click' }, { text: ')' }]);
    expect(inline('[mail](mailto:a@b.org)')).toEqual([{ text: 'mail', href: 'mailto:a@b.org' }]);
  });

  it('gives the words alone', () => {
    expect(plainNote('**Bold** words\n\n- one\n- two')).toBe('Bold words\n\none\ntwo');
  });

  it('reads a figure by its place, and nothing that only looks like one (#94)', () => {
    const ref = figureRef('a1b2c3', 2, 0, 'mean diff');
    expect(ref).toBe('a1b2c3/2/0/mean%20diff');
    expect(figurePlace(ref)).toEqual({ result: 'a1b2c3', block: 2, row: 0, column: 'mean diff' });
    expect(inline(`Up by {{figure:${ref}}} points.`)).toEqual([{ text: 'Up by ' }, { text: '', figure: ref }, { text: ' points.' }]);
    expect(inline('{{figure:}} and {{figure:a/b}}')).toEqual([{ text: '{{figure:}} and {{figure:a/b}}' }]);
    expect(plainNote(`Up by {{figure:${ref}}}.`, () => '2.5')).toBe('Up by 2.5.');
  });
});
