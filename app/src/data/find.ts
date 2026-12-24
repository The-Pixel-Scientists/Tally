// SPDX-License-Identifier: AGPL-3.0-or-later

/** The one box Find types in, whichever view of the file is showing. */
export const FIND_ID = 'find-in-data';
export const findField = 'min-h-control rounded-md border border-edge bg-surface px-2.5 text-sm';

/** The keyboard into Find's box, once it is on the page, with what is there ready to be typed over. */
export function focusFind(): void {
  setTimeout(() => {
    const box = document.getElementById(FIND_ID);
    if (box instanceof HTMLInputElement) {
      box.focus();
      box.select();
    }
  }, 0);
}
