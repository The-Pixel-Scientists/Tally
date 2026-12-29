// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Pictures of the charts for an export. Each chart is drawn again at a fixed
// width in the light colours, whatever the page shows, with its legend drawn
// in, and sent as a PNG keyed "<result id>/<block number>", as the engine's
// export reads them.

import { applyEdits, chartFooter, chartTable, describeChart, drawChart, themeFromCss } from '@tally/charts';
import type { Chart, ChartTable, ChartTheme, LegendEntry } from '@tally/charts';

import type { ChartDrawings } from '../engine/client.ts';
import type { Result } from '../engine/types.ts';
import { inDesktop, svgToPngNative } from '../shell/desktop.ts';

const WIDTH = 720;

/** A result's chart as the person changed it (#87): what the page shows and every export draws. */
export function shownChart(result: Result, index: number, chart: Chart): Chart {
  return applyEdits(chart, result.chart_edits?.[String(index)]).chart;
}
const SCALE = 2;
const SVG = 'http://www.w3.org/2000/svg';

/** The chart colours of a colour scheme, read without a visible change: no frame is drawn in between. */
export function schemeTheme(scheme: 'light' | 'dark', root: HTMLElement = document.documentElement): ChartTheme {
  const was = root.getAttribute('data-scheme');
  if ((was ?? 'light') === scheme || (scheme === 'light' && was !== 'dark')) return themeFromCss(root);
  root.setAttribute('data-scheme', scheme);
  try {
    return themeFromCss(root);
  } finally {
    if (was === null) root.removeAttribute('data-scheme');
    else root.setAttribute('data-scheme', was);
  }
}

/** The chart colours of the light scheme, whatever the page shows. */
export const lightTheme = (root: HTMLElement = document.documentElement): ChartTheme => schemeTheme('light', root);

/** The chart, with its legend above it, as one standalone SVG document. */
export function chartSvg(svg: SVGSVGElement, legend: LegendEntry[], theme: ChartTheme, paper = '#ffffff'): string {
  const width = Number(svg.getAttribute('width')) || WIDTH;
  const height = Number(svg.getAttribute('height')) || svg.viewBox.baseVal?.height || 400;
  const doc = svg.ownerDocument;
  const out = doc.createElementNS(SVG, 'svg');
  out.setAttribute('font-family', 'system-ui, -apple-system, "Segoe UI", sans-serif');

  // The legend, in rows of entries that wrap at the chart's width.
  let x = 0;
  let y = 0;
  const row = 20;
  const items: Element[] = [];
  for (const entry of legend) {
    const w = 22 + entry.name.length * 7 + 18;
    if (x > 0 && x + w > width) {
      x = 0;
      y += row;
    }
    const mark = doc.createElementNS(SVG, entry.line ? 'line' : 'rect');
    if (entry.line) {
      mark.setAttribute('x1', String(x));
      mark.setAttribute('x2', String(x + 16));
      mark.setAttribute('y1', String(y + 9));
      mark.setAttribute('y2', String(y + 9));
      mark.setAttribute('stroke', entry.colour);
      mark.setAttribute('stroke-width', '2');
      if (entry.line === 'dashed') mark.setAttribute('stroke-dasharray', '4 3');
    } else {
      mark.setAttribute('x', String(x));
      mark.setAttribute('y', String(y + 3));
      mark.setAttribute('width', '12');
      mark.setAttribute('height', '12');
      mark.setAttribute('rx', '2');
      mark.setAttribute('fill', entry.colour);
      if (entry.opacity !== undefined) mark.setAttribute('fill-opacity', String(entry.opacity));
    }
    const label = doc.createElementNS(SVG, 'text');
    label.setAttribute('x', String(x + 22));
    label.setAttribute('y', String(y + 13));
    label.setAttribute('font-size', '12');
    label.setAttribute('fill', theme.ink);
    label.textContent = entry.name;
    items.push(mark, label);
    x += w;
  }
  const top = legend.length ? y + row + 8 : 0;

  out.setAttribute('width', String(width));
  out.setAttribute('height', String(height + top));
  out.setAttribute('viewBox', `0 0 ${width} ${height + top}`);
  const ground = doc.createElementNS(SVG, 'rect');
  ground.setAttribute('width', '100%');
  ground.setAttribute('height', '100%');
  ground.setAttribute('fill', paper);
  out.append(ground, ...items);
  const chart = svg.cloneNode(true) as SVGSVGElement;
  chart.setAttribute('y', String(top));
  chart.setAttribute('width', String(width));
  chart.setAttribute('height', String(height));
  out.append(chart);
  return new XMLSerializer().serializeToString(out);
}

