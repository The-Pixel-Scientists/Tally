// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Open-text answers sorted into categories by hand. Answers written alike are
// one line, sorted once for everyone who gave them. Tick some and choose a
// category, or go down the list with the arrow keys and press its number.
//
// The sorting belongs to the file only once it is saved, as one change. Until
// then it is in sortDrafts.ts.

import { useEffect, useId, useRef, useState } from 'react';
import type { FormEvent, KeyboardEvent } from 'react';

import { useStore } from '../app/store.tsx';
import type { DataFile, OpenAnswer, OpenAnswers } from '../engine/types.ts';
import { Button } from '../fairfold/Button.tsx';
import { cx } from '../fairfold/cx.ts';
import { Icon } from '../ui/icons.tsx';
import { locale, plural, t } from '../i18n/index.ts';
import { draftOf, keepDraft, lastQuestion } from './sortDrafts.ts';
import type { Category, Draft, Sorted } from './sortDrafts.ts';

const DRAWN = 200; // answers drawn at first, and with each "Show more"
const input = 'min-h-control rounded-md border border-edge bg-surface px-2.5 text-sm font-normal';

function start(look: OpenAnswers, file: DataFile): Draft {
  const taken = new Set([...file.variables, ...look.sortings.map((s) => ({ name: s.into }))].map((v) => v.name.toLowerCase()));
  let name = `${look.var.slice(0, 50)}_sorted`;
  for (let n = 2; taken.has(name.toLowerCase()); n++) name = `${look.var.slice(0, 50)}_sorted${n}`;
  const base = { many: look.many, categories: look.categories, sorted: Object.fromEntries(look.answers.filter((a) => a.codes.length > 0).map((a) => [a.key, a.codes])) };
  return {
    look,
    name: look.into ?? name,
    ...base,
    base,
    before: [],
    changed: false,
  };
}

/** Whether the file holds this sorting as it was saved. */
function asSaved(look: OpenAnswers, base: Draft['base']) {
  if (!base || look.many !== base.many || JSON.stringify(look.categories) !== JSON.stringify(base.categories)) return false;
  const codes = (some: number[] = []) => [...some].sort((a, b) => a - b).join();
  return look.answers.every((a) => codes(a.codes) === codes(base.sorted[a.key]));
}

