// SPDX-License-Identifier: AGPL-3.0-or-later
import { describe, expect, it } from 'vitest';

import { cutApart } from './cutApart.ts';

const before = 'How_confident_do_you_feel_about_managing_your_money_before_the_workshop';
const after = before.replace('before', 'after');

describe('cutApart', () => {
  it('leaves a name that fits', () => {
    expect(cutApart('age', [before], 20)).toBe('age');
  });

  it('cuts the end when nothing else begins the same way', () => {
    expect(cutApart(before, ['age', 'income'], 20)).toBe('How_confident_do…');
  });

  it('cuts after a whole word, and a long word inside', () => {
    expect(cutApart('How likely are you to recommend us to a friend?', [], 32)).toBe('How likely are you to recommend…');
    expect(cutApart('How likely are you to recommend us to a friend?', [], 31)).toBe('How likely are you to…');
    expect(cutApart('Pay (per month, before tax)', [], 6)).toBe('Pay…');
    expect(cutApart('Unternehmensverantwortung heute', [], 20)).toBe('Unternehmensverantw…');
  });

  it('cuts the middle to keep the word that differs', () => {
    expect(cutApart(before, ['age', after], 28)).toBe('How…before_the_workshop');
    expect(cutApart(after, ['age', before], 28)).toBe('How…after_the_workshop');
    // More of the beginning where there is room, and the same amount in both.
    expect(cutApart(before, ['age', after], 40)).toBe('How_confident_do_you…before_the_workshop');
    expect(cutApart(after, ['age', before], 40)).toBe('How_confident_do_you…after_the_workshop');
    expect(cutApart(before, [after], 20)).toBe('How…before_the…');
  });

  it('keeps each word that differs when there is more than one', () => {
    const asked = (which: string, what: string) => `Thinking of the ${which} workshop you came to, how satisfied were you with the ${what} overall?`;
    const all = ['first', 'second'].flatMap((w) => ['room', 'speaker'].map((x) => asked(w, x)));
    const cut = all.map((a) => cutApart(a, all.filter((b) => b !== a), 60));
    expect(cut[0]).toBe('Thinking of the… first… room overall?');
    expect(new Set(cut).size).toBe(4);
  });

  it('gives up on names it cannot tell apart', () => {
    expect(cutApart('x'.repeat(40), ['x'.repeat(40)], 20)).toBe(`${'x'.repeat(19)}…`);
  });
});