/**
 * An SVG document as a PNG data URL, at twice its size for print. In the
 * desktop app the shell draws it with resvg, so the picture is the same on
 * every system rather than whatever each web view's canvas makes of it; if
 * that fails, or in a browser, the page's canvas draws it.
 */
export async function svgToPng(svgText: string, width: number, height: number, frame?: { width: number; height: number }): Promise<string> {
  if (inDesktop()) {
    try {
      return `data:image/png;base64,${await svgToPngNative(svgText, SCALE, frame)}`;
    } catch {
      // The canvas below still makes a picture.
    }
  }
  return canvasPng(svgText, width, height, frame);
}

/** The bytes in a picture's data: address. Never fetch one: the app's content rule lets pictures come from such an address and requests go only to its own engine, so in the window it fails (#507). */
export function dataUrlBytes(url: string): Uint8Array<ArrayBuffer> {
  const binary = atob(url.slice(url.indexOf(',') + 1));
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
  return bytes;
}

async function canvasPng(svgText: string, width: number, height: number, frame?: { width: number; height: number }): Promise<string> {
  const url = URL.createObjectURL(new Blob([svgText], { type: 'image/svg+xml' }));
  try {
    const image = new Image();
    image.decoding = 'async';
    image.src = url;
    await image.decode();
    const canvas = document.createElement('canvas');
    const context = canvas.getContext('2d');
    if (!context) throw new Error('No canvas to draw the chart on.');
    if (frame) {
      // Fitted inside the frame with a margin, centred on white, as the shell does it.
      canvas.width = frame.width;
      canvas.height = frame.height;
      const fit = Math.min((frame.width * 0.92) / width, (frame.height * 0.92) / height);
      context.fillStyle = '#ffffff';
      context.fillRect(0, 0, frame.width, frame.height);
      context.drawImage(image, (frame.width - width * fit) / 2, (frame.height - height * fit) / 2, width * fit, height * fit);
    } else {
      canvas.width = Math.round(width * SCALE);
      canvas.height = Math.round(height * SCALE);
      context.scale(SCALE, SCALE);
      context.drawImage(image, 0, 0, width, height);
    }
    return canvas.toDataURL('image/png');
  } finally {
    URL.revokeObjectURL(url);
  }
}

/** A chart drawn for a file: in the light colours at the export width, its legend drawn in, as an SVG document. Null when it cannot be drawn. */
export function chartPicture(chart: Chart, theme: ChartTheme = lightTheme(), width = WIDTH, paper = '#ffffff'): { svg: string; width: number; height: number } | null {
  const drawn = drawChart(chart, { theme, width });
  if (!drawn.svg || !(drawn.svg instanceof SVGSVGElement)) return null;
  const svg = chartSvg(drawn.svg, drawn.legend, theme, paper);
  const size = /width="(\d+(?:\.\d+)?)" height="(\d+(?:\.\d+)?)"/.exec(svg);
  return { svg, width: Number(size?.[1] ?? width), height: Number(size?.[2] ?? 400) };
}

/** Words over as many lines as they need, going by how wide letters are on the whole: a picture is drawn where nothing can be measured. */
export function overLines(words: string, width: number, size: number): string[] {
  const most = Math.max(12, Math.floor(width / (size * 0.53)));
  const lines: string[] = [];
  for (const word of words.split(/\s+/).filter(Boolean)) {
    const last = lines.at(-1);
    if (last !== undefined && last.length + 1 + word.length <= most) lines[lines.length - 1] = `${last} ${word}`;
    else lines.push(word);
  }
  return lines;
}