export function SortAnswers({ file, onClose }: { file: DataFile; onClose: () => void }) {
  const { engine } = useStore();
  const id = useId();
  const questions = file.variables.filter((v) => v.type === 'text');
  const [question, setQuestion] = useState(() => {
    const last = lastQuestion.get(file.id);
    return questions.some((v) => v.name === last) ? last! : questions.length === 1 ? questions[0]!.name : '';
  });
  const at = `${file.id} ${question}`;
  const [draft, setDraft] = useState<{ at: string; is: Draft } | null>(() => {
    const kept = draftOf(file.id, question);
    return kept ? { at, is: kept } : null;
  });
  const [problem, setProblem] = useState<string | null>(null);
  const asked = useRef(0);
  const current = draft?.at === at ? draft.is : null;

  function keep(next: Draft) {
    keepDraft(file.id, question, next);
    setDraft({ at, is: next });
  }

  /** The answers as the file has them now. Work not saved yet stays; the rest is as the file has it. */
  async function read(name: string, choose?: string) {
    if (!engine) return;
    const turn = ++asked.current;
    const place = `${file.id} ${name}`;
    setProblem(null);
    try {
      const plain = await engine.answers(file.id, { var: name });
      const kept = choose === undefined ? draftOf(file.id, name) : undefined;
      const wanted = choose ?? (kept ? kept.look.into : plain.sortings.at(-1)?.into) ?? '';
      const there = plain.sortings.some((s) => s.into === wanted);
      const look = there ? await engine.answers(file.id, { var: name, into: wanted }) : plain;
      if (turn !== asked.current) return;
      const now = draftOf(file.id, name);
      // Undoing a save is not a wish to lose the work: it stays here, to be saved again.
      const taken = now !== undefined && ((now.undone && !asSaved(look, now.base)) || (now.look.into !== null && !there));
      const next = now && choose === undefined && (now.changed || (now.undone && taken)) ? { ...now, look, changed: true, undone: false, ...(taken ? { base: null } : {}) } : start(look, file);
      keepDraft(file.id, name, next);
      setDraft({ at: place, is: next });
    } catch (e) {
      if (turn === asked.current) setProblem(e instanceof Error ? e.message : String(e));
    }
  }

  /** Saved: what was sent is now the file's. Anything moved meanwhile is still to be saved. */
  function saved(sent: Draft, into: string) {
    const now = draftOf(file.id, question);
    if (!now) return;
    keep({ ...now, look: { ...now.look, into }, base: { many: sent.many, categories: sent.categories, sorted: sent.sorted }, changed: now.sorted !== sent.sorted || now.categories !== sent.categories || now.many !== sent.many });
    void read(question);
  }

  // Read again whenever the file changes: cases may have been added, or a save undone.
  useEffect(() => {
    const last = lastQuestion.get(file.id);
    if (question && last && last !== question && !questions.some((v) => v.name === question)) return setQuestion(last); // renamed
    if (!question) return;
    lastQuestion.set(file.id, question);
    const kept = draftOf(file.id, question);
    if (kept) setDraft({ at, is: kept });
    void read(question);
  }, [at, engine, file]);

  if (questions.length === 0)
    return (
      <div className="flex flex-1 flex-col items-center justify-center gap-2 p-10 text-center">
        <h2 className="text-lg font-semibold">{t('No text to sort')}</h2>
        <p className="max-w-sm text-muted">{t('No variable in this file holds answers in people’s own words.')}</p>
        <Button onClick={onClose}>{t('Close')}</Button>
      </div>
    );

  return (
    // Measured by its own width and in the size of its text, not by the window's: with the largest text a small window
    // stacks the two halves, and one too short for both scrolls as a whole. The bar at the foot is always in view (#389).
    <div className="@container flex min-h-0 flex-1 scroll-pb-16 flex-col overflow-y-auto">
      <div className="flex flex-wrap items-end gap-x-3.5 gap-y-3 border-b border-divider px-7 py-3">
        <label className="grid gap-1 text-sm font-semibold">
          {t('Answers to')}
          <select value={question} onChange={(e) => setQuestion(e.target.value)} className={cx(input, 'max-w-64')}>
            <option value="">{t('Choose a question')}</option>
            {questions.map((v) => (
              <option key={v.name} value={v.name}>
                {v.label || v.name}
              </option>
            ))}
          </select>
        </label>
        {current && current.look.sortings.length > 0 && (
          <label className="grid gap-1 text-sm font-semibold">
            {t('Sorting')}
            <select value={current.look.into ?? ''} onChange={(e) => void read(question, e.target.value)} disabled={current.changed} className={cx(input, 'max-w-56')} aria-describedby={current.changed ? `${id}-unsaved` : undefined}>
              {current.look.sortings.map((s) => (
                <option key={s.into} value={s.into}>
                  {s.into}
                </option>
              ))}
              <option value="">{t('A new one')}</option>
            </select>
          </label>
        )}
        {current && <Settings draft={current} keep={keep} />}
        <div className="ml-auto flex items-center gap-2">
          <Button onClick={onClose}>{t('Close')}</Button>
          {current && <Save draft={current} question={question} onSaved={saved} />}
        </div>
      </div>
      {problem && <p className="m-7 rounded-md bg-warning-soft px-3 py-2 text-sm">{problem}</p>}
      {!question && <p className="px-7 py-6 text-muted">{t('Choose a question that people answered in their own words, and sort what they said into categories you can count.')}</p>}
      {question && !current && !problem && <p className="px-7 py-6 text-muted">{t('Reading the answers…')}</p>}
      {current && current.look.behind > 0 && (
        <p className="border-b border-divider bg-warning-soft px-7 py-2 text-sm">
          {plural(current.look.behind, '{n} case was added after this was saved, and is not in the sorting. Save to put it in.', '{n} cases were added after this was saved, and are not in the sorting. Save to put them in.')}
        </p>
      )}
      {current && <Board key={`${at} ${current.look.into ?? ''}`} draft={current} keep={keep} unsavedId={`${id}-unsaved`} />}
    </div>
  );
}

