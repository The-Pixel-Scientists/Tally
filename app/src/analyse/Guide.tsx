// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Basic mode: a walk from a question to the test that answers it. The person
// says what they want to find out and which variables are involved, looks
// over those variables (how each is measured decides the test, so a wrong
// measure is worth catching here), and the engine's chooser recommends the
// test, with its reason in words. Expert mode is the full catalogue. The
// mode is a preference; from here, a recommendation's full settings open
// filled in, and Back returns to the guide where it was.

import { useEffect, useId, useMemo, useRef, useState } from 'react';
import { flushSync } from 'react-dom';

import { Button } from '../fairfold/Button.tsx';
import { cx } from '../fairfold/cx.ts';
import { Notice } from '../fairfold/layout/Notice.tsx';
import { fileVersion } from '../app/fileVersion.ts';
import { useStore } from '../app/store.tsx';
import type { Guide as GuideState } from '../app/store.tsx';
import { ChangeDialog } from '../data/ChangeDialog.tsx';
import { CHANGES } from '../data/changes.ts';
import type { Caution, Check, Finding, Goal, InUse, Measure, OptionValue, Slot, Suggestion, Variable } from '../engine/types.ts';
import { Icon, MeasureIcon, useMeasureWords, modKey } from '../ui/icons.tsx';
import { WorkspaceHeader } from '../ui/WorkspaceHeader.tsx';
import { TO_NAME, useRemedy } from '../data/CheckView.tsx';
import { counted } from '../data/missing.ts';
import { VariableEditor } from '../data/VariableEditor.tsx';
import { OptionField } from './OptionField.tsx';
import { defaults, missing, RECORDED, undecided } from './spec.ts';
import { stayOf } from './stayOf.ts';
import { twiceOf } from './twiceOf.ts';
import { waveOf } from './waveOf.ts';
import { worthFollowing } from './worthCounting.ts';
import { saysTheSame, SlotPicker } from './SlotPicker.tsx';
import { ENGINE_LANGUAGE, fromEngine, locale, msg, t, tr } from '../i18n/index.ts';

const STEPS: { id: GuideState['step']; label: string }[] = [
  { id: 'goal', label: msg('Question') },
  { id: 'variables', label: msg('Variables') },
  { id: 'look', label: msg('A look at them') },
  { id: 'choose', label: msg('The test') },
];

const MEASURE_HELP: Record<Measure, string> = {
  nominal: msg('Categories with no order, such as region or yes and no.'),
  ordinal: msg('Categories in order, such as “agree” to “disagree”.'),
  scale: msg('Numbers you can average, such as age or income.'),
};

/** Any variable may go in a role; the chooser decides what fits. */
function roleSlot(role: Goal['roles'][number]): Slot {
  return { id: role.id, label: role.label, measures: ['nominal', 'ordinal', 'scale'], types: ['number', 'text', 'date'], min: role.min, max: role.max, hint: role.hint };
}

export function Guide() {
  const { catalogue, guide, setGuide } = useStore();
  const heading = useRef<HTMLHeadingElement>(null);
  const scroller = useRef<HTMLDivElement>(null);
  const goal = catalogue?.goals.find((g) => g.id === guide.goal) ?? null;

  // Each step is a heading that takes focus, so a screen reader hears where it is, and it begins at its top, however far down the one before was read.
  useEffect(() => {
    heading.current?.focus({ preventScroll: true });
    if (scroller.current) scroller.current.scrollTop = 0;
  }, [guide.step]);

  if (!catalogue) return null;
  const go = (step: GuideState['step']) => setGuide({ ...guide, step });
  const at = STEPS.findIndex((s) => s.id === guide.step);
  const title = {
    goal: t('What do you want to find out?'),
    variables: (goal && tr(goal.label)) ?? t('Which variables?'),
    look: t('Check these variables first'),
    choose: t('The test that fits'),
  }[guide.step];

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div ref={scroller} className="min-h-0 flex-1 overflow-y-auto">
        <WorkspaceHeader
          eyebrow={t('Analyse')}
          title={title}
          headingRef={heading}
          meta={<span>{t('Tally walks you to the right test. To choose among all {n} analyses yourself, switch to Expert in Preferences.', { n: catalogue.procedures.length })}</span>}
        >
          <ol aria-label={t('Steps')} className="flex flex-wrap gap-x-1 gap-y-2 pb-3">
            {STEPS.map((s, i) => {
              const done = i < at;
              const reachable = i <= at;
              return (
                <li key={s.id} className="flex items-center gap-1">
                  <button
                    type="button"
                    disabled={!reachable}
                    aria-current={i === at ? 'step' : undefined}
                    onClick={() => go(s.id)}
                    className={cx(
                      'inline-flex items-center gap-2 rounded-full px-3 py-1 text-sm',
                      i === at ? 'bg-accent text-on-accent' : done ? 'text-ink hover:bg-sunken' : 'text-muted',
                    )}
                  >
                    <span className={cx('inline-flex size-5 items-center justify-center rounded-full text-xs font-semibold', i === at ? 'bg-on-accent/20' : 'bg-sunken')}>
                      {done ? <Icon name="check" className="size-3" /> : i + 1}
                    </span>
                    {tr(s.label)}
                    {done && <span className="sr-only">{t('(done)')}</span>}
                  </button>
                  {i < STEPS.length - 1 && <span aria-hidden="true" className="h-px w-5 bg-divider" />}
                </li>
              );
            })}
          </ol>
        </WorkspaceHeader>
        <div className="px-7 pt-6 pb-8">
          {guide.step === 'goal' && <Goals />}
          {guide.step === 'variables' && goal && <Roles goal={goal} />}
          {guide.step === 'look' && goal && <Look goal={goal} />}
          {guide.step === 'choose' && goal && <Choose goal={goal} />}
        </div>
      </div>
      <Footer goal={goal} />
    </div>
  );
}

