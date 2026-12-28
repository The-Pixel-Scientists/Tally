// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The changes made to the file, oldest first, with the way back. Where the
// engine keeps a history it can go back to before any step; otherwise only
// the newest change can be taken back.

import { useLayoutEffect, useRef } from 'react';

import { Button } from '../fairfold/Button.tsx';
import { useStore } from '../app/store.tsx';
import type { DataFile } from '../engine/types.ts';
import { Icon } from '../ui/icons.tsx';
import { locale, plural, t } from '../i18n/index.ts';

const time = (iso: string) => {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  const day: Intl.DateTimeFormatOptions = d.toDateString() === new Date().toDateString() ? {} : { day: 'numeric', month: 'short', year: 'numeric' };
  return d.toLocaleString(locale(), { ...day, hour: '2-digit', minute: '2-digit' });
};

export function StepsView({ file }: { file: DataFile }) {
  const { steps, undoChange, redoChange } = useStore();
  // The button pressed goes with its change, so the keyboard's place moves to the one that now does the same, or the other.
  const box = useRef<HTMLDivElement>(null);
  const pressed = useRef<{ does: 'undo' | 'redo'; button: HTMLElement } | null>(null);
  // Before the page is painted, not after: a press made in between would fall on nothing.
  useLayoutEffect(() => {
    // The file may be read again before the change is done: the button is still there then, and the place not lost yet.
    if (!pressed.current || pressed.current.button.isConnected) return;
    const was = pressed.current.does;
    pressed.current = null;
    if (!box.current || document.activeElement !== document.body) return;
    const button = (which: 'undo' | 'redo') => box.current?.querySelector<HTMLElement>(`[data-does="${which}"]`);
    const does = button(was) ? was : was === 'undo' ? 'redo' : 'undo';
    const next = button(does);
    if (!next) return;
    next.focus();
    // A second press may have been made before this one was done: that button goes in its turn.
    pressed.current = { does, button: next };
  }, [steps, file.redo]);
  const undo = (button: HTMLElement, to?: string) => {
    pressed.current = { does: 'undo', button };
    void undoChange(to);
  };

  // The engine's own history lets any step be gone back to; this session's list only the newest.
  const anyStep = file.steps !== undefined;
  // Made before the project was opened, or more changes ago than are kept: on record, with no way back.
  const earlier = file.earlier ?? [];

  const undone = file.redo && (
    <div className="flex max-w-3xl items-center gap-4 py-2.5">
      <span className="min-w-0 flex-1 text-left text-sm text-muted">{t('Undone: {change}', { change: file.redo })}</span>
      <Button
        data-does="redo"
        onClick={(e) => {
          pressed.current = { does: 'redo', button: e.currentTarget };
          void redoChange();
        }}
      >
        {t('Redo')}
      </Button>
    </div>
  );

  if (steps.length + earlier.length === 0)
    return (
      <div ref={box} className="flex flex-1 flex-col items-center justify-center gap-2 p-10 text-center">
        <Icon name="check" className="size-8 text-muted" />
        <h2 className="text-lg font-semibold">{t('No changes yet')}</h2>
        <p className="max-w-sm text-muted">{t('Changes you make to {name}, from the Change menu or on the grid, are listed here, and can be taken back.', { name: file.name })}</p>
        {undone}
      </div>
    );

  return (
    <div ref={box} className="min-h-0 flex-1 overflow-auto px-7 py-5">
      <ol aria-label={t('Changes to {name}', { name: file.name })} className="flex max-w-3xl flex-col">
        {[...earlier, ...steps].map((st, at) => {
          const i = at - earlier.length;
          const newest = i === steps.length - 1;
          return (
            <li key={st.id} className="flex items-center gap-4 border-b border-divider py-2.5">
              <span className="w-8 shrink-0 text-right text-xs text-muted tabular-nums">{at + 1}</span>
              <span className="min-w-0 flex-1">
                <span className="block text-sm">{st.say}</span>
                <span className="text-xs text-muted">
                  {time(st.at)}
                  {st.by === 'assistant' && ` · ${t('by your assistant')}`}
                </span>
              </span>
              {i < 0 ? null : newest ? (
                <Button data-does="undo" onClick={(e) => undo(e.currentTarget)}>
                  {t('Undo')}
                </Button>
              ) : (
                anyStep && (
                  <Button variant="quiet" onClick={(e) => undo(e.currentTarget, st.id)}>
                    {t('Go back to before this')}
                    <span className="sr-only">, {plural(steps.length - i, 'undoing {n} change', 'undoing {n} changes')}</span>
                  </Button>
                )
              )}
            </li>
          );
        })}
      </ol>
      {undone}
      {earlier.length > 0 && (
        <p className="mt-3 max-w-3xl text-sm text-muted">
          {steps.length === 0
            ? t('These changes are kept as a record and can no longer be undone. Undo starts afresh when a project is opened, and goes back 20 changes.')
            : plural(earlier.length, 'The first change is kept as a record and can no longer be undone. Undo starts afresh when a project is opened, and goes back 20 changes.', 'The first {n} changes are kept as a record and can no longer be undone. Undo starts afresh when a project is opened, and goes back 20 changes.')}
        </p>
      )}
      {!anyStep && steps.length > 1 && <p className="mt-3 max-w-3xl text-sm text-muted">{t('Only the newest change can be taken back for now.')}</p>}
    </div>
  );
}
