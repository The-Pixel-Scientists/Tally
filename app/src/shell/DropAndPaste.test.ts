// SPDX-License-Identifier: AGPL-3.0-or-later
import { expect, test } from 'vitest';

import { looksLikeTable } from './DropAndPaste.tsx';

test.each([
  ['a spreadsheet', 'Name\tAge\nAnn\t31'],
  ['a file of commas', 'Name,Age\nAnn,31'],
  ['semicolons', 'Name;Age\nAnn;31'],
  ["an assistant's answer", '| Name | Age |\n|---|---|\n| Ann | 31 |'],
  ['a report, lined up with spaces', 'Region  Units\nNorth East  12\nSouth  14'],
  ['a PDF', 'Name Visits Spent\nAnn 3 £12.50\nBob 5 £8.00'],
  ['one column', 'Name\nAnn\nBob'],
])('a table from %s', (_, text) => {
  expect(looksLikeTable(text)).toBe(true);
});

test.each([
  ['a word', 'Ann'],
  ['two words, one to a line', 'Name\nAnn'],
  ['a letter', 'Dear Ann\nThank you for coming on Friday.\nIt was good to see you.'],
  ['prose', 'The first of these lines is a good deal longer than any heading of a column would be\nand so is this\nand this'],
])('%s is no table', (_, text) => {
  expect(looksLikeTable(text)).toBe(false);
});
