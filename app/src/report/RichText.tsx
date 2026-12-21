// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A note shown as written: paragraphs, lists, bold, italic and links (#93).

import { Fragment } from 'react';
import type { ReactNode } from 'react';

import { cx } from '../fairfold/cx.ts';
import { noteBlocks } from './richText.ts';
import type { Span } from './richText.ts';

function spansOf(spans: Span[]): ReactNode {
  return spans.map((s, i) => {
    if (s.br) return <br key={i} />;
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
  return (
    <div className={cx('flex max-w-3xl flex-col gap-3 text-body', className)}>
      {noteBlocks(text).map((b, i) =>
        b.kind === 'p' ? (
          <p key={i}>{spansOf(b.spans)}</p>
        ) : b.kind === 'ul' ? (
          <ul key={i} className="list-disc space-y-1 pl-6">
            {b.items.map((item, k) => (
              <li key={k}>{spansOf(item)}</li>
            ))}
          </ul>
        ) : (
          <ol key={i} className="list-decimal space-y-1 pl-6">
            {b.items.map((item, k) => (
              <li key={k}>{spansOf(item)}</li>
            ))}
          </ol>
        ),
      )}
    </div>
  );
}
