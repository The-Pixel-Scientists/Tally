// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Connecting an AI assistant the person runs themselves, over MCP (#128;
// docs/INTERFACE-PRINCIPLES.md, principle 9). Tally has no AI of its own. The
// connection is off until the person turns it on, after being told plainly
// that the assistant's provider may see what it reads. It reads results and
// summaries only, never rows. A second switch lets it make the gentler Data
// changes too, each marked in Steps as the assistant's and each undoable.

import { useEffect, useState } from 'react';

import { Button } from '../fairfold/Button.tsx';
import { useStore } from '../app/store.tsx';
import type { Assistant, AssistantCall } from '../engine/types.ts';
import { locale, t } from '../i18n/index.ts';

const when = (at: string) => {
  const d = new Date(at);
  return Number.isNaN(d.getTime()) ? at : d.toLocaleString(locale(), { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
};

export function AssistantSettings() {
  const { engine, say } = useStore();
  const [settings, setSettings] = useState<Assistant | null>(null);
  const [calls, setCalls] = useState<AssistantCall[]>([]);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!engine || engine.kind !== 'engine') return;
    let live = true;
    void Promise.all([engine.assistant(), engine.assistantActivity()]).then(
      ([s, a]) => {
        if (!live) return;
        setSettings(s);
        setCalls(a);
      },
      () => undefined,
    );
    return () => {
      live = false;
    };
  }, [engine]);

  if (!engine || engine.kind !== 'engine' || !settings) return null;
  const config = JSON.stringify(settings.config, null, 2);

  async function turn(change: { enabled?: boolean; changes?: boolean }) {
    if (!engine) return;
    setBusy(true);
    try {
      setSettings(await engine.setAssistant(change));
    } catch (e) {
      say(e instanceof Error ? e.message : String(e), 'danger');
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-labelledby="pref-assistant" className="flex flex-col gap-3">
      <h3 id="pref-assistant" className="font-semibold">
        {t('AI assistant')}
      </h3>
      <p className="text-sm text-muted">
        {t(
          'Tally has no AI built in. If you use an assistant that can connect to other apps (over the Model Context Protocol), you can let it read your results and summaries and run analyses for you. It never sees the rows of your data. Unless you also let it change data, nothing it does is kept on your file.',
        )}
      </p>
      <div className="rounded-md border border-warning/40 bg-warning-soft p-3 text-sm">
        <p className="font-medium">{t('Before you turn this on')}</p>
        <p className="text-muted">{t('Whatever the assistant reads from Tally goes to the company that runs it, under their terms. Leave it off for data that must stay on this computer.')}</p>
      </div>
      <label className="flex cursor-pointer items-start gap-2">
        <input type="checkbox" className="mt-0.5 size-4 accent-(--color-accent)" checked={settings.enabled} disabled={busy} onChange={(e) => void turn({ enabled: e.target.checked })} />
        <span className="flex flex-col">
          <span className="text-sm font-medium">{t('Let an assistant connect to Tally')}</span>
          <span className="text-xs text-muted">{t('Off unless you turn it on. Turning it off stops the connection at once.')}</span>
        </span>
      </label>
      {/* The second switch: only there to use while the first is on, and off again whenever the first goes off. */}
      <label className={`flex items-start gap-2 ${settings.enabled ? 'cursor-pointer' : 'opacity-60'}`}>
        <input
          type="checkbox"
          className="mt-0.5 size-4 accent-(--color-accent)"
          checked={settings.enabled && settings.changes === true}
          disabled={busy || !settings.enabled}
          aria-describedby="pref-assistant-changes"
          onChange={(e) => void turn({ changes: e.target.checked })}
        />
        <span className="flex flex-col">
          <span className="text-sm font-medium">{t('Let it change data too')}</span>
          <span id="pref-assistant-changes" className="text-xs text-muted">
            {settings.enabled
              ? t('It can recode, compute, label and similar changes from the Change menu, each listed in Steps as made by the assistant, and each can be undone. It can never delete cases or variables, type into cells, or merge, summarise or restructure files.')
              : t('Turn on the connection first.')}
          </span>
        </span>
      </label>
      {settings.enabled && (
        <div className="flex flex-col gap-2">
          <div className="flex items-center justify-between gap-3">
            <p className="text-sm font-medium">{t("Paste this into your assistant's settings")}</p>
            <Button
              variant="quiet"
              onClick={() =>
                void navigator.clipboard.writeText(config).then(
                  () => say(t('Copied the connection settings.'), 'success'),
                  () => say(t('The settings could not be copied. Select them and copy instead.'), 'danger'),
                )
              }
            >
              {t('Copy')}
            </Button>
          </div>
          <pre className="max-h-48 overflow-auto rounded-md bg-sunken p-3 text-xs" tabIndex={0} aria-label={t('Connection settings')}>
            {config}
          </pre>
          <details className="text-sm">
            <summary className="cursor-pointer font-medium">{t('What the assistant has asked for')}{calls.length ? ` (${calls.length})` : ''}</summary>
            {calls.length === 0 ? (
              <p className="mt-1 text-muted">{t('Nothing yet.')}</p>
            ) : (
              <ul className="mt-1 flex max-h-48 flex-col gap-1 overflow-y-auto">
                {calls.map((c, i) => (
                  <li key={`${c.at}-${i}`} className="flex gap-3 text-xs">
                    <span className="shrink-0 text-muted">{when(c.at)}</span>
                    <span className="font-medium">{c.tool}</span>
                    <span className="truncate text-muted">{c.outcome}</span>
                  </li>
                ))}
              </ul>
            )}
          </details>
        </div>
      )}
    </section>
  );
}
