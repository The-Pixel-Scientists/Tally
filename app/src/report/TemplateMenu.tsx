// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Adds a report template's headings and notes at the end of the Report (#103).

import { DropdownMenu } from 'radix-ui';
import { useState } from 'react';

import { buttonClassName } from '../fairfold/Button.tsx';
import { useStore } from '../app/store.tsx';
import { Icon } from '../ui/icons.tsx';
import { TEMPLATES, type ReportTemplate } from './templates.ts';

export function TemplateMenu({ onAdded }: { onAdded?: (firstId: string) => void }) {
  const { addToReport, say } = useStore();
  const [busy, setBusy] = useState(false);

  async function use(template: ReportTemplate) {
    setBusy(true);
    try {
      let first: string | undefined;
      // One at a time, so they keep the template's order.
      for (const item of template.items) {
        const made = await addToReport(item.kind, item.text);
        if (!made) return;
        first ??= made.id;
      }
      say(`Added the ${template.label.toLowerCase()} headings at the end. Move your results under them, and write over the notes in italics.`, 'success');
      if (first) onAdded?.(first);
    } finally {
      setBusy(false);
    }
  }

  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger className={buttonClassName('secondary')} aria-busy={busy || undefined}>
        {busy ? 'Adding…' : 'Template'}
        <Icon name="chevron" className="rotate-90" />
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content align="end" sideOffset={4} className="z-50 w-80 rounded-lg border border-divider bg-surface p-1 shadow-(--shadow-overlay)">
          <DropdownMenu.Label className="px-2.5 py-1.5 text-xs text-muted">Headings and notes to start a report, added at the end</DropdownMenu.Label>
          {TEMPLATES.map((t) => (
            <DropdownMenu.Item key={t.id} disabled={busy} onSelect={() => void use(t)} className="flex cursor-default flex-col rounded-sm px-2.5 py-1.5 outline-none select-none data-highlighted:bg-sunken">
              <span className="text-sm">{t.label}</span>
              <span className="text-xs text-muted">{t.about}</span>
            </DropdownMenu.Item>
          ))}
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}
