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
import { engineTheme, exportLook, themesFor, useThemes } from './theme.ts';
import { msg, plural, t, tr } from '../i18n/index.ts';

export const FORMATS: { format: ExportFormat | 'pdf' | 'pictures'; label: string; ext: string; kind: string; about: string; charts: boolean; desktop?: boolean }[] = [
  { format: 'docx', label: msg('Word document'), ext: 'docx', kind: msg('Word document'), about: msg('Headings, tables and charts, ready to edit.'), charts: true },
  { format: 'pdf', label: msg('PDF'), ext: 'pdf', kind: msg('PDF document'), about: msg('Laid out to print or share, tagged for screen readers.'), charts: true, desktop: true },
  { format: 'xlsx', label: msg('Excel workbook'), ext: 'xlsx', kind: msg('Excel workbook'), about: msg('One sheet for each result, its tables as cells.'), charts: false },
  { format: 'pptx', label: msg('Slides'), ext: 'pptx', kind: msg('Presentation'), about: msg('One slide for each chart and table, for PowerPoint, Keynote, Google Slides or LibreOffice.'), charts: true },
  { format: 'html', label: msg('Web page'), ext: 'html', kind: msg('Web page'), about: msg('One file for any browser, in light or dark to suit the reader.'), charts: true },
  { format: 'tex', label: msg('LaTeX source'), ext: 'zip', kind: msg('Zip archive'), about: msg('report.tex and its figures, to typeset with your own LaTeX.'), charts: true },
  { format: 'pictures', label: msg('Slide pictures'), ext: 'zip', kind: msg('Zip archive'), about: msg('Every chart at 1920 by 1080, with each one\'s description.'), charts: true },
  { format: 'py', label: msg('Python script'), ext: 'py', kind: msg('Python script'), about: msg('Works every result out again from the data.'), charts: false },
  { format: 'pyzip', label: msg('Python script with the engine'), ext: 'zip', kind: msg('Zip archive'), about: msg('The script and what it needs, to run anywhere.'), charts: false },
];

export function ExportMenu() {
  const { engine, file, results, say } = useStore();
  const { chosen } = themesFor(file, useThemes());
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
        const told = await saveMade(new Blob([made.zip as BlobPart], { type: 'application/zip' }), `${base} slide pictures.zip`, { name: tr(choice.kind), extensions: ['zip'] });
        if (told) say(made.missed.length ? `${told} ${plural(made.missed.length, 'One chart could not be drawn: {names}.', '{n} charts could not be drawn: {names}.', { names: made.missed.join(', ') })}` : told, made.missed.length ? 'neutral' : 'success');
        return;
      }
      const name = `${base} output.${choice.ext}`;
      // The chosen theme colours the charts here and the words in the engine (#102); Fairfold is said outright, as null.
      const look = exportLook(chosen);
      const path = await pickSavePath(name, { name: tr(choice.kind), extensions: [choice.ext] });
      if (path === null) return;
      if (choice.format === 'pdf') {
        if (!path) throw new Error(t('PDFs are made in the desktop app.'));
        const made = await exportPdf(engine, file.id, results, path, look);
        const told = t('Saved {name}.', { name: fileName(made.path) });
        say([told, ...made.notes].join(' '), made.notes.length ? 'neutral' : 'success');
        return;
      }
      // A web page takes the charts as SVG in both colour schemes (#95); Word takes PNG pictures.
      const pictures = choice.format === 'html' ? chartSvgs(results, look) : undefined;
      const images = choice.charts && !pictures ? await chartImages(results, look.light, look.lightPaper) : undefined;
      const theme = choice.format === 'html' || choice.format === 'docx' || choice.format === 'pptx' ? (look.theme ? await engineTheme(look.theme) : null) : undefined;
      // Every document export carries each chart's description and data, picture or not.
      const charts = choice.format === 'py' || choice.format === 'pyzip' ? undefined : chartTexts(results);
      const made = await engine.exportOutput(file.id, { format: choice.format, ...(images ? { images } : {}), ...(pictures ? { pictures } : {}), ...(charts ? { charts } : {}), ...(theme === undefined ? {} : { theme }), ...(path ? { path } : {}) });
      if (typeof made === 'string') say(t('Saved {name}.', { name: fileName(made) }), 'success');
      else {
        download(made, name);
        say(t('Downloaded {name}.', { name }), 'success');
      }
    } catch (error) {
      say(error instanceof Error ? error.message : t('The file was not made.'), 'danger');
    } finally {
      setBusy(null);
    }
  }

  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger className={buttonClassName('secondary')} aria-busy={busy !== null || undefined}>
        {busy ? t('Making the file…') : t('Download')}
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
                {tr(f.label)} <span className="text-muted">.{f.ext}</span>
              </span>
              <span className="text-xs text-muted">{tr(f.about)}</span>
            </DropdownMenu.Item>
          ))}
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}
