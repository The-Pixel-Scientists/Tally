// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The rules an analysis dialog follows, read from the engine's description of
// the procedure: which variables fit a slot, which options show, and whether
// the analysis is ready to run.

import type { OptionValue, Procedure, ProcedureOption, Slot, Targets, Variable } from '../engine/types.ts';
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

/** Whether a targets option asks for the combinations of its variables, not each one's own categories. */
export function crossed(option: ProcedureOption, slots: Record<string, string[]>, values: Record<string, OptionValue>): boolean {
  const when = Object.entries(option.crossed_when ?? {});
  return (slots[option.of ?? '']?.length ?? 0) > 1 && when.length > 0 && when.every(([id, allowed]) => allowed.some((a) => a === values[id]));
}

export const targetsOf = (value: OptionValue | undefined): Targets[] => (Array.isArray(value) ? (value.filter((v) => typeof v === 'object') as Targets[]) : []);
export const sameVars = (a: string[], b: string[]) => a.length === b.length && a.every((v) => b.includes(v));

/** The variables whose figures are not all typed yet, in words, or nothing. */
function untyped(option: ProcedureOption, slots: Record<string, string[]>, values: Record<string, OptionValue>): string | null {
  const names = slots[option.of ?? ''] ?? [];
  const given = targetsOf(values[option.id]);
  for (const vars of crossed(option, slots, values) ? [names] : names.map((n) => [n])) {
    const mine = given.find((t) => sameVars(t.vars, vars));
    if (!mine || mine.cells.some((c) => c.share === null)) return t('Give the population figure for every category of {names}.', { names: vars.join(' × ') });
  }
  return null;
}

/** What still stops the analysis running, in words, or nothing when it can run. */
export function missing(p: Procedure, slots: Record<string, string[]>, options: Record<string, OptionValue> = {}): string | null {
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
  for (const option of p.options) {
    const more = option.type === 'targets' ? untyped(option, slots, options) : null;
    if (more) return more;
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
