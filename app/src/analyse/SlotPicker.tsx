// SPDX-License-Identifier: AGPL-3.0-or-later
//
// One slot of an analysis, such as "Variables" or "Grouping variable": the
// variables chosen for it, and a list to add more from. The list holds only
// variables whose type and measure the slot takes, and says how many it left
// out and why.

import { Popover } from 'radix-ui';
import { Fragment, memo, useId, useLayoutEffect, useMemo, useRef, useState } from 'react';

import { cx } from '../fairfold/cx.ts';
import type { ResponseSet, Slot, Variable } from '../engine/types.ts';
import { useMode } from '../app/store.tsx';
import { Icon, MeasureIcon, useMeasureWords } from '../ui/icons.tsx';
import { cutApart } from '../ui/cutApart.ts';
import { useSteady } from '../ui/useSteady.ts';
import { inFolders } from '../data/folders.ts';
import type { Folder } from '../data/folders.ts';
import { fits, slotLimit } from './spec.ts';
import { MOST_AT_ONCE, takenApart, toolsOwn, worthCounting } from './worthCounting.ts';
import { msg, plural, t, tr } from '../i18n/index.ts';

const TYPE_WORDS = { number: msg('Number'), text: msg('Text'), date: msg('Date') } as const;

/** "nominal, ordinal or scale". Not Intl.ListFormat: Chromium lacks it for some languages. */
const orList = (words: string[]) => (words.length < 2 ? words.join('') : t('{list} or {last}', { list: words.slice(0, -1).join(', '), last: words.at(-1)! }));

const wordsOf = (s: string) => s.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim();
const LONG_NAME = 30;
/** Length_of_service beside Length of service: a name made from its label, or cut short from it, is not worth saying twice. */
export function saysTheSame(name: string, label: string): boolean {
  const [short, long] = [wordsOf(name), wordsOf(label)];
  // A score is labelled “engagement (mean of 8 questions)”, and a measure “weight (kg)”.
  return short === long || short === wordsOf(label.replace(/ \([^()]*\)$/, '')) || (short.length >= LONG_NAME && long.startsWith(short));
}

interface OptionProps {
  v: Variable;
  at: number;
  id: string;
  active: boolean;
  onReach: (at: number) => void;
  onAdd: (name: string) => void;
}

/** One variable in the list. A survey can have a thousand: each is drawn again only when it is reached or left, and laid out once it is scrolled to. */
const Option = memo(function Option({ v, at, id, active, onReach, onAdd }: OptionProps) {
  return (
    <li
      id={id}
      role="option"
      aria-selected={active}
      onMouseEnter={() => onReach(at)}
      onClick={() => onAdd(v.name)}
      className={cx('flex cursor-pointer items-center gap-2.5 rounded-md px-2.5 py-1.5 text-sm supports-[overflow-anchor:auto]:[contain-intrinsic-size:auto_2.5rem] supports-[overflow-anchor:auto]:[content-visibility:auto]', active && 'bg-accent-soft')}
    >
      <MeasureIcon measure={v.measure} type={v.type} />
      {/* A survey's question leads where there is one, with the short name under it (#277). */}
      {v.label && v.label !== v.name ? (
        <span className="flex min-w-0 flex-1 flex-col" title={`${v.label} (${v.name})`}>
          <span className="line-clamp-2 font-medium">{v.label}</span>
          {!saysTheSame(v.name, v.label) && <span className="truncate text-xs text-muted">{v.name}</span>}
        </span>
      ) : (
        <span className="min-w-0 flex-1 truncate font-medium" title={v.name}>
          {v.name}
        </span>
      )}
    </li>
  );
});

const NO_SETS: ResponseSet[] = [];
const TAKES_ALL = new Set(['vars']);

