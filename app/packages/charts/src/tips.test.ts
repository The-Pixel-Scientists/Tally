// SPDX-License-Identifier: AGPL-3.0-or-later
import { expect, it } from 'vitest';
import { keepTipsIn } from './tips.ts';

const NS = 'http://www.w3.org/2000/svg';
const box = (left: number, right: number) => () => ({ left, right, top: 0, bottom: 20, width: right - left, height: 20, x: left, y: 0, toJSON: () => ({}) });

/** A pop-up from one place to another, drawn as Plot draws it, over a chart 0 to 400 wide. */
async function shown(left: number, right: number) {
  const holder = document.createElement('div');
  holder.getBoundingClientRect = box(0, 400);
  const svg = document.createElementNS(NS, 'svg');
  svg.getScreenCTM = () => ({ a: 1 }) as DOMMatrix;
  holder.append(svg);
  const stop = keepTipsIn(svg, holder);
  const mark = document.createElementNS(NS, 'g');
  mark.setAttribute('aria-label', 'tip');
  const tip = document.createElementNS(NS, 'g');
  tip.setAttribute('transform', 'translate(50,60)');
  const path = document.createElementNS(NS, 'path');
  path.setAttribute('d', 'M0,0l5,5');
  path.getBoundingClientRect = () => box(...(tip.getAttribute('transform') === 'translate(50,60)' ? ([left, right] as const) : ([0, right - left] as const)))();
  const text = document.createElementNS(NS, 'text');
  text.setAttribute('transform', 'translate(-20,-10)');
  text.getBBox = () => ({ x: 0, y: -12, width: 100, height: 30 }) as DOMRect;
  tip.append(path, text);
  mark.append(tip);
  svg.append(mark);
  await new Promise((r) => setTimeout(r, 0));
  stop();
  return { at: tip.getAttribute('transform'), path: path.getAttribute('d') };
}

it('moves a pop-up that runs over the edge back in, with no arrow at the wrong bar', async () => {
  expect(await shown(-35, 215)).toEqual({ at: 'translate(50,60) translate(35.0,0)', path: 'M-28,-30h116v46h-116z' });
  expect((await shown(300, 440)).at).toBe('translate(50,60) translate(-40.0,0)');
});

it('leaves one that fits as Plot drew it', async () => {
  expect(await shown(20, 250)).toEqual({ at: 'translate(50,60)', path: 'M0,0l5,5' });
});
