# Translating Tally

Tally is in English only. Its interface text is written so that another
language can be added, but none will be until someone fluent in it, who also
knows statistics, can check it.

## Write interface text that can be translated

Write the English where it is used, inside `t()`. The sentence is its own
key, so there is no list of names to keep.

```tsx
import { msg, plural, rich, t, tr } from '../i18n/index.ts';

t('Open a file');
t('Removed {name}.', { name });                      // never `Removed ${name}.`
plural(rows, '{n} case', '{n} cases');               // never add an s
rich('Press {key} to start.', { key: <Kbd>K</Kbd> }); // a sentence with an element in it

const TABS = [{ id: 'cases', label: msg('Cases') }]; // a constant: mark it here
tr(tab.label);                                       // and say it here
```

- Keep a sentence whole. Other languages order words differently.
- Give `toLocaleString` and `Intl` the language with `locale()`. Numbers
  given to `t` and `plural` are written for you.
- Rewording the English is safe. The old translation stops matching, and the
  app shows the new English until it is translated.
- The names, questions, options and hints of the analyses come from the
  engine. `pnpm messages` lists them from the recording in
  `app/fixtures/recorded-engine.json`, and the interface says them with
  `tr()`. For text that may or may not be in the catalogue, spread
  `fromEngine(text)` on its element: it marks what stays English.
- A missing translation never fails a check. A lost `{value}`, a missing
  plural form or text the script cannot find does.

In `app/`:

```sh
pnpm messages              # add new text to each language's file, empty, and drop what is no longer used
pnpm messages --check      # what the tests run
pnpm messages --unwrapped  # list text that is not in t() yet
```

## Add a language

1. Add it to `LANGUAGES` in `app/src/i18n/index.ts`, with `draft: true` and a
   `load` that imports its file.
2. Create that file, such as `app/src/i18n/fr.json`, holding `{}`.
3. Run `pnpm messages`, which lists the English on the left for you to fill in
   on the right.

Preferences then offers the choice. Keep anything in curly brackets as it is,
such as `{name}`: Tally puts a file name or a number there, and you can move
it within the sentence. Text that depends on a number has one wording for each
of the language's plural forms.

While `draft` is set, the app says that no fluent speaker has checked the
translation. Take it off once someone fluent, who also knows statistics, has
read the whole file. The statistical terms need the most care.

## What cannot be translated yet

Results are written by the engine: their sentences, tables, notes and chart
descriptions. They stay in English, as do the engine's error messages, the
system menus and the user guides.
