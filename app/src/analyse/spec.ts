// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The rules an analysis dialog follows, read from the engine's description of
// the procedure: which variables fit a slot, which options show, and whether
// the analysis is ready to run.

import type { OptionValue, Procedure, ProcedureOption, Slot, Targets, Variable, VariableGroup, VariablePaths } from '../engine/types.ts';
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

/** Something in a path model: a variable, or a factor. While a factor's name is being typed it may be anything, even
 * another's, so the dialog holds its paths by its place and not its name. */
export interface Thing {
  key: string;
  name: string;
}
const FACTOR = '\u0001'; // no variable's name begins so

/** What a paths option has to choose from: the factors, then the variables used as they are. */
export function thingsOf(p: Procedure, option: ProcedureOption, slots: Record<string, string[]>, values: Record<string, OptionValue>): Thing[] {
  const groups = p.options.find((o) => o.id === option.with);
  const items = slots[groups?.of ?? ''] ?? [];
  const factors = groups && items.length > 0 ? groupsOf(values[groups.id], items) : [];
  return [...factors.map((g, i) => ({ key: `${FACTOR}${i}`, name: factorName(g, i) })), ...(slots[option.of ?? ''] ?? []).map((n) => ({ key: n, name: n }))];
}

/** A paths option as the dialog holds it, one entry for each thing led to. A result run again gives the factors by name. */
export function heldPaths(value: OptionValue | undefined, things: Thing[]): VariablePaths[] {
  const key = (n: string) => things.find((x) => x.key === n)?.key ?? things.find((x) => x.name === n)?.key ?? n;
  const given = Array.isArray(value) ? (value.filter((v) => typeof v === 'object' && 'to' in v) as VariablePaths[]) : [];
  return given.map((x) => ({ to: key(x.to), from: x.from.map(key) }));
}

/** The paths as they stand for these things, by name: what has left the model is passed over. */
export function pathsOf(value: OptionValue | undefined, things: Thing[]): VariablePaths[] {
  return heldPaths(value, things).flatMap((x) => {
    const to = things.find((n) => n.key === x.to);
    const from = things.filter((n) => n.key !== x.to && x.from.includes(n.key)).map((n) => n.name);
    return to && from.length > 0 ? [{ to: to.name, from }] : [];
  });
}

/** The paths once a factor is taken out: its own go with it, and those after it move up a place. */
export function withoutFactor(paths: VariablePaths[], at: number): VariablePaths[] {
  const now = (n: string) => (n.startsWith(FACTOR) && Number(n.slice(1)) > at ? `${FACTOR}${Number(n.slice(1)) - 1}` : n);
  const gone = `${FACTOR}${at}`;
  return paths.filter((x) => x.to !== gone).map((x) => ({ to: now(x.to), from: x.from.filter((n) => n !== gone).map(now) }));
}

/** Some things that lead to one another in a circle, in order, or nothing. */
export function circleIn(paths: VariablePaths[]): string[] | null {
  const by = new Map(paths.map((x) => [x.to, x.from]));
  const done = new Set<string>();
  const back = (n: string, way: string[]): string[] | null => {
    if (way.includes(n)) return [...way.slice(way.indexOf(n)), n].toReversed();
    if (done.has(n)) return null;
    for (const from of by.get(n) ?? []) {
      const round = back(from, [...way, n]);
      if (round) return round;
    }
    done.add(n);
    return null;
  };
  for (const { to } of paths) {
    const round = back(to, []);
    if (round) return round;
  }
  return null;
}

/** What is left to say in a paths option, in words, or nothing. */
function unsaid(p: Procedure, option: ProcedureOption, slots: Record<string, string[]>, values: Record<string, OptionValue>): string | null {
  const things = thingsOf(p, option, slots, values);
  if (things.length < 2) return t('Add at least two variables or factors to the model.');
  const paths = pathsOf(values[option.id], things);
  const empty = heldPaths(values[option.id], things).map((x) => things.find((n) => n.key === x.to)?.name).find((n) => n !== undefined && !paths.some((y) => y.to === n));
  if (empty !== undefined) return t('Say what leads to {name}.', { name: empty });
  if (paths.length === 0) return t('Say what leads to what.');
  const round = circleIn(paths);
  return round ? t('{names}: that goes round in a circle. Take one of those paths out.', { names: round.join(' → ') }) : null;
}

/** The options as the engine is given them: a groups option holds the slot's variables as they stand. The dialog keeps
 * more than that, so that a variable taken out and put back is still in its group. */
export function toRun(p: Procedure, slots: Record<string, string[]>, options: Record<string, OptionValue>): Record<string, OptionValue> {
  const sorted = p.options.filter((o) => (o.type === 'groups' || o.type === 'paths') && Array.isArray(options[o.id]));
  if (sorted.length === 0) return options;
  return { ...options, ...Object.fromEntries(sorted.map((o) => [o.id, o.type === 'paths' ? pathsOf(options[o.id], thingsOf(p, o, slots, options)) : groupsOf(options[o.id], slots[o.of ?? ''] ?? [])])) };
}

/** A factor's name, or its number while it has none. */
export const factorName = (g: VariableGroup, i: number): string => g.name.trim() || t('Factor {n}', { n: i + 1 });

/** What is left to sort in a groups option, in words, or nothing. */
function unsorted(option: ProcedureOption, slots: Record<string, string[]>, values: Record<string, OptionValue>): string | null {
  const vars = slots[option.of ?? ''] ?? [];
  if (vars.length === 0) return null; // none are asked for, or the slot itself says so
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

/** What a slot picks from: the whole file, or what others hold, as two predictors that work together are two of the predictors. */
export function offeredTo(slot: Slot, slots: Record<string, string[]>, variables: Variable[]): Variable[] {
  if (!slot.among) return variables;
  const held = new Set(slot.among.flatMap((id) => slots[id] ?? []));
  return variables.filter((v) => held.has(v.name));
}

/** Whether a slot is worth showing: one that picks from others waits until they hold two. */
export const slotShown = (slot: Slot, slots: Record<string, string[]>): boolean => !slot.among || new Set(slot.among.flatMap((id) => slots[id] ?? [])).size > 1 || (slots[slot.id]?.length ?? 0) > 0;

/** The variables chosen, less any that a slot picked from another which has let go of them. */
export function stillThere(p: Procedure, slots: Record<string, string[]>): Record<string, string[]> {
  const next = { ...slots };
  for (const { id, among } of p.slots) {
    if (!among || !next[id]?.length) continue;
    const held = new Set(among.flatMap((from) => slots[from] ?? []));
    next[id] = next[id].filter((name) => held.has(name));
  }
  return next;
}

/** The first box still short of variables, or the first of those of which one must be filled. */
export function emptySlot(p: Procedure, slots: Record<string, string[]>): string | null {
  const has = (id: string) => slots[id]?.length ?? 0;
  return p.slots.find((s) => has(s.id) < s.min)?.id ?? p.one_of?.find((rule) => !rule.slots.some(has))?.slots[0] ?? null;
}

/** What still stops the analysis running, in words, or nothing when it can run. */
export function missing(p: Procedure, slots: Record<string, string[]>, options: Record<string, OptionValue> = {}): string | null {
  for (const slot of p.slots) {
    const n = slots[slot.id]?.length ?? 0;
    if (slot.among && n === 1) return t('Add another variable to {slot}, or take the one there out.', { slot: tr(slot.label) });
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
    const more = option.type === 'targets' ? untyped(option, slots, options) : option.type === 'groups' ? unsorted(option, slots, options) : option.type === 'paths' ? unsaid(p, option, slots, options) : null;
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
