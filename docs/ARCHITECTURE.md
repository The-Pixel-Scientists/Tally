# Architecture

Tally is three parts in one installer: an interface, a small native shell
and a Python engine that runs as its own process.

```
Interface  <-- commands and events -->  Shell  <-- HTTP on this machine only -->  Engine
(web view)                              (Tauri 2, Rust)                           (Python)
                                           |                                         |
                                     update check                              reads and writes
                                           v                                         v
                                    GitHub Releases                       Files on this computer
```

## The parts

| Part | Built with | What it does |
| --- | --- | --- |
| Interface | React 19, Vite, Tailwind 4, Radix, Fairfold's tokens and components, TanStack Table and Virtual, Observable Plot | The Data, Analyse and Report workspaces. Draws each analysis's dialog from the engine's description of it |
| Shell | Tauri 2 | Windows, menus and file dialogs. Starts the engine, stops it to cancel a long analysis, restarts it if it fails, and checks for signed updates |
| Engine | Python, FastAPI, pandas, NumPy, SciPy, statsmodels, scikit-learn, pyarrow, pyreadstat, openpyxl, python-docx, python-pptx | Reads files, applies data changes, runs analyses, and returns tables, charts, a plain sentence and a script that repeats the result |

The interface lives in `app/`. It takes Fairfold's tokens and components as a
pinned, unedited copy (`app/README.md` says why and how to update it).

## How the parts talk

The interface calls the engine over HTTP on an address on the machine itself
that nothing outside can reach. The shell picks a free port at each launch
and hands both sides a one-time token. The calls are the ones Stats Studio's
web page makes, so one engine serves the web and the desktop.
[`src-tauri/ENGINE.md`](../src-tauri/ENGINE.md) sets out the launch contract.

## Decisions

- **Reuse the engine, do not rewrite it.** A validated engine is worth more
  than a newer data library: every figure would need checking against R
  again.
- **Permissive libraries only in the engine.** Where a GPL library would
  have helped, the method is written out.
- **The engine is Apache 2.0, the app AGPL.** Decided on 24 December 2026
  (#2). Anyone can build on the engine, closed programs included, which is how
  a checked method reaches more people. The app stays AGPL, as Fairfold is, so
  a changed copy of it that is passed on or run as a service stays open. Apache rather
  than MIT for its patent grant. Code may move from the engine to the app,
  and not back without the agreement of everyone who wrote it.
- **A separate engine process.** A failed model never closes the window, and
  the engine stays the same program the web version runs.
- **Tauri, not Electron.** Smaller installers, at the cost of testing
  WebKitGTK on Linux with care. The interface avoids WebGL. Electron is the
  fallback if Linux testing goes badly.
- **uv for the runtime.** It fetches a relocatable Python, installs pinned
  and hashed packages into it, and runs the scripts Tally writes.

## Charts and reports

The engine describes a chart as data and never draws it. A chart package in
the interface turns each description into SVG, and every export starts from
that SVG: the web page report uses it as it is, the shell turns it into PNG
with resvg and into tagged PDF with Typst, and the engine places it in Word
and slide files. The package knows nothing about the app, so it can be used
outside it. The [report and chart studio](STUDIO.md) sets out the plan.

## Project files

A project is one `.tally` file: a zip holding the data as Parquet, the
variable metadata, each kept result with what it was given, and its script.
It also holds the report's [figures](FIGURES.md) by name, for a document that
takes numbers, tables and charts from it.

## Packaging

| System | Installer | Signing |
| --- | --- | --- |
| Windows 10 and 11 | NSIS `.exe`, per user, no admin rights; MSI for IT teams | None |
| macOS 12 and later | A `.dmg` for Apple silicon and one for Intel | Sealed, with no Developer ID |
| Linux | AppImage, `.deb`, `.rpm` | Signed checksums |

Windows and macOS therefore warn people the first time
([Installing Fairfold Tally](INSTALL.md)). In-app updates have a signature of
their own ([Updates](../src-tauri/UPDATES.md)).
[Store listings](../packaging/README.md#signing) says what signing would take.

Every release carries a software bill of materials, a licence inventory and
its lockfiles.
