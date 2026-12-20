// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The engine checks a file's size against this computer's free memory before
// reading it. When it may not fit, nothing has been read yet, and the person
// decides: open it anyway (the computer may slow down) or leave it.

import { Button } from '../fairfold/Button.tsx';
import { Dialog } from '../fairfold/dialog/Dialog.tsx';
import { useStore } from '../app/store.tsx';

export function TooBigDialog() {
  const { tooBig, answerTooBig } = useStore();
  return (
    <Dialog
      open={tooBig !== null}
      onOpenChange={(open) => {
        if (!open) answerTooBig(false);
      }}
      title={tooBig ? `Open ${tooBig.name}?` : 'Open this file?'}
      description={tooBig?.message}
      actions={
        <>
          <Button data-autofocus onClick={() => answerTooBig(false)}>
            Cancel
          </Button>
          <Button variant="primary" onClick={() => answerTooBig(true)}>
            Open anyway
          </Button>
        </>
      }
    />
  );
}
