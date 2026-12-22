// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The interface's words in the person's language (docs/TRANSLATING.md). The
// English stays in the code and is the key: t('Open a file') looks that
// sentence up in the language's file, and shows the English where there is no
// translation. Reword the English and the old translation stops matching, so
// a translation never says something the English no longer does.

import { Fragment, createElement, useSyncExternalStore } from 'react';
import type { ReactNode } from 'react';

/** The wordings a language needs for a count, by the language's own plural rules. */
type Forms = Partial<Record<Intl.LDMLPluralRule, string>>;
type Messages = Record<string, string | Forms>;
type Values = Record<string, string | number>;

export type LanguageCode = 'en-GB' | 'cy';

export interface Language {
  code: LanguageCode;
  /** Its own name for itself, so it can be found from any other language. */
  name: string;
  /** Not yet read through by a fluent speaker. The app says so while it is in use. */
  draft?: boolean;
  load: () => Promise<Messages>;
}

export const LANGUAGES: readonly Language[] = [
  { code: 'en-GB', name: 'English', load: async () => ({}) },
  { code: 'cy', name: 'Cymraeg', draft: true, load: async () => (await import('./cy.json')).default as Messages },
];

const ENGLISH = LANGUAGES[0]!;
const KEY = 'tally.language';
const listeners = new Set<() => void>();
let current: Language = ENGLISH;
let messages: Messages = {};
let asked = 0;

function kept(): Language {
  try {
    const code = localStorage.getItem(KEY);
    return LANGUAGES.find((l) => l.code === code) ?? ENGLISH;
  } catch {
    return ENGLISH;
  }
}

/** Shows a language, once its words are here. The last one asked for wins. */
async function show(language: Language) {
  const mine = ++asked;
  const words = await language.load();
  if (mine !== asked) return;
  current = language;
  messages = words;
  document.documentElement.lang = language.code;
  for (const listener of listeners) listener();
}

/** Shows the language the person chose before. Call before the first paint, so the page never starts in another. */
export async function startLanguage() {
  try {
    await show(kept());
  } catch {
    // The words could not be read: English needs no file.
    await show(ENGLISH);
  }
}

export async function setLanguage(code: LanguageCode) {
  const language = LANGUAGES.find((l) => l.code === code) ?? ENGLISH;
  await show(language);
  try {
    localStorage.setItem(KEY, language.code);
  } catch {
    // Kept for this session only.
  }
}

/** The language showing. The window draws again when it changes (main.tsx), so only a part that names it needs this. */
export function useLanguage(): Language {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => current,
  );
}

/** What the engine writes its results in, for the `lang` of anything it wrote, so a screen reader says it in the right voice. */
export const ENGINE_LANGUAGE = 'en-GB';

/**
 * For Intl and toLocaleString: numbers and dates as the language writes them.
 * Chromium, and so the Windows app, has no Welsh dates or numbers, and would
 * use the system's own (American, say): British English stands in.
 */
export const locale = (): LanguageCode[] => [current.code, ENGLISH.code];

const write = (value: string | number) => (typeof value === 'number' ? value.toLocaleString(locale()) : value);
const fill = (words: string, values?: Values) => (values ? words.replace(/\{(\w+)\}/g, (all, name: string) => (name in values ? write(values[name]!) : all)) : words);

/** Two different things that English says with one word are told apart by a note after ##, which never shows: 'Weight##verb'. */
const shown = (english: string) => english.replace(/##.*$/s, '');

function lookUp(english: string): string {
  const found = messages[english];
  return typeof found === 'string' && found ? found : shown(english);
}

/**
 * Interface text in the person's language: t('Open a file'), or with values
 * t('Removed {name}.', { name }). Give the English as a plain string, so the
 * script that lists the text (pnpm messages) can find it, and call it while
 * drawing or answering a click, never as a module loads: see msg for that.
 */
export const t = (english: string, values?: Values): string => fill(lookUp(english), values);

/**
 * Text that depends on a count: plural(n, '{n} case', '{n} cases'). Languages
 * have more forms than English's two (Welsh has six), so never build one by
 * adding an s. The second wording is the key.
 */
export function plural(n: number, one: string, other: string, values?: Values): string {
  const all = { n, ...values };
  const found = messages[other];
  if (found && typeof found === 'object') {
    const words = found[new Intl.PluralRules(locale()).select(n)] || found.other;
    if (words) return fill(words, all);
  }
  return fill(n === 1 ? one : other, all);
}

/** Marks text kept in a constant, which is set before the language is known. It gives the English back; say it with tr. */
export const msg = <T extends string>(english: T): T => english;

/** Says text marked with msg: tr(item.label). */
export const tr = (marked: string, values?: Values): string => fill(lookUp(marked), values);

/** t for a sentence with something other than text in it, such as a key: rich('Press {key} to start', { key: <Kbd>K</Kbd> }). */
export function rich(english: string, parts: Record<string, ReactNode>): ReactNode {
  return lookUp(english)
    .split(/(\{\w+\})/)
    .map((piece, i) => {
      const name = /^\{(\w+)\}$/.exec(piece)?.[1];
      return createElement(Fragment, { key: i }, name && name in parts ? parts[name] : piece);
    });
}

/**
 * Text from the engine, as attributes for an element: in the person's
 * language where the catalogue's translation covers it, and otherwise marked
 * as the engine's own language, so that a screen reader says it properly.
 */
export function fromEngine(text: string): { children: string; lang?: string } {
  const said = tr(text);
  return said === text ? { children: text, lang: ENGINE_LANGUAGE } : { children: said };
}
