// SPDX-License-Identifier: AGPL-3.0-or-later

import { describe, expect, it } from 'vitest';

import { score } from './CommandPalette.tsx';

describe('score', () => {
  it('puts the phrase as typed first, ignoring hyphens', () => {
    expect(score('Independent-samples t-test', 't test')).toBeGreaterThan(score('Tests of normality', 't test'));
  });

  it('needs every word', () => {
    expect(score('Crosstabs', 'cross chi')).toBe(0);
    expect(score('Crosstabs', 'cross')).toBeGreaterThan(0);
  });
});
