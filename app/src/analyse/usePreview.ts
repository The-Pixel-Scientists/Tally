// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The dialog's result, worked out again as the person changes their choices
// (#16). Only for small files, where an answer comes back at once; only when
// nothing would be saved; and never kept in the Report. A run that takes
// more than a moment stops the preview for that dialog, so a slow analysis
// does not run over and over.

import { useEffect, useRef, useState } from 'react';

import { isPlugin } from '../engine/client.ts';
import type { Engine } from '../engine/client.ts';
import type { DataFile, OptionValue, Result } from '../engine/types.ts';
import { t } from '../i18n/index.ts';

/** Files up to this many cases are previewed. */
export const PREVIEW_ROWS = 5000;
/** Wait this long after the last change before asking the engine. */
export const PREVIEW_WAIT = 450;
/** A preview that takes longer than this stops further previews in the dialog. */
export const PREVIEW_SLOW = 2500;

export type Preview =
  | { state: 'off'; why: string | null }
  | { state: 'working'; result: Result | null }
  | { state: 'ready'; result: Result }
  | { state: 'failed'; message: string };

export function usePreview(args: {
  engine: Engine | null;
  file: DataFile | null;
  procedure: string;
  slots: Record<string, string[]>;
  options: Record<string, OptionValue>;
  /** Why the dialog cannot run yet, or null when it can. */
  needs: string | null;
  /** The recorded answers have nothing for this analysis. */
  cannotRun: boolean;
  /** The analysis itself is running: no preview beside it. */
  running: boolean;
}): Preview {
  const { engine, file, procedure, slots, options, needs, cannotRun, running } = args;
  const [preview, setPreview] = useState<Preview>({ state: 'off', why: null });
  const [slow, setSlow] = useState(false);
  const asked = useRef(0);
  const shown = useRef<Result | null>(null);

  const choices = JSON.stringify({ slots, options });
  const saves = options['save'] === true;
  const why = !file
    ? null
    : isPlugin(procedure)
      ? t('A plugin runs only when you press Run.')
      : file.rows > PREVIEW_ROWS
        ? t('The preview is for files of up to {n} cases. Run it to see the result.', { n: PREVIEW_ROWS })
        : saves
          ? t('No preview while new variables or a new file would be saved. Run it to see the result.')
          : slow
            ? t('The preview has stopped because this analysis takes a moment. Run it to see the result.')
            : null;
  const off = !engine || !file || needs !== null || cannotRun || running || why !== null;

  useEffect(() => {
    if (off) {
      asked.current += 1; // an answer still on its way is not wanted
      shown.current = null;
      setPreview({ state: 'off', why });
      return;
    }
    setPreview({ state: 'working', result: shown.current });
    const timer = setTimeout(() => {
      const mine = ++asked.current;
      const started = performance.now();
      const { slots: s, options: o } = JSON.parse(choices) as { slots: Record<string, string[]>; options: Record<string, OptionValue> };
      engine!
        .run(file!.id, { procedure, slots: s, options: o, keep: false })
        .then(({ result }) => {
          if (mine !== asked.current) return;
          shown.current = result;
          setPreview({ state: 'ready', result });
          if (performance.now() - started > PREVIEW_SLOW) setSlow(true);
        })
        .catch((error: unknown) => {
          if (mine !== asked.current) return;
          shown.current = null;
          setPreview({ state: 'failed', message: error instanceof Error ? error.message : String(error) });
        });
    }, PREVIEW_WAIT);
    return () => clearTimeout(timer);
    // The file's identity and its last change decide whether the data moved under the preview.
  }, [off, why, engine, file?.id, file?.changed_at, procedure, choices]);

  return preview;
}
