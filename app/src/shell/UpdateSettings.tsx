// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Updates in Preferences (#27). Tally checks once, shortly after it starts;
// the person can switch that off or check now. An organisation's policy, or
// a build with no updater, decides for them, and the switch says so rather
// than sitting there doing nothing.

import { useEffect, useState } from 'react';

import { Button } from '../fairfold/Button.tsx';
import { useStore } from '../app/store.tsx';
import type { UpdateApi, UpdateInfo, UpdateStatus } from './desktop.ts';

const message = (e: unknown) => (e instanceof Error ? e.message : String(e));

export function UpdateSettings({ api }: { api: UpdateApi }) {
  const { say } = useStore();
  const [status, setStatus] = useState<UpdateStatus | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const [busy, setBusy] = useState<null | 'switch' | 'check' | 'install'>(null);
  const [found, setFound] = useState<UpdateInfo | null | undefined>(undefined);

  useEffect(() => {
    let live = true;
    api.status().then(
      (s) => live && setStatus(s),
      (e: unknown) => live && setFailed(`Tally could not tell whether it checks for updates: ${message(e)}`),
    );
    return () => {
      live = false;
    };
  }, [api]);

  async function turn(enabled: boolean) {
    setBusy('switch');
    setFailed(null);
    try {
      setStatus(await api.setChecks(enabled));
      setFound(undefined);
    } catch (e) {
      setFailed(message(e));
    } finally {
      setBusy(null);
    }
  }

  async function check() {
    if (busy) return;
    setBusy('check');
    setFailed(null);
    try {
      setFound(await api.check());
    } catch (e) {
      setFailed(`Tally could not check for updates: ${message(e)}`);
    } finally {
      setBusy(null);
    }
  }

  async function install() {
    if (busy) return;
    setBusy('install');
    setFailed(null);
    try {
      say('Installing the update. Tally will restart when it is done.');
      await api.install();
    } catch (e) {
      setFailed(`The update could not be installed: ${message(e)}`);
      setBusy(null);
    }
  }

  const managed = status?.decided === 'policy';
  const unavailable = status?.decided === 'unavailable';
  const canSwitch = status !== null && !managed && !unavailable;

  return (
    <section aria-labelledby="pref-updates" className="flex flex-col gap-3">
      <h3 id="pref-updates" className="font-semibold">
        Updates
      </h3>
      <label className="flex items-start gap-3">
        <input
          type="checkbox"
          className="mt-0.5 size-4 accent-(--color-accent)"
          checked={status?.enabled ?? false}
          disabled={!canSwitch || busy !== null}
          onChange={(e) => void turn(e.target.checked)}
          aria-describedby="pref-updates-about"
        />
        <span className="flex flex-col">
          <span className="text-sm font-medium">Check for updates when Tally starts</span>
          <span id="pref-updates-about" className="text-xs text-muted">
            {managed
              ? 'Your organisation manages update checks on this computer, so this cannot be changed here.'
              : unavailable
                ? 'This copy of Tally cannot update itself. Get new versions from wherever you installed it.'
                : 'Tally asks GitHub once, shortly after it starts, whether there is a newer version. None of your data goes with the request, and an update is installed only when you say so, after its signature is checked.'}
          </span>
        </span>
      </label>
      {status && (
        <div className="flex flex-wrap items-center gap-3">
          <p className="text-sm text-muted">This is Tally {status.currentVersion}.</p>
          {status.decided === 'on' && (
            <Button onClick={() => void check()} aria-disabled={busy !== null || undefined}>
              {busy === 'check' ? 'Checking…' : 'Check now'}
            </Button>
          )}
        </div>
      )}
      <div aria-live="polite" className="flex flex-col gap-2">
        {found === null && <p className="text-sm">Tally is up to date.</p>}
        {found && (
          <div className="flex flex-wrap items-center gap-3 rounded-md border border-divider p-3">
            <p className="flex flex-1 flex-col">
              <span className="text-sm font-medium">Tally {found.version} is available</span>
              {found.notes && <span className="text-xs whitespace-pre-line text-muted">{found.notes}</span>}
            </p>
            <Button variant="primary" onClick={() => void install()} aria-disabled={busy !== null || undefined}>
              {busy === 'install' ? 'Installing…' : 'Install and restart'}
            </Button>
          </div>
        )}
        {failed && (
          <p role="alert" className="text-sm text-danger">
            {failed}
          </p>
        )}
      </div>
    </section>
  );
}
