// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Population figures, one for each category of the chosen variables (or for
// each of their combinations), beside the share the sample has now. The
// engine counts the categories; what is typed goes to it by category code.
// A column copied from a spreadsheet can be pasted into any box. It goes by
// the categories' names where they came with it, and down from there if not.

import { useEffect, useId, useRef, useState } from 'react';

import { fileVersion } from '../app/fileVersion.ts';
import { useStore } from '../app/store.tsx';
import type { Margin, OptionValue, ProcedureOption, Targets } from '../engine/types.ts';
import { locale, plural, t, tr } from '../i18n/index.ts';
import { Notice } from '../fairfold/layout/Notice.tsx';
import { pastedFigures } from './pasted.ts';
import { sameVars, targetsOf } from './spec.ts';

const box = 'min-h-8 w-28 rounded-md border border-edge bg-surface px-2 text-right text-sm tabular-nums text-ink shadow-(--shadow-raised) hover:border-ink';
const percent = (n: number) => `${n.toLocaleString(locale(), { minimumFractionDigits: 1, maximumFractionDigits: 1 })}%`;

const key = (vars: string[], at: string[]) => JSON.stringify(vars.map((v, i) => [v, at[i]]).sort());

export function TargetsField({
  option,
  value,
  vars,
  crossed,
  start,
  onChange,
}: {
  option: ProcedureOption;
  value: OptionValue;
  vars: string[];
  crossed: boolean;
  start: string | null;
  onChange: (value: Targets[] | null) => void;
}) {
  const { engine, file } = useStore();
  const id = useId();
  const [margins, setMargins] = useState<Margin[] | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const [refused, setRefused] = useState<{ margin: string; why: string } | null>(null);
  // Every figure typed so far, so that taking a variable out and putting it back, or trying the other method, loses nothing.
  const typed = useRef(new Map<string, number>());
  const given = targetsOf(value);
  for (const t of given) for (const c of t.cells) if (c.share !== null) typed.current.set(key(t.vars, c.at), c.share);

  const asked = JSON.stringify({ vars, crossed, start, file: file?.id, at: fileVersion(file) });
  useEffect(() => {
    if (!engine || !file || vars.length === 0) {
      setMargins(null);
      setFailed(null);
      return;
    }
    let live = true;
    engine.shares(file.id, { vars, crossed, start }).then(
      (m) => {
        if (!live) return;
        setMargins(m);
        setFailed(null);
      },
      (error: unknown) => {
        if (!live) return;
        setMargins(null);
        setFailed(error instanceof Error ? error.message : String(error));
      },
    );
    return () => {
      live = false;
    };
    // The key holds everything the answer depends on.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [engine, asked]);

  // The option always holds exactly the categories on show, with null where no figure is typed.
  const current = margins !== null && (crossed ? margins.length === 1 && sameVars(margins[0]!.vars, vars) : margins.length === vars.length && margins.every((m, i) => m.vars[0] === vars[i]));
  const held = (): Targets[] | null =>
    vars.length === 0 ? null : current ? margins.map((m) => ({ vars: m.vars, cells: m.cells.map((c) => ({ at: c.at, share: typed.current.get(key(m.vars, c.at)) ?? null })) })) : given;
  const want = held();
  useEffect(() => {
    // Read again here: a figure may have been typed since this was drawn.
    const now = held();
    if (JSON.stringify(now ?? []) !== JSON.stringify(given)) onChange(now);
  });

  const set = (margin: Margin, figures: Map<number, number | null>) => {
    for (const [i, share] of figures) {
      const cell = margin.cells[i];
      if (!cell) continue;
      if (share === null) typed.current.delete(key(margin.vars, cell.at));
      else typed.current.set(key(margin.vars, cell.at), share);
    }
    setRefused(null);
    onChange(held());
  };
  const paste = (margin: Margin, from: number, text: string) => {
    const read = pastedFigures(text, margin.cells.map((c) => c.label), from);
    if ('problem' in read) setRefused({ margin: margin.vars.join('|'), why: read.problem });
    else set(margin, read.at);
  };

  return (
    <fieldset className="flex flex-col gap-3" aria-describedby={option.hint ? `${id}-hint` : undefined}>
      <legend className="mb-1.5 font-medium">{tr(option.label)}</legend>
      {option.hint && (
        <p id={`${id}-hint`} className="-mt-2 text-sm text-muted">
          {tr(option.hint)} {t('You can paste a column from a spreadsheet into the first box.')}
        </p>
      )}
      {vars.length === 0 && <p className="text-sm text-muted">{t('Choose the variables first. A box for each of their categories then appears here.')}</p>}
      {failed && (
        <Notice tone="warning" title={t('These categories cannot be used')}>
          {failed}
        </Notice>
      )}
      {current &&
        margins.map((margin, m) => {
          const cells = want?.[m]?.cells ?? [];
          const shares = cells.map((c) => c.share);
          const total = shares.reduce<number>((sum, s) => sum + (s ?? 0), 0);
          const left = shares.filter((s) => s === null).length;
          const odd = left === 0 && Math.abs(total - 100) > 0.5 && Math.abs(total - 1) > 0.005 && total <= 1000;
          return (
            <div key={margin.vars.join('|')}>
              <table className="w-full max-w-lg border-collapse text-sm">
                <caption className="pb-1 text-left font-semibold">{margin.title}</caption>
                <thead>
                  <tr className="border-b border-divider text-muted">
                    <th scope="col" className="py-1 pr-3 text-left font-medium">
                      {t('Category')}
                    </th>
                    <th scope="col" className="px-3 py-1 text-right font-medium">
                      {t('Cases')}
                    </th>
                    <th scope="col" className="px-3 py-1 text-right font-medium">
                      {t('Sample')}
                    </th>
                    <th scope="col" className="py-1 pl-3 text-right font-medium">
                      {t('Population')}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {margin.cells.map((cell, i) => (
                    <tr key={cell.at.join('|')} className="border-b border-divider/60">
                      <th scope="row" className="py-1 pr-3 text-left font-normal">
                        {cell.label}
                      </th>
                      <td className="px-3 py-1 text-right tabular-nums">{cell.n.toLocaleString(locale())}</td>
                      <td className="px-3 py-1 text-right tabular-nums">{percent(cell.share)}</td>
                      <td className="py-1 pl-3 text-right">
                        <input
                          type="number"
                          inputMode="decimal"
                          min={0}
                          step="any"
                          aria-label={t('Population figure for {category}, {variable}', { category: cell.label, variable: margin.title })}
                          value={shares[i] ?? ''}
                          onChange={(e) => set(margin, new Map([[i, e.target.value === '' ? null : Number(e.target.value)]]))}
                          onPaste={(e) => {
                            const text = e.clipboardData.getData('text');
                            if (!/[\r\n]/.test(text.trim())) return;
                            e.preventDefault();
                            paste(margin, i, text);
                          }}
                          className={box}
                        />
                      </td>
                    </tr>
                  ))}
                </tbody>
                <tfoot>
                  <tr>
                    <th scope="row" className="py-1.5 pr-3 text-left font-medium">
                      {t('Total')}
                    </th>
                    <td className="px-3 py-1.5 text-right tabular-nums">{margin.cells.reduce((sum, c) => sum + c.n, 0).toLocaleString(locale())}</td>
                    <td />
                    <td className="py-1.5 pl-3 text-right font-medium tabular-nums">{left === shares.length ? '' : total.toLocaleString(locale(), { maximumFractionDigits: 2 })}</td>
                  </tr>
                  {(odd || margin.unanswered > 0) && (
                    <tr>
                      <td colSpan={4} className="pb-1 text-muted">
                        {odd && `${t('These do not add up to 100. Each will be read as its part of the total.')} `}
                        {margin.unanswered > 0 && plural(margin.unanswered, '{n} case has no answer.', '{n} cases have no answer.')}
                      </td>
                    </tr>
                  )}
                </tfoot>
              </table>
              <div role="alert">
                {refused?.margin === margin.vars.join('|') && (
                  <Notice tone="warning" title={t('Nothing was pasted')}>
                    {refused.why}
                  </Notice>
                )}
              </div>
            </div>
          );
        })}
    </fieldset>
  );
}