/** The questions most people come with, under three headings; the rest are behind a button (#416). */
const ASKED: { label: string; goals: string[] }[] = [
  { label: msg('Describe'), goals: ['describe', 'population', 'missing'] },
  { label: msg('Compare'), goals: ['groups', 'repeated', 'value'] },
  { label: msg('Explain'), goals: ['relate', 'predict', 'structure'] },
];

function Goals() {
  const { catalogue, guide } = useStore();
  const id = useId();
  const rest = (catalogue?.goals ?? []).filter((g) => !ASKED.some((part) => part.goals.includes(g.id)));
  const [more, setMore] = useState(() => rest.some((g) => g.id === guide.goal));
  // They open below the button, which on most screens is below the foot of the window.
  const others = useRef<HTMLDivElement>(null);
  const press = () => {
    flushSync(() => setMore(!more));
    others.current?.scrollIntoView({ block: 'nearest' });
  };
  if (!catalogue) return null;
  return (
    <div className="flex max-w-5xl flex-col gap-6">
      <WaveCard />
      <TwiceCard />
      <StayCard />
      {ASKED.map((part, i) => (
        <section key={part.label} aria-labelledby={`${id}-${i}`} className="flex flex-col gap-2">
          <h2 id={`${id}-${i}`} className="text-sm font-semibold text-muted">
            {tr(part.label)}
          </h2>
          <GoalCards goals={part.goals.flatMap((g) => catalogue.goals.find((x) => x.id === g) ?? [])} />
        </section>
      ))}
      {rest.length > 0 && (
        <section aria-label={t('More questions')} className="flex flex-col gap-3">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <Button aria-expanded={more} onClick={() => press()}>
              {t('More questions')}
              <Icon name="chevron" className={more ? '-rotate-90' : 'rotate-90'} />
            </Button>
            {!more && <p className="text-sm text-muted">{rest.map((g) => tr(g.label)).join(' · ')}</p>}
          </div>
          {more && (
            <div ref={others} className="scroll-mb-8">
              <GoalCards goals={rest} />
            </div>
          )}
        </section>
      )}
    </div>
  );
}

/** A file put together from two waves is there to be compared, so that question comes first. It is Describe, side by side for each wave. */
function WaveCard() {
  const { file, guide, setGuide } = useStore();
  const wave = file && waveOf(file.variables);
  if (!wave) return null;
  const { by, first, last, count } = wave;
  const chosen = guide.goal === 'describe' && guide.slots['by']?.[0] === by;
  return (
    <div className="max-w-xl">
      <Card
        label={count === 2 ? t('See what changed from {first} to {last}', { first, last }) : t('See what changed over the {n} waves, from {first} to {last}', { n: String(count), first, last })}
        about={t('Each question side by side, and whether the change is more than chance would easily give.')}
        on={chosen}
        choose={() => setGuide({ step: 'variables', goal: 'describe', slots: chosen ? guide.slots : { vars: worthFollowing(file.variables, file.sets ?? [], by), by: [by] } })}
      />
    </div>
  );
}

/** The day each began and the day it ended: how many there were at a time is what a list of members or cases is kept to say, and no column has it. */
function StayCard() {
  const { file, guide, setGuide } = useStore();
  const stay = file && stayOf(file.variables);
  if (!stay) return null;
  const { start, end, labels } = stay;
  const chosen = guide.goal === 'describe' && [start, end].every((n) => guide.slots['vars']?.includes(n));
  return (
    <div className="max-w-xl">
      <Card
        label={t('See how many there were at a time, from {began} to {ended}', { began: labels[0], ended: labels[1] })}
        about={t('How many at the end of each month or year, how many came and how many went.')}
        on={chosen}
        choose={() => setGuide({ step: 'variables', goal: 'describe', slots: chosen ? guide.slots : { vars: [start, end] } })}
      />
    </div>
  );
}

/** The same people's answers from two times stand side by side, to be compared person by person. */
function TwiceCard() {
  const { file, guide, setGuide } = useStore();
  const twice = file && twiceOf(file.variables);
  if (!twice) return null;
  const { first, last, names } = twice;
  const chosen = guide.goal === 'repeated' && names.every((n) => guide.slots['measures']?.includes(n));
  return (
    <div className="max-w-xl">
      <Card
        label={t('See how each person changed, from {first} to {last}', { first, last })}
        about={t('How many went up, stayed and went down on each question, and whether that is more than chance would easily give.')}
        on={chosen}
        choose={() => setGuide({ step: 'variables', goal: 'repeated', slots: chosen ? guide.slots : { measures: names } })}
      />
    </div>
  );
}

function Card({ label, about, on, choose }: { label: string; about: string; on: boolean; choose: () => void }) {
  return (
    <button
      type="button"
      aria-pressed={on}
      onClick={choose}
      className={cx(
        'flex h-full w-full flex-col gap-1 rounded-lg border bg-surface p-4 text-left shadow-(--shadow-raised) transition-colors duration-(--motion-fast) hover:border-edge',
        on ? 'border-accent ring-1 ring-accent' : 'border-divider',
      )}
    >
      <span className="font-semibold">{label}</span>
      <span className="text-sm text-muted">{about}</span>
    </button>
  );
}

