// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The changes made to the file, oldest first, with the way back. Where the
// engine keeps a history it can go back to before any step; otherwise only
// the newest change can be taken back.

import { Button } from '../fairfold/Button.tsx';
import { useStore } from '../app/store.tsx';
import type { DataFile } from '../engine/types.ts';
import { Icon } from '../ui/icons.tsx';
import { locale, plural, t } from '../i18n/index.ts';

const time = (iso: string) => {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? '' : d.toLocaleTimeString(locale(), { hour: '2-digit', minute: '2-digit' });
};

export function StepsView({ file }: { file: DataFile }) {
  const { steps, undoChange } = useStore();
  // The engine's own history lets any step be gone back to; this session's list only the newest.
  const anyStep = file.steps !== undefined;

  if (steps.length === 0)
    return (
      <div className="flex flex-1 flex-col items-center justify-center gap-2 p-10 text-center">
        <Icon name="check" className="size-8 text-muted" />
        <h2 className="text-lg font-semibold">{t('No changes yet')}</h2>
        <p className="max-w-sm text-muted">{t('Changes you make to {name}, from the Change menu or on the grid, are listed here, and can be taken back.', { name: file.name })}</p>
      </div>
    );

  return (
    <div className="min-h-0 flex-1 overflow-auto px-7 py-5">
      <ol aria-label={t('Changes to {name}', { name: file.name })} className="flex max-w-3xl flex-col">
        {steps.map((st, i) => {
          const newest = i === steps.length - 1;
          return (
            <li key={st.id} className="flex items-center gap-4 border-b border-divider py-2.5">
              <span className="w-8 shrink-0 text-right text-xs text-muted tabular-nums">{i + 1}</span>
              <span className="min-w-0 flex-1">
                <span className="block text-sm">{st.say}</span>
                <span className="text-xs text-muted">
                  {time(st.at)}
                  {st.by === 'assistant' && ` · ${t('by your assistant')}`}
                </span>
              </span>
              {newest ? (
                <Button onClick={() => void undoChange()}>{t('Undo')}</Button>
              ) : (
                anyStep && (
                  <Button variant="quiet" onClick={() => void undoChange(st.id)}>
                    {t('Go back to before this')}
                    <span className="sr-only">, {plural(steps.length - i, 'undoing {n} change', 'undoing {n} changes')}</span>
                  </Button>
                )
              )}
            </li>
          );
        })}
      </ol>
      {!anyStep && steps.length > 1 && <p className="mt-3 max-w-3xl text-sm text-muted">{t('Only the newest change can be taken back for now.')}</p>}
    </div>
  );
}
