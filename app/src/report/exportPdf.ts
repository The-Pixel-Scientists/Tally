// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The report as a PDF (#96). The engine gives the report as blocks in the
// words the Word export uses; the page draws each chart as SVG in the light
// colours; the shell lays it out with Typst, tagged so a screen reader can
// follow it, and saves it where the person chose. Desktop only: the browser
// has no Typst.

import { chartFooter, describeChart } from '@tally/charts';
import type { Chart, ChartTheme } from '@tally/charts';

import type { Engine, ReportBlocks } from '../engine/client.ts';
import type { Result } from '../engine/types.ts';
import { chartPicture, chartTexts, lightTheme, shownChart } from './exportImages.ts';
import type { ExportLook } from './theme.ts';
import { t } from '../i18n/index.ts';

/**
 * Puts each chart's SVG into its block, found by its "<result id>/<block>"
 * key, and drops the key, which the shell does not take. A chart that cannot
 * be drawn becomes a note saying so, as the Word export marks it.
 */
export function withCharts(report: ReportBlocks, results: Result[], draw = chartPicture, theme: ChartTheme = lightTheme(), paper = '#ffffff'): ReportBlocks {
  const byId = new Map(results.map((r) => [r.id, r]));
  const blocks = report.blocks.map((block) => {
    if (block.kind !== 'chart') return block;
    const { key, ...rest } = block;
    const [rid, index] = (key ?? '').split('/');
    const result = byId.get(rid ?? '');
    const found = result?.blocks[Number(index)];
    let svg: string | undefined;
    try {
      svg = found?.type === 'chart' ? draw(shownChart(result!, Number(index), found.chart), theme, undefined, paper)?.svg : undefined;
    } catch {
      svg = undefined;
    }
    if (!svg) return { kind: 'note', text: `[Chart: ${String(rest.caption ?? rest.description ?? '')}]` };
    return { ...rest, svg };
  });
  return { ...report, blocks };
}

/** Lays the report out and saves it at a path the shell's save dialog returned. Resolves with the path saved to. */
export async function exportPdf(engine: Engine, fileId: string, results: Result[], path: string, look?: ExportLook): Promise<string> {
  // The PDF's words keep Fairfold's look for now: the shell lays them out. Its charts take the theme's colours.
  const report = withCharts(await engine.reportBlocks(fileId, { charts: chartTexts(results) }), results, chartPicture, look?.light, look?.lightPaper);
  return savePdf(report, path);
}

/** One chart as a PDF page (#25): its headline as the title, the chart, its description and source. Desktop only. */
export function chartReport(chart: Chart, svg: string): ReportBlocks {
  const source = chartFooter(chart);
  return {
    title: chart.headline ?? chart.title,
    ...(chart.headline && chart.title !== chart.headline ? { subtitle: chart.title } : {}),
    blocks: [{ kind: 'chart', svg, description: describeChart(chart), ...(source ? { source } : {}) }],
  };
}

/** Lays out a report the page made and saves it where the save dialog chose. */
export async function savePdf(report: ReportBlocks, path: string): Promise<string> {
  const { invoke } = await import('@tauri-apps/api/core');
  try {
    return await invoke<string>('export_pdf', { path, report, standard: 'tagged' });
  } catch (error) {
    throw new Error(String(error).includes('export_pdf') ? t('This version of Tally cannot make PDFs yet. Update it from Preferences.') : String(error instanceof Error ? error.message : error));
  }
}
