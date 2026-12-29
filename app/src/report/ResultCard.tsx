// SPDX-License-Identifier: AGPL-3.0-or-later
//
// One kept result: the plain sentence first, then its tables and charts, and
// the script that repeats it.

import { Fragment, forwardRef, memo, useMemo, useState } from 'react';
import type { KeyboardEventHandler, ReactNode } from 'react';

import { cx } from '../fairfold/cx.ts';
import { Button } from '../fairfold/Button.tsx';
import { Notice } from '../fairfold/layout/Notice.tsx';
import type { ChartEdits } from '@tally/charts';
import type { Block, Result, ResultContext } from '../engine/types.ts';
import { Icon } from '../ui/icons.tsx';
import { useSteady } from '../ui/useSteady.ts';
import { ResultNote } from './ReportItems.tsx';
import { MethodCode } from './MethodCode.tsx';
import { NextSteps } from './NextSteps.tsx';
import { ResultChart } from './ResultChart.tsx';
import type { ChartEditing } from './ResultChart.tsx';
import { useStore } from '../app/store.tsx';
import { ResultTable } from './ResultTable.tsx';
import { copyText, useCopy } from './useCopy.ts';
import { usedIn } from '../data/folders.ts';
import { ENGINE_LANGUAGE, locale, t } from '../i18n/index.ts';

const when = (iso: string) => new Date(iso).toLocaleString(locale(), { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });

/** How the file was set for this result, in the words the exports use: weight, base, selection and split. */
export function contextWords(c: ResultContext | undefined): string[] {
  if (!c) return [];
  const words: string[] = [];
  if (c.weight && c.kind === 'frequency') words.push(t('cases counted by {weight}', { weight: c.weight }));
  else if (c.weight) {
    const design = [c.strata && t('strata {name}', { name: c.strata }), c.cluster && t('clusters {name}', { name: c.cluster })].filter(Boolean);
    words.push(`${t('weighted by {weight}', { weight: c.weight })}${design.length ? ` (${design.join(', ')})` : ''}`);
  }
  if (c.base === 'asked') words.push(t('percentages of everyone asked'));
  if (c.filter) words.push(t('cases selected: {condition}', { condition: c.filter_words ?? c.filter }));
  if (c.split?.length) words.push(t('split by {names}', { names: c.split.join(', ') }));
  return words;
}

/** A block is drawn again only when it changes, not each time the page has something else to say. */
export const BlockView = memo(function BlockView({ block, lead, id, editing }: { block: Block; lead: boolean; /** For the sentence a result is described by. */ id?: string; editing?: ChartEditing }) {
  switch (block.type) {
    case 'sentence':
      return <p id={id} lang={ENGINE_LANGUAGE} className={cx('max-w-3xl text-pretty', lead ? 'text-lg leading-7' : 'text-body')}>{unbroken(block.text)}</p>;
    case 'heading':
      return <h3 lang={ENGINE_LANGUAGE} className="text-lg font-semibold tracking-tight">{block.text}</h3>;
    case 'text':
      return <p lang={ENGINE_LANGUAGE} className="max-w-3xl text-body">{block.text}</p>;
    case 'notice':
      return (
        <div lang={ENGINE_LANGUAGE}>
          <Notice tone={block.level === 'warn' ? 'warning' : 'neutral'} title={block.text} className="max-w-3xl" />
        </div>
      );
    case 'table':
      return <ResultTable block={block} />;
    case 'chart':
      return <ResultChart chart={block.chart} editing={editing} />;
    default:
      return null;
  }
});

/** A chart in a kept result, with its edits. The rest of a result has none. */
const EditableChart = memo(function EditableChart({ block, at, edits, onEdit }: { block: Extract<Block, { type: 'chart' }>; at: number; edits: ChartEdits | undefined; onEdit: (chart: number, edits: ChartEdits | null) => Promise<boolean> }) {
  const editing = useMemo(() => ({ edits, save: (next: ChartEdits | null) => onEdit(at, next) }), [edits, at, onEdit]);
  return <BlockView block={block} lead={false} editing={editing} />;
});

/** A figure and what it is of kept on one line: "p = .312" never parts at its "=". */
const unbroken = (text: string) => text.replace(/ ([=<>≤≥]) (?=[-+−.\d])/g, '\u00a0$1\u00a0');