function Settings({ draft, keep }: { draft: Draft; keep: (d: Draft) => void }) {
  return (
    <>
      {draft.look.into === null && (
        <label className="grid gap-1 text-sm font-semibold">
          {t('Save as')}
          <input value={draft.name} onChange={(e) => keep({ ...draft, name: e.target.value, changed: true })} spellCheck={false} className={cx(input, 'w-44')} />
        </label>
      )}
      <label className="grid gap-1 text-sm font-semibold">
        {t('Each answer goes in')}
        <select value={draft.many ? 'many' : 'one'} onChange={(e) => keep({ ...draft, many: e.target.value === 'many', changed: true })} className={input}>
          <option value="one">{t('One category')}</option>
          <option value="many">{t('As many as fit')}</option>
        </select>
      </label>
    </>
  );
}

function Save({ draft, question, onSaved }: { draft: Draft; question: string; onSaved: (sent: Draft, into: string) => void }) {
  const { transform } = useStore();
  const [saving, setSaving] = useState(false);
  const ready = (draft.changed || draft.look.behind > 0) && draft.categories.length > 0;
  async function save() {
    if (!ready || saving) return;
    setSaving(true);
    const name = draft.name.trim();
    const ok = await transform({ op: 'sort_answers', var: question, into: name, new: draft.look.into === null, many: draft.many, categories: draft.categories, answers: draft.sorted });
    setSaving(false);
    if (ok) onSaved(draft, name);
  }
  return (
    <Button variant="primary" onClick={() => void save()} aria-disabled={!ready || saving || undefined}>
      {saving ? t('Saving…') : t('Save')}
    </Button>
  );
}

