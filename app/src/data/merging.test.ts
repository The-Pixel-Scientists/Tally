// SPDX-License-Identifier: AGPL-3.0-or-later
import { describe, expect, it } from 'vitest';

import { backAsItWas, mergingOf, putTogether, settled } from './merging.ts';

describe('answers put together', () => {
  const none = mergingOf('');
  it('go under a name, and out of the one they were under', () => {
    const agree = putTogether({ ...none, ticked: [4, 5] }, ' Agree ');
    expect(agree).toEqual({ to: [{ from: [4, 5], name: 'Agree' }], ticked: [], call: '' });
    expect(putTogether({ ...agree, ticked: [3] }, 'Agree').to).toEqual([{ from: [4, 5, 3], name: 'Agree' }]);
    expect(putTogether({ ...agree, ticked: [5, 1] }, '').to).toEqual([{ from: [4], name: 'Agree' }, { from: [5, 1], name: '' }]);
    expect(backAsItWas(putTogether({ ...none, ticked: ['Hull'] }, 'Elsewhere'), 'Hull').to).toEqual([]);
  });
  it('count when they are ticked and named, whether or not the button was pressed', () => {
    expect(settled({ ...none, ticked: [4, 5], call: 'Agree' })).toEqual([{ from: [4, 5], name: 'Agree' }]);
    expect(settled({ ...none, ticked: [4, 5] })).toEqual([]);
  });
});
