// SPDX-License-Identifier: AGPL-3.0-or-later
//
// One variable worked out from others by choosing, a line for each step, with
// what it comes to for the cases in the file said as it is put together.

import { useEffect, useState } from 'react';

import { useStore } from '../app/store.tsx';
import type { DataFile } from '../engine/types.ts';
import { Button } from '../fairfold/Button.tsx';
import { cx } from '../fairfold/cx.ts';
import { plural, t, tr } from '../i18n/index.ts';
import { Icon } from '../ui/icons.tsx';
import { A_NUMBER, STEP_OPS, workingOf } from './workings.ts';
import type { StepOp, Working, WorkingStep } from './workings.ts';

const input = 'min-h-control min-w-0 rounded-md border border-edge bg-surface px-2.5 text-sm';

export function WorkOut({ working, file, onChange }: { working: string; file: DataFile; onChange: (working: string) => void }) {
  const held = workingOf(working);
  const change = (next: Working) => onChange(JSON.stringify(next));
  const edit = (i: number, next: Partial<WorkingStep>) => change({ ...held, steps: held.steps.map((s, j) => (j === i ? { ...s, ...next } : s)) });
  const numbers = file.variables.filter((v) => v.type === 'number');
  const options = numbers.map((v) => (
    <option key={v.name} value={v.name}>
      {v.name}
      {v.label && v.label !== v.name ? ` (${v.label})` : ''}
    </option>
  ));
  return (
    <fieldset className="grid min-w-0 grid-cols-1 gap-3">
      <legend className="mb-1 text-sm font-semibold">{t('Work out')}</legend>
      <select aria-label={t('Start from')} value={held.first} onChange={(e) => change({ ...held, first: e.target.value })} className={cx(input, 'w-full')}>
        <option value="">{t('Choose a variable')}</option>
        {options}
      </select>
      {held.steps.map((s, i) => (
        <div key={i} className="flex items-center gap-2">
          <select aria-label={t('What to do, step {n}', { n: i + 1 })} value={s.op} onChange={(e) => edit(i, { op: e.target.value as StepOp })} className={cx(input, 'w-56 shrink-0')}>
            {STEP_OPS.map((o) => (
              <option key={o.value} value={o.value}>
                {tr(o.label)}
              </option>
            ))}
          </select>
          <select aria-label={t('With what, step {n}', { n: i + 1 })} value={s.what} onChange={(e) => edit(i, { what: e.target.value })} className={cx(input, 'flex-1')}>
            <option value="">{t('Choose a variable')}</option>
            <option value={A_NUMBER}>{t('A number I type')}</option>
            {options}
          </select>
          {s.what === A_NUMBER && <input aria-label={t('The number, step {n}', { n: i + 1 })} inputMode="decimal" value={s.number ?? ''} onChange={(e) => edit(i, { number: e.target.value })} className={cx(input, 'w-28 shrink-0')} />}
          {held.steps.length > 1 && (
            <button type="button" onClick={() => change({ ...held, steps: held.steps.filter((_, j) => j !== i) })} className="inline-flex min-h-control min-w-control shrink-0 items-center justify-center rounded-md text-muted hover:bg-danger-soft hover:text-danger">
              <Icon name="trash" />
              <span className="sr-only">{t('Remove step {n}', { n: i + 1 })}</span>
            </button>
          )}
        </div>
      ))}
      <div className="flex flex-wrap items-center gap-3">
        <Button onClick={() => change({ ...held, steps: [...held.steps, { op: 'plus', what: '' }] })}>
          <Icon name="plus" />
          {t('And then')}
        </Button>
        {held.steps.length > 1 && <p className="text-xs text-muted">{t('From the top down, one step after another.')}</p>}
      </div>
    </fieldset>
  );
}

const figure = (n: number) => n.toLocaleString('en-GB', { maximumFractionDigits: Math.abs(n) >= 100 ? 0 : 2 });

