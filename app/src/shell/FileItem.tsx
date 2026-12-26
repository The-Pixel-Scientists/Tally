// SPDX-License-Identifier: AGPL-3.0-or-later
//
// One file in the side column: open it, rename it in place (double-click or
// F2), copy it, or remove it (Delete, with Undo). Two files with the same
// name say what differs, so they can be told apart.

import { DropdownMenu } from 'radix-ui';
import { useEffect, useRef, useState } from 'react';

import { cx } from '../fairfold/cx.ts';
import { useStore } from '../app/store.tsx';
import type { FileSummary } from '../engine/types.ts';
import { cutApart } from '../ui/cutApart.ts';
import { Icon } from '../ui/icons.tsx';
import { locale, plural, t } from '../i18n/index.ts';

// Kept, as making one takes a thousand times as long as using it, and the list is drawn again with every change.
const clocks = new Map<string, Intl.DateTimeFormat>();

/** When a file was opened: the day only if it was not today, since the column is narrow, and the seconds when asked. */
const time = (iso: string, seconds = false) => {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  const today = d.toDateString() === new Date().toDateString();
  const key = `${locale()} ${today} ${seconds}`;
  if (!clocks.has(key)) clocks.set(key, new Intl.DateTimeFormat(locale(), { ...(!today && { day: 'numeric', month: 'short' }), hour: '2-digit', minute: '2-digit', ...(seconds && { second: '2-digit' }) }));
  return clocks.get(key)!.format(d);
};

/** What tells this file apart from others with the same name. */
export function distinguish(f: FileSummary, all: FileSummary[]): string | null {
  const twins = all.filter((x) => x.id !== f.id && x.name === f.name);
  if (twins.length === 0) return null;
  const from = f.source.file_name;
  // The column is narrow, so a long name keeps the part that differs.
  if (from && twins.every((t) => t.source.file_name !== from)) return t('from {file}', { file: cutApart(from, twins.map((t) => t.source.file_name ?? ''), 24) });
  const sameMinute = twins.some((x) => time(x.created_at) === time(f.created_at));
  return t('opened {time}', { time: time(f.created_at, sameMinute) });
}

const item = 'flex cursor-default items-center gap-2 rounded-sm px-2.5 py-1.5 text-sm outline-none select-none data-highlighted:bg-sunken';

/** onOpen: the file was chosen, whether or not it is the one already open. */
export function FileItem({ f, all, onOpen }: { f: FileSummary; all: FileSummary[]; onOpen: () => void }) {
  const { file, openFile, renameFile, duplicateFile, removeFile } = useStore();
  const [editing, setEditing] = useState(false);
  const [name, setName] = useState(f.name);
  const input = useRef<HTMLInputElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const current = file?.id === f.id;
  const tell = distinguish(f, all);

  useEffect(() => {
    if (editing) input.current?.select();
  }, [editing]);

  const startRename = () => {
    setName(f.name);
    setEditing(true);
  };
  const finish = (keep: boolean) => {
    setEditing(false);
    if (keep && name.trim() && name.trim() !== f.name) void renameFile(f.id, name.trim());
    requestAnimationFrame(() => button.current?.focus());
  };

  return (
    <li className="group relative">
      {editing ? (
        <form
          className="px-1 py-0.5"
          onSubmit={(e) => {
            e.preventDefault();
            finish(true);
          }}
        >
          <label className="sr-only" htmlFor={`rename-${f.id}`}>
            {t('New name for {name}', { name: f.name })}
          </label>
          <input
            id={`rename-${f.id}`}
            ref={input}
            value={name}
            onChange={(e) => setName(e.target.value)}
            onBlur={() => finish(true)}
            onKeyDown={(e) => {
              if (e.key === 'Escape') {
                e.preventDefault();
                finish(false);
              }
            }}
            className="w-full rounded-md border border-edge bg-surface px-2 py-1 text-sm"
          />
        </form>
      ) : (
        <button
          ref={button}
          type="button"
          aria-current={current ? 'true' : undefined}
          aria-keyshortcuts="F2 Delete"
          onClick={() => {
            onOpen();
            void openFile(f.id);
          }}
          onDoubleClick={startRename}
          onKeyDown={(e) => {
            if (e.key === 'F2') {
              e.preventDefault();
              startRename();
            } else if (e.key === 'Delete' || (e.key === 'Backspace' && e.metaKey)) {
              e.preventDefault();
              removeFile(f.id);
            }
          }}
          className={cx(
            'flex w-full flex-col rounded-md py-1.5 pr-9 pl-2.5 text-left transition-colors duration-(--motion-fast)',
            current ? 'bg-surface shadow-(--shadow-raised) ring-1 ring-divider' : 'hover:bg-sunken',
          )}
        >
          <span className={cx('truncate text-sm', current ? 'font-semibold' : 'text-ink')}>{f.name}</span>
          {/* What tells it from a file of the same name comes first, since the end of the line may not fit (#329). */}
          <span className="truncate text-xs text-muted">
            {tell && `${tell} · `}
            {plural(f.rows, '{n} case', '{n} cases')} · {plural(f.variables, '{n} variable', '{n} variables')}
          </span>
        </button>
      )}
      {!editing && (
        <DropdownMenu.Root>
          <DropdownMenu.Trigger
            className="absolute top-1.5 right-1.5 inline-flex size-7 items-center justify-center rounded-md text-muted opacity-0 group-focus-within:opacity-100 group-hover:opacity-100 hover:bg-sunken hover:text-ink data-[state=open]:opacity-100"
          >
            <span aria-hidden="true" className="text-base leading-none">
              ⋯
            </span>
            <span className="sr-only">{t('More for {name}', { name: f.name })}</span>
          </DropdownMenu.Trigger>
          <DropdownMenu.Portal>
            <DropdownMenu.Content collisionPadding={8} align="start" sideOffset={4} className="z-70 max-h-(--radix-dropdown-menu-content-available-height) overflow-y-auto min-w-44 rounded-lg border border-divider bg-surface p-1 shadow-(--shadow-overlay)">
              <DropdownMenu.Item className={item} onSelect={startRename}>
                {t('Rename')}
                <span className="ml-auto text-xs text-muted">F2</span>
              </DropdownMenu.Item>
              <DropdownMenu.Item className={item} onSelect={() => void duplicateFile(f.id)}>
                <Icon name="copy" />
                {t('Make a copy')}
              </DropdownMenu.Item>
              <DropdownMenu.Separator className="my-1 h-px bg-divider" />
              <DropdownMenu.Item className={cx(item, 'text-danger data-highlighted:bg-danger-soft')} onSelect={() => removeFile(f.id)}>
                <Icon name="trash" />
                {t('Remove')}
                <span className="ml-auto text-xs">{t('Delete')}</span>
              </DropdownMenu.Item>
            </DropdownMenu.Content>
          </DropdownMenu.Portal>
        </DropdownMenu.Root>
      )}
    </li>
  );
}