export function SlotPicker({ slot, variables, sets = NO_SETS, elsewhere = [], counting = false, chosen, onChange }: { slot: Slot; variables: Variable[]; /** The file's questions with a variable for each answer. */ sets?: ResponseSet[]; /** What the other slots hold. A question or folder that is all in use there is listed last. */ elsewhere?: string[]; /** Whether the answers are to be counted or averaged: then adding every variable leaves out what holds nothing to count. */ counting?: boolean; chosen: string[]; onChange: (names: string[]) => void }) {
  const measureWords = useMeasureWords();
  const basic = useMode() === 'basic';
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  // The place in the list the arrows have reached; null is the first variable, so that Enter never adds a whole folder unasked.
  const [reached, setActive] = useState<number | null>(null);
  const listId = useId();
  const labelId = useId();
  const input = useRef<HTMLInputElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const box = useRef<HTMLFieldSetElement>(null);
  const clickedAway = useRef(false);
  const full = slot.max !== null && chosen.length >= slot.max;

  const eligible = useMemo(() => variables.filter((v) => fits(slot, v)), [variables, slot]);
  const left = variables.length - eligible.length;
  const datesWait = !slot.types.includes('date') && slot.measures.some((m) => m !== 'scale') && variables.some((v) => v.type === 'date');
  const q = query.trim().toLowerCase();
  const taken = new Set(chosen);
  const asked = new Map(sets.flatMap((s) => s.vars.map((v) => [v, s.label.toLowerCase()] as const)));
  const offered = eligible.filter((v) => !taken.has(v.name) && (!q || v.name.toLowerCase().includes(q) || v.label.toLowerCase().includes(q) || v.folder?.toLowerCase().includes(q) || asked.get(v.name)?.includes(q)));
  // Folder by folder where the file has any. A folder's name adds all of it, where the slot has room.
  const room = slot.max === null ? Infinity : slot.max === 1 ? 0 : slot.max - chosen.length;
  const places: string[][] = [];      // what each place in the list adds
  const used = new Set(elsewhere);
  const inUse = (f: Folder) => f.name !== null && f.variables.every((v) => used.has(v.name));
  const grouped = inFolders(offered, sets);
  // All that a search finds is added at once, as in "reading" for a mark a term. With nothing typed only where every
  // variable of a file is a sensible answer, and never where one folder or question says the same.
  const own = counting && !q ? toolsOwn(variables) : new Set<string>();
  const all = counting && !q ? offered.filter((v) => worthCounting(v) && !own.has(v.name) && !takenApart(v, variables, sets)) : offered;
  const passed = all.length > 1 ? offered.filter((v) => !all.includes(v)) : [];
  const every = passed.length > 0 ? all : offered;
  const together =
    every.length > 1 && every.length <= room && (q || (TAKES_ALL.has(slot.id) && every.length <= MOST_AT_ONCE)) && !grouped.some((f) => f.name !== null && f.variables.length === offered.length)
      ? places.push(every.map((v) => v.name)) - 1
      : null;
  const folders = [...grouped.filter((f) => !inUse(f)), ...grouped.filter(inUse)].map((f) => {
    const names = f.variables.map((v) => v.name);
    const whole = f.name !== null && names.length > 1 && names.length <= room ? places.push(names) - 1 : null;
    const from = places.length;
    for (const name of names) places.push([name]);
    return { ...f, whole, from };
  });
  const foldered = folders.some((f) => f.name !== null);
  // A file can have questions under a heading and no folder at all, and then none is worth a mention.
  const loose = variables.some((v) => v.folder) ? t('In no folder') : t('Everything else');
  const active = reached ?? folders[0]!.from;
  const place = (i: number) => `${listId}-${i}`;
  const moveTo = (i: number) => {
    const next = Math.max(0, Math.min(places.length - 1, i));
    setActive(next);
    document.getElementById(place(next))?.scrollIntoView({ block: 'nearest' });
  };

  const add = (...names: string[]) => {
    const next = slot.max === 1 ? names.slice(0, 1) : [...chosen, ...names];
    onChange(next);
    setQuery('');
    setActive(null);
    // All at once, and nothing left to add: the list has done its work.
    if ((slot.max !== null && next.length >= slot.max) || (names.length > 1 && next.length >= eligible.length)) setOpen(false);
  };
  const byName = useMemo(() => new Map(variables.map((v) => [v.name, v])), [variables]);
  const shortLabel = useMemo(() => {
    const labels = variables.map((v) => v.label);
    return new Map(chosen.map((name) => [name, cutApart(byName.get(name)?.label ?? '', labels, 34)]));
  }, [chosen, variables, byName]);

  // A question chosen with all of its answers is one thing to read and to remove, until it is taken apart.
  const [apart, setApart] = useState<string[]>([]);
  const whole = sets.filter((s) => s.vars.length > 1 && !apart.includes(s.name) && s.vars.every((v) => taken.has(v)));
  const chips = [...new Set(chosen.map((name) => whole.find((s) => s.vars.includes(name)) ?? name))];
  // The chip that had the keyboard has gone: it goes to the one now in its place, or to the button that adds.
  const refocus = useRef<number | null>(null);
  useLayoutEffect(() => {
    if (refocus.current === null) return;
    const left = [...(box.current?.querySelectorAll<HTMLButtonElement>('button[data-remove]') ?? [])];
    (left[Math.min(refocus.current, left.length - 1)] ?? trigger.current)?.focus();
    refocus.current = null;
  }, [chosen, apart]);
  const remove = (at: number, names: string[]) => {
    refocus.current = at;
    onChange(chosen.filter((n) => !names.includes(n)));
  };

  const onAdd = useSteady((name: string) => add(name));
  const option = (v: Variable, i: number) => <Option key={v.name} v={v} at={i} id={place(i)} active={i === active} onReach={setActive} onAdd={onAdd} />;

  return (
    <fieldset ref={box} className="flex flex-col gap-2">
      <legend id={labelId} className="mb-2 flex w-full items-baseline justify-between gap-3">
        <span className="font-semibold">{tr(slot.label)}</span>
        <span className="text-xs text-muted">{slotLimit(slot)}</span>
      </legend>
      {slot.hint && <p className="-mt-1 text-sm text-muted">{tr(slot.hint)}</p>}
      <div className={cx('flex min-h-12 flex-wrap items-center gap-1.5 rounded-md border border-dashed p-1.5', chosen.length ? 'border-divider bg-canvas' : 'border-edge/60 bg-canvas/50')}>
        {chips.map((name, at) => {
          if (typeof name !== 'string') {
            const question = name.label || name.name;
            return (
              <span key={`question ${name.name}`} className="inline-flex max-w-full items-center gap-1.5 rounded-md border border-divider bg-surface py-1 pr-1 pl-2 text-sm shadow-(--shadow-raised)">
                <Icon name="check" className="text-muted" />
                <span className="min-w-0 font-medium">{question}</span>
                <button
                  type="button"
                  onClick={() => {
                    refocus.current = at;
                    setApart([...apart, name.name]);
                  }}
                  title={t('Show each answer, to leave some out')}
                  className="min-h-6 shrink-0 rounded-sm px-1 text-muted underline decoration-dotted underline-offset-2 hover:bg-sunken hover:text-ink"
                >
                  {t('{n} answers', { n: name.vars.length })}
                </button>
                <button type="button" data-remove onClick={() => remove(at, name.vars)} className="inline-flex size-6 shrink-0 items-center justify-center rounded-sm text-muted hover:bg-sunken hover:text-ink">
                  <Icon name="close" className="size-3.5" />
                  <span className="sr-only">{t('Remove {name}', { name: question })}</span>
                </button>
              </span>
            );
          }
          const v = byName.get(name);
          return (
            <span key={name} className="inline-flex max-w-full items-center gap-1.5 rounded-md border border-divider bg-surface py-1 pr-1 pl-2 text-sm shadow-(--shadow-raised)">
              {v && <MeasureIcon measure={v.measure} type={v.type} className="shrink-0" />}
              {/* Basic leads with the question, as the list does; Expert with the short name. */}
              {basic && v?.label ? (
                <>
                  <span className="max-w-80 min-w-0 truncate font-medium" title={`${v.label} (${name})`}>{shortLabel.get(name)}</span>
                  {!saysTheSame(name, v.label) && <span className="max-w-32 min-w-0 shrink-99 truncate text-xs text-muted">{name}</span>}
                </>
              ) : (
                <>
                  {/* A name too long for one line goes on to another, after an underscore where it can. */}
                  <span className="min-w-0 font-medium wrap-anywhere">
                    {(name.match(/[^_]*_+|[^_]+$/g) ?? [name]).map((part, i) => (
                      <Fragment key={i}>
                        {i > 0 && <wbr />}
                        {part}
                      </Fragment>
                    ))}
                  </span>
                  {v?.label && !saysTheSame(name, v.label) && <span className="max-w-64 min-w-0 shrink-99 truncate text-muted" title={v.label}>{shortLabel.get(name)}</span>}
                </>
              )}
              <button type="button" data-remove onClick={() => remove(at, [name])} className="inline-flex size-6 shrink-0 items-center justify-center rounded-sm text-muted hover:bg-sunken hover:text-ink">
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
              className="z-70 flex w-80 animate-rise flex-col data-[state=closed]:animate-none overflow-hidden rounded-lg border border-divider bg-surface shadow-(--shadow-overlay)"
            >
              <div className="flex items-center gap-2 border-b border-divider px-3">
                <Icon name="search" className="text-muted" />
                <input
                  ref={input}
                  role="combobox"
                  aria-expanded="true"
                  aria-controls={listId}
                  aria-activedescendant={places[active] ? place(active) : undefined}
                  aria-label={t('Find a variable for {slot}', { slot: tr(slot.label) })}
                  value={query}
                  onChange={(e) => {
                    setQuery(e.target.value);
                    setActive(null);
                  }}
                  onKeyDown={(e) => {
                    if (e.key === 'ArrowDown') {
                      e.preventDefault();
                      moveTo(active + 1);
                    } else if (e.key === 'ArrowUp') {
                      e.preventDefault();
                      moveTo(active - 1);
                    } else if (e.key === 'Tab') {
                      // The search box is all there is to tab to in the list, so
                      // Tab would go round in it for ever: close the list instead.
                      e.preventDefault();
                      setOpen(false);
                      setQuery('');
                    } else if (e.key === 'Enter' && places[active]) {
                      e.preventDefault();
                      add(...places[active]);
                    }
                  }}
                  placeholder={t('Find a variable')}
                  className="min-h-control flex-1 bg-transparent text-sm outline-none placeholder:text-muted"
                />
              </div>
              <ul id={listId} role="listbox" aria-label={t('Variables for {slot}', { slot: tr(slot.label) })} className="max-h-72 overflow-y-auto p-1">
                {together !== null && (
                  <li
                    id={place(together)}
                    role="option"
                    aria-selected={together === active}
                    onMouseEnter={() => setActive(together)}
                    onClick={() => add(...places[together]!)}
                    className={cx('flex cursor-pointer items-baseline justify-between gap-2.5 rounded-md px-2.5 py-2 text-xs', together === active && 'bg-accent-soft')}
                  >
                    <span className="flex min-w-0 flex-col">
                      <span className="truncate font-semibold">{q ? t('All with “{query}”', { query: query.trim() }) : t('Every variable here')}</span>
                      {passed.length > 0 && ' '}
                      {passed.length > 0 && (
                        <span className="line-clamp-2 text-muted">
                          {passed.length > 2
                            ? t('without {name} and {n} others: nothing there to count', { name: passed[0]!.label || passed[0]!.name, n: passed.length - 1 })
                            : t('without {names}: nothing there to count', { names: passed.map((v) => v.label || v.name).join(', ') })}
                        </span>
                      )}
                    </span>{' '}
                    <span className="shrink-0 font-medium text-accent">{t('Add all {n}', { n: every.length })}</span>
                  </li>
                )}
                {folders.map((f) =>
                  foldered ? (
                    <li key={f.name ?? ''} role="group" aria-label={f.name ?? loose}>
                      <ul role="none">
                        {f.whole !== null ? (
                          <li
                            id={place(f.whole)}
                            role="option"
                            aria-selected={f.whole === active}
                            onMouseEnter={() => setActive(f.whole)}
                            onClick={() => add(...places[f.whole!]!)}
                            className={cx('flex cursor-pointer items-baseline justify-between gap-2.5 rounded-md px-2.5 pt-2.5 pb-1 text-xs', f.whole === active && 'bg-accent-soft')}
                          >
                            <span className="line-clamp-2 min-w-0 font-semibold">{f.name}</span>{' '}
                            <span className="shrink-0 font-medium text-accent">{t('Add all {n}', { n: f.variables.length })}</span>
                          </li>
                        ) : (
                          <li aria-hidden="true" className="truncate px-2.5 pt-2.5 pb-1 text-xs font-semibold">
                            {f.name ?? loose}
                          </li>
                        )}
                        {f.variables.map((v, i) => option(v, f.from + i))}
                      </ul>
                    </li>
                  ) : (
                    f.variables.map((v, i) => option(v, f.from + i))
                  ),
                )}
                {offered.length === 0 && <li className="px-2.5 py-3 text-sm text-muted">{query.trim() ? t('No variable here matches “{query}”.', { query: query.trim() }) : t('No variable left that fits.')}</li>}
              </ul>
              {left > 0 && (
                <p className="border-t border-divider bg-canvas px-3 py-2 text-xs text-muted">
                  {plural(left, '{n} variable is left out. This takes: {measures}; {types}.', '{n} variables are left out. This takes: {measures}; {types}.', {
                    measures: orList(slot.measures.map((m) => measureWords[m].toLowerCase())),
                    types: orList(slot.types.map((x) => tr(TYPE_WORDS[x]).toLowerCase())),
                  })}
                  {slot.two && ` ${t('Questions with two answers, such as yes and no, fit whatever their level.')}`}
                  {datesWait && ` ${t('To use a date, group it first, such as by month: Data, Change, Dates and times, Group dates.')}`}
                </p>
              )}
            </Popover.Content>
          </Popover.Portal>
        </Popover.Root>
      </div>
    </fieldset>
  );
}