function GoalCards({ goals }: { goals: Goal[] }) {
  const { guide, setGuide } = useStore();
  return (
    <ul className="grid grid-cols-[repeat(auto-fill,minmax(15rem,1fr))] gap-3">
      {goals.map((g) => (
        <li key={g.id}>
          <Card
            label={tr(g.label)}
            about={tr(g.about)}
            on={guide.goal === g.id}
            choose={() => setGuide({ step: g.roles.length ? 'variables' : 'choose', goal: g.id, slots: guide.goal === g.id ? guide.slots : {} })}
          />
        </li>
      ))}
    </ul>
  );
}

function Roles({ goal }: { goal: Goal }) {
  const { file, guide, setGuide } = useStore();
  if (!file) return <Notice tone="info" title={t('Open a file first')}>{t('Basic mode starts from the variables in a file.')}</Notice>;
  return (
    <div className="flex max-w-2xl flex-col gap-5">
      <p className="text-muted">{tr(goal.about)}</p>
      {goal.roles.map((role) => (
        <SlotPicker
          key={role.id}
          slot={roleSlot(role.unless && guide.slots[role.unless]?.length ? { ...role, min: 0 } : role)}
          variables={file.variables}
          sets={file.sets}
          elsewhere={Object.entries(guide.slots).flatMap(([id, names]) => (id === role.id ? [] : names))}
          counting={goal.id === 'describe'}
          chosen={guide.slots[role.id] ?? []}
          onChange={(names) => setGuide({ ...guide, slots: { ...guide.slots, [role.id]: names } })}
        />
      ))}
    </div>
  );
}

function chosenNames(goal: Goal, slots: Record<string, string[]>): string[] {
  return [...new Set(goal.roles.flatMap((r) => slots[r.id] ?? []))];
}

