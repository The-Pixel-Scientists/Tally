// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Connecting an assistant over MCP (#128): off by default, a plain warning,
// and the settings to paste once it is on.

import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it, vi } from 'vitest';

import recording from '../../fixtures/recorded-engine.json';
import { StoreProvider } from '../app/store.tsx';
import type { Engine } from '../engine/client.ts';
import { recordedEngine } from '../engine/recorded.ts';
import type { Recording } from '../engine/recorded.ts';
import type { Assistant } from '../engine/types.ts';
import { AssistantSettings } from './AssistantSettings.tsx';

it('stays off until turned on, then shows the settings to paste and the activity', async () => {
  const user = userEvent.setup();
  let now: Assistant = { enabled: false, command: 'python', args: ['-m', 'tally_engine.assistant'], env: {}, config: { mcpServers: { tally: { command: 'python' } } } };
  // As the engine does: changes only count while enabled, and turning enabled off clears them.
  const setAssistant = vi.fn(async (change: { enabled?: boolean; changes?: boolean }) => {
    const enabled = change.enabled ?? now.enabled;
    now = { ...now, enabled, changes: enabled ? (change.changes ?? now.changes ?? false) : false };
    return now;
  });
  const engine: Engine = {
    ...recordedEngine(recording as unknown as Recording),
    kind: 'engine',
    assistant: async () => now,
    setAssistant,
    assistantActivity: async () => [{ at: '2026-12-20T23:00:00Z', tool: 'list_results', arguments: {}, outcome: '3 results' }],
  };
  render(
    <StoreProvider engine={engine}>
      <AssistantSettings />
    </StoreProvider>,
  );
  const box = await screen.findByRole('checkbox', { name: /Let an assistant connect/ });
  expect((box as HTMLInputElement).checked).toBe(false);
  expect(screen.getByText(/goes to the company that runs it/)).toBeTruthy();
  expect(screen.queryByLabelText('Connection settings')).toBeNull();
  const changes = screen.getByRole('checkbox', { name: /Let it change data too/ }) as HTMLInputElement;
  expect(changes.disabled).toBe(true);
  await user.click(box);
  expect(setAssistant).toHaveBeenCalledWith({ enabled: true });
  expect((await screen.findByLabelText('Connection settings')).textContent).toContain('mcpServers');
  expect(screen.getByText('list_results')).toBeTruthy();

  // The second switch works only while the first is on, and goes off with it.
  await waitFor(() => expect(changes.disabled).toBe(false));
  expect(changes.checked).toBe(false);
  await user.click(changes);
  expect(setAssistant).toHaveBeenLastCalledWith({ changes: true });
  await waitFor(() => expect(changes.checked).toBe(true));
  await user.click(box);
  await waitFor(() => expect(changes.checked).toBe(false));
  expect(changes.disabled).toBe(true);
});
