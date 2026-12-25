// SPDX-License-Identifier: AGPL-3.0-or-later

import { useCallback, useState } from 'react';

import { useStore } from '../app/store.tsx';
import { t } from '../i18n/index.ts';

/** A copy button's work: says "Copied" for a moment, or that it could not be done, as when another program holds the clipboard. */
export function useCopy(): [copied: boolean, copy: (put: () => Promise<void>) => void] {
  const { say } = useStore();
  const [copied, setCopied] = useState(false);
  const copy = useCallback(
    (put: () => Promise<void>) => {
      put().then(
        () => {
          setCopied(true);
          setTimeout(() => setCopied(false), 1600);
        },
        () => say(t('It could not be copied. Another program may be using the clipboard, so try again in a moment.'), 'danger'),
      );
    },
    [say],
  );
  return [copied, copy];
}

/** Words on the clipboard. Not every page may use it, and then the promise fails. */
export const copyText = async (text: string) => navigator.clipboard.writeText(text);
