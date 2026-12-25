// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Changing a chart in the Report (#87): its headline, title and axis names,
// the order of its categories, which bars stand out, short notes on it, and
// the size it is made for. The chart the engine described is kept as it was;
// these are saved beside it, so a new run can be checked against them (#88).

import { SIZES, canHighlight, canNote, canOrder, categoriesOf } from '@tally/charts';
import type { Chart, ChartEdits, ChartSize } from '@tally/charts';
import { useId, useState } from 'react';
import type { FormEvent } from 'react';

import { useStay } from '../app/stay.ts';
import { Button } from '../fairfold/Button.tsx';
import { Dialog } from '../fairfold/dialog/Dialog.tsx';
import { Icon } from '../ui/icons.tsx';
import { msg, t, tr } from '../i18n/index.ts';

const input = 'min-h-control w-full rounded-md border border-edge bg-surface px-2.5 text-sm font-normal';
const small = 'inline-flex min-h-target min-w-target items-center justify-center rounded-md text-muted hover:bg-sunken hover:text-ink aria-disabled:opacity-40 aria-disabled:hover:bg-transparent';
const MOST_NOTES = 5;
const SIZE_NAMES: Record<ChartSize, string> = { report: msg('Report'), slide: msg('Slide, 16:9'), social: msg('Social post, square') };

/** The edits a form describes, keeping only what differs from the chart as the engine drew it. */
export function editsFrom(chart: Chart, form: Form): ChartEdits | null {
  const out: ChartEdits = {};
  const own = chart as Chart & { x_label?: string; y_label?: string };
  if (form.headline.trim() !== (chart.headline ?? '')) out.headline = form.headline.trim();
  if (form.title.trim() && form.title.trim() !== chart.title) out.title = form.title.trim();
  if ('x_label' in chart && form.x_label.trim() && form.x_label.trim() !== own.x_label) out.x_label = form.x_label.trim();
  if ('y_label' in chart && form.y_label.trim() && form.y_label.trim() !== own.y_label) out.y_label = form.y_label.trim();
  if (form.order.join('\u0000') !== categoriesOf(chart).join('\u0000')) out.order = form.order;
  if (form.highlight.length) out.highlight = form.highlight;
  const notes = form.notes.filter((n) => n.text.trim()).map((n) => ({ at: n.at, text: n.text.trim() }));
  if (notes.length) out.notes = notes;
  if (form.size !== 'report') out.size = form.size;
  return Object.keys(out).length ? out : null;
}

interface Form {
  headline: string;
  title: string;
  x_label: string;
  y_label: string;
  order: string[];
  highlight: string[];
  notes: { at: string; text: string }[];
  size: ChartSize;
}

function startFrom(chart: Chart, edits: ChartEdits | undefined): Form {
  const own = chart as Chart & { x_label?: string; y_label?: string };
  const names = categoriesOf(chart);
  const wanted = (edits?.order ?? []).filter((n) => names.includes(n));
  return {
    headline: edits?.headline ?? chart.headline ?? '',
    title: edits?.title ?? chart.title,
    x_label: edits?.x_label ?? own.x_label ?? '',
    y_label: edits?.y_label ?? own.y_label ?? '',
    order: [...wanted, ...names.filter((n) => !wanted.includes(n))],
    highlight: (edits?.highlight ?? []).filter((n) => names.includes(n)),
    notes: (edits?.notes ?? []).filter((n) => names.includes(n.at)),
    size: edits?.size ?? 'report',
  };
}

