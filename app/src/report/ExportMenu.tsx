// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Download the report: Word, a PDF (desktop only), Excel, slides, a web page,
// slide pictures of every chart, or the Python script that works it out again;
// or a file for each group (GroupReports.tsx). Charts go as pictures drawn in
// the light colours. In a browser the file downloads; the desktop app asks
// where to save it.

import { DropdownMenu } from 'radix-ui';
import { useRef, useState } from 'react';

import { buttonClassName } from '../fairfold/Button.tsx';
import { useStore } from '../app/store.tsx';
import type { ExportFormat } from '../engine/client.ts';
import { useFocusBack } from '../ui/focusBack.ts';
import { Icon } from '../ui/icons.tsx';
import { inDesktop } from '../shell/desktop.ts';
import { GroupReports } from './GroupReports.tsx';
import { makeReport } from './makeReport.ts';
import { download, fileSafe, pickSavePath, saidSaved, saveMade } from './saveFile.ts';
import { slidePictures } from './slidePictures.ts';
import { exportLook, themesFor, useThemes } from './theme.ts';
import { msg, plural, t, tr } from '../i18n/index.ts';

export const FORMATS: { format: ExportFormat | 'pdf' | 'pictures'; label: string; ext: string; kind: string; about: string; desktop?: boolean; /** One most people want, listed before "More kinds". */ usual?: boolean }[] = [
  { format: 'docx', label: msg('Word document'), ext: 'docx', kind: msg('Word document'), about: msg('Headings, tables and charts, ready to edit.'), usual: true },
  { format: 'pdf', label: msg('PDF'), ext: 'pdf', kind: msg('PDF document'), about: msg('Laid out to print or share, tagged for screen readers.'), desktop: true, usual: true },
  { format: 'xlsx', label: msg('Excel workbook'), ext: 'xlsx', kind: msg('Excel workbook'), about: msg('One sheet for each result, its tables as cells.') },
  { format: 'pptx', label: msg('Slides'), ext: 'pptx', kind: msg('Presentation'), about: msg('One slide for each chart and table, for PowerPoint, Keynote, Google Slides or LibreOffice.'), usual: true },
  { format: 'html', label: msg('Web page'), ext: 'html', kind: msg('Web page'), about: msg('One file for any browser, in light or dark to suit the reader.') },
  { format: 'tex', label: msg('LaTeX source'), ext: 'zip', kind: msg('Zip archive'), about: msg('report.tex and its figures, to typeset with your own LaTeX.') },
  { format: 'pictures', label: msg('Slide pictures'), ext: 'zip', kind: msg('Zip archive'), about: msg('Every chart at 1920 by 1080, with each one\'s description.') },
  { format: 'figures', label: msg('Figures for Quoin'), ext: 'json', kind: msg('Figures for Quoin'), about: msg('For a writer who should not have the data. A saved project gives Quoin the same figures.') },
  { format: 'py', label: msg('Python script'), ext: 'py', kind: msg('Python script'), about: msg('Works every result out again from the data.') },
  { format: 'pyzip', label: msg('Python script with the engine'), ext: 'zip', kind: msg('Zip archive'), about: msg('The script and what it needs, to run anywhere.') },
];

