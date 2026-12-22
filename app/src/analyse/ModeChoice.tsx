// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Basic or Expert: how the person chooses an analysis. Asked once, on first
// open, and changed afterwards in Preferences. A radio group of two cards,
// so arrow keys move between them as in any radio group.

import { useRef } from 'react';
import type { KeyboardEvent } from 'react';

import { cx } from '../fairfold/cx.ts';
import type { Mode } from '../app/store.tsx';
import { msg, tr } from '../i18n/index.ts';

export const MODES: { id: Mode; label: string; about: string }[] = [
  { id: 'basic', label: msg('Basic'), about: msg('Tally walks you from your question to the right test, a step at a time, and explains its choice.') },
  { id: 'expert', label: msg('Expert'), about: msg('Choose any of the analyses yourself, with every setting in view.') },
];

export function ModeChoice({ value, onChange, label }: { value: Mode | null; onChange: (mode: Mode) => void; label: string }) {
  const buttons = useRef<(HTMLButtonElement | null)[]>([]);
  const at = Math.max(0, MODES.findIndex((m) => m.id === value));

  const onKey = (e: KeyboardEvent) => {
    if (!['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown'].includes(e.key)) return;
    e.preventDefault();
    const next = MODES[(at + 1) % MODES.length]!;
    onChange(next.id);
    buttons.current[MODES.indexOf(next)]?.focus();
  };

  return (
    <div role="radiogroup" aria-label={label} onKeyDown={onKey} className="grid gap-3 sm:grid-cols-2">
      {MODES.map((m, i) => {
        const on = m.id === value;
        return (
          <button
            key={m.id}
            ref={(el) => {
              buttons.current[i] = el;
            }}
            type="button"
            role="radio"
            aria-checked={on}
            tabIndex={i === at ? 0 : -1}
            onClick={() => onChange(m.id)}
            className={cx(
              'flex flex-col gap-1 rounded-lg border bg-surface p-4 text-left transition-colors duration-(--motion-fast) hover:border-edge',
              on ? 'border-accent ring-1 ring-accent' : 'border-divider',
            )}
          >
            <span className="flex items-center gap-2 font-semibold">
              <span aria-hidden="true" className={cx('inline-flex size-4 items-center justify-center rounded-full border', on ? 'border-accent' : 'border-edge')}>
                {on && <span className="size-2 rounded-full bg-accent" />}
              </span>
              {tr(m.label)}
            </span>
            <span className="text-sm text-muted">{tr(m.about)}</span>
          </button>
        );
      })}
    </div>
  );
}
