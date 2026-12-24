// SPDX-License-Identifier: AGPL-3.0-or-later
//
// What each code means, one row a code: for one variable, or several at once.

import { Button } from '../fairfold/Button.tsx';
import { Icon } from '../ui/icons.tsx';
import { t } from '../i18n/index.ts';

const field = 'min-h-control rounded-md border border-edge bg-surface px-2.5 text-sm';

/** The rows as the engine takes them, less those half filled in. */
export function labelsOf(values: [string, string][]): Record<string, string> {
  return Object.fromEntries(values.filter(([k, l]) => k.trim() && l.trim()).map(([k, l]) => [k.trim(), l.trim()]));
}

export function ValueLabels({ values, onChange, numeric }: { values: [string, string][]; onChange: (values: [string, string][]) => void; numeric: boolean }) {
  const set = (i: number, at: 0 | 1, text: string) => onChange(values.map((row, j) => (j === i ? (at === 0 ? [text, row[1]] : [row[0], text]) : row)));
  return (
    <fieldset className="grid gap-2">
      <legend className="mb-1 text-sm font-semibold">{t('Value labels')}</legend>
      {values.length === 0 && <p className="text-sm text-muted">{t('None yet. Value labels say what each code means, such as 1 for Men.')}</p>}
      {values.map(([code, words], i) => (
        <div key={i} className="flex items-center gap-2">
          <input aria-label={t('Value {n}', { n: i + 1 })} value={code} onChange={(e) => set(i, 0, e.target.value)} className={`${field} w-24 shrink-0`} inputMode={numeric ? 'decimal' : undefined} />
          <input aria-label={t('Label for value {n}', { n: i + 1 })} value={words} onChange={(e) => set(i, 1, e.target.value)} className={`${field} w-full`} />
          <button
            type="button"
            onClick={() => onChange(values.filter((_, j) => j !== i))}
            className="inline-flex min-h-control min-w-control shrink-0 items-center justify-center rounded-md text-muted hover:bg-danger-soft hover:text-danger"
          >
            <Icon name="trash" />
            <span className="sr-only">{t('Remove value {value}', { value: code || i + 1 })}</span>
          </button>
        </div>
      ))}
      <div>
        <Button onClick={() => onChange([...values, ['', '']])}>
          <Icon name="plus" />
          {t('Add a value label')}
        </Button>
      </div>
    </fieldset>
  );
}
