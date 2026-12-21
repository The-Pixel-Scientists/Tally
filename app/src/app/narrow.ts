// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Whether the window is too narrow for the side column and two panes beside
// it: a small window, a zoomed one (200% on a 1280-pixel screen leaves 640),
// or a large reading size. Measured in rem, so the text size counts: the
// root font size changes with the reading size, which a CSS media query in
// rem would not see.

import { useSyncExternalStore } from 'react';

/** Below this many rem the side column folds away behind a button. */
export const NARROW_REM = 52;

function rootPx(): number {
  return parseFloat(getComputedStyle(document.documentElement).fontSize) || 16;
}

export function isNarrow(width: number = window.innerWidth, rem: number = rootPx()): boolean {
  return width < NARROW_REM * rem;
}

function subscribe(changed: () => void): () => void {
  window.addEventListener('resize', changed);
  // The reading size is set on the page element; a change there changes the rem.
  const watch = new MutationObserver(changed);
  watch.observe(document.documentElement, { attributes: true, attributeFilter: ['data-reading-size', 'style'] });
  return () => {
    window.removeEventListener('resize', changed);
    watch.disconnect();
  };
}

export function useNarrow(): boolean {
  return useSyncExternalStore(subscribe, () => isNarrow(), () => false);
}
