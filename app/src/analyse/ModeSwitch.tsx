// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Basic or Expert: how the person chooses an analysis. A pair of radio
// buttons, so arrow keys move between them as in any radio group.

import { useRef } from 'react';
import type { KeyboardEvent } from 'react';

import { cx } from '../fairfold/cx.ts';
import { useStore } from '../app/store.tsx';
import type { Mode } from '../app/store.tsx';

const MODES: { id: Mode; label: string; about: string }[] = [
  { id: 'basic', label: 'Basic', about: 'Tally walks you to the right test' },
  { id: 'expert', label: 'Expert', about: 'Choose any analysis and every setting' },
];

export function ModeSwitch({ className }: { className?: string }) {
  const { mode, setMode } = useStore();
  const buttons = useRef<(HTMLButtonElement | null)[]>([]);

  const onKey = (e: KeyboardEvent) => {
    if (!['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown'].includes(e.key)) return;
    e.preventDefault();
    const next = mode === 'basic' ? 'expert' : 'basic';
    setMode(next);
    buttons.current[MODES.findIndex((m) => m.id === next)]?.focus();
  };

  return (
    <div role="radiogroup" aria-label="How to choose an analysis" onKeyDown={onKey} className={cx('inline-flex rounded-lg border border-divider bg-sunken p-0.5', className)}>
      {MODES.map((m, i) => {
        const on = m.id === mode;
        return (
          <button
            key={m.id}
            ref={(el) => {
              buttons.current[i] = el;
            }}
            type="button"
            role="radio"
            aria-checked={on}
            tabIndex={on ? 0 : -1}
            title={m.about}
            onClick={() => setMode(m.id)}
            className={cx(
              'rounded-md px-3 py-1 text-sm transition-colors duration-(--motion-fast)',
              on ? 'bg-surface font-semibold text-ink shadow-(--shadow-raised)' : 'text-muted hover:text-ink',
            )}
          >
            {m.label}
          </button>
        );
      })}
    </div>
  );
}
