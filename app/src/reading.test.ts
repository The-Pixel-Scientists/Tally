// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Reading settings (principles 6 and 7): reading.css must hold the same light
// colours as fairfold/tokens.css and tally.css, and the settings must reach
// the page element and outlast a restart.

/// <reference types="node" />

import { readFileSync } from 'node:fs';
import { join } from 'node:path';

import { afterEach, describe, expect, it } from 'vitest';

import { READING_DEFAULT, reloadReading, setReading } from './app/reading.ts';

const read = (path: string) => readFileSync(join(import.meta.dirname, path), 'utf8');
const DARK = ":root[data-scheme='dark']";
const light = (css: string) => css.slice(0, css.indexOf(DARK));

function colours(css: string): Map<string, string> {
  const found = new Map<string, string>();
  for (const [, name, value] of css.matchAll(/--color-([a-z0-9-]+):\s*(#[0-9a-f]{6})\s*;/gi)) {
    if (name && value) found.set(name, value.toLowerCase());
  }
  return found;
}

describe('reading.css', () => {
  const lightTokens = new Map([...colours(light(read('fairfold/tokens.css'))), ...colours(light(read('tally.css')))]);
  const css = read('reading.css');
  const block = css.slice(css.indexOf("[data-reading-page='light']"), css.indexOf('}', css.indexOf("[data-reading-page='light']")));
  const kept = colours(block);

  it('keeps every light colour, at its light value', () => {
    expect(kept.size).toBeGreaterThan(20);
    for (const [name, value] of lightTokens) expect([name, kept.get(name)]).toEqual([name, value]);
    for (const name of kept.keys()) expect(lightTokens.has(name)).toBe(true);
  });

  it('scales text for every larger size', () => {
    for (const size of ['large', 'larger', 'largest']) expect(css).toContain(`[data-reading-size='${size}']`);
  });
});

describe('reading settings', () => {
  afterEach(() => {
    localStorage.clear();
    reloadReading();
  });

  it('starts at the defaults and puts them on the page', () => {
    localStorage.clear();
    reloadReading();
    expect(document.documentElement.dataset.readingSize).toBe(READING_DEFAULT.size);
    expect(document.documentElement.dataset.readingPage).toBe('light');
  });

  it('applies a change and keeps it for the next start', () => {
    setReading({ size: 'larger', font: 'serif', page: 'follow' });
    expect(document.documentElement.dataset.readingSize).toBe('larger');
    expect(document.documentElement.dataset.readingFont).toBe('serif');
    expect(JSON.parse(localStorage.getItem('tally.reading')!)).toEqual({ size: 'larger', font: 'serif', page: 'follow' });
    reloadReading();
    expect(document.documentElement.dataset.readingFont).toBe('serif');
  });

  it('ignores a kept value it does not know', () => {
    localStorage.setItem('tally.reading', JSON.stringify({ size: 'huge', font: 'comic' }));
    reloadReading();
    expect(document.documentElement.dataset.readingSize).toBe('standard');
    expect(document.documentElement.dataset.readingFont).toBe('tally');
  });
});