function Look({ goal }: { goal: Goal }) {
  const measureWords = useMeasureWords();
  const { engine, file, guide, setGuide, transform } = useStore();
  const remedy = useRemedy();
  const [check, setCheck] = useState<Check | null>(null);
  const told = useCautions(goal);
  const warned = told ?? [];
  const inUse = useInUse(goal);
  const dated = warned.some((c) => c.kind === 'time_order' || c.kind === 'date_in_parts');
  // The guide's own warning goes on with the new variables, so the data check does not say it again.
  const [naming, setNaming] = useState<string | null>(null); // the variable whose numbers are being given words
  const toName = file?.variables.find((v) => v.name === naming);
  // Until the guide has said its own, what both would say waits: a button that then went, or did less, could be pressed first.
  const saidAbove = told ? told.flatMap((c) => SAID_BY_CHECK[c.kind] ?? []) : Object.values(SAID_BY_CHECK);
  const names = chosenNames(goal, guide.slots);

  useEffect(() => {
    if (!engine || !file) return;
    let live = true;
    engine.check(file.id).then(
      (c) => live && setCheck(c),
      () => live && setCheck(null),
    );
    return () => {
      live = false;
    };
  }, [engine, file]);

  if (!file) return null;
  const variables = names.map((n) => file.variables.find((v) => v.name === n)).filter((v): v is Variable => Boolean(v));
  // What is true of several of them is said once, above them: its button mends them all.
  const found = (check?.findings ?? []).filter((f) => !saidAbove.includes(f.id));
  const shared = found.filter((f) => f.id !== 'own_words' && f.id !== 'codes_unnamed' && f.vars.filter((x) => names.includes(x.name)).length > 1);
  const together = (which: (f: Finding) => boolean) =>
    shared.filter(which).map((f) => (
      <Notice
        key={f.id}
        tone={f.level === 'fix' ? 'danger' : f.level === 'look' ? 'warning' : 'info'}
        title={f.title}
      >
        <span lang={ENGINE_LANGUAGE}>{f.detail}</span>
        {f.fix && <div className="mt-2.5"><Button onClick={() => remedy(f.fix!)}><span lang={ENGINE_LANGUAGE}>{f.fix.label}</span></Button></div>}
      </Notice>
    ));
  return (
    <div className="flex max-w-3xl flex-col gap-4">
      <p className="text-muted">{t('The right test depends on how each variable is measured. If one is wrong here, change it, and the recommendation follows.')}</p>
      {inUse && <p className="text-muted">{t('A filter is on, so what is said here is of the {some} cases it leaves, out of {all}.', { some: inUse.rows.toLocaleString(locale()), all: file.rows.toLocaleString(locale()) })}</p>}
      {/* Said here too, as nothing else on the page changes when the button that counts them is pressed. */}
      {file.weight && file.design?.kind === 'frequency' && (
        <p className="text-muted">
          {t('Each row is counted as many times as {weight} says. The numbers below are of rows, and the results are of the cases they stand for.', { weight: file.variables.find((v) => v.name === file.weight)?.label || file.weight })}
        </p>
      )}
      {/* What has to be mended comes first, because it is often why the usual test is said not to run. */}
      {together((f) => f.level === 'fix')}
      <Cautions goal={goal} saidBelow={['numbers_as_text', 'ratings_as_words']} />
      {/* A series with no time order is read in the order of the cases (#193): say so before a test is chosen. */}
      {goal.id === 'series' && !(guide.slots['time'] ?? []).length && !dated && (
        <Notice tone="info" title={t('Taken in file order')}>
          {t('No variable gives the time order, so the cases are read as periods in the order they are in the file. If your file is not already in time order, go back to Variables and add the one that gives it.')}
        </Notice>
      )}
      {together((f) => f.level !== 'fix')}
      <ul className="flex flex-col gap-3">
        {variables.map((v) => {
          const findings = found.filter((f) => !shared.includes(f) && f.vars.some((x) => x.name === v.name));
          const said = inUse?.variables[v.name] ?? (v.stats && counted(v));
          const rows = inUse?.rows ?? file.rows;
          const valid = said?.valid ?? rows;
          const gone = rows - valid;
          const labels = Object.keys(v.values ?? {}).length;
          const into = file.variables.findLast((x) => x.sorted_from?.var === v.name)?.sorted_from?.into;
          const sorted = into === undefined ? [] : file.variables.filter((x) => x.sorted_from?.var === v.name && x.sorted_from.into === into).map((x) => x.name);
          // The categories go in every box the answers are in, where there is room for them.
          const instead = Object.fromEntries(Object.entries(guide.slots).map(([id, held]) => [id, [...new Set(held.flatMap((n) => (n === v.name ? sorted : [n])))]]));
          const room = goal.roles.every((r) => r.max === null || (instead[r.id] ?? []).length <= r.max);
          return (
            <li key={v.name} className="flex flex-col gap-3 rounded-lg border border-divider bg-surface p-4 shadow-(--shadow-raised)">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="flex flex-col">
                  <span className="font-semibold">{v.label || v.name}</span>
                  {v.label && !saysTheSame(v.name, v.label) && <span className="text-sm text-muted">{v.name}</span>}
                </div>
                {v.type !== 'date' && (
                  <div className="flex items-center gap-2 text-sm">
                    {/* The select says its own value; its name reads "How it is measured: <the question>" (#281). */}
                    <span aria-hidden="true" className="inline-flex">
                      <MeasureIcon measure={v.measure} className="text-ink" />
                    </span>
                    <select
                      aria-label={t('How it is measured: {name}', { name: v.label || v.name })}
                      value={v.measure}
                      onChange={(e) => void transform({ op: 'variable', name: v.name, measure: e.target.value })}
                      className="min-h-control rounded-md border border-edge bg-surface px-2 text-sm"
                    >
                      {(['nominal', 'ordinal', 'scale'] as const)
                        .filter((m) => m !== 'scale' || v.type !== 'text')
                        .map((m) => (
                          <option key={m} value={m}>
                            {measureWords[m]}
                          </option>
                        ))}
                    </select>
                  </div>
                )}
              </div>
              <p className="text-sm text-muted">{v.type === 'date' ? t('Dates, such as the day someone answered.') : tr(MEASURE_HELP[v.measure])}</p>
              <dl className="flex flex-wrap gap-x-6 gap-y-1 text-sm">
                <div className="flex gap-1.5">
                  <dt className="text-muted">{t('Answers')}</dt>
                  <dd className="font-semibold">{valid.toLocaleString(locale())}</dd>
                </div>
                <div className="flex gap-1.5">
                  <dt className="text-muted">{t('Missing')}</dt>
                  <dd className="font-semibold">{gone.toLocaleString(locale())}</dd>
                </div>
                {said?.distinct !== undefined && (
                  <div className="flex gap-1.5">
                    <dt className="text-muted">{t('Different values')}</dt>
                    <dd className="font-semibold">{said.distinct.toLocaleString(locale())}</dd>
                  </div>
                )}
                {labels > 0 && (
                  <div className="flex gap-1.5">
                    <dt className="text-muted">{t('Value labels')}</dt>
                    <dd className="font-semibold">{labels}</dd>
                  </div>
                )}
              </dl>
              {sorted.length > 0 && room && (
                <Notice tone="info" title={t('These answers are sorted into categories')}>
                  <Button onClick={() => setGuide({ ...guide, slots: instead })}>{t('Use the categories instead')}</Button>
                </Notice>
              )}
              {findings.map((f) => (
                <Notice key={f.id} tone={f.level === 'fix' ? 'danger' : f.level === 'look' ? 'warning' : 'info'} title={f.title}>
                  {f.id === 'codes_unnamed' ? (
                    <p>{t('Nothing here says what {codes} mean, so the result can only show the numbers.', { codes: f.vars.find((x) => x.name === v.name)!.note })}</p>
                  ) : <p lang={ENGINE_LANGUAGE}>{(!['own_words', 'ratings_as_words'].includes(f.id) && f.vars.find((x) => x.name === v.name)?.note) || f.detail}</p>}
                  {TO_NAME.has(f.id) && (
                    <Button className="mt-2" onClick={() => setNaming(v.name)} aria-label={t('Say what they mean: {variable}', { variable: v.name })}>
                      {t('Say what they mean')}
                    </Button>
                  )}
                  {f.fix && (
                    <Button className="mt-2" onClick={() => remedy(f.fix!, v.name)}>
                      <span lang={ENGINE_LANGUAGE}>{f.fix.label}</span>
                    </Button>
                  )}
                </Notice>
              ))}
            </li>
          );
        })}
      </ul>
      {toName && <VariableEditor key={toName.name} variable={toName} naming onClose={() => setNaming(null)} />}
    </div>
  );
}

