# Tally's interface

The Data, Analyse and Report workspaces, in React 19, Vite, Tailwind 4 and
Radix, on Fairfold's design tokens and components. The Tauri shell
(`src-tauri/`) loads it; on its own it runs in a browser on recorded engine
answers.

```sh
pnpm install
pnpm dev          # http://localhost:5173, on recorded answers
pnpm test         # Vitest: contrast, formats, the engine stand-in and the window
pnpm typecheck
pnpm build        # app/dist, which the shell bundles
```

Node 22.12 or later and pnpm 10.

## Layout

| Folder | What it holds |
| --- | --- |
| `src/fairfold/` | Fairfold's tokens, base styles, typeface and a few components, copied unchanged |
| `src/engine/` | The engine client: HTTP to the real engine inside the shell, recorded answers outside it |
| `src/shell/` | The window: side column, command palette and messages |
| `src/data/` | Cases grid, variables and the data check |
| `src/analyse/` | Basic mode's guide, the analysis list and the dialogs drawn from the engine's catalogue |
| `src/report/` | Results: sentences, tables, charts and scripts |
| `packages/charts/` | `@tally/charts`: a chart description in, an SVG out, with no knowledge of the app |
| `src/i18n/` | The interface in other languages: see [Translating Tally](../docs/TRANSLATING.md) |
| `src/ui/` | Tally's own small parts: mark, icons, workspace header |
| `fixtures/` | Recorded engine answers (see `fixtures/README.md`) |

## How the engine is reached

Inside the shell, `invoke('engine_info')` gives `{ state, baseUrl, token }`
and the `engine://status` event repeats it on every change. Each call is
`fetch(baseUrl + path)` with `Authorization: Bearer <token>`, read afresh
because the port and token change when the engine restarts. Outside the shell
(no `__TAURI_INTERNALS__`), `src/engine/recorded.ts` answers instead.

## How Fairfold's interface is shared

Three ways were open: depend on a published package, depend on Fairfold
through git, or copy the files with a notice. **Tally copies them**, pinned
and checked:

- Fairfold's `@pixel-scientists/ui` is private and unpublished. It exports raw
  TypeScript, depends on Fairfold's domain package through `workspace:*`, and
  much of it (router, sign-in, tenant themes, forms) belongs to a grants
  system. A git dependency would pull in the whole monorepo and still fail on
  the workspace specifiers.
- Both projects are AGPL-3.0-or-later from the same contributors, so copying
  is clean. `NOTICE` records it.
- The copy is exact and small. `scripts/sync-fairfold.mjs` lists the files.
  `src/fairfold/fairfold.json` names the Fairfold commit and each file's hash,
  and `src/fairfold-copies.test.ts` fails if anyone edits a copy here.

To take Fairfold's latest:

```sh
pnpm fairfold:sync ../path/to/Fairfold           # copy and record the commit
node scripts/sync-fairfold.mjs ../Fairfold --check  # say what has changed upstream
```

Change a copied file in Fairfold, never here. Tally's additions go in
`src/tally.css` (chart colours, checked in both schemes by `tokens.test.ts`)
and `src/ui/`. When Fairfold splits its tokens and primitives into a published
package, the files in the manifest are what that package must hold, and the
copy gives way to a normal dependency.

## Design rules

Fairfold's, with a statistics app's needs on top:

- Ink on paper. Colour is for status, focus and chart series only.
- Atkinson Hyperlegible Next, with tabular figures everywhere numbers line up.
- Tables are set as statistics tables: figures to the right, rules not boxes,
  totals ruled off, merged row headings.
- One series is drawn in ink; several take the series colours in a fixed,
  colour-blind-checked order with a legend in words. Every chart sits beside
  its table, so colour never carries meaning alone.
- Everything works from the keyboard: Ctrl+K (Cmd+K) finds anything, Ctrl+1
  to 3 change workspace, Ctrl+O opens a file, arrow keys move in the grid,
  Ctrl+Enter runs an analysis.
