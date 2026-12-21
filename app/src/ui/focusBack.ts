// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Focus back to a menu's button once a dialog opened from one of its items
// has closed. The item is gone by then, so the dialog would leave focus on
// the page. A frame's wait was not always enough: on a slow machine the
// dialog's own focus handling, which runs after it unmounts, came later and
// took focus to the page again. This waits for the dialog to unmount and
// then goes after its handling.

import { useEffect, useRef } from 'react';
import type { RefObject } from 'react';

export function useFocusBack(open: boolean, to: RefObject<HTMLElement | null>): void {
  const was = useRef(false);
  useEffect(() => {
    if (open) {
      was.current = true;
      return;
    }
    if (!was.current) return;
    was.current = false;
    // The dialog's unmount, in this same commit, has already queued its own focus; this comes after it.
    const timer = setTimeout(() => to.current?.focus(), 0);
    return () => clearTimeout(timer);
  }, [open, to]);
}
