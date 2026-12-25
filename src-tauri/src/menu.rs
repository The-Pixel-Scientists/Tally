// SPDX-License-Identifier: AGPL-3.0-or-later
//! The native menu bar, file dialogs and extra windows (issue #26).
//!
//! The shell owns the actions that need the system: opening a file (so the
//! engine gets a real path), new and closed windows, and quitting. Every
//! other menu item is passed to the window in front as a `menu` event, and
//! the interface does the work. The interface keeps its own in-page shortcuts
//! (Ctrl+1 to 3, Ctrl+K), so those menu items carry no accelerator here and a
//! key press never fires twice.
//!
//! On Windows the menu never sees a key typed in the page: it goes straight
//! to WebView2's own process, and Tauri looks for accelerators only among
//! the messages of its own (#324). There the page catches the menu's keys
//! and chooses the item with [`choose_menu_item`]. A press reaches either
//! the page or the menu, so nothing fires twice.

use std::path::PathBuf;
use std::sync::atomic::{AtomicU32, Ordering};

use serde::Serialize;
#[cfg(target_os = "macos")]
use tauri::menu::PredefinedMenuItem;
use tauri::menu::{AboutMetadata, Menu, MenuBuilder, MenuItem, SubmenuBuilder};
use tauri::{
    AppHandle, Emitter, Manager, Runtime, WebviewUrl, WebviewWindow, WebviewWindowBuilder,
};
use tauri_plugin_dialog::DialogExt;

use crate::files::Files;

/// Emitted to one window with a [`MenuAction`] when its menu item is chosen.
pub const MENU_EVENT: &str = "menu";
/// Emitted to one window with [`OpenFiles`] when the user picks files
/// from File > Open.
pub const OPEN_EVENT: &str = "file://open";

/// The menu items the interface handles, as the `action` it receives.
pub const INTERFACE_ACTIONS: &[(&str, &str)] = &[
    ("workspace-data", "Data"),
    ("workspace-analyse", "Analyse"),
    ("workspace-report", "Report"),
    ("find", "Find Anything"),
    ("find-data", "Find in the Data"),
    ("shortcuts", "Keyboard Shortcuts"),
    ("save", "Save"),
    ("preferences", "Preferences…"),
    ("undo", "Undo"),
    ("redo", "Redo"),
    ("new-file", "New Empty File"),
];

const OPEN: &str = "open";
const NEW_WINDOW: &str = "new-window";
const SAVE_AS: &str = "save-as";
const CLEAR_RECENT: &str = "clear-recent";
const SHOW_LOGS: &str = "show-logs";
const CHECK_UPDATES: &str = "check-updates";
// Our own Close Window and Quit outside macOS: GTK has no predefined ones,
// so muda shows them greyed out on Linux (#274).
const CLOSE_WINDOW: &str = "close-window";
const QUIT: &str = "quit";
const RECENT_PREFIX: &str = "recent:";

/// The menu items with a keyboard shortcut, which the page may choose. Keep
/// it in step with `menuKeys` in app/src/shell/shortcuts.ts.
const WITH_KEYS: &[&str] = &[
    OPEN,
    NEW_WINDOW,
    "save",
    SAVE_AS,
    CLOSE_WINDOW,
    QUIT,
    "preferences",
    "shortcuts",
    "undo",
    "redo",
];

/// Where each system's own programs have it.
const REDO_KEYS: &str = if cfg!(windows) {
    "CmdOrCtrl+Y"
} else {
    "CmdOrCtrl+Shift+Z"
};

#[derive(Clone, Debug, Serialize)]
pub struct MenuAction {
    pub action: String,
}

#[derive(Clone, Debug, Serialize)]
pub struct OpenFiles {
    pub paths: Vec<PathBuf>,
}

