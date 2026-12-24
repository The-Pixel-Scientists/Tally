// SPDX-License-Identifier: AGPL-3.0-or-later
//
// What Expert's dialog says before an analysis runs, from the engine's
// check-spec: a variable of a kind the slot does not expect, the same
// variable twice, a group with very few cases, a weight this analysis
// leaves out, and the cautions Basic gives. They warn and never block
// (Aaron, 22 Dec 2026): Run stays as it is.

import { useEffect, useState } from 'react';

import { Button } from '../fairfold/Button.tsx';
import { Notice } from '../fairfold/layout/Notice.tsx';
import { fileVersion } from '../app/fileVersion.ts';
import { useStore } from '../app/store.tsx';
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
  few_cases: msg('Very few cases answer all of these'),
};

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

export function SpecWarnings({ procedure, slots }: { procedure: string; slots: Record<string, string[]> }) {
  const { transform } = useStore();
  const warnings = useSpecWarnings(procedure, slots);
  return (
    <div className="flex flex-col gap-3" role="status">
      {warnings.map((w) => (
        <Notice
          key={`${w.kind}:${w.slot ?? ''}:${w.variable ?? ''}`}
          tone="warning"
          title={TITLES[w.kind] ? tr(TITLES[w.kind]!) : t('Worth checking')}
          action={w.fix && w.fix_label ? <Button onClick={() => void transform(w.fix!)}><span {...fromEngine(w.fix_label)} /></Button> : undefined}
        >
          <span lang={ENGINE_LANGUAGE}>{w.text}</span> {t('You can still run it.')}
        </Notice>
      ))}
    </div>
  );
}
