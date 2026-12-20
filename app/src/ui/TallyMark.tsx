// SPDX-License-Identifier: AGPL-3.0-or-later

import { useId } from 'react';

import { cx } from '../fairfold/cx.ts';

/**
 * Tally's mark: Fairfold's folded tile, with a gate of five tally strokes cut
 * out of it. Decoration only, in the text colour, so it follows the scheme.
 */
export function TallyMark({ className }: { className?: string }) {
  const mask = useId();
  return (
    <svg aria-hidden="true" viewBox="0 0 22 22" className={cx('h-5 w-auto shrink-0', className)}>
      <mask id={mask}>
        <path fill="#fff" d="M3.4 1h15.1A2.5 2.5 0 0 1 21 3.5v15a2.5 2.5 0 0 1-2.5 2.5H6.3a2.5 2.5 0 0 1-2.45-2L1 4a2.5 2.5 0 0 1 2.4-3Z" />
        <g stroke="#000" strokeWidth="1.6" strokeLinecap="round">
          <path d="M8 6v10M11 6v10M14 6v10M17 6v10" />
          <path d="M6.5 14.5 18.5 7.5" strokeWidth="1.8" />
        </g>
      </mask>
      <rect width="22" height="22" fill="currentColor" mask={`url(#${mask})`} />
    </svg>
  );
}
