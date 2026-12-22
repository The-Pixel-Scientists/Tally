// SPDX-License-Identifier: AGPL-3.0-or-later

import { render, screen } from '@testing-library/react';
import { expect, it } from 'vitest';

import { shortcutGroups } from '../shell/shortcuts.ts';
import { ShortcutsDialog } from './ShortcutsDialog.tsx';

it('opens at the start of the list, not on Close below it (#279)', async () => {
  render(<ShortcutsDialog open onOpenChange={() => {}} groups={shortcutGroups(false)} />);
  await expect.poll(() => document.activeElement).toBe(screen.getByRole('heading', { name: 'Anywhere' }));
});