function Board({ draft, keep, unsavedId }: { draft: Draft; keep: (d: Draft) => void; unsavedId: string }) {
  const id = useId();
  const { look, categories, sorted, many } = draft;
  const [search, setSearch] = useState('');
  const [show, setShow] = useState<'all' | 'waiting' | 'several' | number>(() => (look.answers.length > 0 && look.answers.every((a) => sorted[a.key]?.length) ? 'all' : 'waiting'));
  const [ticked, setTicked] = useState<ReadonlySet<string>>(new Set());
  const [most, setMost] = useState(DRAWN);
  const [said, setSaid] = useState('');
  const list = useRef<HTMLUListElement>(null);
  const focusNext = useRef<number | null>(null);
  const kinds = useRef<HTMLElement>(null);
  const focusKind = useRef<number | null>(null);
  const showing = useRef<HTMLSelectElement>(null);

  const words = search.toLocaleLowerCase().split(/\s+/).filter(Boolean);
  const found = look.answers.filter((a) => {
    const codes = sorted[a.key] ?? [];
    if (show === 'waiting' ? codes.length > 0 : show === 'several' ? codes.length < 2 : show !== 'all' && !codes.includes(show)) return false;
    const text = a.text.toLocaleLowerCase();
    return words.every((w) => text.includes(w));
  });
  const chosen = found.filter((a) => ticked.has(a.key));
  const waiting = look.answers.filter((a) => !sorted[a.key]?.length);
  const waitingCases = waiting.reduce((n, a) => n + a.cases, 0);
  const several = look.answers.filter((a) => (sorted[a.key]?.length ?? 0) > 1).length;
  const casesIn = (code: number) => look.answers.reduce((n, a) => n + (sorted[a.key]?.includes(code) ? a.cases : 0), 0);

  // What was pressed can go with what it did: a sorted answer leaves the list of those not sorted, and the button
  // that takes an answer out goes with it. The keyboard's place then goes to what is next to it, never to the page.
  useEffect(() => {
    if (focusNext.current === null) return;
    const boxes = list.current?.querySelectorAll<HTMLInputElement>('input[type=checkbox]');
    (boxes?.length ? boxes[Math.min(focusNext.current, boxes.length - 1)] : showing.current)?.focus();
    focusNext.current = null;
  });
  useEffect(() => {
    if (focusKind.current === null) return;
    const rows = kinds.current?.querySelectorAll<HTMLElement>('[data-category]');
    (rows?.length ? rows[Math.min(focusKind.current, rows.length - 1)] : kinds.current?.querySelector<HTMLElement>('form input'))?.focus();
    focusKind.current = null;
  });

  function change(next: { categories?: Category[]; sorted?: Sorted }, words: string) {
    keep({ ...draft, ...next, before: [...draft.before.slice(-49), { many, categories, sorted }], changed: true });
    setSaid(words);
  }

  function put(answers: OpenAnswer[], c: Category) {
    if (answers.length === 0) return;
    const next = { ...sorted };
    for (const a of answers) next[a.key] = many ? [...new Set([...(next[a.key] ?? []), c.code])] : [c.code];
    setTicked(new Set());
    change({ sorted: next }, plural(answers.length, '{n} answer put in {category}.', '{n} answers put in {category}.', { category: c.label }));
  }

  function takeOut(a: OpenAnswer, c: Category) {
    focusNext.current = found.indexOf(a);
    const left = (sorted[a.key] ?? []).filter((x) => x !== c.code);
    const next = { ...sorted, [a.key]: left };
    if (left.length === 0) delete next[a.key];
    change({ sorted: next }, t('Taken out of {category}.', { category: c.label }));
  }

  function remove(c: Category) {
    const next = Object.fromEntries(Object.entries(sorted).map(([k, codes]) => [k, codes.filter((x) => x !== c.code)] as const).filter(([, codes]) => codes.length > 0));
    if (show === c.code) setShow('waiting');
    focusKind.current = categories.indexOf(c);
    change({ categories: categories.filter((x) => x.code !== c.code), sorted: next }, t('{category} removed. Its answers are to be sorted again.', { category: c.label }));
  }

  function takeBack() {
    const last = draft.before.at(-1);
    if (!last) return;
    const asSaved = last.sorted === draft.base?.sorted && last.categories === draft.base.categories && many === draft.base.many;
    keep({ ...draft, categories: last.categories, sorted: last.sorted, before: draft.before.slice(0, -1), changed: !asSaved });
    setSaid(t('Taken back.'));
  }

  function onKey(event: KeyboardEvent<HTMLUListElement>) {
    if (event.ctrlKey || event.metaKey || event.altKey || !(event.target instanceof HTMLInputElement)) return;
    const boxes = [...(list.current?.querySelectorAll<HTMLInputElement>('input[type=checkbox]') ?? [])];
    const at = boxes.indexOf(event.target);
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault();
      boxes[at + (event.key === 'ArrowDown' ? 1 : -1)]?.focus();
      return;
    }
    const c = /^[1-9]$/.test(event.key) ? categories[Number(event.key) - 1] : undefined;
    const here = found[at];
    if (!c || !here) return;
    event.preventDefault();
    const some = chosen.length > 0 ? chosen : [here];
    // Those sorted from above it leave the list too, unless they stay in view.
    focusNext.current = show === 'waiting' ? at - found.slice(0, at).filter((a) => some.includes(a)).length : Math.min(at + (chosen.length > 0 ? 0 : 1), found.length - 1);
    put(some, c);
  }

  /** The same keys on the box that ticks every answer shown: for those ticked, or a word on why nothing moved (#390). */
  function onAllKey(event: KeyboardEvent<HTMLInputElement>) {
    const c = /^[1-9]$/.test(event.key) && !event.ctrlKey && !event.metaKey && !event.altKey ? categories[Number(event.key) - 1] : undefined;
    if (!c) return;
    event.preventDefault();
    if (chosen.length === 0) return setSaid(t('Nothing is ticked yet. Tick answers first, then press {n}.', { n: event.key }));
    // With none left to show the box cannot hold the keyboard, so the Show list takes it.
    if (show === 'waiting' && chosen.length === found.length) focusNext.current = 0;
    put(chosen, c);
  }

  const toggle = (key: string) =>
    setTicked((was) => {
      const next = new Set(was);
      if (!next.delete(key)) next.add(key);
      return next;
    });
  const all = found.length > 0 && chosen.length === found.length;

  return (
    <div className="flex flex-1 flex-col @2xl:min-h-88">
      <div className="grid flex-1 @2xl:min-h-0 @2xl:grid-cols-[minmax(0,1fr)_18rem] @2xl:grid-rows-[minmax(0,1fr)]">
      <section aria-labelledby={`${id}-answers`} className="flex min-h-0 min-w-0 flex-col border-divider @max-2xl:border-b @2xl:border-r">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2 px-7 py-2.5">
          <h2 id={`${id}-answers`} className="sr-only">
            {t('Answers')}
          </h2>
          <label className="min-w-36 flex-1 text-sm">
            <span className="sr-only">{t('Find')}</span>
            <input type="search" value={search} onChange={(e) => (setSearch(e.target.value), setMost(DRAWN))} placeholder={t('Find a word')} className={cx(input, 'w-full')} />
          </label>
          <label className="min-w-0 text-sm">
            <span className="sr-only">{t('Show')}</span>
            <select ref={showing} value={String(show)} onChange={(e) => (setShow(/^\d+$/.test(e.target.value) ? Number(e.target.value) : (e.target.value as 'all' | 'waiting' | 'several')), setMost(DRAWN))} className={cx(input, 'max-w-48')}>
              <option value="waiting">{t('Not sorted yet')}</option>
              <option value="all">{t('Every answer')}</option>
              {several > 0 && <option value="several">{t('In more than one')}</option>}
              {categories.map((c) => (
                <option key={c.code} value={c.code}>
                  {c.label}
                </option>
              ))}
            </select>
          </label>
        </div>
        <div className="flex min-h-control items-center gap-3 border-y border-divider bg-sunken px-7 text-sm">
          <label className="flex cursor-pointer items-center gap-2.5">
            <input type="checkbox" onKeyDown={onAllKey} checked={all} disabled={found.length === 0} onChange={() => setTicked(all ? new Set() : new Set(found.map((a) => a.key)))} className="size-4 accent-(--color-accent)" />
            {plural(found.length, 'The {n} answer shown', 'All {n} answers shown')}
          </label>
          <span className="ml-auto text-muted">{chosen.length > 0 ? plural(chosen.length, '{n} ticked', '{n} ticked') : ''}</span>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto @max-2xl:max-h-96">
          {found.length === 0 && (
            <p className="px-7 py-6 text-muted">{words.length > 0 ? t('No answer here has those words.') : show === 'waiting' ? t('Every answer is sorted.') : t('No answer is in this category yet.')}</p>
          )}
          <ul ref={list} onKeyDown={onKey} aria-labelledby={`${id}-answers`} className="divide-y divide-divider">
            {found.slice(0, most).map((a) => (
              <li key={a.key} className="flex items-start gap-3 px-7 py-2 text-sm has-focus-visible:bg-sunken">
                <label className="flex min-w-0 flex-1 cursor-pointer items-start gap-2.5">
                  <input type="checkbox" checked={ticked.has(a.key)} onChange={() => toggle(a.key)} className="mt-0.5 size-4 shrink-0 accent-(--color-accent)" />
                  <span className="min-w-0 wrap-anywhere">{a.text}</span>
                  <span className="mt-0.5 ml-auto shrink-0 text-xs text-muted tabular-nums">{plural(a.cases, '{n} case', '{n} cases')}</span>
                </label>
                <span className="flex max-w-1/2 shrink-0 flex-wrap justify-end gap-1 empty:hidden">
                  {categories
                    .filter((c) => sorted[a.key]?.includes(c.code))
                    .map((c) => (
                      <span key={c.code} className="inline-flex max-w-44 shrink-0 items-center gap-1 rounded-full bg-info-soft py-0.5 pr-1 pl-2 text-xs font-medium text-info">
                        <span className="truncate">{c.label}</span>
                        <button type="button" onClick={() => takeOut(a, c)} aria-label={t('Take “{answer}” out of {category}', { answer: a.text.slice(0, 60), category: c.label })} className="inline-flex size-5 items-center justify-center rounded-full hover:bg-info/15">
                          <Icon name="close" className="size-3" />
                        </button>
                      </span>
                    ))}
                </span>
              </li>
            ))}
          </ul>
          {found.length > most && (
            <div className="px-7 py-3">
              <Button onClick={() => ((focusNext.current = most), setMost(most + DRAWN))}>{t('Show more ({shown} of {all})', { shown: most.toLocaleString(locale()), all: found.length.toLocaleString(locale()) })}</Button>
            </div>
          )}
        </div>
      </section>
      <section ref={kinds} aria-labelledby={`${id}-categories`} className="flex min-h-0 min-w-0 flex-col gap-3 px-5 py-3 @2xl:overflow-y-auto">
        <h2 id={`${id}-categories`} className="font-semibold">
          {t('Categories')}
        </h2>
        <p className="-mt-2 text-xs text-muted">
          {categories.length === 0 ? t('Make a category for each kind of answer, then put the answers in it.') : t('Tick answers and choose a category. From the list, the keys 1 to 9 do the same.')}
        </p>
        <ol className="grid gap-1.5">
          {categories.map((c, i) => (
            <CategoryRow
              key={c.code}
              category={c}
              digit={i < 9 ? i + 1 : null}
              cases={casesIn(c.code)}
              ticked={chosen.length}
              onPut={() => put(chosen, c)}
              onRename={(label) => change({ categories: categories.map((x) => (x.code === c.code ? { ...x, label } : x)) }, t('Renamed {category}.', { category: label }))}
              onRemove={() => remove(c)}
            />
          ))}
        </ol>
        <NewCategory
          taken={categories.map((c) => c.label.toLocaleLowerCase())}
          onAdd={(label) => change({ categories: [...categories, { code: Math.max(0, ...categories.map((c) => c.code), ...look.categories.map((c) => c.code)) + 1, label }] }, t('{category} added.', { category: label }))}
        />
        {!many && several > 0 && (
          <p className="rounded-md bg-warning-soft px-2.5 py-1.5 text-sm">{plural(several, '{n} answer is in more than one category. Leave it in one before you save.', '{n} answers are in more than one category. Leave each in one before you save.')}</p>
        )}
      </section>
      </div>
      {/* Messages go to the top of the window while this is here, or the one that follows a move would lie over it. */}
      <div data-toasts-clear className="sticky bottom-0 z-10 flex shrink-0 flex-wrap items-center gap-x-4 gap-y-1.5 border-t border-divider bg-surface px-7 py-1.5 text-sm">
        <progress value={look.cases - waitingCases} max={Math.max(look.cases, 1)} aria-label={t('Cases sorted')} className="h-1.5 w-20 accent-(--color-accent) @max-4xl:hidden" />
        <div className="min-w-56 flex-1 leading-tight">
          <p>
            {waiting.length === 0
              ? t('Every answer is sorted.')
              : plural(waiting.length, '{n} answer left to sort, from {cases}.', '{n} answers left to sort, from {cases}.', { cases: plural(waitingCases, '{n} case', '{n} cases') })}
          </p>
          <p aria-live="polite" className="text-xs text-muted">
            {said}
          </p>
        </div>
        {draft.changed && (
          <span id={unsavedId} className="text-xs text-muted">
            {t('Not saved yet')}
          </span>
        )}
        <Button onClick={takeBack} aria-disabled={draft.before.length === 0 || undefined}>
          {t('Take back the last move')}
        </Button>
      </div>
    </div>
  );
}

