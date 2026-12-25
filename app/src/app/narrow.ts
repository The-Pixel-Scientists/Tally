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

// Asking for it makes the browser lay the page out there and then, so it is kept until something says that it may have changed.
let kept = 0;
let watching = 0;

function rootPx(): number {
  if (!kept || !watching) kept = parseFloat(getComputedStyle(document.documentElement).fontSize) || 16;
  return kept;
}

export function isNarrow(width: number = window.innerWidth, rem: number = rootPx()): boolean {
  return width < NARROW_REM * rem;
}

function subscribe(tell: () => void): () => void {
  const changed = () => {
    kept = 0;
    tell();
  };
  watching++;
  window.addEventListener('resize', changed);
  // The reading size is set on the page element; a change there changes the rem.
  const watch = new MutationObserver(changed);
  watch.observe(document.documentElement, { attributes: true, attributeFilter: ['data-reading-size', 'style'] });
  return () => {
    watching--;
    window.removeEventListener('resize', changed);
    watch.disconnect();
  };
}

export function useNarrow(): boolean {
  return useSyncExternalStore(subscribe, () => isNarrow(), () => false);
}
