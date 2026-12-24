// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Why a button that is not ready did nothing. Such a button can still be
// pressed (aria-disabled, not disabled), so the keyboard can reach it and a
// press can be answered: the reason comes up beside it and is read out, again
// for each press. It goes when there is no reason left.

import { useState } from 'react';

/** why: what stands in the way, or null when nothing does. Call refuse() for a press that cannot be done yet. */
export function useRefused(why: string | null) {
  const [asked, setAsked] = useState(0);
  if (why === null && asked) setAsked(0);
  return {
    refuse: () => setAsked((n) => n + 1),
    refused: why !== null && asked > 0 && (
      <p key={asked} role="alert" className="mr-auto self-center text-sm font-medium text-danger">
        {why}
      </p>
    ),
  };
}
