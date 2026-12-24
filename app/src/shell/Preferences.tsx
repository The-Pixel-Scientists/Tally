// SPDX-License-Identifier: AGPL-3.0-or-later
//
// How the person likes to work. The first time Tally opens it asks one
// question, Basic or Expert, and keeps the answer; after that the choice
// lives here, in Preferences, with the appearance.

import { useEffect, useRef, useState } from 'react';

import { Button } from '../fairfold/Button.tsx';
import { Dialog } from '../fairfold/dialog/Dialog.tsx';
import { SchemeSwitch } from '../ui/SchemeSwitch.tsx';
import { Icon } from '../ui/icons.tsx';
import { useStore } from '../app/store.tsx';
import type { Mode } from '../app/store.tsx';
import { ModeChoice } from '../analyse/ModeChoice.tsx';
import { setHintsOn, useHintsOn } from '../app/hints.ts';
import { AddonSettings } from './AddonSettings.tsx';
import { AssistantSettings } from './AssistantSettings.tsx';
import { LanguageSettings } from './LanguageSettings.tsx';
import { PluginSettings } from '../plugins/PluginSettings.tsx';
import { UpdateSettings } from './UpdateSettings.tsx';
import { desktopAddons, desktopUpdates, inDesktop } from './desktop.ts';
import type { AddonApi, UpdateApi } from './desktop.ts';
import { FONTS, SIZES, setReading, useReading } from '../app/reading.ts';
import type { ReadingFont, ReadingSize } from '../app/reading.ts';
import { t, tr } from '../i18n/index.ts';

/** Asked once, on first open, before anything else. */
export function FirstOpen({ workspaceId = 'workspace' }: { workspaceId?: string }) {
  const { mode, setMode } = useStore();
  const [picked, setPicked] = useState<Mode | null>(null);
  // Nothing opened the question, so when it closes there is nowhere for focus
  // to go back to. Put it on the workspace, where the work starts, rather
  // than leave it on the page body.
  const asked = useRef(mode === null);
  useEffect(() => {
    if (!asked.current || mode === null) return;
    asked.current = false;
    const timer = setTimeout(() => document.getElementById(workspaceId)?.focus(), 0);
    return () => clearTimeout(timer);
  }, [mode, workspaceId]);
  return (
    <Dialog
      open={mode === null}
      // The question needs an answer: Escape and a click outside leave it open.
      onOpenChange={() => {}}
      title={t('Welcome to Tally')}
      description={t('How would you like to choose your analyses? You can change this at any time in Preferences.')}
      actions={
        <Button variant="primary" aria-disabled={picked === null || undefined} onClick={() => picked && setMode(picked)}>
          {picked === null ? t('Choose one to start') : picked === 'basic' ? t('Start in Basic') : t('Start in Expert')}
        </Button>
      }
      wide
    >
      <ModeChoice value={picked} onChange={setPicked} label={t('How to choose analyses')} />
    </Dialog>
  );
}

export function PreferencesDialog({
  open,
  onOpenChange,
  addons = inDesktop() ? desktopAddons : null,
  updates = inDesktop() ? desktopUpdates : null,
  at = null,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  addons?: AddonApi | null;
  updates?: UpdateApi | null;
  /** The id of the heading to open at, where something asked for that part of it. */
  at?: string | null;
}) {
  const { mode, setMode, say } = useStore();
  const [more, setMore] = useState(false);
  // Basic starts with what a first-time user wants, and the rest is a press away (#416).
  const all = mode === 'expert' || more || at !== null;
  useEffect(() => {
    if (!open) return setMore(false);
    if (at === null) return;
    const timer = setTimeout(() => {
      const heading = document.getElementById(at);
      heading?.setAttribute('tabindex', '-1');
      heading?.focus();
      heading?.scrollIntoView?.({ block: 'start' });
    }, 50); // once the dialog has settled where the keyboard is
    return () => clearTimeout(timer);
  }, [open, at]);
  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title={t('Preferences')}
      actions={
        <Button variant="primary" onClick={() => onOpenChange(false)}>
          {t('Done')}
        </Button>
      }
      wide
    >
      <div className="flex flex-col gap-6">
        <section aria-labelledby="pref-mode" className="flex flex-col gap-3">
          <h3 id="pref-mode" className="font-semibold">
            {t('Choosing analyses')}
          </h3>
          <ModeChoice
            value={mode}
            onChange={(next) => {
              if (next === mode) return;
              setMode(next);
              say(next === 'basic' ? t('Basic mode: the Analyse workspace walks you to the right test.') : t('Expert mode: the Analyse workspace lists every analysis.'), 'success');
            }}
            label={t('Choosing analyses')}
          />
        </section>
        <section aria-labelledby="pref-look" className="flex flex-col gap-3">
          <h3 id="pref-look" className="font-semibold">
            {t('Appearance')}
          </h3>
          <SchemeSwitch className="[&_legend]:sr-only" />
        </section>
        <LanguageSettings />
        <ReadingSettings />
        {mode === 'basic' && at === null && (
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-divider pt-4">
            <Button aria-expanded={more} aria-controls="pref-more" onClick={() => setMore(!more)}>
              {t('More settings')}
              <Icon name="chevron" className={more ? '-rotate-90' : 'rotate-90'} />
            </Button>
            <p className="text-sm text-muted">{t('Shortcut tips, updates, add-ons, plugins and AI assistants')}</p>
          </div>
        )}
        <div id="pref-more" hidden={!all} className="flex flex-col gap-6 [&[hidden]]:hidden">
          {all && (
            <>
              <ShortcutSettings />
              {updates && <UpdateSettings api={updates} />}
              {addons && <AddonSettings api={addons} />}
              <PluginSettings api={addons} />
              <AssistantSettings />
            </>
          )}
        </div>
      </div>
    </Dialog>
  );
}

