// SPDX-License-Identifier: AGPL-3.0-or-later
import { afterEach, describe, expect, it } from 'vitest';

import { ownWindow } from './ownWindow.ts';

let stop: () => void;
afterEach(() => {
  stop();
  document.body.innerHTML = '';
  window.getSelection()?.removeAllRanges();
});

/** Whether the web view would go on to do its own thing. */
const goesOn = (selector: string, event: Event) => document.querySelector(selector)!.dispatchEvent(event);
const rightClick = (selector: string) => goesOn(selector, new MouseEvent('contextmenu', { bubbles: true, cancelable: true }));
const press = (init: KeyboardEventInit) => goesOn('p', new KeyboardEvent('keydown', { bubbles: true, cancelable: true, ...init }));

describe('the desktop app’s own window (#397)', () => {
  it('has no browser menu but in a text box and on selected words', () => {
    document.body.innerHTML =
      '<p>Of the 700, <b>52%</b> agreed.</p><table><tbody><tr><td>12</td></tr></tbody></table><input id="name"><input id="tick" type="checkbox"><textarea></textarea><div contenteditable="true"><i>note</i></div>';
    stop = ownWindow();
    for (const place of ['p', 'td', '#tick', 'b']) expect(rightClick(place), place).toBe(false);
    for (const place of ['#name', 'textarea', 'i']) expect(rightClick(place), place).toBe(true);
    window.getSelection()!.selectAllChildren(document.querySelector('p')!);
    expect(rightClick('b'), 'Copy, for the words selected').toBe(true);
    expect(rightClick('td'), 'elsewhere there is still nothing to copy').toBe(false);
  });

  it('does not load the page again under someone’s work', () => {
    document.body.innerHTML = '<p>x</p>';
    stop = ownWindow();
    for (const key of [{ key: 'F5' }, { key: 'r', ctrlKey: true }, { key: 'R', ctrlKey: true, shiftKey: true }, { key: 'r', metaKey: true }]) expect(press(key)).toBe(false);
    for (const key of [{ key: 'r' }, { key: 'c', ctrlKey: true }, { key: 'r', ctrlKey: true, altKey: true }]) expect(press(key)).toBe(true);
  });
});
