// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A project that could not be saved where it was asked to be: the disk is
// full or may not be written to, the folder has gone, or someone else has
// saved there since. The work is safe in Tally, and the person chooses
// another place, or saves there all the same when that can be done.

import { useStore } from '../app/store.tsx';
import { Button } from '../fairfold/Button.tsx';
import { Dialog } from '../fairfold/dialog/Dialog.tsx';
import { t } from '../i18n/index.ts';

export function NotSavedDialog() {
  const { notSaved, answerNotSaved } = useStore();
  return (
    <Dialog
      open={notSaved !== null}
      onOpenChange={(open) => {
        if (!open) answerNotSaved(null);
      }}
      title={t('The project was not saved')}
      description={notSaved ? `${notSaved.why} ${t('Your work is still in Tally.')}` : undefined}
      actions={
        <>
          <Button variant="quiet" onClick={() => answerNotSaved(null)}>
            {t('Cancel')}
          </Button>
          {notSaved?.over && <Button onClick={() => answerNotSaved('over')}>{notSaved.over === 'gone' ? t('Save it there again') : t('Replace theirs')}</Button>}
          <Button variant="primary" data-autofocus onClick={() => answerNotSaved('elsewhere')}>
            {t('Save somewhere else…')}
          </Button>
        </>
      }
    />
  );
}
