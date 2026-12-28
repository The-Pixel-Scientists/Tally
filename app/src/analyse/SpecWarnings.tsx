// SPDX-License-Identifier: AGPL-3.0-or-later
//
// What Expert's dialog says before an analysis runs, from the engine's
// check-spec: a variable of a kind the slot does not expect, the same
// variable twice, a group with very few cases, a weight this analysis
// leaves out, and the cautions Basic gives. They warn and never block
// (Aaron, 22 Dec 2026): Run stays as it is.

import { useEffect, useRef, useState } from 'react';

import { Button } from '../fairfold/Button.tsx';
import { Notice } from '../fairfold/layout/Notice.tsx';
import { fileVersion } from '../app/fileVersion.ts';
import { useStore } from '../app/store.tsx';
import { ChangeDialog } from '../data/ChangeDialog.tsx';
import { CHANGES } from '../data/changes.ts';
import type { SpecWarning } from '../engine/types.ts';
import { ENGINE_LANGUAGE, fromEngine, msg, t, tr } from '../i18n/index.ts';

const TITLES: Record<string, string> = {
  measure: msg('Not the kind of variable this expects'),
  type: msg('Not the type of variable this expects'),
  twice: msg('The same variable twice'),
  many_groups: msg('More groups than this takes'),
  few_in_group: msg('Very few cases in a group'),
  weight_ignored: msg('The weight is not used here'),
  long_ordered: msg('A long list marked as ordered'),
  no_overlap: msg('No case answers all of these'),
  constant: msg('One of these does not vary here'),
  few_cases: msg('Not many cases answer all of these'),
  ratings_as_words: msg('Ratings held as words'),
};
/** The analysis refuses these, so nobody is told that it runs all the same. */
const REFUSED = new Set(['type', 'many_groups', 'ratings_as_words']);

/** The warnings for this analysis on these variables, asked again whenever either, or the file, changes. */
export function useSpecWarnings(procedure: string, slots: Record<string, string[]>): SpecWarning[] {
  const { engine, file } = useStore();
  const [found, setFound] = useState<SpecWarning[]>([]);
  const chosen = Object.values(slots).some((names) => names.length > 0);
  const key = JSON.stringify([procedure, slots, file?.id, fileVersion(file)]);
  useEffect(() => {
    if (!engine || !file || !chosen) {
      setFound([]);
      return;
    }
    let live = true;
    engine.checkSpec(file.id, procedure, slots).then(
      (w) => live && setFound(w),
      () => live && setFound([]),
    );
    return () => {
      live = false;
    };
    // The key holds everything the answer depends on.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  return found;
}

/** onBecomes: a change made one of the chosen variables anew, under another name, and that is the one to use. */
export function SpecWarnings({ procedure, slots, onBecomes }: { procedure: string; slots: Record<string, string[]>; onBecomes: (was: string, now: string) => void }) {
  const { file, transform } = useStore();
  const warnings = useSpecWarnings(procedure, slots);
  const [asking, setAsking] = useState<SpecWarning | null>(null);
  const change = asking && CHANGES.find((x) => x.op === asking.change);
  // The button goes with its warning once that is put right: the keyboard's place stays among the warnings.
  const box = useRef<HTMLDivElement>(null);
  const pressed = useRef(false);
  useEffect(() => {
    if (pressed.current && document.activeElement === document.body) box.current?.focus();
    pressed.current = false;
  }, [warnings]);
  const mend = async (w: SpecWarning) => {
    pressed.current = true;
    if (w.change) setAsking(w);
    else if ((await transform(w.fix!)) && w.variable && w.becomes) onBecomes(w.variable, w.becomes);
  };
  return (
    <div ref={box} tabIndex={-1} className="flex flex-col gap-3 outline-none" role="status">
      {warnings.map((w) => (
        <Notice
          key={`${w.kind}:${w.slot ?? ''}:${w.variable ?? ''}`}
          tone="warning"
          title={TITLES[w.kind] ? tr(TITLES[w.kind]!) : t('Worth checking')}
        >
          <span lang={ENGINE_LANGUAGE}>{w.text}</span> {!REFUSED.has(w.kind) && t('You can still run it.')}
          {/* Beside the words, a button with a long name leaves them a strip an inch wide. */}
          {(w.fix || w.change) && w.fix_label && <div className="mt-2.5"><Button onClick={() => void mend(w)}><span {...fromEngine(w.fix_label)} /></Button></div>}
        </Notice>
      ))}
      {change && file && (
        <ChangeDialog
          change={{ ...change, now: () => asking.values ?? {} }}
          file={file}
          onClose={() => setAsking(null)}
          onDone={(body) => asking.variable && typeof body['into'] === 'string' && onBecomes(asking.variable, body['into'])}
        />
      )}
    </div>
  );
}
