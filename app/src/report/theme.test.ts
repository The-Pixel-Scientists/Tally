// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Theme files (#102): read, checked in light and dark, kept.

import { readFileSync } from 'node:fs';
import { join } from 'node:path';

import { beforeEach, describe, expect, it } from 'vitest';

import { addTheme, apart, chosenTheme, chooseTheme, contrast, engineTheme, keepTheme, keptTheme, pdfTheme, readTheme, reloadThemes, removeTheme, safeSvg, themesFor, type ReportTheme } from './theme.ts';
import type { DataFile } from '../engine/types.ts';

const scheme = (paper: string, ink: string, series: string[]) => ({
  ink,
  muted: ink,
  grid: '#cccccc',
  paper,
  accent: ink,
  mark: ink,
  series,
  diverge: [series[0], '#888888', series[1]],
});
const LIGHT = ['#1f5fa8', '#b8430b', '#2f7d32', '#7b3fa0', '#9c6b00', '#00727a', '#a3214b', '#4c5a6b'];
const DARK = ['#6ea8f0', '#f4955a', '#7cc97f', '#c79af0', '#e5b84a', '#4fc9d1', '#f07aa0', '#a9b6c6'];
const ACME = {
  tally_theme: 1,
  name: 'Acme',
  light: scheme('#ffffff', '#14213d', LIGHT),
  dark: scheme('#10141c', '#f1f5f9', DARK),
  type: { body: 'Source Sans 3' },
  logo: { light: '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 10"><rect width="20" height="10"/></svg>', alt: 'Acme Ltd' },
};

