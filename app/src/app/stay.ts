// SPDX-License-Identifier: AGPL-3.0-or-later

import { useEffect, useRef } from 'react';

import { t } from '../i18n/index.ts';
import { useStore } from './store.tsx';

/**
 * Keeps the open file in place while a dialog works on it. A file dropped or
 * opened from outside meanwhile is listed beside it, or the dialog, half
 * filled in, would go on to change the wrong one. If the file goes all the
 * same, removed in another window, the dialog closes. opened: what to do
 * with a file opened meanwhile, where that is more than to say so.
 */
export function useStay(onClose: () => void, opened?: (file: { id: string; name: string }) => void): void {
  const { file, openBeside, say } = useStore();
  const id = file?.id;
  const now = useRef({ onClose, opened, say });
  now.current = { onClose, opened, say };
  const started = useRef(id);
  useEffect(() => {
    openBeside((next) => {
      if (next.id === started.current) return;
      if (now.current.opened) now.current.opened(next);
      else now.current.say(t('{name} is open too. It is in the list of files.', { name: next.name }), 'success');
    });
    return () => openBeside(null);
  }, [openBeside]);
  useEffect(() => {
    if (id !== started.current) now.current.onClose();
  }, [id]);
}
