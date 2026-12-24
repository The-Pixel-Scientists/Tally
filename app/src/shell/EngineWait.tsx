// SPDX-License-Identifier: AGPL-3.0-or-later
//
// What the workspace shows before the engine can answer: starting, with a
// moving bar so it is plainly working, or failed, with the reason and a way
// to try again. The first start after installing is the slowest.

import { useEffect, useState } from 'react';

import { Button } from '../fairfold/Button.tsx';
import { useStore } from '../app/store.tsx';
import { inDesktop, openLogFolder } from './desktop.ts';
import { t } from '../i18n/index.ts';

export function Working({ label }: { label: string }) {
  return (
    <span role="progressbar" aria-label={label} className="relative block h-1 w-48 overflow-hidden rounded-full bg-sunken">
      <span className="absolute inset-y-0 left-0 w-1/3 animate-[tally-slide_1.1s_ease-in-out_infinite] rounded-full bg-accent motion-reduce:w-full motion-reduce:animate-none motion-reduce:opacity-40" />
    </span>
  );
}

export function EngineWait() {
  const { engineState, engineMessage, engine } = useStore();
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const t = setTimeout(() => setSlow(true), 4000);
    return () => clearTimeout(t);
  }, []);

  if (engineState === 'failed' || engineState === 'stopped') {
    return (
      <div className="m-auto flex max-w-md flex-col items-center gap-3 text-center" role="alert">
        <p className="font-semibold">{t('The engine is not running')}</p>
        <p className="text-sm">{t('Your files and Reports are as they were.')}</p>
        <p className="text-sm text-muted">{engineMessage ?? t('Tally’s statistics engine stopped before it was ready.')}</p>
        {engine?.life && (
          <div className="flex flex-wrap justify-center gap-2">
            <Button variant="primary" onClick={() => void engine.life?.restart()}>
              {t('Try again')}
            </Button>
            {inDesktop() && <Button onClick={() => void openLogFolder().catch(() => undefined)}>{t('Show the log')}</Button>}
          </div>
        )}
        {inDesktop() && <p className="text-xs text-muted">{t('If it keeps failing, the log helps us see why: attach tally.log to a bug report.')}</p>}
      </div>
    );
  }
  return (
    <div className="m-auto flex flex-col items-center gap-3 text-center" role="status">
      <p className="font-medium">{engineState === 'restarting' ? t('Restarting the engine…') : t('Starting Tally…')}</p>
      <Working label={t('Starting')} />
      {slow && <p className="max-w-sm text-sm text-muted">{t('The first start after installing takes longest, while the engine gets ready. It is quicker from then on.')}</p>}
    </div>
  );
}

/** For a workspace that needs the catalogue when it did not load. */
export function NotLoaded({ what }: { what: string }) {
  const { retryLoad, engineState } = useStore();
  if (engineState !== 'ready') return <EngineWait />;
  return (
    <div className="m-auto flex max-w-md flex-col items-center gap-3 text-center" role="alert">
      <p className="font-semibold">{t('{what} did not load', { what })}</p>
      <p className="text-sm text-muted">{t('The engine did not answer in time.')}</p>
      <Button onClick={retryLoad}>{t('Try again')}</Button>
    </div>
  );
}
