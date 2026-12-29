// SPDX-License-Identifier: AGPL-3.0-or-later
//
// One variable's description, to change: its name, label, measure level,
// value labels and missing codes. Saving sends one change to the engine, so
// one Undo takes it all back.

import { useId, useState } from 'react';
import type { FormEvent } from 'react';

import { Button } from '../fairfold/Button.tsx';
import { Dialog } from '../fairfold/dialog/Dialog.tsx';
import { useStay } from '../app/stay.ts';
import { useStore } from '../app/store.tsx';
import type { Measure, Variable } from '../engine/types.ts';
import { useMeasureWords } from '../ui/icons.tsx';
import { missingWords, parseMissing } from './missing.ts';
import { ValueLabels, labelsOf, rowsToLabel } from './ValueLabels.tsx';
import { t } from '../i18n/index.ts';

const field = 'min-h-control w-full rounded-md border border-edge bg-surface px-2.5 text-sm';

/** "refused; don't know" back to the codes they name, for a text variable (parseMissing reads a number's). */
export function parseCodes(text: string): string[] {
  return text.split(/[,;]/).map((p) => p.trim()).filter(Boolean);
}

export function VariableEditor({ variable, naming = false, onClose }: { variable: Variable; /** Opened to say what its numbers stand for: a row for each, with the keyboard in the first with no words. */ naming?: boolean; onClose: () => void }) {
  const measureWords = useMeasureWords();
  const { transform } = useStore();
  useStay(onClose);
  const id = useId();
  const [name, setName] = useState(variable.name);
  const [label, setLabel] = useState(variable.label);
  const [measure, setMeasure] = useState<Measure>(naming && variable.measure === 'scale' ? 'nominal' : variable.measure);
  const [type, setType] = useState(variable.type);
  const [values, setValues] = useState<[string, string][]>(() => (!naming && (Object.keys(variable.values).length || variable.measure === 'scale') ? Object.entries(variable.values) : rowsToLabel([variable])));
  const asKept = missingWords(variable);
  const [missing, setMissing] = useState(asKept);
  const numeric = variable.type === 'number';
  const coded = variable.type !== 'date'; // a date takes no value labels or missing codes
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
      ...(coded ? { values: labelsOf(values) } : {}),
      // Sent only when it was typed in: a long list, or a code with a comma in it, would not come back the same.
      ...(missing !== asKept ? { missing: typed.missing, ...(typed.ranges[0] || variable.missing_range ? { missing_range: typed.ranges[0] ?? null } : {}) } : {}),
    });
    setSaving(false);
    if (ok) onClose();
  }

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
              {t('Starts with a letter. Letters, numbers and underscores.')}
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

        {coded && <ValueLabels values={values} onChange={setValues} numeric={numeric} start={naming} />}

        {coded && <label className="grid gap-1 text-sm font-semibold">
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
        </label>}
      </form>
    </Dialog>
  );
}
