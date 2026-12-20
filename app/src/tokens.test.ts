// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The contrast tests from Fairfold's packages/ui/src/tokens.test.ts, carried
// over. Fairfold reads its pairs from its domain package, which Tally does not
// copy, so the same pairs are written out here. Tally's own chart tokens
// (tally.css) are checked too.

/// <reference types="node" />

import { readFileSync } from 'node:fs';
import { join } from 'node:path';

import { describe, expect, it } from 'vitest';

const read = (path: string) => readFileSync(join(import.meta.dirname, path), 'utf8');
const tokensCss = read('fairfold/tokens.css');
const stylesCss = read('fairfold/styles.css');
const tallyCss = read('tally.css');

const DARK = ":root[data-scheme='dark']";

function readColours(css: string): Map<string, string> {
  const colours = new Map<string, string>();
  for (const [, name, value] of css.matchAll(/--color-([a-z0-9-]+):\s*(#[0-9a-f]{6})\s*;/gi)) {
    if (name && value) colours.set(name, value.toLowerCase());
  }
  return colours;
}

const split = (css: string) => [css.slice(0, css.indexOf(DARK)), css.slice(css.indexOf(DARK))] as const;
const [fairLight, fairDark] = split(tokensCss);
const [tallyLight, tallyDark] = split(tallyCss);
const schemes = {
  light: new Map([...readColours(fairLight), ...readColours(tallyLight)]),
  dark: new Map([...readColours(fairDark), ...readColours(tallyDark)]),
};

function channel(value: number): number {
  const scaled = value / 255;
  return scaled <= 0.04045 ? scaled / 12.92 : ((scaled + 0.055) / 1.055) ** 2.4;
}

/** Relative luminance, WCAG 2.2 section 1.4.3. */
function luminance(hex: string): number {
  const value = Number.parseInt(hex.slice(1), 16);
  return 0.2126 * channel((value >> 16) & 255) + 0.7152 * channel((value >> 8) & 255) + 0.0722 * channel(value & 255);
}

export function contrast(foreground: string, background: string): number {
  const [lighter = 0, darker = 0] = [luminance(foreground), luminance(background)].sort((a, b) => b - a);
  return (lighter + 0.05) / (darker + 0.05);
}

function colour(scheme: keyof typeof schemes, name: string): string {
  const value = schemes[scheme].get(name);
  if (value === undefined) throw new Error(`There is no ${scheme} --color-${name} token.`);
  return value;
}

// Fairfold's pairs (packages/domain/src/platform/theme-tokens.ts, contrastPairs).
const surfaces = ['canvas', 'surface', 'sunken'];
const softs = ['accent-soft', 'danger-soft', 'success-soft', 'warning-soft', 'info-soft'];
const TEXT = 4.5;
const UI = 3;
const fairfoldPairs: [string, string[], number][] = [
  ['ink', [...surfaces, ...softs], TEXT],
  ['muted', [...surfaces, 'accent-soft'], TEXT],
  ['accent', [...surfaces, 'accent-soft'], TEXT],
  ['on-accent', ['accent', 'accent-hover'], TEXT],
  ['danger', [...surfaces, 'danger-soft'], TEXT],
  ['on-danger', ['danger', 'danger-hover'], TEXT],
  ['success', ['surface', 'success-soft'], TEXT],
  ['warning', ['surface', 'warning-soft'], TEXT],
  ['info', ['surface', 'info-soft'], TEXT],
  ['edge', surfaces, UI],
  ['focus', [...surfaces, ...softs], UI],
  ['accent', surfaces, UI],
  ['danger', surfaces, UI],
];

// Tally's own: a single-series bar is ink on the sheet, the diverging poles must show.
const tallyPairs: [string, string[], number][] = [
  ['mark', ['surface', 'canvas'], UI],
  ['diverge-low', ['surface'], UI],
  ['diverge-high', ['surface'], UI],
];

const expand = (list: [string, string[], number][]) =>
  (['light', 'dark'] as const).flatMap((scheme) =>
    list.flatMap(([fg, bgs, min]) => bgs.map((bg) => [scheme, fg, bg, min] as const)),
  );

describe('colour tokens', () => {
  it('gives every colour a value in each scheme', () => {
    expect([...schemes.dark.keys()].sort()).toEqual([...schemes.light.keys()].sort());
  });

  it.each(expand(fairfoldPairs))('%s: %s on %s reaches %s:1', (scheme, fg, bg, min) => {
    expect(contrast(colour(scheme, fg), colour(scheme, bg))).toBeGreaterThanOrEqual(min);
  });

  it.each(expand(tallyPairs))('%s: %s on %s reaches %s:1', (scheme, fg, bg, min) => {
    expect(contrast(colour(scheme, fg), colour(scheme, bg))).toBeGreaterThanOrEqual(min);
  });

  it('keeps every dark series colour at 3:1 or better on the dark sheet', () => {
    for (let i = 1; i <= 8; i++) expect(contrast(colour('dark', `series-${i}`), colour('dark', 'surface'))).toBeGreaterThanOrEqual(UI);
  });

  it('measures contrast the way WCAG does', () => {
    expect(contrast('#000000', '#ffffff')).toBeCloseTo(21, 5);
    expect(contrast('#777777', '#ffffff')).toBeCloseTo(4.48, 2);
  });
});

describe('colour schemes and motion', () => {
  it('gives the dark tokens and the dark colour scheme the same selector', () => {
    expect(stylesCss).toContain(`${DARK} {\n    color-scheme: dark;`);
    expect(tallyCss).toContain(`${DARK} {`);
  });

  it('keeps every control at least 24px tall in both densities', () => {
    const heights = [...tokensCss.matchAll(/--density-control-height:\s*([\d.]+)rem/g)].map((m) => Number(m[1]) * 16);
    expect(heights).toHaveLength(2);
    for (const height of heights) expect(height).toBeGreaterThanOrEqual(24);
  });

  it('turns motion off under prefers-reduced-motion', () => {
    expect(stylesCss).toMatch(/--motion-fast:\s*0ms/);
    expect(stylesCss).toMatch(/transition-duration:\s*0\.01ms/);
  });
});