function CategoryRow({ category, digit, cases, ticked, onPut, onRename, onRemove }: { category: Category; digit: number | null; cases: number; ticked: number; onPut: () => void; onRename: (label: string) => void; onRemove: () => void }) {
  const [typing, setTyping] = useState<string | null>(null);
  const rename = useRef<HTMLButtonElement>(null);
  const back = useRef(false);
  // Enter and Escape leave the keyboard on the button that began it. Clicking elsewhere has said where to go.
  useEffect(() => {
    if (typing === null && back.current) rename.current?.focus();
    if (typing === null) back.current = false;
  }, [typing]);
  function done() {
    const label = (typing ?? '').trim();
    if (label && label !== category.label) onRename(label);
    setTyping(null);
  }
  if (typing !== null)
    return (
      <li>
        <input
          autoFocus
          aria-label={t('New name for {category}', { category: category.label })}
          value={typing}
          onChange={(e) => setTyping(e.target.value)}
          onBlur={done}
          onKeyDown={(e) => {
            back.current = e.key === 'Enter' || e.key === 'Escape';
            if (e.key === 'Enter') {
              e.preventDefault(); // or the same Enter presses the button that gets the focus
              done();
            }
            if (e.key === 'Escape') setTyping(null);
          }}
          className={cx(input, 'w-full')}
        />
      </li>
    );
  return (
    <li className="flex items-center gap-1 rounded-md border border-edge bg-surface px-1">
      {digit !== null && <kbd aria-hidden="true" className="ml-1 shrink-0 rounded border border-divider px-1 text-xs text-muted">{digit}</kbd>}
      <button
        type="button"
        data-category
        onClick={onPut}
        aria-disabled={ticked === 0 || undefined}
        aria-label={ticked > 0 ? plural(ticked, 'Put {n} answer in {category}', 'Put {n} answers in {category}', { category: category.label }) : t('{category}: tick answers to put here', { category: category.label })}
        className="flex min-h-control min-w-0 flex-1 items-center gap-2 rounded-md px-1.5 text-left text-sm hover:bg-sunken aria-disabled:cursor-default aria-disabled:hover:bg-transparent"
      >
        <span className="min-w-0 flex-1 truncate font-medium">{category.label}</span>
      </button>
      <span className="shrink-0 px-1 text-xs text-muted tabular-nums">
        {cases.toLocaleString(locale())}
        <span className="sr-only"> {t('cases')}</span>
      </span>
      <button ref={rename} type="button" onClick={() => setTyping(category.label)} aria-label={t('Rename {category}', { category: category.label })} className="inline-flex size-7 shrink-0 items-center justify-center rounded-md text-muted hover:bg-sunken">
        <Icon name="edit" className="size-3.5" />
      </button>
      <button type="button" onClick={onRemove} aria-label={t('Remove {category}', { category: category.label })} className="inline-flex size-7 shrink-0 items-center justify-center rounded-md text-muted hover:bg-sunken">
        <Icon name="close" className="size-3.5" />
      </button>
    </li>
  );
}

function NewCategory({ taken, onAdd }: { taken: string[]; onAdd: (label: string) => void }) {
  const [label, setLabel] = useState('');
  const twice = taken.includes(label.trim().toLocaleLowerCase());
  function submit(event: FormEvent) {
    event.preventDefault();
    if (!label.trim() || twice) return;
    onAdd(label.trim());
    setLabel('');
  }
  return (
    <form onSubmit={submit} className="grid gap-1">
      <div className="flex gap-2">
        <input value={label} onChange={(e) => setLabel(e.target.value)} aria-label={t('New category')} placeholder={t('New category')} className={cx(input, 'min-w-0 flex-1')} />
        <Button type="submit" aria-disabled={!label.trim() || twice || undefined}>
          {t('Add')}
        </Button>
      </div>
      {twice && <p className="text-xs text-danger">{t('There is a category with that name.')}</p>}
    </form>
  );
}
