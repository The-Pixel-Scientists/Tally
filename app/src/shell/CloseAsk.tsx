// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Asked when the window closes, or Tally quits, with work not saved as a
// project (#157): Save, Don't save, or Cancel to keep working.

import { useState } from 'react';

import { Button } from '../fairfold/Button.tsx';
import { Dialog } from '../fairfold/dialog/Dialog.tsx';
import { useStore } from '../app/store.tsx';
import { t } from '../i18n/index.ts';

export function CloseAsk({ quitting, onAnswer }: { quitting: boolean | null; onAnswer: (close: boolean) => void }) {
  const { file, saveProject } = useStore();
  const [saving, setSaving] = useState(false);
  const name = file?.project?.path.split(/[\\/]/).at(-1) ?? file?.name ?? t('this file');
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