describe('theme files', () => {
  beforeEach(() => {
    localStorage.clear();
    reloadThemes();
  });

  it('measures contrast and difference as WCAG and OKLab do', () => {
    expect(contrast('#000000', '#ffffff')).toBeCloseTo(21, 5);
    expect(contrast('#777777', '#ffffff')).toBeCloseTo(4.48, 2);
    expect(apart('#ff0000', '#ff0000')).toBe(0);
    expect(apart('#000000', '#ffffff')).toBeCloseTo(100, 0);
  });

  it('passes the example in docs/themes, with no caution', () => {
    const check = readTheme(readFileSync(join(import.meta.dirname, '../../../docs/themes/example.json'), 'utf8'));
    expect([...check.problems, ...check.warnings]).toEqual([]);
  });

  it('reads a good theme', () => {
    const check = readTheme(JSON.stringify(ACME));
    expect(check.problems).toEqual([]);
    expect(check.theme?.name).toBe('Acme');
    expect(check.theme?.type).toEqual({ body: 'Source Sans 3' });
  });

  it('refuses words and marks too faint to read, in either scheme, saying which', () => {
    const faint = { ...ACME, dark: { ...ACME.dark, muted: '#3a4150', series: [...DARK.slice(0, 7), '#1c2230'] } };
    const check = readTheme(JSON.stringify(faint));
    expect(check.theme).toBeUndefined();
    expect(check.problems.join('\n')).toMatch(/Quieter text in the dark colours has a contrast of 1\.\d to 1 with the paper; words need at least 4\.5 to 1/);
    expect(check.problems.join('\n')).toMatch(/Series 8 in the dark colours .* chart marks need at least 3 to 1/);
  });

  it('refuses what is not a theme, a missing colour, a short series list and the name Fairfold', () => {
    expect(readTheme('nope').problems).toEqual(['This is not a theme file: it is not JSON.']);
    expect(readTheme('{"name": "x"}').problems[0]).toMatch(/tally_theme/);
    const check = readTheme(JSON.stringify({ ...ACME, name: 'fairfold', light: { ...ACME.light, ink: 'navy', series: LIGHT.slice(0, 4) } }));
    expect(check.problems).toEqual(expect.arrayContaining([expect.stringMatching(/Fairfold is the theme Tally ships with/), 'Text (ink) in the light colours must be a colour written as #rrggbb.', 'Series in the light colours must be a list of 8 colours.']));
  });

  it('warns of series that look alike, and keeps the theme', () => {
    const close = readTheme(JSON.stringify({ ...ACME, light: { ...ACME.light, series: ['#1f5fa8', '#2062aa', ...LIGHT.slice(2)] } }));
    expect(close.theme).toBeDefined();
    expect(close.warnings).toEqual(['Series 1 and 2 in the light colours look alike; charts that use both will be hard to read.']);
  });

  it('refuses a logo that runs or reaches out, or has no alternative text, and a font that is not a name', () => {
    for (const svg of ['<svg onload="x()"/>', '<svg><script/></svg>', '<svg><image href="https://x.test/a.png"/></svg>', '<svg style="background:url(http://x.test)"/>']) expect(safeSvg(svg)).toBe(false);
    expect(safeSvg('<svg><use href="#a"/></svg>')).toBe(true);
    const check = readTheme(JSON.stringify({ ...ACME, type: { body: 'x;}body{' }, logo: { light: '<svg><script/></svg>', alt: '' } }));
    expect(check.problems).toEqual(expect.arrayContaining([expect.stringMatching(/body typeface/), expect.stringMatching(/plain SVG picture/), expect.stringMatching(/alternative text/)]));
  });

  it('keeps added themes, chooses the newest, and falls back to Fairfold when it is removed', () => {
    addTheme(readTheme(JSON.stringify(ACME)).theme!);
    reloadThemes();
    expect(chosenTheme()?.name).toBe('Acme');
    chooseTheme(undefined);
    expect(chosenTheme()).toBeUndefined();
    chooseTheme('Acme');
    removeTheme('Acme');
    reloadThemes();
    expect(chosenTheme()).toBeUndefined();
  });

  it('gives a report its own theme before the one chosen on this computer (#98)', () => {
    const acme = readTheme(JSON.stringify(ACME)).theme!;
    const mine = { ...acme, name: 'Mine' };
    const here = { themes: [mine], chosen: mine };
    const file = (more: object) => ({ id: 'f', name: 'study', ...more }) as unknown as DataFile;
    const { name, light, dark, type, logo } = acme;
    // One opened from a project that carries a theme this computer has never seen.
    const came = themesFor(file({ project: { path: 'a.tally' }, report: { theme: { name, light, dark, type, logo } } }), here);
    expect(came.chosen?.name).toBe('Acme');
    expect(came.themes.map((t) => t.name)).toEqual(['Mine', 'Acme']);
    // A new file starts in the last one chosen; a project saved with none stays in Fairfold.
    expect(themesFor(file({}), here).chosen?.name).toBe('Mine');
    expect(themesFor(file({ project: { path: 'a.tally' } }), here).chosen).toBeUndefined();
    // Fairfold chosen for a new file is a choice, whatever is chosen for another later.
    expect(themesFor(file({ report: { theme: null } }), here).chosen).toBeUndefined();
    // One that no longer passes the checks is not used.
    expect(keptTheme(file({ report: { theme: { name, light: { ...light, ink: '#eeeeee' }, dark } } }))).toBeUndefined();
  });

  it("keeps a project's theme beside a different one of the same name on this computer", () => {
    const local = readTheme(JSON.stringify(ACME)).theme!;
    const newer: ReportTheme = { ...local, light: { ...local.light, accent: '#5b1d7a' } };
    const file = { id: 'f', project: { path: 'a.tally' }, report: { theme: newer } } as unknown as DataFile;
    addTheme(local);
    const came = themesFor(file, { themes: [local] });
    expect(came.themes.map((t) => [t.name, t.light.accent])).toEqual([['Acme', '#14213d'], ['Acme (2)', '#5b1d7a']]);
    expect(came.chosen?.name).toBe('Acme (2)');
    // Kept when another is chosen, once, and recognised the next time the project is opened.
    keepTheme(came.chosen!);
    keepTheme(came.chosen!);
    reloadThemes();
    const next = themesFor(file, { themes: JSON.parse(localStorage.getItem('tally.themes')!).themes });
    expect(next.themes.map((t) => t.name)).toEqual(['Acme', 'Acme (2)']);
    expect(next.chosen?.light.accent).toBe('#5b1d7a');
    // The same theme is one theme.
    expect(themesFor({ ...file, report: { theme: local } } as DataFile, { themes: [local] }).themes).toEqual([local]);
  });

  it('sends the engine both schemes, the type and the logo, and the PDF the light one', async () => {
    const theme = readTheme(JSON.stringify(ACME)).theme!;
    const sent = await engineTheme(theme);
    expect(sent.light).toEqual({ ink: '#14213d', muted: '#14213d', grid: '#cccccc', paper: '#ffffff', accent: '#14213d', mark: '#14213d', series: LIGHT, diverge: [LIGHT[0], '#888888', LIGHT[1]] });
    expect(pdfTheme(theme)).toEqual({ ink: '#14213d', muted: '#14213d', grid: '#cccccc', paper: '#ffffff', accent: '#14213d', body: 'Source Sans 3', logo: { svg: ACME.logo.light, alt: 'Acme Ltd' } });
    expect(sent.logo?.alt).toBe('Acme Ltd');
    expect(sent.type).toEqual({ body: 'Source Sans 3' });
  });
});
