// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The Change menu on the Data workspace: every change in changes.ts, under one
// of five headings that each open a list (#416), and the two with a dialog of
// their own: SPSS syntax and adding from another file. Sorting open-text
// answers has a view of its own in the workspace. Find anything opens any of
// them too, by way of the store.

import { DropdownMenu } from 'radix-ui';
import { useEffect, useRef, useState } from 'react';

import { buttonClassName } from '../fairfold/Button.tsx';
import { cx } from '../fairfold/cx.ts';
import { useStore } from '../app/store.tsx';
import type { DataFile } from '../engine/types.ts';
import { useFocusBack } from '../ui/focusBack.ts';
import { Icon } from '../ui/icons.tsx';
import { AddFileDialog } from './AddFileDialog.tsx';
import { ChangeDialog } from './ChangeDialog.tsx';
import { CHANGES, OWN } from './changes.ts';
import type { Change } from './changes.ts';
import { SyntaxDialog } from './SyntaxDialog.tsx';
import { msg, t, tr } from '../i18n/index.ts';

/** Each heading, and some of what is under it, so the menu can be read at a glance. */
const GROUPS = [
  { group: 'Variables', label: msg('Variables'), holds: msg('Compute, make a scale, delete') },
  { group: 'Values', label: msg('Values'), holds: msg('Recode, bands, missing codes') },
  { group: 'Dates and times', label: msg('Dates and times'), holds: msg('Time between, age, by the month') },
  { group: 'Cases', label: msg('Cases'), holds: msg('Sort, add, delete copies') },
  { group: 'Weights and filters', label: msg('Weights and filters'), holds: msg('Weight, select, split the output') },
  { group: 'Combine and reshape files', label: msg('Combine and reshape files'), holds: msg('Add a file, summarise, restructure') },
] as const;
const itemClassName = 'flex cursor-default items-center rounded-sm px-2.5 py-1.5 text-sm outline-none select-none data-highlighted:bg-sunken data-[state=open]:bg-sunken';
const boxClassName = 'z-70 max-h-(--radix-dropdown-menu-content-available-height) max-w-(--radix-dropdown-menu-content-available-width) min-w-64 overflow-y-auto rounded-lg border border-divider bg-surface p-1 shadow-(--shadow-overlay)';

/** onSort opens the view for sorting answers; onSorting, once the menu has gone, puts the keyboard in it. */
export function ChangeMenu({ file, onSort, onSorting }: { file: DataFile; onSort: () => void; onSorting: () => void }) {
  const { wantedChange, setWantedChange } = useStore();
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
  // Asked for from Find anything.
  useEffect(() => {
    if (wantedChange === null) return;
    setWantedChange(null);
    if (wantedChange === OWN.sort) {
      onSort();
      setTimeout(onSorting); // once its view is there
    } else setOpen(wantedChange === OWN.add ? 'add' : wantedChange === OWN.syntax ? 'syntax' : (CHANGES.find((c) => c.title === wantedChange) ?? null));
  }, [wantedChange, setWantedChange, onSort, onSorting]);
  const item = (title: string, onSelect: () => void) => (
    <DropdownMenu.Item key={title} onSelect={onSelect} className={itemClassName}>
      {tr(title)}…
    </DropdownMenu.Item>
  );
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
            className={boxClassName}
          >
            {GROUPS.map(({ group, label, holds }) => (
              <DropdownMenu.Sub key={group}>
                <DropdownMenu.SubTrigger textValue={tr(label)} className={cx(itemClassName, 'justify-between gap-4')}>
                  <span className="grid">
                    <span className="font-medium">{tr(label)}</span>
                    <span className="text-xs text-muted">{tr(holds)}</span>
                  </span>
                  <Icon name="chevron" className="size-3.5 text-muted" />
                </DropdownMenu.SubTrigger>
                <DropdownMenu.Portal>
                  <DropdownMenu.SubContent collisionPadding={8} sideOffset={4} className={boxClassName}>
                    {group === 'Combine and reshape files' && item(OWN.add, () => show('add'))}
                    {CHANGES.filter((c) => c.group === group).map((c) => item(c.title, () => show(c)))}
                    {group === 'Values' && item(OWN.sort, () => ((sorting.current = true), onSort()))}
                  </DropdownMenu.SubContent>
                </DropdownMenu.Portal>
              </DropdownMenu.Sub>
            ))}
            <DropdownMenu.Separator className="my-1 h-px bg-divider" />
            {item(OWN.syntax, () => show('syntax'))}
          </DropdownMenu.Content>
        </DropdownMenu.Portal>
      </DropdownMenu.Root>
      {open === 'syntax' && <SyntaxDialog file={file} onClose={close} />}
      {open === 'add' && <AddFileDialog file={file} onClose={close} />}
      {open && typeof open !== 'string' && <ChangeDialog key={open.title} change={open} file={file} onClose={close} />}
    </>
  );
}
