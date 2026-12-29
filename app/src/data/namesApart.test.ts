// SPDX-License-Identifier: AGPL-3.0-or-later
import { expect, test } from 'vitest';

import { namesApart } from './namesApart.ts';

test.each([
  ['Member survey October 2026', 'Member survey November 2026', 'October 2026', 'November 2026'],
  ['staff_survey_2025', 'staff_survey_2026', '2025', '2026'],
  ['Survey wave 1', 'Survey wave 2', 'wave 1', 'wave 2'],
  ['Leeds survey', 'York survey', 'Leeds', 'York'],
  ['Before the launch', 'After the launch', 'Before', 'After'],
  ['results-2026-10-29', 'results-2026-11-29', 'results-2026-10-29', 'results-2026-11-29'],
  ['Survey', 'Survey November', 'Survey', 'Survey November'],
  ['Job club - before the course(1-34)', 'Job club - after the course(1-31)', 'before', 'after'],
  ['Event feedback(1-64)', 'Event feedback(1-80)', 'feedback(1-64)', 'feedback(1-80)'],
  ['HR survey', 'IT survey', 'HR survey', 'IT survey'],
  ['1 Members', '2 Members', '1 Members', '2 Members'],
  ['Members', 'Visitors', 'Members', 'Visitors'],
  ['Members', 'members', 'Members', 'members'],
  ['', 'Members', '', 'Members'],
])('%s and %s are told apart by %s and %s', (a, b, one, two) => {
  expect(namesApart(a, b)).toEqual([one, two]);
});
