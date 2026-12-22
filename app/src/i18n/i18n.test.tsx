// SPDX-License-Identifier: AGPL-3.0-or-later

/// <reference types="node" />
// @vitest-environment jsdom

import { execFileSync } from 'node:child_process';
import { join } from 'node:path';

import { act, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';

import { StoreProvider } from '../app/store.tsx';
import { DraftLanguage, LanguageSettings } from '../shell/LanguageSettings.tsx';
import { LANGUAGES, fromEngine, locale, msg, plural, rich, setLanguage, startLanguage, t, tr, useLanguage } from './index.ts';

/** A second language for these tests alone: Tally itself has only English. */
const POLISH = {
  code: 'pl',
  name: 'Polski',
  draft: true,
  load: async () => ({
    'Open a file': 'Otwórz plik',
    Report: 'Raport',
    Language: 'Język',
    Correlations: 'Korelacje',
    'Next time, {keys} {does}.': '{keys} {does} następnym razem.',
    '{n} results': { one: '{n} wynik', few: '{n} wyniki', many: '{n} wyników', other: '{n} wyniku' },
  }),
};

beforeEach(() => {
  LANGUAGES.push(POLISH);
});

afterEach(async () => {
  await act(() => setLanguage('en-GB'));
  LANGUAGES.splice(1);
  localStorage.clear();
});

describe('the translation files', () => {
  it('keep every {value} and every plural form, and the code marks its text so it can be found', () => {
    const app = join(import.meta.dirname, '..', '..');
    // Fails with the list of mistakes; a missing translation is not one.
    expect(execFileSync(process.execPath, [join(app, 'scripts', 'messages.mjs'), '--check'], { encoding: 'utf8', stdio: 'pipe' })).toContain('can be translated');
  });
});

describe('text in a language', () => {
  it('is the English until another is chosen', () => {
    expect(t('Open a file')).toBe('Open a file');
    expect(t('Open {name}?', { name: 'a.csv' })).toBe('Open a.csv?');
    expect(plural(1, '{n} case', '{n} cases')).toBe('1 case');
    expect(plural(1200, '{n} case', '{n} cases')).toBe('1,200 cases');
  });

  it('is another language once chosen, with English where there is no translation', async () => {
    await setLanguage('pl');
    expect(locale()).toEqual(['pl', 'en-GB']);
    expect(document.documentElement.lang).toBe('pl');
    expect(t('Open a file')).toBe('Otwórz plik');
    expect(tr(msg('Report'))).toBe('Raport');
    expect(tr('A sentence nobody has translated')).toBe('A sentence nobody has translated');
  });

  it('uses each of the language’s own forms for a count', async () => {
    await setLanguage('pl');
    const results = (n: number) => plural(n, '{n} result', '{n} results');
    expect([0, 1, 2, 5, 22].map(results)).toEqual(['0 wyników', '1 wynik', '2 wyniki', '5 wyników', '22 wyniki']);
  });

  it('puts parts such as keys where the language wants them', async () => {
    await setLanguage('pl');
    render(<p>{rich('Next time, {keys} {does}.', { keys: <kbd>K</kbd>, does: 'otwiera plik' })}</p>);
    expect(screen.getByText('K').parentElement?.textContent).toBe('K otwiera plik następnym razem.');
  });

  it('shows the catalogue in the language, and marks the rest of the engine’s text as English', async () => {
    await setLanguage('pl');
    expect(fromEngine('Correlations')).toEqual({ children: 'Korelacje' });
    expect(fromEngine('Region has 4 categories.')).toEqual({ children: 'Region has 4 categories.', lang: 'en-GB' });
  });

  it('is kept for the next start, and is English when that language is gone', async () => {
    await setLanguage('pl');
    expect(localStorage.getItem('tally.language')).toBe('pl');
    await startLanguage();
    expect(locale()).toEqual(['pl', 'en-GB']);
    localStorage.setItem('tally.language', 'cy');
    await startLanguage();
    expect(locale()[0]).toBe('en-GB');
  });
});

describe('the language in Preferences', () => {
  function Window() {
    useLanguage();
    return (
      <StoreProvider>
        <LanguageSettings />
        <DraftLanguage onPreferences={() => undefined} />
      </StoreProvider>
    );
  }

  it('is not offered while English is the only one', () => {
    LANGUAGES.pop();
    render(<Window />);
    expect(screen.queryByRole('radiogroup')).toBeNull();
  });

  it('changes the words at once and marks a draft for as long as it is in use', async () => {
    const user = userEvent.setup();
    render(<Window />);
    expect(screen.getByText(/No fluent speaker has checked a draft/)).toBeTruthy();
    expect(screen.queryByText('Draft translation')).toBeNull();
    await user.click(screen.getByRole('radio', { name: 'Polski (draft)' }));
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Język' })).toBeTruthy());
    expect(screen.getByRole('button', { name: /Draft translation/ })).toBeTruthy();
    await user.click(screen.getByRole('radio', { name: 'English' }));
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Language' })).toBeTruthy());
    expect(screen.queryByRole('button', { name: /draft/i })).toBeNull();
  });
});
