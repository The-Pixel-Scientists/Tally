// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Find anything: a workspace, an analysis, a variable or an action, by typing
// part of its name. Ctrl+K, or Cmd+K on a Mac, opens it from anywhere. It is
// a dialog with a combobox and a list: the arrow keys move, Enter chooses and
// Escape closes.

import { Dialog } from 'radix-ui';
import { useId, useLayoutEffect, useMemo, useRef, useState } from 'react';

import { cx } from '../fairfold/cx.ts';
import { setSchemeChoice } from '../fairfold/scheme/colourScheme.ts';
import { ALSO_CALLED, inAPlugin } from '../analyse/alsoCalled.ts';
import { useStore } from '../app/store.tsx';
import { CHANGES, OWN } from '../data/changes.ts';
import { Icon, Kbd, MeasureIcon } from '../ui/icons.tsx';
import type { IconName } from '../ui/icons.tsx';
import type { Measure } from '../engine/types.ts';
import { plural, t, tr, useLanguage } from '../i18n/index.ts';

interface Command {
  id: string;
  group: string;
  title: string;
  detail?: string;
  icon?: IconName;
  measure?: Measure;
  type?: string;
  /** Extra words it answers to. */
  words?: string;
  run: () => void;
}

/** A simple score: every typed word must start a word in the text, or appear in it. */
const plain = (s: string) => s.toLowerCase().replace(/[-_]+/g, ' ').replace(/\s+/g, ' ').trim();

export function score(text: string, query: string): number {
  const q = plain(query);
  if (!q) return 1;
  const words = plain(text);
  // The whole phrase, as typed, counts for most.
  let total = words.startsWith(q) ? 12 : words.includes(q) ? 8 : 0;
  for (const part of q.split(/\s+/)) {
    const at = words.indexOf(part);
    if (at === -1) return 0;
    total += at === 0 ? 3 : /\W/.test(words.charAt(at - 1)) ? 2 : 1;
  }
  return total;
}

