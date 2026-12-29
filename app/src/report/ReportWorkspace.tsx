// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The open file's Report: its results in the person's order, with headings
// and notes of their own among them, and an outline to move between them.
// Items move with their up and down buttons or Alt+Up and Alt+Down; another
// file's Report can be run again on this one.

import { Fragment, startTransition, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { KeyboardEvent } from 'react';
import { flushSync } from 'react-dom';

import { learnt } from '../app/hints.ts';
import { cx } from '../fairfold/cx.ts';
import { Button } from '../fairfold/Button.tsx';
import { Notice } from '../fairfold/layout/Notice.tsx';
import { useStore } from '../app/store.tsx';
import { isResult } from '../engine/types.ts';
import type { OutputItem, OwnItem, Result } from '../engine/types.ts';
import { Icon } from '../ui/icons.tsx';
import { useSteady } from '../ui/useSteady.ts';
import { WorkspaceHeader } from '../ui/WorkspaceHeader.tsx';
import { ExportMenu } from './ExportMenu.tsx';
import { LayoutMenu } from './LayoutMenu.tsx';
import { TemplateMenu } from './TemplateMenu.tsx';
import { usedIn } from '../data/folders.ts';
import { LeaveOutButton, LeftOutNote, MoveButtons, OwnItemView, ReplayMenu, SectionButtons, TextEditor } from './ReportItems.tsx';
import { ResultCard } from './ResultCard.tsx';
import { useBrought, useMade, writingAt } from './writing.ts';
import type { Place } from './writing.ts';
import { ENGINE_LANGUAGE, plural, t } from '../i18n/index.ts';

/** How many results a long Report shows in its first drawing. */
const FIRST = 8;

export function ReportWorkspace() {
  const { output, results, file, focusResult, deleteResult, setWorkspace, addToReport, editReportItem, moveReportItem, moveReportSection, outOfDate, runAgain } = useStore();
  const [runningAll, setRunningAll] = useState(false);
  const about = (r: Result) => usedIn(Object.values(r.spec.slots).flat(), file?.sets, (name) => file?.variables.find((v) => v.name === name)?.label || name);
  // A heading or note being written, and the item it will follow (null: at the top).
  const left = () => {
    const place = writingAt(file?.id, { on: 'new', kind: 'note', after: null })?.place;
    if (place?.on !== 'new') return null;
    return place.after === null || output.some((r) => r.id === place.after) ? place : { ...place, after: output.at(-1)?.id ?? null };
  };
  const [adding, setAdding] = useState<Extract<Place, { on: 'new' }> | null>(left);
  // Words let go, and asked for again.
  const brought = useBrought(file?.id, { on: 'new', kind: 'note', after: null });
  const [seen, setSeen] = useState(brought);
  if (brought !== seen) {
    setSeen(brought);
    if (brought) setAdding(left);
  }
  // Saving the project while it is written adds it: until the editor closes it shows there and not twice.
  const saved = useMade(file?.id);
  const made = adding ? saved : undefined;
  const cards = useRef(new Map<string, HTMLElement>());
  const scroller = useRef<HTMLDivElement>(null);
  const outline = useRef<HTMLElement>(null);
  const emptied = useRef<HTMLHeadingElement>(null);
  const removedLast = useRef(false);
  const adder = useRef<HTMLButtonElement | null>(null);
  // The result in view: the last one whose top has passed the top of the report.
  const [current, setCurrent] = useState<string | null>(focusResult);
  // A long Report shows its first results at once and draws the rest straight after, giving way to whatever the reader does meanwhile.
  const [whole, setWhole] = useState(() => focusResult !== null || output.length <= FIRST);
  useEffect(() => {
    if (!whole) startTransition(() => setWhole(true));
  }, [whole]);

  const follow = useCallback(() => {
    const box = scroller.current;
    if (!box) return;
    const top = box.getBoundingClientRect().top + 96;
    let seen: string | null = output[0]?.id ?? null;
    for (const r of output) {
      const el = cards.current.get(r.id);
      if (el && el.getBoundingClientRect().top <= top) seen = r.id;
    }
    // At the very end, the last result is the one being read.
    if (box.scrollTop + box.clientHeight >= box.scrollHeight - 4) seen = output.at(-1)?.id ?? seen;
    setCurrent(seen);
    // whole: once the rest is drawn, the end of the Report is further down.
  }, [output, whole]);

  useEffect(() => {
    const box = scroller.current;
    if (!box) return;
    let frame = 0;
    const onScroll = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(follow);
    };
    box.addEventListener('scroll', onScroll, { passive: true });
    follow();
    return () => {
      box.removeEventListener('scroll', onScroll);
      cancelAnimationFrame(frame);
    };
  }, [follow]);

  useEffect(() => {
    if (!focusResult) return;
    const el = cards.current.get(focusResult);
    el?.scrollIntoView({ block: 'start' });
    el?.focus({ preventScroll: true });
    setCurrent(focusResult);
  }, [focusResult, results.length, whole]);

  function remove(id: string) {
    const at = output.findIndex((r) => r.id === id);
    const next = output[at + 1] ?? output[at - 1];
    removedLast.current = !next;
    void deleteResult(id);
    // Focus goes to the neighbour. When nothing is left, the effect below puts it on what the page says then.
    if (next) requestAnimationFrame(() => (cards.current.get(next.id) ?? outline.current)?.focus());
  }

  useEffect(() => {
    if (output.length > 0 || !removedLast.current) return;
    removedLast.current = false;
    emptied.current?.focus();
  }, [output.length]);

  function jump(id: string) {
    if (!whole) flushSync(() => setWhole(true));
    const el = cards.current.get(id);
    el?.scrollIntoView({ block: 'start' });
    el?.focus({ preventScroll: true });
    setCurrent(id);
  }

  // Moving keeps the item in view and focused, so Alt+Up can be pressed again.
  function move(id: string, to: number | 'up' | 'down', section = false) {
    if (section && to !== 'up' && to !== 'down') return;
    void (section ? moveReportSection(id, to as 'up' | 'down') : moveReportItem(id, to));
    requestAnimationFrame(() => {
      const el = cards.current.get(id);
      el?.scrollIntoView({ block: 'nearest' });
      el?.focus({ preventScroll: true });
    });
  }

  function onItemKey(e: KeyboardEvent, id: string) {
    if (!e.altKey || (e.key !== 'ArrowUp' && e.key !== 'ArrowDown') || e.target !== e.currentTarget) return;
    e.preventDefault();
    learnt('move');
    // Alt+Shift on a heading moves its whole section.
    const heading = output.find((r) => r.id === id)?.kind === 'heading';
    move(id, e.key === 'ArrowUp' ? 'up' : 'down', e.shiftKey && heading);
  }

  /** Opens the editor for a new heading or note just after the item being read. */
  function startAdding(kind: OwnItem['kind'], from: HTMLButtonElement) {
    adder.current = from;
    setAdding({ on: 'new', kind, after: current ?? output.at(-1)?.id ?? null });
  }

  const label = (item: OutputItem) => (isResult(item) ? item.title : item.kind === 'heading' ? t('the heading “{text}”', { text: item.text }) : t('the note'));

  const onSaveNew = useSteady(async (text: string) => {
    if (!adding) return false;
    const id = made !== undefined ? made : (await addToReport(adding.kind, text, adding.after ?? undefined))?.id;
    if (id === undefined || (made !== undefined && !(await editReportItem(id, { text })))) return false;
    setAdding(null);
    // The new item goes to the top when it was asked for there.
    if (made === undefined && adding.after === null && output.length > 0) await moveReportItem(id, 0);
    requestAnimationFrame(() => cards.current.get(id)?.focus());
    return true;
  });

  const composer = adding && (
    <div className="rounded-lg border border-edge bg-surface px-7 py-5">
      <TextEditor
        label={adding.kind === 'heading' ? t('New heading') : t('New note')}
        lines={adding.kind === 'heading' ? 'one' : 'many'}
        saveLabel={adding.kind === 'heading' ? t('Add the heading') : t('Add the note')}
        place={adding}
        onSave={onSaveNew}
        onCancel={() => {
          setAdding(null);
          adder.current?.focus();
        }}
      />
    </div>
  );

  // The button pressed goes once nothing is out of date, so the keyboard moves to what was run.
  async function runOne(id: string) {
    await runAgain([id]);
    requestAnimationFrame(() => cards.current.get(id)?.focus({ preventScroll: true }));
  }

  const numbers = useMemo(() => new Map(results.map((r, at) => [r.id, at + 1])), [results]);
  const onMove = useSteady(move);
  const onRemove = useSteady(remove);
  const onKey = useSteady(onItemKey);
  const onAgain = useSteady(runOne);
  // The list is drawn again when something in it changes, and not each time the outline follows the reader: a Report can hold a hundred results.
  const items = useMemo(
    () =>
      (whole ? output : output.slice(0, FIRST)).map((r, at) => {
        if (r.id === made) return null;
        const tools = (
          <>
            <LeaveOutButton id={r.id} name={label(r)} leftOut={!!r.left_out} />
            {r.kind === 'heading' && <SectionButtons name={r.text} items={output} id={r.id} onMove={(to) => onMove(r.id, to, true)} />}
            <MoveButtons name={label(r)} at={at} count={output.length} onMove={(to) => onMove(r.id, to)} />
          </>
        );
        const keep = (el: HTMLElement | null) => {
          if (el) cards.current.set(r.id, el);
          else cards.current.delete(r.id);
        };
        return (
          <Fragment key={r.id}>
            {r.left_out && <LeftOutNote />}
            {isResult(r) ? (
              <ResultCard result={r} highlight={r.id === focusResult} onDelete={() => onRemove(r.id)} tools={tools} since={outOfDate[r.id]} onAgain={() => onAgain(r.id)} ref={keep} onKeyDown={(e) => onKey(e, r.id)} />
            ) : (
              <section
                ref={keep}
                id={`result-${r.id}`}
                tabIndex={-1}
                aria-label={r.kind === 'heading' ? r.text : t('Your note')}
                onKeyDown={(e) => onKey(e, r.id)}
                className="scroll-mt-6 rounded-lg outline-none focus-visible:ring-4 focus-visible:ring-accent-soft"
              >
                <OwnItemView item={r} tools={tools} onDelete={() => onRemove(r.id)} />
              </section>
            )}
            {adding?.after === r.id && composer}
          </Fragment>
        );
      }),
    // composer is made of adding, made and output, and label only of what it is given.
    [output, whole, results, adding, made, outOfDate, focusResult, onMove, onRemove, onKey, onAgain],
  );

  if (output.length === 0) {
    return (
      <div className="flex flex-1 flex-col items-center justify-center gap-3 p-10 text-center">
        <Icon name="report" className="size-8 text-muted" />
        <h1 ref={emptied} tabIndex={-1} className="text-xl font-semibold outline-none">{t('No results yet')}</h1>
        <p className="max-w-sm text-muted">{t('Each analysis you run is kept here with its tables, charts and the script that repeats it. You can also start from a template of headings, or repeat the analyses of another file on this one.')}</p>
        <div className="flex gap-2">
          <Button variant="primary" onClick={() => setWorkspace('analyse')}>
            {t('Choose an analysis')}
          </Button>
          <TemplateMenu />
          <ReplayMenu />
        </div>
      </div>
    );
  }

  const resultCount = results.length;
  const leftOut = output.filter((r) => r.left_out).length;
  const old = results.filter((r) => outOfDate[r.id]);
  const again = old.filter((r) => !r.plugin);

  async function runAll() {
    if (runningAll) return;
    setRunningAll(true);
    await runAgain(again.map((r) => r.id));
    setRunningAll(false);
    requestAnimationFrame(() => cards.current.get(again[0]!.id)?.focus({ preventScroll: true }));
  }

  return (
    <div className="flex min-h-0 flex-1">
      <div ref={scroller} data-scroll-root className="min-h-0 min-w-0 flex-1 overflow-y-auto bg-canvas/50">
        <WorkspaceHeader
          eyebrow={t('Report')}
          title={file?.name ?? t('Results')}
          meta={
            <span>
              {plural(resultCount, '{n} result', '{n} results')}
              {leftOut > 0 && <>, {plural(leftOut, '{n} left out of downloads', '{n} left out of downloads')}</>}
            </span>
          }
          actions={
            <>
              <Button onClick={(e) => startAdding('heading', e.currentTarget)}>
                <Icon name="plus" />
                {t('Heading')}
              </Button>
              <Button onClick={(e) => startAdding('note', e.currentTarget)}>
                <Icon name="plus" />
                {t('Note')}
              </Button>
              <LayoutMenu onAdded={(id) => requestAnimationFrame(() => cards.current.get(id)?.focus())} />
              <ExportMenu />
            </>
          }
        />
        <div className="mx-auto flex max-w-5xl flex-col gap-6 px-7 py-6">
          {old.length > 0 && (
            <Notice
              tone="neutral"
              title={plural(old.length, '{n} result is out of date, because the file has changed since it was run.', '{n} results are out of date, because the file has changed since they were run.')}
              action={
                again.length > 0 && (
                  <Button aria-busy={runningAll || undefined} onClick={() => void runAll()}>
                    {runningAll ? t('Running…') : t('Run all again')}
                  </Button>
                )
              }
            >
              {again.length === 0 ? undefined : t('Each stays where it is, with your note and your changes to its charts.')}
            </Notice>
          )}
          {adding?.after === null && composer}
          {items}
        </div>
      </div>
      {/* Below this width the tables need the room more: a crosstab of three groups was cut short beside it. */}
      <nav ref={outline} tabIndex={-1} aria-label={t('Results')} className="hidden outline-none w-60 shrink-0 flex-col gap-1 overflow-y-auto border-l border-divider px-3 py-5 min-[90rem]:flex">
        <h2 className="px-2 pb-1 text-xs font-semibold tracking-wide text-muted uppercase">{t('Outline')}</h2>
        <ol className="flex flex-col gap-px">
          {output.map((r) => {
            if (!isResult(r)) {
              // Headings stand over the results that follow them; notes are not listed.
              if (r.kind !== 'heading') return null;
              return (
                <li key={r.id} className="px-2 pt-3 pb-1 text-xs font-semibold">
                  <a
                    href={`#result-${r.id}`}
                    onClick={(e) => {
                      e.preventDefault();
                      jump(r.id);
                    }}
                    className="text-muted no-underline hover:text-ink"
                  >
                    {r.text}
                  </a>
                </li>
              );
            }
            return (
              <li key={r.id}>
                <a
                  href={`#result-${r.id}`}
                  aria-current={r.id === current ? 'location' : undefined}
                  onClick={(e) => {
                    e.preventDefault();
                    jump(r.id);
                  }}
                  className={cx('flex gap-2 rounded-md px-2 py-1.5 text-sm text-ink no-underline hover:bg-sunken hover:text-ink', r.id === current && 'bg-accent-soft font-semibold')}
                >
                  <span className="w-4 text-right text-muted">{numbers.get(r.id)}</span>
                  <span className="flex min-w-0 flex-1 flex-col">
                    <span lang={ENGINE_LANGUAGE}>{r.title}</span>
                    {/* Two results of one kind tell apart by what they were run on (#282). */}
                    {about(r) && (
                      <span className="truncate text-xs font-normal text-muted" title={about(r)}>
                        {about(r)}
                      </span>
                    )}
                  </span>
                </a>
              </li>
            );
          })}
        </ol>
      </nav>
    </div>
  );
}