/// File types the Open dialog offers, as (name, extensions).
/// The first is what the dialog starts on, so it lists everything Tally
/// opens, projects included (#328).
pub const OPEN_FILTERS: &[(&str, &[&str])] = &[
    (
        "Everything Tally opens",
        &[
            "csv",
            "tsv",
            "txt",
            "xlsx",
            "xlsm",
            "xls",
            "xlsb",
            "ods",
            "sav",
            "zsav",
            "por",
            "omv",
            "dta",
            "sas7bdat",
            "xpt",
            "rds",
            "rdata",
            "RData", // as R names it, where the system minds capitals
            "rda",
            "parquet",
            "json",
            "jsonl",
            "ndjson",
            "sqlite",
            "sqlite3",
            "db",
            "db3",
            "sql",
            "zip", // a survey tool's download, with the data file inside
            "tally",
            "tallyplugin",
        ],
    ),
    (
        "Data files",
        &[
            "csv", "tsv", "txt", "xlsx", "xlsm", "xls", "xlsb", "ods", "sav", "zsav", "por", "omv",
            "dta", "sas7bdat", "xpt", "rds", "rdata", "RData", "rda", "parquet", "json", "jsonl",
            "ndjson", "sqlite", "sqlite3", "db", "db3", "sql", "zip",
        ],
    ),
    ("Tally projects", &["tally"]),
    ("Tally plugins", &["tallyplugin"]),
];

pub fn build<R: Runtime>(app: &AppHandle<R>) -> tauri::Result<Menu<R>> {
    let item =
        |id: &str, label: &str, accel: Option<&str>| MenuItem::with_id(app, id, label, true, accel);
    let action = |id: &str| {
        let (_, label) = INTERFACE_ACTIONS
            .iter()
            .find(|(a, _)| *a == id)
            .expect("known action");
        item(id, label, None)
    };

    let about = AboutMetadata {
        name: Some("Fairfold Tally".into()),
        version: Some(app.package_info().version.to_string()),
        copyright: Some("Copyright 2026 the Tally contributors".into()),
        license: Some("AGPL-3.0-or-later".into()),
        website: Some("https://github.com/The-Pixel-Scientists/Tally".into()),
        website_label: Some("Tally on GitHub".into()),
        ..Default::default()
    };

    let recent_paths = app
        .try_state::<Files>()
        .map(|f| f.recent())
        .unwrap_or_default();
    let mut recent = SubmenuBuilder::new(app, "Open Recent");
    for (i, path) in recent_paths.iter().enumerate() {
        let label = path.display().to_string();
        recent = recent.item(&item(&format!("{RECENT_PREFIX}{i}"), &label, None)?);
    }
    if recent_paths.is_empty() {
        recent = recent.item(&MenuItem::with_id(
            app,
            "recent-none",
            "No Recent Files",
            false,
            None::<&str>,
        )?);
    }
    let recent = recent
        .separator()
        .item(&MenuItem::with_id(
            app,
            CLEAR_RECENT,
            "Clear Recent",
            !recent_paths.is_empty(),
            None::<&str>,
        )?)
        .build()?;

    let file = SubmenuBuilder::new(app, "File")
        .item(&item(NEW_WINDOW, "New Window", Some("CmdOrCtrl+Shift+N"))?)
        .item(&action("new-file")?)
        .item(&item(OPEN, "Open…", Some("CmdOrCtrl+O"))?)
        .item(&recent)
        .separator()
        .item(&item("save", "Save", Some("CmdOrCtrl+S"))?)
        .item(&item(SAVE_AS, "Save As…", Some("CmdOrCtrl+Shift+S"))?)
        .separator();
    #[cfg(target_os = "macos")]
    let file = file.item(&PredefinedMenuItem::close_window(
        app,
        Some("Close Window"),
    )?);
    #[cfg(not(target_os = "macos"))]
    let file = file
        .item(&item(CLOSE_WINDOW, "Close Window", Some("CmdOrCtrl+W"))?)
        .separator()
        .item(&item(QUIT, "Quit Tally", Some("CmdOrCtrl+Q"))?);

    let edit = SubmenuBuilder::new(app, "Edit")
        // Ours and not the system's, which know only about typing: the page
        // undoes the typing in a text box, and elsewhere the last change to the data (#396).
        .item(&item("undo", "Undo", Some("CmdOrCtrl+Z"))?)
        .item(&item("redo", "Redo", Some(REDO_KEYS))?)
        .separator()
        .cut()
        .copy()
        .paste()
        .select_all()
        .separator()
        .item(&action("find-data")?);
    // Preferences sit in the app menu on macOS, at the foot of Edit elsewhere.
    #[cfg(not(target_os = "macos"))]
    let edit = edit
        .separator()
        .item(&item("preferences", "Preferences…", Some("CmdOrCtrl+,"))?);
    let edit = edit.build()?;

    let view = SubmenuBuilder::new(app, "View")
        .item(&action("workspace-data")?)
        .item(&action("workspace-analyse")?)
        .item(&action("workspace-report")?)
        .separator()
        .item(&action("find")?)
        .build()?;

    let help = SubmenuBuilder::new(app, "Help")
        .item(&item(
            "shortcuts",
            "Keyboard Shortcuts",
            Some("CmdOrCtrl+/"),
        )?)
        .separator()
        .item(&item(SHOW_LOGS, "Show Log Folder", None)?);
    // Only builds that can update themselves offer to check (UPDATES.md).
    let updates = crate::update::PUBKEY.is_some();
    #[cfg(not(target_os = "macos"))]
    let help = if updates {
        help.item(&item(CHECK_UPDATES, "Check for Updates…", None)?)
    } else {
        help
    };
    #[cfg(not(target_os = "macos"))]
    let help = help.separator().about(Some(about.clone()));

    let mut menu = MenuBuilder::new(app);
    #[cfg(target_os = "macos")]
    {
        let app_menu = SubmenuBuilder::new(app, "Fairfold Tally").about(Some(about));
        let app_menu = if updates {
            app_menu.item(&item(CHECK_UPDATES, "Check for Updates…", None)?)
        } else {
            app_menu
        };
        let app_menu = app_menu
            .separator()
            .item(&item("preferences", "Preferences…", Some("CmdOrCtrl+,"))?)
            .separator()
            .services()
            .separator()
            .hide()
            .hide_others()
            .show_all()
            .separator()
            .quit()
            .build()?;
        menu = menu.item(&app_menu);
    }
    menu = menu
        .item(&file.build()?)
        .item(&edit)
        .item(&view)
        .item(&help.build()?);
    menu.build()
}

