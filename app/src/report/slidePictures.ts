// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Every chart in the Report as a slide-sized picture (#101), for a
// presentation tool that does not open the deck. One zip: a 1920 by 1080 PNG
// for each chart, numbered in the Report's order, and a text file with each
// picture's description to paste as its alt text.

import { describeChart, SIZES, type Chart, type ChartTheme } from '@tally/charts';

import type { Result } from '../engine/types.ts';
import { chartPicture, lightTheme, shownChart, svgToPng } from './exportImages.ts';
import { makeZip, type ZipEntry } from './zip.ts';
import { t } from '../i18n/index.ts';

/** Words as part of a file's name. */
export const fileSafe = (s: string) => s.replace(/["'“”‘’]/g, '').replace(/[^\p{L}\p{N} ._()-]+/gu, '_').replace(/\s+/g, ' ').trim().slice(0, 60) || 'chart';

function dataUrlBytes(url: string): Uint8Array {
  const binary = atob(url.slice(url.indexOf(',') + 1));
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
  return bytes;
}

export interface SlidePictures {
  zip: Uint8Array;
  /** Pictures made. */
  count: number;
  /** Charts that could not be drawn, by title. */
  missed: string[];
}

const { width, frame } = SIZES.slide;

/** A chart as a slide-sized PNG, drawn in the light colours. */
async function slidePng(chart: Chart, theme: ChartTheme = lightTheme(), paper = '#ffffff'): Promise<Uint8Array> {
  const picture = chartPicture(chart, theme, width, paper);
  if (!picture) throw new Error('not drawn');
  return dataUrlBytes(await svgToPng(picture.svg, picture.width, picture.height, frame));
}

/** Every chart in these results (those left out of downloads skipped) as slide pictures in one zip. */
export async function slidePictures(results: Result[], look?: { light: ChartTheme; lightPaper: string }, draw: (chart: Chart) => Promise<Uint8Array> = (chart) => slidePng(chart, look?.light, look?.lightPaper)): Promise<SlidePictures> {
  const entries: ZipEntry[] = [];
  const notes: string[] = [];
  const missed: string[] = [];
  const charts = results
    .filter((r) => !r.left_out)
    .flatMap((r) => r.blocks.flatMap((b, i) => (b.type === 'chart' ? [shownChart(r, i, b.chart)] : [])));
  const digits = String(charts.length).length;
  for (const [n, chart] of charts.entries()) {
    const title = chart.headline ?? chart.title;
    try {
      const name = `${String(n + 1).padStart(Math.max(2, digits), '0')} ${fileSafe(title)}.png`;
      entries.push({ name, data: await draw(chart) });
      notes.push(`${name}\n${title}\n${describeChart(chart)}`);
    } catch {
      missed.push(title);
    }
  }
  if (!entries.length) throw new Error(charts.length ? t('None of the charts could be drawn as pictures.') : t('The Report has no charts to make pictures of.'));
  const text = `Slide pictures, ${frame!.width} by ${frame!.height} pixels.\nEach picture's description, to use as its alt text.\n\n${notes.join('\n\n')}\n`;
  entries.push({ name: 'Descriptions.txt', data: new TextEncoder().encode(text.replace(/\n/g, '\r\n')) });
  return { zip: makeZip(entries), count: entries.length - 1, missed };
}
