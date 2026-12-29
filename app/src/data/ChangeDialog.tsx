// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The dialog for one change from changes.ts: its fields, what is still
// missing, and the button that sends it. The engine's reason shows in a
// toast if it refuses, and the dialog stays open to put it right.

import { useId, useState } from 'react';
import type { FormEvent } from 'react';

import { Button } from '../fairfold/Button.tsx';
import { cx } from '../fairfold/cx.ts';
import { Dialog } from '../fairfold/dialog/Dialog.tsx';
import { useStay } from '../app/stay.ts';
import { useStore } from '../app/store.tsx';
import type { Guide } from '../app/store.tsx';
import type { DataFile, Slot, Variable } from '../engine/types.ts';
import { SlotPicker } from '../analyse/SlotPicker.tsx';
import { Icon } from '../ui/icons.tsx';
import { SUMMARIES, measuresOf, needs, rulesOf } from './changes.ts';
import type { Change, Field, Rule, Summary, Values } from './changes.ts';
import { MergeAnswers } from './MergeAnswers.tsx';
import { AnswersNow, WhatBands, WhatItIs, WorkOut } from './WorkOut.tsx';
import { asName, formulaOfWorking, workingOf } from './workings.ts';
import { ChooseCases, HowMany, OwnGroups, Ticks, conditionOf } from './ChooseCases.tsx';
import { t, tr } from '../i18n/index.ts';

const input = 'min-h-control w-full rounded-md border border-edge bg-surface px-2.5 text-sm';

const slotOf = (f: Extract<Field, { kind: 'vars' }>): Slot => ({
  id: f.id,
  label: tr(f.label),
  hint: f.hint ? tr(f.hint) : '',
  min: f.min,
  max: f.max,
  measures: f.measures ?? ['nominal', 'ordinal', 'scale'],
  types: f.types ?? ['number', 'text', 'date'],
});

/** goOn: what the guide goes on with once the change is made, when it was the guide that asked for it. onDone: told once it is made. */
export function ChangeDialog({ change, file, onClose, goOn, onDone }: { change: Change; file: DataFile; onClose: () => void; goOn?: (body: Record<string, unknown>) => (now: Guide) => Guide; onDone?: (body: Record<string, unknown>) => void }) {
  const { transform } = useStore();
  useStay(onClose);
  const id = useId();
  const [values, setValues] = useState<Values>(() => ({ ...change.start, ...change.now?.(file) }));
  const [saving, setSaving] = useState(false);
  const [tried, setTried] = useState(false);
  const set = (key: string, value: string | string[]) => setValues((v) => ({ ...v, [key]: value }));
  const fields = change.fields.filter((f) => !f.when || f.when(values, file));
  const missing = fields.filter((f) => needs(f, values, file));

  async function submit(event: FormEvent) {
    event.preventDefault();
    event.stopPropagation(); // opened from an analysis, which is a form too, and is not to run yet
    setTried(true);
    if (missing.length) {
      // The first field that lacks something can be far up a long form, so the reader is taken to it.
      const first = (event.currentTarget as HTMLElement).querySelector('[data-lacks]');
      first?.scrollIntoView?.({ block: 'nearest' });
      first?.querySelector<HTMLElement>('input, select, textarea, button')?.focus();
      return;
    }
    if (saving) return;
    setSaving(true);
    // A name typed as words is made one a formula can use, and the words are what the variable is called.
    const named = change.fields.filter((f) => f.kind === 'text' && f.name && typeof values[f.id] === 'string' && asName(String(values[f.id])) !== String(values[f.id]).trim());
    const said = named.length === 1 ? String(values[named[0]!.id]).trim() : '';
    const body = change.body({ ...values, ...Object.fromEntries(named.map((f) => [f.id, asName(String(values[f.id]))])) }, file);
    if (said && !body.label) body.label = said;
    const ok = await transform({ op: change.op, ...body }, { guide: goOn?.(body) });
    setSaving(false);
    if (ok) {
      onDone?.(body);
      onClose();
    }
  }

  return (
    <Dialog
      open
      onOpenChange={(open) => !open && onClose()}
      title={tr(change.title)}
      description={tr(change.about)}
      wide
      actions={
        <>
          {change.op === 'bins' && <WhatBands file={file} bands={missing.length ? null : change.body(values, file)} />}
          {change.op === 'compute' && <WhatItIs file={file} formula={fields.some((f) => f.kind === 'working') ? formulaOfWorking(workingOf(String(values.working ?? ''))) : String(values.expr ?? '').trim()} />}
          {fields.some((f) => f.kind === 'cases') && <HowMany file={file} formula={conditionOf(values, file)} />}
          <Button onClick={onClose}>{t('Cancel')}</Button>
          <Button variant={change.danger ? 'danger' : 'primary'} type="submit" form={`${id}-form`} aria-disabled={saving || undefined}>
            {saving ? t('Working…') : tr(change.verb)}
          </Button>
        </>
      }
    >
      <form id={`${id}-form`} onSubmit={(e) => void submit(e)} className="grid gap-5" noValidate>
        {fields.map((f) => (
          <div key={`${f.id}-${f.label}`} data-lacks={missing.includes(f) || undefined} className="grid min-w-0 gap-2">
            <FieldInput field={f} file={file} values={values} set={set} id={`${id}-${f.id}`} />
            {tried && missing.includes(f) && (
              <p role="alert" className="rounded-md bg-warning-soft px-3 py-2 text-sm text-ink">
                {needs(f, values, file)}
              </p>
            )}
          </div>
        ))}
      </form>
    </Dialog>
  );
}

