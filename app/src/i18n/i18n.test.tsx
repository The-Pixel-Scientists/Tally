// SPDX-License-Identifier: AGPL-3.0-or-later

/// <reference types="node" />
// @vitest-environment jsdom

import { execFileSync } from 'node:child_process';
import { join } from 'node:path';

import { act, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it } from 'vitest';

import { StoreProvider } from '../app/store.tsx';
import { DraftLanguage, LanguageSettings } from '../shell/LanguageSettings.tsx';
import { fromEngine, locale, msg, plural, rich, setLanguage, startLanguage, t, tr, useLanguage } from './index.ts';

afterEach(async () => {
  await act(() => setLanguage('en-GB'));
  localStorage.clear();
});

describe('the translation files', () => {
  it('keep every {value} and every plural form, and the code marks its text so it can be found', () => {
    const app = join(import.meta.dirname, '..', '..');
    // Fails with the list of mistakes; a missing translation is not one.
    expect(execFileSync(process.execPath, [join(app, 'scripts', 'messages.mjs'), '--check'], { encoding: 'utf8', stdio: 'pipe' })).toContain('cy.json');
  });
});

describe('text in a language', () => {
  it('is the English until another is chosen', () => {
    expect(t('Open a file')).toBe('Open a file');
    expect(t('Open {name}?', { name: 'a.csv' })).toBe('Open a.csv?');
    expect(plural(1, '{n} case', '{n} cases')).toBe('1 case');
    expect(plural(1200, '{n} case', '{n} cases')).toBe('1,200 cases');
  });

  it('is Welsh once chosen, with English where there is no translation', async () => {
    await setLanguage('cy');
    expect(locale()).toEqual(['cy', 'en-GB']);
    expect(document.documentElement.lang).toBe('cy');
    expect(t('Open a file')).toBe('Agor ffeil');
    expect(tr(msg('Report'))).toBe('Adroddiad');
    expect(tr('A sentence nobody has translated')).toBe('A sentence nobody has translated');
  });

  it('uses all six Welsh forms for a count', async () => {
    await setLanguage('cy');
    const results = (n: number) => plural(n, '{n} result', '{n} results');
    expect([0, 1, 2, 3, 6, 5].map(results)).toEqual(['0 canlyniad', '1 canlyniad', '2 ganlyniad', '3 chanlyniad', '6 chanlyniad', '5 canlyniad']);
  });

  it('puts parts such as keys where the language wants them', async () => {
    await setLanguage('cy');
    render(<p>{rich('Next time, {keys} {does}.', { keys: <kbd>K</kbd>, does: 'yn agor ffeil' })}</p>);
    expect(screen.getByText('K').parentElement?.textContent).toBe('Y tro nesaf, mae K yn agor ffeil.');
  });

  it('shows the catalogue in the language, and marks the rest of the engine’s text as English', async () => {
    await setLanguage('cy');
    expect(fromEngine('Correlations')).toEqual({ children: 'Cydberthyniadau' });
    expect(fromEngine('Region has 4 categories.')).toEqual({ children: 'Region has 4 categories.', lang: 'en-GB' });
  });

  it('is kept for the next start', async () => {
    await setLanguage('cy');
    expect(localStorage.getItem('tally.language')).toBe('cy');
    await startLanguage();
    expect(locale()).toEqual(['cy', 'en-GB']);
    localStorage.setItem('tally.language', 'xx');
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

  it('changes the words at once and marks a draft for as long as it is in use', async () => {
    const user = userEvent.setup();
    render(<Window />);
    expect(screen.getByText(/The Welsh is a draft/)).toBeTruthy();
    expect(screen.queryByText('Draft translation')).toBeNull();
    await user.click(screen.getByRole('radio', { name: 'Cymraeg (draft)' }));
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Iaith' })).toBeTruthy());
    expect(screen.getByRole('button', { name: /Cyfieithiad drafft/ })).toBeTruthy();
    await user.click(screen.getByRole('radio', { name: 'English' }));
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Language' })).toBeTruthy());
    expect(screen.queryByRole('button', { name: /draft/i })).toBeNull();
  });
});