/**
 * Basic reads a result answer first (#275): the sentence that answers the
 * question, any warning, then the chart, and the statistics after them. The
 * blocks keep their own numbers, so a chart's edits still find it. Several
 * measures taken in turn are read one after another, each with its own chart.
 */
export function answerFirst(blocks: readonly Block[]): number[] {
  // Each group of a split file has a heading, and its answer stays under it.
  const starts = blocks.flatMap((b, i) => (b.type === 'heading' ? [i] : []));
  return [0, ...starts].flatMap((from, k) => inParts(blocks, from, starts[k] ?? blocks.length));
}

const aboutOf = (block: Block) => block.about ?? '';

/** What is said of all the measures, then each of several measures (export.py's in_parts keeps the same order). */
function inParts(blocks: readonly Block[], from: number, to: number): number[] {
  const all = blocks.map((_, i) => i).slice(from, to);
  if (new Set(all.map((i) => aboutOf(blocks[i]!)).filter(Boolean)).size < 2) return answerFirstIn(blocks, all, false);
  const parts = new Map<string, number[]>([['', []]]);
  const shared = all.some((i) => ['table', 'chart'].includes(blocks[i]!.type) && !blocks[i]!.about);
  const isPlain = (block: Block) => block.type === 'sentence' && block.plain === true;
  const after: number[] = [];
  let now = '';
  for (const i of all) {
    const { type } = blocks[i]!;
    let of = shared && isPlain(blocks[i]!) ? '' : aboutOf(blocks[i]!); // one chart of them all has every answer over it
    if (of) now = of;
    else if (now && (type === 'text' || type === 'notice')) of = now; // words written on the way go with what they stand beside
    else if (now && type !== 'chart') {
      after.push(i);
      continue;
    }
    parts.set(of, [...(parts.get(of) ?? []), i]);
  }
  const answered = all.some((i) => isPlain(blocks[i]!));
  return [...parts.values(), after].flatMap((part) => answerFirstIn(blocks, part, answered));
}

/** A chart of what was found, and not one that checks whether the analysis suits the data, which is read after the tables. */
const isAnswer = (block: Block) => block.type === 'chart' && !block.check;

function answerFirstIn(blocks: readonly Block[], all: readonly number[], answered: boolean): number[] {
  const plain = (i: number) => {
    const b = blocks[i]!;
    return b.type === 'sentence' && b.plain === true;
  };
  const said = all.filter(plain);
  const lead = said.length || answered ? said : all.filter((i) => blocks[i]!.type === 'sentence').slice(0, 1);
  const first = [...all.filter((i) => blocks[i]!.type === 'heading'), ...lead, ...all.filter((i) => blocks[i]!.type === 'notice' || isAnswer(blocks[i]!))];
  return [...first, ...all.filter((i) => !first.includes(i))];
}

/** Expert reads the blocks as the engine wrote them, without Basic's everyday-words answer. */
export function expertOrder(blocks: readonly Block[]): number[] {
  return blocks.flatMap((b, i) => (b.type === 'sentence' && b.plain === true ? [] : [i]));
}

