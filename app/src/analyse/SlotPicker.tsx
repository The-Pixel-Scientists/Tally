// SPDX-License-Identifier: AGPL-3.0-or-later
//
// One slot of an analysis, such as "Variables" or "Grouping variable": the
// variables chosen for it, and a list to add more from. The list holds only
// variables whose type and measure the slot takes, and says how many it left
// out and why.

import { Popover } from 'radix-ui';
import { useId, useMemo, useRef, useState } from 'react';

import { cx } from '../fairfold/cx.ts';
import type { Slot, Variable } from '../engine/types.ts';
import { Icon, MeasureIcon, useMeasureWords } from '../ui/icons.tsx';
import { cutApart } from '../ui/cutApart.ts';
import { fits, slotLimit } from './spec.ts';
import { msg, plural, t, tr } from '../i18n/index.ts';

const TYPE_WORDS = { number: msg('Number'), text: msg('Text'), date: msg('Date') } as const;

/** "nominal, ordinal or scale". Not Intl.ListFormat: Chromium lacks it for some languages. */
const orList = (words: string[]) => (words.length < 2 ? words.join('') : t('{list} or {last}', { list: words.slice(0, -1).join(', '), last: words.at(-1)! }));

export function SlotPicker({ slot, variables, chosen, onChange }: { slot: Slot; variables: Variable[]; chosen: string[]; onChange: (names: string[]) => void }) {
  const measureWords = useMeasureWords();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [active, setActive] = useState(0);
  const listId = useId();
  const labelId = useId();
  const input = useRef<HTMLInputElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const box = useRef<HTMLFieldSetElement>(null);
  const clickedAway = useRef(false);
  const full = slot.max !== null && chosen.length >= slot.max;

  const eligible = useMemo(() => variables.filter((v) => fits(slot, v)), [variables, slot]);
  const left = variables.length - eligible.length;
  const q = query.trim().toLowerCase();
  const offered = eligible.filter((v) => !chosen.includes(v.name) && (!q || v.name.toLowerCase().includes(q) || v.label.toLowerCase().includes(q)));

  const add = (name: string) => {
    const next = slot.max === 1 ? [name] : [...chosen, name];
    onChange(next);
    setQuery('');
    setActive(0);
    if (slot.max !== null && next.length >= slot.max) setOpen(false);
  };
  const byName = new Map(variables.map((v) => [v.name, v]));
  const labels = variables.map((v) => v.label);

  return (
    <fieldset ref={box} className="flex flex-col gap-2">
      <legend id={labelId} className="mb-2 flex w-full items-baseline justify-between gap-3">
        <span className="font-semibold">{tr(slot.label)}</span>
        <span className="text-xs text-muted">{slotLimit(slot)}</span>
      </legend>
      {slot.hint && <p className="-mt-1 text-sm text-muted">{tr(slot.hint)}</p>}
      <div className={cx('flex min-h-12 flex-wrap items-center gap-1.5 rounded-md border border-dashed p-1.5', chosen.length ? 'border-divider bg-canvas' : 'border-edge/60 bg-canvas/50')}>
        {chosen.map((name) => {
          const v = byName.get(name);
          return (
            <span key={name} className="inline-flex items-center gap-1.5 rounded-md border border-divider bg-surface py-1 pr-1 pl-2 text-sm shadow-(--shadow-raised)">
              {v && <MeasureIcon measure={v.measure} />}
              <span className="font-medium">{name}</span>
              {v?.label && <span className="max-w-64 truncate text-muted" title={v.label}>{cutApart(v.label, labels, 34)}</span>}
              <button type="button" data-remove onClick={() => onChange(chosen.filter((n) => n !== name))} className="inline-flex size-6 items-center justify-center rounded-sm text-muted hover:bg-sunken hover:text-ink">
                <Icon name="close" className="size-3.5" />
                <span className="sr-only">{t('Remove {name}', { name })}</span>
              </button>
            </span>
          );
        })}
        <Popover.Root
          open={open}
          onOpenChange={(next) => {
            if (next) clickedAway.current = false;
            setOpen(next);
            if (!next) setQuery('');
          }}
        >
          <Popover.Trigger asChild>
            <button
              ref={trigger}
              type="button"
              data-add-to={slot.id}
              disabled={full}
              aria-label={chosen.length ? t('Add another to {slot}', { slot: tr(slot.label) }) : t('Add a variable to {slot}', { slot: tr(slot.label) })}
              className="inline-flex min-h-8 items-center gap-1.5 rounded-md px-2 text-sm font-medium text-accent hover:bg-accent-soft disabled:hidden"
            >
              <Icon name="plus" className="size-3.5" />
              {chosen.length ? t('Add another') : t('Add a variable')}
            </button>
          </Popover.Trigger>
          <Popover.Portal>
            <Popover.Content
              align="start"
              sideOffset={6}
              onOpenAutoFocus={(e) => {
                e.preventDefault();
                input.current?.focus();
              }}
              onInteractOutside={() => {
                clickedAway.current = true;
              }}
              onCloseAutoFocus={(e) => {
                // Back to the button that opened the list, or, once the slot is
                // full and the button has gone, to the last variable chosen.
                // A click elsewhere has put focus where it wants it: leave it.
                e.preventDefault();
                if (clickedAway.current) {
                  clickedAway.current = false;
                  return;
                }
                const button = trigger.current;
                if (button && !button.disabled) button.focus();
                else [...(box.current?.querySelectorAll<HTMLButtonElement>('button[data-remove]') ?? [])].at(-1)?.focus();
              }}
              className="z-70 flex w-80 animate-rise flex-col overflow-hidden rounded-lg border border-divider bg-surface shadow-(--shadow-overlay)"
            >
              <div className="flex items-center gap-2 border-b border-divider px-3">
                <Icon name="search" className="text-muted" />
                <input
                  ref={input}
                  role="combobox"
                  aria-expanded="true"
                  aria-controls={listId}
                  aria-activedescendant={offered[active] ? `${listId}-${offered[active].name}` : undefined}
                  aria-label={t('Find a variable for {slot}', { slot: tr(slot.label) })}
                  value={query}
                  onChange={(e) => {
                    setQuery(e.target.value);
                    setActive(0);
                  }}
                  onKeyDown={(e) => {
                    if (e.key === 'ArrowDown') {
                      e.preventDefault();
                      setActive((a) => Math.min(offered.length - 1, a + 1));
                    } else if (e.key === 'ArrowUp') {
                      e.preventDefault();
                      setActive((a) => Math.max(0, a - 1));
                    } else if (e.key === 'Tab') {
                      // The search box is all there is to tab to in the list, so
                      // Tab would go round in it for ever: close the list instead.
                      e.preventDefault();
                      setOpen(false);
                      setQuery('');
                    } else if (e.key === 'Enter' && offered[active]) {
                      e.preventDefault();
                      add(offered[active].name);
                    }
                  }}
                  placeholder={t('Find a variable')}
                  className="min-h-control flex-1 bg-transparent text-sm outline-none placeholder:text-muted"
                />
              </div>
              <ul id={listId} role="listbox" aria-label={t('Variables for {slot}', { slot: tr(slot.label) })} className="max-h-72 overflow-y-auto p-1">
                {offered.map((v, i) => (
                  <li
                    key={v.name}
                    id={`${listId}-${v.name}`}
                    role="option"
                    aria-selected={i === active}
                    onMouseEnter={() => setActive(i)}
                    onClick={() => add(v.name)}
                    className={cx('flex cursor-pointer items-center gap-2.5 rounded-md px-2.5 py-1.5 text-sm', i === active && 'bg-accent-soft')}
                  >
                    <MeasureIcon measure={v.measure} />
                    {/* A survey's question leads where there is one, with the short name under it (#277). */}
                    {v.label && v.label !== v.name ? (
                      <span className="flex min-w-0 flex-1 flex-col" title={`${v.label} (${v.name})`}>
                        <span className="line-clamp-2 font-medium">{v.label}</span>
                        <span className="truncate text-xs text-muted">{v.name}</span>
                      </span>
                    ) : (
                      <span className="min-w-0 flex-1 truncate font-medium" title={v.name}>
                        {v.name}
                      </span>
                    )}
                  </li>
                ))}
                {offered.length === 0 && <li className="px-2.5 py-3 text-sm text-muted">{query.trim() ? t('No variable here matches “{query}”.', { query: query.trim() }) : t('No variable left that fits.')}</li>}
              </ul>
              {left > 0 && (
                <p className="border-t border-divider bg-canvas px-3 py-2 text-xs text-muted">
                  {plural(left, '{n} variable is left out. This takes: {measures}; {types}.', '{n} variables are left out. This takes: {measures}; {types}.', {
                    measures: orList(slot.measures.map((m) => measureWords[m].toLowerCase())),
                    types: orList(slot.types.map((x) => tr(TYPE_WORDS[x]).toLowerCase())),
                  })}
                  {slot.two && ` ${t('Questions with two answers, such as yes and no, fit whatever their level.')}`}
                </p>
              )}
            </Popover.Content>
          </Popover.Portal>
        </Popover.Root>
      </div>
    </fieldset>
  );
}
