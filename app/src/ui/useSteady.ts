// SPDX-License-Identifier: AGPL-3.0-or-later
//
// One function for as long as a part is on the page, that does what the
// newest one given would do. A list hands it to its rows, so that a row is
// drawn again only when something of its own has changed.

import { useEffect, useRef, useState } from 'react';

export function useSteady<Args extends unknown[], Back>(does: (...args: Args) => Back): (...args: Args) => Back {
  const newest = useRef(does);
  useEffect(() => {
    newest.current = does;
  });
  const [steady] = useState(() => (...args: Args) => newest.current(...args));
  return steady;
}
