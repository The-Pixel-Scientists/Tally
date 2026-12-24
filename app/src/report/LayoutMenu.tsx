// SPDX-License-Identifier: AGPL-3.0-or-later
//
// What a report is laid out by, each set once or never, so they share one
// button (#416): the theme its downloads take, a template of headings and
// notes, and another file's report to repeat.

import { DropdownMenu } from 'radix-ui';
import { useRef } from 'react';
import type { ReactNode } from 'react';

import { buttonClassName } from '../fairfold/Button.tsx';
import { Icon } from '../ui/icons.tsx';
import { useReplay } from './ReportItems.tsx';
import { useTemplates } from './TemplateMenu.tsx';
import { useThemeChoice } from './ThemeMenu.tsx';
import { t } from '../i18n/index.ts';

const box = 'z-70 max-h-(--radix-dropdown-menu-content-available-height) max-w-(--radix-dropdown-menu-content-available-width) overflow-y-auto rounded-lg border border-divider bg-surface p-1 shadow-(--shadow-overlay)';

function Part({ title, about, children }: { title: string; about: string; children: ReactNode }) {
  return (
    <DropdownMenu.Sub>
      <DropdownMenu.SubTrigger textValue={title} className="flex cursor-default items-center justify-between gap-4 rounded-sm px-2.5 py-1.5 outline-none select-none data-highlighted:bg-sunken data-[state=open]:bg-sunken">
        <span className="grid">
          <span className="text-sm font-medium">{title}</span>
          <span className="text-xs text-muted">{about}</span>
        </span>
        <Icon name="chevron" className="size-3.5 text-muted" />
      </DropdownMenu.SubTrigger>
      <DropdownMenu.Portal>
        <DropdownMenu.SubContent collisionPadding={8} sideOffset={4} className={`${box} w-80`}>
          {children}
        </DropdownMenu.SubContent>
      </DropdownMenu.Portal>
    </DropdownMenu.Sub>
  );
}

export function LayoutMenu({ onAdded }: { onAdded: (firstId: string) => void }) {
  const button = useRef<HTMLButtonElement>(null);
  const theme = useThemeChoice(button);
  const templates = useTemplates(onAdded);
  const replay = useReplay();
  const busy = templates.busy || replay.busy;
  return (
    <>
      <DropdownMenu.Root>
        <DropdownMenu.Trigger ref={button} className={buttonClassName('secondary')} aria-busy={busy || undefined}>
          {replay.busy ? t('Running…') : templates.busy ? t('Adding…') : t('Layout')}
          <Icon name="chevron" className="rotate-90" />
        </DropdownMenu.Trigger>
        <DropdownMenu.Portal>
          <DropdownMenu.Content collisionPadding={8} align="end" sideOffset={4} className={`${box} w-72`}>
            <Part title={t('Theme: {name}', { name: theme.name })} about={t('Colours, type and logo of every download')}>
              {theme.items}
            </Part>
            <Part title={t('Template')} about={t('Headings and notes to start from')}>
              {templates.items}
            </Part>
            {replay.items && (
              <Part title={t('Repeat from another file')} about={t('Its analyses, run again on this one')}>
                {replay.items}
              </Part>
            )}
          </DropdownMenu.Content>
        </DropdownMenu.Portal>
      </DropdownMenu.Root>
      {theme.around}
    </>
  );
}
