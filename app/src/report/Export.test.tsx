// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Downloading the report: the chart pictures it sends, and where the file goes.

import { drawChart } from '@tally/charts';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';

import recording from '../../fixtures/recorded-engine.json';
import { App } from '../app/App.tsx';
import { recordedEngine } from '../engine/recorded.ts';
import type { Recording } from '../engine/recorded.ts';
import type { Chart } from '../engine/types.ts';
import { chartSvg, lightTheme, schemeTheme } from './exportImages.ts';
import { reloadThemes } from './theme.ts';

vi.mock('./exportImages.ts', async (original) => ({ ...(await original<typeof import('./exportImages.ts')>()), chartImages: vi.fn(async () => ({ 'r1/2': 'data:image/png;base64,AAAA' })) }));

beforeAll(() => {
  globalThis.ResizeObserver ??= class {
    observe() {}
    unobserve() {}
    disconnect() {}
  } as unknown as typeof ResizeObserver;
  window.matchMedia ??= vi.fn().mockReturnValue({ matches: false, addEventListener() {}, removeEventListener() {} });
  Element.prototype.scrollIntoView ??= () => {};
  Element.prototype.scrollTo ??= () => {};
});
beforeEach(() => {
  localStorage.clear();
  localStorage.setItem('tally.mode', 'expert');
  reloadThemes();
});

const SERIES = ['#1f5fa8', '#b8430b', '#2f7d32', '#7b3fa0', '#9c6b00', '#00727a', '#a3214b', '#4c5a6b'];
const DARK_SERIES = ['#6ea8f0', '#f4955a', '#7cc97f', '#c79af0', '#e5b84a', '#4fc9d1', '#f07aa0', '#a9b6c6'];
const scheme = (paper: string, ink: string, series: string[], mark: string) => ({ ink, muted: ink, grid: '#cccccc', paper, accent: ink, mark, series, diverge: [series[0], '#888888', series[1]] });
const ACME = JSON.stringify({ tally_theme: 1, name: 'Acme', light: scheme('#fffdf7', '#14213d', SERIES, '#0b5d1e'), dark: scheme('#10141c', '#f1f5f9', DARK_SERIES, '#7bd88f') });

describe('Chart pictures', () => {
  it('draws the legend into the picture, above the chart, on white', () => {
    const theme = lightTheme();
    const chart: Chart = { kind: 'bar', title: 'Region by gender', x_label: '', y_label: '%', categories: ['North', 'South'], series: [{ name: 'Men', values: [40, 60] }, { name: 'Women', values: [55, 45] }] } as unknown as Chart;
    const drawn = drawChart(chart, { theme, width: 720 });
    expect(drawn.svg).toBeTruthy();
    const text = chartSvg(drawn.svg as SVGSVGElement, drawn.legend, theme);
    const doc = new DOMParser().parseFromString(text, 'image/svg+xml');
    const root = doc.documentElement;
    expect(root.namespaceURI).toBe('http://www.w3.org/2000/svg');
    expect(root.querySelector(':scope > rect')?.getAttribute('fill')).toBe('#ffffff');
    expect([...root.querySelectorAll(':scope > text')].map((t) => t.textContent)).toEqual(['Men', 'Women']);
    expect(Number(root.querySelector(':scope > svg')?.getAttribute('y'))).toBeGreaterThan(0);
  });

  it('reads the light colours while the page is dark, and leaves it dark', () => {
    document.documentElement.setAttribute('data-scheme', 'dark');
    lightTheme();
    expect(document.documentElement.getAttribute('data-scheme')).toBe('dark');
    document.documentElement.removeAttribute('data-scheme');
    schemeTheme('dark');
    expect(document.documentElement.hasAttribute('data-scheme')).toBe(false);
  });
});

