// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The rules an analysis dialog follows, read from the engine's description of
// the procedure: which variables fit a slot, which options show, and whether
// the analysis is ready to run.

import type { OptionValue, Procedure, ProcedureOption, Slot, Variable } from '../engine/types.ts';
import { plural, t, tr } from '../i18n/index.ts';

export function fits(slot: Slot, v: Variable): boolean {
  return slot.measures.includes(v.measure) && slot.types.includes(v.type);
}

export function defaults(p: Procedure): Record<string, OptionValue> {
  return Object.fromEntries(p.options.map((o) => [o.id, structuredClone(o.default)]));
}

export function shown(option: ProcedureOption, values: Record<string, OptionValue>): boolean {
  if (!option.show_if) return true;
  return Object.entries(option.show_if).every(([id, allowed]) => allowed.some((a) => a === values[id]));
}

/** What still stops the analysis running, in words, or nothing when it can run. */
export function missing(p: Procedure, slots: Record<string, string[]>): string | null {
  for (const slot of p.slots) {
    const n = slots[slot.id]?.length ?? 0;
    if (n < slot.min) {
      const more = slot.min - n;
      const to = { slot: tr(slot.label) };
      if (slot.min === 1) return t('Add a variable to {slot}.', to);
      return plural(more, 'Add {n} more variable to {slot}.', 'Add {n} more variables to {slot}.', to);
    }
  }
  for (const rule of p.one_of ?? []) {
    if (rule.slots.every((id) => (slots[id]?.length ?? 0) === 0)) return tr(rule.message);
  }
  return null;
}

export function slotLimit(slot: Slot): string {
  if (slot.max === 1) return slot.min === 0 ? t('Optional, one variable') : t('One variable');
  if (slot.max === null) return slot.min === 0 ? t('Optional') : slot.min > 1 ? t('At least {n}', { n: slot.min }) : t('One or more');
  return slot.min === 0 ? t('Optional, up to {n}', { n: slot.max }) : t('{low} to {high}', { low: slot.min, high: slot.max });
}

/** The analyses the recorded answers can replay. */
export const RECORDED = new Set(['frequencies', 'ttest_independent', 'crosstabs', 'explore', 'correlations', 'kaplan_meier', 'power']);