/** The tests that fit, or what went wrong while they were looked for, which is not the same as none that fit. */
function useSuggestions(goal: Goal): { found: Suggestion[] | null; wrong: string | null; again: () => void } {
  const { engine, file, guide, catalogue } = useStore();
  const [found, setFound] = useState<Suggestion[] | null>(null);
  const [wrong, setWrong] = useState<string | null>(null);
  const [tries, setTries] = useState(0);
  const key = JSON.stringify([goal.id, guide.slots, file?.id, fileVersion(file)]);
  useEffect(() => {
    // Planning needs no variables: offer its analyses as they are.
    if (goal.roles.length === 0) {
      const plan = (catalogue?.procedures ?? []).filter((p) => p.family === goal.id);
      const asTheyAre = plan.map((p, i) => ({ procedure: p.id, title: p.title, why: p.about, slots: {}, options: {}, best: i === 0 }));
      setFound(asTheyAre);
      if (!engine || !file) return;
      // A file of studies with their effects worked out is one that Meta-analysis can start from.
      let live = true;
      engine.suggest(file.id, goal.id, {}).then(
        (s) => {
          const filled = s.filter((x) => !x.refused && Object.values(x.slots).some((names) => names.length > 0));
          if (live && filled.length > 0) setFound([...filled.map((x, i) => ({ ...x, best: i === 0 })), ...asTheyAre.filter((x) => !filled.some((f) => f.procedure === x.procedure)).map((x) => ({ ...x, best: false }))]);
        },
        () => undefined,
      );
      return () => {
        live = false;
      };
    }
    if (!engine || !file) return;
    let live = true;
    setFound(null);
    setWrong(null);
    engine.suggest(file.id, goal.id, guide.slots).then(
      (s) => live && setFound(s),
      (error: unknown) => live && setWrong(error instanceof Error ? error.message : String(error)),
    );
    return () => {
      live = false;
    };
    // The key holds everything the answer depends on.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, tries]);
  return { found, wrong, again: () => setTries((n) => n + 1) };
}

/** With a filter on, the counts of the cases it leaves: the tests are of those, and not of the whole file. */
function useInUse(goal: Goal): InUse | null {
  const { engine, file, guide } = useStore();
  const [found, setFound] = useState<InUse | null>(null);
  const names = chosenNames(goal, guide.slots);
  const key = JSON.stringify([names, file?.id, fileVersion(file)]);
  useEffect(() => {
    if (!engine || !file?.filter?.expr || !names.length) return setFound(null);
    let live = true;
    engine.inUse(file.id, names).then(
      (c) => live && setFound(c),
      () => live && setFound(null),
    );
    return () => {
      live = false;
    };
    // The key holds everything the answer depends on.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  return found;
}

/** Warnings about the chosen variables taken together, read again whenever the variables or the file change. */
/** What the guide says of these variables, or null until it first has. */
function useCautions(goal: Goal): Caution[] | null {
  const { engine, file, guide } = useStore();
  const [found, setFound] = useState<Caution[] | null>(null);
  const key = JSON.stringify([goal.id, guide.slots, file?.id, fileVersion(file)]);
  useEffect(() => {
    if (!engine || !file) return;
    let live = true;
    engine.cautions(file.id, goal.id, guide.slots).then(
      (c) => live && setFound(c),
      () => live && setFound([]),
    );
    return () => {
      live = false;
    };
    // The key holds everything the answer depends on.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  return found;
}

// The finding of the data check that says the same as a caution of the guide's own.
const SAID_BY_CHECK: Record<string, string> = { several_in_a_cell: 'several_answers', counted_in_words: 'counted_in_words', order_in_a_cell: 'order_in_a_cell', two_readings: 'two_readings', number_and_word: 'number_and_word', on_a_plate: 'on_a_plate', a_row_each: 'a_row_each', a_register: 'a_register', one_choice: 'one_choice', in_pairs: 'in_pairs', groups_in_columns: 'groups_in_columns', for_everybody: 'for_everybody', period_dates: 'period_dates', years_typed: 'years_typed', no_answer_codes: 'no_answer_codes', order_unused: 'ratings_as_words', one_and_nought: 'yes_or_no_codes', studies: 'studies', how_long_instead: 'how_long_it_took' };

const CAUTION_TITLES: Record<string, string> = {
  long_ordered: msg('A long list marked as ordered'),
  no_overlap: msg('No case answers all of these'),
  constant: msg('One of these does not vary here'),
  the_order_of_it: msg('One is only the order of the other'),
  row_for_each: msg('A row for each thing'),
  few_cases: msg('Not many cases answer all of these'),
  few_periods: msg('A short series'),
  case_number: msg('Nearly every case has its own value'),
  same_twice: msg('The same variable in two places'),
  how_many_each: msg('Something to count'),
  nothing_to_count: msg('Nothing to count'),
  unlike: msg('Two different things'),
  comes_in_clusters: msg('Many groups, with cases that are alike'),
  both_climb: msg('Both change steadily over time'),
  in_multiples: msg('Amounts that go up in multiples'),
  taken_again: msg('The same thing measured more than once'),
  no_event: msg('Not something that happened'),
  counted_up: msg('A table that is already counted up'),
  for_everybody: msg('Some rows stand for several others'),
  date_in_parts: msg('A date in parts'),
  over_time: msg('A column for each time'),
  date_of_birth: msg('A date of birth, not an age'),
  dates_apart: msg('A date, day by day'),
  told_twice: msg('Perhaps one thing told twice'),
  a_part_of_it: msg('One of these is a part of the other'),
  times_apart: msg('Every time by itself'),
  in_blocks: msg('Laid out in blocks'),
  several_kinds: msg('Different things in one column'),
  in_other_units: msg('Measured in different units'),
  long_since: msg('A date, and not how long ago it was'),
  dates_to_time: msg('A date where a length of time is needed'),
  how_long_instead: msg('How long each one lasted'),
  years_beside: msg('More than one year'),
  no_answer_codes: msg('A code for no answer, counted as a number'),
  an_angle: msg('A direction, which goes round'),
  neither_yes_nor_no: msg('Neither yes nor no'),
  numbers_as_text: msg('Numbers stored as text'),
  dates_as_text: msg('Dates stored as text'),
  dates_two_ways: msg('Dates that can be read more than one way'),
  gaps_or_none: msg('One answer, and gaps'),
  gaps_beside: msg('Many cases have nothing here'),
  blank_where_no: msg('Empty where the answer was no'),
  ratings_as_words: msg('Ratings held as words'),
  order_unused: msg('Answers that have an order'),
  one_and_nought: msg('A yes and a no, held as 1 and 0'),
  studies: msg('Studies that can be put together'),
  two_readings: msg('Two numbers in one answer'),
  clock_hours: msg('A time of day'),
  in_pairs: msg('A table of pairs, and not of cases'),
  one_choice: msg('One answer spread over several variables'),
  a_register: msg('A register of who was there'),
  a_row_each: msg('Each row is one thing about somebody'),
  groups_in_columns: msg('A column for each group'),
  on_a_plate: msg('A plate, with a reading in each well'),
  number_and_word: msg('A number and a word in one answer'),
  two_currencies: msg('More than one currency'),
  how_long_it_was: msg('Minutes, or hours?'),
  first_part: msg('A code that is different for everybody'),
  parts_of_a_table: msg('Headings among the cases'),
  only_climbs: msg('A reading that only goes up'),
  part_time_pay: msg('Some of these work part time'),
  large_and_small_alike: msg('Large and small count the same'),
  how_far: msg('How far each one got'),
  in_date: msg('Dates things run out on'),
  against_the_key: msg('What was answered, and what was right'),
  done_lately: msg('When it was last done'),
  against_its_limit: msg('A limit beside it'),
  how_overdue: msg('How long it has been owed'),
  overdue: msg('Due, and not done'),
  what_it_comes_to: msg('So many, at so much each'),
  what_was_left: msg('What came in, and what went out'),
  by_its_chance: msg('Not all of it will happen'),
  by_its_weight: msg('Some of these count for more'),
  got_there: msg('Against a target of their own'),
  who_came_top: msg('Marks from several judges'),
  on_every_row: msg('The same amount on several rows'),
  already_ended: msg('Some of these have ended'),
  counted_though_off: msg('Amounts that came to nothing'),
  between_two: msg('The readings at the two ends'),
  period_dates: msg('Two dates in one answer'),
  years_typed: msg('Dates typed in different ways'),
  several_in_a_cell: msg('Several answers in one cell'),
  counted_in_words: msg('How many of each, in one cell'),
  order_in_a_cell: msg('An order of things, in one cell'),
  several_a_period: msg('More than one row for a period'),
  answers_over_time: msg('Answers in words, and not a number for each period'),
  diluted_counts: msg('Samples diluted by different amounts'),
  asked_each_time: msg('The same questions more than once'),
  periods_left_out: msg('Some periods have no figure'),
  time_order: msg('Taken in file order'),
  rows_for_times: msg('A row for each time, not a column'),
  mix_differs: msg('The groups are not made up alike'),
  rows_for_raters: msg('A row for each rating, not a column for each rater'),
  same_people: msg('The same people in more than one group'),
  several_each: msg('Several rows from each'),
  not_all_over: msg('Some may not be over yet'),
  needs_bands: msg('A number where categories are needed'),
  not_a_group: msg('Not a group to compare'),
  one_answer: msg('Is it one answer you are asking about?'),
  refused: msg('The usual test will not run on these'),
};

/**
 * Says what may stop a test answering, in plain words, with a one-step fix
 * where there is one. Basic warns and never refuses: the person can carry on
 * (Aaron, 22 Dec 2026).
 */
function Cautions({ goal, saidBelow = [], fits = true }: { goal: Goal; saidBelow?: string[]; fits?: boolean }) {
  const { file, transform, guide, setGuide } = useStore();
  const [asking, setAsking] = useState<Caution | null>(null);
  const change = asking && CHANGES.find((x) => x.op === asking.change);
  const after = (c: Caution) => (now: GuideState): GuideState => {
    if (now.goal !== goal.id) return now;
    const swapped = c.goal ? [] : Object.entries(now.slots).map(([role, names]) => [role, names.map((n) => (c.becomes && n === c.variable ? c.becomes : n))]);
    const filled = Object.entries(c.fills ?? {}).map(([role, names]) => [role, [names].flat()]);
    return { ...now, goal: c.goal ?? now.goal, slots: Object.fromEntries([...swapped, ...filled]) };
  };
  const mend = (c: Caution) => {
    if (c.change) setAsking(c);
    else if (c.fix) void transform(c.fix, { guide: after(c) });
    else setGuide(after(c)(guide));
  };
  const ways = (c: Caution) =>
    (c.fix || c.goal || c.change || c.fills || c.becomes) && c.fix_label ? (
      <div className="flex flex-wrap gap-2">
        {/* A second way that makes a variable to use in place of this one stays with the question that was asked. */}
        {[c, ...(c.or ? [{ ...c, fix: undefined, ...(c.or.becomes ? { goal: undefined, fills: undefined } : {}), ...c.or }] : []), ...(c.ways ?? []).map((way) => ({ ...c, ...way }))].map((x) => (
          <Button key={x.fix_label} onClick={() => mend(x)}><span {...fromEngine(x.fix_label!)} /></Button>
        ))}
      </div>
    ) : undefined;
  // A test that will not run says so on its own card, and so does a variable held as the wrong thing.
  const cautions = (useCautions(goal) ?? []).filter((c) => !saidBelow.includes(c.kind));
  if (!cautions.length) return null;
  return (
    <div className="flex flex-col gap-3" role="status">
      {cautions.map((c) => (
        <Notice
          key={`${c.kind}:${c.variable ?? ''}`}
          tone={['time_order', 'years_beside', 'how_long_instead', 'studies', 'row_for_each', 'how_many_each', 'one_answer', 'against_its_limit', 'how_overdue', 'overdue', 'what_it_comes_to', 'what_was_left'].includes(c.kind) ? 'info' : 'warning'}
          title={c.kind in CAUTION_TITLES ? tr(CAUTION_TITLES[c.kind]!) : t('Worth checking')}
        >
          <span lang={ENGINE_LANGUAGE}>{c.text}</span> {fits && !['rows_for_times', 'rows_for_raters', 'several_in_a_cell', 'counted_in_words', 'order_in_a_cell', 'several_a_period', 'answers_over_time', 'how_many_each', 'nothing_to_count', 'time_order', 'studies', 'row_for_each', 'years_beside', 'how_long_instead', 'one_answer', 'against_its_limit', 'how_overdue', 'overdue', 'what_it_comes_to', 'what_was_left'].includes(c.kind) && t('You can still go on.')}
          {/* Beside the words, a button with a long name leaves them a strip an inch wide. */}
          {ways(c) && <div className="mt-2.5">{ways(c)}</div>}
        </Notice>
      ))}
      {change && file && (
        <ChangeDialog
          change={{ ...change, now: () => asking.values ?? {} }}
          file={file}
          onClose={() => setAsking(null)}
          goOn={(body) => after({ ...asking, becomes: String(body['into']) })}
        />
      )}
    </div>
  );
}

/** The step's heading has the keyboard while the test is looked for, so what was found is said when it comes. */
function Choose({ goal }: { goal: Goal }) {
  const { found, wrong, again } = useSuggestions(goal);
  const best = found?.find((s) => s.best) ?? found?.[0];
  if (wrong !== null)
    return (
      <div role="alert" className="max-w-3xl">
        <Notice tone="danger" title={t('The test that fits could not be found')} action={<Button onClick={again}>{t('Try again')}</Button>}>
          {wrong}
        </Notice>
      </div>
    );
  return (
    <>
      <p role="status" className={found ? 'sr-only' : 'text-muted'}>
        {!found ? t('Finding the test that fits…') : best ? (best.best ? t('Recommended: {test}.', { test: tr(best.title) }) : t('The nearest fit: {test}.', { test: tr(best.title) })) : t('No test fits these variables yet')}
      </p>
      {found && <Found goal={goal} found={found} />}
    </>
  );
}

function Found({ goal, found }: { goal: Goal; found: Suggestion[] }) {
  const { catalogue, run, chooseProcedure, engine } = useStore();
  const best = useRef<HTMLHeadingElement>(null);
  const [picked, setPicked] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  // What the person has decided for each test that asks first, such as an equivalence test's margin (#346).
  const [given, setGiven] = useState<Record<string, OptionValue>>({});
  const [tried, setTried] = useState(false);
  const asking = useRef<HTMLDivElement>(null);

  const featured = useMemo(() => found.find((s) => s.procedure === picked) ?? found.find((s) => s.best) ?? found[0] ?? null, [found, picked]);
  if (!catalogue) return null;
  if (!featured) {
    return (
      <div className="flex max-w-3xl flex-col gap-4">
        <Cautions goal={goal} fits={false} />
        <Notice tone="info" title={t('No test fits these variables yet')}>
          {t('Go back and change the variables, or press {keys} and choose an analysis by name.', { keys: `${modKey} K` })}
        </Notice>
      </div>
    );
  }

  const procedure = catalogue.procedures.find((p) => p.id === featured.procedure)!;
  const ask = featured.ask ?? null;
  const asked = ask ? procedure.options.find((o) => o.id === ask.option) : undefined;
  const chosen = { ...featured.options, ...(asked && procedure.id in given ? { [asked.id]: given[procedure.id]! } : {}) };
  // The nought that a one-sample test starts from is nobody's answer, so what is asked for starts empty here.
  const options = { ...defaults(procedure), ...(asked ? { [asked.id]: null } : {}), ...chosen };
  const needs = missing(procedure, featured.slots, options);
  const figure = asked && options[asked.id];
  const unset = asked !== undefined && ask?.optional === true && figure == null; // a standard that there need not be
  const waiting = asked !== undefined && !unset && (typeof figure !== 'number' || undecided(asked, options) || figure < (asked.min ?? -Infinity) || figure > (asked.max ?? Infinity));
  const decide = (value: OptionValue) => setGiven((g) => ({ ...g, [procedure.id]: value }));
  const cannotReplay = engine?.kind === 'recorded' && !RECORDED.has(procedure.id);
  const expert = (s: Suggestion) => {
    chooseProcedure(s.procedure, { slots: s.slots, options: s === featured ? chosen : s.options });
  };
  // The test chosen moves to the top and its button goes, so the keyboard follows it there.
  const use = (id: string) => {
    flushSync(() => {
      setPicked(id);
      setTried(false);
    });
    best.current?.focus();
  };
  const others = found.filter((s) => s !== featured);
  const lists = [
    { id: 'others', title: t('Other tests that fit'), tests: others.filter((s) => !s.refused) },
    { id: 'refused', title: t('Tests that will not run on these as they are'), tests: others.filter((s) => s.refused) },
  ].filter((l) => l.tests.length > 0);

  return (
    <div className="flex max-w-3xl flex-col gap-6">
      <Cautions goal={goal} saidBelow={featured.refused ? ['refused'] : []} />
      <section aria-labelledby="best" className="flex flex-col gap-3 rounded-xl border border-divider bg-surface p-5 shadow-(--shadow-raised)">
        <p className="text-xs font-semibold tracking-wide text-muted uppercase">{picked ? t('Your choice') : featured.best ? t('Recommended') : t('The nearest fit')}</p>
        <h2 ref={best} id="best" tabIndex={-1} className="text-xl font-semibold tracking-tight outline-none">
          {tr(featured.title)}
        </h2>
        <p {...fromEngine(featured.why)} />
        <p className="text-sm text-muted">{tr(procedure.question)}</p>
        {featured.refused && (
          <Notice tone="warning" title={t('This will not run on these variables as they are')}>
            <span {...fromEngine(featured.refused)} />
          </Notice>
        )}
        {cannotReplay && (
          <Notice tone="info" title={t('Needs the engine')}>
            {t('The recorded answers cannot run this. In the desktop app it runs on this computer.')}
          </Notice>
        )}
        {ask && asked && (
          <div ref={asking} className="flex flex-col gap-2 rounded-lg bg-sunken p-4">
            <OptionField option={{ ...asked, hint: ask.text }} value={options[asked.id] ?? null} onChange={decide} />
            {/* Stays once a value is typed, so that Run does not move from under the pointer (#398). */}
            {ask.start !== undefined && (
              <Button className="self-start" onClick={() => decide(ask.start!)}>
                {t('Use {n}', { n: ask.start.toLocaleString(locale(), { maximumSignificantDigits: 6 }) })}
              </Button>
            )}
            {tried && waiting && (
              <p role="alert" className="text-sm font-medium">
                {needs ?? <span {...fromEngine(ask.needs ?? '')} />}
              </p>
            )}
          </div>
        )}
        <div className="flex flex-wrap items-center gap-2 pt-1">
          {needs === null || waiting ? (
            <Button
              variant="primary"
              aria-disabled={running || waiting || undefined}
              onClick={async () => {
                if (waiting) {
                  setTried(true);
                  asking.current?.querySelector('input')?.focus();
                  return;
                }
                if (running) return;
                setRunning(true);
                await run({ procedure: procedure.id, slots: featured.slots, options });
                setRunning(false);
              }}
            >
              <Icon name="run" />
              {running ? t('Running…') : t('Run {analysis}', { analysis: tr(featured.title) })}
            </Button>
          ) : (
            <Button variant="primary" onClick={() => expert(featured)}>
              {t('Set it up')}
            </Button>
          )}
          {(needs === null || waiting) && <Button onClick={() => expert(featured)}>{t('Adjust its settings')}</Button>}
          {needs && !waiting && <span className="text-sm text-muted">{needs}</span>}
        </div>
      </section>
      {lists.map(({ id, title, tests }) => (
        <section key={id} aria-labelledby={id} className="flex flex-col gap-2">
          <h2 id={id} className="text-sm font-semibold">
            {title}
          </h2>
          <ul className="flex flex-col divide-y divide-divider rounded-lg border border-divider bg-surface">
            {tests.map((s) => (
              <li key={s.procedure} className="flex flex-wrap items-start justify-between gap-3 p-4">
                <div className="flex max-w-xl flex-col gap-1">
                  <span className="font-semibold">{tr(s.title)}</span>
                  <span className="text-sm text-muted" {...fromEngine(s.refused ?? s.why)} />
                </div>
                <Button aria-label={t('Use this instead: {test}', { test: tr(s.title) })} onClick={() => use(s.procedure)}>{t('Use this instead')}</Button>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

function Footer({ goal }: { goal: Goal | null }) {
  const { guide, setGuide } = useStore();
  const go = (step: GuideState['step']) => setGuide({ ...guide, step });
  const missing = useId();
  // Counts the presses made before the step was finished, so each is answered.
  const [asked, setAsked] = useState(0);
  useEffect(() => setAsked(0), [guide.step]);
  const chosen = (role: string) => (guide.slots[role] ?? []).length;
  const short = goal?.roles.find((r) => chosen(r.id) < r.min && !(r.unless && chosen(r.unless)));
  const ready = goal !== null && !short;
  const back = { goal: null, variables: 'goal', look: 'variables', choose: goal?.roles.length ? 'look' : 'goal' }[guide.step] as GuideState['step'] | null;
  const next = guide.step === 'variables' ? ({ step: 'look', label: t('Look at these variables'), ok: ready } as const) : guide.step === 'look' ? ({ step: 'choose', label: t('Find the right test'), ok: ready } as const) : null;
  if (!back && !next) return null;
  return (
    <footer data-toasts-clear className="flex items-center justify-between gap-3 border-t border-divider bg-surface px-7 py-3">
      {back ? (
        <Button onClick={() => go(back)}>
          {t('Back')}
        </Button>
      ) : (
        <span />
      )}
      {guide.step === 'choose' && <Button onClick={() => setGuide({ step: 'goal', goal: null, slots: {} })}>{t('Ask another question')}</Button>}
      {next && (
        <div className="flex items-center gap-3">
          {!next.ok && short && (
            <span key={asked} id={missing} role={asked ? 'alert' : undefined} className={cx('text-sm', asked ? 'font-medium text-danger' : 'text-muted')}>
              {(guide.slots[short.id] ?? []).length ? t('{role}: add another variable.', { role: tr(short.label) }) : t('{role}: add a variable.', { role: tr(short.label) })}
            </span>
          )}
          <Button
            variant="primary"
            aria-disabled={!next.ok || undefined}
            aria-describedby={next.ok ? undefined : missing}
            onClick={() => {
              if (next.ok) return go(next.step);
              setAsked((n) => n + 1);
              if (short) document.querySelector<HTMLButtonElement>(`[data-add-to="${short.id}"]`)?.focus();
            }}
          >
            {next.label}
          </Button>
        </div>
      )}
    </footer>
  );
}
