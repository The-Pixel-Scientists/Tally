// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Escape or Cancel closes a note or heading being written. A slip of the
// key should not cost a paragraph, so what was in it can be had back.

import { useStore } from '../app/store.tsx';
import { t } from '../i18n/index.ts';
import { bringBack, letGo } from './writing.ts';
import type { Place } from './writing.ts';

/** Closes an editor without its words, and says so, with a way to have them back. */
export function useLetGo() {
  const { say, setWorkspace } = useStore();
  return (file: string, place: Place, lines: 'one' | 'many') => {
    const lost = letGo(file, place);
    if (!lost) return;
    say(t('What you wrote was not kept.'), 'neutral', {
      action: {
        label: t('Put it back'),
        run: () => {
          setWorkspace('report');
          bringBack(lost, lines === 'one' ? ' ' : '\n\n');
        },
      },
    });
  };
}
