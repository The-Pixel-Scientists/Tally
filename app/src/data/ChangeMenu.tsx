// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The Change menu on the Data workspace: every change in changes.ts, in its
// group, each opening its dialog.

import { DropdownMenu } from 'radix-ui';
import { useRef, useState } from 'react';

import { buttonClassName } from '../fairfold/Button.tsx';
import type { DataFile } from '../engine/types.ts';
import { useFocusBack } from '../ui/focusBack.ts';
import { Icon } from '../ui/icons.tsx';
import { ChangeDialog } from './ChangeDialog.tsx';
import { CHANGES } from './changes.ts';
import type { Change } from './changes.ts';
import { msg, t, tr } from '../i18n/index.ts';

const GROUPS = [msg('Make variables'), msg('Cases'), msg('How the file is read'), msg('Tidy')] as const;

export function ChangeMenu({ file }: { file: DataFile }) {
  const [open, setOpen] = useState<Change | null>(null);
  // The dialog opens from a menu item that is gone by the time it closes, so
  // focus goes back to the Change button rather than to the page.
  const trigger = useRef<HTMLButtonElement>(null);
  useFocusBack(open !== null, trigger);
  const close = () => setOpen(null);
  return (
    <>
      <DropdownMenu.Root>
        <DropdownMenu.Trigger ref={trigger} className={buttonClassName('secondary')}>
          {t('Change')}
          <Icon name="chevron" className="rotate-90" />
        </DropdownMenu.Trigger>
        <DropdownMenu.Portal>
          <DropdownMenu.Content align="end" sideOffset={4} className="z-50 max-h-(--radix-dropdown-menu-content-available-height) min-w-64 overflow-y-auto rounded-lg border border-divider bg-surface p-1 shadow-(--shadow-overlay)">
            {GROUPS.map((group, i) => (
              <DropdownMenu.Group key={group}>
                {i > 0 && <DropdownMenu.Separator className="my-1 h-px bg-divider" />}
                <DropdownMenu.Label className="px-2.5 pt-1.5 pb-1 text-xs font-semibold tracking-wide text-muted uppercase">{tr(group)}</DropdownMenu.Label>
                {CHANGES.filter((c) => c.group === group).map((c) => (
                  <DropdownMenu.Item
                    key={c.title}
                    onSelect={() => setOpen(c)}
                    className="flex cursor-default items-center rounded-sm px-2.5 py-1.5 text-sm outline-none select-none data-highlighted:bg-sunken"
                  >
                    {tr(c.title)}…
                  </DropdownMenu.Item>
                ))}
              </DropdownMenu.Group>
            ))}
          </DropdownMenu.Content>
        </DropdownMenu.Portal>
      </DropdownMenu.Root>
      {open && <ChangeDialog key={open.title} change={open} file={file} onClose={close} />}
    </>
  );
}
