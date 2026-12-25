// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The files the person removed, which the engine keeps for a week with their
// results: bring one back, or delete it now, for a file whose data should not
// stay on the computer or that takes up room.

import { useEffect, useRef, useState } from 'react';

import { useStore } from '../app/store.tsx';
import type { RemovedFile } from '../engine/types.ts';
import { Button } from '../fairfold/Button.tsx';
import { Dialog } from '../fairfold/dialog/Dialog.tsx';
import { locale, plural, t } from '../i18n/index.ts';

const day = (at: Date) => at.toLocaleDateString(locale(), { weekday: 'long', day: 'numeric', month: 'long' });

const room = (bytes: number) => {
  const mb = bytes / 1_048_576;
  return mb < 1 ? null : `${mb.toLocaleString(locale(), { maximumFractionDigits: mb < 10 ? 1 : 0 })} MB`;
};

export function RemovedFiles({ onClose }: { onClose: () => void }) {
  const { removedFiles, bringBack, forgetRemoved } = useStore();
  const { files, days } = removedFiles;
  const [asking, setAsking] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const list = useRef<HTMLUListElement>(null);

  // The last one gone, there is nothing left to choose.
  useEffect(() => {
    if (files.length === 0) onClose();
  }, [files.length, onClose]);

  // The question takes the place of the button pressed, and gives it back: the keyboard goes along.
  const [at, setAt] = useState<string | null>(null);
  useEffect(() => {
    if (at) list.current?.querySelector<HTMLElement>(`[data-file="${at}"] button`)?.focus();
  }, [at, asking]);

  const back = async (f: RemovedFile) => {
    setBusy(f.id);
    const came = await bringBack(f.id);
    setBusy(null);
    if (came) onClose();
  };
  const forget = async (f: RemovedFile) => {
    setBusy(f.id);
    await forgetRemoved(f.id);
    setBusy(null);
    setAsking(null);
    setAt(null);
    // The button pressed has gone with its file.
    requestAnimationFrame(() => list.current?.querySelector('button')?.focus());
  };

  return (
    <Dialog
      open
      wide
      onOpenChange={(open) => !open && onClose()}
      title={t('Removed files')}
      description={plural(days, 'A file you remove is kept on this computer for {n} day, with its results. Then it is deleted.', 'A file you remove is kept on this computer for {n} days, with its results. Then it is deleted.')}
      actions={<Button onClick={onClose}>{t('Close')}</Button>}
    >
      <ul ref={list} className="divide-y divide-divider">
        {files.map((f) => {
          const until = new Date(new Date(f.removed_at).getTime() + days * 86_400_000);
          return (
            <li key={f.id} data-file={f.id} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 py-2.5">
              <div className="min-w-0 flex-1 basis-60">
                <p className="truncate text-sm font-semibold">{f.name}</p>
                <p className="text-xs text-muted">
                  {[
                    plural(f.rows, '{n} case', '{n} cases'),
                    plural(f.variables, '{n} variable', '{n} variables'),
                    f.results > 0 && plural(f.results, '{n} result', '{n} results'),
                    room(f.size),
                    t('kept until {day}', { day: day(until) }),
                  ]
                    .filter(Boolean)
                    .join(' · ')}
                </p>
              </div>
              {asking === f.id ? (
                <div className="flex flex-wrap items-center gap-2" role="group" aria-label={t('Delete {name} for good?', { name: f.name })}>
                  <span className="text-sm">{t('Delete it for good?')}</span>
                  <Button onClick={() => setAsking(null)}>
                    {t('Keep it')}
                  </Button>
                  <Button variant="danger" aria-disabled={busy !== null || undefined} onClick={() => busy === null && void forget(f)}>
                    {t('Delete')}
                  </Button>
                </div>
              ) : (
                <div className="flex gap-2">
                  <Button aria-label={t('Delete {name} now', { name: f.name })} onClick={() => {
                      setAt(f.id);
                      setAsking(f.id);
                    }}>
                    {t('Delete now')}
                  </Button>
                  <Button aria-label={t('Bring back {name}', { name: f.name })} aria-disabled={busy !== null || undefined} onClick={() => busy === null && void back(f)}>
                    {t('Bring back')}
                  </Button>
                </div>
              )}
            </li>
          );
        })}
      </ul>
    </Dialog>
  );
}