export const ResultCard = forwardRef<HTMLElement, { result: Result; onDelete: () => void; highlight: boolean; tools?: ReactNode; /** What has changed in the file since, when the result is out of date. */ since?: string; onAgain?: () => Promise<void>; onKeyDown?: KeyboardEventHandler }>(function ResultCard({ result, onDelete, highlight, tools, since, onAgain, onKeyDown }, ref) {
  const [copied, copy] = useCopy();
  const [running, setRunning] = useState(false);
  const { editReportItem, chooseProcedure, catalogue, mode, file } = useStore();
  const known = catalogue?.procedures.some((p) => p.id === result.procedure) ?? false;
  const vars = Object.values(result.spec.slots).flat();
  const firstSentence = mode === 'basic' ? (answerFirst(result.blocks).find((i) => result.blocks[i]!.type === 'sentence') ?? -1) : result.blocks.findIndex((b) => b.type === 'sentence' && b.plain !== true);
  const setting = contextWords(result.context);
  const onEdit = useSteady((chart: number, edits: ChartEdits | null) => editReportItem(result.id, { chart, edits }));

  return (
    <article
      ref={ref}
      id={`result-${result.id}`}
      tabIndex={-1}
      onKeyDown={onKeyDown}
      aria-labelledby={`result-${result.id}-title`}
      // Focus comes here when an analysis has run, so a screen reader says what was found and not only which analysis it was.
      aria-describedby={firstSentence >= 0 ? `result-${result.id}-found` : undefined}
      className={cx(
        // What is far from the window is not laid out until it comes near. Only where a browser holds the page still as sizes above it settle.
        'tally-reading supports-[overflow-anchor:auto]:[contain-intrinsic-size:auto_60rem] supports-[overflow-anchor:auto]:[content-visibility:auto] flex scroll-mt-6 flex-col gap-6 rounded-lg border bg-surface p-7 shadow-(--shadow-raised) transition-[border-color,box-shadow] duration-(--motion-normal) outline-none',
        highlight ? 'border-edge ring-4 ring-accent-soft' : 'border-divider',
      )}
    >
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex flex-col gap-0.5">
          <h2 id={`result-${result.id}-title`} lang={ENGINE_LANGUAGE} className="text-xl font-semibold tracking-tight">
            {result.title}
          </h2>
          <p className="text-sm text-muted">
            {vars.length > 0 && <>{mode === 'basic' ? usedIn(vars, file?.sets, (name) => file?.variables.find((v) => v.name === name)?.label || name, 3) : usedIn(vars, file?.sets)} · </>}
            {when(result.at)}
            {result.seconds > 0 && <> · {result.seconds < 1 ? t('under a second') : t('{n} s', { n: result.seconds.toLocaleString(locale(), { minimumFractionDigits: 1, maximumFractionDigits: 1 }) })}</>}
          </p>
          {setting.length > 0 && (
            <p className="text-sm text-ink">
              <span className="sr-only">{t('Worked out with')} </span>
              {setting.join(' · ')}
            </p>
          )}
        </div>
        <div className="flex gap-1">
          {tools}
          {known && (
            <button
              type="button"
              onClick={() => chooseProcedure(result.procedure, structuredClone({ slots: result.spec.slots, options: result.spec.options }))}
              aria-label={t('Change and run again: {title}', { title: result.title })}
              className="inline-flex min-h-control items-center gap-1.5 rounded-md px-2.5 text-sm text-muted hover:bg-sunken hover:text-ink"
            >
              <Icon name="analyse" />
              {t('Change and run again')}
            </button>
          )}
          <button
            type="button"
            onClick={() => {
              copy(() => copyText(result.script));
            }}
            className="inline-flex min-h-control items-center gap-1.5 rounded-md px-2.5 text-sm text-muted hover:bg-sunken hover:text-ink"
          >
            <Icon name={copied ? 'check' : 'copy'} />
            <span aria-live="polite">{copied ? t('Copied') : t('Copy script')}</span>
          </button>
          <button type="button" onClick={onDelete} className="inline-flex min-h-control min-w-control items-center justify-center rounded-md text-muted hover:bg-danger-soft hover:text-danger">
            <Icon name="trash" />
            <span className="sr-only">{t('Remove {title}', { title: result.title })}</span>
          </button>
        </div>
      </header>

      {since && (
        <Notice
          tone="warning"
          title={since}
          className="max-w-3xl"
          // A plugin's analysis runs in the page's own sealed room, from Analyse.
          action={
            onAgain && !result.plugin ? (
              <Button
                aria-label={t('Run again: {title}', { title: result.title })}
                aria-busy={running || undefined}
                onClick={() => {
                  if (running) return;
                  setRunning(true);
                  void onAgain().finally(() => setRunning(false));
                }}
              >
                {running ? t('Running…') : t('Run again')}
              </Button>
            ) : undefined
          }
        />
      )}

      {(mode === 'basic' ? answerFirst(result.blocks) : expertOrder(result.blocks)).map((i) => {
        const block = result.blocks[i]!;
        if (block.type === 'chart') return <EditableChart key={i} block={block} at={i} edits={result.chart_edits?.[String(i)]} onEdit={onEdit} />;
        const lead = i === firstSentence;
        return (
          <Fragment key={i}>
            <BlockView block={block} lead={lead} id={lead ? `result-${result.id}-found` : undefined} />
            {lead && result.next && <NextSteps result={result} steps={result.next} />}
          </Fragment>
        );
      })}

      <ResultNote id={result.id} title={result.title} note={result.note} />

      <MethodCode result={result} />
    </article>
  );
});
