// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Says what leads to what in a path model: a box for each thing that is led
// to, with the rest of the model to tick. What makes no sense, such as two
// things that lead to each other, is said by the dialog and not prevented.

import { useEffect, useId, useRef, useState } from 'react';

import type { OptionValue, ProcedureOption, VariablePaths } from '../engine/types.ts';
import { Button } from '../fairfold/Button.tsx';
import { t, tr } from '../i18n/index.ts';
import { heldPaths } from './spec.ts';
import type { Thing } from './spec.ts';

export function PathsField({ option, value, things, onChange }: { option: ProcedureOption; value: OptionValue; things: Thing[]; onChange: (value: VariablePaths[]) => void }) {
  const id = useId();
  const held = heldPaths(value, things);
  // Changes are made to what is held: the paths of a variable taken out of the model come back with it.
  const shown = held.filter((x) => things.some((n) => n.key === x.to));
  const free = things.filter((n) => !shown.some((x) => x.to === n.key));
  const nameOf = (key: string) => things.find((n) => n.key === key)?.name ?? '';
  const [picked, setPicked] = useState('');
  const next = free.find((n) => n.key === picked) ?? free.at(-1);
  const box = useRef<HTMLFieldSetElement>(null);
  const go = useRef<string | null>(null);
  useEffect(() => {
    // To the box just added, or, once one is taken away, to the way to add another.
    if (go.current === null) return;
    const wanted = go.current;
    go.current = null;
    (box.current?.querySelector<HTMLElement>(wanted) ?? box.current?.querySelector<HTMLElement>('select'))?.focus();
  }, [shown.length]);

  const put = (to: string, from: string, on: boolean) => onChange(held.map((x) => (x.to === to ? { ...x, from: [...x.from.filter((n) => n !== from), ...(on ? [from] : [])] } : x)));

  return (
    <fieldset ref={box} className="flex min-w-0 flex-col gap-3" aria-describedby={option.hint ? `${id}-hint` : undefined}>
      <legend className="mb-1.5 font-medium">{tr(option.label)}</legend>
      {option.hint && (
        <p id={`${id}-hint`} className="-mt-2 text-sm text-muted">
          {tr(option.hint)}
        </p>
      )}
      {things.length < 2 ? (
        <p className="text-sm text-muted">{t('Choose the variables first. They are listed here to join up.')}</p>
      ) : (
        <>
          {shown.map((x, i) => (
            <div key={x.to} role="group" aria-labelledby={`${id}-${i}`} className="flex flex-col gap-1.5 rounded-md border border-divider px-3 py-2.5">
              <div className="flex items-center justify-between gap-3">
                <p id={`${id}-${i}`} className="min-w-0 text-sm break-words">
                  {t('What leads to')} <strong className="font-semibold">{nameOf(x.to)}</strong>
                </p>
                <Button
                  variant="quiet"
                  className="min-h-8 shrink-0 text-sm"
                  aria-label={t('Remove the paths to {name}', { name: nameOf(x.to) })}
                  onClick={() => {
                    go.current = 'select';
                    onChange(held.filter((y) => y.to !== x.to));
                  }}
                >
                  {t('Remove')}
                </Button>
              </div>
              <div className="flex flex-wrap gap-x-5">
                {things
                  .filter((n) => n.key !== x.to)
                  .map((n, j) => (
                    <label key={n.key} className="flex min-h-target max-w-full cursor-pointer items-center gap-2 text-sm">
                      <input type="checkbox" data-first={j === 0 ? i : undefined} checked={x.from.includes(n.key)} onChange={(e) => put(x.to, n.key, e.target.checked)} className="size-4 shrink-0 accent-(--color-accent)" />
                      <span className="min-w-0 break-words">{n.name}</span>
                    </label>
                  ))}
              </div>
            </div>
          ))}
          {next && (
            <div className="flex flex-wrap items-center gap-2 text-sm">
              <label htmlFor={`${id}-add`}>{shown.length ? t('Something also leads to') : t('Something leads to')}</label>
              <select
                id={`${id}-add`}
                value={next.key}
                onChange={(e) => setPicked(e.target.value)}
                className="min-h-control max-w-full rounded-md border border-edge bg-surface px-2 text-sm text-ink shadow-(--shadow-raised) hover:border-ink"
              >
                {free.map((n) => (
                  <option key={n.key} value={n.key}>
                    {n.name}
                  </option>
                ))}
              </select>
              <Button
                className="min-h-8 text-sm"
                aria-label={t('Add what leads to {name}', { name: next.name })}
                onClick={() => {
                  go.current = `[data-first="${shown.length}"]`;
                  onChange([...held.filter((x) => x.to !== next.key), { to: next.key, from: [] }]);
                }}
              >
                {t('Add')}
              </Button>
            </div>
          )}
        </>
      )}
    </fieldset>
  );
}