describe('Download', () => {
  it('asks the engine for a Word document with the chart pictures and downloads it in a browser', async () => {
    const user = userEvent.setup();
    const engine = recordedEngine(recording as unknown as Recording);
    const made = vi.spyOn(engine, 'exportOutput').mockResolvedValue(new Blob(['docx'], { type: 'application/octet-stream' }));
    const clicked = vi.fn();
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
      clicked(this.download);
    });
    vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:x');
    vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {});
    render(<App engine={engine} />);
    await screen.findByRole('grid');
    await user.keyboard('{Control>}3{/Control}');
    await user.click(await screen.findByRole('button', { name: /^Download/ }));
    const word = await screen.findByRole('menuitem', { name: /^Word document/ });
    // PDFs are laid out by the desktop app's Typst, so a browser does not offer one.
    expect(screen.queryByRole('menuitem', { name: /^PDF/ })).toBeNull();
    await user.click(word);
    await waitFor(() => expect(made).toHaveBeenCalledWith(expect.any(String), { format: 'docx', images: { 'r1/2': 'data:image/png;base64,AAAA' }, charts: expect.any(Object), theme: null }));
    // Each chart goes with the description and data table the app shows under it (#80).
    const charts = Object.values(made.mock.calls[0]![1].charts!);
    expect(charts).toHaveLength(8);
    for (const c of charts) expect(c.description.length).toBeGreaterThan(10);
    expect(charts.some((c) => c.table && c.table.rows.length > 0)).toBe(true);
    await waitFor(() => expect(clicked).toHaveBeenCalledWith('Sample survey output.docx'));
    expect(await screen.findByText('Downloaded Sample survey output.docx.')).toBeTruthy();
  });

  it('asks the engine for slides with the same chart pictures and words as Word (#100)', async () => {
    const user = userEvent.setup();
    const engine = recordedEngine(recording as unknown as Recording);
    const made = vi.spyOn(engine, 'exportOutput').mockResolvedValue(new Blob(['pptx']));
    const clicked = vi.fn();
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
      clicked(this.download);
    });
    vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:x');
    vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {});
    render(<App engine={engine} />);
    await screen.findByRole('grid');
    await user.keyboard('{Control>}3{/Control}');
    await user.click(await screen.findByRole('button', { name: /^Download/ }));
    await user.click(await screen.findByRole('menuitem', { name: /^Slides/ }));
    await waitFor(() => expect(made).toHaveBeenCalledWith(expect.any(String), { format: 'pptx', images: { 'r1/2': 'data:image/png;base64,AAAA' }, charts: expect.any(Object), theme: null }));
    await waitFor(() => expect(clicked).toHaveBeenCalledWith('Sample survey output.pptx'));
  });

  it('asks the engine for LaTeX source with the same chart pictures and words as Word (#106)', async () => {
    const user = userEvent.setup();
    const engine = recordedEngine(recording as unknown as Recording);
    const made = vi.spyOn(engine, 'exportOutput').mockResolvedValue(new Blob(['zip']));
    const clicked = vi.fn();
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
      clicked(this.download);
    });
    vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:x');
    vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {});
    render(<App engine={engine} />);
    await screen.findByRole('grid');
    await user.keyboard('{Control>}3{/Control}');
    await user.click(await screen.findByRole('button', { name: /^Download/ }));
    await user.click(await screen.findByRole('menuitem', { name: /^LaTeX source/ }));
    await waitFor(() => expect(made).toHaveBeenCalledWith(expect.any(String), { format: 'tex', images: { 'r1/2': 'data:image/png;base64,AAAA' }, charts: expect.any(Object) }));
    await waitFor(() => expect(clicked).toHaveBeenCalledWith('Sample survey output.zip'));
  });

  it('sends a web page every chart as SVG in the light and the dark scheme, and no PNGs (#95)', async () => {
    const user = userEvent.setup();
    const engine = recordedEngine(recording as unknown as Recording);
    const made = vi.spyOn(engine, 'exportOutput').mockResolvedValue(new Blob(['<!doctype html>'], { type: 'text/html' }));
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
    vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:x');
    vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {});
    render(<App engine={engine} />);
    await screen.findByRole('grid');
    await user.keyboard('{Control>}3{/Control}');
    await user.click(await screen.findByRole('button', { name: /^Download/ }));
    await user.click(await screen.findByRole('menuitem', { name: /^Web page/ }));
    await waitFor(() => expect(made).toHaveBeenCalled());
    const sent = made.mock.calls[0]![1];
    expect(sent.images).toBeUndefined();
    const pictures = Object.values(sent.pictures!);
    expect(pictures).toHaveLength(8);
    for (const p of pictures) {
      expect(p.light.startsWith('<svg')).toBe(true);
      expect(p.dark.startsWith('<svg')).toBe(true);
    }
  });

  it('draws the charts in the chosen theme and sends the theme with a web page (#102)', async () => {
    const user = userEvent.setup();
    const engine = recordedEngine(recording as unknown as Recording);
    const made = vi.spyOn(engine, 'exportOutput').mockResolvedValue(new Blob(['<!doctype html>'], { type: 'text/html' }));
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
    vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:x');
    vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {});
    render(<App engine={engine} />);
    await screen.findByRole('grid');
    await user.keyboard('{Control>}3{/Control}');
    // A file that fails the checks is refused with its reasons; a good one is kept and chosen.
    const input = document.querySelector<HTMLInputElement>('input[type=file][accept^=".json"]')!;
    await user.upload(input, new File([ACME.replace('"#14213d"', '"#dddddd"')], 'faint.json', { type: 'application/json' }));
    const refused = await screen.findByRole('dialog', { name: 'faint.json cannot be used' });
    expect(refused.textContent).toMatch(/Text in the light colours has a contrast of 1\.\d to 1/);
    await user.click(screen.getByRole('button', { name: 'Close' }));
    expect(screen.getByRole('button', { name: /^Theme: Fairfold/ })).toBeTruthy();
    await user.upload(input, new File(['{"name": "holiday"}'], 'holiday.json', { type: 'application/json' }));
    const other = await screen.findByRole('dialog', { name: 'holiday.json is not a theme file' });
    expect(other.textContent).toContain('docs/THEMES.md');
    expect(other.textContent).not.toContain('light and dark');
    await user.click(screen.getByRole('button', { name: 'Close' }));
    await user.upload(input, new File([ACME], 'acme.json', { type: 'application/json' }));
    expect(await screen.findByRole('button', { name: /^Theme: Acme/ })).toBeTruthy();
    await user.click(screen.getByRole('button', { name: /^Download/ }));
    await user.click(await screen.findByRole('menuitem', { name: /^Web page/ }));
    await waitFor(() => expect(made).toHaveBeenCalled());
    const sent = made.mock.calls[0]![1];
    expect(sent.theme).toMatchObject({ name: 'Acme', light: { paper: '#fffdf7', ink: '#14213d' }, dark: { paper: '#10141c' } });
    const pictures = Object.values(sent.pictures!);
    expect(pictures.every((p) => p.light.includes('#fffdf7') && p.dark.includes('#10141c'))).toBe(true);
    expect(pictures.some((p) => p.light.includes('#0b5d1e') || p.light.includes('#1f5fa8'))).toBe(true);
    // The report keeps the theme as its own, charts' colours too, for its project (#98).
    expect((await engine.file(recording.file.id)).report?.theme).toMatchObject({ name: 'Acme', light: { series: SERIES } });
    // Back to Fairfold: said outright, so a theme the engine holds is not used.
    await user.click(screen.getByRole('button', { name: /^Theme: Acme/ }));
    await user.click(await screen.findByRole('menuitemradio', { name: /^Fairfold/ }));
    await user.click(screen.getByRole('button', { name: /^Download/ }));
    await user.click(await screen.findByRole('menuitem', { name: /^Web page/ }));
    await waitFor(() => expect(made).toHaveBeenCalledTimes(2));
    expect(made.mock.calls[1]![1].theme).toBeNull();
    expect((await engine.file(recording.file.id)).report).toEqual({ theme: null });
  });

  it('sends no pictures where the format has no charts, and says why a download failed', async () => {
    const user = userEvent.setup();
    render(<App engine={recordedEngine(recording as unknown as Recording)} />);
    await screen.findByRole('grid');
    await user.keyboard('{Control>}3{/Control}');
    await user.click(await screen.findByRole('button', { name: /^Download/ }));
    await user.click(await screen.findByRole('menuitem', { name: /^Excel workbook/ }));
    expect(await screen.findByText(/cannot make Word, Excel or web page files of the output/)).toBeTruthy();
  });
});
