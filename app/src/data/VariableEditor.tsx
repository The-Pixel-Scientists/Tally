// SPDX-License-Identifier: AGPL-3.0-or-later
//
// One variable's description, to change: its name, label, measure level,
// value labels and missing codes. Saving sends one change to the engine, so
// one Undo takes it all back.

import { useId, useState } from 'react';
import type { FormEvent } from 'react';

import { Button } from '../fairfold/Button.tsx';
import { Dialog } from '../fairfold/dialog/Dialog.tsx';
import { useStore } from '../app/store.tsx';
import type { Measure, Variable } from '../engine/types.ts';
import { Icon, useMeasureWords } from '../ui/icons.tsx';
import { missingWords, parseMissing } from './missing.ts';
import { t } from '../i18n/index.ts';

const field = 'min-h-control w-full rounded-md border border-edge bg-surface px-2.5 text-sm';

/** "refused; don't know" back to the codes they name, for a text variable (parseMissing reads a number's). */
export function parseCodes(text: string): string[] {
  return text.split(/[,;]/).map((p) => p.trim()).filter(Boolean);
}

export function VariableEditor({ variable, onClose }: { variable: Variable; onClose: () => void }) {
  const measureWords = useMeasureWords();
  const { transform } = useStore();
  const id = useId();
  const [name, setName] = useState(variable.name);
  const [label, setLabel] = useState(variable.label);
  const [measure, setMeasure] = useState<Measure>(variable.measure);
  const [type, setType] = useState(variable.type);
  const [values, setValues] = useState<[string, string][]>(Object.entries(variable.values));
  const asKept = missingWords(variable);
  const [missing, setMissing] = useState(asKept);
  const numeric = variable.type === 'number';
  const typed = numeric ? parseMissing(missing) : { missing: parseCodes(missing), ranges: [] };
  const twoRanges = typed.ranges.length > 1;
  const [saving, setSaving] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (twoRanges) return document.getElementById(`${id}-codes`)?.focus();
    setSaving(true);
    const ok = await transform({
      op: 'variable',
      name: variable.name,
      ...(name.trim() !== variable.name ? { rename: name.trim() } : {}),
      label,
      measure: type === 'text' && measure === 'scale' ? 'nominal' : measure,
      ...(type !== variable.type ? { type } : {}),
      values: Object.fromEntries(values.filter(([k, l]) => k.trim() && l.trim()).map(([k, l]) => [k.trim(), l.trim()])),
      // Sent only when it was typed in: a long list, or a code with a comma in it, would not come back the same.
      ...(missing !== asKept ? { missing: typed.missing, ...(typed.ranges[0] || variable.missing_range ? { missing_range: typed.ranges[0] ?? null } : {}) } : {}),
    });
    setSaving(false);
    if (ok) onClose();
  }

  const set = (i: number, at: 0 | 1, text: string) => setValues((list) => list.map((row, j) => (j === i ? (at === 0 ? [text, row[1]] : [row[0], text]) : row)));

  return (
    <Dialog
      open
      onOpenChange={(open) => !open && onClose()}
      title={t('Describe {name}', { name: variable.name })}
      description={t('How this variable is named, labelled and treated in analyses.')}
      wide
      actions={
        <>
          <Button onClick={onClose}>{t('Cancel')}</Button>
          <Button variant="primary" type="submit" form={`${id}-form`} aria-disabled={saving || undefined}>
            {saving ? t('Saving…') : t('Save')}
          </Button>
        </>
      }
    >
      <form id={`${id}-form`} onSubmit={(e) => void submit(e)} className="grid gap-4">
        <div className="grid gap-4 sm:grid-cols-[2fr_1fr_1fr]">
          <label className="grid content-start gap-1 text-sm font-semibold">
            {t('Name')}
            <input value={name} onChange={(e) => setName(e.target.value)} className={field} spellCheck={false} aria-describedby={`${id}-name`} />
            <span id={`${id}-name`} className="text-xs font-normal text-muted">
              {t('Starts with a letter. Letters, digits, dots and underscores.')}
            </span>
          </label>
          <label className="grid content-start gap-1 text-sm font-semibold">
            {t('Type')}
            <select value={type} onChange={(e) => setType(e.target.value as Variable['type'])} className={field} disabled={variable.type === 'date'} aria-describedby={type === 'number' && variable.type === 'text' ? `${id}-type` : undefined}>
              <option value="number">{t('Number')}</option>
              <option value="text">{t('Text')}</option>
              {variable.type === 'date' && <option value="date">{t('Date')}</option>}
            </select>
            {type === 'number' && variable.type === 'text' && (
              <span id={`${id}-type`} className="text-xs font-normal text-muted">
                {t('Values that are not numbers become missing.')}
              </span>
            )}
          </label>
          <label className="grid content-start gap-1 text-sm font-semibold">
            {t('Measure')}
            <select value={measure} onChange={(e) => setMeasure(e.target.value as Measure)} className={field}>
              {(['nominal', 'ordinal', 'scale'] as const).map((m) => (
                <option key={m} value={m} disabled={m === 'scale' && type === 'text'}>
                  {measureWords[m]}
                </option>
              ))}
            </select>
          </label>
        </div>
        <label className="grid gap-1 text-sm font-semibold">
          {t('Label')}
          <input value={label} onChange={(e) => setLabel(e.target.value)} className={field} placeholder={t('What the variable records, in words')} />
        </label>

        <fieldset className="grid gap-2">
          <legend className="mb-1 text-sm font-semibold">{t('Value labels')}</legend>
          {values.length === 0 && <p className="text-sm text-muted">{t('None yet. Value labels say what each code means, such as 1 for Men.')}</p>}
          {values.map(([code, words], i) => (
            <div key={i} className="flex items-center gap-2">
              <input aria-label={t('Value {n}', { n: i + 1 })} value={code} onChange={(e) => set(i, 0, e.target.value)} className="min-h-control w-24 shrink-0 rounded-md border border-edge bg-surface px-2.5 text-sm" inputMode={numeric ? 'decimal' : undefined} />
              <input aria-label={t('Label for value {n}', { n: i + 1 })} value={words} onChange={(e) => set(i, 1, e.target.value)} className={field} />
              <button
                type="button"
                onClick={() => setValues((list) => list.filter((_, j) => j !== i))}
                className="inline-flex min-h-control min-w-control shrink-0 items-center justify-center rounded-md text-muted hover:bg-danger-soft hover:text-danger"
              >
                <Icon name="trash" />
                <span className="sr-only">{t('Remove value {value}', { value: code || i + 1 })}</span>
              </button>
            </div>
          ))}
          <div>
            <Button onClick={() => setValues((list) => [...list, ['', '']])}>
              <Icon name="plus" />
              {t('Add a value label')}
            </Button>
          </div>
        </fieldset>

        <label className="grid gap-1 text-sm font-semibold">
          {t('Missing codes')}
          <input id={`${id}-codes`} value={missing} onChange={(e) => setMissing(e.target.value)} className={field} spellCheck={false} aria-invalid={twoRanges || undefined} aria-describedby={`${id}-missing`} />
          <span id={`${id}-missing`} className="text-xs font-normal text-muted">
            {twoRanges ? (
              <span className="text-danger">{t('A variable can have one range set as missing. Give the other values one by one.')}</span>
            ) : numeric ? (
              t('Values that mean no answer, such as 8, 9. Separate them with commas. One range can be among them: 90 to 99, or 98 and above.')
            ) : (t('Values that mean no answer, such as 8, 9. Separate them with commas or semicolons.')
            )}
          </span>
        </label>
      </form>
    </Dialog>
  );
}