/// Handles a menu item chosen from the menu bar, for the window in front.
pub fn on_menu_event<R: Runtime>(app: &AppHandle<R>, id: &str) {
    choose(app, id, front_window(app));
}

fn choose<R: Runtime>(app: &AppHandle<R>, id: &str, front: Option<WebviewWindow<R>>) {
    match id {
        // On a thread of its own: on Windows a window made by the thread that
        // handles events can wait on itself for ever.
        NEW_WINDOW => {
            let app = app.clone();
            std::thread::spawn(move || {
                if let Err(e) = new_window(&app) {
                    crate::log::shell(format!("could not open a window: {e}"));
                }
            });
        }
        OPEN => {
            let handle = app.clone();
            let target = front.as_ref().map(|w| w.label().to_string());
            pick_data_files(app, front.as_ref(), move |paths| {
                if let (false, Some(label)) = (paths.is_empty(), target) {
                    for path in &paths {
                        crate::files::add_recent(&handle, path.clone());
                    }
                    let _ = handle.emit_to(label.as_str(), OPEN_EVENT, OpenFiles { paths });
                }
            });
        }
        SAVE_AS => {
            if let Some(window) = front {
                crate::files::save_as(app, &window);
            }
        }
        // A close goes through CloseRequested, so unsaved work is asked
        // about first (#157); a quit asks each unsaved window in turn.
        CLOSE_WINDOW => {
            if let Some(window) = front {
                let _ = window.close();
            }
        }
        QUIT => {
            if !crate::guard::hold_exit(app) {
                app.exit(0);
            }
        }
        CLEAR_RECENT => crate::files::clear_recent(app),
        SHOW_LOGS => crate::log::open_folder(app),
        CHECK_UPDATES => crate::update::check_from_menu(app),
        other if other.starts_with(RECENT_PREFIX) => {
            let index: Option<usize> = other[RECENT_PREFIX.len()..].parse().ok();
            let recent = app.state::<Files>().recent();
            if let (Some(path), Some(window)) = (index.and_then(|i| recent.get(i)), front) {
                let _ = window.emit_to(
                    window.label(),
                    OPEN_EVENT,
                    OpenFiles {
                        paths: vec![path.clone()],
                    },
                );
                crate::files::add_recent(app, path.clone());
            }
        }
        other if INTERFACE_ACTIONS.iter().any(|(a, _)| *a == other) => {
            if let Some(window) = front {
                let _ = window.emit_to(
                    window.label(),
                    MENU_EVENT,
                    MenuAction {
                        action: other.to_string(),
                    },
                );
            }
        }
        _ => {}
    }
}

