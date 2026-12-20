// SPDX-License-Identifier: AGPL-3.0-or-later
//
// How the person likes to work. The first time Tally opens it asks one
// question, Basic or Expert, and keeps the answer; after that the choice
// lives here, in Preferences, with the appearance.

import { useState } from 'react';

import { Button } from '../fairfold/Button.tsx';
import { Dialog } from '../fairfold/dialog/Dialog.tsx';
import { ColourSchemeSwitch } from '../fairfold/scheme/ColourSchemeSwitch.tsx';
import { useStore } from '../app/store.tsx';
import type { Mode } from '../app/store.tsx';
import { ModeChoice } from '../analyse/ModeChoice.tsx';

/** Asked once, on first open, before anything else. */
export function FirstOpen() {
  const { mode, setMode } = useStore();
  const [picked, setPicked] = useState<Mode | null>(null);
  return (
    <Dialog
      open={mode === null}
      // The question needs an answer: Escape and a click outside leave it open.
      onOpenChange={() => {}}
      title="Welcome to Tally"
      description="How would you like to choose your analyses? You can change this at any time in Preferences."
      actions={
        <Button variant="primary" aria-disabled={picked === null || undefined} onClick={() => picked && setMode(picked)}>
          {picked === null ? 'Choose one to start' : `Start in ${picked === 'basic' ? 'Basic' : 'Expert'}`}
        </Button>
      }
      wide
    >
      <ModeChoice value={picked} onChange={setPicked} label="How to choose analyses" />
    </Dialog>
  );
}

export function PreferencesDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const { mode, setMode, say } = useStore();
  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title="Preferences"
      actions={
        <Button variant="primary" data-autofocus onClick={() => onOpenChange(false)}>
          Done
        </Button>
      }
      wide
    >
      <div className="flex flex-col gap-6">
        <section aria-labelledby="pref-mode" className="flex flex-col gap-3">
          <h3 id="pref-mode" className="font-semibold">
            Choosing analyses
          </h3>
          <ModeChoice
            value={mode}
            onChange={(next) => {
              if (next === mode) return;
              setMode(next);
              say(next === 'basic' ? 'Basic mode: the Analyse workspace walks you to the right test.' : 'Expert mode: the Analyse workspace lists every analysis.', 'success');
            }}
            label="Choosing analyses"
          />
        </section>
        <section aria-labelledby="pref-look" className="flex flex-col gap-3">
          <h3 id="pref-look" className="font-semibold">
            Appearance
          </h3>
          <ColourSchemeSwitch className="[&_legend]:sr-only" />
        </section>
      </div>
    </Dialog>
  );
}
