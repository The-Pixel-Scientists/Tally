// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Choose an analysis and fill in its dialog. The list and every dialog come
// from the engine's catalogue, so a new analysis in the engine appears here
// with no change to the interface.

import { useEffect, useId, useMemo, useRef, useState } from 'react';
import type { KeyboardEvent } from 'react';

import { hintAfterClick, learnt } from '../app/hints.ts';
import { Button } from '../fairfold/Button.tsx';
import { cx } from '../fairfold/cx.ts';
import { Notice } from '../fairfold/layout/Notice.tsx';
import { useStore } from '../app/store.tsx';
import { useNarrow } from '../app/narrow.ts';
import type { OptionValue, Procedure } from '../engine/types.ts';
import { Icon, Kbd, modKey } from '../ui/icons.tsx';
import { WorkspaceHeader } from '../ui/WorkspaceHeader.tsx';
import { ALSO_CALLED, inAPlugin } from './alsoCalled.ts';
import { OptionField } from './OptionField.tsx';
import { GroupsField } from './GroupsField.tsx';
import { PathsField } from './PathsField.tsx';
import { TargetsField } from './TargetsField.tsx';
import { crossed, defaults, emptySlot, heldPaths, missing, offeredTo, RECORDED, shown, slotShown, stillThere, thingsOf, toRun, withoutFactor } from './spec.ts';
import { Guide } from './Guide.tsx';
import { SlotPicker } from './SlotPicker.tsx';
import { SpecWarnings } from './SpecWarnings.tsx';
import { PreviewPanel } from './PreviewPanel.tsx';
import { Presets } from './Presets.tsx';
import { startingOptions } from './presets.ts';
import { usePreview } from './usePreview.ts';
import { NotLoaded } from '../shell/EngineWait.tsx';
import { plural, rich, t, tr, useLanguage } from '../i18n/index.ts';

export { RECORDED } from './spec.ts';

/** Those that count or average whatever they are given. */
const COUNTING = new Set(['frequencies', 'summary_table', 'tables', 'descriptives', 'explore']);

