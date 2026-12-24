// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Adds a report template's headings and notes at the end of the Report (#103).

import { DropdownMenu } from 'radix-ui';
import { useState } from 'react';

import { buttonClassName } from '../fairfold/Button.tsx';
import { useStore } from '../app/store.tsx';
import { Icon } from '../ui/icons.tsx';
import { TEMPLATES, type ReportTemplate } from './templates.ts';
import { t, tr } from '../i18n/index.ts';

/** The templates as a menu's items, for whichever menu they are in. */
export function useTemplates(onAdded?: (firstId: string) => void) {
  const { addToReport, say } = useStore();
  const [busy, setBusy] = useState(false);

  async function use(template: ReportTemplate) {
    setBusy(true);
    try {
      let first: string | undefined;
      // One at a time, so they keep the template's order.
      for (const item of template.items) {
        const made = await addToReport(item.kind, item.kind === 'note' ? `*${tr(item.text)}*` : tr(item.text));
        if (!made) return;
        first ??= made.id;
      }
      say(t('Added the {template} headings at the end. Move your results under them, and write over the notes in italics.', { template: tr(template.label).toLowerCase() }), 'success');
      if (first) onAdded?.(first);
    } finally {
      setBusy(false);
    }
  }

  const items = (
    <>
      <DropdownMenu.Label className="px-2.5 py-1.5 text-xs text-muted">{t('Headings and notes to start a report, added at the end')}</DropdownMenu.Label>
      {TEMPLATES.map((template) => (
        <DropdownMenu.Item key={template.id} disabled={busy} onSelect={() => void use(template)} className="flex cursor-default flex-col rounded-sm px-2.5 py-1.5 outline-none select-none data-highlighted:bg-sunken">
          <span className="text-sm">{tr(template.label)}</span>
          <span className="text-xs text-muted">{tr(template.about)}</span>
        </DropdownMenu.Item>
      ))}
    </>
  );
  return { busy, items };
}

/** The templates on a button of their own, where the Report is still empty. */
export function TemplateMenu() {
  const { busy, items } = useTemplates();
  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger className={buttonClassName('secondary')} aria-busy={busy || undefined}>
        {busy ? t('Adding…') : t('Template')}
        <Icon name="chevron" className="rotate-90" />
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content collisionPadding={8} align="end" sideOffset={4} className="z-70 max-h-(--radix-dropdown-menu-content-available-height) overflow-y-auto w-80 rounded-lg border border-divider bg-surface p-1 shadow-(--shadow-overlay)">
          {items}
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}
