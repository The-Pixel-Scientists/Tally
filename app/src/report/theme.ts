// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Report themes (#102). A theme is a small JSON file of colours, type and a
// logo; Fairfold is the one that ships, and an organisation's brand is added
// as a file, without code. Every theme is checked in light and dark before
// it is kept: words must reach 4.5 to 1 against the paper, chart marks 3 to 1
// (WCAG 1.4.3 and 1.4.11). The file's format is in docs/THEMES.md.
//
// The chosen theme colours every chart picture an export draws and goes to
// the engine with the download, which sets the words' colours, type and logo
// in Word, slides and the web page; the shell sets them in the PDF (#335).
//
// A file's report keeps the theme chosen for it, and its project carries it,
// so it opens in the same theme on another computer (#98).

import { useSyncExternalStore } from 'react';
import type { ChartTheme } from '@tally/charts';

import type { EngineTheme } from '../engine/client.ts';
import type { DataFile } from '../engine/types.ts';
import { schemeTheme, svgToPng } from './exportImages.ts';

export interface ThemeScheme {
  ink: string;
  muted: string;
  grid: string;
  paper: string;
  accent: string;
  mark: string;
  series: string[];
  diverge: [string, string, string];
}

export interface ReportTheme {
  name: string;
  light: ThemeScheme;
  dark: ThemeScheme;
  type?: { body?: string; headings?: string };
  logo?: { light: string; dark?: string; alt: string };
}

export const FAIRFOLD = 'Fairfold';
const SERIES = 8;
const HEX = /^#[0-9a-f]{6}$/i;
const FONT = /^[A-Za-z0-9][A-Za-z0-9 -]{0,59}$/;
const LOGO_SIZE = 200_000;

function channel(c: number): number {
  const v = c / 255;
  return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
}

const rgb = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)) as [number, number, number];

function luminance(hex: string): number {
  const [r, g, b] = rgb(hex).map(channel) as [number, number, number];
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

/** The WCAG contrast ratio between two colours, from 1 to 21. */
export function contrast(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x) as [number, number];
  return (hi + 0.05) / (lo + 0.05);
}

/** How far apart two colours look, as OKLab distance times 100. Below 15 most readers cannot tell them apart at a glance. */
export function apart(a: string, b: string): number {
  const lab = (hex: string) => {
    const [r, g, b] = rgb(hex).map(channel) as [number, number, number];
    const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
    const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
    const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
    return [0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s, 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s, 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s];
  };
  const [x, y] = [lab(a), lab(b)];
  return 100 * Math.hypot(x[0]! - y[0]!, x[1]! - y[1]!, x[2]! - y[2]!);
}