const ROUND_IT = 20; // the margin
const LEAST = 480; // so that a chart of two bars does not have its title a word to a line

/**
 * A chart to stand by itself, in an email, on a slide or in a folder: what
 * the page has round it goes with it, its headline, title, notes and source.
 * In a document those are words of their own, so chartPicture leaves them out.
 */
export function wholePicture(chart: Chart, width = WIDTH, theme: ChartTheme = lightTheme(), paper = '#ffffff'): { svg: string; width: number; height: number } | null {
  const inner = chartPicture(chart, theme, width, paper);
  if (!inner) return null;
  const across = Math.max(inner.width, LEAST);
  const doc = document.implementation.createDocument(SVG, 'svg');
  const out = doc.documentElement as unknown as SVGSVGElement;
  let y = ROUND_IT;
  const put = (words: string | null | undefined, size: number, colour: string, bold = false) => {
    for (const line of words ? overLines(words, across, bold ? size * 1.06 : size) : []) {
      y += Math.round(size * 1.35);
      const text = doc.createElementNS(SVG, 'text');
      for (const [k, v] of Object.entries({ x: ROUND_IT, y: y - Math.round(size * 0.3), 'font-size': size, fill: colour, ...(bold ? { 'font-weight': 600 } : {}) })) text.setAttribute(k, String(v));
      text.textContent = line;
      out.append(text);
    }
  };
  if (chart.headline) {
    put(chart.headline, 18, theme.ink, true);
    y += 2;
    put(chart.subtitle, 13, theme.muted);
    put(chart.title, 13, theme.muted);
  } else put(chart.title, 16, theme.ink, true);
  y += 12;

  const drawn = doc.importNode(new DOMParser().parseFromString(inner.svg, 'image/svg+xml').documentElement, true);
  drawn.setAttribute('x', String(ROUND_IT));
  drawn.setAttribute('y', String(y));
  out.append(drawn);
  y += inner.height + 4;

  if ('note' in chart) put(chart.note, 12, theme.muted);
  if ('letters_note' in chart && (chart.kind === 'dots' ? chart.rows.some((r) => r.letters) : chart.letters?.length)) put(chart.letters_note, 12, theme.muted);
  if (!chart.headline) put(chart.subtitle, 12, theme.muted);
  put(chartFooter(chart), 12, theme.muted);
  y += ROUND_IT;

  const full = across + 2 * ROUND_IT;
  for (const [k, v] of Object.entries({ 'font-family': 'system-ui, -apple-system, "Segoe UI", sans-serif', width: full, height: y, viewBox: `0 0 ${full} ${y}` })) out.setAttribute(k, String(v));
  const ground = doc.createElementNS(SVG, 'rect');
  for (const [k, v] of Object.entries({ width: '100%', height: '100%', fill: paper })) ground.setAttribute(k, v);
  out.prepend(ground);
  return { svg: new XMLSerializer().serializeToString(out), width: full, height: y };
}

/** The rows of a tall chart that can be read from a slide. */
const SLIDE_ROWS = 14;

/** A long heat map a slide's worth of rows at a time, in the colours of the whole: thirty rows on one slide are too small for anyone to read (#509). */
export function forSlides(chart: Chart): Chart[] {
  if (chart.kind !== 'heat' || chart.marks === 'circles' || chart.rows.length <= SLIDE_ROWS + 2 || chart.rows.length <= chart.cols.length) return [chart];
  const parts = Math.ceil(chart.rows.length / SLIDE_ROWS);
  const cut = (n: number) => Math.round((n * chart.rows.length) / parts);
  return Array.from({ length: parts }, (_, n) => ({ ...chart, flat: true, rows: chart.rows.slice(cut(n), cut(n + 1)), values: chart.values.slice(cut(n), cut(n + 1)) }));
}

