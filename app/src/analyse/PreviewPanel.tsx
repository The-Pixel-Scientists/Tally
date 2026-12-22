// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The dialog's result as the choices stand, under the dialog (#16). It says
// plainly that nothing is kept until the analysis is run.

import { cx } from '../fairfold/cx.ts';
import { BlockView } from '../report/ResultCard.tsx';
import type { Preview } from './usePreview.ts';
import { t } from '../i18n/index.ts';

export function PreviewPanel({ preview }: { preview: Preview }) {
  if (preview.state === 'off' && !preview.why) return null;
  const result = preview.state === 'ready' || preview.state === 'working' ? preview.result : null;
  const firstSentence = result ? result.blocks.findIndex((b) => b.type === 'sentence' && b.plain !== true) : -1;
  const status =
    preview.state === 'off'
      ? preview.why
      : preview.state === 'working'
        ? t('Working out the preview…')
        : preview.state === 'failed'
          ? preview.message
          : t('Updates as you change your choices. Nothing is kept until you run it.');

  return (
    <section aria-labelledby="preview-heading" className="flex flex-col gap-5 px-7 pb-8">
      <div className="flex flex-col gap-1 border-b border-divider pb-2">
        <h2 id="preview-heading" className="text-sm font-semibold tracking-wide text-muted uppercase">
          {t('Preview')}
        </h2>
        <p role="status" className="text-sm text-muted">
          {status}
        </p>
      </div>
      {result && (
        <div aria-busy={preview.state === 'working' || undefined} className={cx('tally-reading rounded-lg border border-divider bg-surface p-6 transition-opacity', preview.state === 'working' && 'opacity-60')}>
          <div className="flex flex-col gap-6">
            {/* The preview sits in the full analysis, which reads as Expert does, without Basic's everyday words. */}
            {result.blocks.map((block, i) => block.type === 'sentence' && block.plain === true ? null : (
              <BlockView key={i} block={block} lead={i === firstSentence} />
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
