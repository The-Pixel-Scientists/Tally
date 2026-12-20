// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Every kept result for the open file, newest last, with an outline to move
// between them.

import { useCallback, useEffect, useRef, useState } from 'react';

import { cx } from '../fairfold/cx.ts';
import { Button } from '../fairfold/Button.tsx';
import { useStore } from '../app/store.tsx';
import { Icon } from '../ui/icons.tsx';
import { WorkspaceHeader } from '../ui/WorkspaceHeader.tsx';
import { ExportMenu } from './ExportMenu.tsx';
import { ResultCard } from './ResultCard.tsx';

export function ReportWorkspace() {
  const { results, file, focusResult, deleteResult, setWorkspace } = useStore();
  const cards = useRef(new Map<string, HTMLElement>());
  const scroller = useRef<HTMLDivElement>(null);
  const outline = useRef<HTMLElement>(null);
  // The result in view: the last one whose top has passed the top of the report.
  const [current, setCurrent] = useState<string | null>(focusResult);

  const follow = useCallback(() => {
    const box = scroller.current;
    if (!box) return;
    const top = box.getBoundingClientRect().top + 96;
    let seen: string | null = results[0]?.id ?? null;
    for (const r of results) {
      const el = cards.current.get(r.id);
      if (el && el.getBoundingClientRect().top <= top) seen = r.id;
    }
    // At the very end, the last result is the one being read.
    if (box.scrollTop + box.clientHeight >= box.scrollHeight - 4) seen = results.at(-1)?.id ?? seen;
    setCurrent(seen);
  }, [results]);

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
  }, [focusResult, results.length]);

  function remove(id: string) {
    const at = results.findIndex((r) => r.id === id);
    const next = results[at + 1] ?? results[at - 1];
    void deleteResult(id);
    // Focus goes to the neighbour, or to the outline when nothing is left.
    requestAnimationFrame(() => {
      const el = next && cards.current.get(next.id);
      if (el) el.focus();
      else outline.current?.focus();
    });
  }

  if (results.length === 0) {
    return (
      <div className="flex flex-1 flex-col items-center justify-center gap-3 p-10 text-center">
        <Icon name="report" className="size-8 text-muted" />
        <h1 className="text-xl font-semibold">No results yet</h1>
        <p className="max-w-sm text-muted">Each analysis you run is kept here with its tables, charts and the script that repeats it.</p>
        <Button variant="primary" onClick={() => setWorkspace('analyse')}>
          Choose an analysis
        </Button>
      </div>
    );
  }

  return (
    <div className="flex min-h-0 flex-1">
      <div ref={scroller} className="min-h-0 min-w-0 flex-1 overflow-y-auto bg-canvas/50">
        <WorkspaceHeader eyebrow="Report" title={file?.name ?? 'Results'} meta={<span>{results.length} {results.length === 1 ? 'result' : 'results'}</span>} actions={<ExportMenu />} />
        <div className="mx-auto flex max-w-5xl flex-col gap-6 px-7 py-6">
          {results.map((r) => (
            <ResultCard
              key={r.id}
              result={r}
              highlight={r.id === focusResult}
              onDelete={() => remove(r.id)}
              ref={(el) => {
                if (el) cards.current.set(r.id, el);
                else cards.current.delete(r.id);
              }}
            />
          ))}
        </div>
      </div>
      <nav ref={outline} tabIndex={-1} aria-label="Results" className="hidden outline-none w-60 shrink-0 flex-col gap-1 overflow-y-auto border-l border-divider px-3 py-5 xl:flex">
        <h2 className="px-2 pb-1 text-xs font-semibold tracking-wide text-muted uppercase">Outline</h2>
        <ol className="flex flex-col gap-px">
          {results.map((r, i) => (
            <li key={r.id}>
              <a
                href={`#result-${r.id}`}
                aria-current={r.id === current ? 'location' : undefined}
                onClick={(e) => {
                  e.preventDefault();
                  const el = cards.current.get(r.id);
                  el?.scrollIntoView({ block: 'start' });
                  el?.focus({ preventScroll: true });
                  setCurrent(r.id);
                }}
                className={cx('flex gap-2 rounded-md px-2 py-1.5 text-sm text-ink no-underline hover:bg-sunken hover:text-ink', r.id === current && 'bg-accent-soft font-semibold')}
              >
                <span className="w-4 text-right text-muted">{i + 1}</span>
                <span className="flex-1">{r.title}</span>
              </a>
            </li>
          ))}
        </ol>
      </nav>
    </div>
  );
}