/** Text size, the reading font and the reading page (docs/INTERFACE-PRINCIPLES.md, principles 6 and 7). */
function ReadingSettings() {
  const reading = useReading();
  const radio = 'size-4 accent-(--color-accent)';
  return (
    <section aria-labelledby="pref-reading" className="flex flex-col gap-4">
      <h3 id="pref-reading" className="font-semibold">
        {t('Reading')}
      </h3>
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1 text-sm font-medium">{t('Text size')}</legend>
        <div className="flex flex-wrap gap-x-5 gap-y-2">
          {SIZES.map((s) => (
            <label key={s.value} className="inline-flex min-h-target cursor-pointer items-center gap-2 text-sm">
              <input type="radio" name="reading-size" className={radio} checked={reading.size === s.value} onChange={() => setReading({ size: s.value as ReadingSize })} />
              {tr(s.label)}
            </label>
          ))}
        </div>
      </fieldset>
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1 text-sm font-medium">{t('Font for results and data')}</legend>
        <div className="grid gap-2 sm:grid-cols-2">
          {FONTS.map((f) => (
            <label key={f.value} data-reading-font-sample={f.value} className="flex cursor-pointer items-start gap-2 rounded-md border border-divider p-2.5 has-checked:border-edge">
              <input type="radio" name="reading-font" className={`${radio} mt-0.5`} checked={reading.font === f.value} onChange={() => setReading({ font: f.value as ReadingFont })} />
              <span className="flex flex-col">
                <span className="text-sm font-medium">{tr(f.label)}</span>
                <span className="text-xs text-muted">{tr(f.about)}</span>
              </span>
            </label>
          ))}
        </div>
      </fieldset>
      <label className="flex cursor-pointer items-start gap-2">
        <input type="checkbox" className={`${radio} mt-0.5`} checked={reading.page === 'light'} onChange={(e) => setReading({ page: e.target.checked ? 'light' : 'follow' })} />
        <span className="flex flex-col">
          <span className="text-sm font-medium">{t('Keep results dark on light in the dark scheme')}</span>
          <span className="text-xs text-muted">{t('People check figures more accurately with dark text on a light page. The window around them stays dark.')}</span>
        </span>
      </label>
    </section>
  );
}

/** Tips that name a shortcut after a click (docs/INTERFACE-PRINCIPLES.md, principle 3). */
function ShortcutSettings() {
  const on = useHintsOn();
  return (
    <section aria-labelledby="pref-keys" className="flex flex-col gap-3">
      <h3 id="pref-keys" className="font-semibold">
        {t('Shortcuts')}
      </h3>
      <label className="flex cursor-pointer items-start gap-2">
        <input type="checkbox" className="mt-0.5 size-4 accent-(--color-accent)" checked={on} onChange={(e) => setHintsOn(e.target.checked)} />
        <span className="flex flex-col">
          <span className="text-sm font-medium">{t('Show shortcut tips')}</span>
          <span className="text-xs text-muted">{t('After you click a button that has a shortcut, a quiet tip names it. Each tip stops once you use its shortcut.')}</span>
        </span>
      </label>
    </section>
  );
}