export function AnalyseWorkspace() {
  const { catalogue, procedureId, chooseProcedure, engine, mode, file } = useStore();
  const language = useLanguage();
  const [query, setQuery] = useState('');
  const narrow = useNarrow();
  // The analysis to put focus back on when a narrow window returns to the list.
  const back = useRef<string | null>(null);
  const list = useRef<HTMLDivElement>(null);
  const finder = useRef<HTMLInputElement>(null);
  // The list is one stop for Tab, at the analysis last reached in it; the arrow keys move along it.
  const [reached, setReached] = useState<string | null>(null);
  const procedure = catalogue?.procedures.find((p) => p.id === procedureId) ?? null;

  const groups = useMemo(() => {
    if (!catalogue) return [];
    const q = query.trim().toLowerCase();
    return catalogue.families
      .map((f) => ({
        family: f,
        procedures: catalogue.procedures.filter(
          (p) => p.family === f.id && (!q || [p.title, p.question, tr(p.title), tr(p.question), tr(ALSO_CALLED[p.id] ?? '')].some((x) => x.toLowerCase().includes(q))),
        ),
      }))
      .filter((g) => g.procedures.length > 0);
  }, [catalogue, query, language]);

  const listed = groups.flatMap((g) => g.procedures);
  const stop = [reached, procedureId].find((id) => listed.some((p) => p.id === id)) ?? listed[0]?.id;
  // What Enter opens from the search: the analysis named most like the words typed, before one that only mentions them.
  const words = query.trim().toLowerCase();
  const best = words ? (listed.find((p) => tr(p.title).toLowerCase().startsWith(words)) ?? listed.find((p) => tr(p.title).toLowerCase().includes(words)) ?? listed[0]) : undefined;

  const buttons = () => [...(list.current?.querySelectorAll<HTMLButtonElement>('button[data-analysis]') ?? [])];

  function onListKey(e: KeyboardEvent) {
    const all = buttons();
    const at = all.indexOf(document.activeElement as HTMLButtonElement);
    if (at < 0) return;
    const to = { ArrowDown: at + 1, ArrowUp: at - 1, Home: 0, End: all.length - 1 }[e.key];
    if (to === undefined || e.altKey || e.ctrlKey || e.metaKey) return;
    e.preventDefault();
    if (to < 0) finder.current?.focus();
    else all[Math.min(to, all.length - 1)]?.focus();
  }

  function onFinderKey(e: KeyboardEvent) {
    // Enter also ends a word being composed, in Japanese for one: that is not a choice.
    if (e.key === 'Enter' && best && !e.nativeEvent.isComposing) {
      e.preventDefault();
      chooseProcedure(best.id);
    } else if (e.key === 'ArrowDown') {
      e.preventDefault();
      (buttons().find((b) => b.dataset.analysis === (best?.id ?? stop)) ?? buttons()[0])?.focus();
    }
  }

  if (!catalogue) return <NotLoaded what={t('The list of analyses')} />;
  if (mode !== 'expert') {
    // Basic mode can still open one analysis in full, from the guide or the
    // command palette, without changing the person's preference.
    if (!procedure) return <Guide />;
    return (
      <div className="flex min-h-0 min-w-0 flex-1 flex-col">
        <div className="flex items-center gap-3 border-b border-divider bg-canvas/40 px-4 py-2">
          <Button onClick={() => chooseProcedure(null)}>{t('Back to the guide')}</Button>
          <span className="text-sm text-muted">{t("All of this analysis's settings. The guide keeps your place.")}</span>
        </div>
        <ProcedureDialog key={`${file?.id ?? ''}/${procedure.id}`} procedure={procedure} />
      </div>
    );
  }

  // In a narrow window the list and the chosen analysis take turns: the list
  // until one is chosen, then the analysis with a way back to the list.
  if (narrow && procedure)
    return (
      <div className="flex min-h-0 min-w-0 flex-1 flex-col">
        <div className="flex items-center gap-3 border-b border-divider bg-canvas/40 px-4 py-2">
          <Button
            onClick={() => {
              back.current = procedure.id;
              chooseProcedure(null);
            }}
          >
            {t('All analyses')}
          </Button>
        </div>
        <ProcedureDialog key={`${file?.id ?? ''}/${procedure.id}`} procedure={procedure} />
      </div>
    );

  const nothing = inAPlugin(query) ?? t('No analysis matches “{query}”.', { query });

  return (
    <div className="flex min-h-0 flex-1">
      <nav aria-label={t('Analyses')} className={cx('flex flex-col border-divider bg-canvas/40', narrow ? 'min-w-0 flex-1' : 'w-72 shrink-0 border-r')}>
        <div className="border-b border-divider p-3">
          <label className="flex min-h-control items-center gap-2 rounded-md border border-edge bg-surface px-2.5 shadow-(--shadow-raised) focus-within:outline-(length:--focus-ring-width) focus-within:outline-offset-(length:--focus-ring-offset) focus-within:outline-focus focus-within:outline-solid">
            <Icon name="search" className="text-muted" />
            <span className="sr-only">{t('Find an analysis')}</span>
            <input ref={finder} value={query} onChange={(e) => setQuery(e.target.value)} onKeyDown={onFinderKey} placeholder={t('Find among {n} analyses', { n: catalogue.procedures.length })} className="min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-muted" />
          </label>
        </div>
        <p role="status" className="sr-only">
          {best && plural(listed.length, '{n} analysis found. Enter opens {name}.', '{n} analyses found. Enter opens {name}.', { name: tr(best.title) })}
          {words && !best && nothing}
        </p>
        <div ref={list} onKeyDown={onListKey} className="min-h-0 flex-1 overflow-y-auto px-2 py-3">
          {groups.map(({ family, procedures }) => (
            <section key={family.id} aria-labelledby={`family-${family.id}`} className="mb-4">
              <h2 id={`family-${family.id}`} className="px-2.5 pb-1 text-xs font-semibold tracking-wide text-muted uppercase">
                {tr(family.label)}
              </h2>
              <ul className="flex flex-col gap-px">
                {procedures.map((p) => {
                  const current = p.id === procedureId;
                  const replay = engine?.kind === 'recorded' && RECORDED.has(p.id);
                  return (
                    <li key={p.id}>
                      <button
                        type="button"
                        data-analysis={p.id}
                        tabIndex={p.id === stop ? 0 : -1}
                        onFocus={() => setReached(p.id)}
                        ref={(el) => {
                          if (el && back.current === p.id) {
                            back.current = null;
                            el.focus();
                          }
                        }}
                        aria-current={current ? 'true' : undefined}
                        onClick={() => chooseProcedure(p.id)}
                        className={cx(
                          'flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-left text-sm transition-colors duration-(--motion-fast)',
                          current ? 'bg-surface font-semibold text-ink shadow-(--shadow-raised) ring-1 ring-divider' : 'text-ink hover:bg-sunken',
                        )}
                      >
                        <span className="flex-1">{tr(p.title)}</span>
                        {p === best && !current && (
                          <span aria-hidden="true">
                            <Kbd>Enter</Kbd>
                          </span>
                        )}
                        {replay && (
                          <span className="size-1.5 rounded-full bg-success" title={t('Has a recorded answer')}>
                            <span className="sr-only">{t('Has a recorded answer')}</span>
                          </span>
                        )}
                      </button>
                    </li>
                  );
                })}
              </ul>
            </section>
          ))}
          {groups.length === 0 && <p className="px-2.5 text-sm break-words text-muted">{nothing}</p>}
        </div>
      </nav>
      {!narrow && <div className="flex min-h-0 min-w-0 flex-1 flex-col">{procedure ? <ProcedureDialog key={`${file?.id ?? ''}/${procedure.id}`} procedure={procedure} /> : <Overview />}</div>}
    </div>
  );
}