/** A logo that runs nothing and loads nothing from elsewhere. It is only ever shown as a picture, which runs nothing anyway. */
export function safeSvg(svg: string): boolean {
  const s = svg.toLowerCase();
  if (svg.length > LOGO_SIZE || !s.includes('<svg')) return false;
  if (/<script|<foreignobject|javascript:|\son[a-z]+\s*=|<!entity|<iframe|<object|<embed/.test(s)) return false;
  for (const [, ref] of s.matchAll(/(?:href|src)\s*=\s*["']([^"']*)/g)) if (!(ref!.startsWith('#') || ref!.startsWith('data:image/'))) return false;
  return !s.replace(/\s/g, '').includes('url(http') && !s.includes('@import');
}

export interface ThemeCheck {
  theme?: ReportTheme;
  /** Why the theme cannot be used. */
  problems: string[];
  /** What the theme can be used with, but a reader may struggle with. */
  warnings: string[];
  /** The file is something else altogether, so there are no colours to talk about. */
  other?: boolean;
}

/** Reads and checks a theme file. A theme with any problem is not kept. */
export function readTheme(text: string): ThemeCheck {
  const problems: string[] = [];
  const warnings: string[] = [];
  let sent: Record<string, unknown>;
  try {
    sent = JSON.parse(text) as Record<string, unknown>;
  } catch {
    return { problems: ['This is not a theme file.'], warnings, other: true };
  }
  if (!sent || typeof sent !== 'object' || sent['tally_theme'] !== 1) return { problems: ['This is not a theme file.'], warnings, other: true };
  const name = typeof sent['name'] === 'string' ? sent['name'].trim().slice(0, 60) : '';
  if (!name) problems.push('The theme needs a name.');
  else if (name.toLowerCase() === FAIRFOLD.toLowerCase()) problems.push('Fairfold is the theme Tally ships with; give this one a name of its own.');

  const scheme = (key: 'light' | 'dark'): ThemeScheme | undefined => {
    const given = sent[key] as Record<string, unknown> | undefined;
    if (!given || typeof given !== 'object') {
      problems.push(`The theme has no ${key} colours.`);
      return undefined;
    }
    const colour = (field: string, label: string): string => {
      const v = given[field];
      if (typeof v === 'string' && HEX.test(v)) return v.toLowerCase();
      problems.push(`${label} in the ${key} colours must be a colour written as #rrggbb.`);
      return '#000000';
    };
    const list = (field: string, length: number, label: string): string[] => {
      const v = given[field];
      if (!Array.isArray(v) || v.length !== length) {
        problems.push(`${label} in the ${key} colours must be a list of ${length} colours.`);
        return Array.from({ length }, () => '#000000');
      }
      return v.map((c, i) => {
        if (typeof c === 'string' && HEX.test(c)) return c.toLowerCase();
        problems.push(`${label} ${i + 1} in the ${key} colours must be written as #rrggbb.`);
        return '#000000';
      });
    };
    const out: ThemeScheme = {
      ink: colour('ink', 'Text (ink)'),
      muted: colour('muted', 'Quieter text (muted)'),
      grid: colour('grid', 'Grid lines (grid)'),
      paper: colour('paper', 'The paper'),
      accent: colour('accent', 'Links and headings (accent)'),
      mark: colour('mark', 'A single series (mark)'),
      series: list('series', SERIES, 'Series'),
      diverge: list('diverge', 3, 'The diverging scale') as [string, string, string],
    };
    const words: [keyof ThemeScheme, string][] = [['ink', 'Text'], ['muted', 'Quieter text'], ['accent', 'Links and headings']];
    for (const [field, label] of words) {
      const ratio = contrast(out[field] as string, out.paper);
      if (ratio < 4.5) problems.push(`${label} in the ${key} colours has a contrast of ${ratio.toFixed(1)} to 1 with the paper; words need at least 4.5 to 1.`);
    }
    const marks: [string, string][] = [
      ['A single series', out.mark],
      ...out.series.map((c, i): [string, string] => [`Series ${i + 1}`, c]),
      ['The low end of the diverging scale', out.diverge[0]],
      ['The high end of the diverging scale', out.diverge[2]],
    ];
    for (const [label, c] of marks) {
      const ratio = contrast(c, out.paper);
      if (ratio < 3) problems.push(`${label} in the ${key} colours has a contrast of ${ratio.toFixed(1)} to 1 with the paper; chart marks need at least 3 to 1.`);
    }
    for (let i = 1; i < out.series.length; i++) {
      if (apart(out.series[i - 1]!, out.series[i]!) < 15) warnings.push(`Series ${i} and ${i + 1} in the ${key} colours look alike; charts that use both will be hard to read.`);
    }
    return out;
  };
  const light = scheme('light');
  const dark = scheme('dark');

  const theme: Partial<ReportTheme> = { name, light, dark };
  const kind = sent['type'] as Record<string, unknown> | undefined;
  if (kind && typeof kind === 'object') {
    const type: ReportTheme['type'] = {};
    for (const field of ['body', 'headings'] as const) {
      const v = kind[field];
      if (v === undefined) continue;
      if (typeof v === 'string' && FONT.test(v.trim())) type[field] = v.trim();
      else problems.push(`The ${field} typeface must be a font's name, such as "Source Sans 3".`);
    }
    if (type.body || type.headings) theme.type = type;
  }
  const logo = sent['logo'] as Record<string, unknown> | undefined;
  if (logo !== undefined) {
    if (!logo || typeof logo !== 'object' || typeof logo['light'] !== 'string') problems.push('The logo needs its picture as SVG text under "light".');
    else {
      const dark = logo['dark'];
      if (!safeSvg(logo['light']) || (dark !== undefined && (typeof dark !== 'string' || !safeSvg(dark)))) problems.push('The logo must be a plain SVG picture under 200 kB: no scripts, and nothing loaded from elsewhere.');
      const alt = typeof logo['alt'] === 'string' ? logo['alt'].trim() : '';
      if (!alt) problems.push('The logo needs alternative text under "alt", such as the organisation\'s name.');
      theme.logo = { light: logo['light'], ...(typeof dark === 'string' ? { dark } : {}), alt: alt.slice(0, 200) };
    }
  }
  return problems.length ? { problems, warnings } : { theme: theme as ReportTheme, problems, warnings };
}

/** The chart colours of one of a theme's schemes. */
export function chartThemeOf(scheme: ThemeScheme): ChartTheme {
  return { series: scheme.series, mark: scheme.mark, ink: scheme.ink, muted: scheme.muted, grid: scheme.grid, surface: scheme.paper, diverge: scheme.diverge };
}

/** What an export draws its charts with: the theme's colours, or Fairfold's from the page's tokens. */
export interface ExportLook {
  light: ChartTheme;
  dark: ChartTheme;
  /** The paper each picture is drawn on. */
  lightPaper: string;
  darkPaper: string;
  /** Sent to the engine with a download; absent for Fairfold. */
  theme?: ReportTheme;
  /** The file reads as Basic's page does: the answer in everyday words, then the chart, then the figures. */
  basic?: boolean;
}

export function exportLook(theme: ReportTheme | undefined): ExportLook {
  if (!theme) {
    const dark = schemeTheme('dark');
    return { light: schemeTheme('light'), dark, lightPaper: '#ffffff', darkPaper: dark.surface };
  }
  return { light: chartThemeOf(theme.light), dark: chartThemeOf(theme.dark), lightPaper: theme.light.paper, darkPaper: theme.dark.paper, theme };
}

/** The logo as a PNG data URL about 96 pixels tall, for Word, which does not take SVG everywhere. Undefined when it cannot be drawn. */
async function logoPng(svg: string): Promise<string | undefined> {
  try {
    const doc = new DOMParser().parseFromString(svg, 'image/svg+xml');
    const root = doc.documentElement;
    if (root.nodeName !== 'svg') return undefined;
    const box = (root.getAttribute('viewBox') ?? '').split(/[\s,]+/).map(Number);
    const w0 = Number.parseFloat(root.getAttribute('width') ?? '') || box[2] || 300;
    const h0 = Number.parseFloat(root.getAttribute('height') ?? '') || box[3] || 150;
    const height = 96;
    const width = Math.max(1, Math.round((w0 / h0) * height));
    if (!root.getAttribute('viewBox')) root.setAttribute('viewBox', `0 0 ${w0} ${h0}`);
    root.setAttribute('width', String(width));
    root.setAttribute('height', String(height));
    return await svgToPng(new XMLSerializer().serializeToString(root), width, height);
  } catch {
    return undefined;
  }
}

/** What the PDF takes of a theme: its light colours, type and logo, as the shell's export_pdf reads them. */
export interface PdfTheme {
  ink: string;
  muted: string;
  grid: string;
  paper: string;
  accent: string;
  body?: string;
  headings?: string;
  logo?: { svg: string; alt: string };
}

export function pdfTheme(theme: ReportTheme): PdfTheme {
  const { ink, muted, grid, paper, accent } = theme.light;
  return { ink, muted, grid, paper, accent, ...theme.type, ...(theme.logo ? { logo: { svg: theme.logo.light, alt: theme.logo.alt } } : {}) };
}

/** The theme as a download, or a file to keep it, sends it to the engine. */
export async function engineTheme(theme: ReportTheme): Promise<EngineTheme> {
  const png = theme.logo ? await logoPng(theme.logo.light) : undefined;
  return {
    name: theme.name,
    light: theme.light,
    dark: theme.dark,
    ...(theme.type ? { type: theme.type } : {}),
    ...(theme.logo ? { logo: { ...theme.logo, ...(png ? { png } : {}) } } : {}),
  };
}

// ---------------------------------------------------------------- kept themes

const KEY = 'tally.themes';

interface Kept {
  chosen?: string;
  themes?: ReportTheme[];
}

let kept: Kept = load();
const listeners = new Set<() => void>();

function load(): Kept {
  try {
    const raw = JSON.parse(localStorage.getItem(KEY) ?? '{}') as Kept;
    // Kept themes are checked again, so a hand-edited store cannot slip one through.
    const themes = (raw.themes ?? []).flatMap((t) => readTheme(JSON.stringify({ tally_theme: 1, ...t })).theme ?? []);
    return { chosen: themes.some((t) => t.name === raw.chosen) ? raw.chosen : undefined, themes };
  } catch {
    return {};
  }
}

function save(next: Kept) {
  kept = next;
  try {
    localStorage.setItem(KEY, JSON.stringify(next));
  } catch {
    // Full or blocked storage: the choice lasts until the app closes.
  }
  for (const listener of listeners) listener();
}

/** Reads the store again, for tests. */
export function reloadThemes() {
  kept = load();
  for (const listener of listeners) listener();
}

export interface Themes {
  themes: ReportTheme[];
  /** The theme downloads use; undefined is Fairfold. */
  chosen?: ReportTheme;
}

let snapshot: Themes | undefined;
let snapshotOf: Kept | undefined;

function current(): Themes {
  if (snapshotOf !== kept || !snapshot) {
    snapshotOf = kept;
    const themes = kept.themes ?? [];
    snapshot = { themes, chosen: themes.find((t) => t.name === kept.chosen) };
  }
  return snapshot;
}

/** The theme a file's report keeps, checked again as a theme file is; undefined when it has none or it fails. */
export function keptTheme(file: DataFile | null): ReportTheme | undefined {
  const kept = file?.report?.theme;
  return kept ? readTheme(JSON.stringify({ tally_theme: 1, ...kept })).theme : undefined;
}

const sameLook = (a: ReportTheme, b: ReportTheme) => JSON.stringify({ ...a, name: '' }) === JSON.stringify({ ...b, name: '' });

/**
 * A report's own theme among those on this computer: the same one, or, where
 * another of its name is here already, itself under a name of its own, such
 * as "Harbour (2)", so neither takes the other's place.
 */
function besideKept(own: ReportTheme, themes: ReportTheme[]): ReportTheme {
  for (let n = 1; ; n++) {
    const name = n === 1 ? own.name : `${own.name.slice(0, 54)} (${n})`;
    const there = themes.find((theme) => theme.name === name);
    if (!there) return { ...own, name };
    if (sameLook(there, own)) return there;
  }
}

/**
 * The themes to choose from for an open file, and the one its report has: the
 * one chosen for it (Fairfold too), else the last one chosen on this computer.
 * A project saved with no theme was saved in Fairfold, and stays in it.
 */
export function themesFor(file: DataFile | null, { themes, chosen }: Themes): Themes {
  const own = keptTheme(file);
  if (own) {
    const mine = besideKept(own, themes);
    return { themes: themes.includes(mine) ? themes : [...themes, mine], chosen: mine };
  }
  return { themes, chosen: file?.project || file?.report ? undefined : chosen };
}

export function useThemes(): Themes {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    current,
    current,
  );
}

export const chosenTheme = (): ReportTheme | undefined => current().chosen;

/** Keeps a checked theme and chooses it. A theme of the same name is replaced. */
export function addTheme(theme: ReportTheme) {
  const themes = (kept.themes ?? []).filter((t) => t.name !== theme.name);
  save({ chosen: theme.name, themes: [...themes, theme] });
}

/** Keeps a checked theme on this computer without choosing it, unless it is here already (themesFor gives it a name no other has). */
export function keepTheme(theme: ReportTheme) {
  if (!(kept.themes ?? []).some((t) => t.name === theme.name)) save({ ...kept, themes: [...(kept.themes ?? []), theme] });
}

export function chooseTheme(name: string | undefined) {
  save({ ...kept, chosen: name });
}

export function removeTheme(name: string) {
  save({ chosen: kept.chosen === name ? undefined : kept.chosen, themes: (kept.themes ?? []).filter((t) => t.name !== name) });
}
