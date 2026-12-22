// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The language of the interface, in Preferences. There is no choice to show
// until a second language is added (docs/TRANSLATING.md). A translation that
// no fluent speaker has checked is marked as a draft, here and at the foot of
// the side column for as long as it is in use.

import { useStore } from '../app/store.tsx';
import { LANGUAGES, setLanguage, t, useLanguage } from '../i18n/index.ts';

export function LanguageSettings() {
  const { say } = useStore();
  const { code } = useLanguage();
  const choose = (next: string) => {
    setLanguage(next).catch(() => say(t('That language could not be loaded.'), 'danger'));
  };
  if (LANGUAGES.length < 2) return null;
  return (
    <section aria-labelledby="pref-language" className="flex flex-col gap-3">
      <h3 id="pref-language" className="font-semibold">
        {t('Language')}
      </h3>
      <div role="radiogroup" aria-labelledby="pref-language" aria-describedby="pref-language-about" className="flex flex-wrap gap-x-5 gap-y-2">
        {LANGUAGES.map((l) => (
          <label key={l.code} className="inline-flex min-h-target cursor-pointer items-center gap-2 text-sm">
            <input type="radio" name="language" className="size-4 accent-(--color-accent)" checked={code === l.code} onChange={() => choose(l.code)} />
            <span>
              <span lang={l.code}>{l.name}</span>
              {l.draft && ' '}
              {l.draft && <span className="text-muted">({t('draft')})</span>}
            </span>
          </label>
        ))}
      </div>
      <p id="pref-language-about" className="text-xs text-muted">
        {t('No fluent speaker has checked a draft yet, so do not rely on its statistical terms. Results, and some messages, stay in English.')}
      </p>
    </section>
  );
}

/** Says the language in use is a draft, for as long as it is. */
export function DraftLanguage({ onPreferences }: { onPreferences: () => void }) {
  const { draft } = useLanguage();
  if (!draft) return null;
  return (
    <button type="button" onClick={onPreferences} className="flex min-h-target flex-col justify-center rounded-md bg-warning-soft px-2.5 py-1.5 text-left text-xs text-ink">
      <span className="font-medium">{t('Draft translation')}</span>
      <span className="text-muted">{t('Not checked by a fluent speaker')}</span>
    </button>
  );
}