function Overview() {
  const { catalogue, chooseProcedure } = useStore();
  if (!catalogue) return null;
  return (
    <div className="min-h-0 flex-1 overflow-y-auto">
      <WorkspaceHeader eyebrow={t('Analyse')} title={t('What do you want to find out?')} meta={<span>{rich('Choose an analysis on the left, or press {keys} and type its name.', { keys: <><Kbd>{modKey}</Kbd> <Kbd>K</Kbd></> })}</span>} />
      <ul className="grid grid-cols-[repeat(auto-fill,minmax(16rem,1fr))] gap-3 px-7 py-6">
        {catalogue.families.map((f) => {
          const list = catalogue.procedures.filter((p) => p.family === f.id);
          return (
            <li key={f.id} className="flex flex-col gap-2 rounded-lg border border-divider bg-surface p-4 shadow-(--shadow-raised)">
              <h2 className="flex items-baseline justify-between font-semibold">
                {tr(f.label)}
                <span className="text-xs font-normal text-muted">{list.length}</span>
              </h2>
              <ul className="flex flex-wrap gap-x-3 gap-y-0.5 text-sm">
                {list.slice(0, 5).map((p) => (
                  <li key={p.id}>
                    <button type="button" onClick={() => chooseProcedure(p.id)} className="min-h-6 text-left text-muted underline decoration-divider underline-offset-[0.22em] hover:text-ink hover:decoration-current">
                      {tr(p.title)}
                    </button>
                  </li>
                ))}
                {list.length > 5 && <li className="text-muted">{t('and {n} more', { n: list.length - 5 })}</li>}
              </ul>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function ProcedureDialog({ procedure }: { procedure: Procedure }) {
  const { file, run, cancelRun, engine, keptSetup, keepSetup, mode, say, plugins } = useStore();
  const filled = keptSetup(procedure.id);
  // A variable may have been renamed or deleted since the choices were kept.
  const [slots, setSlots] = useState<Record<string, string[]>>(() => {
    const there = new Set(file?.variables.map((v) => v.name));
    return Object.fromEntries(Object.entries(filled?.slots ?? {}).map(([slot, names]) => [slot, names.filter((n) => there.has(n))]));
  });
  const [options, setOptions] = useState<Record<string, OptionValue>>(() => ({ ...defaults(procedure), ...known(procedure, startingOptions(procedure.id)), ...structuredClone(filled?.options ?? {}) }));
  const [running, setRunning] = useState(false);
  const heading = useRef<HTMLHeadingElement>(null);
  const form = useRef<HTMLFormElement>(null);
  const status = useId();
  // Run was pressed before the analysis had what it needs: counted, so each press is answered.
  const [asked, setAsked] = useState(0);

  useEffect(() => {
    heading.current?.focus();
  }, []);
  // Whatever the person leaves here is here when they come back (#276).
  useEffect(() => {
    keepSetup(procedure.id, { slots, options });
  }, [keepSetup, procedure.id, slots, options]);

  const variables = file?.variables ?? [];
  // A plugin runs in a Python of its own, which is a download (#417).
  const noRoom = !!procedure.plugin && plugins.installed?.ready === false;
  const needs = noRoom ? t('Get Python for plugins first.') : procedure.needs_file && !file ? t('Open a file first.') : missing(procedure, slots, options);
  const cannotReplay = engine?.kind === 'recorded' && !RECORDED.has(procedure.id);
  const preview = usePreview({ engine, file, procedure: procedure.id, slots, options: toRun(procedure, slots, options), needs, cannotRun: cannotReplay, running });

  async function submit() {
    setRunning(true);
    await run({ procedure: procedure.id, slots, options: toRun(procedure, slots, options) });
    setRunning(false);
  }

  const visible = procedure.options.filter((o) => shown(o, options));

  /** Says what is missing, and puts the keyboard on the box that wants it. */
  function askFor() {
    setAsked((n) => n + 1);
    const slot = emptySlot(procedure, slots);
    if (slot) form.current?.querySelector<HTMLButtonElement>(`[data-add-to="${slot}"]`)?.focus();
  }

  return (
    <form
      ref={form}
      className="flex min-h-0 flex-1 flex-col"
      onKeyDown={(e) => {
        if (e.key === 'Escape' && running && cancelRun) {
          e.preventDefault();
          cancelRun();
        }
        if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) {
          e.preventDefault();
          learnt('run');
          e.currentTarget.requestSubmit();
        }
      }}
      onSubmit={(e) => {
        e.preventDefault();
        if (needs) askFor();
        else if (!running) void submit();
      }}
    >
      <div className="min-h-0 flex-1 overflow-y-auto">
        <header className="flex flex-col gap-1 px-7 pt-6 pb-5">
          <p className="text-xs font-semibold tracking-wide text-muted uppercase">{tr(procedure.title)}</p>
          <h1 ref={heading} tabIndex={-1} className="text-2xl font-semibold tracking-tight outline-none">
            {tr(procedure.question)}
          </h1>
          <p className="max-w-2xl text-muted">{tr(procedure.about)}</p>
        </header>

        <div className="grid gap-x-10 gap-y-8 px-7 pb-8 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
          {procedure.slots.length > 0 && (
            <section aria-labelledby="slots-heading" className="flex flex-col gap-5">
              <h2 id="slots-heading" className="border-b border-divider pb-2 text-sm font-semibold tracking-wide text-muted uppercase">
                {t('Variables')}
              </h2>
              {procedure.slots.filter((slot) => slotShown(slot, slots)).map((slot) => (
                <SlotPicker key={slot.id} slot={slot} variables={offeredTo(slot, slots, variables)} sets={file?.sets} elsewhere={slot.among ? [] : Object.entries(slots).flatMap(([id, names]) => (id === slot.id ? [] : names))} counting={COUNTING.has(procedure.id)} chosen={slots[slot.id] ?? []} onChange={(names) => setSlots((s) => stillThere(procedure, { ...s, [slot.id]: names }))} />
              ))}
              <SpecWarnings
                procedure={procedure.id}
                slots={slots}
                onBecomes={(was, now) => setSlots((s) => Object.fromEntries(Object.entries(s).map(([id, names]) => [id, names.map((n) => (n === was ? now : n))])))}
              />
            </section>
          )}
          {visible.length > 0 && (
            <section aria-labelledby="options-heading" className="flex flex-col gap-4">
              <h2 id="options-heading" className="border-b border-divider pb-2 text-sm font-semibold tracking-wide text-muted uppercase">
                {t('Options')}
              </h2>
              {visible.map((option) => {
                if (option.type === 'targets')
                  return (
                    <TargetsField
                      key={option.id}
                      option={option}
                      value={options[option.id] ?? null}
                      vars={slots[option.of ?? ''] ?? []}
                      crossed={crossed(option, slots, options)}
                      start={slots[option.start_from ?? '']?.[0] ?? null}
                      onChange={(v) => setOptions((o) => ({ ...o, [option.id]: v }))}
                    />
                  );
                if (option.type === 'groups')
                  return (
                    <GroupsField
                      key={option.id}
                      option={option}
                      value={options[option.id] ?? null}
                      vars={slots[option.of ?? ''] ?? []}
                      onChange={(v, removed) =>
                        setOptions((o) => {
                          // The paths to and from the factors keep to them.
                          const paths = procedure.options.filter((x) => x.type === 'paths' && x.with === option.id);
                          const kept = paths.map((x) => {
                            const held = heldPaths(o[x.id], thingsOf(procedure, x, slots, o));
                            return [x.id, removed === undefined ? held : withoutFactor(held, removed)] as const;
                          });
                          return { ...o, [option.id]: v, ...Object.fromEntries(kept) };
                        })
                      }
                    />
                  );
                if (option.type === 'paths')
                  return <PathsField key={option.id} option={option} value={options[option.id] ?? null} things={thingsOf(procedure, option, slots, options)} onChange={(v) => setOptions((o) => ({ ...o, [option.id]: v }))} />;
                const levelsName = option.levels_of ? slots[option.levels_of]?.[0] : undefined;
                return (
                  <OptionField
                    key={option.id}
                    option={option}
                    value={options[option.id] ?? null}
                    onChange={(v) => setOptions((o) => ({ ...o, [option.id]: v }))}
                    levels={levelsName ? variables.find((v) => v.name === levelsName) : undefined}
                  />
                );
              })}
            </section>
          )}
        </div>
        {procedure.plugin && (
          <div className="px-7 pb-6">
            <Notice tone="info" title={t('From the plugin {name} {version} by {author}', { name: procedure.plugin.name, version: procedure.plugin.version, author: procedure.plugin.author })}>
              {t('Tally has not checked its figures. It sees the variables you choose here, with the weight if it uses one and the name of each group if the file is split.')}
            </Notice>
            {noRoom && (
              <Notice tone="warning" title={t('This needs Python for plugins')} className="mt-3">
                <p>{t('It is a separate download, made once, and is checked before it is installed.')}</p>
                <Button className="mt-2" onClick={() => window.dispatchEvent(new CustomEvent('tally:preferences', { detail: 'pref-plugins' }))}>
                  {t('Open Preferences at Plugins')}
                </Button>
              </Notice>
            )}
          </div>
        )}
        <PreviewPanel preview={preview} />
        {procedure.weights !== 'none' && file?.weight && (
          <div className="px-7 pb-6">
            <Notice tone="info" title={procedure.weights === 'survey' ? t('Weighted by {weight}', { weight: file.weight }) : t('{weight} is not used here', { weight: file.weight })}>
              {procedure.weights === 'survey' ? t('Counts, percentages and estimates use the weight.') : t('This analysis treats every case the same.')}
            </Notice>
          </div>
        )}
      </div>

      <footer data-toasts-clear className="flex flex-wrap items-center justify-end gap-x-4 gap-y-2 border-t border-divider bg-canvas/60 px-7 py-3">
        {/* The key makes a second press say it again. */}
        <p key={needs ? asked : 0} id={status} className={cx('mr-auto text-sm', needs && asked ? 'font-medium text-danger' : 'text-muted')} role={needs && asked ? 'alert' : 'status'}>
          {needs ?? (cannotReplay ? t('There is no recorded answer for this analysis. It runs once the engine is connected.') : t('Ready to run.'))}
        </p>
        <Button
          variant="quiet"
          onClick={() => {
            setSlots({});
            setOptions(defaults(procedure));
          }}
        >
          {t('Reset')}
        </Button>
        {mode === 'expert' && (
          <Presets
            procedure={procedure}
            options={options}
            onUse={(kept, name) => {
              setOptions({ ...defaults(procedure), ...known(procedure, kept) });
              say(t('Using the preset “{name}”.', { name }));
            }}
          />
        )}
        {running && cancelRun && (
          <Button type="button" aria-keyshortcuts="Escape" onClick={cancelRun}>
            {t('Cancel')}
          </Button>
        )}
        <Button variant="primary" type="submit" onClick={(e) => hintAfterClick('run', e)} aria-disabled={needs !== null || running || undefined} aria-describedby={needs ? status : undefined} aria-keyshortcuts={`${modKey === '⌘' ? 'Meta' : 'Control'}+Enter`}>
          <Icon name="run" />
          {running ? t('Running…') : t('Run {analysis}', { analysis: tr(procedure.title) })}
        </Button>
      </footer>
    </form>
  );
}

/** A preset's options that this analysis still has: the engine's catalogue may have changed since it was saved. */
function known(procedure: Procedure, options: Record<string, OptionValue> | undefined): Record<string, OptionValue> {
  if (!options) return {};
  const ids = new Set(procedure.options.map((o) => o.id));
  return structuredClone(Object.fromEntries(Object.entries(options).filter(([id]) => ids.has(id))));
}
