// SPDX-License-Identifier: AGPL-3.0-or-later

import { useId } from 'react';

import { cx } from '../fairfold/cx.ts';

/**
 * Tally's mark, as the small app icon draws it (src-tauri/icons/source): a
 * tile with three tally strokes cut out in the shape of a histogram, struck
 * through by a trend line. The tile is the text colour, so it follows the
 * scheme; the line is the first chart series colour. Decoration only.
 */
export function TallyMark({ className }: { className?: string }) {
  const mask = useId();
  return (
    <svg aria-hidden="true" viewBox="0 0 1024 1024" className={cx('h-5 w-5 shrink-0', className)}>
      <mask id={mask}>
        <rect width="1024" height="1024" rx="230" fill="#fff" />
        <g fill="#000">
          <rect x="225" y="420" width="150" height="400" rx="30" />
          <rect x="437" y="220" width="150" height="600" rx="30" />
          <rect x="649" y="480" width="150" height="340" rx="30" />
        </g>
        <line x1="150" y1="700" x2="874" y2="400" stroke="#fff" strokeWidth="160" strokeLinecap="round" />
      </mask>
      <rect width="1024" height="1024" fill="currentColor" mask={`url(#${mask})`} />
      <line x1="150" y1="700" x2="874" y2="400" stroke="var(--color-series-1)" strokeWidth="100" strokeLinecap="round" />
    </svg>
  );
}
