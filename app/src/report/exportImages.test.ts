// SPDX-License-Identifier: AGPL-3.0-or-later
//
// In the desktop app the shell draws chart pictures with resvg (#90); the
// page's canvas is only the fallback.

import { beforeEach, describe, expect, it, vi } from 'vitest';

const shell = vi.hoisted(() => ({ desktop: true, native: vi.fn(async (_svg: string, _scale: number, _frame?: { width: number; height: number }) => 'iVBORw0KGgo=') }));
vi.mock('../shell/desktop.ts', () => ({ inDesktop: () => shell.desktop, svgToPngNative: shell.native }));

import { chartPicture, forSlides, overLines, svgToPng } from './exportImages.ts';

const SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"/>';

describe('chart pictures', () => {
  beforeEach(() => {
    shell.desktop = true;
    shell.native.mockClear();
    shell.native.mockImplementation(async () => 'iVBORw0KGgo=');
  });

  it('asks the shell for the picture at twice the size in the desktop app', async () => {
    await expect(svgToPng(SVG, 10, 10)).resolves.toBe('data:image/png;base64,iVBORw0KGgo=');
    expect(shell.native).toHaveBeenCalledWith(SVG, 2, undefined);
  });

  it('asks the shell for an exact frame for a slide or a social post', async () => {
    await svgToPng(SVG, 10, 10, { width: 1920, height: 1080 });
    expect(shell.native).toHaveBeenCalledWith(SVG, 2, { width: 1920, height: 1080 });
  });

  it("falls back to the page's canvas when the shell cannot draw it, and in a browser", async () => {
    shell.native.mockRejectedValueOnce(new Error('no resvg'));
    // jsdom has no image decoding, so reaching the canvas route shows as its error rather than the shell's.
    await expect(svgToPng(SVG, 10, 10)).rejects.not.toThrow('no resvg');
    shell.desktop = false;
    shell.native.mockClear();
    await expect(svgToPng(SVG, 10, 10)).rejects.toBeDefined();
    expect(shell.native).not.toHaveBeenCalled();
  });
});

describe('a tall chart on slides', () => {
  const heat = (rows: number) => ({ kind: 'heat' as const, title: 'Answers', rows: Array.from({ length: rows }, (_, i) => `r${i}`), cols: ['a', 'b'], values: Array.from({ length: rows }, (_, i) => [i, -i]), min: -rows, max: rows, decimals: 0 });

  it('goes over as many as it takes to be read, each in the colours of the whole', () => {
    const parts = forSlides(heat(30)) as ReturnType<typeof heat>[];
    expect(parts.map((p) => p.rows.length)).toEqual([10, 10, 10]);
    expect(parts.flatMap((p) => p.rows)).toEqual(heat(30).rows);
    expect(parts.flatMap((p) => p.values)).toEqual(heat(30).values);
    expect(parts.every((p) => p.min === -30 && p.max === 30)).toBe(true);
  });

  it('keeps its rows flat, or each part would be as small as the whole', () => {
    const [whole, part] = [chartPicture(heat(30))!, chartPicture(forSlides(heat(30))[0]!)!];
    expect(part.height).toBeLessThan(whole.height / 2);
  });

  it('stays whole when it fits, or is a square of correlations', () => {
    expect(forSlides(heat(16))).toHaveLength(1);
    expect(forSlides({ ...heat(30), marks: 'circles' })).toHaveLength(1);
  });
});

describe('words round a picture', () => {
  it('go over as many lines as they need, and a long word has one to itself', () => {
    expect(overLines('Height was higher for “New feed” than for “Old feed”', 480, 18)).toEqual(['Height was higher for “New feed” than for “Old', 'feed”']);
    expect(overLines('a Donaudampfschifffahrtsgesellschaft b', 60, 12)).toEqual(['a', 'Donaudampfschifffahrtsgesellschaft', 'b']);
    expect(overLines('', 480, 12)).toEqual([]);
  });
});
