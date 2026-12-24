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
  const tabs = lines[0]!.split('\t').length;
  if (tabs > 1) return lines.slice(1, 6).every((l) => l.split('\t').length > 1);
  return lines[0]!.split(',').length > 1 && lines.slice(1, 6).every((l) => l.split(',').length > 1);
}

const typing = (el: EventTarget | null) => el instanceof HTMLElement && (el.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(el.tagName));

export function DropAndPaste() {
  const { engine, upload, openPath, pasteTable } = useStore();
  const [over, setOver] = useState(false);
  const depth = useRef(0);

  // Paste a table anywhere but a text field or the grid, which takes it in at a cell (DataGrid.tsx).
  useEffect(() => {
    if (!engine) return;
    const onPaste = (e: ClipboardEvent) => {
      if (e.defaultPrevented || typing(e.target) || document.querySelector('[role=dialog]')) return;
      const text = e.clipboardData?.getData('text/plain') ?? '';
      if (!looksLikeTable(text)) return;
      e.preventDefault();
      void pasteTable(text);
    };
    window.addEventListener('paste', onPaste);
    return () => window.removeEventListener('paste', onPaste);
  }, [engine, pasteTable]);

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
              void (async () => {
                for (const path of event.paths) await openPath(path);
              })();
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
      const files = Array.from(e.dataTransfer?.files ?? []);
      void (async () => {
        for (const f of files) await upload(f);
      })();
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
  }, [engine, upload, openPath]);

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
