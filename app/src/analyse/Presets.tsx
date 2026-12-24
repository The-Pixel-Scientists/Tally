// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The Presets menu in an analysis's dialog, for Expert mode: use a saved set
// of settings, or save and manage them (src/analyse/presets.ts).

import { DropdownMenu } from 'radix-ui';
import { useId, useRef, useState } from 'react';

import { Button, buttonClassName } from '../fairfold/Button.tsx';
import { Dialog } from '../fairfold/dialog/Dialog.tsx';
import type { OptionValue, Procedure } from '../engine/types.ts';
import { useFocusBack } from '../ui/focusBack.ts';
import { Icon } from '../ui/icons.tsx';
import { removePreset, savePreset, startWith, usePresets } from './presets.ts';
import { t, tr } from '../i18n/index.ts';

const item = 'flex cursor-default items-center gap-2 rounded-sm px-2.5 py-1.5 text-sm outline-none select-none data-highlighted:bg-sunken';

export function Presets({ procedure, options, onUse }: { procedure: Procedure; options: Record<string, OptionValue>; onUse: (options: Record<string, OptionValue>, name: string) => void }) {
  const presets = usePresets(procedure.id);
  const [managing, setManaging] = useState(false);
  // The dialog opens from a menu item, so focus goes back to the Presets button when it closes.
  const trigger = useRef<HTMLButtonElement>(null);
  useFocusBack(managing, trigger);
  const manage = (open: boolean) => setManaging(open);
  if (procedure.options.length === 0) return null;

  return (
    <>
      <DropdownMenu.Root>
        <DropdownMenu.Trigger ref={trigger} className={buttonClassName('quiet')}>
          {t('Presets')}
          <Icon name="chevron" className="rotate-90" />
        </DropdownMenu.Trigger>
        <DropdownMenu.Portal>
          <DropdownMenu.Content collisionPadding={8} align="end" side="top" sideOffset={4} className="z-70 max-h-(--radix-dropdown-menu-content-available-height) overflow-y-auto w-72 rounded-lg border border-divider bg-surface p-1 shadow-(--shadow-overlay)">
            {presets.length > 0 ? (
              <>
                <DropdownMenu.Label className="px-2.5 py-1.5 text-xs text-muted">{t('Use saved settings')}</DropdownMenu.Label>
                {presets.map((p) => (
                  <DropdownMenu.Item key={p.name} className={item} onSelect={() => onUse(p.options, p.name)}>
                    <span className="flex-1">{p.name}</span>
                    {p.start && <span className="text-xs text-muted">{t('starting point')}</span>}
                  </DropdownMenu.Item>
                ))}
                <DropdownMenu.Separator className="my-1 h-px bg-divider" />
              </>
            ) : (
              <DropdownMenu.Label className="px-2.5 py-1.5 text-xs text-muted">{t('Save these options to use again on any file.')}</DropdownMenu.Label>
            )}
            <DropdownMenu.Item className={item} onSelect={() => setManaging(true)}>
              {presets.length > 0 ? t('Save or manage presets…') : t('Save these settings…')}
            </DropdownMenu.Item>
          </DropdownMenu.Content>
        </DropdownMenu.Portal>
      </DropdownMenu.Root>
      <ManagePresets open={managing} onOpenChange={manage} procedure={procedure} options={options} />
    </>
  );
}

function ManagePresets({ open, onOpenChange, procedure, options }: { open: boolean; onOpenChange: (open: boolean) => void; procedure: Procedure; options: Record<string, OptionValue> }) {
  const presets = usePresets(procedure.id);
  const [name, setName] = useState('');
  const [start, setStart] = useState(false);
  const id = useId();
  const field = useRef<HTMLInputElement>(null);
  const replaces = presets.some((p) => p.name.toLowerCase() === name.trim().toLowerCase());

  function save() {
    if (!name.trim()) return;
    savePreset(procedure.id, name, options, start);
    setName('');
    setStart(false);
    field.current?.focus();
  }

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title={t('Presets for {analysis}', { analysis: tr(procedure.title) })}
      description={t("A preset keeps this analysis's options, not its variables, so you can use it on any file.")}
      actions={
        <Button variant="primary" onClick={() => onOpenChange(false)}>
          {t('Done')}
        </Button>
      }
    >
      <form
        onKeyDown={(e) => e.stopPropagation()}
        className="flex flex-col gap-2"
        onSubmit={(e) => {
          // The dialog sits inside the analysis's own form in React's tree.
          e.preventDefault();
          e.stopPropagation();
          save();
        }}
      >
        <label htmlFor={`${id}-name`} className="text-sm font-medium">
          {t('Save the options as they are now')}
        </label>
        <div className="flex gap-2">
          <input
            ref={field}
            id={`${id}-name`}
            value={name}
            onChange={(e) => setName(e.target.value)}
            maxLength={60}
            placeholder={t('Name, such as “With effect sizes”')}
            className="min-h-control min-w-0 flex-1 rounded-md border border-edge bg-surface px-2.5 text-sm"
          />
          <Button type="submit" aria-disabled={!name.trim() || undefined}>
            {replaces ? t('Replace') : t('Save')}
          </Button>
        </div>
        <label className="inline-flex items-center gap-2 text-sm">
          <input type="checkbox" className="size-4 accent-(--color-accent)" checked={start} onChange={(e) => setStart(e.target.checked)} />
          {t('Open {analysis} with it from now on', { analysis: tr(procedure.title) })}
        </label>
      </form>

      {presets.length > 0 && (
        <fieldset className="mt-5 flex flex-col gap-1">
          <legend className="mb-1 text-sm font-medium">{t('Saved presets')}</legend>
          <label className="flex min-h-target items-center gap-2 text-sm">
            <input type="radio" name={`${id}-start`} className="size-4 accent-(--color-accent)" checked={!presets.some((p) => p.start)} onChange={() => startWith(procedure.id, null)} />
            <span className="flex-1 text-muted">{t("Open with Tally's defaults")}</span>
          </label>
          {presets.map((p) => (
            <div key={p.name} className="flex min-h-target items-center gap-2 text-sm">
              <label className="flex flex-1 items-center gap-2">
                <input type="radio" name={`${id}-start`} className="size-4 accent-(--color-accent)" checked={p.start === true} onChange={() => startWith(procedure.id, p.name)} />
                <span className="flex-1">
                  {p.name}
                  <span className="sr-only">{p.start ? t(', the starting point') : ''}</span>
                </span>
              </label>
              <button type="button" onClick={() => removePreset(procedure.id, p.name)} aria-label={t('Delete {name}', { name: p.name })} className="inline-flex size-7 items-center justify-center rounded-sm text-muted hover:bg-sunken hover:text-ink">
                <Icon name="trash" className="size-4" />
              </button>
            </div>
          ))}
        </fieldset>
      )}
    </Dialog>
  );
}
