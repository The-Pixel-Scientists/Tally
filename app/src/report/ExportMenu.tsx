// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Download the report: Word, a PDF (desktop only), Excel, slides, a web page,
// slide pictures of every chart, or the Python script that works it out again. Charts go as pictures drawn in the light colours. In a
// browser the file downloads; the desktop app asks where to save it.

import { DropdownMenu } from 'radix-ui';
import { useState } from 'react';

import { buttonClassName } from '../fairfold/Button.tsx';
import { useStore } from '../app/store.tsx';
import type { ExportFormat } from '../engine/client.ts';
import { Icon } from '../ui/icons.tsx';
import { inDesktop } from '../shell/desktop.ts';
import { chartImages, chartSvgs, chartTexts } from './exportImages.ts';
import { exportPdf } from './exportPdf.ts';
import { download, fileName, pickSavePath, saveMade } from './saveFile.ts';
import { slidePictures } from './slidePictures.ts';
import { engineTheme, exportLook, useThemes } from './theme.ts';

export const FORMATS: { format: ExportFormat | 'pdf' | 'pictures'; label: string; ext: string; kind: string; about: string; charts: boolean; desktop?: boolean }[] = [
  { format: 'docx', label: 'Word document', ext: 'docx', kind: 'Word document', about: 'Headings, tables and charts, ready to edit.', charts: true },
  { format: 'pdf', label: 'PDF', ext: 'pdf', kind: 'PDF document', about: 'Laid out to print or share, tagged for screen readers.', charts: true, desktop: true },
  { format: 'xlsx', label: 'Excel workbook', ext: 'xlsx', kind: 'Excel workbook', about: 'One sheet for each result, its tables as cells.', charts: false },
  { format: 'pptx', label: 'Slides', ext: 'pptx', kind: 'Presentation', about: 'One slide for each chart and table, for PowerPoint, Keynote, Google Slides or LibreOffice.', charts: true },
  { format: 'html', label: 'Web page', ext: 'html', kind: 'Web page', about: 'One file for any browser, in light or dark to suit the reader.', charts: true },
  { format: 'tex', label: 'LaTeX source', ext: 'zip', kind: 'Zip archive', about: 'report.tex and its figures, to typeset with your own LaTeX.', charts: true },
  { format: 'pictures', label: 'Slide pictures', ext: 'zip', kind: 'Zip archive', about: 'Every chart at 1920 by 1080, with each one\'s description.', charts: true },
  { format: 'py', label: 'Python script', ext: 'py', kind: 'Python script', about: 'Works every result out again from the data.', charts: false },
  { format: 'pyzip', label: 'Python script with the engine', ext: 'zip', kind: 'Zip archive', about: 'The script and what it needs, to run anywhere.', charts: false },
];

export function ExportMenu() {
  const { engine, file, results, say } = useStore();
  const { chosen } = useThemes();
  const [busy, setBusy] = useState<(typeof FORMATS)[number]['format'] | null>(null);
  if (!engine || !file) return null;

  async function make(choice: (typeof FORMATS)[number]) {
    if (!engine || !file || busy) return;
    setBusy(choice.format);
    try {
      const base = file.name.replace(/[^A-Za-z0-9 ._()-]+/g, '_').trim() || 'output';
      if (choice.format === 'pictures') {
        // The page makes these itself, so the shell saves the bytes it is given.
        const made = await slidePictures(results, exportLook(chosen));
        const told = await saveMade(new Blob([made.zip as BlobPart], { type: 'application/zip' }), `${base} slide pictures.zip`, { name: choice.kind, extensions: ['zip'] });
        if (told) say(made.missed.length ? `${told} ${made.missed.length === 1 ? 'One chart' : `${made.missed.length} charts`} could not be drawn: ${made.missed.join(', ')}.` : told, made.missed.length ? 'neutral' : 'success');
        return;
      }
      const name = `${base} output.${choice.ext}`;
      // The chosen theme colours the charts here and the words in the engine (#102); Fairfold sends none.
      const look = exportLook(chosen);
      const path = await pickSavePath(name, { name: choice.kind, extensions: [choice.ext] });
      if (path === null) return;
      if (choice.format === 'pdf') {
        if (!path) throw new Error('PDFs are made in the desktop app.');
        say(`Saved ${fileName(await exportPdf(engine, file.id, results, path, look))}.`, 'success');
        return;
      }
      // A web page takes the charts as SVG in both colour schemes (#95); Word takes PNG pictures.
      const pictures = choice.format === 'html' ? chartSvgs(results, look) : undefined;
      const images = choice.charts && !pictures ? await chartImages(results, look.light, look.lightPaper) : undefined;
      const theme = look.theme && (choice.format === 'html' || choice.format === 'docx') ? await engineTheme(look.theme) : undefined;
      // Every document export carries each chart's description and data, picture or not.
      const charts = choice.format === 'py' || choice.format === 'pyzip' ? undefined : chartTexts(results);
      const made = await engine.exportOutput(file.id, { format: choice.format, ...(images ? { images } : {}), ...(pictures ? { pictures } : {}), ...(charts ? { charts } : {}), ...(theme ? { theme } : {}), ...(path ? { path } : {}) });
      if (typeof made === 'string') say(`Saved ${fileName(made)}.`, 'success');
      else {
        download(made, name);
        say(`Downloaded ${name}.`, 'success');
      }
    } catch (error) {
      say(error instanceof Error ? error.message : 'The file was not made.', 'danger');
    } finally {
      setBusy(null);
    }
  }

  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger className={buttonClassName('secondary')} aria-busy={busy !== null || undefined}>
        {busy ? 'Making the file…' : 'Download'}
        <Icon name="chevron" className="rotate-90" />
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content align="end" sideOffset={4} className="z-50 w-80 rounded-lg border border-divider bg-surface p-1 shadow-(--shadow-overlay)">
          {FORMATS.filter((f) => !f.desktop || inDesktop()).map((f) => (
            <DropdownMenu.Item
              key={f.format}
              onSelect={() => void make(f)}
              className="flex cursor-default flex-col rounded-sm px-2.5 py-1.5 outline-none select-none data-highlighted:bg-sunken"
            >
              <span className="text-sm">
                {f.label} <span className="text-muted">.{f.ext}</span>
              </span>
              <span className="text-xs text-muted">{f.about}</span>
            </DropdownMenu.Item>
          ))}
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}
