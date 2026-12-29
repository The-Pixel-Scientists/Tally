// SPDX-License-Identifier: AGPL-3.0-or-later
import { expect, it } from 'vitest';

import { headingOf, inAList } from './heading.ts';

it.each([
  ['Sign_ups', 'Sign-ups', 'Sign-ups'],
  ['Spend', 'Spend (£)', 'Spend (£)'],
  ['Region', 'Région', 'Région'],
  ['q1', 'How old are you?', 'q1'],
  ['Score_2', 'Score', 'Score_2'], // the second of two columns with one heading
  ['How_likely_are_you_to_recommend_this_organisation_to_a_frien', 'How likely are you to recommend this organisation to a friend?', 'How likely are you to recommend this organisation to a friend?'],
  ['age', '', 'age'],
])('puts %s, labelled %s, under %s in Basic', (name, label, shown) => {
  expect(headingOf({ name, label }, 'basic')).toBe(shown);
  expect(headingOf({ name, label }, 'expert')).toBe(name);
});

it.each([
  ['Price', 'Price (£)', 'Price (£)'],
  ['still_owed', 'Still owed (£)', 'Still owed (£)'],
  ['Price_2', 'Price ($)', 'Price_2 (Price ($))'], // the second of two prices, so the name tells them apart
  ['engagement', 'engagement (mean of 8 questions)', 'engagement (mean of 8 questions)'],
  ['q1', 'How old are you?', 'q1 (How old are you?)'],
  ['Town', 'Town', 'Town'],
  ['Town', ' Town ', 'Town'],
  ['age', '', 'age'],
])('lists %s, labelled %s, as %s', (name, label, shown) => {
  expect(inAList({ name, label })).toBe(shown);
});
