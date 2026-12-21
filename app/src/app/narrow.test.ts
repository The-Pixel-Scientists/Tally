// SPDX-License-Identifier: AGPL-3.0-or-later

import { describe, expect, it } from 'vitest';

import { isNarrow } from './narrow.ts';

describe('isNarrow', () => {
  it('counts the text size, so a larger reading size folds the side column sooner', () => {
    expect(isNarrow(1280, 16)).toBe(false);
    expect(isNarrow(640, 16)).toBe(true);
    expect(isNarrow(1024, 16)).toBe(false);
    expect(isNarrow(1024, 22)).toBe(true);
  });
});
