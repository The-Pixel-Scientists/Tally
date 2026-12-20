// SPDX-License-Identifier: AGPL-3.0-or-later
//! The native menu bar, file dialogs and extra windows (issue #26).
//!
//! The shell owns the actions that need the system: opening a file (so the
//! engine gets a real path), new and closed windows, and quitting. Every
//! other menu item is passed to the window in front as a `menu` event, and
//! the interface does the work. The interface keeps its own in-page shortcuts
//! (Ctrl+1 to 3, Ctrl+K), so those menu items carry no accelerator here and a
//! key press never fires twice.

use std::path::PathBuf;
use std::sync::atomic::{AtomicU32, Ordering};

use serde::Serialize;
use tauri::menu::{AboutMetadata, Menu, MenuBuilder, MenuItem, PredefinedMenuItem, SubmenuBuilder};
use tauri::{
    AppHandle, Emitter, Manager, Runtime, WebviewUrl, WebviewWindow, WebviewWindowBuilder,
};
use tauri_plugin_dialog::DialogExt;

/// Emitted to one window with a [`MenuAction`] when its menu item is chosen.
pub const MENU_EVENT: &str = "menu";
/// Emitted to one window with an [`OpenFile`] when the user picks a file
/// from File > Open.
pub const OPEN_EVENT: &str = "file://open";

/// The menu items the interface handles, as the `action` it receives.
pub const INTERFACE_ACTIONS: &[(&str, &str)] = &[
    ("workspace-data", "Data"),
    ("workspace-analyse", "Analyse"),
    ("workspace-report", "Report"),
    ("find", "Find Anything"),
    ("shortcuts", "Keyboard Shortcuts"),
];

const OPEN: &str = "open";
const NEW_WINDOW: &str = "new-window";

#[derive(Clone, Debug, Serialize)]
pub struct MenuAction {
    pub action: String,
}

#[derive(Clone, Debug, Serialize)]
pub struct OpenFile {
    pub path: PathBuf,
}

/// File types the Open dialog offers, as (name, extensions).
pub const DATA_FILTERS: &[(&str, &[&str])] = &[
    (
        "Data files",
        &[
            "csv", "tsv", "txt", "xlsx", "xls", "ods", "sav", "zsav", "por", "dta", "sas7bdat",
            "xpt", "parquet", "json",
        ],
    ),
    ("Tally projects", &["tally"]),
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
        name: Some("Tally".into()),
        version: Some(app.package_info().version.to_string()),
        copyright: Some("Copyright 2026 the Tally contributors".into()),
        license: Some("AGPL-3.0-or-later".into()),
        website: Some("https://github.com/The-Pixel-Scientists/Tally".into()),
        website_label: Some("Tally on GitHub".into()),
        ..Default::default()
    };

    let file = SubmenuBuilder::new(app, "File")
        .item(&item(NEW_WINDOW, "New Window", Some("CmdOrCtrl+Shift+N"))?)
        .item(&item(OPEN, "Open…", Some("CmdOrCtrl+O"))?)
        .separator()
        .item(&PredefinedMenuItem::close_window(
            app,
            Some("Close Window"),
        )?);
    #[cfg(not(target_os = "macos"))]
    let file = file
        .separator()
        .item(&PredefinedMenuItem::quit(app, Some("Quit Tally"))?);

    let edit = SubmenuBuilder::new(app, "Edit")
        .undo()
        .redo()
        .separator()
        .cut()
        .copy()
        .paste()
        .select_all()
        .build()?;

    let view = SubmenuBuilder::new(app, "View")
        .item(&action("workspace-data")?)
        .item(&action("workspace-analyse")?)
        .item(&action("workspace-report")?)
        .separator()
        .item(&action("find")?)
        .build()?;

    let help = SubmenuBuilder::new(app, "Help").item(&item(
        "shortcuts",
        "Keyboard Shortcuts",
        Some("CmdOrCtrl+/"),
    )?);
    #[cfg(not(target_os = "macos"))]
    let help = help.separator().about(Some(about.clone()));

    let mut menu = MenuBuilder::new(app);
    #[cfg(target_os = "macos")]
    {
        let app_menu = SubmenuBuilder::new(app, "Tally")
            .about(Some(about))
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

/// Handles a chosen menu item.
pub fn on_menu_event<R: Runtime>(app: &AppHandle<R>, id: &str) {
    let front = front_window(app);
    match id {
        NEW_WINDOW => {
            if let Err(e) = new_window(app) {
                eprintln!("tally: could not open a window: {e}");
            }
        }
        OPEN => {
            let handle = app.clone();
            let target = front.map(|w| w.label().to_string());
            pick_data_file(app, move |path| {
                if let (Some(path), Some(label)) = (path, target) {
                    let _ = handle.emit_to(label.as_str(), OPEN_EVENT, OpenFile { path });
                }
            });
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

/// The focused window, or failing that the newest one.
fn front_window<R: Runtime>(app: &AppHandle<R>) -> Option<WebviewWindow<R>> {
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
        .title("Tally")
        .inner_size(1280.0, 800.0)
        .min_inner_size(960.0, 600.0)
        .build()
}

/// Shows the system's Open dialog for data files and calls `done` with the
/// path picked, or `None` if the user cancelled.
pub fn pick_data_file<R: Runtime>(
    app: &AppHandle<R>,
    done: impl FnOnce(Option<PathBuf>) + Send + 'static,
) {
    let mut dialog = app.dialog().file().set_title("Open data");
    for (name, extensions) in DATA_FILTERS {
        dialog = dialog.add_filter(*name, extensions);
    }
    dialog.pick_file(move |file| done(file.and_then(|f| f.into_path().ok())));
}

/// Shows the Open dialog for the interface, such as from the plus beside
/// Files. Returns the path picked, or nothing if the user cancelled.
#[tauri::command]
pub async fn pick_data_file_command<R: Runtime>(app: AppHandle<R>) -> Option<PathBuf> {
    let (tx, rx) = std::sync::mpsc::channel();
    pick_data_file(&app, move |path| {
        let _ = tx.send(path);
    });
    tauri::async_runtime::spawn_blocking(move || rx.recv().ok().flatten())
        .await
        .ok()
        .flatten()
}

/// Opens another window, for the interface's own New Window control.
#[tauri::command]
pub fn new_window_command<R: Runtime>(app: AppHandle<R>) -> Result<(), String> {
    new_window(&app).map(|_| ()).map_err(|e| e.to_string())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_open_dialog_offers_every_format_the_plan_names() {
        let all: Vec<&str> = DATA_FILTERS
            .iter()
            .flat_map(|(_, e)| e.iter().copied())
            .collect();
        for ext in [
            "csv", "xlsx", "sav", "dta", "sas7bdat", "parquet", "ods", "json", "tally",
        ] {
            assert!(all.contains(&ext), "{ext} missing from the Open dialog");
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
