// SPDX-License-Identifier: AGPL-3.0-or-later

import { useCallback, useState } from 'react';

import { useStore } from '../app/store.tsx';
import { t } from '../i18n/index.ts';

/** A copy button's work: says "Copied" for a moment, or that it could not be done, as when another program holds the clipboard. */
export function useCopy(): [copied: boolean, copy: (put: () => Promise<void>, orElse?: string) => void] {
  const { say } = useStore();
  const [copied, setCopied] = useState(false);
  const copy = useCallback(
    (put: () => Promise<void>, orElse?: string) => {
      put().then(
        () => {
          setCopied(true);
          setTimeout(() => setCopied(false), 1600);
        },
        () => say(orElse ?? t('It could not be copied. Another program may be using the clipboard, so try again in a moment.'), 'danger'),
      );
    },
    [say],
  );
  return [copied, copy];
}

/**
 * A picture on the clipboard, for an email, a document or a slide. It is
 * promised and not awaited first: WebKit lets a page write only while the
 * press that asked for it is being dealt with.
 */
export const copyPicture = async (png: Promise<Blob>) => navigator.clipboard.write([new ClipboardItem({ 'image/png': png })]);

/** Words on the clipboard. Not every page may use it, and then the promise fails. */
export const copyText = async (text: string) => navigator.clipboard.writeText(text);
