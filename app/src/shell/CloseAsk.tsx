// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Asked when the window closes, or Tally quits, with work not saved as a
// project (#157): Save, Don't save, or Cancel to keep working.

import { useEffect, useState } from 'react';

import { Button } from '../fairfold/Button.tsx';
import { Dialog } from '../fairfold/dialog/Dialog.tsx';
import { useStore } from '../app/store.tsx';
import { useUnsavedSortings } from '../data/sortDrafts.ts';
import { t } from '../i18n/index.ts';

export function CloseAsk({ quitting, onAnswer }: { quitting: boolean | null; onAnswer: (close: boolean) => void }) {
  const { file, files, saveProject, unsaved } = useStore();
  const [saving, setSaving] = useState(false);
  // Answers sorted by hand and not saved in the file yet are lost by closing, so they are asked about first.
  const sortings = useUnsavedSortings().filter((s) => files.some((f) => f.id === s.file));
  const [letGo, setLetGo] = useState(false);
  useEffect(() => {
    if (quitting === null) setLetGo(false);
  }, [quitting]);
  const name = file?.project?.path.split(/[\\/]/).at(-1) ?? file?.name ?? t('this file');
  if (sortings.length > 0 && !letGo)
    return (
      <Dialog
        open={quitting !== null}
        onOpenChange={(open) => {
          if (!open) onAnswer(false);
        }}
        title={t('Some sorted answers are not saved')}
        description={t('Closing now loses the sorting of {names}. To keep it, choose Go back, then Save in Data, Sort answers.', { names: sortings.map((s) => `${s.question} (${files.find((f) => f.id === s.file)?.name})`).join(', ') })}
        actions={
          <>
            <Button onClick={() => (unsaved ? setLetGo(true) : onAnswer(true))}>{t('Lose it and close')}</Button>
            <Button variant="primary" onClick={() => onAnswer(false)}>
              {t('Go back')}
            </Button>
          </>
        }
      />
    );
  return (
    <Dialog
      open={quitting !== null}
      onOpenChange={(open) => {
        if (!open && !saving) onAnswer(false);
      }}
      title={t('Save the changes to {name}?', { name })}
      description={quitting ? t('Tally is about to quit. Changes you don’t save are kept in Tally, but not in the project file.') : t('This window is about to close. Changes you don’t save are kept in Tally, but not in the project file.')}
      actions={
        <>
          <Button variant="quiet" onClick={() => onAnswer(false)} aria-disabled={saving || undefined}>
            {t('Cancel')}
          </Button>
          <Button onClick={() => onAnswer(true)} aria-disabled={saving || undefined}>
            {t('Don’t save')}
          </Button>
          <Button
            variant="primary"
            aria-disabled={saving || undefined}
            onClick={async () => {
              if (saving) return;
              setSaving(true);
              const saved = await saveProject();
              setSaving(false);
              if (saved) onAnswer(true);
            }}
          >
            {saving ? t('Saving…') : t('Save')}
          </Button>
        </>
      }
    />
  );
}
