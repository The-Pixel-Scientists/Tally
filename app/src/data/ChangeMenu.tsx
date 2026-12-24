// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The Change menu on the Data workspace: every change in changes.ts, in its
// group, each opening its dialog, and the two with a dialog of their own:
// SPSS syntax and adding from another file. Sorting open-text answers has a
// view of its own in the workspace.

import { DropdownMenu } from 'radix-ui';
import { useRef, useState } from 'react';

import { buttonClassName } from '../fairfold/Button.tsx';
import type { DataFile } from '../engine/types.ts';
import { useFocusBack } from '../ui/focusBack.ts';
import { Icon } from '../ui/icons.tsx';
import { AddFileDialog } from './AddFileDialog.tsx';
import { ChangeDialog } from './ChangeDialog.tsx';
import { CHANGES } from './changes.ts';
import type { Change } from './changes.ts';
import { SyntaxDialog } from './SyntaxDialog.tsx';
import { msg, t, tr } from '../i18n/index.ts';

const GROUPS = [msg('Make variables'), msg('Cases'), msg('How the file is read'), msg('Tidy')] as const;
const itemClassName = 'flex cursor-default items-center rounded-sm px-2.5 py-1.5 text-sm outline-none select-none data-highlighted:bg-sunken';

/** onSort opens the view for sorting answers; onSorting, once the menu has gone, puts the keyboard in it. */
export function ChangeMenu({ file, onSort, onSorting }: { file: DataFile; onSort: () => void; onSorting: () => void }) {
  const [open, setOpen] = useState<Change | 'syntax' | 'add' | null>(null);
  // The dialog opens from a menu item that is gone by the time it closes, so
  // focus goes back to the Change button rather than to the page.
  const trigger = useRef<HTMLButtonElement>(null);
  useFocusBack(open !== null, trigger);
  const close = () => setOpen(null);
  const sorting = useRef(false);
  // A menu hands the focus back a moment after it closes, which on a slow machine
  // is after the dialog has opened, and would take the keyboard out of it.
  const opening = useRef(false);
  const show = (next: Change | 'syntax' | 'add') => {
    opening.current = true;
    setOpen(next);
  };
  return (
    <>
      <DropdownMenu.Root>
        <DropdownMenu.Trigger ref={trigger} className={buttonClassName('secondary')}>
          {t('Change')}
          <Icon name="chevron" className="rotate-90" />
        </DropdownMenu.Trigger>
        <DropdownMenu.Portal>
          <DropdownMenu.Content
            onCloseAutoFocus={(e) => {
              if (opening.current) e.preventDefault();
              opening.current = false;
              if (!sorting.current) return;
              sorting.current = false;
              e.preventDefault();
              onSorting();
            }}
            collisionPadding={8}
            align="end"
            sideOffset={4}
            className="z-70 max-h-(--radix-dropdown-menu-content-available-height) min-w-64 overflow-y-auto rounded-lg border border-divider bg-surface p-1 shadow-(--shadow-overlay)"
          >
            {GROUPS.map((group, i) => (
              <DropdownMenu.Group key={group}>
                {i > 0 && <DropdownMenu.Separator className="my-1 h-px bg-divider" />}
                <DropdownMenu.Label className="px-2.5 pt-1.5 pb-1 text-xs font-semibold tracking-wide text-muted uppercase">{tr(group)}</DropdownMenu.Label>
                {CHANGES.filter((c) => c.group === group).map((c) => (
                  <DropdownMenu.Item key={c.title} onSelect={() => show(c)} className={itemClassName}>
                    {tr(c.title)}…
                  </DropdownMenu.Item>
                ))}
                {group === 'Make variables' && (
                  <DropdownMenu.Item onSelect={() => ((sorting.current = true), onSort())} className={itemClassName}>
                    {t('Sort open-text answers')}…
                  </DropdownMenu.Item>
                )}
                {group === 'Cases' && (
                  <DropdownMenu.Item onSelect={() => show('add')} className={itemClassName}>
                    {t('Add cases or variables from another file')}…
                  </DropdownMenu.Item>
                )}
                {group === 'How the file is read' && (
                  <DropdownMenu.Item onSelect={() => show('syntax')} className={itemClassName}>
                    {t('Use SPSS syntax')}…
                  </DropdownMenu.Item>
                )}
              </DropdownMenu.Group>
            ))}
          </DropdownMenu.Content>
        </DropdownMenu.Portal>
      </DropdownMenu.Root>
      {open === 'syntax' && <SyntaxDialog file={file} onClose={close} />}
      {open === 'add' && <AddFileDialog file={file} onClose={close} />}
      {open && typeof open !== 'string' && <ChangeDialog key={open.title} change={open} file={file} onClose={close} />}
    </>
  );
}
