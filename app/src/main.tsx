// SPDX-License-Identifier: AGPL-3.0-or-later

import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';

import './styles.css';
import { App } from './app/App.tsx';
import { applyReading } from './app/reading.ts';
import { startLanguage, useLanguage } from './i18n/index.ts';

// Before the first paint, so the page never shows at the wrong size.
applyReading();

/** Draws the whole window again when the language changes, keeping everything in it as it was. */
function InLanguage() {
  useLanguage();
  return <App />;
}

void startLanguage().then(() =>
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <InLanguage />
    </StrictMode>,
  ),
);
