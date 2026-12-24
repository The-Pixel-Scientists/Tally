// SPDX-License-Identifier: AGPL-3.0-or-later

/** The one box Find types in, whichever view of the file is showing. */
export const FIND_ID = 'find-in-data';
export const findField = 'min-h-control rounded-md border border-edge bg-surface px-2.5 text-sm';

function toBox(): void {
  const box = document.getElementById(FIND_ID);
  if (box instanceof HTMLInputElement) {
    box.focus();
    box.select();
  }
}

/**
 * The keyboard into Find's box, with what is there ready to be typed over: at
 * once where the box is on the page, so that the next key typed goes to it and
 * not into the data, and again after a menu that closes has handed the focus on.
 */
export function focusFind(): void {
  toBox();
  const box = document.getElementById(FIND_ID);
  if (!box || document.activeElement !== box) setTimeout(toBox, 0);
}
