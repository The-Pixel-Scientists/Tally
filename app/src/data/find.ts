// SPDX-License-Identifier: AGPL-3.0-or-later

import { flushSync } from 'react-dom';

/** The one box Find types in, whichever view of the file is showing. */
export const FIND_ID = 'find-in-data';
export const findField = 'min-h-control rounded-md border border-edge bg-surface px-2.5 text-sm';

/**
 * Opens Find with the keyboard in its box, and what is there ready to be typed
 * over. The box is drawn and has the keyboard before this returns: were it
 * left for a moment later, the first letters of someone who types straight on
 * from Ctrl+F would go to the grid, or be typed over.
 */
export function openFind(show: () => void): void {
  flushSync(show);
  if (intoBox()) return;
  // Asked for from another view, the box may come one step later.
  setTimeout(intoBox, 0);
}

function intoBox(): boolean {
  const box = document.getElementById(FIND_ID);
  if (!(box instanceof HTMLInputElement)) return false;
  box.focus();
  box.select();
  return true;
}