export function CommandPalette({ open, onOpenChange, onOpenFile, onRemoved, onShortcuts, onPreferences }: { open: boolean; onOpenChange: (open: boolean) => void; onOpenFile: () => void; onRemoved: () => void; onShortcuts: () => void; onPreferences: () => void }) {
  const { catalogue, file, setWorkspace, chooseProcedure, results, openSample, startEmpty, setWantedChange, removedFiles } = useStore();
  const language = useLanguage();
  const [query, setQuery] = useState('');
  const [active, setActive] = useState(0);
  const listId = useId();
  const list = useRef<HTMLUListElement>(null);
  // Where focus was before the palette opened, to go back to when it closes
  // without a choice (#278). A layout effect runs before the dialog takes focus.
  const opener = useRef<Element | null>(null);
  const chosen = useRef(false);
  useLayoutEffect(() => {
    if (!open) return;
    opener.current = document.activeElement;
    chosen.current = false;
  }, [open]);

  const commands = useMemo<Command[]>(() => {
    const go: Command[] = [
      { id: 'go-data', group: t('Go to'), title: t('Data'), detail: t('Cases, variables and the data check'), icon: 'data', run: () => setWorkspace('data') },
      { id: 'go-analyse', group: t('Go to'), title: t('Analyse'), detail: t('Choose an analysis'), icon: 'analyse', run: () => setWorkspace('analyse') },
      { id: 'go-report', group: t('Go to'), title: t('Report'), detail: plural(results.length, '{n} kept result', '{n} kept results'), icon: 'report', run: () => setWorkspace('report') },
    ];
    const actions: Command[] = [
      { id: 'open', group: t('Actions'), title: t('Open a file…'), detail: t('CSV, SPSS, Stata, SAS, R, Excel, Parquet, SQLite or a Fairfold snapshot'), icon: 'open', words: t('import upload load'), run: onOpenFile },
      { id: 'new-file', group: t('Actions'), title: t('Start an empty file'), detail: t('To type or paste answers into'), icon: 'plus', words: t('new blank enter type data'), run: () => void startEmpty() },
      { id: 'sample', group: t('Actions'), title: t('Open the sample survey'), detail: t('600 made-up respondents, to try things on'), icon: 'open', words: t('example demo try data'), run: () => void openSample() },
      ...(removedFiles.files.length > 0 ? [{ id: 'removed', group: t('Actions'), title: t('Bring back a removed file…'), icon: 'open' as const, words: t('deleted restore undelete recover bin trash'), run: onRemoved }] : []),
      { id: 'preferences', group: t('Actions'), title: t('Preferences…'), detail: t('Basic or Expert, and the appearance'), icon: 'chevron', words: t('settings options basic expert mode guide'), run: onPreferences },
      { id: 'shortcuts', group: t('Actions'), title: t('Show keyboard shortcuts'), icon: 'chevron', words: t('keys help'), run: onShortcuts },
      { id: 'scheme-dark', group: t('Actions'), title: t('Use the dark appearance'), icon: 'chevron', words: t('theme night'), run: () => setSchemeChoice('dark') },
      { id: 'scheme-light', group: t('Actions'), title: t('Use the light appearance'), icon: 'chevron', words: t('theme day'), run: () => setSchemeChoice('light') },
      { id: 'scheme-device', group: t('Actions'), title: t("Follow the device's appearance"), icon: 'chevron', words: t('theme system'), run: () => setSchemeChoice('device') },
    ];
    const families = new Map(catalogue?.families.map((f) => [f.id, f.label]));
    const analyses: Command[] = (catalogue?.procedures ?? []).map((p) => ({
      id: `p-${p.id}`,
      group: t('Analyses'),
      title: tr(p.title),
      detail: tr(p.question),
      icon: 'analyse',
      // Its English name finds it too: that is how many people learnt it.
      words: [families.get(p.family) ?? '', p.about, ALSO_CALLED[p.id] ?? ''].map((x) => tr(x)).concat(p.title, p.question).join(' '),
      run: () => chooseProcedure(p.id),
    }));
    // The changes to the data, each by its name in the Change menu.
    const changes: Command[] = (file ? [...CHANGES.map((c) => ({ title: c.title, about: c.about })), ...Object.values(OWN).map((title) => ({ title, about: '' }))] : []).map(({ title, about }) => ({
      id: `c-${title}`,
      group: t('Change the data'),
      title: `${tr(title)}…`,
      detail: tr(about) || undefined,
      icon: 'edit',
      words: title,
      run: () => {
        setWorkspace('data');
        setWantedChange(title);
      },
    }));
    const variables: Command[] = (file?.variables ?? []).map((v) => ({
      id: `v-${v.name}`,
      group: t('Variables'),
      title: v.name,
      detail: v.label || undefined,
      measure: v.measure,
      type: v.type,
      run: () => setWorkspace('data'),
    }));
    return [...go, ...actions, ...changes, ...analyses, ...variables];
  }, [catalogue, file, results.length, setWorkspace, chooseProcedure, onOpenFile, onRemoved, onShortcuts, onPreferences, openSample, startEmpty, setWantedChange, removedFiles, language]);

  const shown = useMemo(() => {
    if (!query.trim()) return commands.filter((c) => !/^[vc]-/.test(c.id)).slice(0, 14);
    return commands
      .map((c) => ({ c, s: score(c.title, query) * 3 + score(`${c.title} ${c.detail ?? ''} ${c.words ?? ''}`, query) }))
      .filter((x) => x.s > 0)
      .sort((a, b) => b.s - a.s)
      .slice(0, 30)
      .map((x) => x.c);
  }, [commands, query]);

  const choose = (c: Command | undefined) => {
    if (!c) return;
    // Closing from here bypasses the dialog's own close, so the search starts empty next time here too.
    setQuery('');
    setActive(0);
    chosen.current = true;
    onOpenChange(false);
    c.run();
  };

  const moveTo = (i: number) => {
    setActive(i);
    list.current?.querySelector(`[data-index="${i}"]`)?.scrollIntoView({ block: 'nearest' });
  };

  let lastGroup = '';

  return (
    <Dialog.Root
      open={open}
      onOpenChange={(next) => {
        onOpenChange(next);
        if (!next) {
          setQuery('');
          setActive(0);
        }
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 animate-fade data-[state=closed]:animate-none bg-[rgb(10_11_13/0.35)]" />
        <Dialog.Content
          aria-describedby={undefined}
          onCloseAutoFocus={(event) => {
            // A command puts focus where it leads; otherwise focus goes back where it was.
            if (chosen.current || !(opener.current instanceof HTMLElement) || !opener.current.isConnected || opener.current === document.body) return;
            event.preventDefault();
            opener.current.focus();
          }}
          className="fixed top-[14vh] left-1/2 z-50 flex max-h-[68vh] w-[min(40rem,calc(100%-2rem))] -translate-x-1/2 animate-rise flex-col data-[state=closed]:animate-none overflow-hidden rounded-lg border border-divider bg-surface shadow-(--shadow-overlay)">
          <Dialog.Title className="sr-only">{t('Find anything')}</Dialog.Title>
          <div className="flex items-center gap-3 border-b border-divider px-4">
            <Icon name="search" className="size-5 text-muted" />
            {/* The dialog puts the keyboard here, as its first control. With autoFocus it would get here before the dialog keeps
                watch, and what another dialog does as it goes could take it away again, and the typing with it. */}
            <input
              role="combobox"
              aria-expanded="true"
              aria-controls={listId}
              aria-activedescendant={shown[active] ? `${listId}-${shown[active].id}` : undefined}
              aria-label={t('Find a workspace, analysis, variable or action')}
              placeholder={t('Find a workspace, analysis, variable or action')}
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setActive(0);
              }}
              onKeyDown={(e) => {
                if (e.key === 'ArrowDown') {
                  e.preventDefault();
                  moveTo(Math.min(shown.length - 1, active + 1));
                } else if (e.key === 'ArrowUp') {
                  e.preventDefault();
                  moveTo(Math.max(0, active - 1));
                } else if (e.key === 'Enter') {
                  e.preventDefault();
                  choose(shown[active]);
                }
              }}
              className="min-h-14 min-w-0 flex-1 bg-transparent text-lg outline-none placeholder:text-muted"
            />
            <Kbd>Esc</Kbd>
          </div>
          <ul ref={list} id={listId} role="listbox" aria-label={t('Matches')} className="min-h-0 flex-1 overflow-y-auto p-2">
            {shown.map((c, i) => {
              const heading = c.group !== lastGroup;
              lastGroup = c.group;
              return (
                <li key={c.id} role="presentation">
                  {heading && (
                    <p role="presentation" className="px-3 pt-2.5 pb-1 text-xs font-semibold tracking-wide text-muted uppercase">
                      {c.group}
                    </p>
                  )}
                  <div
                    id={`${listId}-${c.id}`}
                    role="option"
                    aria-selected={i === active}
                    data-index={i}
                    onMouseMove={() => i !== active && setActive(i)}
                    onClick={() => choose(c)}
                    className={cx('flex cursor-pointer items-center gap-3 rounded-md px-3 py-2', i === active && 'bg-accent-soft')}
                  >
                    {c.measure ? <MeasureIcon measure={c.measure} type={c.type} /> : c.icon ? <Icon name={c.icon} className="text-muted" /> : null}
                    <span className="font-medium whitespace-nowrap">{c.title}</span>
                    {c.detail && <span className="truncate text-sm text-muted">{c.detail}</span>}
                    {i === active && <Icon name="chevron" className="ml-auto text-muted" />}
                  </div>
                </li>
              );
            })}
            {shown.length === 0 && <li className="px-3 py-8 text-center break-words text-muted">{inAPlugin(query) ?? t('Nothing matches “{query}”.', { query })}</li>}
          </ul>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
