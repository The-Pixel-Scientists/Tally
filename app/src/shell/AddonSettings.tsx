// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Optional add-ons in Preferences (#137). DuckDB opens and works on files
// larger than memory. It is a separate, signed download, so Tally's installer
// stays small; the shell fetches and checks it, then restarts the engine.

import { useEffect, useState } from 'react';

import { Button } from '../fairfold/Button.tsx';
import { useStore } from '../app/store.tsx';
import type { AddonApi, AddonStatus } from './desktop.ts';
import { locale, t } from '../i18n/index.ts';

const NAME = 'duckdb';
const mb = (bytes: number) => {
  const places = bytes < 10_485_760 ? 1 : 0;
  return `${(bytes / 1_048_576).toLocaleString(locale(), { minimumFractionDigits: places, maximumFractionDigits: places })} MB`;
};

export function AddonSettings({ api }: { api: AddonApi }) {
  const { say } = useStore();
  const [status, setStatus] = useState<AddonStatus | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const [busy, setBusy] = useState<null | 'install' | 'remove'>(null);
  const [got, setGot] = useState<{ received: number; total: number | null } | null>(null);

  useEffect(() => {
    let live = true;
    api.status(NAME).then(
      (s) => live && setStatus(s),
      (e: unknown) => live && setFailed(String(e instanceof Error ? e.message : e)),
    );
    return () => {
      live = false;
    };
  }, [api]);

  async function install() {
    setBusy('install');
    setFailed(null);
    setGot({ received: 0, total: null });
    try {
      const now = await api.install(NAME, (received, total) => setGot({ received, total }));
      setStatus(now);
      say(now.version ? t('DuckDB {version} is installed. The engine has restarted with it.', { version: now.version }) : t('DuckDB is installed. The engine has restarted with it.'), 'success');
    } catch (e) {
      setFailed(t('DuckDB could not be installed: {why}', { why: e instanceof Error ? e.message : String(e) }));
    } finally {
      setBusy(null);
      setGot(null);
    }
  }

  async function remove() {
    setBusy('remove');
    setFailed(null);
    try {
      const now = await api.remove(NAME);
      setStatus(now ?? (await api.status(NAME)));
      say(t('DuckDB is removed. The engine has restarted without it.'));
    } catch (e) {
      setFailed(t('DuckDB could not be removed: {why}', { why: e instanceof Error ? e.message : String(e) }));
    } finally {
      setBusy(null);
    }
  }

  const percent = got?.total ? Math.round((got.received / got.total) * 100) : null;

  return (
    <section aria-labelledby="pref-addons" className="flex flex-col gap-3">
      <h3 id="pref-addons" className="font-semibold">
        {t('Add-ons')}
      </h3>
      <div className="flex flex-col gap-2 rounded-md border border-divider p-3">
        <div className="flex items-start gap-3">
          <p className="flex flex-1 flex-col">
            <span className="text-sm font-medium">
              {t('DuckDB for very large files')}
              {status?.installed && status.version ? <span className="font-normal text-muted"> · {t('version {version}', { version: status.version })}</span> : null}
            </span>
            <span className="text-xs text-muted">{t("Opens and works on files bigger than your computer's memory. A separate download, checked before it is installed.")}</span>
          </p>
          {status && !status.installed && status.canDownload && (
            <Button onClick={() => void install()} aria-disabled={busy !== null || undefined}>
              {busy === 'install' ? t('Installing…') : t('Install')}
            </Button>
          )}
          {status?.installed && !status.bundled && (
            <Button variant="quiet" onClick={() => void remove()} aria-disabled={busy !== null || undefined}>
              {busy === 'remove' ? t('Removing…') : t('Remove')}
            </Button>
          )}
        </div>
        <p role="status" className="text-xs text-muted">
          {!status && !failed
            ? t('Checking…')
            : status?.installed
              ? status.bundled
                ? t('Installed with Tally.')
                : t('Installed.')
              : status && !status.canDownload
                ? (status.reason ?? t('It cannot be downloaded on this computer.'))
                : got
                  ? percent !== null
                    ? t('Downloading: {percent}% of {size}', { percent, size: mb(got.total!) })
                    : got.received > 0
                      ? t('Downloading: {size}', { size: mb(got.received) })
                      : t('Starting the download…')
                  : status
                    ? t('Not installed.')
                    : ''}
        </p>
        {got && percent !== null && (
          <progress max={100} value={percent} aria-label={t('DuckDB download')} className="h-1.5 w-full accent-(--color-accent)" />
        )}
        {failed && (
          <p role="alert" className="text-xs text-danger">
            {failed}
          </p>
        )}
      </div>
    </section>
  );
}
