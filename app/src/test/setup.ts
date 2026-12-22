// SPDX-License-Identifier: AGPL-3.0-or-later

import { cleanup, configure } from '@testing-library/react';
import { afterEach } from 'vitest';

afterEach(() => {
  cleanup();
});

// A findBy or waitFor gives up after one second by default. A busy or slow
// machine can take longer than that over one step of a long test, when
// nothing is wrong (#237). Waiting longer costs nothing when the answer comes
// sooner, and a real failure still fails.
configure({ asyncUtilTimeout: 4000 });

// ProseMirror, under the note editor (#93), measures text where jsdom has no layout.
const noRects = () => Object.assign([], { item: () => null }) as unknown as DOMRectList;
const zeroRect = () => ({ x: 0, y: 0, top: 0, left: 0, right: 0, bottom: 0, width: 0, height: 0, toJSON: () => ({}) }) as DOMRect;
Range.prototype.getClientRects ??= noRects;
Range.prototype.getBoundingClientRect ??= zeroRect;
Element.prototype.getClientRects ??= noRects;
(Node.prototype as unknown as { getClientRects?: () => DOMRectList }).getClientRects ??= noRects;
document.elementFromPoint ??= () => null;
