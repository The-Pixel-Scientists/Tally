// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The folder the ticked variables are listed in. A folder is there while a
// variable names it, so there is nothing else to make, empty or delete.

import { useId, useState } from 'react';
import type { FormEvent } from 'react';

import { Button } from '../fairfold/Button.tsx';
import { Dialog } from '../fairfold/dialog/Dialog.tsx';
import { useStay } from '../app/stay.ts';
import { useStore } from '../app/store.tsx';
import type { DataFile, Variable } from '../engine/types.ts';
import { useRefused } from '../ui/Refused.tsx';
import { folderNames } from './folders.ts';
import { plural, t } from '../i18n/index.ts';

export function FolderDialog({ file, variables, onClose }: { file: DataFile; variables: Variable[]; onClose: () => void }) {
  const { transform } = useStore();
  useStay(onClose);
  const id = useId();
  const now = new Set(variables.map((v) => v.folder ?? ''));
  const [folder, setFolder] = useState(now.size === 1 ? [...now][0]! : '');
  const [saving, setSaving] = useState(false);
  const inSome = !now.has('') || now.size > 1;
  const { refuse, refused } = useRefused(folder.trim() || inSome ? null : t('Type a name for the folder first.'));

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (saving) return;
    if (!folder.trim() && !inSome) return refuse();
    setSaving(true);
    const ok = await transform({ op: 'variables', vars: variables.map((v) => v.name), folder: folder.trim() });
    setSaving(false);
    if (ok) onClose();
  }

  return (
    <Dialog
      open
      onOpenChange={(open) => !open && onClose()}
      title={plural(variables.length, 'Put {n} variable in a folder', 'Put {n} variables in a folder')}
      description={t('Folders keep a long list of variables in parts, here and wherever variables are chosen. The data stays as it is.')}
      actions={
        <>
          {refused}
          <Button onClick={onClose}>{t('Cancel')}</Button>
          <Button variant="primary" type="submit" form={`${id}-form`} aria-disabled={saving || (!folder.trim() && !inSome) || undefined}>
            {saving ? t('Saving…') : t('Save')}
          </Button>
        </>
      }
    >
      <form id={`${id}-form`} onSubmit={(e) => void submit(e)} className="grid gap-1">
        <label className="grid gap-1 text-sm font-semibold">
          {t('Folder')}
          <input
            value={folder}
            onChange={(e) => setFolder(e.target.value)}
            list={`${id}-folders`}
            maxLength={60}
            autoComplete="off"
            aria-describedby={inSome ? `${id}-out` : undefined}
            className="min-h-control w-full rounded-md border border-edge bg-surface px-2.5 text-sm"
          />
        </label>
        <datalist id={`${id}-folders`}>
          {folderNames(file.variables).map((name) => (
            <option key={name} value={name} />
          ))}
        </datalist>
        {inSome && (
          <p id={`${id}-out`} className="text-xs text-muted">
            {t('Leave it empty to take them out of their folder.')}
          </p>
        )}
      </form>
    </Dialog>
  );
}
