// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Plugins in Preferences (#38): what is installed, a way to add one, and the
// Python they run in, which is a download of its own.

import { useRef } from 'react';

import { useStore } from '../app/store.tsx';
import { Button } from '../fairfold/Button.tsx';
import { AddonCard } from '../shell/AddonSettings.tsx';
import type { AddonApi } from '../shell/desktop.ts';
import { locale, t } from '../i18n/index.ts';

export function PluginSettings({ api }: { api: AddonApi | null }) {
  const { plugins } = useStore();
  const { installed, open, remove } = plugins;
  const picker = useRef<HTMLInputElement>(null);
  if (!installed) return null;
  return (
    <section aria-labelledby="pref-plugins" className="flex flex-col gap-3">
      <h3 id="pref-plugins" className="font-semibold">
        {t('Plugins')}
      </h3>
      {!installed.allowed ? (
        <p className="text-sm text-muted">{t('Plugins are turned off on this computer by whoever looks after it.')}</p>
      ) : (
        <>
          <p className="text-sm text-muted">{t('Analyses written by other people. Each runs sealed off from your computer and sees only the variables you give it.')}</p>
          {installed.plugins.length > 0 && (
            <ul className="flex flex-col divide-y divide-divider rounded-md border border-divider">
              {installed.plugins.map((p) => (
                <li key={p.id} className="flex items-start gap-3 p-3">
                  <p className="flex min-w-0 flex-1 flex-col">
                    <span className="text-sm font-medium">
                      {p.name}
                      <span className="font-normal text-muted"> · {t('version {version}', { version: p.version })}</span>
                    </span>
                    <span className="text-xs text-muted">{t('By {author}. Adds {analyses}.', { author: p.author, analyses: new Intl.ListFormat(locale()).format(p.analyses.map((a) => a.title)) })}</span>
                  </p>
                  <Button variant="quiet" aria-label={t('Remove {name}', { name: p.name })} onClick={() => void remove(p)}>
                    {t('Remove')}
                  </Button>
                </li>
              ))}
            </ul>
          )}
          <div>
            <input
              ref={picker}
              type="file"
              accept=".tallyplugin"
              className="sr-only"
              tabIndex={-1}
              aria-hidden="true"
              data-plugin-file
              onChange={(event) => {
                const chosen = event.target.files?.[0];
                if (chosen) void open(chosen);
                event.target.value = '';
              }}
            />
            <Button onClick={() => picker.current?.click()}>{t('Install a plugin…')}</Button>
          </div>
          {api && <AddonCard api={api} id="plugin-room" name={t('Python for plugins')} title={t('Python for plugins')} about={t('Plugins need this to run. A separate download, checked before it is installed.')} />}
        </>
      )}
    </section>
  );
}
