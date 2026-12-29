// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Which cases to use: a variable and the answers ticked, or from where to
// where, as many as wanted, with how many cases that leaves said all along.
// Whoever would sooner type a formula can.

import { useEffect, useId, useRef, useState } from 'react';

import { useStore } from '../app/store.tsx';
import type { OwnGroup } from './conditions.ts';
import type { Choosing, DataFile, PickedCases, Variable } from '../engine/types.ts';
import { Button } from '../fairfold/Button.tsx';
import { cx } from '../fairfold/cx.ts';
import { plural, t } from '../i18n/index.ts';
import { Icon } from '../ui/icons.tsx';
import { boxesOf, groupsOf, wholeFormula } from './conditions.ts';

export const input = 'min-h-control rounded-md border border-edge bg-surface px-2.5 text-sm';
export const tick = 'mt-0.5 size-4 shrink-0 accent-(--color-accent)';
/** Past this many answers there is a box to look for one. */
export const A_LONG_LIST = 12;
/** Past this many a list to tick is no quicker than typing one or two. */
const A_FEW = 60;

type By = 'answers' | 'range' | 'contains';
const byOf = (box: PickedCases): By | null => (box.answers || box.leave ? 'answers' : box.contains !== undefined ? 'contains' : box.from !== undefined || box.to !== undefined ? 'range' : null);
const blankOf = (by: By): Partial<PickedCases> => (by === 'answers' ? { answers: [] } : by === 'contains' ? { contains: '' } : { from: '', to: '' });

interface Props {
  file: DataFile;
  boxes: string;
  formula: string;
  by: string;
  set: (key: string, value: string) => void;
}

export function ChooseCases({ file, boxes, formula, by, set }: Props) {
  const held = boxesOf(boxes);
  const typed = by === 'formula';
  const change = (list: PickedCases[]) => set('conditions', JSON.stringify(list));
  const now = conditionOf({ by, expr: formula, conditions: boxes }, file);
  return (
    <div className="grid min-w-0 grid-cols-1 gap-3">
      {typed ? (
        <label className="grid gap-1 text-sm font-semibold">
          {t('Condition')}
          <input value={formula} onChange={(e) => set('expr', e.target.value)} placeholder="age >= 18 and region = 2" spellCheck={false} aria-required className={cx(input, 'w-full font-mono')} />
        </label>
      ) : (
        <Boxes legend={t('Use the cases where')} held={held} file={file} onChange={change} />
      )}
      <button
        type="button"
        className="justify-self-start text-sm font-medium text-accent underline underline-offset-2"
        onClick={() => {
          if (!typed && now) set('expr', now);
          set('by', typed ? 'boxes' : 'formula');
        }}
      >
        {typed ? t('Choose from lists instead') : t('Type a formula instead')}
      </button>
    </div>
  );
}

