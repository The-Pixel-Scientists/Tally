// SPDX-License-Identifier: AGPL-3.0-or-later

import { renderHook, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import { usePreview } from '../analyse/usePreview.ts';
import type { Engine } from '../engine/client.ts';
import type { DataFile } from '../engine/types.ts';
import { useCheck } from './CheckView.tsx';

// The engine's changed_at says when the data changed. Marking codes as missing changes the description of the data alone.
const before = { id: 'f', rows: 10, changed_at: '2026-12-24T12:00:00Z', weight: null, variables: [{ name: 'Age', missing: [] }] } as unknown as DataFile;
const after = { ...before, variables: [{ name: 'Age', missing: [999] }] } as unknown as DataFile;

const check = vi.fn(async () => ({ findings: [], counts: { fix: 0, look: 0, note: 0 } }));
const store = { engine: { check } };
vi.mock('../app/store.tsx', () => ({ useStore: () => store }));

describe('a change to the labels, missing codes or measures of a file', () => {
  it('has the data check made again', async () => {
    const { rerender } = renderHook(({ file }) => useCheck(file), { initialProps: { file: before } });
    await waitFor(() => expect(check).toHaveBeenCalledTimes(1));
    rerender({ file: before });
    expect(check).toHaveBeenCalledTimes(1);
    rerender({ file: after });
    await waitFor(() => expect(check).toHaveBeenCalledTimes(2));
  });

  it('has the preview made again', async () => {
    const run = vi.fn(async () => ({ result: { title: 'Age' } }));
    const engine = { run } as unknown as Engine;
    const slots = { vars: ['Age'] };
    const { rerender } = renderHook(({ file }) => usePreview({ engine, file, procedure: 'descriptives', slots, options: {}, needs: null, cannotRun: false, running: false }), { initialProps: { file: before } });
    await waitFor(() => expect(run).toHaveBeenCalledTimes(1), { timeout: 3000 });
    rerender({ file: after });
    await waitFor(() => expect(run).toHaveBeenCalledTimes(2), { timeout: 3000 });
  });
});