/** PNG pictures of every chart in these results, a tall one for slides in parts: "result/block", then "result/block#2". A chart that cannot be drawn is left out; the export says "[Chart: title]" in its place. */
export async function chartImages(results: Result[], theme: ChartTheme = lightTheme(), paper = '#ffffff', slides = false): Promise<Record<string, string>> {
  const images: Record<string, string> = {};
  for (const result of results) {
    for (const [i, block] of result.blocks.entries()) {
      if (block.type !== 'chart') continue;
      try {
        const chart = shownChart(result, i, block.chart);
        for (const [n, part] of (slides ? forSlides(chart) : [chart]).entries()) {
          const picture = chartPicture(part, theme, WIDTH, paper);
          if (picture) images[`${result.id}/${i}${n ? `#${n + 1}` : ''}`] = await svgToPng(picture.svg, picture.width, picture.height);
        }
      } catch {
        // Left out: the export marks where it would have gone.
      }
    }
  }
  return images;
}

/**
 * Every chart in these results as SVG in the light and the dark scheme, for
 * a web page that follows the reader's system (#95). Keyed as the pictures
 * are; a chart that cannot be drawn is left out and the page says so.
 */
export function chartSvgs(results: Result[], look?: { light: ChartTheme; dark: ChartTheme; lightPaper: string; darkPaper: string }): Record<string, { light: string; dark: string }> {
  const light = look?.light ?? lightTheme();
  const dark = look?.dark ?? schemeTheme('dark');
  const lightPaper = look?.lightPaper ?? '#ffffff';
  const darkPaper = look?.darkPaper ?? dark.surface;
  const out: Record<string, { light: string; dark: string }> = {};
  for (const result of results)
    for (const [i, block] of result.blocks.entries()) {
      if (block.type !== 'chart') continue;
      try {
        const chart = shownChart(result, i, block.chart);
        const a = chartPicture(chart, light, WIDTH, lightPaper);
        const b = chartPicture(chart, dark, WIDTH, darkPaper);
        if (a && b) out[`${result.id}/${i}`] = { light: a.svg, dark: b.svg };
      } catch {
        // Left out: the page marks where it would have gone.
      }
    }
  return out;
}

/**
 * What a document that takes figures from this Report needs of its charts
 * (#407): the picture of each as the Report has it, in the light colours, and
 * its words. Sent with every save, so results left out of the report, which
 * no document sees, are not drawn.
 */
export function chartDrawings(results: Result[], look: { light: ChartTheme; lightPaper: string }): ChartDrawings {
  const shown = results.filter((r) => !r.left_out && r.blocks.some((b) => b.type === 'chart'));
  const charts: ChartDrawings['charts'] = {};
  const drawings: ChartDrawings['drawings'] = {};
  for (const result of shown)
    for (const [i, block] of result.blocks.entries()) {
      if (block.type !== 'chart') continue;
      const chart = shownChart(result, i, block.chart);
      charts[`${result.id}/${i}`] = { description: describeChart(chart), table: null };
      try {
        const picture = chartPicture(chart, look.light, WIDTH, look.lightPaper);
        if (picture) drawings[`${result.id}/${i}`] = picture.svg;
      } catch {
        // Its numbers and words still go; a document is told there is no picture.
      }
    }
  return { charts, drawings };
}

/** What an export says about each chart, keyed as the pictures are: the text description and the data behind it, as the app shows them under the chart (#80). */
export function chartTexts(results: Result[]): Record<string, { description: string; table: ChartTable | null }> {
  const texts: Record<string, { description: string; table: ChartTable | null }> = {};
  for (const result of results)
    for (const [i, block] of result.blocks.entries()) {
      if (block.type !== 'chart') continue;
      const chart = shownChart(result, i, block.chart);
      texts[`${result.id}/${i}`] = { description: describeChart(chart), table: chartTable(chart) };
    }
  return texts;
}
