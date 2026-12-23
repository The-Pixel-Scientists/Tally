// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Download a codebook: every variable with its label, its values, the codes
// set as missing and how many cases have each. The engine writes it, in the
// report's theme; a PDF is laid out by the shell, so only the desktop app
// offers one.

import { DropdownMenu } from 'radix-ui';
import { useState } from 'react';

import { useStore } from '../app/store.tsx';
import type { DataFile } from '../engine/types.ts';
import { buttonClassName } from '../fairfold/Button.tsx';
import { themedPdf } from '../report/exportPdf.ts';
import { download, fileName, pickSavePath } from '../report/saveFile.ts';
import { engineTheme, themesFor, useThemes } from '../report/theme.ts';
import { inDesktop } from '../shell/desktop.ts';
import { Icon } from '../ui/icons.tsx';
import { msg, t, tr } from '../i18n/index.ts';

const FORMATS: { format: 'docx' | 'pdf' | 'xlsx' | 'html'; label: string; kind: string; about: string; desktop?: boolean }[] = [
  { format: 'docx', label: msg('Word document'), kind: msg('Word document'), about: msg('A table of the variables, then each one with its values.') },
  { format: 'pdf', label: msg('PDF'), kind: msg('PDF document'), about: msg('The same, laid out to print or share.'), desktop: true },
  { format: 'xlsx', label: msg('Excel workbook'), kind: msg('Excel workbook'), about: msg('A sheet of the variables and a sheet of their values.') },
  { format: 'html', label: msg('Web page'), kind: msg('Web page'), about: msg('One file for any browser.') },
];

export function CodebookMenu({ file }: { file: DataFile }) {
  const { engine, say } = useStore();
  const { chosen } = themesFor(file, useThemes());
  const [busy, setBusy] = useState(false);
  if (!engine) return null;

  async function make({ format, kind }: (typeof FORMATS)[number]) {
    if (!engine || busy) return;
    setBusy(true);
    try {
      const name = `${file.name.replace(/[^A-Za-z0-9 ._()-]+/g, '_').trim() || 'data'} codebook.${format}`;
      const path = await pickSavePath(name, { name: tr(kind), extensions: [format] });
      if (path === null) return;
      let made: Blob | string;
      let notes: string[] = [];
      if (format === 'pdf') {
        if (!path) throw new Error(t('PDFs are made in the desktop app.'));
        ({ path: made, notes } = await themedPdf(await engine.codebookBlocks(file.id), chosen, path));
      } else {
        // Fairfold is said outright, as null, so a theme the engine holds is not used.
        const theme = format === 'xlsx' ? undefined : chosen ? await engineTheme(chosen) : null;
        made = await engine.codebook(file.id, { format, ...(theme === undefined ? {} : { theme }), ...(path ? { path } : {}) });
      }
      if (typeof made === 'string') say([t('Saved {name}.', { name: fileName(made) }), ...notes].join(' '), notes.length ? 'neutral' : 'success');
      else {
        download(made, name);
        say(t('Downloaded {name}.', { name }), 'success');
      }
    } catch (error) {
      say(error instanceof Error ? error.message : t('The file was not made.'), 'danger');
    } finally {
      setBusy(false);
    }
  }

  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger className={buttonClassName('secondary')} aria-busy={busy || undefined}>
        {busy ? t('Making the file…') : t('Codebook')}
        <Icon name="chevron" className="rotate-90" />
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content align="end" sideOffset={4} className="z-50 w-80 rounded-lg border border-divider bg-surface p-1 shadow-(--shadow-overlay)">
          <DropdownMenu.Label className="px-2.5 pt-1.5 pb-1 text-xs text-muted">{t('Download every variable with its labels, missing codes and counts.')}</DropdownMenu.Label>
          {FORMATS.filter((f) => !f.desktop || inDesktop()).map((f) => (
            <DropdownMenu.Item key={f.format} onSelect={() => void make(f)} className="flex cursor-default flex-col rounded-sm px-2.5 py-1.5 outline-none select-none data-highlighted:bg-sunken">
              <span className="text-sm">
                {tr(f.label)} <span className="text-muted">.{f.format}</span>
              </span>
              <span className="text-xs text-muted">{tr(f.about)}</span>
            </DropdownMenu.Item>
          ))}
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}
