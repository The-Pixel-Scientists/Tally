// SPDX-License-Identifier: AGPL-3.0-or-later
//
// One option of an analysis, drawn from the engine's description of it.

import { useId } from 'react';

import { cx } from '../fairfold/cx.ts';
import type { OptionValue, ProcedureOption, Variable } from '../engine/types.ts';
import { tr } from '../i18n/index.ts';

const field = 'min-h-control w-full rounded-md border border-edge bg-surface px-control-x text-body text-ink shadow-(--shadow-raised) hover:border-ink';

export function OptionField({ option, value, onChange, levels }: { option: ProcedureOption; value: OptionValue; onChange: (v: OptionValue) => void; levels?: Variable }) {
  const id = useId();
  const hint = option.hint ? <p id={`${id}-hint`} className="text-sm text-muted">{tr(option.hint)}</p> : null;
  const described = option.hint ? `${id}-hint` : undefined;

  if (option.type === 'check') {
    // One tick box after another reads as a list, so they stand close together.
    return (
      <div data-tick="" className="flex flex-col gap-0.5 [[data-tick]+&]:-mt-2.5">
        <label className="flex min-h-target cursor-pointer items-start gap-2 py-0.5 text-body">
          <input type="checkbox" checked={value === true} onChange={(e) => onChange(e.target.checked)} aria-describedby={described} className="mt-0.5 size-4 shrink-0 accent-(--color-accent)" />
          {tr(option.label)}
        </label>
        {hint && <div className="pl-6">{hint}</div>}
      </div>
    );
  }

  if (option.type === 'checks') {
    const list = Array.isArray(value) ? value.filter((v) => typeof v === 'string') : [];
    return (
      <fieldset className="flex flex-col gap-1.5" aria-describedby={described}>
        <legend className="mb-1.5 font-medium">{tr(option.label)}</legend>
        {hint}
        <div className="grid grid-cols-[repeat(auto-fill,minmax(11rem,1fr))] gap-x-4 gap-y-0.5">
          {option.choices.map((c) => (
            <label key={c.value} className="flex min-h-target cursor-pointer items-start gap-2 py-0.5 text-sm">
              <input
                type="checkbox"
                checked={list.includes(c.value)}
                onChange={(e) => onChange(e.target.checked ? [...list, c.value] : list.filter((x) => x !== c.value))}
                className="mt-0.5 size-4 shrink-0 accent-(--color-accent)"
              />
              {tr(c.label)}
            </label>
          ))}
        </div>
      </fieldset>
    );
  }

  const label = (
    <label htmlFor={id} className="font-medium">
      {tr(option.label)}
    </label>
  );

  if (option.type === 'select') {
    // A short list reads best as a row of choices; a long one as a menu.
    if (option.choices.length <= 3 && option.choices.every((c) => tr(c.label).length <= 18)) {
      return (
        <fieldset className="flex flex-col gap-1.5" aria-describedby={described}>
          <legend className="mb-1.5 font-medium">{tr(option.label)}</legend>
          {hint}
          <div className="inline-flex w-fit gap-0.5 rounded-md bg-sunken p-0.5">
            {option.choices.map((c) => (
              <label
                key={c.value}
                className={cx(
                  'inline-flex min-h-8 cursor-pointer items-center rounded-[5px] border px-3 text-sm transition-colors duration-(--motion-fast)',
                  'has-focus-visible:outline-(length:--focus-ring-width) has-focus-visible:outline-offset-(length:--focus-ring-offset) has-focus-visible:outline-focus has-focus-visible:outline-solid',
                  value === c.value ? 'border-edge bg-surface font-semibold shadow-(--shadow-raised)' : 'border-transparent text-muted hover:text-ink',
                )}
              >
                <input type="radio" name={id} value={c.value} checked={value === c.value} onChange={() => onChange(c.value)} className="sr-only" />
                {tr(c.label)}
              </label>
            ))}
          </div>
        </fieldset>
      );
    }
    return (
      <div className="flex flex-col gap-1.5">
        {label}
        {hint}
        <select id={id} value={String(value ?? '')} onChange={(e) => onChange(e.target.value)} aria-describedby={described} className={cx(field, 'max-w-sm')}>
          {option.choices.map((c) => (
            <option key={c.value} value={c.value}>
              {tr(c.label)}
            </option>
          ))}
        </select>
      </div>
    );
  }

  if (option.type === 'number') {
    return (
      <div className="flex flex-col gap-1.5">
        {label}
        {hint}
        <input
          id={id}
          type="number"
          inputMode="decimal"
          value={value === null || value === undefined ? '' : String(value)}
          min={option.min ?? undefined}
          max={option.max ?? undefined}
          step="any"
          onChange={(e) => onChange(e.target.value === '' ? null : Number(e.target.value))}
          aria-describedby={described}
          className={cx(field, 'max-w-40 text-right')}
        />
      </div>
    );
  }

  const listId = `${id}-levels`;
  const levelValues = levels ? Object.entries(levels.values) : [];
  return (
    <div className="flex flex-col gap-1.5">
      {label}
      {hint}
      <input id={id} type="text" value={String(value ?? '')} onChange={(e) => onChange(e.target.value)} list={levelValues.length ? listId : undefined} aria-describedby={described} className={cx(field, 'max-w-sm')} />
      {levelValues.length > 0 && (
        <datalist id={listId}>
          {levelValues.map(([v, l]) => (
            <option key={v} value={v}>
              {l}
            </option>
          ))}
        </datalist>
      )}
    </div>
  );
}