/// Rebuilds the menu bar, after the recent files change.
pub fn refresh<R: Runtime>(app: &AppHandle<R>) {
    match build(app) {
        Ok(menu) => {
            let _ = app.set_menu(menu);
        }
        Err(e) => crate::log::shell(format!("could not rebuild the menu: {e}")),
    }
}

/// The focused window, or failing that the newest one.
pub fn front_window<R: Runtime>(app: &AppHandle<R>) -> Option<WebviewWindow<R>> {
    let windows = app.webview_windows();
    windows
        .values()
        .find(|w| w.is_focused().unwrap_or(false))
        .or_else(|| windows.values().max_by_key(|w| w.label().to_string()))
        .cloned()
}

static NEXT_WINDOW: AtomicU32 = AtomicU32::new(2);

/// Opens another Tally window. Every window talks to the same engine.
pub fn new_window<R: Runtime>(app: &AppHandle<R>) -> tauri::Result<WebviewWindow<R>> {
    let label = format!("main-{}", NEXT_WINDOW.fetch_add(1, Ordering::Relaxed));
    WebviewWindowBuilder::new(app, label, WebviewUrl::default())
        .title("Fairfold Tally")
        .inner_size(1280.0, 800.0)
        .min_inner_size(960.0, 600.0)
        .build()
}

/// Shows the system's Open dialog for data files and calls `done` with the
/// paths picked, none if the user cancelled. It opens over `owner`.
pub fn pick_data_files<R: Runtime>(
    app: &AppHandle<R>,
    owner: Option<&WebviewWindow<R>>,
    done: impl FnOnce(Vec<PathBuf>) + Send + 'static,
) {
    let mut dialog = crate::files::over(app.dialog().file().set_title("Open"), owner);
    if let Some(folder) = crate::files::start_folder(app) {
        dialog = dialog.set_directory(folder);
    }
    for (name, extensions) in OPEN_FILTERS {
        dialog = dialog.add_filter(*name, extensions);
    }
    let handle = app.clone();
    dialog.pick_files(move |files| {
        let paths: Vec<PathBuf> = files
            .unwrap_or_default()
            .into_iter()
            .filter_map(|f| f.into_path().ok())
            .collect();
        if let Some(path) = paths.first() {
            crate::files::chose(&handle, path);
        }
        done(paths)
    });
}

/// Shows the Open dialog for the interface, such as from the plus beside
/// Files. Returns the paths picked, none if the user cancelled.
#[tauri::command]
pub async fn pick_data_files_command<R: Runtime>(
    app: AppHandle<R>,
    window: WebviewWindow<R>,
) -> Vec<PathBuf> {
    let (tx, rx) = std::sync::mpsc::channel();
    pick_data_files(&app, Some(&window), move |paths| {
        let _ = tx.send(paths);
    });
    tauri::async_runtime::spawn_blocking(move || rx.recv().unwrap_or_default())
        .await
        .unwrap_or_default()
}

