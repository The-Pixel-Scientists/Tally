// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The desktop app's window is a web page, and the web view gives it a
// browser's own menu and keys: Back, Refresh, Save as. None of that belongs in
// an app, and a refresh would load the page again under the person's work
// (#397). What helps stays: the menu of a text box, and Copy on words selected
// in a result.

const WRITING = 'textarea, [contenteditable=""], [contenteditable="true"], input:not([type="checkbox"], [type="radio"], [type="button"], [type="submit"], [type="reset"], [type="range"], [type="color"], [type="file"])';

/** Whether a right-click here may open the web view's own menu. */
export function keepsMenu(target: EventTarget | null, selection: Selection | null = window.getSelection()): boolean {
  if (!(target instanceof Element)) return false;
  if (target.closest(WRITING)) return true;
  return selection !== null && !selection.isCollapsed && selection.toString().trim() !== '' && selection.getRangeAt(0).intersectsNode(target);
}

/** F5, Ctrl+R and Cmd+R, with or without Shift. */
export function reloads(e: Pick<KeyboardEvent, 'key' | 'ctrlKey' | 'metaKey' | 'altKey'>): boolean {
  return e.key === 'F5' || (e.key.toLowerCase() === 'r' && (e.ctrlKey || e.metaKey) && !e.altKey);
}

/** Keeps the browser's menu and refresh out of the desktop app. Returns how to stop. */
export function ownWindow(on: Window = window): () => void {
  const menu = (e: MouseEvent) => {
    if (!e.defaultPrevented && !keepsMenu(e.target)) e.preventDefault();
  };
  const key = (e: KeyboardEvent) => {
    if (reloads(e)) e.preventDefault();
  };
  on.addEventListener('contextmenu', menu);
  on.addEventListener('keydown', key, true);
  return () => {
    on.removeEventListener('contextmenu', menu);
    on.removeEventListener('keydown', key, true);
  };
}
