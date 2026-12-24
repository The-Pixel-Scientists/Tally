// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The rules an analysis dialog follows, read from the engine's description of
// the procedure: which variables fit a slot, which options show, and whether
// the analysis is ready to run.

import type { OptionValue, Procedure, ProcedureOption, Slot, Targets, Variable, VariableGroup } from '../engine/types.ts';
import { plural, t, tr } from '../i18n/index.ts';

/** How many different answers a number variable has, those that stand for no answer set aside. A file saved before the
 * engine counted them has only the count of all its values, which will not do when some stand for no answer. */
function answersOf(v: Variable): number {
  return v.stats.answers ?? (v.missing.length > 0 || v.missing_range ? Infinity : v.stats.distinct);
}

export function fits(slot: Slot, v: Variable): boolean {
  if (!slot.types.includes(v.type)) return false;
  return slot.measures.includes(v.measure) || (!!slot.two && v.measure === 'nominal' && v.type === 'number' && answersOf(v) <= 2);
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

export const targetsOf = (value: OptionValue | undefined): Targets[] => (Array.isArray(value) ? (value.filter((v) => typeof v === 'object' && 'cells' in v) as Targets[]) : []);
export const sameVars = (a: string[], b: string[]) => a.length === b.length && a.every((v) => b.includes(v));

/** A groups option as the dialog holds it, with any variable that has since left the slot. */
export const heldGroups = (value: OptionValue | undefined): VariableGroup[] => (Array.isArray(value) ? (value.filter((v) => typeof v === 'object' && 'items' in v) as VariableGroup[]) : []);

/** A groups option as it stands for these variables: one group holds them all, and none given is one group. */
export function groupsOf(value: OptionValue | undefined, vars: string[]): VariableGroup[] {
  const given = heldGroups(value);
  if (given.length < 2) return [{ name: given[0]?.name ?? '', items: vars }];
  return given.map((g) => ({ name: g.name, items: vars.filter((v) => g.items.includes(v)) }));
}

/** The options as the engine is given them: a groups option holds the slot's variables as they stand. The dialog keeps
 * more than that, so that a variable taken out and put back is still in its group. */
export function toRun(p: Procedure, slots: Record<string, string[]>, options: Record<string, OptionValue>): Record<string, OptionValue> {
  const grouped = p.options.filter((o) => o.type === 'groups' && Array.isArray(options[o.id]));
  if (grouped.length === 0) return options;
  return { ...options, ...Object.fromEntries(grouped.map((o) => [o.id, groupsOf(options[o.id], slots[o.of ?? ''] ?? [])])) };
}

/** A factor's name, or its number while it has none. */
export const factorName = (g: VariableGroup, i: number): string => g.name.trim() || t('Factor {n}', { n: i + 1 });

/** What is left to sort in a groups option, in words, or nothing. */
function unsorted(option: ProcedureOption, slots: Record<string, string[]>, values: Record<string, OptionValue>): string | null {
  const vars = slots[option.of ?? ''] ?? [];
  const groups = groupsOf(values[option.id], vars);
  const names = groups.map(factorName);
  const loose = vars.find((v) => !groups.some((g) => g.items.includes(v)));
  if (loose) return t('Say which factor {item} measures.', { item: loose });
  const small = groups.findIndex((g) => g.items.length < 2);
  if (small >= 0) return t('Give {factor} at least two items.', { factor: names[small]! });
  const twice = names.find((n, i) => names.findIndex((m) => m.toLowerCase() === n.toLowerCase()) < i);
  return twice ? t('Two factors are called {name}. Give each its own name.', { name: twice }) : null;
}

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

/** Whether a number that only the person can decide on is still to be given. */
export const undecided = (option: ProcedureOption, values: Record<string, OptionValue>): boolean => {
  if (option.type !== 'number' || !option.required || !shown(option, values)) return false;
  const value = values[option.id];
  return typeof value !== 'number' || (typeof option.above === 'number' && value <= option.above);
};

/** What still stops the analysis running, in words, or nothing when it can run. */
/** The first box still short of variables, or the first of those of which one must be filled. */
export function emptySlot(p: Procedure, slots: Record<string, string[]>): string | null {
  const has = (id: string) => slots[id]?.length ?? 0;
  return p.slots.find((s) => has(s.id) < s.min)?.id ?? p.one_of?.find((rule) => !rule.slots.some(has))?.slots[0] ?? null;
}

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
    if (undecided(option, options)) return tr(option.required!);
    const more = option.type === 'targets' ? untyped(option, slots, options) : option.type === 'groups' ? unsorted(option, slots, options) : null;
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
