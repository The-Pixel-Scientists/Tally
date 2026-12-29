// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Makes a report into a file of one kind: the page draws the charts, and the
// engine (or, for a PDF, the shell) lays out the words. Used for the Report as
// it stands and for each group's own (GroupReports.tsx).

import type { Engine, ExportFormat } from '../engine/client.ts';
import type { Result } from '../engine/types.ts';
import { chartDrawings, chartImages, chartSvgs, chartTexts } from './exportImages.ts';
import { exportPdf } from './exportPdf.ts';
import { engineTheme, type ExportLook } from './theme.ts';

/** The formats that carry a report's charts, as the engine knows them. */
const CHARTS: readonly string[] = ['docx', 'pptx', 'html', 'tex'];

export interface MadeReport {
  /** Where it was saved, or the file itself when no path was given. */
  file: string | Blob;
  /** What the person should know about it, such as a font a PDF could not have. */
  notes: string[];
}

/** path: where to write it (the desktop app). made: a report run for one group, in place of the file's own (groupOutput). */
export async function makeReport(engine: Engine, fileId: string, results: Result[], format: ExportFormat | 'pdf', look: ExportLook, path?: string, made?: string): Promise<MadeReport> {
  if (format === 'pdf') {
    const pdf = await exportPdf(engine, fileId, results, path ?? '', look, made);
    return { file: pdf.path, notes: pdf.notes };
  }
  if (format === 'figures') return { file: await engine.exportOutput(fileId, { format, ...chartDrawings(results, look), ...(path ? { path } : {}) }), notes: [] };
  // A web page takes the charts as SVG in both colour schemes (#95); Word takes PNG pictures.
  const pictures = format === 'html' ? chartSvgs(results, look) : undefined;
  const images = CHARTS.includes(format) && !pictures ? await chartImages(results, look.light, look.lightPaper, format === 'pptx') : undefined;
  // Fairfold is said outright, as null, so a theme the engine holds is not used.
  const theme = format === 'html' || format === 'docx' || format === 'pptx' ? (look.theme ? await engineTheme(look.theme) : null) : undefined;
  // Every document export carries each chart's description and data, picture or not.
  const charts = format === 'py' || format === 'pyzip' ? undefined : chartTexts(results);
  const file = await engine.exportOutput(fileId, { format, ...(images ? { images } : {}), ...(pictures ? { pictures } : {}), ...(charts ? { charts } : {}), ...(theme === undefined ? {} : { theme }), ...(look.basic ? { basic: true } : {}), ...(path ? { path } : {}), ...(made ? { made } : {}) });
  return { file, notes: [] };
}