export function ChartEditor({ chart, edits, onSave, onClose }: { chart: Chart; edits: ChartEdits | undefined; onSave: (edits: ChartEdits | null) => Promise<boolean>; onClose: () => void }) {
  useStay(onClose);
  const id = useId();
  const [form, setForm] = useState<Form>(() => startFrom(chart, edits));
  const [saving, setSaving] = useState(false);
  const set = <K extends keyof Form>(key: K, value: Form[K]) => setForm((f) => ({ ...f, [key]: value }));
  const names = categoriesOf(chart);
  const own = chart as Chart & { x_label?: string; y_label?: string };

  async function save(next: ChartEdits | null) {
    if (saving) return;
    setSaving(true);
    const ok = await onSave(next);
    setSaving(false);
    if (ok) onClose();
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    void save(editsFrom(chart, form));
  }

  function move(at: number, by: -1 | 1) {
    const order = [...form.order];
    const to = at + by;
    if (to < 0 || to >= order.length) return;
    [order[at], order[to]] = [order[to]!, order[at]!];
    set('order', order);
  }

  return (
    <Dialog
      open
      onOpenChange={(open) => !open && onClose()}
      title={t('Edit chart')}
      description={t('Changes show here and in every export. The figures stay as the analysis found them.')}
      wide
      actions={
        <>
          {edits && (
            <Button variant="quiet" onClick={() => void save(null)} className="mr-auto">
              {t('Undo all changes')}
            </Button>
          )}
          <Button onClick={onClose}>{t('Cancel')}</Button>
          <Button variant="primary" type="submit" form={`${id}-form`} aria-disabled={saving || undefined}>
            {saving ? t('Saving…') : t('Save changes')}
          </Button>
        </>
      }
    >
      <form id={`${id}-form`} onSubmit={submit} className="grid gap-5" noValidate>
        <label className="grid gap-1 text-sm font-semibold">
          {t('Headline')}
          <input data-autofocus value={form.headline} onChange={(e) => set('headline', e.target.value)} maxLength={200} aria-describedby={`${id}-headline`} className={input} />
          <span id={`${id}-headline`} className="text-xs font-normal text-muted">
            {t('What the chart shows, in a sentence. Leave it empty for none.')}
          </span>
        </label>
        <label className="grid gap-1 text-sm font-semibold">
          {t('Title')}
          <input value={form.title} onChange={(e) => set('title', e.target.value)} maxLength={200} placeholder={chart.title} className={input} />
        </label>
        {('x_label' in chart || 'y_label' in chart) && (
          <div className="grid gap-4 sm:grid-cols-2">
            {'x_label' in chart && (
              <label className="grid gap-1 text-sm font-semibold">
                {t('Name along the bottom')}
                <input value={form.x_label} onChange={(e) => set('x_label', e.target.value)} maxLength={100} placeholder={own.x_label} className={input} />
              </label>
            )}
            {'y_label' in chart && (
              <label className="grid gap-1 text-sm font-semibold">
                {t('Name up the side')}
                <input value={form.y_label} onChange={(e) => set('y_label', e.target.value)} maxLength={100} placeholder={own.y_label} className={input} />
              </label>
            )}
          </div>
        )}

        {canOrder(chart) && names.length > 1 && (
          <fieldset className="grid gap-1">
            <legend className="mb-1 text-sm font-semibold">{t('Order')}</legend>
            {/* The ends stay buttons that do nothing: a button that turns off under the keyboard drops its place. */}
            <ol className="grid gap-0.5 rounded-md border border-divider p-1">
              {form.order.map((name, i) => (
                <li key={name} className="flex items-center gap-1 rounded-sm px-2 text-sm">
                  <span className="min-w-0 flex-1 truncate" title={name}>
                    {name}
                  </span>
                  <button type="button" className={small} aria-disabled={i === 0 || undefined} onClick={() => move(i, -1)}>
                    <Icon name="chevron" className="-rotate-90" />
                    <span className="sr-only">{t('Move {name} up', { name })}</span>
                  </button>
                  <button type="button" className={small} aria-disabled={i === form.order.length - 1 || undefined} onClick={() => move(i, 1)}>
                    <Icon name="chevron" className="rotate-90" />
                    <span className="sr-only">{t('Move {name} down', { name })}</span>
                  </button>
                </li>
              ))}
            </ol>
            <button type="button" onClick={() => set('order', names)} className="justify-self-start rounded-md px-1 text-sm text-muted underline-offset-2 hover:text-ink hover:underline">
              {t("Back to the analysis's order")}
            </button>
          </fieldset>
        )}

        {canHighlight(chart) && names.length > 1 && (
          <fieldset className="grid gap-1.5">
            <legend className="mb-1 text-sm font-semibold">{t('Stand out')}</legend>
            <p className="text-xs text-muted">{t('Bars ticked keep their colour; the rest turn grey. Tick none to colour them all.')}</p>
            <div className="flex flex-wrap gap-x-5 gap-y-1.5">
              {names.map((name) => (
                <label key={name} className="flex cursor-pointer items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={form.highlight.includes(name)}
                    onChange={(e) => set('highlight', e.target.checked ? [...form.highlight, name] : form.highlight.filter((h) => h !== name))}
                    className="size-4 accent-(--color-accent)"
                  />
                  {name}
                </label>
              ))}
            </div>
          </fieldset>
        )}

        {canNote(chart) && names.length > 0 && (
          <fieldset className="grid gap-2">
            <legend className="mb-1 text-sm font-semibold">{t('Notes on the chart')}</legend>
            {form.notes.map((note, i) => (
              <div key={i} className="flex flex-wrap items-end gap-2">
                <label className="grid gap-1 text-xs text-muted">
                  {t('At')}
                  <select value={note.at} onChange={(e) => set('notes', form.notes.map((n, k) => (k === i ? { ...n, at: e.target.value } : n)))} className={`${input} w-40`}>
                    {names.map((name) => (
                      <option key={name} value={name}>
                        {name}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="grid min-w-48 flex-1 gap-1 text-xs text-muted">
                  {t('Note')}
                  <input value={note.text} maxLength={120} onChange={(e) => set('notes', form.notes.map((n, k) => (k === i ? { ...n, text: e.target.value } : n)))} className={input} />
                </label>
                <button type="button" className={small} onClick={() => set('notes', form.notes.filter((_, k) => k !== i))}>
                  <Icon name="trash" />
                  <span className="sr-only">{t('Remove note {n}', { n: i + 1 })}</span>
                </button>
              </div>
            ))}
            {form.notes.length < MOST_NOTES && (
              <Button onClick={() => set('notes', [...form.notes, { at: names[0]!, text: '' }])} className="justify-self-start">
                {t('Add a note')}
              </Button>
            )}
          </fieldset>
        )}

        <fieldset className="grid gap-2">
          <legend className="mb-1 text-sm font-semibold">{t('Made for')}</legend>
          {(Object.keys(SIZES) as ChartSize[]).map((size) => (
            <label key={size} className="flex cursor-pointer items-start gap-2.5 text-sm">
              <input type="radio" name={`${id}-size`} checked={form.size === size} onChange={() => set('size', size)} className="mt-0.5 size-4 accent-(--color-accent)" />
              <span>
                {tr(SIZE_NAMES[size])}
                <span className="block text-xs text-muted">
                  {SIZES[size].frame ? t('Saved pictures are {width} by {height} pixels.', { width: String(SIZES[size].frame!.width), height: String(SIZES[size].frame!.height) }) : t('The width of a page; pictures at twice screen size.')}
                </span>
              </span>
            </label>
          ))}
        </fieldset>
      </form>
    </Dialog>
  );
}
