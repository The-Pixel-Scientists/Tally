// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Chooses in a test from a list that a menu opens beside it, with the keyboard:
// where nothing has a size, a pointer going from a heading to its list is taken
// to have left both.

import { screen } from '@testing-library/react';
import type { ByRoleOptions } from '@testing-library/react';
import type { UserEvent } from '@testing-library/user-event';

type Name = NonNullable<ByRoleOptions['name']>;

/** Opens the menu of a button, then the list under one of its headings. */
export async function openUnder(user: UserEvent, button: Name, heading: Name): Promise<void> {
  await user.click(await screen.findByRole('button', { name: button }));
  (await screen.findByRole('menuitem', { name: heading })).focus();
  await user.keyboard('{ArrowRight}');
}

export async function chooseUnder(user: UserEvent, button: Name, heading: Name, item: Name, role = 'menuitem'): Promise<void> {
  await openUnder(user, button, heading);
  (await screen.findByRole(role, { name: item })).focus();
  await user.keyboard('{Enter}');
}

export const chooseChange = (user: UserEvent, heading: string, item: string) => chooseUnder(user, 'Change', (name) => name.startsWith(heading), `${item}…`);
