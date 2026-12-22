// SPDX-License-Identifier: AGPL-3.0-or-later

import { describe, expect, it } from 'vitest';

import { pastedFigures } from './pasted.ts';

const down = (text: string, boxes = 9) => {
  const read = pastedFigures(text, Array.from({ length: boxes }, (_, i) => `Category ${'ABCDEFGHI'[i]}`), 0);
  return 'problem' in read ? read.problem : [...read.at.values()];
};

describe('reading a pasted column', () => {
  it('takes the last number of each line', () => {
    expect(down('18 to 24\t11.2\r\n25 to 34\t16.9 %\n')).toEqual([11.2, 16.9]);
    expect(down('18 to 24 11.2\n25 to 34 16.9')).toEqual([11.2, 16.9]);
    expect(down('Wales\t2021\t5.4\nScotland\t2021\t8.1')).toEqual([5.4, 8.1]);
  });

  it('knows a comma that groups thousands from one before decimals', () => {
    expect(down('1,204,000\n980,500')).toEqual([1204000, 980500]);
    expect(down('1 204 000\n980 500\n12')).toEqual([1204000, 980500, 12]);
    expect(down('1.204.000\n12')).toEqual([1204000, 12]);
    expect(down('11,2\n16,9\n0,125')).toEqual([11.2, 16.9, 0.125]);
    expect(down('16,925\n11,2')).toEqual([16.925, 11.2]);
    expect(down('1.204,5\n980,25')).toEqual([1204.5, 980.25]);
    expect(down('1,204.5\n980.25')).toEqual([1204.5, 980.25]);
  });

  it('leaves a heading out', () => {
    expect(down('Region\n20\n30')).toEqual([20, 30]);
    expect(down('Census 2021\n20\n30')).toEqual([20, 30]);
    expect(down('Region\tCensus 2021\nWales\t20\nScotland\t30')).toEqual([20, 30]);
  });

  it('keeps the place of a line with no figure', () => {
    expect(down('20\n\n30')).toEqual([20, null, 30]);
    expect(down('\n20\n30\n\n')).toEqual([null, 20, 30]);
    expect(down('Wales\t20\nScotland\tn/a\nEngland\t30')).toEqual([20, null, 30]);
  });

  it('goes by name where the names are the categories', () => {
    const at = (text: string, from = 0) => pastedFigures(text, ['18-24', '25-34', '35 and over'], from);
    expect(at('35 and over\t60\n18–24\t15\n25–34\t25', 1)).toEqual({ at: new Map([[2, 60], [0, 15], [1, 25]]) });
    expect(at('18-24\t15\n18-24\t25')).toEqual({ problem: expect.stringContaining('“18-24” is there more than once') });
    // One spelt another way, in its place.
    expect(at('18-24\t15\n25-34\t25\n35+\t60')).toEqual({ at: new Map([[0, 15], [1, 25], [2, 60]]) });
    expect(at('35+\t60\n18-24\t15\n25-34\t25')).toEqual({ problem: expect.stringContaining('“35+” is in what you pasted but is not one') });
  });

  it('does not take the end of a name for thousands', () => {
    expect(down('16 to 24 650\n25 to 34 720\n65 and over 300')).toContain('not clear where the figure begins in “16 to 24 650”');
    expect(down('London 8 866 000\nWales 3 107 500')).toContain('“London 8 866 000”');
    expect(down('Census 2021 650\nCensus 2011 720')).toEqual([650, 720]);
    expect(down('Wales 3,107,500\nLondon 8,866,000')).toEqual([3107500, 8866000]);
    // The categories' own names settle it, either way.
    const at = (text: string) => pastedFigures(text, ['16 to 24', '25 to 34', '65 and over'], 0);
    expect(at('16 to 24 650\n25 to 34 720\n65 and over 1 300')).toEqual({ at: new Map([[0, 650], [1, 720], [2, 1300]]) });
  });

  it('refuses what does not fit', () => {
    expect(down('1\n2\n3', 2)).toContain('You pasted 3 figures and there are 2 boxes');
    expect(down('Wales\nScotland')).toBe('There are no figures in what you pasted.');
    expect(down('Wales\t1\nScotland\t2\nTotal\t3', 2)).toEqual([1, 2]);
  });
});
