// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The method in a few lines of code under a result: Python, and R for the
// analyses that have it. The language chosen under one result is the one
// under all of them, and the one next time.

import { useState, useSyncExternalStore } from 'react';

import { cx } from '../fairfold/cx.ts';
import type { Result } from '../engine/types.ts';
import { t } from '../i18n/index.ts';
import { Icon } from '../ui/icons.tsx';

type Language = 'python' | 'r';

const KEY = 'tally.code';
// Names of languages, the same in every tongue.
const NAMES: Record<Language, string> = { python: 'Python', r: 'R' };
const listeners = new Set<() => void>();
let chosen: Language | undefined;

function current(): Language {
  if (!chosen) {
    try {
      chosen = localStorage.getItem(KEY) === 'r' ? 'r' : 'python';
    } catch {
      chosen = 'python';
    }
  }
  return chosen;
}

function choose(language: Language) {
  chosen = language;
  try {
    localStorage.setItem(KEY, language);
  } catch {
    // Kept for this session only.
  }
  for (const listener of listeners) listener();
}

const subscribe = (listener: () => void) => {
  listeners.add(listener);
  return () => listeners.delete(listener);
};

const small = 'inline-flex min-h-target items-center gap-1.5 rounded-md px-2.5 text-sm text-muted hover:bg-sunken hover:text-ink aria-pressed:bg-accent-soft aria-pressed:text-accent';

export function MethodCode({ result }: { result: Pick<Result, 'code' | 'r'> }) {
  const wanted = useSyncExternalStore(subscribe, current);
  const [copied, setCopied] = useState(false);
  const language: Language = result.r ? wanted : 'python';
  const lines = language === 'r' ? result.r! : result.code;
  return (
    <details className="group rounded-md border border-divider bg-canvas">
      <summary className="flex min-h-control cursor-pointer list-none items-center gap-2 px-3 text-sm font-medium text-muted hover:text-ink">
        <Icon name="chevron" className="transition-transform duration-(--motion-fast) group-open:rotate-90" />
        <Icon name="code" />
        {result.r ? t('The method in Python or R') : t('The method in Python')}
      </summary>
      <div className="flex items-center gap-1 border-t border-divider px-3 py-1.5">
        {result.r &&
          (['python', 'r'] as const).map((l) => (
            <button key={l} type="button" aria-pressed={language === l} onClick={() => choose(l)} className={small}>
              {NAMES[l]}
            </button>
          ))}
        <button
          type="button"
          onClick={() => {
            void navigator.clipboard?.writeText(lines).then(() => {
              setCopied(true);
              setTimeout(() => setCopied(false), 1600);
            });
          }}
          className={cx(small, 'ml-auto')}
        >
          <Icon name={copied ? 'check' : 'copy'} />
          <span aria-live="polite">{copied ? t('Copied') : t('Copy these lines')}</span>
        </button>
      </div>
      <pre className="tally-code max-h-96 overflow-auto border-t border-divider px-4 py-3 text-ink">{lines}</pre>
    </details>
  );
}
