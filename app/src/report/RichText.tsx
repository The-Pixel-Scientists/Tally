// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A note shown as written: paragraphs, lists, bold, italic and links (#93).

import { Fragment } from 'react';
import type { ReactNode } from 'react';

import { useStore } from '../app/store.tsx';
import { cx } from '../fairfold/cx.ts';
import { figureAt } from './figures.ts';
import type { Figure } from './figures.ts';
import { noteBlocks } from './richText.ts';
import type { Span } from './richText.ts';
import { t } from '../i18n/index.ts';

/** A figure quoted from a result, as that result holds it now (#94), or a plain mark where its place has gone. */
export function FigureText({ figure }: { figure: Figure | null }) {
  if (!figure)
    return (
      <span className="rounded-sm bg-warning-soft px-1 text-ink" title={t('The result or table this figure came from is no longer in the Report.')}>
        {t('[figure no longer in the Report]')}
      </span>
    );
  return (
    <span className="tally-figure font-medium tabular-nums" title={figure.about}>
      {figure.text}
      <span className="sr-only"> ({figure.about})</span>
    </span>
  );
}

function spansOf(spans: Span[], figure: (ref: string) => Figure | null): ReactNode {
  return spans.map((s, i) => {
    if (s.br) return <br key={i} />;
    if (s.figure) {
      let shown: ReactNode = <FigureText figure={figure(s.figure)} />;
      if (s.italic) shown = <em>{shown}</em>;
      if (s.bold) shown = <strong className="font-semibold">{shown}</strong>;
      return <Fragment key={i}>{shown}</Fragment>;
    }
    let node: ReactNode = s.text;
    if (s.italic) node = <em>{node}</em>;
    if (s.bold) node = <strong className="font-semibold">{node}</strong>;
    if (s.href)
      node = (
        <a href={s.href} target="_blank" rel="noreferrer noopener" className="text-accent underline underline-offset-2">
          {node}
        </a>
      );
    return <Fragment key={i}>{node}</Fragment>;
  });
}

export function RichText({ text, className }: { text: string; className?: string }) {
  const { results } = useStore();
  const figure = (ref: string) => figureAt(results, ref);
  return (
    <div className={cx('flex max-w-3xl flex-col gap-3 text-body', className)}>
      {noteBlocks(text).map((b, i) =>
        b.kind === 'p' ? (
          <p key={i}>{spansOf(b.spans, figure)}</p>
        ) : b.kind === 'ul' ? (
          <ul key={i} className="list-disc space-y-1 pl-6">
            {b.items.map((item, k) => (
              <li key={k}>{spansOf(item, figure)}</li>
            ))}
          </ul>
        ) : (
          <ol key={i} className="list-decimal space-y-1 pl-6">
            {b.items.map((item, k) => (
              <li key={k}>{spansOf(item, figure)}</li>
            ))}
          </ol>
        ),
      )}
    </div>
  );
}