function FieldInput({ field, file, values, set, id }: { field: Field; file: DataFile; values: Values; set: (k: string, v: string | string[]) => void; id: string }) {
  const value = values[field.id];
  const str = typeof value === 'string' ? value : '';
  const hint = 'hint' in field && field.hint ? <span id={`${id}-hint`} className="text-xs font-normal text-muted">{tr(field.hint)}</span> : null;
  const described = 'hint' in field && field.hint ? `${id}-hint` : undefined;

  switch (field.kind) {
    case 'vars': {
      const among = field.among ? values[field.among] : null;
      const offered = Array.isArray(among) ? file.variables.filter((v) => among.includes(v.name)) : file.variables;
      return <SlotPicker slot={slotOf(field)} variables={offered} sets={file.sets} chosen={(Array.isArray(value) ? value : []).filter((n) => !field.among || offered.some((v) => v.name === n))} onChange={(names) => set(field.id, names)} />;
    }
    case 'text':
    case 'list':
      return (
        <label className="grid gap-1 text-sm font-semibold">
          {tr(field.label)}
          <input
            value={str}
            onChange={(e) => set(field.id, e.target.value)}
            placeholder={'placeholder' in field && field.placeholder ? tr(field.placeholder) : undefined}
            aria-describedby={described}
            aria-required={('required' in field && field.required) || undefined}
            spellCheck={field.kind === 'text' && !field.mono && !field.name}
            className={cx(input, field.kind === 'text' && field.mono && 'font-mono')}
          />
          {hint}
        </label>
      );
    case 'number':
      return (
        <label className="grid gap-1 text-sm font-semibold">
          {tr(field.label)}
          <input type="number" value={str} min={field.min} max={field.max} step={field.step ?? 1} onChange={(e) => set(field.id, e.target.value)} aria-describedby={described} className="min-h-control w-32 rounded-md border border-edge bg-surface px-2.5 text-sm" />
          {hint}
        </label>
      );
    case 'choice':
      return (
        <fieldset className="grid gap-2">
          <legend className="mb-1 text-sm font-semibold">{tr(field.label)}</legend>
          {field.options.map((o) => (
            <label key={o.value} className="flex cursor-pointer items-start gap-2.5 text-sm">
              <input type="radio" name={id} value={o.value} checked={str === o.value} onChange={() => set(field.id, o.value)} className="mt-0.5 size-4 accent-(--color-accent)" />
              <span>
                {tr(o.label)}
                {o.hint && <span className="block text-xs text-muted">{tr(o.hint)}</span>}
              </span>
            </label>
          ))}
        </fieldset>
      );
    case 'rules':
      return (
        <div className="grid min-w-0 gap-3">
          <AnswersNow file={file} of={[values.vars ?? []].flat()} />
          <RulesInput rules={rulesOf(values)} onChange={(rules) => set(field.id, JSON.stringify(rules))} />
        </div>
      );
    case 'cases':
      return <ChooseCases file={file} boxes={str} formula={String(values.expr ?? '')} by={String(values.by ?? '')} set={set} />;
    case 'ticks':
      return <Ticks label={tr(field.label)} hint={field.hint ? tr(field.hint) : undefined} of={[values[field.of] ?? []].flat()} marked={field.marked} file={file} kept={str} onChange={(ticks) => set(field.id, ticks)} />;
    case 'day':
      return (
        <label className="grid gap-1 text-sm font-semibold">
          {tr(field.label)}
          <input type="date" placeholder="2025-06-30" value={str} onChange={(e) => set(field.id, e.target.value)} aria-describedby={described} className="min-h-control w-48 rounded-md border border-edge bg-surface px-2.5 text-sm" />
          {hint}
        </label>
      );
    case 'merge':
      return <MergeAnswers merging={str} file={file} of={[values[field.of] ?? []].flat()[0]} also={[values[field.of] ?? []].flat().slice(1, 40)} onChange={(m) => set(field.id, m)} />;
    case 'working':
      return <WorkOut working={str} file={file} onChange={(working) => set(field.id, working)} />;
    case 'groups':
      return <OwnGroups groups={str} file={file} onChange={(groups) => set(field.id, groups)} />;
    case 'measures':
      return <SummariesInput variables={file.variables} summaries={measuresOf(values, field.id)} onChange={(list) => set(field.id, JSON.stringify(list))} />;
  }
}

