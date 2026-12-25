# How the shell starts the engine

The shell (this folder) runs the engine as its own process and keeps it
running. This is the contract between the two. The engine in `engine/`
(issue #4) and the stub in `stub-engine/` both follow it.

## Launch

The shell runs, first found wins:

| Case | Command |
| --- | --- |
| `TALLY_PYTHON` set (development) | `$TALLY_PYTHON -m $TALLY_ENGINE_MODULE`, or the stub when that is not set |
| Installed app | `pyembed/python/bin/python3 -I -m tally_engine` (`pyembed\python\python.exe` on Windows) |
| Otherwise (development) | `python3 stub-engine/stub_engine.py` (`python` on Windows) |

`pyembed/` is the relocatable runtime that `scripts/bundle_runtime.py` writes
into this folder before an installer build. It is not in the repository.
Installer builds add it with `cargo tauri build --config tauri.bundle.conf.json`,
because a resource that does not exist stops an ordinary build.

The engine gets these environment variables:

| Variable | Value |
| --- | --- |
| `TALLY_ENGINE_HOST` | `127.0.0.1`, always |
| `TALLY_ENGINE_PORT` | A free port the shell picked for this launch |
| `TALLY_ENGINE_TOKEN` | 64 hex characters from the operating system's random source, new at every launch |
| `TALLY_DATA_DIR` | The app's data folder, which the shell creates |
| `TALLY_ADDONS_PATH` | Folders that may hold an optional add-on, separated by `os.pathsep`. Add those that exist to the front of `sys.path` before importing an add-on (#137). A folder that holds `pyodide/` is the plugins' Python and stays off `sys.path` (#38) |
| `TALLY_PLUGINS` | `off` when an organisation's policy switches plugins off (UPDATES.md); not set otherwise |
| `PYTHONUNBUFFERED` | `1`, so log lines arrive as they are written |

Its stdout and stderr go to the shell's log, one line at a time.

## What the engine must do

1. Listen on `TALLY_ENGINE_HOST:TALLY_ENGINE_PORT` and nowhere else.
2. Answer 401 to any request without `Authorization: Bearer <token>`,
   `/health` included. Compare the token in constant time.
3. Answer 421 when the `Host` header is not `127.0.0.1:<port>` or
   `localhost:<port>`. This stops a web page in a browser reaching the
   engine through DNS rebinding.
4. Answer `GET /health` with 200 and a JSON body with `"status": "ok"`.
   The shell treats the engine as ready from the first 200.
5. Exit when stdin reaches end of file. The shell holds the pipe open for the
   engine's whole life, so this closes the engine even if the shell is
   killed too hard to stop it.
6. Allow CORS from `tauri://localhost`, `http://tauri.localhost`,
   `https://tauri.localhost` and `http://localhost:5173`, with the
   `Authorization` and `Content-Type` headers. Preflight requests carry no
   token.
7. Serve the room plugins run in at `GET /plugins/room`, with its own
   content security policy (docs/PLUGINS.md). It is the one page the app
   frames, so the app's policy allows frames from `http://127.0.0.1:*`,
   and the one route that needs no token: it holds no data.

## What the shell does

- Waits up to 60 seconds for `/health`. The first launch after install is
  the slowest.
- Restarts the engine on a new port with a new token when it exits on its
  own, after 250 ms, then 500 ms, 1 s and so on up to 4 s. After more than
  three unplanned exits in a minute it stops trying and reports `failed`
  until the interface asks it to try again.
- Cancels a long analysis by killing the engine and starting a new one.
  Requests in flight fail.
- At exit, closes the engine's stdin, waits up to 3 seconds, then kills it.

## Files the system opens

`.tally` files are associated with Tally in every installer. Opening one
(or starting Tally with paths on its command line) while Tally runs hands
the paths to the running app, which brings its front window up; only one
copy of Tally, and so one engine, runs at a time. The shell adds the paths
to the recent list and queues them for the interface; it never reads the
files itself.

## What the interface sees

| Call | Returns |
| --- | --- |
| `invoke("engine_info")` | `{ state, baseUrl, token, message }` |
| `invoke("engine_cancel")` | Nothing. The next `ready` status has the new address and token |
| `invoke("engine_restart")` | Nothing. Tries again after `failed` |
| Event `engine://status` | The same object as `engine_info`, at every change |
| `invoke("pick_data_files_command")` | The paths picked in the system's Open dialog, `[]` when it is cancelled |
| `invoke("new_window_command")` | Nothing. Opens another window on the same engine |
| `invoke("choose_menu_item", { id })` | Nothing. Does what the menu item does, for the window that asks. Only items with a keyboard shortcut: `open`, `new-window`, `save`, `save-as`, `close-window`, `quit`, `preferences` and `shortcuts` |
| Event `file://open` | `{ paths }`, to the front window, after File > Open (Ctrl+O): one, or more where several were picked |
| Event `menu` | `{ action }`, to the front window: `workspace-data`, `workspace-analyse`, `workspace-report`, `find`, `shortcuts`, `save` or `preferences` |
| Event `file://save-as` | `{ path }`, to the front window, after File > Save As (Ctrl+Shift+S); the path ends `.tally` |
| Event `file://pending` | Nothing. Files the system asked Tally to open are waiting: call `take_pending_opens` |
| `invoke("take_pending_opens")` | The waiting paths, each once. Call it when the page starts and on `file://pending`. Empty while the engine is starting: the paths stay queued and `file://pending` comes again once the engine is ready |
| `invoke("pick_save_path", { name, filters })` | The path chosen in the system's save dialog, or `null`. `filters` is `[{ name, extensions }]`; the first filter's extension is added if the user typed none. The engine writes the file |
| `invoke("pick_new_folder", { name })` | Asks for a folder and makes a new one called `name` in it, for a set of files such as a report for each group; returns its path, or `null`. Where `name` is taken it becomes `name (2)`, so nothing there is written over. The engine writes the files; `export_pdf` and `save_picked_file` may also write new files directly inside it for the rest of the run |
| `invoke("addon_status", { name: "duckdb" })` | `{ name, installed, bundled, version, canDownload, reason }` |
| `invoke("install_addon", { name: "duckdb" })` | Fetches, checks and installs the add-on, restarts the engine, and returns the new status. Progress arrives as `addon://progress` `{ name, received, total }` |
| `invoke("remove_addon", { name: "duckdb" })` | Removes a downloaded copy and restarts the engine |
| `invoke("svg_to_png", { svg, scale })` | Draws a chart's SVG to PNG with resvg (#90) and returns it as base64, for `save_picked_file` or an export. `scale` defaults to 2, at most 8. With `width` and `height` instead, the picture is exactly that size, the chart as large as fits and centred on white, for slide-sized pictures such as 1920 by 1080 (#101). Pictures are capped at about 64 million pixels. The SVG may hold `data:` images but never loads a file or URL. Text uses the system's fonts until Tally ships its own (#92) |
| `invoke("export_pdf", { path, report, standard? })` | Lays out a report with Typst (#96) and saves it as PDF at `path`, which must have just come from `pick_save_path` or be a new file in a folder from `pick_new_folder`, as for `save_picked_file`; returns the path. `report` is `{ title, subtitle?, lang?, paper?, theme?, blocks }`: `theme` is a report theme's look (#335), `{ ink, muted, grid, paper, accent, body?, headings?, logo?: { svg, alt } }`, its colours as `"#rrggbb"` and its fonts by name, embedded from this computer or replaced by Atkinson Hyperlegible; `lang` is a language code such as `"en"` (the default), `paper` is `"a4"` (the default) or `"us-letter"`, and `blocks`, in reading order, are `{ kind: "heading", level: 1-3, text }`, `{ kind: "paragraph", text }`, `{ kind: "note", text }` (small italic), `{ kind: "code", text }` (monospace), `{ kind: "table", caption?, columns, rows, align?, note? }` (cells as text; `align` is `"start"` or `"end"` per column, else the first column to the start and the rest to the end) and `{ kind: "chart", svg, description, caption?, source?, key? }` (`key` names the chart, as the engine's `blocks` export gives it, and is not shown). `standard` is `"tagged"` (the default) or `"ua1"` for PDF/UA-1. Text is set as text, never read as markup. Atkinson Hyperlegible Next and Mono are embedded, with Noto Sans and Noto Sans Math for Greek letters, arrows and maths signs. Fails with a plain message, and saves nothing, if a chart has no description, a table's rows do not match its columns, or the report has no title |
| `invoke("check_fonts", { names })` | The fonts of these that a PDF cannot use, as `[{ name, problem }]`: `"missing"` when the font is not on this computer, `"locked"` when it does not allow itself to be put in a document |
| `invoke("save_picked_file", { path, data })` | Writes base64 `data` made in the page (a chart, a copied table) to `path`, which must be one `pick_save_path` returned in this run, used once within five minutes, or a new file in a folder from `pick_new_folder`. Returns the path |
| `invoke("log_folder")` | The folder holding `tally.log` (this run) and `tally.1.log` (the run before), for a bug report form |
| `invoke("open_log_folder")` | Opens that folder in the file manager, as Help > Show Log Folder does |
| `invoke("set_unsaved", { unsaved })` | Says whether this window holds unsaved work. Closing it, or quitting, is then held and the window gets `window://close-requested` `{ quitting }` |
| `invoke("close_window", { quit })` | After asking the person, lets this window close. Pass back `quitting` as `quit`, so a quit carries on to the next unsaved window and then exits. To keep the window, call nothing |
| `invoke("recent_files")` | Recent files, newest first, at most 10 |
| `invoke("add_recent_file", { path })` | Nothing. Adds a file the interface opened or saved to File > Open Recent |

The shell owns Ctrl+O, Ctrl+S, Ctrl+Shift+S, Ctrl+Shift+N, Ctrl+W, Ctrl+/, Ctrl+,
(Cmd on a Mac) and Quit, so the interface should not bind those in the page on macOS or Linux.
On Windows a key typed in the page goes to WebView2 and never reaches the menu (#324), so the
page catches those keys there and calls `choose_menu_item`. The View menu
items carry no shortcut, so the page's own Ctrl+1 to 3 and Ctrl+K fire once.

`state` is one of `starting`, `ready`, `restarting`, `failed` and `stopped`.
`baseUrl` and `token` are set only while the state is `ready`.

## Running it

```bash
cd src-tauri
pnpm --dir ../app install   # once (Tauri runs its own build hooks from the repository root)
cargo tauri dev      # the shell, the stub engine and the interface on Vite
cargo test           # drives the supervisor against the stub; needs python3
```

`cargo tauri` is `tauri-cli` (`cargo install tauri-cli --version ^2`).
To run the real engine instead of the stub, set `TALLY_PYTHON` to the
engine's environment (`engine/.venv/bin/python` after
`uv sync --project engine`) and `TALLY_ENGINE_MODULE=tally_engine`.

On Linux, install the WebKitGTK build packages first, as listed in Tauri's
[prerequisites](https://v2.tauri.app/start/prerequisites/).