/** What a formula comes to over the file, asked for once the typing stops. */
export function WhatItIs({ file, formula }: { file: DataFile; formula: string }) {
  const { engine } = useStore();
  const [found, setFound] = useState<{ of: string; say: string } | null>(null);
  useEffect(() => {
    if (!engine || !formula) return setFound(null);
    let here = true;
    const wait = setTimeout(() => {
      engine.choosing(file.id, { value: formula }).then(
        (a) => {
          if (!here || !a) return;
          if (a.by === 'contains') return setFound(null); // words, which go from nothing to nothing
          const none = a.missing ? plural(a.missing, '{n} case has no figure for it.', '{n} cases have no figure for it.') : '';
          const say = typeof a.least !== 'number' || typeof a.most !== 'number' ? t('No case has a figure for it.') : [t('From {least} to {most}, {average} on average.', { least: figure(a.least), most: figure(a.most), average: figure(a.average ?? 0) }), none].filter(Boolean).join(' ');
          setFound({ of: formula, say });
        },
        (error: unknown) => here && setFound({ of: formula, say: error instanceof Error ? error.message : t('That could not be worked out.') }),
      );
    }, 250);
    return () => {
      here = false;
      clearTimeout(wait);
    };
  }, [engine, file.id, formula]);
  return (
    <p role="status" className={cx('min-w-48 flex-1 self-center text-sm text-muted', found && found.of !== formula && 'opacity-60')}>
      {found?.say ?? ''}
    </p>
  );
}

/** The bands a number would be cut into and how many cases each has, before they are made. */
export function WhatBands({ file, bands }: { file: DataFile; bands: Record<string, unknown> | null }) {
  const { engine } = useStore();
  const [found, setFound] = useState('');
  const asked = bands ? JSON.stringify(bands) : '';
  useEffect(() => {
    if (!engine || !asked) return setFound('');
    let here = true;
    const wait = setTimeout(() => {
      engine.choosing(file.id, { bands: JSON.parse(asked) as Record<string, unknown> }).then(
        (a) => here && setFound((a?.answers ?? []).map((b) => t('{band} ({n})', { band: b.label ?? b.value, n: (b.n ?? 0).toLocaleString('en-GB') })).join('; ')),
        (error: unknown) => here && setFound(error instanceof Error ? error.message : ''),
      );
    }, 250);
    return () => {
      here = false;
      clearTimeout(wait);
    };
  }, [engine, file.id, asked]);
  return (
    <p role="status" className="line-clamp-4 min-w-48 flex-1 self-center text-sm text-muted">
      {found}
    </p>
  );
}

/** The answers there are now, which rules for new ones are written against. */
export function AnswersNow({ file, of }: { file: DataFile; of: string[] }) {
  const { engine } = useStore();
  const [found, setFound] = useState('');
  const names = of.join('\n');
  useEffect(() => {
    if (!engine || !names) return setFound('');
    let here = true;
    engine.choosing(file.id, { var: of[0]!, also: of.slice(1, 40), marked: true }).then(
      (a) => {
        if (!here || !a) return;
        if (a.answers && a.answers.length <= 20) return setFound(a.answers.map((b) => (b.label ? t('{code} {label} ({n})', { code: b.value, label: b.label, n: b.n ?? 0 }) : t('{band} ({n})', { band: b.value, n: b.n ?? 0 }))).join('; '));
        setFound(a.least !== undefined && a.most !== undefined ? t('From {least} to {most}.', { least: a.least.toLocaleString('en-GB'), most: a.most.toLocaleString('en-GB') }) : '');
      },
      () => here && setFound(''),
    );
    return () => {
      here = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once for each choice of variables
  }, [engine, file.id, names]);
  if (!found) return null;
  return (
    <p className="text-sm wrap-anywhere text-muted">
      <span className="font-semibold">{t('Answers now')}</span> {found}
    </p>
  );
}
