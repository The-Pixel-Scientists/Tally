// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Shown when someone opens a plugin's file, before anything is kept (#38):
// who says they wrote it, what it adds, and what it will be able to see.

import { useStore } from '../app/store.tsx';
import { t } from '../i18n/index.ts';
import { Button } from '../fairfold/Button.tsx';
import { Dialog } from '../fairfold/dialog/Dialog.tsx';

export function PluginDialog() {
  const { plugins } = useStore();
  const { ask, answer } = plugins;
  const plugin = ask?.plugin;
  const same = ask?.replaces?.version === plugin?.version;
  const verb = !ask?.replaces ? t('Install') : same ? t('Install again') : t('Replace');
  return (
    <Dialog
      open={ask !== null}
      onOpenChange={(open) => {
        if (!open) void answer(false);
      }}
      title={!plugin ? t('Install a plugin?') : ask?.replaces ? t('Replace {name}?', { name: plugin.name }) : t('Install {name}?', { name: plugin.name })}
      description={plugin && <p>{t('This plugin says it is by {author}. Tally has not checked who wrote it, or that its figures are right.', { author: plugin.author })}</p>}
      actions={
        <>
          <Button onClick={() => void answer(false)}>{t('Cancel')}</Button>
          <Button variant="primary" onClick={() => void answer(true)}>
            {verb}
          </Button>
        </>
      }
    >
      {plugin && (
        <div className="flex flex-col gap-4">
          {plugin.about && <p>{plugin.about}</p>}
          <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-1 text-sm">
            <dt className="text-muted">{t('Version')}</dt>
            <dd>{ask.replaces && !same ? t('{version} (you have {old} by {author})', { version: plugin.version, old: ask.replaces.version, author: ask.replaces.author }) : plugin.version}</dd>
            <dt className="text-muted">{t('Licence')}</dt>
            <dd>{plugin.licence}</dd>
          </dl>
          <section aria-labelledby="plugin-adds">
            <h3 id="plugin-adds" className="text-sm font-semibold">
              {t('It adds')}
            </h3>
            <ul className="mt-1 max-h-[30dvh] overflow-y-auto rounded-md border border-divider px-3 py-2 text-sm" tabIndex={plugin.analyses.length > 5 ? 0 : undefined}>
              {plugin.analyses.map((a) => (
                <li key={a.id} className="py-1">
                  <span className="font-medium">{a.title}</span>
                  <span className="block text-muted">{a.question}</span>
                </li>
              ))}
            </ul>
          </section>
          <section aria-labelledby="plugin-sees">
            <h3 id="plugin-sees" className="text-sm font-semibold">
              {t('What it can see')}
            </h3>
            <p className="mt-1 text-sm">
              {t('The variables you put in its boxes, for the cases in use, with the weight if one is on and the name of each group if the file is split. It runs sealed off from the rest of your computer: no internet, no files, and nothing else in Tally.')}
            </p>
          </section>
        </div>
      )}
    </Dialog>
  );
}
