// SPDX-License-Identifier: AGPL-3.0-or-later
//
// In the desktop app the shell draws chart pictures with resvg (#90); the
// page's canvas is only the fallback.

import { beforeEach, describe, expect, it, vi } from 'vitest';

const shell = vi.hoisted(() => ({ desktop: true, native: vi.fn(async (_svg: string, _scale: number, _frame?: { width: number; height: number }) => 'iVBORw0KGgo=') }));
vi.mock('../shell/desktop.ts', () => ({ inDesktop: () => shell.desktop, svgToPngNative: shell.native }));

import { overLines, svgToPng } from './exportImages.ts';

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

describe('words round a picture', () => {
  it('go over as many lines as they need, and a long word has one to itself', () => {
    expect(overLines('Height was higher for “New feed” than for “Old feed”', 480, 18)).toEqual(['Height was higher for “New feed” than for “Old', 'feed”']);
    expect(overLines('a Donaudampfschifffahrtsgesellschaft b', 60, 12)).toEqual(['a', 'Donaudampfschifffahrtsgesellschaft', 'b']);
    expect(overLines('', 480, 12)).toEqual([]);
  });
});
