// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Download from the Data workspace: the data itself, for SPSS, Excel or
// anything else, and its codebook, which has every variable with its label,
// its values, the codes set as missing and how many cases have each. The
// engine writes them; a PDF is laid out by the shell, so only the desktop app
// offers one.

import { DropdownMenu } from 'radix-ui';
import { useState } from 'react';

import { useStore } from '../app/store.tsx';
import type { Engine } from '../engine/client.ts';
import type { DataFile } from '../engine/types.ts';
import { buttonClassName } from '../fairfold/Button.tsx';
import { themedPdf } from '../report/exportPdf.ts';
import { download, fileName, pickSavePath } from '../report/saveFile.ts';
import { engineTheme, themesFor, useThemes } from '../report/theme.ts';
import type { ReportTheme } from '../report/theme.ts';
import { inDesktop } from '../shell/desktop.ts';
import { Icon } from '../ui/icons.tsx';
import { msg, t, tr } from '../i18n/index.ts';

interface Choice {
  label: string;
  ext: 'sav' | 'xlsx' | 'csv' | 'parquet' | 'docx' | 'pdf' | 'html';
  kind: string;
  about: string;
  labels?: boolean;
  desktop?: boolean;
}

const DATA: Choice[] = [
  { ext: 'sav', label: msg('SPSS file'), kind: msg('SPSS file'), about: msg('With its labels, measures and missing codes.') },
  { ext: 'xlsx', label: msg('Excel workbook'), kind: msg('Excel workbook'), about: msg('Codes, and a sheet that says what they mean.') },
  { ext: 'xlsx', label: msg('Excel workbook with labels'), kind: msg('Excel workbook'), about: msg('Labels in place of codes.'), labels: true },
  { ext: 'csv', label: msg('CSV'), kind: msg('CSV file'), about: msg('Codes alone, for any program.') },
  { ext: 'csv', label: msg('CSV with labels'), kind: msg('CSV file'), about: msg('Labels in place of codes.'), labels: true },
  { ext: 'parquet', label: msg('Parquet'), kind: msg('Parquet file'), about: msg('Codes alone, for Python or R.') },
];

const CODEBOOK: Choice[] = [
  { ext: 'docx', label: msg('Word document'), kind: msg('Word document'), about: msg('A table of the variables, then each one with its values.') },
  { ext: 'pdf', label: msg('PDF'), kind: msg('PDF document'), about: msg('The same, laid out to print or share.'), desktop: true },
  { ext: 'xlsx', label: msg('Excel workbook'), kind: msg('Excel workbook'), about: msg('A sheet of the variables and a sheet of their values.') },
  { ext: 'html', label: msg('Web page'), kind: msg('Web page'), about: msg('One file for any browser.') },
];

interface Made {
  file: Blob | string;
  notes: string[];
}

async function makeCodebook(engine: Engine, id: string, ext: Choice['ext'], theme: ReportTheme | undefined, path?: string): Promise<Made> {
  if (ext === 'pdf') {
    if (!path) throw new Error(t('PDFs are made in the desktop app.'));
    const pdf = await themedPdf(await engine.codebookBlocks(id), theme, path);
    return { file: pdf.path, notes: pdf.notes };
  }
  // Fairfold is said outright, as null, so a theme the engine holds is not used.
  const look = ext === 'xlsx' ? undefined : theme ? await engineTheme(theme) : null;
  return { file: await engine.codebook(id, { format: ext as 'docx' | 'xlsx' | 'html', ...(look === undefined ? {} : { theme: look }), ...(path ? { path } : {}) }), notes: [] };
}

export function DownloadMenu({ file }: { file: DataFile }) {
  const { engine, say } = useStore();
  const { chosen } = themesFor(file, useThemes());
  const [busy, setBusy] = useState(false);
  if (!engine) return null;

  async function make(choice: Choice, codebook: boolean) {
    if (!engine || busy) return;
    setBusy(true);
    try {
      const base = file.name.replace(/[^A-Za-z0-9 ._()-]+/g, '_').trim() || 'data';
      const name = `${base}${codebook ? ' codebook' : choice.labels ? ' with labels' : ''}.${choice.ext}`;
      const path = await pickSavePath(name, { name: tr(choice.kind), extensions: [choice.ext] });
      if (path === null) return;
      const made = codebook
        ? await makeCodebook(engine, file.id, choice.ext, chosen, path)
        : await engine.downloadData(file.id, { format: choice.ext as 'sav' | 'xlsx' | 'csv' | 'parquet', labels: choice.labels ?? false, ...(path ? { path } : {}) });
      if (typeof made.file !== 'string') download(made.file, name);
      const done = typeof made.file === 'string' ? t('Saved {name}.', { name: fileName(made.file) }) : t('Downloaded {name}.', { name });
      say([done, ...made.notes].join(' '), made.notes.length ? 'neutral' : 'success');
    } catch (error) {
      say(error instanceof Error ? error.message : t('The file was not made.'), 'danger');
    } finally {
      setBusy(false);
    }
  }

  const group = (title: string, about: string, choices: Choice[], codebook: boolean) => (
    <DropdownMenu.Group aria-label={title}>
      <DropdownMenu.Label className="px-2.5 pt-1.5 pb-1">
        <span className="block text-xs font-semibold tracking-wide text-muted uppercase">{title}</span>
        <span className="text-xs text-muted">{about}</span>
      </DropdownMenu.Label>
      {choices
        .filter((c) => !c.desktop || inDesktop())
        .map((c) => (
          <DropdownMenu.Item key={c.label} onSelect={() => void make(c, codebook)} className="flex cursor-default flex-col rounded-sm px-2.5 py-1.5 outline-none select-none data-highlighted:bg-sunken">
            <span className="text-sm">
              {tr(c.label)} <span className="text-muted">.{c.ext}</span>
            </span>
            <span className="text-xs text-muted">{tr(c.about)}</span>
          </DropdownMenu.Item>
        ))}
    </DropdownMenu.Group>
  );

  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger className={buttonClassName('secondary')} aria-busy={busy || undefined}>
        {busy ? t('Making the file…') : t('Download')}
        <Icon name="chevron" className="rotate-90" />
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content collisionPadding={8} align="end" sideOffset={4} className="z-70 max-h-(--radix-dropdown-menu-content-available-height) w-80 overflow-y-auto rounded-lg border border-divider bg-surface p-1 shadow-(--shadow-overlay)">
          {group(t('The data'), t('Every case, whether or not a filter is on.'), DATA, false)}
          <DropdownMenu.Separator className="my-1 h-px bg-divider" />
          {group(t('Codebook'), t('Every variable, its labels and its counts.'), CODEBOOK, true)}
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}
