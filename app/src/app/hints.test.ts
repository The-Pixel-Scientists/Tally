// SPDX-License-Identifier: AGPL-3.0-or-later

import { afterEach, beforeEach, describe, expect, it } from 'vitest';

import { MOST_SHOWINGS, QUIET_MS, dismissHint, hintAfterClick, learnt, reloadHints } from './hints.ts';
import { renderHook } from '@testing-library/react';
import { useHint } from './hints.ts';

const click = { detail: 1 };
const shown = () => renderHook(() => useHint()).result.current;

describe('shortcut hints', () => {
  beforeEach(() => {
    localStorage.clear();
    reloadHints();
  });
  afterEach(() => dismissHint());

  it('hints after a click, but not after a key press on the button', () => {
    hintAfterClick('run', { detail: 0 }, 0);
    expect(shown()).toBeNull();
    hintAfterClick('run', click, 0);
    expect(shown()?.does).toMatch(/runs the analysis/);
  });

  it('waits ten minutes before the same hint again', () => {
    hintAfterClick('open', click, 0);
    dismissHint();
    hintAfterClick('open', click, QUIET_MS - 1);
    expect(shown()).toBeNull();
    hintAfterClick('open', click, QUIET_MS);
    expect(shown()?.command).toBe('open');
  });

  it('stops after a few showings, and for good once the shortcut is used', () => {
    for (let i = 0; i < MOST_SHOWINGS; i++) hintAfterClick('report', click, i * QUIET_MS);
    dismissHint();
    hintAfterClick('report', click, 99 * QUIET_MS);
    expect(shown()).toBeNull();
    learnt('data');
    reloadHints();
    hintAfterClick('data', click, 0);
    expect(shown()).toBeNull();
  });
});
