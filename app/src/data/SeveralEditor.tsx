// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Several variables described at once (#402): their measure, value labels and
// missing codes. Everything starts as "leave as it is", and only what is
// chosen is sent, as one change that one Undo takes back.

import { useId, useState } from 'react';
import type { FormEvent } from 'react';

import { Button } from '../fairfold/Button.tsx';
import { Dialog } from '../fairfold/dialog/Dialog.tsx';
import { useStay } from '../app/stay.ts';
import { useStore } from '../app/store.tsx';
import type { DataFile, Measure, Variable } from '../engine/types.ts';
import { useRefused } from '../ui/Refused.tsx';
import { useMeasureWords } from '../ui/icons.tsx';
import { missingWords, parseMissing } from './missing.ts';
import { ValueLabels, labelsOf, rowsToLabel } from './ValueLabels.tsx';
import { parseCodes } from './VariableEditor.tsx';
import { plural, t } from '../i18n/index.ts';

const field = 'min-h-control w-full rounded-md border border-edge bg-surface px-2.5 text-sm';
const named = (v: Variable) => (v.label ? `${v.name}: ${v.label}` : v.name);

export type LabelsFrom = 'keep' | 'like' | 'typed' | 'none';

export function SeveralEditor({ file, variables, start, onClose }: { file: DataFile; variables: Variable[]; start: LabelsFrom; onClose: () => void }) {
  const measureWords = useMeasureWords();
  const { transform } = useStore();
  useStay(onClose);
  const id = useId();
  const kinds = new Set(variables.map((v) => v.type));
  // Those with something to copy that at least one of the variables could take; one of those ticked comes first.
  const givers = file.variables.filter((v) => Object.keys(v.values).length > 0 && kinds.has(v.type) && variables.some((x) => x.name !== v.name && x.type === v.type));
  const [labels, setLabels] = useState<LabelsFrom>(start === 'like' && givers.length === 0 ? 'keep' : start);
  const [like, setLike] = useState((givers.find((v) => variables.includes(v)) ?? givers[0])?.name ?? '');
  const giver = givers.find((v) => v.name === like);
  const [values, setValues] = useState<[string, string][]>(() => {
    const found = rowsToLabel(variables);
    return found.length ? found : [['', '']];
  });
  const [measure, setMeasure] = useState<Measure | ''>('');
  const [codes, setCodes] = useState<'keep' | 'typed' | 'none'>('keep');
  const [missing, setMissing] = useState('');
  const [saving, setSaving] = useState(false);
  const numeric = !kinds.has('text');
  const typed = kinds.has('number') ? parseMissing(missing) : { missing: parseCodes(missing), ranges: [] };
  const twoRanges = codes === 'typed' && typed.ranges.length > 1;
  const given = labelsOf(values);

  const why =
    labels === 'typed' && Object.keys(given).length === 0
      ? t('Type a value and its label first.')
      : codes === 'typed' && missing.trim() === ''
        ? t('Type the missing codes first.')
        : measure === '' && labels === 'keep' && codes === 'keep'
          ? t('Choose something to change first.')
          : null;
  const { refuse, refused } = useRefused(why);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (saving) return;
    if (why) return refuse();
    if (twoRanges) return document.getElementById(`${id}-codes`)?.focus();
    setSaving(true);
    const ok = await transform({
      op: 'variables',
      vars: variables.map((v) => v.name),
      ...(measure ? { measure } : {}),
      ...(labels === 'like' ? { like } : labels === 'typed' ? { values: given } : labels === 'none' ? { values: {} } : {}),
      ...(codes === 'typed' ? { missing: typed.missing, missing_range: typed.ranges[0] ?? null } : codes === 'none' ? { missing: [], missing_range: null } : {}),
    });
    setSaving(false);
    if (ok) onClose();
  }

  return (
    <Dialog
      open
      onOpenChange={(open) => !open && onClose()}
      title={plural(variables.length, 'Describe {n} variable', 'Describe {n} variables')}
      description={t('What you choose here is set for all of them. The rest stays as it is.')}
      wide
      actions={
        <>
          {refused}
          <Button onClick={onClose}>{t('Cancel')}</Button>
          <Button variant="primary" type="submit" form={`${id}-form`} aria-disabled={saving || why !== null || undefined}>
            {saving ? t('Saving…') : t('Save')}
          </Button>
        </>
      }
    >
      <form id={`${id}-form`} onSubmit={(e) => void submit(e)} className="grid gap-4">
        <p className="line-clamp-2 text-sm text-muted">{variables.map((v) => v.name).join(', ')}</p>
        <div className="grid gap-4 sm:grid-cols-3">
          <label className="grid content-start gap-1 text-sm font-semibold">
            {t('Measure')}
            <select value={measure} onChange={(e) => setMeasure(e.target.value as Measure | '')} className={field}>
              <option value="">{t('Leave as it is')}</option>
              {(['nominal', 'ordinal', 'scale'] as const).map((m) => (
                <option key={m} value={m} disabled={m === 'scale' && kinds.size === 1 && kinds.has('text')}>
                  {measureWords[m]}
                </option>
              ))}
            </select>
          </label>
          <label className="grid content-start gap-1 text-sm font-semibold">
            {t('Value labels')}
            <select value={labels} onChange={(e) => setLabels(e.target.value as LabelsFrom)} className={field}>
              <option value="keep">{t('Leave as they are')}</option>
              <option value="like" disabled={givers.length === 0}>
                {t('Another variable’s')}
              </option>
              <option value="typed">{t('Type them')}</option>
              <option value="none">{t('Take them off')}</option>
            </select>
          </label>
          <label className="grid content-start gap-1 text-sm font-semibold">
            {t('Missing codes')}
            <select value={codes} onChange={(e) => setCodes(e.target.value as typeof codes)} className={field}>
              <option value="keep">{labels === 'like' ? t('The same variable’s') : t('Leave as they are')}</option>
              <option value="typed">{t('Type them')}</option>
              <option value="none">{t('Take them off')}</option>
            </select>
          </label>
        </div>

        {labels === 'like' && giver && (
          <div className="grid gap-1">
            <label className="grid gap-1 text-sm font-semibold">
              {t('Use the labels of')}
              <select value={like} onChange={(e) => setLike(e.target.value)} className={field} aria-describedby={`${id}-like`}>
                {givers.map((v) => (
                  <option key={v.name} value={v.name}>
                    {named(v)}
                  </option>
                ))}
              </select>
            </label>
            <p id={`${id}-like`} className="text-sm text-muted">
              {Object.entries(giver.values).map(([value, label]) => `${value} ${label}`).join(', ')}
              {codes === 'keep' && `. ${missingWords(giver) ? t('Missing codes: {codes}', { codes: missingWords(giver) }) : t('No missing codes')}.`}
            </p>
          </div>
        )}
        {labels === 'typed' && <ValueLabels values={values} onChange={setValues} numeric={numeric} />}
        {codes === 'typed' && (
          <label className="grid gap-1 text-sm font-semibold">
            {t('Missing codes for all of them')}
            <input id={`${id}-codes`} value={missing} onChange={(e) => setMissing(e.target.value)} className={field} spellCheck={false} aria-invalid={twoRanges || undefined} aria-describedby={`${id}-missing`} />
            <span id={`${id}-missing`} className="text-xs font-normal text-muted">
              {twoRanges ? (
                <span className="text-danger">{t('A variable can have one range set as missing. Give the other values one by one.')}</span>
              ) : (
                t('Values that mean no answer, such as 8, 9. Separate them with commas. One range can be among them: 90 to 99, or 98 and above.')
              )}
            </span>
          </label>
        )}
      </form>
    </Dialog>
  );
}