export function ExportMenu() {
  const { engine, file, results, say, keepWriting, outOfDate, mode } = useStore();
  const { chosen } = themesFor(file, useThemes());
  const old = results.filter((r) => outOfDate[r.id] && !r.left_out).length;
  const [grouping, setGrouping] = useState(false);
  const [busy, setBusy] = useState<(typeof FORMATS)[number]['format'] | null>(null);
  const button = useRef<HTMLButtonElement>(null);
  useFocusBack(grouping, button);
  if (!engine || !file) return null;

  async function make(choice: (typeof FORMATS)[number]) {
    if (!engine || !file || busy) return;
    setBusy(choice.format);
    try {
      // A note half written goes in as it stands (#392).
      if (!(await keepWriting())) return;
      const base = fileSafe(file.name, 'output');
      if (choice.format === 'pictures') {
        // The page makes these itself, so the shell saves the bytes it is given.
        const made = await slidePictures(results, exportLook(chosen));
        const told = await saveMade(new Blob([made.zip as BlobPart], { type: 'application/zip' }), `${base} slide pictures.zip`, { name: tr(choice.kind), extensions: ['zip'] }, say);
        if (told) say(made.missed.length ? `${told.text} ${plural(made.missed.length, 'One chart could not be drawn: {names}.', '{n} charts could not be drawn: {names}.', { names: made.missed.join(', ') })}` : told.text, made.missed.length ? 'neutral' : 'success', told.extra);
        return;
      }
      const name = `${base} ${choice.format === 'figures' ? 'figures' : 'output'}.${choice.ext}`;
      // The chosen theme colours the charts here and the words in the engine (#102); Fairfold is said outright, as null.
      const look = { ...exportLook(chosen), basic: mode === 'basic' };
      const path = await pickSavePath(name, { name: tr(choice.kind), extensions: [choice.ext] });
      if (path === null) return;
      if (choice.format === 'pdf') {
        if (!path) throw new Error(t('PDFs are made in the desktop app.'));
      }
      const made = await makeReport(engine, file.id, results, choice.format, look, path);
      if (typeof made.file === 'string') {
        const saved = saidSaved(made.file, say);
        say([saved.text, ...made.notes].join(' '), made.notes.length ? 'neutral' : 'success', saved.extra);
      } else {
        download(made.file, name);
        say(t('Downloaded {name}.', { name }), 'success');
      }
    } catch (error) {
      say(error instanceof Error ? error.message : t('The file was not made.'), 'danger');
    } finally {
      setBusy(null);
    }
  }

  const kinds = FORMATS.filter((f) => !f.desktop || inDesktop());
  const kind = (f: (typeof FORMATS)[number]) => (
    <DropdownMenu.Item key={f.format} onSelect={() => void make(f)} className="flex cursor-default flex-col rounded-sm px-2.5 py-1.5 outline-none select-none data-highlighted:bg-sunken">
      <span className="text-sm">
        {tr(f.label)} <span className="text-muted">.{f.ext}</span>
      </span>
      <span className="text-xs text-muted">{tr(f.about)}</span>
    </DropdownMenu.Item>
  );
  return (
    <>
      <DropdownMenu.Root>
        <DropdownMenu.Trigger ref={button} className={buttonClassName('secondary')} aria-busy={busy !== null || undefined}>
          {busy ? t('Making the file…') : t('Download')}
          <Icon name="chevron" className="rotate-90" />
        </DropdownMenu.Trigger>
        <DropdownMenu.Portal>
          <DropdownMenu.Content collisionPadding={8} align="end" sideOffset={4} className="z-70 max-h-(--radix-dropdown-menu-content-available-height) overflow-y-auto w-80 rounded-lg border border-divider bg-surface p-1 shadow-(--shadow-overlay)">
            {old > 0 && (
              <DropdownMenu.Label className="mb-1 rounded-sm bg-warning-soft px-2.5 py-1.5 text-xs text-ink">
                {plural(old, '{n} result here is out of date. It goes in as it is, unless you run it again first.', '{n} results here are out of date. They go in as they are, unless you run them again first.')}
              </DropdownMenu.Label>
            )}
            {kinds.filter((f) => f.usual).map(kind)}
            <DropdownMenu.Sub>
              <DropdownMenu.SubTrigger className="flex cursor-default items-center justify-between gap-4 rounded-sm px-2.5 py-1.5 outline-none select-none data-highlighted:bg-sunken data-[state=open]:bg-sunken">
                <span className="grid">
                  <span className="text-sm">{t('More kinds')}</span>
                  <span className="text-xs text-muted">{t('Excel, a web page, pictures, a script and others')}</span>
                </span>
                <Icon name="chevron" className="size-3.5 text-muted" />
              </DropdownMenu.SubTrigger>
              <DropdownMenu.Portal>
                <DropdownMenu.SubContent collisionPadding={8} sideOffset={4} className="z-70 max-h-(--radix-dropdown-menu-content-available-height) max-w-(--radix-dropdown-menu-content-available-width) w-80 overflow-y-auto rounded-lg border border-divider bg-surface p-1 shadow-(--shadow-overlay)">
                  {kinds.filter((f) => !f.usual).map(kind)}
                </DropdownMenu.SubContent>
              </DropdownMenu.Portal>
            </DropdownMenu.Sub>
            <DropdownMenu.Separator className="my-1 h-px bg-divider" />
            <DropdownMenu.Item onSelect={() => setGrouping(true)} className="flex cursor-default flex-col rounded-sm px-2.5 py-1.5 outline-none select-none data-highlighted:bg-sunken">
              <span className="text-sm">{t('One file for each group…')}</span>
              <span className="text-xs text-muted">{t('This report made again for each country, region or wave.')}</span>
            </DropdownMenu.Item>
          </DropdownMenu.Content>
        </DropdownMenu.Portal>
      </DropdownMenu.Root>
      {grouping && <GroupReports onClose={() => setGrouping(false)} />}
    </>
  );
}
