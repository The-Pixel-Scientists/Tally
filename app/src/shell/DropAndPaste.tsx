// SPDX-License-Identifier: AGPL-3.0-or-later
//
// More ways in for data: drop files onto the window, or paste a table copied
// from a spreadsheet. In the desktop app the shell hands over the dropped
// files' paths, so the engine reads them in place; in a browser the files
// are sent up. A paste into a text field stays that field's.

import { useEffect, useRef, useState } from 'react';

import { useStore } from '../app/store.tsx';
import { Icon } from '../ui/icons.tsx';
import { inDesktop } from './desktop.ts';
import { t } from '../i18n/index.ts';

/** Whether pasted text looks like a table: a header and at least one row, in columns. */
export function looksLikeTable(text: string): boolean {
  const lines = text.replace(/\r/g, '').split('\n').filter((l) => l.trim());
  if (lines.length < 2) return false;
  const [head, some] = [lines[0]!, lines.slice(1, 6)];
  // From a spreadsheet, a file of commas or semicolons, or an assistant's table of | bars |.
  for (const mark of ['\t', ',', ';', '|']) {
    if (head.split(mark).length > 1 && some.every((l) => l.split(mark).length > 1)) return true;
  }
  if (some.length < 2) return false;
  // From a PDF or a report, lined up with spaces: as many cells in every row.
  const wide = head.trim().split(/\s{2,}/).length;
  if (wide > 1 && some.every((l) => l.trim().split(/\s{2,}/).length === wide)) return true;
  const words = head.trim().split(/\s+/).length;
  if (words > 1 && some.every((l) => l.trim().split(/\s+/).length === words && /(^|\s)[£$€]?-?\d[\d.,]*%?(\s|$)/.test(l))) return true;
  // One column of a spreadsheet.
  return lines.every((l) => l.length <= 60 && !/[.!?:]$/.test(l.trim()));
}

const typing = (el: EventTarget | null) => el instanceof HTMLElement && (el.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(el.tagName));

export function DropAndPaste() {
  const { engine, openSeveral, pasteTable, say } = useStore();
  const [over, setOver] = useState(false);
  const depth = useRef(0);

  // Paste a table anywhere but a text field or the grid, which takes it in at a cell (DataGrid.tsx).
  useEffect(() => {
    if (!engine) return;
    const onPaste = (e: ClipboardEvent) => {
      if (e.defaultPrevented || typing(e.target) || document.querySelector('[role=dialog]')) return;
      const text = e.clipboardData?.getData('text/plain') ?? '';
      if (!text.trim()) return;
      if (!looksLikeTable(text)) {
        say(t('What you pasted does not look like a table, so nothing was made of it. A table has a row of headings, and a row or more under it.'), 'danger');
        return;
      }
      e.preventDefault();
      void pasteTable(text);
    };
    window.addEventListener('paste', onPaste);
    return () => window.removeEventListener('paste', onPaste);
  }, [engine, pasteTable, say]);

  // Drop files: the shell's paths in the desktop app, the browser's files otherwise.
  useEffect(() => {
    if (!engine) return;
    if (inDesktop()) {
      let stop: (() => void) | undefined;
      let live = true;
      void import('@tauri-apps/api/webview').then(({ getCurrentWebview }) =>
        getCurrentWebview()
          .onDragDropEvent((e) => {
            const event = e.payload;
            if (event.type === 'enter' || event.type === 'over') setOver(true);
            else if (event.type === 'leave') setOver(false);
            else {
              setOver(false);
              void openSeveral(event.paths);
            }
          })
          .then((unlisten) => (live ? (stop = unlisten) : unlisten())),
      );
      return () => {
        live = false;
        stop?.();
      };
    }
    const hasFiles = (e: DragEvent) => Array.from(e.dataTransfer?.types ?? []).includes('Files');
    const enter = (e: DragEvent) => {
      if (!hasFiles(e)) return;
      e.preventDefault();
      depth.current += 1;
      setOver(true);
    };
    const overIt = (e: DragEvent) => {
      if (!hasFiles(e)) return;
      e.preventDefault();
      if (e.dataTransfer) e.dataTransfer.dropEffect = 'copy';
    };
    const leave = (e: DragEvent) => {
      if (!hasFiles(e)) return;
      depth.current = Math.max(0, depth.current - 1);
      if (depth.current === 0) setOver(false);
    };
    const drop = (e: DragEvent) => {
      if (!hasFiles(e)) return;
      e.preventDefault();
      depth.current = 0;
      setOver(false);
      void openSeveral(Array.from(e.dataTransfer?.files ?? []));
    };
    window.addEventListener('dragenter', enter);
    window.addEventListener('dragover', overIt);
    window.addEventListener('dragleave', leave);
    window.addEventListener('drop', drop);
    return () => {
      window.removeEventListener('dragenter', enter);
      window.removeEventListener('dragover', overIt);
      window.removeEventListener('dragleave', leave);
      window.removeEventListener('drop', drop);
    };
  }, [engine, openSeveral]);

  if (!over) return null;
  return (
    <div aria-hidden="true" className="pointer-events-none fixed inset-0 z-50 grid place-items-center bg-canvas/70 p-6 backdrop-blur-[2px]">
      <div className="flex flex-col items-center gap-2 rounded-xl border-2 border-dashed border-accent bg-surface px-10 py-8 text-center shadow-(--shadow-overlay)">
        <Icon name="plus" />
        <p className="text-lg font-semibold">{t('Drop to open')}</p>
        <p className="text-sm text-muted">{t('CSV, SPSS, jamovi, Stata, SAS, R, Excel, OpenDocument, JSON, Parquet, SQLite and Fairfold snapshots')}</p>
      </div>
    </div>
  );
}
