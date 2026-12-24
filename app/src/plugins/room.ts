// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Opens the sealed room and runs one plugin's analysis in it (#38). The room
// is the engine's page (engine/tally_engine/room/), in a frame with no origin
// of its own and no way to make a connection. This side fetches what the room
// needs, posts it in, and takes one piece of text back, which the engine
// checks. Nothing here reads that text as anything but text.

import { t } from '../i18n/index.ts';

export interface RoomWork {
  /** The files of the room's Python, by name. */
  parts: string[];
  libraries: string[];
  /** The plugin's files, with tally_plugin.py beside them. */
  files: Record<string, string>;
  request: string;
}

/** The room could not do its part: it did not open, or Python did not start. */
export class RoomError extends Error {}

/** Longer than this and the room is not coming. */
const OPENS_WITHIN = 20_000;
/** The engine takes no more than this either (plugins.py, MOST_ANSWER). */
const MOST_ANSWER = 8_000_000;

export async function runInRoom(page: string, fetchPart: (name: string) => Promise<ArrayBuffer>, work: RoomWork, signal: AbortSignal): Promise<string> {
  const parts = Object.fromEntries(await Promise.all(work.parts.map(async (name) => [name, await fetchPart(name)] as const)));
  signal.throwIfAborted();
  const frame = document.createElement('iframe');
  // The page's own headers say the same. Both are here so that neither is the only wall.
  frame.setAttribute('sandbox', 'allow-scripts');
  frame.setAttribute('aria-hidden', 'true');
  frame.title = 'Plugin';
  frame.tabIndex = -1;
  frame.hidden = true;
  frame.src = page;
  let tidy = () => {};
  try {
    return await new Promise<string>((done, fail) => {
      let opened = false;
      const late = setTimeout(() => fail(new RoomError(t('The room plugins run in did not open. Restart Tally and try again.'))), OPENS_WITHIN);
      const heard = (event: MessageEvent<unknown>) => {
        if (event.source !== frame.contentWindow || typeof event.data !== 'string') return;
        if (!opened) {
          if (event.data !== 'open') return;
          opened = true;
          clearTimeout(late);
          // The room has no origin to name, and the frame holds only the page put there above.
          // nosemgrep: javascript.browser.security.wildcard-postmessage-configuration.wildcard-postmessage-configuration
          frame.contentWindow!.postMessage({ parts, libraries: work.libraries, files: work.files, request: work.request }, '*', Object.values(parts));
          return;
        }
        if (event.data.length > MOST_ANSWER) fail(new RoomError(t('The plugin’s answer is too large to show.')));
        else if (event.data.startsWith('{"room":"failed"')) fail(new RoomError(t('The plugin could not be started. If it happens again, download Python for plugins again under Preferences.')));
        else done(event.data);
      };
      const stop = () => fail(signal.reason);
      window.addEventListener('message', heard);
      signal.addEventListener('abort', stop);
      tidy = () => {
        clearTimeout(late);
        window.removeEventListener('message', heard);
        signal.removeEventListener('abort', stop);
      };
      document.body.append(frame);
    });
  } finally {
    tidy();
    // Takes the worker, its Python and the data it held with it.
    frame.remove();
  }
}
