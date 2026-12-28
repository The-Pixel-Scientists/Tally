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

  it('leaves out how to answer before what is asked', () => {
    const stay = 'Q9. On a scale of 0 to 10, how likely are you to be here in a year?';
    expect(cutApart(stay, [], 60)).toBe('Q9. How likely are you to be here in a year?');
    expect(cutApart(stay, [], 90)).toBe(stay);
    expect(cutApart('On a scale from 1 to 5, where 1 is poor, and 5 is excellent, how was the food at lunch?', [], 60)).toBe('How was the food at lunch?');
    expect(cutApart('To what extent do you agree or disagree that the office is clean and tidy?', [], 60)).toBe('The office is clean and tidy?');
    // Two that would then read the same stay as they are.
    const [now, then] = ['On a scale of 1 to 5, how was the food at lunch today?', 'On a scale of 1 to 10, how was the food at lunch today?'];
    expect(cutApart(now, [then], 45)).not.toBe(cutApart(then, [now], 45));
  });

  it('gives up on names it cannot tell apart', () => {
    expect(cutApart('x'.repeat(40), ['x'.repeat(40)], 20)).toBe(`${'x'.repeat(19)}…`);
  });
});
