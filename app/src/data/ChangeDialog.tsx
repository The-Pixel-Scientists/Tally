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
import { useStore } from '../app/store.tsx';
import type { DataFile, Slot } from '../engine/types.ts';
import { SlotPicker } from '../analyse/SlotPicker.tsx';
import { Icon } from '../ui/icons.tsx';
import { needs, rulesOf } from './changes.ts';
import type { Change, Field, Rule, Values } from './changes.ts';

const input = 'min-h-control w-full rounded-md border border-edge bg-surface px-2.5 text-sm';

const slotOf = (f: Extract<Field, { kind: 'vars' }>): Slot => ({
  id: f.id,
  label: f.label,
  hint: f.hint ?? '',
  min: f.min,
  max: f.max,
  measures: f.measures ?? ['nominal', 'ordinal', 'scale'],
  types: f.types ?? ['number', 'text', 'date'],
});

export function ChangeDialog({ change, file, onClose }: { change: Change; file: DataFile; onClose: () => void }) {
  const { transform } = useStore();
  const id = useId();
  const [values, setValues] = useState<Values>(change.start ?? {});
  const [saving, setSaving] = useState(false);
  const [tried, setTried] = useState(false);
  const set = (key: string, value: string | string[]) => setValues((v) => ({ ...v, [key]: value }));
  const fields = change.fields.filter((f) => !f.when || f.when(values));
  const missing = fields.map((f) => needs(f, values)).filter(Boolean) as string[];

  async function submit(event: FormEvent) {
    event.preventDefault();
    setTried(true);
    if (missing.length || saving) return;
    setSaving(true);
    const ok = await transform({ op: change.op, ...change.body(values) });
    setSaving(false);
    if (ok) onClose();
  }

  return (
    <Dialog
      open
      onOpenChange={(open) => !open && onClose()}
      title={change.title}
      description={change.about}
      wide
      actions={
        <>
          <Button onClick={onClose}>Cancel</Button>
          <Button variant={change.danger ? 'danger' : 'primary'} type="submit" form={`${id}-form`} aria-disabled={saving || undefined}>
            {saving ? 'Working…' : change.verb}
          </Button>
        </>
      }
    >
      <form id={`${id}-form`} onSubmit={(e) => void submit(e)} className="grid gap-5" noValidate>
        {fields.map((f) => (
          <FieldInput key={f.id} field={f} file={file} values={values} set={set} id={`${id}-${f.id}`} />
        ))}
        {tried && missing.length > 0 && (
          <div role="alert" className="rounded-md bg-warning-soft px-3 py-2 text-sm text-ink">
            {missing.map((m) => (
              <p key={m}>{m}</p>
            ))}
          </div>
        )}
      </form>
    </Dialog>
  );
}

function FieldInput({ field, file, values, set, id }: { field: Field; file: DataFile; values: Values; set: (k: string, v: string | string[]) => void; id: string }) {
  const value = values[field.id];
  const str = typeof value === 'string' ? value : '';
  const hint = 'hint' in field && field.hint ? <span id={`${id}-hint`} className="text-xs font-normal text-muted">{field.hint}</span> : null;
  const described = 'hint' in field && field.hint ? `${id}-hint` : undefined;

  switch (field.kind) {
    case 'vars':
      return <SlotPicker slot={slotOf(field)} variables={file.variables} chosen={Array.isArray(value) ? value : []} onChange={(names) => set(field.id, names)} />;
    case 'text':
    case 'list':
      return (
        <label className="grid gap-1 text-sm font-semibold">
          {field.label}
          <input
            value={str}
            onChange={(e) => set(field.id, e.target.value)}
            placeholder={'placeholder' in field ? field.placeholder : undefined}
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
          {field.label}
          <input type="number" value={str} min={field.min} max={field.max} step={field.step ?? 1} onChange={(e) => set(field.id, e.target.value)} aria-describedby={described} className={cx(input, 'w-32')} />
          {hint}
        </label>
      );
    case 'choice':
      return (
        <fieldset className="grid gap-2">
          <legend className="mb-1 text-sm font-semibold">{field.label}</legend>
          {field.options.map((o) => (
            <label key={o.value} className="flex cursor-pointer items-start gap-2.5 text-sm">
              <input type="radio" name={id} value={o.value} checked={str === o.value} onChange={() => set(field.id, o.value)} className="mt-0.5 size-4 accent-(--color-accent)" />
              <span>
                {o.label}
                {o.hint && <span className="block text-xs text-muted">{o.hint}</span>}
              </span>
            </label>
          ))}
        </fieldset>
      );
    case 'rules':
      return <RulesInput rules={rulesOf(values)} onChange={(rules) => set(field.id, JSON.stringify(rules))} />;
  }
}

function RulesInput({ rules, onChange }: { rules: Rule[]; onChange: (rules: Rule[]) => void }) {
  const edit = (i: number, key: keyof Rule, text: string) => onChange(rules.map((r, j) => (j === i ? { ...r, [key]: text } : r)));
  return (
    <fieldset className="grid gap-2">
      <legend className="mb-1 text-sm font-semibold">Rules</legend>
      <p className="-mt-1 text-xs text-muted">
        An old value such as 3, a range such as 18-24, lo-17 or 65-hi, or the words missing or else. The new value is a value, missing, or copy to keep the old one.
      </p>
      {rules.map((r, i) => (
        <div key={i} className="flex items-center gap-2">
          <input aria-label={`Old value, rule ${i + 1}`} value={r.from} onChange={(e) => edit(i, 'from', e.target.value)} className={cx(input, 'font-mono')} spellCheck={false} />
          <Icon name="chevron" className="shrink-0 text-muted" />
          <input aria-label={`New value, rule ${i + 1}`} value={r.to} onChange={(e) => edit(i, 'to', e.target.value)} className={cx(input, 'font-mono')} spellCheck={false} />
          <button
            type="button"
            onClick={() => onChange(rules.filter((_, j) => j !== i))}
            disabled={rules.length === 1}
            className="inline-flex min-h-control min-w-control shrink-0 items-center justify-center rounded-md text-muted hover:bg-danger-soft hover:text-danger disabled:opacity-40"
          >
            <Icon name="trash" />
            <span className="sr-only">Remove rule {i + 1}</span>
          </button>
        </div>
      ))}
      <div>
        <Button onClick={() => onChange([...rules, { from: '', to: '' }])}>
          <Icon name="plus" />
          Add a rule
        </Button>
      </div>
    </fieldset>
  );
}
