# Translating Tally

Tally's interface can be shown in more than one language. English is the
source. Welsh is the first translation, and it is a **draft**: a computer
wrote it and no fluent speaker has checked it. The app says so in
Preferences, and at the foot of the side column while Welsh is in use.

## Check or correct the Welsh

You don't need to write code. The Welsh is in
[`app/src/i18n/cy.json`](../app/src/i18n/cy.json), with the English on the
left and the Welsh on the right:

```json
"Open a file": "Agor ffeil",
```

- Change the right-hand side only.
- Keep anything in curly brackets as it is, such as `{name}`. Tally puts a
  file name or a number there. You can move it within the sentence.
- Tally can't mutate what it puts in a bracket, so word the sentence so that
  no mutation is needed after it.
- Text that depends on a number has six wordings, for 0, 1, 2, 3, 6 and
  everything else: `{n} canlyniad`, `{n} ganlyniad`, `{n} chanlyniad`.
- Use "chi", and verb-nouns on buttons ("Cadw", "Agor ffeil").

Send a pull request, or open an issue with the wording you'd prefer. The
statistical terms need checking most:

| English | Welsh used now |
| --- | --- |
| analysis | dadansoddiad |
| case | achos |
| variable | newidyn |
| weight | pwysoliad |
| nominal, ordinal, scale | enwol, trefnol, graddfa |
| mean, median | cymedr, canolrif |
| standard deviation | gwyriad safonol |
| confidence interval | cyfwng hyder |
| crosstabs | croestabiau |
| t-test | prawf t |
| analysis of variance | dadansoddi amrywiant |
| correlation | cydberthyniad |
| regression | atchweliad |
| effect size | maint effaith |
| hypothesis | rhagdybiaeth |
| significance | arwyddocâd |
| confirmatory factor analysis | dadansoddi ffactorau cadarnhaol |
| robust (standard errors) | cadarn |
| raking, post-stratification | cribinio, ôl-haenu |
| prior (Bayesian) | rhagdybiaeth flaenorol |

The draft mark comes off when a fluent speaker who knows statistics has read
the whole file: remove `draft: true` in `app/src/i18n/index.ts`.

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

Add it to `LANGUAGES` in `app/src/i18n/index.ts` with `draft: true`, create
its file holding `{}`, and run `pnpm messages`.

## What is not translated yet

Results are written by the engine: their sentences, tables, notes and chart
descriptions. They stay in English for now, as do the engine's error
messages, the system menus and the user guides.
[TRANSLATING-RESULTS.md](TRANSLATING-RESULTS.md) sets out how results could
follow.
