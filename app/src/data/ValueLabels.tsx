// SPDX-License-Identifier: AGPL-3.0-or-later
//
// What each code means, one row a code: for one variable, or several at once.

import { useRef, useState } from 'react';
import type { KeyboardEvent } from 'react';
import { flushSync } from 'react-dom';

import { Button } from '../fairfold/Button.tsx';
import { Icon, shortcut } from '../ui/icons.tsx';
import type { Variable } from '../engine/types.ts';
import { t } from '../i18n/index.ts';

const field = 'min-h-control rounded-md border border-edge bg-surface px-2.5 text-sm';

/** The rows as the engine takes them, less those half filled in. */
export function labelsOf(values: [string, string][]): Record<string, string> {
  return Object.fromEntries(values.filter(([k, l]) => k.trim() && l.trim()).map(([k, l]) => [k.trim(), l.trim()]));
}

const MOST_FOUND = 15;

/** The rows to start from: the labels the variables share, and a row for each code found in the data that has none, so only the words are left to type (#414). */
export function rowsToLabel(variables: Variable[]): [string, string][] {
  const codes = new Set<string>();
  for (const v of variables) for (const code of [...Object.keys(v.values), ...(v.stats.few ?? []).map(String)]) codes.add(code);
  if (codes.size === 0 || codes.size > MOST_FOUND) return [];
  const label = (code: string) => {
    const said = new Set(variables.map((v) => v.values[code]).filter(Boolean));
    return said.size === 1 ? [...said][0]! : ''; // labelled two ways: which one is theirs to say
  };
  return [...codes].sort((a, b) => Number(a) - Number(b) || 0).map((code) => [code, label(code)]);
}

export function ValueLabels({ values, onChange, numeric, start = false }: { values: [string, string][]; onChange: (values: [string, string][]) => void; numeric: boolean; /** Whether the keyboard starts here, at the first code with no words. */ start?: boolean }) {
  const rows = useRef<HTMLFieldSetElement>(null);
  const box = (i: number, at: 0 | 1) => rows.current?.querySelectorAll<HTMLInputElement>('input')[i * 2 + at];
  const [first] = useState(() => (start ? values.findIndex(([, words]) => !words.trim()) : -1));
  /** A new row, with the keyboard in it. */
  const add = () => {
    flushSync(() => onChange([...values, ['', '']]));
    box(values.length, 0)?.focus();
  };
  /** Enter goes on as it does down a list: to the label, then to the next row, one more being made after the last (#414). With Ctrl it saves. */
  const enter = (event: KeyboardEvent<HTMLInputElement>, i: number, at: 0 | 1) => {
    if (event.key !== 'Enter' || event.nativeEvent.isComposing) return;
    event.preventDefault();
    if (event.ctrlKey || event.metaKey) event.currentTarget.form?.requestSubmit();
    else if (at === 0) box(i, 1)?.focus();
    else if (i + 1 < values.length) box(i + 1, 0)?.focus();
    else if (values[i]!.some((words) => words.trim())) add();
  };
  const set = (i: number, at: 0 | 1, text: string) => onChange(values.map((row, j) => (j === i ? (at === 0 ? [text, row[1]] : [row[0], text]) : row)));
  return (
    <fieldset ref={rows} className="grid gap-2">
      <legend className="mb-1 text-sm font-semibold">{t('Value labels')}</legend>
      {values.length === 0 && <p className="text-sm text-muted">{t('None yet. Value labels say what each code means, such as 1 for Men.')}</p>}
      {values.map(([code, words], i) => (
        <div key={i} className="flex items-center gap-2">
          <input aria-label={t('Value {n}', { n: i + 1 })} value={code} onChange={(e) => set(i, 0, e.target.value)} onKeyDown={(e) => enter(e, i, 0)} className={`${field} w-24 shrink-0`} inputMode={numeric ? 'decimal' : undefined} />
          <input {...(i === first ? { 'data-autofocus': true } : {})} aria-label={t('Label for value {n}', { n: i + 1 })} value={words} onChange={(e) => set(i, 1, e.target.value)} onKeyDown={(e) => enter(e, i, 1)} className={`${field} w-full`} />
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
        <Button onClick={add}>
          <Icon name="plus" />
          {t('Add a value label')}
        </Button>
        {values.length > 0 && <p className="mt-1 text-xs text-muted">{t('Enter goes to the next one, {key} saves.', { key: shortcut('Enter') })}</p>}
      </div>
    </fieldset>
  );
}