function SummariesInput({ variables, summaries, onChange }: { variables: Variable[]; summaries: Summary[]; onChange: (list: Summary[]) => void }) {
  const edit = (i: number, next: Partial<Summary>) => onChange(summaries.map((m, j) => (j === i ? { ...m, ...next } : m)));
  return (
    <fieldset className="grid gap-2">
      <legend className="mb-1 text-sm font-semibold">{t('Summaries')}</legend>
      <p className="-mt-1 text-xs text-muted">{t('Each makes a variable in the new file, such as income_mean. The number of cases in each group is always there.')}</p>
      {summaries.map((m, i) => {
        const v = variables.find((x) => x.name === m.var);
        const labels = Object.entries(v?.values ?? {});
        return (
          <div key={i} className="grid gap-2">
            <div className="flex items-center gap-2">
              <select aria-label={t('Kind of summary {n}', { n: i + 1 })} value={m.fn} onChange={(e) => edit(i, { fn: e.target.value })} className="min-h-control w-64 shrink-0 rounded-md border border-edge bg-surface px-2.5 text-sm">
                {SUMMARIES.map((s) => (
                  <option key={s.value} value={s.value} disabled={s.numbers && v !== undefined && v.type !== 'number'}>
                    {tr(s.label)}
                  </option>
                ))}
              </select>
              <span className="shrink-0 text-sm text-muted">{t('of##a summary of a variable')}</span>
              <select aria-label={t('Variable for summary {n}', { n: i + 1 })} value={m.var} onChange={(e) => edit(i, { var: e.target.value, is: '' })} className={input}>
                <option value="">{t('Choose a variable')}</option>
                {variables.map((x) => (
                  <option key={x.name} value={x.name} disabled={x.type !== 'number' && SUMMARIES.find((s) => s.value === m.fn)?.numbers}>
                    {x.name}
                    {x.label ? ` (${x.label})` : ''}
                  </option>
                ))}
              </select>
              <button
                type="button"
                onClick={() => onChange(summaries.filter((_, j) => j !== i))}
                disabled={summaries.length === 1}
                className="inline-flex min-h-control min-w-control shrink-0 items-center justify-center rounded-md text-muted hover:bg-danger-soft hover:text-danger disabled:opacity-40"
              >
                <Icon name="trash" />
                <span className="sr-only">{t('Remove summary {n}', { n: i + 1 })}</span>
              </button>
            </div>
            {m.fn === 'share' && v && (
              <label className="flex items-center gap-2 text-sm">
                <span className="shrink-0 text-muted">{t('The answer')}</span>
                {labels.length > 0 ? (
                  <select value={m.is ?? ''} onChange={(e) => edit(i, { is: e.target.value })} className={input}>
                    <option value="">{t('Choose an answer')}</option>
                    {labels.map(([code, label]) => (
                      <option key={code} value={code}>
                        {label}
                      </option>
                    ))}
                  </select>
                ) : (
                  <input value={m.is ?? ''} onChange={(e) => edit(i, { is: e.target.value })} placeholder={t('As it is in the data, such as Yes')} spellCheck={false} className={input} />
                )}
              </label>
            )}
          </div>
        );
      })}
      <div>
        <Button onClick={() => onChange([...summaries, { var: '', fn: 'mean' }])}>
          <Icon name="plus" />
          {t('Add a summary')}
        </Button>
      </div>
    </fieldset>
  );
}

function RulesInput({ rules, onChange }: { rules: Rule[]; onChange: (rules: Rule[]) => void }) {
  const edit = (i: number, key: keyof Rule, text: string) => onChange(rules.map((r, j) => (j === i ? { ...r, [key]: text } : r)));
  return (
    <fieldset className="grid gap-2">
      <legend className="mb-1 text-sm font-semibold">{t('Rules')}</legend>
      <p className="-mt-1 text-xs text-muted">
        {t('An old value such as 3, a range such as 18-24, lo-17 or 65-hi, or the words missing or else. The new value is a value, missing, or copy to keep the old one.')}
      </p>
      {rules.map((r, i) => (
        <div key={i} className="flex items-center gap-2">
          <input aria-label={t('Old value, rule {n}', { n: i + 1 })} value={r.from} onChange={(e) => edit(i, 'from', e.target.value)} className={cx(input, 'font-mono')} spellCheck={false} />
          <Icon name="chevron" className="shrink-0 text-muted" />
          <input aria-label={t('New value, rule {n}', { n: i + 1 })} value={r.to} onChange={(e) => edit(i, 'to', e.target.value)} className={cx(input, 'font-mono')} spellCheck={false} />
          <button
            type="button"
            onClick={() => onChange(rules.filter((_, j) => j !== i))}
            disabled={rules.length === 1}
            className="inline-flex min-h-control min-w-control shrink-0 items-center justify-center rounded-md text-muted hover:bg-danger-soft hover:text-danger disabled:opacity-40"
          >
            <Icon name="trash" />
            <span className="sr-only">{t('Remove rule {n}', { n: i + 1 })}</span>
          </button>
        </div>
      ))}
      <div>
        <Button onClick={() => onChange([...rules, { from: '', to: '' }])}>
          <Icon name="plus" />
          {t('Add a rule')}
        </Button>
      </div>
    </fieldset>
  );
}