/// Opens another window, for the interface's own New Window control. Off the
/// main thread, because on Windows a window made inside a page's call would
/// wait on that same page for ever.
#[tauri::command(async)]
pub fn new_window_command<R: Runtime>(app: AppHandle<R>) -> Result<(), String> {
    new_window(&app).map(|_| ()).map_err(|e| e.to_string())
}

/// Chooses a menu item for the page, which on Windows is the only one to see
/// the menu's keyboard shortcuts (#324). Only items with a shortcut can be
/// chosen this way. Off the main thread, as `new_window_command` is.
#[tauri::command(async)]
pub fn choose_menu_item<R: Runtime>(
    app: AppHandle<R>,
    window: WebviewWindow<R>,
    id: String,
) -> Result<(), String> {
    if !WITH_KEYS.contains(&id.as_str()) {
        return Err(format!("{id} is not a menu item with a shortcut."));
    }
    choose(&app, &id, Some(window));
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_open_dialog_offers_every_format_the_plan_names() {
        // The filter the dialog starts on, so a saved project is listed from the start (#328).
        let all = OPEN_FILTERS[0].1;
        for ext in [
            "csv",
            "xlsx",
            "xls",
            "zip",
            "sav",
            "omv",
            "dta",
            "sas7bdat",
            "rds",
            "rdata",
            "parquet",
            "ods",
            "json",
            "sqlite",
            "db",
            "sql",
            "tally",
            "tallyplugin",
        ] {
            assert!(all.contains(&ext), "{ext} missing from the Open dialog");
        }
        for (name, extensions) in OPEN_FILTERS {
            for ext in *extensions {
                assert!(all.contains(ext), "{ext} is only under {name}");
            }
        }
    }

    /// Every accelerator in the menus above belongs to an item the page can
    /// choose, and the page's own list (menuKeys) names the same items.
    #[test]
    fn every_menu_shortcut_reaches_the_page_on_windows() {
        let source = include_str!("menu.rs");
        let menus = &source[..source.find("/// Handles a menu item chosen").unwrap()];
        let shortcuts =
            menus.matches("Some(\"CmdOrCtrl+").count() + menus.matches("Some(REDO_KEYS)").count();
        // Preferences is in the app menu on macOS and in Edit elsewhere.
        assert_eq!(shortcuts, WITH_KEYS.len() + 1);
        let page = include_str!("../../app/src/shell/shortcuts.ts");
        let keys = &page[page.find("menuKeys").unwrap()..];
        let keys = &keys[..keys.find("};").unwrap()];
        for id in WITH_KEYS {
            assert!(
                keys.contains(&format!("'{id}'")),
                "{id} is missing from menuKeys"
            );
        }
        assert_eq!(keys.matches(": '").count(), WITH_KEYS.len());
    }

    /// A window made inside a page's call stops Tally for good on Windows, so
    /// every command that can make one leaves the main thread first.
    #[test]
    fn commands_that_open_a_window_leave_the_main_thread() {
        let source = include_str!("menu.rs");
        for name in ["new_window_command", "choose_menu_item"] {
            let at = source.find(&format!("pub fn {name}<")).unwrap();
            assert!(
                source[..at]
                    .trim_end()
                    .ends_with("#[tauri::command(async)]"),
                "{name} runs on the main thread"
            );
        }
    }

    #[test]
    fn interface_actions_have_unique_ids() {
        let mut ids: Vec<_> = INTERFACE_ACTIONS.iter().map(|(a, _)| *a).collect();
        ids.sort_unstable();
        ids.dedup();
        assert_eq!(ids.len(), INTERFACE_ACTIONS.len());
        assert!(!ids.contains(&OPEN) && !ids.contains(&NEW_WINDOW));
    }
}
