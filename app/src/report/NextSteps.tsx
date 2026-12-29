// SPDX-License-Identifier: AGPL-3.0-or-later
//
// What an answer calls for next, as buttons under it: "Reverse it and look
// again", "Make the score". The engine offers them with the answer; an
// analysis runs again in its place, and a change to the data opens its
// dialog filled in, or is made at once where nothing is left to say.
// Another analysis that carries on from this one goes at the end of the Report.

import { useState } from 'react';

import { useStore } from '../app/store.tsx';
import { ChangeDialog } from '../data/ChangeDialog.tsx';
import { CHANGES } from '../data/changes.ts';
import type { NextStep, Result } from '../engine/types.ts';
import { Button } from '../fairfold/Button.tsx';
import { ENGINE_LANGUAGE, t } from '../i18n/index.ts';

export function NextSteps({ result, steps }: { result: Result; steps: NextStep[] }) {
  const { file, run, runAgain, transform } = useStore();
  const [busy, setBusy] = useState(false);
  const [asking, setAsking] = useState<NextStep | null>(null);
  const change = asking && CHANGES.find((c) => c.op === asking.change);

  const take = (step: NextStep, at: number) => {
    if (busy) return;
    if (step.change) return setAsking(step);
    setBusy(true);
    // The button pressed may go with the answer it stood under, so the keyboard moves to the new one.
    const done = step.run ? run(step.run) : step.apply ? transform(step.apply) : runAgain([result.id], at).then(() => requestAnimationFrame(() => document.getElementById(`result-${result.id}`)?.focus({ preventScroll: true })));
    void done.finally(() => setBusy(false));
  };

  return (
    <div role="group" aria-label={t('What to do next')} className="-mt-2 flex flex-wrap gap-2">
      {steps.map((step, at) => (
        <Button key={step.label} aria-disabled={busy || undefined} onClick={() => take(step, at)}>
          <span lang={ENGINE_LANGUAGE}>{step.label}</span>
        </Button>
      ))}
      {change && file && <ChangeDialog change={{ ...change, now: () => asking.values ?? {} }} file={file} onClose={() => setAsking(null)} />}
    </div>
  );
}
