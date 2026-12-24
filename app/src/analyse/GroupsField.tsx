// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Sorts a slot's variables into named groups, such as the items that measure
// each factor. One row for each variable and one column for each group, with
// one group ticked in each row until the person says a variable may be in
// more than one.

import { useEffect, useId, useRef, useState } from 'react';

import type { OptionValue, ProcedureOption, VariableGroup } from '../engine/types.ts';
import { Button } from '../fairfold/Button.tsx';
import { plural, t, tr } from '../i18n/index.ts';
import { factorName, groupsOf, heldGroups } from './spec.ts';

const MOST = 20;

export function GroupsField({ option, value, vars, onChange }: { option: ProcedureOption; value: OptionValue; vars: string[]; onChange: (value: VariableGroup[] | null, /** Which group was taken out, if one was. */ removed?: number) => void }) {
  const id = useId();
  const groups = groupsOf(value, vars);
  const [allowed, setAllowed] = useState(false);
  // An answer from a preset may already have an item in two factors, and that must show.
  const many = allowed || vars.some((v) => groups.filter((g) => g.items.includes(v)).length > 1);
  const lastName = useRef<HTMLInputElement>(null);
  const added = useRef(false);

  // Changes are made to what is held, not to what shows: an item taken out of the slot stays where it was sorted,
  // so putting it back, or opening a preset before choosing the items, loses nothing. toRun leaves it out.
  const held = heldGroups(value).length > 1 ? heldGroups(value) : groups;
  useEffect(() => {
    if (added.current) lastName.current?.focus();
    added.current = false;
  }, [groups.length]);

  const put = (v: string, at: number, on: boolean) =>
    onChange(
      held.map((g, i) => {
        const has = i === at ? on : many && g.items.includes(v);
        return { ...g, items: [...g.items.filter((x) => x !== v), ...(has ? [v] : [])] };
      }),
    );
  const remove = (at: number) => {
    const left = held.filter((_, i) => i !== at);
    onChange(left.length === 1 ? [{ ...left[0]!, items: vars }] : left, at);
  };
  const single = (on: boolean) => {
    setAllowed(on);
    // Back to one group each: a variable in several stays in the first of them.
    if (!on) onChange(held.map((g, i) => ({ ...g, items: g.items.filter((v) => !held.slice(0, i).some((h) => h.items.includes(v))) })));
  };

  return (
    <fieldset className="flex min-w-0 flex-col gap-3" aria-describedby={option.hint ? `${id}-hint` : undefined}>
      <legend className="mb-1.5 font-medium">{tr(option.label)}</legend>
      {option.hint && (
        <p id={`${id}-hint`} className="-mt-2 text-sm text-muted">
          {tr(option.hint)}
        </p>
      )}
      {vars.length === 0 ? (
        <p className="text-sm text-muted">{t('Choose the items first. They are listed here to sort.')}</p>
      ) : (
        <>
          <ul className="flex flex-col gap-2">
            {groups.map((g, i) => (
              <li key={i} className="flex flex-wrap items-center gap-2">
                <input
                  ref={i === groups.length - 1 ? lastName : undefined}
                  type="text"
                  value={g.name}
                  maxLength={60}
                  placeholder={t('Factor {n}', { n: i + 1 })}
                  aria-label={t('Name of factor {n}', { n: i + 1 })}
                  onChange={(e) => onChange(held.map((x, j) => (j === i ? { ...x, name: e.target.value } : x)))}
                  className="min-h-8 w-56 max-w-full rounded-md border border-edge bg-surface px-2 text-sm text-ink shadow-(--shadow-raised) hover:border-ink"
                />
                <span className="text-sm text-muted tabular-nums">
                  {plural(g.items.length, '{n} item', '{n} items')}
                </span>
                {groups.length > 1 && (
                  <Button variant="quiet" className="min-h-8 text-sm" aria-label={t('Remove {name}', { name: factorName(g, i) })} onClick={() => remove(i)}>
                    {t('Remove')}
                  </Button>
                )}
              </li>
            ))}
          </ul>
          <div>
            <Button
              className="min-h-8 text-sm"
              disabled={groups.length >= MOST}
              onClick={() => {
                added.current = true;
                onChange([...held, { name: '', items: [] }]);
              }}
            >
              {t('Add a factor')}
            </Button>
          </div>
          {groups.length === 1 ? (
            <p className="text-sm text-muted">{t('All the items measure this one factor. Add another to sort them.')}</p>
          ) : (
            <>
              <div className="overflow-x-auto" role="region" aria-label={t('Items by factor')} tabIndex={0}>
                <table className="border-collapse text-sm">
                  <thead>
                    <tr className="border-b border-divider text-muted">
                      <th scope="col" className="py-1 pr-4 text-left font-medium">
                        {t('Item')}
                      </th>
                      {groups.map((g, i) => (
                        <th key={i} scope="col" className="max-w-32 px-3 py-1 text-center font-medium break-words">
                          {factorName(g, i)}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {vars.map((v) => (
                      <tr key={v} className="border-b border-divider/60">
                        <th scope="row" className="py-0.5 pr-4 text-left font-normal">
                          {v}
                        </th>
                        {groups.map((g, i) => (
                          <td key={i} className="p-0 text-center">
                            <label className="flex min-h-target cursor-pointer items-center justify-center px-3">
                              <input
                                type={many ? 'checkbox' : 'radio'}
                                name={many ? undefined : `${id}-${v}`}
                                checked={g.items.includes(v)}
                                aria-label={t('{item} measures {factor}', { item: v, factor: factorName(g, i) })}
                                onChange={(e) => put(v, i, e.target.checked)}
                                className="size-4 accent-(--color-accent)"
                              />
                            </label>
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <label className="flex min-h-target cursor-pointer items-start gap-2.5 py-0.5 text-sm">
                <input type="checkbox" checked={many} onChange={(e) => single(e.target.checked)} className="mt-0.5 size-4 shrink-0 accent-(--color-accent)" />
                {t('An item may measure more than one factor')}
              </label>
            </>
          )}
        </>
      )}
    </fieldset>
  );
}