/** Conditions that must all hold. of: the group they are for, where there are several. */
/** Answers to tick, of one question or of several together. Where there are too many, they are typed. */
export function Ticks({ label, hint, of, marked, file, kept, onChange }: { label: string; hint?: string; of: string[]; marked?: boolean; file: DataFile; kept: string; onChange: (kept: string) => void }) {
  const { engine } = useStore();
  const [seen, setSeen] = useState<{ of: string; is: Choosing } | null>(null);
  const now = useRef({ kept, onChange });
  now.current = { kept, onChange };
  const names = of.join('\n');
  const v = file.variables.find((x) => x.name === of[0]);
  useEffect(() => {
    if (!engine || !v) return;
    let here = true;
    const known = (a: Choosing | null) => {
      if (!here) return;
      const is = a ?? labelledAnswers(v);
      setSeen({ of: names, is });
      // Those ticked for other variables, which this list does not show, are not kept out of sight
      const { kept: was, onChange: say } = now.current;
      if (was && is.answers && is.answers.length <= A_FEW) say(JSON.stringify((was.startsWith('[') ? (JSON.parse(was) as (string | number)[]) : []).filter((x) => is.answers!.some((b) => b.value === x))));
    };
    engine.choosing(file.id, { var: v.name, also: of.slice(1, 40), ...(marked ? { marked } : {}) }).then(known, () => known(null));
    return () => {
      here = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once for each choice of variables
  }, [engine, file.id, names]);
  if (!v) return <p className="text-sm text-muted">{t('The answers are listed here once a variable is chosen.')}</p>;
  if (!seen) return null;
  const answers = seen.is.answers;
  if (!answers || answers.length > A_FEW)
    return (
      <label className="grid gap-1 text-sm font-semibold">
        {label}
        <input value={kept.startsWith('[') ? '' : kept.replace(/^=/, '')} onChange={(e) => onChange(`=${e.target.value}`)} spellCheck={false} className={cx(input, 'w-full')} />
        <span className="text-xs font-normal text-muted">{t('Separated by commas, such as 8, 9, -9.')}</span>
      </label>
    );
  let ticked: (string | number)[] = [];
  if (kept.startsWith('[')) ticked = JSON.parse(kept) as (string | number)[];
  return (
    <fieldset className="grid min-w-0 grid-cols-1 gap-2">
      <legend className="mb-1 text-sm font-semibold">{label}</legend>
      {hint && <p className="-mt-1 text-xs text-muted">{hint}</p>}
      <div className="grid max-h-56 gap-1.5 overflow-y-auto sm:grid-cols-2">
        {answers.map((a) => (
          <label key={String(a.value)} className="flex min-w-0 cursor-pointer items-start gap-2.5 text-sm">
            <input type="checkbox" checked={a.already || ticked.includes(a.value)} disabled={a.already} onChange={(e) => onChange(JSON.stringify(e.target.checked ? [...ticked, a.value] : ticked.filter((x) => x !== a.value)))} className={tick} />
            <span className="min-w-0 wrap-anywhere">
              {a.label ? `${saidOf(a)} (${a.value})` : saidOf(a)}
              {a.n !== undefined && <span className="text-muted"> {a.n.toLocaleString('en-GB')}</span>}
              {a.already && <span className="text-muted"> {t('already marked')}</span>}
            </span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

export function Boxes({ legend, held, file, onChange, of }: { legend: string; held: PickedCases[]; file: DataFile; onChange: (list: PickedCases[]) => void; of?: number }) {
  return (
    <fieldset className="grid min-w-0 grid-cols-1 gap-3">
      <legend className="mb-1 text-sm font-semibold">{legend}</legend>
      {held.map((box, i) => (
        <OneBox
          key={i}
          n={i + 1}
          of={of}
          box={box}
          file={file}
          onChange={(next) => onChange(held.map((b, j) => (j === i ? next : b)))}
          onRemove={held.length > 1 ? () => onChange(held.filter((_, j) => j !== i)) : undefined}
        />
      ))}
      <div>
        <Button onClick={() => onChange([...held, { var: '' }])}>
          <Icon name="plus" />
          {t('And another condition')}
        </Button>
      </div>
    </fieldset>
  );
}

/** The condition as it stands, as a formula. Empty while it is unfinished. */
export const conditionOf = (v: Record<string, unknown>, file: DataFile): string => (v.by === 'formula' ? String(v.expr ?? '').trim() : wholeFormula(boxesOf(String(v.conditions ?? '')), file));

/** How many cases a condition leaves, asked for once the typing stops. */
export function HowMany({ file, formula }: { file: DataFile; formula: string }) {
  const { engine } = useStore();
  const [found, setFound] = useState<{ of: string; say: string; wrong?: boolean } | null>(null);
  useEffect(() => {
    if (!engine || !formula) return setFound(null);
    let here = true;
    const wait = setTimeout(() => {
      engine.choosing(file.id, { expr: formula }).then(
        (a) => {
          if (!here) return;
          if (!a) return setFound(null);
          const cases = t('{n} of {total} cases', { n: (a.n ?? 0).toLocaleString('en-GB'), total: (a.of ?? 0).toLocaleString('en-GB') });
          setFound({ of: formula, say: !a.n ? t('No case is like that.') : a.words ? t('{cases}: {words}', { cases, words: a.words }) : cases, wrong: !a.n });
        },
        (error: unknown) => here && setFound({ of: formula, say: error instanceof Error ? error.message : t('That could not be worked out.'), wrong: true }),
      );
    }, 250);
    return () => {
      here = false;
      clearTimeout(wait);
    };
  }, [engine, file.id, formula]);
  return (
    <p role="status" className={cx('line-clamp-3 min-w-48 flex-1 self-center text-sm', found?.wrong ? 'font-medium text-ink' : 'text-muted', found && found.of !== formula && 'opacity-60')}>
      {found?.say ?? ''}
    </p>
  );
}

function OneBox({ n, of, box, file, onChange, onRemove }: { n: number; of?: number; box: PickedCases; file: DataFile; onChange: (box: PickedCases) => void; onRemove?: () => void }) {
  const { engine } = useStore();
  const id = useId();
  const v = file.variables.find((x) => x.name === box.var);
  const [seen, setSeen] = useState<{ of: string; is: Choosing } | null>(null);
  const known = seen && seen.of === box.var ? seen.is : null;
  useEffect(() => {
    if (!engine || !v) return;
    let here = true;
    engine.choosing(file.id, { var: v.name }).then(
      (a) => here && setSeen({ of: v.name, is: a ?? labelledAnswers(v) }),
      () => here && setSeen({ of: v.name, is: labelledAnswers(v) }),
    );
    return () => {
      here = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once for each variable chosen
  }, [engine, file.id, v?.name]);

  const by: By | null = byOf(box) ?? known?.by ?? null;
  const ways: By[] = !v || !known ? [] : v.type === 'number' && known.answers ? ['answers', 'range'] : v.type === 'text' && known.answers ? ['answers', 'contains'] : [];
  const called = v ? v.label || v.name : '';
  return (
    <div className="grid min-w-0 grid-cols-1 gap-3 rounded-lg border border-divider p-3">
      <div className="flex items-center gap-2">
        <select aria-label={of ? t('Variable for condition {n} of group {group}', { n, group: of }) : t('Variable for condition {n}', { n })} value={box.var} onChange={(e) => onChange({ var: e.target.value })} className={cx(input, 'w-full min-w-0')}>
          <option value="">{t('Choose a variable')}</option>
          {file.variables.map((x) => (
            <option key={x.name} value={x.name}>
              {x.name}
              {x.label && x.label !== x.name ? ` (${x.label})` : ''}
            </option>
          ))}
        </select>
        {ways.length > 0 && (
          <select aria-label={t('How to choose by {name}', { name: called })} value={by ?? ''} onChange={(e) => onChange({ var: box.var, ...(box.missing ? { missing: true } : {}), ...blankOf(e.target.value as By) })} className={cx(input, 'shrink-0')}>
            {ways.map((w) => (
              <option key={w} value={w}>
                {w === 'answers' ? t('is one of') : w === 'range' ? t('is from … to …') : t('contains')}
              </option>
            ))}
          </select>
        )}
        {onRemove && (
          <button type="button" onClick={onRemove} className="inline-flex min-h-control min-w-control shrink-0 items-center justify-center rounded-md text-muted hover:bg-danger-soft hover:text-danger">
            <Icon name="trash" />
            <span className="sr-only">{t('Remove condition {n}', { n })}</span>
          </button>
        )}
      </div>
      {v && by === 'answers' && known?.answers && <Answers box={box} known={known} called={called} onChange={onChange} />}
      {v && by === 'range' && (
        <div className="flex flex-wrap items-end gap-3">
          {(['from', 'to'] as const).map((end) => (
            <label key={end} className="grid gap-1 text-sm font-medium">
              {end === 'from' ? t('From') : t('To')}
              <input
                type={v.type === 'date' ? 'date' : 'text'}
                placeholder={v.type === 'date' ? '2025-06-30' : undefined} // shown where a box for a date is one to type in
                inputMode={v.type === 'date' ? undefined : 'decimal'}
                value={String(box[end] ?? '')}
                onChange={(e) => onChange({ from: '', to: '', ...box, [end]: e.target.value })}
                aria-describedby={`${id}-span`}
                className={cx(input, 'w-40')}
              />
            </label>
          ))}
          <p id={`${id}-span`} className="pb-2 text-xs text-muted">
            {known?.least !== undefined && known.most !== undefined ? t('In the file, {least} to {most}. Leave either empty for no limit.', { least: ending(known.least, v), most: ending(known.most, v) }) : t('Leave either empty for no limit.')}
          </p>
        </div>
      )}
      {v && by === 'contains' && (
        <label className="grid gap-1 text-sm font-medium">
          {t('These letters, large or small')}
          <input value={box.contains ?? ''} onChange={(e) => onChange({ ...box, contains: e.target.value })} spellCheck={false} className={cx(input, 'w-full')} />
        </label>
      )}
      {v && by && (known?.missing ?? 0) > 0 && (
        <label className="flex cursor-pointer items-start gap-2.5 text-sm">
          <input type="checkbox" checked={box.missing === true} onChange={(e) => onChange({ ...blankOf(by), ...box, missing: e.target.checked })} className={tick} />
          <span>{plural(known!.missing, 'And the {n} case with nothing there', 'And the {n} cases with nothing there')}</span>
        </label>
      )}
    </div>
  );
}

/** The labelled answers, for an engine that counts nothing. */
export const labelledAnswers = (v: Variable): Choosing => ({
  missing: 0,
  by: Object.keys(v.values).length ? 'answers' : v.type === 'text' ? 'contains' : 'range',
  ...(Object.keys(v.values).length ? { answers: Object.entries(v.values).map(([value, label]) => ({ value: v.type === 'number' ? Number(value) : value, label })) } : {}),
});

const ending = (value: string | number, v: Variable) =>
  v.type === 'date' ? new Date(`${value}T12:00:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }) : Number(value).toLocaleString('en-GB', { maximumFractionDigits: 6, useGrouping: Math.abs(Number(value)) >= 3000 });

/** An answer as it is read. */
export const saidOf = (a: { value: string | number; label?: string | null }) => a.label || (a.value === '' ? t('Blank') : String(a.value));

function Answers({ box, known, called, onChange }: { box: PickedCases; known: Choosing; called: string; onChange: (box: PickedCases) => void }) {
  const [look, setLook] = useState('');
  const answers = known.answers ?? [];
  const said = saidOf;
  const shown = look.trim() ? answers.filter((a) => said(a).toLowerCase().includes(look.trim().toLowerCase())) : answers;
  const on = (value: string | number) => (box.leave ? !box.leave.includes(value) : (box.answers ?? []).includes(value));
  const turn = (value: string | number, to: boolean) => {
    const list = (box.leave ?? box.answers ?? []).filter((x) => x !== value);
    const next = to === !box.leave ? [...list, value] : list;
    // In the order they are listed, however they were ticked
    const inOrder = answers.map((a) => a.value).filter((x) => next.includes(x));
    onChange({ var: box.var, ...(box.missing ? { missing: true } : {}), ...(box.leave ? { leave: inOrder } : { answers: inOrder }) });
  };
  const blank = known.missing > 0 ? { missing: true } : {};
  return (
    <fieldset className="grid min-w-0 grid-cols-1 gap-2">
      <legend className="sr-only">{t('Answers to {name}', { name: called })}</legend>
      <div className="flex flex-wrap items-center gap-3">
        {answers.length > A_LONG_LIST && <input type="search" value={look} onChange={(e) => setLook(e.target.value)} aria-label={t('Look for an answer')} placeholder={t('Look for an answer')} className={cx(input, 'w-56')} />}
        <button type="button" className="text-sm font-medium text-accent underline underline-offset-2" onClick={() => onChange({ var: box.var, leave: [], ...blank })}>
          {t('Tick all')}
        </button>
        <button type="button" className="text-sm font-medium text-accent underline underline-offset-2" onClick={() => onChange({ var: box.var, answers: [] })}>
          {t('Untick all')}
        </button>
      </div>
      <div className="grid max-h-56 gap-1.5 overflow-y-auto sm:grid-cols-2">
        {shown.map((a) => (
          <label key={String(a.value)} className="flex min-w-0 cursor-pointer items-start gap-2.5 text-sm">
            <input type="checkbox" checked={on(a.value)} onChange={(e) => turn(a.value, e.target.checked)} className={tick} />
            <span className="min-w-0 wrap-anywhere">
              {said(a)}
              {a.n !== undefined && <span className="text-muted"> {a.n.toLocaleString('en-GB')}</span>}
            </span>
          </label>
        ))}
        {!shown.length && <p className="text-sm text-muted">{t('No answer has those letters.')}</p>}
      </div>
    </fieldset>
  );
}


/** Groups to make, each with a name, its conditions and how many cases are like that. */
export function OwnGroups({ groups, file, onChange }: { groups: string; file: DataFile; onChange: (groups: string) => void }) {
  const held = groupsOf(groups);
  const change = (list: OwnGroup[]) => onChange(JSON.stringify(list));
  const edit = (i: number, next: Partial<OwnGroup>) => change(held.map((g, j) => (j === i ? { ...g, ...next } : g)));
  return (
    <div className="grid min-w-0 grid-cols-1 gap-4">
      {held.map((g, i) => (
        <section key={i} aria-label={t('Group {n}', { n: i + 1 })} className={cx('grid min-w-0 grid-cols-1 gap-3', i > 0 && 'border-t border-divider pt-4')}>
          <div className="flex items-end gap-2">
            <label className="grid min-w-0 flex-1 gap-1 text-sm font-semibold">
              {t('Name of group {n}', { n: i + 1 })}
              <input value={g.name} onChange={(e) => edit(i, { name: e.target.value })} placeholder={t('Left empty, it is called what you choose below')} className={cx(input, 'w-full')} />
            </label>
            {held.length > 1 && (
              <button type="button" onClick={() => change(held.filter((_, j) => j !== i))} className="inline-flex min-h-control min-w-control shrink-0 items-center justify-center rounded-md text-muted hover:bg-danger-soft hover:text-danger">
                <Icon name="trash" />
                <span className="sr-only">{t('Remove group {n}', { n: i + 1 })}</span>
              </button>
            )}
          </div>
          <Boxes legend={t('Cases where')} held={g.boxes} file={file} of={i + 1} onChange={(boxes) => edit(i, { boxes })} />
          <HowMany file={file} formula={wholeFormula(g.boxes, file)} />
        </section>
      ))}
      <div className="flex flex-wrap items-center gap-3">
        <Button onClick={() => change([...held, { name: '', boxes: [{ var: '' }] }])}>
          <Icon name="plus" />
          {t('Add a group')}
        </Button>
        {held.length > 1 && <p className="text-xs text-muted">{t('A case that fits more than one goes in the first.')}</p>}
      </div>
    </div>
  );
}
